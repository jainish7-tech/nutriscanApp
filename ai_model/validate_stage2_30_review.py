from __future__ import annotations

import json
import sys
import unittest
from collections import Counter
from pathlib import Path
from PIL import Image

from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_30_human_review"
REVIEW_CSV = OUT_DIR / "stage2_30_priority_review_queue.csv"
SUMMARY_MD = OUT_DIR / "stage2_30_review_summary.md"


class TestStage230HumanReviewPrep(unittest.TestCase):
    def test_01_protected_hashes_and_prior_datasets_untouched(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Hash mismatch: {p}")

        c25 = read_csv_rows(DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(sum(int(r["confirmed_keep"]) for r in c25), 849)
        self.assertEqual(len(read_csv_rows(OUT_S226_MANIFEST_CSV)), 129)
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

    def test_02_exact_153_records_blank_decisions_and_contact_sheets(self):
        self.assertTrue(REVIEW_CSV.is_file())
        self.assertTrue(SUMMARY_MD.is_file())
        rows = read_csv_rows(REVIEW_CSV)
        self.assertEqual(len(rows), 153)

        by_cat = Counter(r["food_label"] for r in rows)
        self.assertEqual(dict(by_cat), {"dal": 103, "kofta": 23, "kathi_roll": 20, "vada_pav": 6, "dabeli": 1})
        by_dec = Counter(r["current_human_decision"] for r in rows)
        self.assertEqual(dict(by_dec), {"pending": 149, "FLAG": 4})

        required_cols = {
            "image_id", "food_label", "filename", "current_human_decision",
            "source_url", "license", "creator_or_attribution", "image_dimensions",
            "review_decision", "reviewer_notes",
        }
        self.assertTrue(required_cols.issubset(set(rows[0].keys())))

        sheets_checked: set[Path] = set()
        manifest_cache: dict[Path, set[str]] = {}
        for r in rows:
            # Must not auto-approve or reject
            self.assertEqual(r["review_decision"], "")
            self.assertEqual(r["reviewer_notes"], "")

            lp = Path(r["local_image_path"])
            self.assertTrue(lp.is_file(), f"Missing image: {lp}")
            with Image.open(lp) as im:
                im.verify()

            cs = OUT_DIR / r["contact_sheet_file"]
            self.assertTrue(cs.is_file(), f"Missing contact sheet: {cs}")
            if cs not in sheets_checked:
                with Image.open(cs) as sim:
                    sim.verify()
                sheets_checked.add(cs)

            ms = Path(r["original_manifest_source"])
            self.assertTrue(ms.is_file(), f"Missing original manifest: {ms}")
            if ms not in manifest_cache:
                if ms.suffix.lower() == ".json":
                    d = json.loads(ms.read_text(encoding="utf-8"))
                    manifest_cache[ms] = {x["filename"] for x in d.get("manifest_rows", [])}
                else:
                    manifest_cache[ms] = {x["filename"] for x in read_csv_rows(ms)}
            self.assertIn(r["filename"], manifest_cache[ms], f"{r['filename']} not found in {ms}")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage230HumanReviewPrep)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
