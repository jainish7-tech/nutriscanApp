from __future__ import annotations

import csv
import hashlib
import re
from collections import Counter
from pathlib import Path
from PIL import Image


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

IN_V3_WORKING_CSV = REPORTS_DIR / "dabeli_human_review_v3_working.csv"
IN_INSPECTION_TXT = REPORTS_DIR / "stage2_6a_dabeli_image_by_image_inspection_v1.txt"

OUT_V4_CSV = REPORTS_DIR / "dabeli_human_review_v4_final_decisions.csv"
OUT_VALIDATION_TXT = REPORTS_DIR / "stage2_6b_dabeli_v4_final_decisions_validation_v1.txt"

EXPECTED_KEEP = {
    "dabeli_0001.jpg",
    "dabeli_0002.jpg",
    "dabeli_0003.jpg",
    "dabeli_0006.jpg",
    "dabeli_0008.jpg",
    "dabeli_0010.jpg",
    "dabeli_0024.jpg",
}
EXPECTED_FLAG = {
    "dabeli_0005.jpg",
    "dabeli_0007.jpg",
    "dabeli_0009.jpg",
    "dabeli_0014.jpg",
    "dabeli_0016.jpg",
    "dabeli_0017.jpg",
    "dabeli_0018.jpg",
    "dabeli_0019.jpg",
    "dabeli_0025.jpg",
    "dabeli_0026.jpg",
    "dabeli_0027.jpg",
    "dabeli_0028.jpg",
}
EXPECTED_REJECT = {
    "dabeli_0004.jpg",
    "dabeli_0011.jpg",
    "dabeli_0012.jpg",
    "dabeli_0013.jpg",
    "dabeli_0015.jpg",
    "dabeli_0020.jpg",
    "dabeli_0021.jpg",
    "dabeli_0022.jpg",
    "dabeli_0023.jpg",
    *{f"dabeli_{i:04d}.jpg" for i in range(29, 49)},
}

PROTECTED_BASELINE_HASHES = {
    BASE_DIR / "models" / "nova_model.joblib": "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    BASE_DIR / "dataset" / "nova_training_data.csv": "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv": "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_immutable_snapshot() -> dict[Path, str]:
    targets = [
        IN_V3_WORKING_CSV,
        IN_INSPECTION_TXT,
        REPORTS_DIR / "dabeli_human_review_v2_corrected.csv",
        REPORTS_DIR / "dabeli_human_review_v1.csv",
        REPORTS_DIR / "master_human_review_checklist_v1.csv",
        REPORTS_DIR / "manual_visual_review_v1.csv",
        REPORTS_DIR / "manual_visual_review_v2.csv",
        DATASET_DIR / "raw" / "dabeli.zip",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv",
    ]
    snap: dict[Path, str] = {}
    for p in targets:
        if not p.exists():
            raise FileNotFoundError(f"Expected immutable file missing: {p}")
        snap[p] = sha256_file(p)
    for p, expected in PROTECTED_BASELINE_HASHES.items():
        actual = sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Protected baseline hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def parse_inspection_report(path: Path) -> dict[str, tuple[str, str]]:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"^#\d{2} \| (dabeli_\d{4}\.jpg).*?\n"
        r"(?:.*?\n)*?"
        r"- Recommendation\s+: (KEEP|FLAG|REJECT)\n"
        r"- Reason\s+: (.+)$",
        flags=re.MULTILINE,
    )
    parsed: dict[str, tuple[str, str]] = {}
    for fn, rec, reason in pattern.findall(text):
        if fn in parsed:
            raise RuntimeError(f"Duplicate filename parsed from inspection report: {fn}")
        parsed[fn] = (rec.strip(), reason.strip())

    if len(parsed) != 48:
        raise RuntimeError(f"Expected 48 parsed entries from inspection report, got {len(parsed)}")
    return parsed


def main() -> None:
    before_snapshot = collect_immutable_snapshot()
    inspected = parse_inspection_report(IN_INSPECTION_TXT)

    # Verify parsed recommendations match expected Stage 2.6B lists exactly
    parsed_keep = {fn for fn, (rec, _) in inspected.items() if rec == "KEEP"}
    parsed_flag = {fn for fn, (rec, _) in inspected.items() if rec == "FLAG"}
    parsed_reject = {fn for fn, (rec, _) in inspected.items() if rec == "REJECT"}
    if parsed_keep != EXPECTED_KEEP or parsed_flag != EXPECTED_FLAG or parsed_reject != EXPECTED_REJECT:
        raise RuntimeError("Parsed inspection recommendations do not match expected Stage 2.6B lists!")

    with IN_V3_WORKING_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        src_cols = list(reader.fieldnames or [])
        src_rows = list(reader)

    if len(src_rows) != 48:
        raise RuntimeError(f"Expected 48 rows in {IN_V3_WORKING_CSV}, found {len(src_rows)}")

    # Preserve all existing fields without duplicating final_human_* columns
    base_cols = [
        c
        for c in src_cols
        if c not in {"final_human_decision", "final_human_reason", "final_confirmation_status"}
    ]
    out_cols = base_cols + [
        "inspection_recommendation",
        "inspection_reason",
        "final_human_decision",
        "final_human_reason",
        "final_confirmation_status",
    ]

    out_rows: list[dict[str, str]] = []
    for r in src_rows:
        fn = r["filename"]
        rec, reason = inspected[fn]
        row_out = {c: r[c] for c in base_cols}
        row_out["inspection_recommendation"] = rec
        row_out["inspection_reason"] = reason
        row_out["final_human_decision"] = "pending"
        row_out["final_human_reason"] = ""
        row_out["final_confirmation_status"] = "pending"
        out_rows.append(row_out)

    with OUT_V4_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=out_cols)
        writer.writeheader()
        writer.writerows(out_rows)

    # Strict validation after write
    with OUT_V4_CSV.open("r", encoding="utf-8", newline="") as f:
        r_chk = csv.DictReader(f)
        written_cols = list(r_chk.fieldnames or [])
        written = list(r_chk)

    assert written_cols == out_cols, f"Column mismatch: {written_cols}"
    assert len(written) == 48
    assert len({r["filename"] for r in written}) == 48
    assert len({r["image_path"] for r in written}) == 48
    assert sorted(r["filename"] for r in written) == [f"dabeli_{i:04d}.jpg" for i in range(1, 49)]

    for src, dst in zip(src_rows, written):
        for c in base_cols:
            assert dst[c] == src[c], f"Base field mismatch on {src['filename']} col {c}"
        assert dst["human_decision"] == "pending"
        assert dst["confirmation_status"] == "pending"
        assert dst["final_human_decision"] == "pending"
        assert dst["final_human_reason"] == ""
        assert dst["final_confirmation_status"] == "pending"
        assert dst["inspection_recommendation"] in {"KEEP", "FLAG", "REJECT"}
        assert dst["inspection_reason"].strip()

        img_abs = DATASET_DIR / dst["image_path"]
        assert img_abs.exists(), f"Missing image on disk: {img_abs}"
        with Image.open(img_abs) as im:
            im.verify()
        with Image.open(img_abs) as im:
            im.load()

    rec_counts = Counter(r["inspection_recommendation"] for r in written)
    assert dict(rec_counts) == {"KEEP": 7, "FLAG": 12, "REJECT": 29}

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    accepted_files = [p for p in (DATASET_DIR / "reviewed" / "accepted").rglob("*") if p.is_file()]
    assert len(accepted_files) == 553

    report_lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.6B: Dabeli v4 Final Decisions Worksheet Validation",
        "================================================================================",
        "",
        "1. INPUT & OUTPUT FILES",
        "-----------------------",
        f"- Source working CSV (unchanged)     : {IN_V3_WORKING_CSV}",
        f"- Source inspection report (unchanged): {IN_INSPECTION_TXT}",
        f"- Output final decision worksheet    : {OUT_V4_CSV}",
        f"- Output v4 worksheet SHA-256        : {sha256_file(OUT_V4_CSV)}",
        "",
        "2. SCHEMA & COUNTS SUMMARY (48 UNIQUE DABELI RECORDS)",
        "-----------------------------------------------------",
        f"- Total unique records               : {len(written)} (dabeli_0001.jpg - dabeli_0048.jpg)",
        f"- Columns ({len(written_cols)})                 : {', '.join(written_cols)}",
        f"- Inspection recommendations         : KEEP={rec_counts['KEEP']}, FLAG={rec_counts['FLAG']}, REJECT={rec_counts['REJECT']}",
        "- final_human_decision               : pending on 48 / 48 rows (0 auto-applied)",
        "- final_confirmation_status          : pending on 48 / 48 rows",
        "",
        "3. VALIDATION CHECKS",
        "--------------------",
        "[PASS] Exactly 48 unique Dabeli records present and unique (filename + image_path).",
        "[PASS] All 13 preserved source/attribution/license/path/proposal fields intact.",
        "[PASS] All 48 image paths exist and open cleanly via Pillow verify() + load().",
        "[PASS] Inspection recommendations match Stage 2.6A report (KEEP=7, FLAG=12, REJECT=29).",
        "[PASS] All final_human_decision and final_confirmation_status values are pending.",
        "[PASS] Accepted images folder intact (553 files) and prior CSVs/master checklist unchanged.",
        "",
        "4. PROTECTED & IMMUTABLE SHA-256 VERIFICATION",
        "---------------------------------------------",
        f"- models/nova_model.joblib                         : {after_snapshot[BASE_DIR / 'models' / 'nova_model.joblib']} (UNCHANGED)",
        f"- dataset/nova_training_data.csv                   : {after_snapshot[BASE_DIR / 'dataset' / 'nova_training_data.csv']} (UNCHANGED)",
        f"- dataset/processed/nutriscan_indian_food_db_v3    : {after_snapshot[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']} (UNCHANGED)",
        f"- raw/dabeli.zip                                   : {after_snapshot[DATASET_DIR / 'raw' / 'dabeli.zip']} (UNCHANGED)",
        f"- reports/dabeli_human_review_v1.csv               : {after_snapshot[REPORTS_DIR / 'dabeli_human_review_v1.csv']} (UNCHANGED)",
        f"- reports/dabeli_human_review_v2_corrected.csv     : {after_snapshot[REPORTS_DIR / 'dabeli_human_review_v2_corrected.csv']} (UNCHANGED)",
        f"- reports/dabeli_human_review_v3_working.csv       : {after_snapshot[IN_V3_WORKING_CSV]} (UNCHANGED)",
        f"- reports/master_human_review_checklist_v1.csv     : {after_snapshot[REPORTS_DIR / 'master_human_review_checklist_v1.csv']} (UNCHANGED)",
        "",
    ]
    OUT_VALIDATION_TXT.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"Wrote {OUT_V4_CSV} ({len(written)} rows, {len(written_cols)} cols)")
    print(f"Wrote {OUT_VALIDATION_TXT}")
    print("STAGE2_6B_V4_WORKSHEET_OK")


if __name__ == "__main__":
    main()
