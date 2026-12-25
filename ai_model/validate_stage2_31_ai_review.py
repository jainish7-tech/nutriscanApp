from __future__ import annotations

import sys
import unittest
from collections import Counter
from pathlib import Path
from PIL import Image

from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_31_ai_review"
OUT_CSV = OUT_DIR / "stage2_31_ai_review_queue.csv"
OUT_MD = OUT_DIR / "stage2_31_ai_review_report.md"


class TestStage231AiReview(unittest.TestCase):
    def test_01_protected_hashes_and_prior_decisions_untouched(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Hash mismatch: {p}")

        c25 = read_csv_rows(DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(sum(int(r["confirmed_keep"]) for r in c25), 849)
        self.assertEqual(len(read_csv_rows(OUT_S226_MANIFEST_CSV)), 129)
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

    def test_02_ai_review_csv_schema_no_auto_keep_and_sheets_valid(self):
        self.assertTrue(OUT_CSV.is_file())
        self.assertTrue(OUT_MD.is_file())
        rows = read_csv_rows(OUT_CSV)
        self.assertEqual(len(rows), 153)

        required_cols = {
            "existing_human_decision", "ai_recommendation", "ai_confidence",
            "ai_explanation", "final_human_decision", "reviewer_notes",
            "predicted_class", "target_class_match", "quality_findings",
            "license_verification_status",
        }
        self.assertTrue(required_cols.issubset(set(rows[0].keys())))

        allowed_recs = {"LIKELY_CORRECT", "UNCERTAIN", "LIKELY_INCORRECT"}
        by_cls = Counter(r["food_label"] for r in rows)
        self.assertEqual(dict(by_cls), {"dal": 103, "kofta": 23, "kathi_roll": 20, "vada_pav": 6, "dabeli": 1})

        sheets_verified: set[Path] = set()
        for r in rows:
            # Strict protections: never auto-approve KEEP, never alter existing decisions, keep final_human_decision blank
            self.assertIn(r["ai_recommendation"], allowed_recs)
            self.assertIn(r["existing_human_decision"], {"FLAG", "pending"})
            self.assertEqual(r["final_human_decision"], "")
            self.assertEqual(r["reviewer_notes"], "")
            if r["existing_human_decision"] == "FLAG":
                self.assertNotEqual(r["ai_recommendation"], "LIKELY_CORRECT")
            cs = OUT_DIR / r["contact_sheet_file"]
            self.assertTrue(cs.is_file(), f"Missing AI contact sheet: {cs}")
            if cs not in sheets_verified:
                with Image.open(cs) as sim:
                    sim.verify()
                sheets_verified.add(cs)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage231AiReview)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
