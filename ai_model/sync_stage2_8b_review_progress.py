from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DEFAULT_WORKFLOW_DIR = (
    BASE_DIR
    / "dataset"
    / "image_recognition_v1"
    / "reports"
    / "stage2_8a_human_review_workflow_v1"
)

PRIORITY_ORDER = [
    "dabeli",
    "dal",
    "naan",
    "biryani",
    "kofta",
    "pakora",
    "pani_puri",
    "paneer_dish",
    "kathi_roll",
    "chole_bhature",
    "dhokla",
    "dosa",
    "jalebi",
    "pav_bhaji",
    "vada_pav",
]

VALID_DECISIONS = {"pending", "KEEP", "FLAG", "REJECT"}

V2_WORKSHEET_COLS = [
    "priority_order",
    "review_order",
    "food_label",
    "filename",
    "original_image_path",
    "relative_image_path",
    "contact_sheet_path",
    "antigravity_recommendation",
    "recommendation_reason",
    "human_final_decision",
    "human_reason",
    "reviewer_status",
    "original_source_url",
    "creator_or_attribution",
    "license",
    "sha256",
    "decision_source",
    "last_updated_at",
]

STATE_BLOCK_RE = re.compile(
    r"// __STAGE2_8B_SAVED_STATE_START__.*?// __STAGE2_8B_SAVED_STATE_END__",
    re.DOTALL,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def now_epoch_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv_rows(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})


def normalize_decision(raw: str | None) -> str:
    val = (raw or "").strip()
    if not val or val.lower() == "pending":
        return "pending"
    up = val.upper()
    if up in {"KEEP", "FLAG", "REJECT"}:
        return up
    raise ValueError(f"Invalid human_final_decision {raw!r}; expected pending, KEEP, FLAG, or REJECT")


def normalize_row(row: dict[str, str]) -> dict[str, str]:
    dec = normalize_decision(row.get("human_final_decision"))
    status = "pending" if dec == "pending" else "confirmed"
    out = {k: str(row.get(k, "") or "") for k in V2_WORKSHEET_COLS}
    out["human_final_decision"] = dec
    out["human_reason"] = out["human_reason"].strip()
    out["reviewer_status"] = status
    if dec == "pending":
        out["decision_source"] = ""
        out["last_updated_at"] = ""
    return out


def create_non_overwriting_backup(workflow_dir: Path, reason_tag: str = "manual_sync") -> Path:
    """Create a new backup snapshot of worksheets_v2 and progress v2 without ever overwriting an existing backup."""
    backups_dir = workflow_dir / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)

    safe_tag = re.sub(r"[^a-zA-Z0-9_-]+", "_", reason_tag).strip("_") or "sync"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = backups_dir / f"backup_{stamp}_{safe_tag}"
    suffix = 1
    while candidate.exists():
        candidate = backups_dir / f"backup_{stamp}_{safe_tag}_{suffix:02d}"
        suffix += 1

    # Strict non-overwriting mkdir (raises FileExistsError on race)
    candidate.mkdir(parents=False, exist_ok=False)

    w2_dir = workflow_dir / "worksheets_v2"
    p_dir = workflow_dir / "progress"
    if w2_dir.exists():
        shutil.copytree(w2_dir, candidate / "worksheets_v2")
    if p_dir.exists():
        p_bak = candidate / "progress"
        p_bak.mkdir(parents=True, exist_ok=False)
        for name in ("category_wise_progress_v2.csv", "stage2_8b_category_progress_report_v2.txt"):
            src = p_dir / name
            if src.exists():
                shutil.copy2(src, p_bak / name)
    return candidate


def validate_all_554_rows(rows: list[dict[str, str]]) -> None:
    if len(rows) != 554:
        raise ValueError(f"Expected 554 total rows, found {len(rows)}")
    fns = [r["filename"] for r in rows]
    if len(set(fns)) != 554:
        raise ValueError(f"Duplicate filenames detected: {len(fns)} rows vs {len(set(fns))} unique")
    paths = [r["original_image_path"] for r in rows]
    if len(set(paths)) != 554:
        raise ValueError("Duplicate original_image_path detected")
    for r in rows:
        dec = r["human_final_decision"]
        if dec not in VALID_DECISIONS:
            raise ValueError(f"Invalid decision for {r['filename']}: {dec}")
        expected_status = "pending" if dec == "pending" else "confirmed"
        if r["reviewer_status"] != expected_status:
            raise ValueError(f"Status mismatch for {r['filename']}: {r['reviewer_status']} != {expected_status}")
        if not Path(r["original_image_path"]).exists():
            raise FileNotFoundError(f"Image missing on disk: {r['original_image_path']}")


def load_v2_combined_rows(workflow_dir: Path) -> list[dict[str, str]]:
    all_csv = workflow_dir / "worksheets_v2" / "00_all_554_working_review_v2.csv"
    rows = [normalize_row(r) for r in read_csv_rows(all_csv)]
    validate_all_554_rows(rows)
    return rows


def apply_updates(
    base_rows: list[dict[str, str]],
    updates_by_fn: dict[str, tuple[str, str]],
    source_label: str,
    allow_reset_pending: bool = False,
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Apply decision/reason updates without letting a blank/pending entry erase a confirmed decision unless requested."""
    ts = now_iso()
    stats = Counter()
    merged: list[dict[str, str]] = []
    for row in base_rows:
        cur = dict(row)
        fn = cur["filename"]
        if fn in updates_by_fn:
            new_dec_raw, new_reason_raw = updates_by_fn[fn]
            new_dec = normalize_decision(new_dec_raw)
            new_reason = (new_reason_raw or "").strip()

            if cur["human_final_decision"] != "pending" and new_dec == "pending" and not allow_reset_pending:
                # Protect confirmed decisions against accidental overwrite by pending rows
                stats["protected_confirmed_preserved"] += 1
            elif new_dec != cur["human_final_decision"] or new_reason != cur["human_reason"]:
                cur["human_final_decision"] = new_dec
                cur["human_reason"] = new_reason
                cur["reviewer_status"] = "pending" if new_dec == "pending" else "confirmed"
                if new_dec == "pending":
                    cur["decision_source"] = ""
                    cur["last_updated_at"] = ""
                    stats["reset_to_pending"] += 1
                else:
                    cur["decision_source"] = source_label
                    cur["last_updated_at"] = ts
                    stats["updated"] += 1
            else:
                stats["unchanged"] += 1
        merged.append(cur)
    validate_all_554_rows(merged)
    return merged, dict(stats)


def collect_category_csv_updates(workflow_dir: Path, only_csv: Path | None = None) -> dict[str, tuple[str, str]]:
    """Read category CSV(s) or an imported CSV and return {filename: (decision, reason)}."""
    updates: dict[str, tuple[str, str]] = {}
    if only_csv is not None:
        csv_paths = [only_csv]
    else:
        w2_dir = workflow_dir / "worksheets_v2"
        csv_paths = [w2_dir / f"{i:02d}_{cat}_review_v2.csv" for i, cat in enumerate(PRIORITY_ORDER, start=1)]

    for p in csv_paths:
        if not p.exists():
            raise FileNotFoundError(f"CSV worksheet not found: {p}")
        for r in read_csv_rows(p):
            fn = (r.get("filename") or "").strip()
            if not fn:
                continue
            updates[fn] = (r.get("human_final_decision", "pending"), r.get("human_reason", ""))
    return updates


def collect_json_updates(json_path: Path) -> dict[str, tuple[str, str]]:
    data: Any = json.loads(json_path.read_text(encoding="utf-8"))
    updates: dict[str, tuple[str, str]] = {}
    if isinstance(data, dict) and "decisions" in data and isinstance(data["decisions"], dict):
        items = data["decisions"]
    elif isinstance(data, dict):
        items = data
    elif isinstance(data, list):
        items = {str(x["filename"]): x for x in data if isinstance(x, dict) and "filename" in x}
    else:
        raise ValueError(f"Unsupported JSON decision structure in {json_path}")

    for fn, val in items.items():
        if isinstance(val, dict):
            dec = val.get("human_final_decision") or val.get("decision") or val.get("d") or "pending"
            reason = val.get("human_reason") or val.get("reason") or val.get("r") or ""
        elif isinstance(val, str):
            dec = val
            reason = ""
        else:
            raise ValueError(f"Invalid entry for {fn} in {json_path}")
        updates[str(fn)] = (str(dec), str(reason))
    return updates


def build_progress_summary(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    by_cat: dict[str, list[dict[str, str]]] = {cat: [] for cat in PRIORITY_ORDER}
    for r in rows:
        by_cat[r["food_label"]].append(r)

    prog_rows: list[dict[str, str]] = []
    totals = Counter()
    rec_totals = Counter()

    for prio_idx, cat in enumerate(PRIORITY_ORDER, start=1):
        c_rows = by_cat[cat]
        total = len(c_rows)
        rec_c = Counter(r["antigravity_recommendation"] for r in c_rows)
        hum_c = Counter(r["human_final_decision"] for r in c_rows)
        reviewed = total - hum_c["pending"]
        pct = (100.0 * reviewed / total) if total else 0.0

        totals["total"] += total
        totals["reviewed"] += reviewed
        totals["pending"] += hum_c["pending"]
        totals["KEEP"] += hum_c["KEEP"]
        totals["FLAG"] += hum_c["FLAG"]
        totals["REJECT"] += hum_c["REJECT"]
        rec_totals["KEEP"] += rec_c["KEEP"]
        rec_totals["FLAG"] += rec_c["FLAG"]
        rec_totals["REJECT"] += rec_c["REJECT"]

        prog_rows.append(
            {
                "priority_order": f"{prio_idx:02d}",
                "food_label": cat,
                "total_images": str(total),
                "reviewed_count": str(reviewed),
                "pending_count": str(hum_c["pending"]),
                "human_keep": str(hum_c["KEEP"]),
                "human_flag": str(hum_c["FLAG"]),
                "human_reject": str(hum_c["REJECT"]),
                "percent_complete": f"{pct:.1f}%",
                "rec_keep": str(rec_c["KEEP"]),
                "rec_flag": str(rec_c["FLAG"]),
                "rec_reject": str(rec_c["REJECT"]),
                "worksheet_csv": f"worksheets_v2/{prio_idx:02d}_{cat}_review_v2.csv",
                "visual_review_html": f"visual_review/{prio_idx:02d}_{cat}_visual_review_v2.html",
            }
        )

    overall_pct = (100.0 * totals["reviewed"] / totals["total"]) if totals["total"] else 0.0
    summary = {
        "total_images": totals["total"],
        "reviewed_count": totals["reviewed"],
        "pending_count": totals["pending"],
        "human_keep": totals["KEEP"],
        "human_flag": totals["FLAG"],
        "human_reject": totals["REJECT"],
        "rec_keep": rec_totals["KEEP"],
        "rec_flag": rec_totals["FLAG"],
        "rec_reject": rec_totals["REJECT"],
        "overall_percent": f"{overall_pct:.1f}%",
        "generated_at": now_iso(),
    }
    return prog_rows, summary


def write_v2_worksheets_and_progress(workflow_dir: Path, rows: list[dict[str, str]]) -> dict[str, Any]:
    w2_dir = workflow_dir / "worksheets_v2"
    p_dir = workflow_dir / "progress"
    w2_dir.mkdir(parents=True, exist_ok=True)
    p_dir.mkdir(parents=True, exist_ok=True)

    by_cat: dict[str, list[dict[str, str]]] = {cat: [] for cat in PRIORITY_ORDER}
    for r in rows:
        by_cat[r["food_label"]].append(r)

    ordered_all: list[dict[str, str]] = []
    for prio_idx, cat in enumerate(PRIORITY_ORDER, start=1):
        c_rows = by_cat[cat]
        for idx, r in enumerate(c_rows, start=1):
            r["priority_order"] = f"{prio_idx:02d}"
            r["review_order"] = f"{idx:02d}"
            ordered_all.append(r)
        write_csv_rows(w2_dir / f"{prio_idx:02d}_{cat}_review_v2.csv", V2_WORKSHEET_COLS, c_rows)

    write_csv_rows(w2_dir / "00_all_554_working_review_v2.csv", V2_WORKSHEET_COLS, ordered_all)

    prog_rows, summary = build_progress_summary(ordered_all)
    prog_cols = list(prog_rows[0].keys())
    write_csv_rows(p_dir / "category_wise_progress_v2.csv", prog_cols, prog_rows)

    txt_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.8B: Regenerable Category-Wise Review Progress Report (v2)",
        "==========================================================================================",
        "",
        f"- Generated at               : {summary['generated_at']}",
        f"- Total unique image records : {summary['total_images']} (across 15 categories)",
        f"- Human reviewed count       : {summary['reviewed_count']} / {summary['total_images']} ({summary['overall_percent']})",
        f"- Human pending count        : {summary['pending_count']} / {summary['total_images']}",
        f"- Human KEEP / FLAG / REJECT : KEEP={summary['human_keep']}, FLAG={summary['human_flag']}, REJECT={summary['human_reject']}",
        f"- Antigravity reference recs : KEEP={summary['rec_keep']}, FLAG={summary['rec_flag']}, REJECT={summary['rec_reject']}",
        "",
        "Order | Category         | Total | Reviewed | Pending | KEEP | FLAG | REJECT | Progress | Rec(K/F/R)",
        "------+------------------+-------+----------+---------+------+------+--------+----------+-----------",
    ]
    for pr in prog_rows:
        rec_str = f"{pr['rec_keep']}/{pr['rec_flag']}/{pr['rec_reject']}"
        txt_lines.append(
            f"  {pr['priority_order']}  | {pr['food_label']:16s} | {int(pr['total_images']):5d} | "
            f"{int(pr['reviewed_count']):8d} | {int(pr['pending_count']):7d} | "
            f"{int(pr['human_keep']):4d} | {int(pr['human_flag']):4d} | {int(pr['human_reject']):6d} | "
            f"{pr['percent_complete']:>8s} | {rec_str}"
        )
    txt_lines.append("")
    prog_txt_path = p_dir / "stage2_8b_category_progress_report_v2.txt"
    prog_txt_path.write_text("\n".join(txt_lines), encoding="utf-8")

    # Sync latest confirmed decisions directly into v2 HTML files so reopening preserves state
    sync_html_embedded_state(workflow_dir, ordered_all)

    return {
        "summary": summary,
        "progress_csv": str(p_dir / "category_wise_progress_v2.csv"),
        "progress_txt": str(prog_txt_path),
    }


def make_embedded_state_js(rows: list[dict[str, str]]) -> str:
    state_map = {
        r["filename"]: {
            "d": r["human_final_decision"],
            "r": r["human_reason"],
            "s": r["reviewer_status"],
            "cat": r["food_label"],
        }
        for r in rows
    }
    payload = {
        "generatedAtIso": now_iso(),
        "generatedAtMs": now_epoch_ms(),
        "decisions": state_map,
    }
    return (
        "// __STAGE2_8B_SAVED_STATE_START__\n"
        f"const SAVED_DISK_STATE = {json.dumps(payload, ensure_ascii=False)};\n"
        "// __STAGE2_8B_SAVED_STATE_END__"
    )


def sync_html_embedded_state(workflow_dir: Path, rows: list[dict[str, str]]) -> int:
    visual_dir = workflow_dir / "visual_review"
    if not visual_dir.exists():
        return 0
    block = make_embedded_state_js(rows)
    targets = [visual_dir / "00_review_dashboard_v2.html"] + [
        visual_dir / f"{i:02d}_{cat}_visual_review_v2.html" for i, cat in enumerate(PRIORITY_ORDER, start=1)
    ]
    updated_count = 0
    for hp in targets:
        if not hp.exists():
            continue
        text = hp.read_text(encoding="utf-8")
        if STATE_BLOCK_RE.search(text):
            new_text = STATE_BLOCK_RE.sub(lambda _m: block, text, count=1)
            hp.write_text(new_text, encoding="utf-8")
            updated_count += 1
    return updated_count


def run_sync(
    workflow_dir: Path,
    import_csv: Path | None = None,
    import_json: Path | None = None,
    from_category_csvs: bool = False,
    allow_reset_pending: bool = False,
    no_backup: bool = False,
    reason_tag: str = "progress_sync",
) -> dict[str, Any]:
    base_rows = load_v2_combined_rows(workflow_dir)

    updates: dict[str, tuple[str, str]] = {}
    source_label = "combined_csv_refresh"
    if import_json is not None:
        updates = collect_json_updates(import_json)
        source_label = f"html_json:{import_json.name}"
    elif import_csv is not None:
        updates = collect_category_csv_updates(workflow_dir, only_csv=import_csv)
        source_label = f"csv_import:{import_csv.name}"
    elif from_category_csvs:
        updates = collect_category_csv_updates(workflow_dir, only_csv=None)
        source_label = "category_csvs_merge"

    backup_path: Path | None = None
    if updates and not no_backup:
        backup_path = create_non_overwriting_backup(workflow_dir, reason_tag=reason_tag)

    if updates:
        merged_rows, merge_stats = apply_updates(
            base_rows,
            updates,
            source_label=source_label,
            allow_reset_pending=allow_reset_pending,
        )
    else:
        merged_rows, merge_stats = base_rows, {"unchanged": len(base_rows)}

    result = write_v2_worksheets_and_progress(workflow_dir, merged_rows)
    result["merge_stats"] = merge_stats
    result["backup_path"] = str(backup_path) if backup_path else None
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="NutriScan Stage 2.8B: Safe backup, sync, and regenerable progress tracking for v2 human review files."
    )
    parser.add_argument("--workflow-dir", type=Path, default=DEFAULT_WORKFLOW_DIR)
    parser.add_argument("--import-json", type=Path, default=None, help="Import decisions JSON exported from HTML dashboard/pages.")
    parser.add_argument("--import-csv", type=Path, default=None, help="Import decisions from a single edited v2 CSV file.")
    parser.add_argument(
        "--from-category-csvs",
        action="store_true",
        help="Merge edits from all 15 category CSVs in worksheets_v2/ into the combined CSV and progress report.",
    )
    parser.add_argument(
        "--allow-reset-pending",
        action="store_true",
        help="Allow 'pending' rows in an imported file to reset an already confirmed decision back to pending.",
    )
    parser.add_argument("--reason-tag", type=str, default="sync", help="Label appended to backup folder name.")
    args = parser.parse_args()

    res = run_sync(
        workflow_dir=args.workflow_dir,
        import_csv=args.import_csv,
        import_json=args.import_json,
        from_category_csvs=args.from_category_csvs,
        allow_reset_pending=args.allow_reset_pending,
        reason_tag=args.reason_tag,
    )
    print(f"Backup created : {res['backup_path']}")
    print(f"Merge stats    : {res['merge_stats']}")
    print(f"Progress summary: {res['summary']}")
    print(f"Updated report : {res['progress_txt']}")
    print("STAGE2_8B_SYNC_OK")


if __name__ == "__main__":
    main()
