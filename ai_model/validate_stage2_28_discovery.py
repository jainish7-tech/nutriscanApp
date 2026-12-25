from __future__ import annotations

import sys
import unittest
from pathlib import Path

from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_28_class_discovery"
API_V1_COUNTS_CSV = DATASET_DIR / "supplemental_dataset_api_v1" / "per_class_image_count_report_v1.csv"


class TestStage228ClassDiscovery(unittest.TestCase):
    def test_01_protected_assets_and_prior_stages_untouched(self):
        for p_str, exp_hash in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_hash.lower(), f"Protected hash mismatch: {p}")

        c25 = read_csv_rows(DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(sum(int(r["confirmed_keep"]) for r in c25), 849)
        self.assertEqual(len(read_csv_rows(OUT_S226_MANIFEST_CSV)), 129)
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

    def test_02_five_discovery_reports_present_and_zero_image_downloads(self):
        expected_files = {
            "stage2_28_candidate_class_inventory.csv",
            "stage2_28_source_and_license_audit.csv",
            "stage2_28_recommended_classes.csv",
            "stage2_28_excluded_or_insufficient_classes.csv",
            "stage2_28_discovery_summary.md",
        }
        actual_files = {p.name for p in OUT_DIR.iterdir() if p.is_file()}
        self.assertTrue(expected_files.issubset(actual_files))
        # Ensure zero image files downloaded into stage2_28_class_discovery
        image_exts = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
        self.assertEqual([p for p in OUT_DIR.rglob("*") if p.is_file() and p.suffix.lower() in image_exts], [])

    def test_03_constraints_existing_15_and_recommended_cap_50(self):
        inv = read_csv_rows(OUT_DIR / "stage2_28_candidate_class_inventory.csv")
        rec = read_csv_rows(OUT_DIR / "stage2_28_recommended_classes.csv")
        excl = read_csv_rows(OUT_DIR / "stage2_28_excluded_or_insufficient_classes.csv")
        api1 = read_csv_rows(API_V1_COUNTS_CSV)

        existing_slugs = {r["food_label"] for r in api1}
        rec_slugs = {r["class_slug"] for r in rec}
        # Rule 3: Keep existing 15 classes
        self.assertTrue(existing_slugs.issubset(rec_slugs))
        # Rule 10: Recommended up to 50 classes max; only count classes with credible >= 50 evidence
        self.assertLessEqual(len(rec), 50)
        for r in rec:
            est = int(r["combined_usable_estimate"])
            if r["counted_toward_50_plus_rule"] == "YES":
                self.assertGreaterEqual(est, 50)
            else:
                self.assertEqual(r["status_type"], "EXISTING_15_RETAINED")

        # Verify all 19 prompt-named dishes were investigated
        requested_19 = {
            "idli", "samosa", "misal_pav", "undhiyu", "gujarati_thali", "thepla",
            "handvo", "khandvi", "fafda", "poha", "upma", "paratha", "rajma_chawal",
            "dal_makhani", "gulab_jamun", "rasgulla", "kheer", "medu_vada", "uttapam",
        }
        inv_slugs = {r["class_slug"] for r in inv}
        self.assertTrue(requested_19.issubset(inv_slugs))
        self.assertGreater(len(excl), 0)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage228ClassDiscovery)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
