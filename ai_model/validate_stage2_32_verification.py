from __future__ import annotations

import sys
import unittest
from pathlib import Path

from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_32_food_model_verification"
S30_QUEUE_CSV = DATASET_DIR / "stage2_30_human_review" / "stage2_30_priority_review_queue.csv"


class TestStage232FoodModelVerification(unittest.TestCase):
    def test_01_protected_hashes_and_prior_assets_untouched(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Hash mismatch: {p}")

        c25 = read_csv_rows(DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(sum(int(r["confirmed_keep"]) for r in c25), 849)
        self.assertEqual(len(read_csv_rows(OUT_S226_MANIFEST_CSV)), 129)
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

        # Ensure Stage 2.30 & 2.31 human decision columns remain strictly blank
        for r in read_csv_rows(S30_QUEUE_CSV):
            self.assertEqual(r["review_decision"], "")
        for r in read_csv_rows(DATASET_DIR / "stage2_31_ai_review" / "stage2_31_ai_review_queue.csv"):
            self.assertEqual(r["final_human_decision"], "")

    def test_02_four_outputs_exact_153_rows_and_valid_enums(self):
        for fn in [
            "stage2_32_food_model_predictions.csv",
            "stage2_32_model_comparison.csv",
            "stage2_32_class_summary.csv",
            "stage2_32_verification_report.md",
        ]:
            self.assertTrue((OUT_DIR / fn).is_file(), f"Missing output: {fn}")

        preds = read_csv_rows(OUT_DIR / "stage2_32_food_model_predictions.csv")
        comps = read_csv_rows(OUT_DIR / "stage2_32_model_comparison.csv")
        cls_sum = read_csv_rows(OUT_DIR / "stage2_32_class_summary.csv")
        self.assertEqual(len(preds), 153)
        self.assertEqual(len(comps), 153)
        self.assertEqual(len(cls_sum), 5)

        allowed_comp = {
            "BOTH_MODELS_AGREE",
            "MODELS_DISAGREE",
            "SECOND_MODEL_ONLY",
            "NEITHER_MODEL_CONFIDENT",
            "TARGET_CLASS_UNSUPPORTED",
        }
        for pr, cr in zip(preds, comps):
            self.assertEqual(pr["expected_dish_in_model_labels"], "False")
            self.assertIn(cr["comparison_classification"], allowed_comp)
            self.assertEqual(cr["note_agreement_not_proof"], "ADVISORY_ONLY_HUMAN_REVIEW_REQUIRED")
            self.assertTrue(pr["top5_predictions"])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage232FoodModelVerification)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
