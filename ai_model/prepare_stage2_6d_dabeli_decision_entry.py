from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path
from PIL import Image


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"
SHEETS_V2_DIR = REPORTS_DIR / "contact_sheets_stage2_6_v2"

IN_V4_CSV = REPORTS_DIR / "dabeli_human_review_v4_final_decisions.csv"
OUT_DECISIONS_CSV = REPORTS_DIR / "dabeli_human_decisions_v1.csv"
OUT_GUIDE_TXT = REPORTS_DIR / "stage2_6d_dabeli_decision_entry_guide_v1.txt"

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
        IN_V4_CSV,
        REPORTS_DIR / "dabeli_human_review_v3_working.csv",
        REPORTS_DIR / "dabeli_human_review_v2_corrected.csv",
        REPORTS_DIR / "dabeli_human_review_v1.csv",
        REPORTS_DIR / "master_human_review_checklist_v1.csv",
        REPORTS_DIR / "stage2_6c_dabeli_human_review_guide_v1.txt",
        DATASET_DIR / "raw" / "dabeli.zip",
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

    with IN_V4_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        src_rows = list(csv.DictReader(f))

    if len(src_rows) != 48:
        raise RuntimeError(f"Expected 48 records in {IN_V4_CSV}, found {len(src_rows)}")

    # Excel-friendly column layout: ID & filename first, editable human columns prominently placed,
    # Antigravity recommendation & source metadata preserved cleanly alongside.
    fieldnames = [
        "image_number",
        "filename",
        "image_path",
        "inspection_recommendation",
        "inspection_reason",
        "human_final_decision",
        "human_final_reason",
        "reviewer_status",
        "original_source_url",
        "creator_or_attribution",
        "license",
    ]

    out_rows: list[dict[str, str]] = []
    for idx, r in enumerate(src_rows, start=1):
        img_abs = DATASET_DIR / r["image_path"]
        if not img_abs.exists():
            raise FileNotFoundError(f"Missing image on disk: {img_abs}")
        with Image.open(img_abs) as im:
            im.verify()
        with Image.open(img_abs) as im:
            im.load()

        out_rows.append(
            {
                "image_number": f"{idx:02d}",
                "filename": r["filename"],
                "image_path": r["image_path"],
                "inspection_recommendation": r["inspection_recommendation"],
                "inspection_reason": r["inspection_reason"],
                "human_final_decision": "pending",
                "human_final_reason": "",
                "reviewer_status": "pending",
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
            }
        )

    # utf-8-sig ensures seamless opening & saving in Microsoft Excel without encoding corruption
    with OUT_DECISIONS_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(out_rows)

    rec_counts = Counter(r["inspection_recommendation"] for r in out_rows)

    guide_text = f"""================================================================================
NutriScan Phase 3 - Stage 2.6D: Dabeli Human Decision Entry Guide
================================================================================

1. DECISION-ENTRY WORKSHEET (EXCEL-READY)
-----------------------------------------
- File to open and edit in Excel:
  {OUT_DECISIONS_CSV}
  (Saved as UTF-8 with BOM so Microsoft Excel opens and displays all fields cleanly.)

- Visual inspection sheets for reference (#01 - #48):
  * Proposed KEEP (7)    : {SHEETS_V2_DIR / 'dabeli_keep_review.jpg'}
  * Proposed FLAG (12)   : {SHEETS_V2_DIR / 'dabeli_flag_review.jpg'}
  * Proposed REJECT (29) : {SHEETS_V2_DIR / 'dabeli_reject_review.jpg'}
  * dabeli_0019 detail   : {SHEETS_V2_DIR / 'dabeli_0019_detail.jpg'}

2. ALLOWED DECISION VALUES
--------------------------
Enter one of the following values in the `human_final_decision` column for each row:

- KEEP   – correct Dabeli image suitable for training (clearly identifiable assembled Dabeli).
- FLAG   – uncertain, ambiguous or needs further review (e.g., mixed dishes, bun-only, stuffing-only, glare, duplicate).
- REJECT – unrelated or unusable image (e.g., botanical/tree/weed images, non-food photos).

3. STEP-BY-STEP EXCEL ENTRY INSTRUCTIONS
----------------------------------------
1. Open {OUT_DECISIONS_CSV.name} in Microsoft Excel (double-click directly or File -> Open).
2. Review each image (`image_number` #01-#48 matches the high-resolution sheets above).
3. Compare `inspection_recommendation` (KEEP={rec_counts['KEEP']}, FLAG={rec_counts['FLAG']}, REJECT={rec_counts['REJECT']})
   and `inspection_reason` with what you see in the image.
4. For each row, overwrite `pending` in `human_final_decision` with `KEEP`, `FLAG`, or `REJECT`.
5. Optionally enter an explanation or override note in `human_final_reason`.
6. Update `reviewer_status` from `pending` to `reviewed` (or `confirmed`).
7. Save the CSV file (`Ctrl+S`) in CSV UTF-8 format without deleting any existing columns.

4. IMPORTANT SAFEGUARDS
-----------------------
- All 48 rows currently initialize with:
  * human_final_decision = pending
  * reviewer_status      = pending
- Antigravity recommendations (`inspection_recommendation`) are kept strictly separate from
  your final decisions (`human_final_decision`) and were NOT auto-approved.
- Do NOT delete images or edit `master_human_review_checklist_v1.csv` until you submit your
  completed decision CSV for validation and finalization.
"""
    OUT_GUIDE_TXT.write_text(guide_text, encoding="utf-8")

    # Validate output CSV
    with OUT_DECISIONS_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        written = list(csv.DictReader(f))
    assert len(written) == 48
    assert len({r["filename"] for r in written}) == 48
    assert len({r["image_path"] for r in written}) == 48
    assert sorted(r["filename"] for r in written) == [f"dabeli_{i:04d}.jpg" for i in range(1, 49)]
    assert all(r["human_final_decision"] == "pending" for r in written)
    assert all(r["reviewer_status"] == "pending" for r in written)

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    print(f"Wrote {OUT_DECISIONS_CSV} ({len(written)} rows)")
    print(f"Wrote {OUT_GUIDE_TXT}")
    print("STAGE2_6D_READY_OK")


if __name__ == "__main__":
    main()
