from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"
SHEETS_V2_DIR = REPORTS_DIR / "contact_sheets_stage2_6_v2"

IN_V4_CSV = REPORTS_DIR / "dabeli_human_review_v4_final_decisions.csv"
OUT_GUIDE_TXT = REPORTS_DIR / "stage2_6c_dabeli_human_review_guide_v1.txt"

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
        rows = list(csv.DictReader(f))

    if len(rows) != 48:
        raise RuntimeError(f"Expected 48 rows in {IN_V4_CSV}, found {len(rows)}")

    indexed = list(enumerate(rows, start=1))
    groups = [
        ("KEEP", "KEEP RECOMMENDATIONS (7 IMAGES)", [x for x in indexed if x[1]["inspection_recommendation"] == "KEEP"]),
        ("FLAG", "FLAG RECOMMENDATIONS (12 IMAGES)", [x for x in indexed if x[1]["inspection_recommendation"] == "FLAG"]),
        ("REJECT", "REJECT RECOMMENDATIONS (29 IMAGES)", [x for x in indexed if x[1]["inspection_recommendation"] == "REJECT"]),
    ]

    total_grouped = sum(len(items) for _, _, items in groups)
    if total_grouped != 48:
        raise RuntimeError(f"Grouped record count mismatch: {total_grouped} != 48")

    lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.6C: Dabeli Human Review Summary & Worksheet Guide",
        "================================================================================",
        "",
        "1. SOURCE & VISUAL INSPECTION SHEETS",
        "------------------------------------",
        f"- Source decision worksheet : {IN_V4_CSV}",
        "- Visual review sheets      :",
        f"  * KEEP group sheet        : {SHEETS_V2_DIR / 'dabeli_keep_review.jpg'}",
        f"  * FLAG group sheet        : {SHEETS_V2_DIR / 'dabeli_flag_review.jpg'}",
        f"  * REJECT group sheet      : {SHEETS_V2_DIR / 'dabeli_reject_review.jpg'}",
        f"  * dabeli_0019 detail copy : {SHEETS_V2_DIR / 'dabeli_0019_detail.jpg'}",
        "- All 48 human decisions in dabeli_human_review_v4_final_decisions.csv remain PENDING.",
        "",
        "2. DECISION DEFINITIONS & INSTRUCTIONS",
        "--------------------------------------",
        "- KEEP   = clearly identifiable assembled Dabeli.",
        "- FLAG   = uncertain, partially visible, mixed or ambiguous food.",
        "- REJECT = unrelated or unusable image.",
        "",
        "How to complete your manual review:",
        "- Inspect each image in the contact sheets above or via its local image path.",
        "- Fill in your `Final Decision` (KEEP / FLAG / REJECT) and `Final Reason` below",
        "  (or provide your final overrides/approvals back to update the v4 CSV).",
        "- No image is automatically approved.",
        "",
        "3. RECOMMENDATION COUNTS OVERVIEW (48 IMAGES)",
        "---------------------------------------------",
        f"- KEEP   : {len(groups[0][2])} images",
        f"- FLAG   : {len(groups[1][2])} images",
        f"- REJECT : {len(groups[2][2])} images",
        f"- Total  : {total_grouped} unique Dabeli records (#01 - #48)",
        "",
    ]

    for sec_idx, (rec_key, heading, items) in enumerate(groups, start=4):
        lines.extend(
            [
                "================================================================================",
                f"{sec_idx}. {heading}",
                "================================================================================",
                "",
            ]
        )
        for img_num, r in items:
            local_abs = DATASET_DIR / Path(r["image_path"])
            lines.extend(
                [
                    f"Image Number             : #{img_num:02d}",
                    f"Filename                 : {r['filename']}",
                    f"Local Image Path         : {local_abs}",
                    f"Inspection Recommendation: {r['inspection_recommendation']}",
                    f"Inspection Reason        : {r['inspection_reason']}",
                    "Final Decision           : [                      ]",
                    "Final Reason             : __________________________________________________",
                    "-" * 80,
                ]
            )
        lines.append("")

    OUT_GUIDE_TXT.write_text("\n".join(lines), encoding="utf-8")

    # Verify generated text guide has all 48 unique numbers & filenames
    written_text = OUT_GUIDE_TXT.read_text(encoding="utf-8")
    found_nums = re.findall(r"^Image Number\s+: #(\d{2})$", written_text, flags=re.MULTILINE)
    found_fns = re.findall(r"^Filename\s+: (dabeli_\d{4}\.jpg)$", written_text, flags=re.MULTILINE)
    assert len(found_nums) == 48 and len(set(found_nums)) == 48, f"Expected 48 numbers, got {len(found_nums)}"
    assert len(found_fns) == 48 and len(set(found_fns)) == 48, f"Expected 48 filenames, got {len(found_fns)}"
    assert sorted(found_fns) == [f"dabeli_{i:04d}.jpg" for i in range(1, 49)]

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    print(f"Wrote {OUT_GUIDE_TXT} (48 records grouped into KEEP=7, FLAG=12, REJECT=29)")
    print("STAGE2_6C_GUIDE_OK")


if __name__ == "__main__":
    main()
