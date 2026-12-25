from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
SUPP_DIR = BASE_DIR / "dataset" / "image_recognition_v1" / "supplemental_v1"
V1_REVIEW_CSV = SUPP_DIR / "human_review_supplemental_v1.csv"
V2_REVIEW_CSV = SUPP_DIR / "human_review_supplemental_v2.csv"
V2_PROGRESS_CSV = SUPP_DIR / "progress" / "supplemental_progress_v2.csv"
V2_BACKUPS_DIR = SUPP_DIR / "backups"
SUPP_VISUAL_DIR = SUPP_DIR / "visual_review"

TARGET_CATS = ["dal", "naan", "dabeli", "kofta", "pakora", "kathi_roll", "biryani"]
VALID_DECISIONS = {"pending", "KEEP", "FLAG", "REJECT"}

V2_SUPP_COLS = [
    "food_label",
    "filename",
    "relative_path_from_supp",
    "local_image_path",
    "original_commons_filename",
    "original_source_url",
    "creator_or_attribution",
    "license",
    "license_url",
    "image_width",
    "image_height",
    "blur_score",
    "duplicate_check_status",
    "suggested_review_reason",
    "human_final_decision",
    "human_reason",
    "reviewer_status",
    "decision_source",
    "last_updated_at",
]

STATE_BLOCK_RE = re.compile(
    r"// __STAGE2_11_SUPP_STATE_START__.*?// __STAGE2_11_SUPP_STATE_END__",
    re.DOTALL,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv_rows(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def normalize_decision(raw: str | None) -> str:
    val = (raw or "").strip()
    if not val or val.lower() == "pending":
        return "pending"
    up = val.upper()
    if up in {"KEEP", "FLAG", "REJECT"}:
        return up
    raise ValueError(f"Invalid decision {raw!r}; expected pending, KEEP, FLAG, or REJECT")


def normalize_row(r: dict[str, str]) -> dict[str, str]:
    dec = normalize_decision(r.get("human_final_decision"))
    out = {k: str(r.get(k, "") or "") for k in V2_SUPP_COLS}
    out["human_final_decision"] = dec
    out["human_reason"] = out["human_reason"].strip()
    out["reviewer_status"] = "pending" if dec == "pending" else "confirmed"
    if dec == "pending":
        out["decision_source"] = ""
        out["last_updated_at"] = ""
    return out


def create_backup(supp_dir: Path, tag: str = "supp_sync") -> Path:
    bak_root = supp_dir / "backups"
    bak_root.mkdir(parents=True, exist_ok=True)
    safe_tag = re.sub(r"[^a-zA-Z0-9_-]+", "_", tag).strip("_") or "sync"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    cand = bak_root / f"backup_{stamp}_{safe_tag}"
    idx = 1
    while cand.exists():
        cand = bak_root / f"backup_{stamp}_{safe_tag}_{idx:02d}"
        idx += 1
    cand.mkdir(parents=False, exist_ok=False)
    v2_csv = supp_dir / "human_review_supplemental_v2.csv"
    if v2_csv.exists():
        shutil.copy2(v2_csv, cand / v2_csv.name)
    prog_csv = supp_dir / "progress" / "supplemental_progress_v2.csv"
    if prog_csv.exists():
        shutil.copy2(prog_csv, cand / prog_csv.name)
    return cand


def make_embedded_state_js(rows: list[dict[str, str]]) -> str:
    decisions = {
        r["filename"]: {
            "d": r["human_final_decision"],
            "r": r["human_reason"],
            "s": r["reviewer_status"],
            "cat": r["food_label"],
        }
        for r in rows
    }
    payload = {
        "schemaVersion": "stage2_11_supp_v2",
        "generatedAtIso": now_iso(),
        "generatedAtMs": now_ms(),
        "totalCandidates": len(rows),
        "decisions": decisions,
    }
    return (
        "// __STAGE2_11_SUPP_STATE_START__\n"
        f"const SAVED_DISK_STATE = {json.dumps(payload, ensure_ascii=False)};\n"
        "// __STAGE2_11_SUPP_STATE_END__"
    )


def embed_state_into_v2_html(supp_dir: Path, rows: list[dict[str, str]]) -> int:
    vis_dir = supp_dir / "visual_review"
    if not vis_dir.exists():
        return 0
    block = make_embedded_state_js(rows)
    targets = [vis_dir / "00_supplemental_dashboard_v2.html"] + [
        vis_dir / f"{cat}_review_v2.html" for cat in TARGET_CATS
    ]
    count = 0
    for hp in targets:
        if not hp.exists():
            continue
        text = hp.read_text(encoding="utf-8")
        if STATE_BLOCK_RE.search(text):
            new_text = STATE_BLOCK_RE.sub(lambda _m: block, text, count=1)
            hp.write_text(new_text, encoding="utf-8")
            count += 1
    return count


def compute_and_write_progress(supp_dir: Path, rows: list[dict[str, str]]) -> dict[str, Any]:
    by_cat: dict[str, list[dict[str, str]]] = {c: [] for c in TARGET_CATS}
    for r in rows:
        by_cat[r["food_label"]].append(r)

    prog_rows: list[dict[str, str]] = []
    tot_c = Counter()
    for c in TARGET_CATS:
        c_rows = by_cat[c]
        hc = Counter(x["human_final_decision"] for x in c_rows)
        rev = len(c_rows) - hc["pending"]
        pct = (100.0 * rev / len(c_rows)) if c_rows else 0.0
        tot_c["total"] += len(c_rows)
        tot_c["reviewed"] += rev
        tot_c["pending"] += hc["pending"]
        tot_c["KEEP"] += hc["KEEP"]
        tot_c["FLAG"] += hc["FLAG"]
        tot_c["REJECT"] += hc["REJECT"]
        prog_rows.append(
            {
                "food_label": c,
                "collected_total": str(len(c_rows)),
                "reviewed_count": str(rev),
                "pending_count": str(hc["pending"]),
                "human_keep": str(hc["KEEP"]),
                "human_flag": str(hc["FLAG"]),
                "human_reject": str(hc["REJECT"]),
                "percent_complete": f"{pct:.1f}%",
            }
        )

    write_csv_rows(supp_dir / "progress" / "supplemental_progress_v2.csv", list(prog_rows[0].keys()), prog_rows)
    return {
        "total": tot_c["total"],
        "reviewed": tot_c["reviewed"],
        "pending": tot_c["pending"],
        "KEEP": tot_c["KEEP"],
        "FLAG": tot_c["FLAG"],
        "REJECT": tot_c["REJECT"],
    }


def collect_json_updates(json_path: Path) -> dict[str, tuple[str, str]]:
    data: Any = json.loads(json_path.read_text(encoding="utf-8"))
    items = data["decisions"] if isinstance(data, dict) and isinstance(data.get("decisions"), dict) else data
    if not isinstance(items, dict):
        raise ValueError(f"Unsupported JSON decision format in {json_path}")
    out: dict[str, tuple[str, str]] = {}
    for fn, v in items.items():
        if isinstance(v, dict):
            d = v.get("human_final_decision") or v.get("decision") or v.get("d") or "pending"
            r = v.get("human_reason") or v.get("reason") or v.get("r") or ""
        elif isinstance(v, str):
            d, r = v, ""
        else:
            raise ValueError(f"Invalid entry for {fn}")
        out[str(fn)] = (str(d), str(r))
    return out


def sync_supplemental_reviews(
    supp_dir: Path = SUPP_DIR,
    import_json: Path | None = None,
    import_csv: Path | None = None,
    force_overwrite_conflicts: bool = False,
    allow_reset_pending: bool = False,
    reason_tag: str = "sync",
) -> dict[str, Any]:
    v2_csv = supp_dir / "human_review_supplemental_v2.csv"
    base_rows = [normalize_row(r) for r in read_csv_rows(v2_csv)]

    updates: dict[str, tuple[str, str]] = {}
    src_lbl = "v2_csv_refresh"
    if import_json is not None:
        updates = collect_json_updates(import_json)
        src_lbl = f"html_json:{import_json.name}"
    elif import_csv is not None:
        updates = {
            r["filename"]: (r.get("human_final_decision", "pending"), r.get("human_reason", ""))
            for r in read_csv_rows(import_csv)
            if (r.get("filename") or "").strip()
        }
        src_lbl = f"csv_import:{import_csv.name}"

    conflicts: list[dict[str, str]] = []
    if updates:
        for r in base_rows:
            fn = r["filename"]
            if fn not in updates:
                continue
            new_d = normalize_decision(updates[fn][0])
            cur_d = r["human_final_decision"]
            if cur_d != "pending" and new_d != "pending" and new_d != cur_d and not force_overwrite_conflicts:
                conflicts.append({"filename": fn, "existing": cur_d, "incoming": new_d})
        if conflicts:
            raise RuntimeError(
                f"Conflicting decisions detected ({len(conflicts)} items, e.g. {conflicts[:5]}). "
                "Resolve conflicts or re-run with --force-overwrite-conflicts."
            )

    bak_path: Path | None = None
    if updates:
        bak_path = create_backup(supp_dir, tag=reason_tag)

    ts = now_iso()
    stats = Counter()
    merged: list[dict[str, str]] = []
    for r in base_rows:
        cur = dict(r)
        fn = cur["filename"]
        if fn in updates:
            nd = normalize_decision(updates[fn][0])
            nr = (updates[fn][1] or "").strip()
            if cur["human_final_decision"] != "pending" and nd == "pending" and not allow_reset_pending:
                stats["protected_confirmed_preserved"] += 1
            elif nd != cur["human_final_decision"] or nr != cur["human_reason"]:
                cur["human_final_decision"] = nd
                cur["human_reason"] = nr
                cur["reviewer_status"] = "pending" if nd == "pending" else "confirmed"
                if nd == "pending":
                    cur["decision_source"] = ""
                    cur["last_updated_at"] = ""
                    stats["reset_to_pending"] += 1
                else:
                    cur["decision_source"] = src_lbl
                    cur["last_updated_at"] = ts
                    stats["updated"] += 1
            else:
                stats["unchanged"] += 1
        merged.append(cur)

    write_csv_rows(v2_csv, V2_SUPP_COLS, merged)
    summary = compute_and_write_progress(supp_dir, merged)
    embedded_files = embed_state_into_v2_html(supp_dir, merged)
    return {
        "backup_path": str(bak_path) if bak_path else None,
        "merge_stats": dict(stats),
        "summary": summary,
        "embedded_html_files": embedded_files,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Safe backup and sync for Stage 2.11 supplemental human review v2.")
    parser.add_argument("--supp-dir", type=Path, default=SUPP_DIR)
    parser.add_argument("--import-json", type=Path, default=None)
    parser.add_argument("--import-csv", type=Path, default=None)
    parser.add_argument("--force-overwrite-conflicts", action="store_true")
    parser.add_argument("--allow-reset-pending", action="store_true")
    parser.add_argument("--reason-tag", type=str, default="manual_sync")
    args = parser.parse_args()

    res = sync_supplemental_reviews(
        supp_dir=args.supp_dir,
        import_json=args.import_json,
        import_csv=args.import_csv,
        force_overwrite_conflicts=args.force_overwrite_conflicts,
        allow_reset_pending=args.allow_reset_pending,
        reason_tag=args.reason_tag,
    )
    print(json.dumps(res, indent=2))
    print("STAGE2_11_SUPP_SYNC_OK")


if __name__ == "__main__":
    main()
