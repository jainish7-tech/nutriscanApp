from __future__ import annotations

import sys
import unittest
from collections import Counter
from pathlib import Path
from PIL import Image

from audit_and_split_food_images_v1 import hamming_distance
from collect_indian_food_images_v1 import ALLOWED_LICENSE_RE, DISALLOWED_LICENSE_RE
from run_stage2_39_reconciliation import (
    MIN_KEEP_PER_CLASS,
    MIN_RES_PX,
    NEAR_DUP_MAX_BITS,
    OUT_CLASS_READINESS_CSV,
    OUT_ELIGIBLE_CSV,
    OUT_EXCLUDED_CSV,
    OUT_READINESS_MD,
    OUT_RECON_MD,
    OUT_VADA_RECON_CSV,
    OUT_VALIDATION_MD,
    S37_ROOT,
    S38_ROOT,
    V2_CLASSES_ORDERED,
)
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


class TestStage239FinalReconciliation(unittest.TestCase):
    def test_01_protected_hashes_and_historical_records_preserved(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Protected hash mismatch: {p}")

        # Stage 2.37 unchanged
        s37_decs = read_csv_rows(S37_ROOT / "stage2_37_human_decisions.csv")
        self.assertEqual(len(s37_decs), 724)
        self.assertEqual(dict(Counter(r["human_decision"] for r in s37_decs)), {"KEEP": 282, "REJECT": 431, "FLAG": 11})

        # Stage 2.38 human review queue preserved verbatim (4 KEEP, 0 FLAG, 3 REJECT)
        s38_q = read_csv_rows(S38_ROOT / "stage2_38_review_queue.csv")
        self.assertEqual(len(s38_q), 7)
        self.assertEqual(dict(Counter(r["human_decision"] for r in s38_q)), {"KEEP": 4, "REJECT": 3})

        # Stage 2.38 FLAGged files preserved on disk (not deleted)
        s38_flags = read_csv_rows(S38_ROOT / "stage2_38_flag_exclusion_manifest.csv")
        self.assertEqual(len(s38_flags), 11)
        for r in s38_flags:
            self.assertTrue(Path(r["local_image_path"]).is_file(), f"Deleted FLAG file: {r['local_image_path']}")

        # Stage 2.38 REJECT files preserved on disk (not deleted)
        for r in s38_q:
            self.assertTrue(Path(r["local_image_path"]).is_file(), f"Deleted Stage 2.38 file: {r['local_image_path']}")

    def test_02_eligible_manifest_integrity_licenses_and_dedup(self):
        elig = read_csv_rows(OUT_ELIGIBLE_CSV)
        excl = read_csv_rows(OUT_EXCLUDED_CSV)
        vada_rec = read_csv_rows(OUT_VADA_RECON_CSV)

        self.assertEqual(len(elig), 1045)
        self.assertEqual(dict(Counter(r["human_decision"] for r in vada_rec if r["candidate_id"].startswith("vada_pav_s238_"))), {"KEEP": 4, "REJECT": 3})

        excl_ids = {r["candidate_id"] for r in excl}
        elig_ids = {r["v2_record_id"] for r in elig}
        self.assertEqual(len(elig_ids), len(elig))
        self.assertEqual(elig_ids & excl_ids, set())

        seen_shas: set[str] = set()
        seen_dhashes: list[int] = []
        v2_set = set(V2_CLASSES_ORDERED)
        for r in elig:
            self.assertIn(r["food_label"], v2_set)
            self.assertEqual(r["human_decision"], "KEEP")
            self.assertEqual(r["eligibility_status"], "ELIGIBLE_V2_TRAINING_CANDIDATE")
            self.assertGreaterEqual(int(r["image_width"]), MIN_RES_PX)
            self.assertGreaterEqual(int(r["image_height"]), MIN_RES_PX)

            for field in ("source_url", "license", "license_url", "creator_or_attribution", "attribution_requirement"):
                self.assertTrue((r.get(field) or "").strip(), f"Missing {field} on {r['v2_record_id']}")
            self.assertIsNone(DISALLOWED_LICENSE_RE.search(r["license"]))
            self.assertIsNotNone(ALLOWED_LICENSE_RE.search(r["license"]))

            lp = Path(r["local_image_path"])
            self.assertTrue(lp.is_file(), f"Missing eligible file: {lp}")
            with Image.open(lp) as im:
                im.verify()

            sh = r["sha256"]
            self.assertEqual(sha256_file(lp), sh)
            self.assertNotIn(sh, seen_shas)
            seen_shas.add(sh)

            dh = int(r["dhash"], 16)
            self.assertFalse(any(hamming_distance(dh, prev) <= NEAR_DUP_MAX_BITS for prev in seen_dhashes))
            seen_dhashes.append(dh)

        excl_shas = {sha256_file(Path(r["local_image_path"])) for r in excl if Path(r["local_image_path"]).is_file()}
        self.assertEqual(seen_shas & excl_shas, set())

    def test_03_all_15_classes_pass_50_keep_gate_and_outputs_exist(self):
        for p in [
            OUT_ELIGIBLE_CSV, OUT_VADA_RECON_CSV, OUT_EXCLUDED_CSV,
            OUT_CLASS_READINESS_CSV, OUT_RECON_MD, OUT_READINESS_MD, OUT_VALIDATION_MD,
        ]:
            self.assertTrue(p.is_file(), f"Missing deliverable: {p}")

        cls_rows = read_csv_rows(OUT_CLASS_READINESS_CSV)
        v2_rows = [r for r in cls_rows if r["scope_status"] != "ARCHIVED_V1_PRESERVED_FOR_COMPARISON"]
        self.assertEqual(len(v2_rows), 15)
        for r in v2_rows:
            self.assertGreaterEqual(int(r["final_eligible_keep"]), MIN_KEEP_PER_CLASS, f"Class {r['food_label']} failed 50 KEEP gate")
            self.assertEqual(r["passes_50_keep_gate"], "YES")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage239FinalReconciliation)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
