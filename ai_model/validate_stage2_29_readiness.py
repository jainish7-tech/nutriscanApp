from __future__ import annotations

import sys
import unittest
from pathlib import Path

from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import PRIORITY_ORDER, read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_29_training_readiness"


class TestStage229TrainingReadiness(unittest.TestCase):
    def test_01_protected_hashes_and_prior_assets_untouched(self):
        for p_str, exp_hash in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_hash.lower(), f"Protected hash mismatch: {p}")

        c25 = read_csv_rows(DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(sum(int(r["confirmed_keep"]) for r in c25), 849)
        self.assertEqual(len(read_csv_rows(OUT_S226_MANIFEST_CSV)), 129)
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

    def test_02_five_required_reports_exist_and_no_splits_or_models_created(self):
        expected = {
            "stage2_29_per_class_readiness.csv",
            "stage2_29_image_integrity_report.csv",
            "stage2_29_license_provenance_report.csv",
            "stage2_29_split_leakage_audit.csv",
            "stage2_29_training_readiness_report.md",
        }
        actual = {p.name for p in OUT_DIR.iterdir() if p.is_file()}
        self.assertTrue(expected.issubset(actual))
        # Ensure no training split or model artifacts created inside stage2_29_training_readiness
        forbidden_exts = {".pt", ".pth", ".onnx", ".joblib", ".ckpt"}
        self.assertEqual([p for p in OUT_DIR.rglob("*") if p.is_file() and p.suffix.lower() in forbidden_exts], [])

    def test_03_per_class_readiness_counts_and_not_ready_verdict(self):
        rows = read_csv_rows(OUT_DIR / "stage2_29_per_class_readiness.csv")
        self.assertEqual(len(rows), 15)
        self.assertEqual({r["food_label"] for r in rows}, set(PRIORITY_ORDER))
        self.assertEqual(sum(int(r["keep_count"]) for r in rows), 849)
        self.assertEqual(sum(int(r["flag_count"]) for r in rows), 8)
        failing = [r["food_label"] for r in rows if r["meets_50_keep_gate"] == "NO"]
        self.assertGreater(len(failing), 0)
        md_text = (OUT_DIR / "stage2_29_training_readiness_report.md").read_text(encoding="utf-8")
        self.assertIn("**`NOT READY`**", md_text)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage229TrainingReadiness)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
