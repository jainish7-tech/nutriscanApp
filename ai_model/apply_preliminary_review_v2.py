"""
NutriScan Phase 3 (Stage 2.2) – Apply Preliminary Human Visual Review Decisions (v2)

Reads `dataset/image_recognition_v1/reports/manual_visual_review_v1.csv` read-only
and writes a new versioned file `manual_visual_review_v2.csv`.
Matches rows strictly by filename, updates only `visual_review_status` and
`reviewer_notes`, preserves all other columns/values, and never alters
images, manifests, Phase 2 database, or NOVA files.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
REPORTS_DIR = BASE_DIR / "dataset" / "image_recognition_v1" / "reports"
V1_PATH = REPORTS_DIR / "manual_visual_review_v1.csv"
V2_PATH = REPORTS_DIR / "manual_visual_review_v2.csv"

PRELIMINARY_DECISIONS = {
    "dal_0001.jpg": ("flagged", "Mixed thali; Dal is not the only main subject"),
    "dal_0002.jpg": ("flagged", "Roti and dal together; needs further review"),
    "dal_0003.jpg": ("flagged", "Roti with curry; uncertain single-dish relevance"),
    "dal_0004.jpg": ("flagged", "Food identity is not clearly Dal"),
    "dal_0008.jpg": ("flagged", "Mixed thali; multiple foods"),
    "dal_0021.jpg": ("flagged", "Multiple foods visible"),
    "dal_0040.jpg": ("flagged", "Multiple curry bowls; uncertain single-dish focus"),
    "dal_0046.jpg": ("flagged", "Mixed thali; multiple foods"),
    "dal_0051.jpg": ("flagged", "Mixed thali; multiple foods and camera watermark"),
    "dal_0054.jpg": ("preliminary_keep", "Clearly identifiable Dal; preliminary keep decision"),
}


def main() -> None:
    with V1_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    filenames = [Path(r["image_path"]).name for r in rows]
    dup_names = [k for k, v in Counter(filenames).items() if v > 1]
    if dup_names:
        raise ValueError(f"Duplicate filenames detected in v1: {dup_names}")

    present_set = set(filenames)
    missing = [fn for fn in PRELIMINARY_DECISIONS if fn not in present_set]
    if missing:
        raise ValueError(f"Missing target filenames in v1: {missing}")

    updated_rows = []
    applied_count = 0
    for row in rows:
        out = dict(row)
        fname = Path(row["image_path"]).name
        if fname in PRELIMINARY_DECISIONS:
            status, note = PRELIMINARY_DECISIONS[fname]
            out["visual_review_status"] = status
            out["reviewer_notes"] = note
            applied_count += 1
        updated_rows.append(out)

    with V2_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(updated_rows)

    status_counts = Counter(r["visual_review_status"] for r in updated_rows)
    print(f"Created {V2_PATH}")
    print(f"Total rows: {len(updated_rows)} | Updated rows: {applied_count}")
    print(f"Status counts: {dict(status_counts)}")


if __name__ == "__main__":
    main()
