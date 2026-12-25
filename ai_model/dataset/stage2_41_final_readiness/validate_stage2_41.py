from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

S41_DIR = Path(__file__).resolve().parent
AI_ROOT = S41_DIR.parents[1]
if str(AI_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ROOT))
if str(S41_DIR) not in sys.path:
    sys.path.insert(0, str(S41_DIR))

from run_stage2_41_audit import (
    EXPECTED_15_CLASSES,
    OUT_CONFIG_MD,
    OUT_DATASET_AUDIT_CSV,
    OUT_LABEL_AUDIT_CSV,
    OUT_PRETRAINED_MD,
    OUT_PROTECTED_CSV,
    OUT_READINESS_MD,
    OUT_SPLIT_AUDIT_CSV,
    S40_CFG,
    S40_DIR,
    S39_DIR,
)
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


class TestStage241FinalReadiness(unittest.TestCase):
    def test_01_all_deliverables_present_and_protected_hashes_valid(self):
        for p in [
            OUT_READINESS_MD, OUT_DATASET_AUDIT_CSV, OUT_SPLIT_AUDIT_CSV,
            OUT_LABEL_AUDIT_CSV, OUT_PRETRAINED_MD, OUT_CONFIG_MD, OUT_PROTECTED_CSV,
        ]:
            self.assertTrue(p.is_file(), f"Missing Stage 2.41 deliverable: {p}")

        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower())

        prot_rows = read_csv_rows(OUT_PROTECTED_CSV)
        for pr in prot_rows:
            if pr["asset_type"] != "FUTURE_OUTPUT_DIR_DECLARATION":
                self.assertEqual(pr["status"], "PASS", f"Protected check failed: {pr}")

    def test_02_dataset_split_and_label_audits_pass_independently(self):
        ds_rows = read_csv_rows(OUT_DATASET_AUDIT_CSV)
        for r in ds_rows:
            self.assertEqual(r["status"], "PASS", f"Dataset integrity check failed: {r}")

        sp_rows = read_csv_rows(OUT_SPLIT_AUDIT_CSV)
        for r in sp_rows:
            self.assertIn(r["status"], {"PASS", "INFO"}, f"Split integrity check failed: {r}")

        lbl_rows = read_csv_rows(OUT_LABEL_AUDIT_CSV)
        self.assertEqual(len(lbl_rows), 15)
        self.assertEqual([r["class_name"] for r in lbl_rows], EXPECTED_15_CLASSES)
        for r in lbl_rows:
            self.assertEqual(r["status"], "PASS", f"Label check failed: {r}")

    def test_03_no_training_started_and_prior_stages_unmodified(self):
        cfg = json.loads(S40_CFG.read_text(encoding="utf-8"))
        self.assertFalse(cfg["training_started"])
        self.assertTrue((S39_DIR / "stage2_39_v2_eligible_candidate_manifest.csv").is_file())
        self.assertTrue((S40_DIR / "stage2_40_split_assignments.csv").is_file())

        report_txt = OUT_READINESS_MD.read_text(encoding="utf-8")
        self.assertTrue(
            "READY FOR TRAINING APPROVAL" in report_txt or "NOT READY FOR TRAINING" in report_txt
        )


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage241FinalReadiness)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
