from __future__ import annotations

import json
import sys
import unittest
from collections import Counter
from pathlib import Path

from audit_and_split_food_images_v1 import hamming_distance
from run_stage2_39_reconciliation import V2_CLASSES_ORDERED
from run_stage2_40_training_prep import (
    GROUP_DHASH_THRESHOLD,
    NEAR_DUP_STRICT_BITS,
    OUT_CONFIG_JSON,
    OUT_CONFIG_MD,
    OUT_LEAKAGE_CSV,
    OUT_PER_CLASS_CSV,
    OUT_SPLIT_MD,
    OUT_SPLITS_ALL,
    OUT_TEST_CSV,
    OUT_TRAIN_CSV,
    OUT_VAL_CSV,
    OUT_VALIDATION_MD,
    RANDOM_SEED,
    S39_MANIFEST_CSV,
)
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


class TestStage240TrainingPreparation(unittest.TestCase):
    def test_01_protected_hashes_and_deliverables_exist(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Protected hash mismatch: {p}")

        for p in [
            OUT_SPLITS_ALL, OUT_TRAIN_CSV, OUT_VAL_CSV, OUT_TEST_CSV,
            OUT_PER_CLASS_CSV, OUT_LEAKAGE_CSV, OUT_CONFIG_JSON,
            OUT_SPLIT_MD, OUT_CONFIG_MD, OUT_VALIDATION_MD,
        ]:
            self.assertTrue(p.is_file(), f"Missing Stage 2.40 deliverable: {p}")

        cfg = json.loads(OUT_CONFIG_JSON.read_text(encoding="utf-8"))
        self.assertEqual(cfg["random_seed"], RANDOM_SEED)
        self.assertFalse(cfg["training_started"])
        self.assertEqual(cfg["dataset"]["num_classes"], 15)
        self.assertEqual(cfg["recommended_training_config"]["model_backbone"], "mobilenet_v3_large")

    def test_02_exact_stratified_splits_and_zero_leakage(self):
        src_rows = read_csv_rows(S39_MANIFEST_CSV)
        all_rows = read_csv_rows(OUT_SPLITS_ALL)
        tr_rows = read_csv_rows(OUT_TRAIN_CSV)
        va_rows = read_csv_rows(OUT_VAL_CSV)
        te_rows = read_csv_rows(OUT_TEST_CSV)

        self.assertEqual(len(src_rows), 1045)
        self.assertEqual(len(all_rows), 1045)
        self.assertEqual(len(tr_rows) + len(va_rows) + len(te_rows), 1045)

        src_by_id = {r["v2_record_id"]: r for r in src_rows}
        all_by_id = {r["v2_record_id"]: r for r in all_rows}
        self.assertEqual(set(src_by_id.keys()), set(all_by_id.keys()))

        # Ensure class never changed & partition is strictly disjoint
        tr_ids = {r["v2_record_id"] for r in tr_rows}
        va_ids = {r["v2_record_id"] for r in va_rows}
        te_ids = {r["v2_record_id"] for r in te_rows}
        self.assertEqual(len(tr_ids & va_ids), 0)
        self.assertEqual(len(tr_ids & te_ids), 0)
        self.assertEqual(len(va_ids & te_ids), 0)
        self.assertEqual(tr_ids | va_ids | te_ids, set(src_by_id.keys()))

        for cid, r in all_by_id.items():
            self.assertEqual(r["food_label"], src_by_id[cid]["food_label"])
            self.assertEqual(r["sha256"], src_by_id[cid]["sha256"])

        # Per-class counts check
        per_cls = read_csv_rows(OUT_PER_CLASS_CSV)
        self.assertEqual([r["food_label"] for r in per_cls], V2_CLASSES_ORDERED)
        for c in V2_CLASSES_ORDERED:
            c_tr = sum(1 for r in tr_rows if r["food_label"] == c)
            c_va = sum(1 for r in va_rows if r["food_label"] == c)
            c_te = sum(1 for r in te_rows if r["food_label"] == c)
            c_tot = c_tr + c_va + c_te
            self.assertGreaterEqual(c_tot, 50)
            self.assertGreaterEqual(c_tr, 35)
            self.assertGreaterEqual(c_va, 7)
            self.assertGreaterEqual(c_te, 7)

        # Group isolation & zero cross-split leakage
        grp_splits: dict[str, set[str]] = {}
        for r in all_rows:
            grp_splits.setdefault(r["leakage_group_id"], set()).add(r["split"])
        for gid, sps in grp_splits.items():
            self.assertEqual(len(sps), 1, f"Group {gid} split across {sps}")

        leak_rows = read_csv_rows(OUT_LEAKAGE_CSV)
        for lr in leak_rows:
            self.assertEqual(lr["status"], "PASS", f"Leakage audit failed: {lr}")
            self.assertEqual(int(lr["count"]), 0)

        # Independent pairwise re-check
        for i in range(len(all_rows)):
            ri = all_rows[i]
            di = int(ri["dhash"], 16)
            for j in range(i + 1, len(all_rows)):
                rj = all_rows[j]
                if ri["split"] == rj["split"]:
                    continue
                self.assertNotEqual(ri["sha256"], rj["sha256"])
                dist = hamming_distance(di, int(rj["dhash"], 16))
                self.assertGreater(dist, NEAR_DUP_STRICT_BITS)
                if ri["food_label"] == rj["food_label"]:
                    self.assertGreater(dist, GROUP_DHASH_THRESHOLD)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage240TrainingPreparation)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
