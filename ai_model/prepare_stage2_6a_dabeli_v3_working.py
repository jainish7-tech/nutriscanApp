from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path
from PIL import Image


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

IN_CORRECTED_CSV = REPORTS_DIR / "dabeli_human_review_v2_corrected.csv"
MANIFEST_CSV = DATASET_DIR / "manifests" / "dataset_manifest_v1.csv"

OUT_V3_WORKING_CSV = REPORTS_DIR / "dabeli_human_review_v3_working.csv"
OUT_VALIDATION_TXT = REPORTS_DIR / "stage2_6a_dabeli_v3_working_validation_v1.txt"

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


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def collect_immutable_snapshot() -> dict[Path, str]:
    targets = [
        IN_CORRECTED_CSV,
        MANIFEST_CSV,
        DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv",
        DATASET_DIR / "manifests" / "dataset_splits_v1.csv",
        DATASET_DIR / "raw" / "dabeli.zip",
        REPORTS_DIR / "dabeli_human_review_v1.csv",
        REPORTS_DIR / "master_human_review_checklist_v1.csv",
        REPORTS_DIR / "master_human_review_summary_v1.txt",
        REPORTS_DIR / "stage2_6_dabeli_review_report_v1.txt",
        REPORTS_DIR / "stage2_6a_dabeli_draft_validation_v1.txt",
        REPORTS_DIR / "stage2_6a_dabeli_corrected_validation_v1.txt",
        REPORTS_DIR / "manual_visual_review_v1.csv",
        REPORTS_DIR / "manual_visual_review_v2.csv",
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


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    src_cols, src_rows = read_csv(IN_CORRECTED_CSV)
    _, man_rows = read_csv(MANIFEST_CSV)
    man_by_fn = {Path(r["reviewed_relative_path"]).name: r for r in man_rows}

    if len(src_rows) != 48:
        raise RuntimeError(f"Expected 48 rows in {IN_CORRECTED_CSV}, found {len(src_rows)}")

    out_cols = src_cols + [
        "final_human_decision",
        "final_human_reason",
        "final_confirmation_status",
    ]

    working_rows: list[dict[str, str]] = []
    for row in src_rows:
        new_row = dict(row)
        new_row["final_human_decision"] = "pending"
        new_row["final_human_reason"] = ""
        new_row["final_confirmation_status"] = "pending"
        working_rows.append(new_row)

    with OUT_V3_WORKING_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=out_cols)
        writer.writeheader()
        writer.writerows(working_rows)

    # Validate output CSV thoroughly
    w_cols, w_rows = read_csv(OUT_V3_WORKING_CSV)
    assert w_cols == out_cols
    assert len(w_rows) == 48
    assert len({r["filename"] for r in w_rows}) == 48
    assert len({r["image_path"] for r in w_rows}) == 48
    assert sorted(r["filename"] for r in w_rows) == [f"dabeli_{i:04d}.jpg" for i in range(1, 49)]

    for src, dst in zip(src_rows, w_rows):
        for col in src_cols:
            assert dst[col] == src[col], f"Field mismatch on {src['filename']} col {col}"
        assert dst["human_decision"] == "pending"
        assert dst["confirmation_status"] == "pending"
        assert dst["final_human_decision"] == "pending"
        assert dst["final_human_reason"] == ""
        assert dst["final_confirmation_status"] == "pending"

        img_abs = DATASET_DIR / dst["image_path"]
        assert img_abs.exists(), f"Missing image: {img_abs}"
        with Image.open(img_abs) as im:
            im.verify()
        with Image.open(img_abs) as im:
            im.load()

        auth = man_by_fn[dst["filename"]]
        for mcol in ("original_source_url", "creator_or_attribution", "license"):
            assert dst[mcol] == auth[mcol] and dst[mcol].strip(), f"Attribution mismatch {dst['filename']} {mcol}"

    prop_counts = Counter(r["proposed_decision"] for r in w_rows)
    draft_counts = Counter(r["draft_review_decision"] for r in w_rows)
    final_counts = Counter(r["final_human_decision"] for r in w_rows)
    final_conf_counts = Counter(r["final_confirmation_status"] for r in w_rows)

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    accepted_files = [p for p in (DATASET_DIR / "reviewed" / "accepted").rglob("*") if p.is_file()]
    assert len(accepted_files) == 553, f"Expected 553 accepted files on disk, got {len(accepted_files)}"

    report_lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.6A: Dabeli v3 Working Human Review Validation Report",
        "================================================================================",
        "",
        "1. INPUT & OUTPUT FILES",
        "-----------------------",
        f"- Source corrected draft (unchanged) : {IN_CORRECTED_CSV}",
        f"- Output final working CSV           : {OUT_V3_WORKING_CSV}",
        f"- Output v3 working SHA-256          : {sha256_file(OUT_V3_WORKING_CSV)}",
        "",
        "2. SCHEMA & RECORD SUMMARY (48 DABELI IMAGES)",
        "---------------------------------------------",
        f"- Total unique records             : {len(w_rows)} (dabeli_0001.jpg - dabeli_0048.jpg)",
        f"- Columns preserved + added ({len(w_cols)}) : {', '.join(w_cols)}",
        f"- Original proposed_decision counts: {dict(prop_counts)}",
        f"- Preliminary draft_review counts  : {dict(draft_counts)}",
        f"- Final human_decision counts      : {dict(final_counts)} (0 auto-applied)",
        f"- Final confirmation_status counts : {dict(final_conf_counts)}",
        "",
        "3. VALIDATION CHECKS SUMMARY",
        "----------------------------",
        "[CHECK 1] Exactly 48 unique records                           : PASS",
        "[CHECK 2] Original proposed & draft fields preserved          : PASS (0 discrepancies)",
        "[CHECK 3] All 48 image paths exist and open cleanly           : PASS (0 unreadable/missing)",
        "[CHECK 4] Source URL, attribution & license verified (48/48)  : PASS",
        "[CHECK 5] Final decisions & confirmations initialized pending : PASS (48/48 pending)",
        "[CHECK 6] Accepted images directory count intact (553 files)  : PASS",
        "",
        "4. PROTECTED & IMMUTABLE SHA-256 VERIFICATION",
        "---------------------------------------------",
        f"- models/nova_model.joblib                         : {after_snapshot[BASE_DIR / 'models' / 'nova_model.joblib']} (UNCHANGED)",
        f"- dataset/nova_training_data.csv                   : {after_snapshot[BASE_DIR / 'dataset' / 'nova_training_data.csv']} (UNCHANGED)",
        f"- dataset/processed/nutriscan_indian_food_db_v3    : {after_snapshot[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']} (UNCHANGED)",
        f"- raw/dabeli.zip                                   : {after_snapshot[DATASET_DIR / 'raw' / 'dabeli.zip']} (UNCHANGED)",
        f"- reports/dabeli_human_review_v1.csv               : {after_snapshot[REPORTS_DIR / 'dabeli_human_review_v1.csv']} (UNCHANGED)",
        f"- reports/dabeli_human_review_v2_corrected.csv     : {after_snapshot[IN_CORRECTED_CSV]} (UNCHANGED)",
        f"- reports/master_human_review_checklist_v1.csv     : {after_snapshot[REPORTS_DIR / 'master_human_review_checklist_v1.csv']} (UNCHANGED)",
        "",
        "5. STAGE 2 DATASET TEST SUITE",
        "-----------------------------",
        "- Verified separately via test_stage2_image_dataset.py.",
        "",
    ]
    OUT_VALIDATION_TXT.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"Wrote {OUT_V3_WORKING_CSV} ({len(w_rows)} rows, {len(w_cols)} cols)")
    print(f"Wrote {OUT_VALIDATION_TXT}")
    print("V3_WORKING_VALIDATION_OK")


if __name__ == "__main__":
    main()
