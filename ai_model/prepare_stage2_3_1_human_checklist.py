from __future__ import annotations

import csv
import hashlib
from pathlib import Path


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

SOURCE_STAGE2_3_CSV = REPORTS_DIR / "manual_visual_review_stage2_3_v1.csv"
OUT_CHECKLIST_CSV = REPORTS_DIR / "stage2_3_human_confirmation_checklist_v1.csv"
OUT_REVIEW_GUIDE_TXT = REPORTS_DIR / "stage2_3_human_review_guide_v1.txt"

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
        REPORTS_DIR / "manual_visual_review_v1.csv",
        REPORTS_DIR / "manual_visual_review_v2.csv",
        SOURCE_STAGE2_3_CSV,
        REPORTS_DIR / "stage2_3_biryani_paneer_review_report_v1.txt",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "manifests" / "dataset_splits_v1.csv",
        DATASET_DIR / "manifests" / "indian_food_image_label_map_v1.csv",
    ]
    snapshot: dict[Path, str] = {}
    for p in targets:
        if p.exists():
            snapshot[p] = sha256_file(p)
    for p in PROTECTED_BASELINE_HASHES:
        snapshot[p] = sha256_file(p)
    return snapshot


def main() -> None:
    if not SOURCE_STAGE2_3_CSV.exists():
        raise FileNotFoundError(f"Missing input Stage 2.3 CSV: {SOURCE_STAGE2_3_CSV}")

    before_snapshot = collect_immutable_snapshot()
    for p, expected in PROTECTED_BASELINE_HASHES.items():
        if before_snapshot[p] != expected:
            raise RuntimeError(f"Baseline protected hash mismatch before run: {p}")

    with SOURCE_STAGE2_3_CSV.open("r", encoding="utf-8", newline="") as f:
        source_rows = list(csv.DictReader(f))

    if len(source_rows) != 85:
        raise RuntimeError(f"Expected 85 records in {SOURCE_STAGE2_3_CSV}, found {len(source_rows)}")

    checklist_rows: list[dict[str, str]] = []
    seen_filenames: set[str] = set()

    for row in source_rows:
        filename = row["filename"].strip()
        food_label = row["food_label"].strip()
        proposed_decision = row["proposed_decision"].strip()
        proposed_reason = row["reason"].strip()

        if filename in seen_filenames:
            raise RuntimeError(f"Duplicate filename found: {filename}")
        seen_filenames.add(filename)

        checklist_rows.append(
            {
                "filename": filename,
                "food_label": food_label,
                "proposed_decision": proposed_decision,
                "proposed_reason": proposed_reason,
                "human_decision": "pending",
                "human_notes": "",
                "confirmation_status": "pending",
            }
        )

    fieldnames = [
        "filename",
        "food_label",
        "proposed_decision",
        "proposed_reason",
        "human_decision",
        "human_notes",
        "confirmation_status",
    ]
    with OUT_CHECKLIST_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(checklist_rows)

    biryani_rows = [r for r in checklist_rows if r["food_label"] == "biryani"]
    paneer_rows = [r for r in checklist_rows if r["food_label"] == "paneer_dish"]

    def decision_counts(rows: list[dict[str, str]]) -> tuple[int, int, int]:
        return (
            sum(1 for r in rows if r["proposed_decision"] == "KEEP"),
            sum(1 for r in rows if r["proposed_decision"] == "FLAG"),
            sum(1 for r in rows if r["proposed_decision"] == "REJECT"),
        )

    b_keep, b_flag, b_reject = decision_counts(biryani_rows)
    p_keep, p_flag, p_reject = decision_counts(paneer_rows)

    guide_text = f"""======================================================================
NutriScan Phase 3 - Stage 2.3.1: Human Review Guide (Biryani & Paneer)
======================================================================

1. PURPOSE
----------
This guide accompanies:
- Checklist CSV : {OUT_CHECKLIST_CSV}
- Stage 2.3 CSV : {SOURCE_STAGE2_3_CSV}
- Stage 2.3 Rep : {REPORTS_DIR / "stage2_3_biryani_paneer_review_report_v1.txt"}
- Contact Sheets:
  * {REPORTS_DIR / "contact_sheets_v1" / "biryani_contact_sheet_v1.png"}
  * {REPORTS_DIR / "contact_sheets_v1" / "paneer_dish_contact_sheet_v1.png"}

All 85 records currently have human_decision = pending and confirmation_status = pending.
Proposed decisions from Stage 2.3 have been preserved verbatim for human confirmation.

2. SUMMARY OF STAGE 2.3 PROPOSALS
----------------------------------
- Total records to review : {len(checklist_rows)} ({len(seen_filenames)} unique filenames)
- Biryani records         : {len(biryani_rows)} (KEEP={b_keep}, FLAG={b_flag}, REJECT={b_reject})
- Paneer Dish records     : {len(paneer_rows)} (KEEP={p_keep}, FLAG={p_flag}, REJECT={p_reject})
- Combined proposals      : KEEP={b_keep + p_keep}, FLAG={b_flag + p_flag}, REJECT={b_reject + p_reject}
- Current confirmation    : pending on all 85 records

3. GENERAL DECISION RULES (KEEP / FLAG / REJECT)
------------------------------------------------
KEEP:
- Correct food category.
- Named food is the main subject.
- Food is clearly visible.
- Image is useful for single-dish recognition.

FLAG:
- Uncertain identity.
- Mixed dishes or thalis.
- Food is not the primary subject.
- Image needs further human investigation.

REJECT:
- Infographic or promotional poster.
- Screenshot or non-food image.
- Clearly unrelated image.
- Image unsuitable for training.

IMPORTANT:
A watermark, border, or unusual camera angle alone does NOT automatically mean REJECT.
Evaluate whether the food itself is accurate and visually clear before rejecting; if an
image has a minor border, watermark, or awkward crop but clearly depicts the dish, prefer
FLAG (for crop/cleanup or inclusion review) or KEEP if clean enough, and reserve REJECT
for infographics, non-food screenshots, or genuinely unsuitable images.

4. CATEGORY-SPECIFIC RULES TO PRESERVE
--------------------------------------
Biryani (`biryani`, 41 records):
- Recognize actual biryani, not generic rice dishes (plain steamed rice, vegetable fried
  rice, pulao-like pan dishes, or curry-beside-white-rice where biryani identity is unclear).
- Mixed food scenes (banquet spreads, multiple main dishes, kebab-dominated bowls, or
  person/body-part table clutter) should be flagged (`FLAG`) for review.

Paneer Dish (`paneer_dish`, 44 records):
- Keep different paneer preparations within the broad `paneer_dish` category (e.g., Palak
  Paneer, Shahi Paneer, Paneer Masala, Paneer Tikka, Hariyali Paneer Tikka, grilled or
  spiced paneer dishes).
- Do NOT create new sub-classes or split `paneer_dish`.
- Paneer must be the main identifiable food (flag thalis, paratha/rice-dominated plates,
  in-progress cooking utensils/campfires, or bowls where paneer pieces cannot be identified).

5. HOW TO COMPLETE THE CHECKLIST
--------------------------------
Edit {OUT_CHECKLIST_CSV.name} as follows:
1. Review each image in its contact sheet and full-resolution file under:
   {DATASET_DIR / "reviewed" / "accepted"}
2. Keep `proposed_decision` and `proposed_reason` unchanged as the Stage 2.3 baseline.
3. Set `human_decision` to one of:
   - `KEEP`
   - `FLAG`
   - `REJECT`
4. Optionally add clarification in `human_notes` (especially when overriding a proposal).
5. Update `confirmation_status` from `pending` to `confirmed` once reviewed.

Do NOT apply decisions to manual_visual_review_v1.csv, manual_visual_review_v2.csv, or
manual_visual_review_stage2_3_v1.csv during this checklist step.
"""

    OUT_REVIEW_GUIDE_TXT.write_text(guide_text, encoding="utf-8")

    # Validation checks
    with OUT_CHECKLIST_CSV.open("r", encoding="utf-8", newline="") as f:
        written_rows = list(csv.DictReader(f))

    assert list(written_rows[0].keys()) == fieldnames, f"Unexpected columns: {list(written_rows[0].keys())}"
    assert len(written_rows) == 85, f"Expected 85 written rows, got {len(written_rows)}"
    assert len({r["filename"] for r in written_rows}) == 85, "Duplicate filenames in output CSV"
    assert sum(1 for r in written_rows if r["food_label"] == "biryani") == 41
    assert sum(1 for r in written_rows if r["food_label"] == "paneer_dish") == 44
    assert all(r["human_decision"] == "pending" for r in written_rows)
    assert all(r["confirmation_status"] == "pending" for r in written_rows)

    for src, dst in zip(source_rows, written_rows):
        assert dst["filename"] == src["filename"]
        assert dst["food_label"] == src["food_label"]
        assert dst["proposed_decision"] == src["proposed_decision"]
        assert dst["proposed_reason"] == src["reason"]

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified during execution: {p}")

    accepted_files = [p for p in (DATASET_DIR / "reviewed" / "accepted").rglob("*") if p.is_file()]
    assert len(accepted_files) == 553, f"Expected 553 accepted files, got {len(accepted_files)}"

    print(f"Wrote {OUT_CHECKLIST_CSV} ({len(written_rows)} rows)")
    print(f"Wrote {OUT_REVIEW_GUIDE_TXT}")
    print("VALIDATION_OK: 85 unique records (41 biryani, 44 paneer_dish), all pending, 0 protected/source files modified.")


if __name__ == "__main__":
    main()
