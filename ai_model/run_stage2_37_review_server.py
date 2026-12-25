from __future__ import annotations

import argparse
import csv
import json
import mimetypes
import threading
import urllib.parse
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from build_stage2_37_human_review import (
    MIN_KEEP_TARGET,
    OUT_AUDIT_LOG_CSV,
    OUT_DECISIONS_CSV,
    OUT_MASTER_CSV,
    OUT_PROGRESS_CSV,
    PRIORITY_REVIEW_ORDER,
    S37_ROOT,
    UI_DIR,
    V2_PROPOSED_CLASSES,
)
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, write_csv_rows


LOCK = threading.Lock()
ALLOWED_DECISIONS = {"KEEP", "FLAG", "REJECT"}


def load_state(data_dir: Path) -> dict:
    master_p = data_dir / OUT_MASTER_CSV.name
    dec_p = data_dir / OUT_DECISIONS_CSV.name
    prog_p = data_dir / OUT_PROGRESS_CSV.name
    audit_p = data_dir / OUT_AUDIT_LOG_CSV.name

    master = read_csv_rows(master_p)
    decisions = read_csv_rows(dec_p) if dec_p.is_file() else []
    dec_by_id = {r["candidate_id"]: r for r in decisions}
    progress = read_csv_rows(prog_p) if prog_p.is_file() else []
    audit = read_csv_rows(audit_p) if audit_p.is_file() else []

    items = []
    for r in master:
        cid = r["candidate_id"]
        d = dec_by_id.get(cid, {})
        item = dict(r)
        if d:
            item["human_decision"] = d.get("human_decision", "")
            item["reviewer_name"] = d.get("reviewer_name", "")
            item["reviewer_notes"] = d.get("reviewer_notes", "")
            item["reviewed_at"] = d.get("reviewed_at", "")
        items.append(item)

    return {
        "items": items,
        "class_progress": progress,
        "audit_tail": audit[-30:][::-1],
        "priority_order": PRIORITY_REVIEW_ORDER,
    }


def save_decision(data_dir: Path, payload: dict) -> tuple[int, dict]:
    cid = str(payload.get("candidate_id") or "").strip()
    new_dec = str(payload.get("human_decision") or "").strip().upper()
    reviewer = str(payload.get("reviewer_name") or "").strip()
    notes = str(payload.get("reviewer_notes") or "").strip()

    if not cid or new_dec not in ALLOWED_DECISIONS:
        return 400, {"error": "Invalid candidate_id or decision (must be KEEP, FLAG, or REJECT)"}
    if not reviewer:
        return 400, {"error": "Reviewer name is required"}

    master_p = data_dir / OUT_MASTER_CSV.name
    dec_p = data_dir / OUT_DECISIONS_CSV.name
    audit_p = data_dir / OUT_AUDIT_LOG_CSV.name
    prog_p = data_dir / OUT_PROGRESS_CSV.name

    with LOCK:
        master = read_csv_rows(master_p)
        by_cid = {r["candidate_id"]: r for r in master}
        if cid not in by_cid:
            return 404, {"error": f"Candidate not found: {cid}"}
        m_row = by_cid[cid]

        # Enforce hard license/duplicate protection against accidental KEEP
        if new_dec == "KEEP" and (
            m_row["eligibility_precheck"].startswith("DUPLICATE_EXCLUSION")
            or m_row["eligibility_precheck"] == "LICENSE_PROVENANCE_EXCLUSION"
        ):
            return 409, {"error": f"Blocked: candidate has hard precheck exclusion ({m_row['eligibility_precheck']})"}

        existing_decs = read_csv_rows(dec_p) if dec_p.is_file() else []
        dec_map = {r["candidate_id"]: r for r in existing_decs}
        prev = dec_map.get(cid, {})
        prev_dec = prev.get("human_decision", "")

        # Prevent accidental duplicate submission when decision & notes match
        if prev_dec == new_dec and prev.get("reviewer_notes", "") == notes and prev.get("reviewer_name", "") == reviewer:
            return 200, {"status": "NO_OP_DUPLICATE_PREVENTED", "candidate_id": cid, "human_decision": new_dec}

        ts = now_iso()
        new_rec = {
            "candidate_id": cid,
            "food_label": m_row["food_label"],
            "filename": m_row["filename"],
            "source_stage": m_row["source_stage"],
            "existing_decision": m_row["existing_decision"],
            "human_decision": new_dec,
            "reviewer_name": reviewer,
            "reviewer_notes": notes,
            "reviewed_at": ts,
        }
        dec_map[cid] = new_rec
        ordered_decs = [dec_map[r["candidate_id"]] for r in master if r["candidate_id"] in dec_map]
        write_csv_rows(
            dec_p,
            ["candidate_id", "food_label", "filename", "source_stage", "existing_decision", "human_decision", "reviewer_name", "reviewer_notes", "reviewed_at"],
            ordered_decs,
        )

        # Append immutable audit log entry
        audit_rows = read_csv_rows(audit_p) if audit_p.is_file() else []
        audit_rows.append({
            "timestamp": ts,
            "candidate_id": cid,
            "food_label": m_row["food_label"],
            "previous_decision": prev_dec or m_row["existing_decision"],
            "new_decision": new_dec,
            "reviewer_name": reviewer,
            "reviewer_notes": notes,
            "action_type": "UPDATE_DECISION" if prev_dec else "INITIAL_DECISION",
        })
        write_csv_rows(
            audit_p,
            ["timestamp", "candidate_id", "food_label", "previous_decision", "new_decision", "reviewer_name", "reviewer_notes", "action_type"],
            audit_rows,
        )

        # Update master queue view & recalculate live class progress
        m_row["human_decision"] = new_dec
        m_row["reviewer_name"] = reviewer
        m_row["reviewer_notes"] = notes
        m_row["reviewed_at"] = ts
        write_csv_rows(master_p, list(master[0].keys()), master)

        new_keep_c = Counter(r["food_label"] for r in ordered_decs if r["human_decision"] == "KEEP")
        new_flag_c = Counter(r["food_label"] for r in ordered_decs if r["human_decision"] == "FLAG")
        new_rej_c = Counter(r["food_label"] for r in ordered_decs if r["human_decision"] == "REJECT")
        pending_left_c = Counter(
            r["food_label"] for r in master if r["candidate_id"] not in dec_map
        )

        prog = read_csv_rows(prog_p)
        for pr in prog:
            cat = pr["food_label"]
            if pr["scope_status"].startswith("ARCHIVED"):
                continue
            hist_k = int(pr["historical_eligible_keep"])
            nk = new_keep_c[cat]
            tot_k = hist_k + nk
            pr["new_human_keep"] = str(nk)
            pr["total_eligible_keep"] = str(tot_k)
            pr["flag_count"] = str(new_flag_c[cat])
            pr["reject_count"] = str(new_rej_c[cat])
            pr["pending_count"] = str(pending_left_c[cat])
            pr["passes_50_keep_gate"] = "YES" if tot_k >= MIN_KEEP_TARGET else "NO"
            pr["shortage_to_50"] = str(max(0, MIN_KEEP_TARGET - tot_k))
        write_csv_rows(prog_p, list(prog[0].keys()), prog)

    return 200, {"status": "SAVED", "candidate_id": cid, "human_decision": new_dec, "state": load_state(data_dir)}


def make_handler(data_dir: Path, ui_dir: Path):
    master_paths = {r["candidate_id"]: Path(r["local_image_path"]) for r in read_csv_rows(data_dir / OUT_MASTER_CSV.name)}

    class ReviewHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _send_json(self, code: int, obj: dict) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                html = (ui_dir / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if parsed.path == "/api/state":
                self._send_json(200, load_state(data_dir))
                return
            if parsed.path == "/image":
                qs = urllib.parse.parse_qs(parsed.query)
                cid = (qs.get("candidate_id") or [""])[0]
                img_p = master_paths.get(cid)
                if not img_p or not img_p.is_file():
                    self.send_error(404, "Image not found")
                    return
                ctype = mimetypes.guess_type(str(img_p))[0] or "image/jpeg"
                raw = img_p.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_error(404, "Not found")

        def do_POST(self):
            if self.path == "/api/decision":
                ln = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(ln)
                try:
                    payload = json.loads(body.decode("utf-8"))
                except Exception:
                    self._send_json(400, {"error": "Invalid JSON"})
                    return
                code, res = save_decision(data_dir, payload)
                self._send_json(code, res)
                return
            self.send_error(404, "Not found")

    return ReviewHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="NutriScan Stage 2.37 Local Human Review Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8737)
    args = parser.parse_args()

    handler = make_handler(S37_ROOT, UI_DIR)
    srv = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"NutriScan Stage 2.37 Review UI running at http://{args.host}:{args.port}/", flush=True)
    print("Press Ctrl+C to stop cleanly. All decisions are saved incrementally.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped cleanly.", flush=True)
        srv.server_close()


if __name__ == "__main__":
    main()
