from __future__ import annotations

import unittest
from pathlib import Path

from audit_stage2_13_readiness import (
    OUT_CATEGORY_SUMMARY,
    OUT_COMBINED_MANIFEST,
    OUT_CREATOR_AUDIT,
    OUT_DUPLICATE_AUDIT,
    OUT_LICENSE_AUDIT,
    OUT_PROPOSED_SPLITS,
    OUT_QUALITY_AUDIT,
    OUT_STAGE2_13_REPORT,
    READINESS_DIR,
)
from consolidate_stage2_9_final_dataset import ACCEPTED_MANIFEST_CSV, MASTER_FINAL_CSV
from consolidate_stage2_12_supplemental import (
    OUT_FINAL_ACC_CSV,
    OUT_FINAL_ALL_CSV,
    OUT_FINAL_CAT_CSV,
    OUT_FINAL_FLG_CSV,
    OUT_FINAL_PND_CSV,
    OUT_FINAL_REJ_CSV,
    OUT_STAGE2_12_TXT,
)
from prepare_stage2_8b_review_system import BASE_DIR, PROTECTED_BASELINE_HASHES
from sync_stage2_11_supplemental_review import TARGET_CATS, V1_REVIEW_CSV, V2_REVIEW_CSV, read_csv_rows
from sync_stage2_8b_review_progress import PRIORITY_ORDER, sha256_file


class Stage212And13Tests(unittest.TestCase):
    def test_stage2_12_files_counts_and_parity(self) -> None:
        for p in (
            OUT_FINAL_ALL_CSV,
            OUT_FINAL_ACC_CSV,
            OUT_FINAL_FLG_CSV,
            OUT_FINAL_REJ_CSV,
            OUT_FINAL_PND_CSV,
            OUT_FINAL_CAT_CSV,
            OUT_STAGE2_12_TXT,
        ):
            self.assertTrue(p.exists(), f"Missing Stage 2.12 output: {p}")

        all_rows = read_csv_rows(OUT_FINAL_ALL_CSV)
        acc_rows = read_csv_rows(OUT_FINAL_ACC_CSV)
        flg_rows = read_csv_rows(OUT_FINAL_FLG_CSV)
        rej_rows = read_csv_rows(OUT_FINAL_REJ_CSV)
        pnd_rows = read_csv_rows(OUT_FINAL_PND_CSV)
        v2_rows = read_csv_rows(V2_REVIEW_CSV)
        v1_rows = read_csv_rows(V1_REVIEW_CSV)

        self.assertEqual(len(all_rows), 211)
        self.assertEqual(len(acc_rows) + len(flg_rows) + len(rej_rows) + len(pnd_rows), 211)
        self.assertEqual((len(acc_rows), len(flg_rows), len(rej_rows), len(pnd_rows)), (77, 0, 134, 0))
        self.assertTrue(all(r["human_final_decision"] == "pending" for r in v1_rows))

        v2_by_fn = {r["filename"]: r["human_final_decision"] for r in v2_rows}
        for r in all_rows:
            self.assertEqual(r["human_final_decision"], v2_by_fn[r["filename"]])
        self.assertTrue(all(r["human_final_decision"] == "KEEP" and r["training_eligible"] == "True" for r in acc_rows))
        self.assertTrue(all(r["human_final_decision"] == "REJECT" and r["training_eligible"] == "False" for r in rej_rows))

        cat_rows = read_csv_rows(OUT_FINAL_CAT_CSV)
        self.assertEqual([r["food_label"] for r in cat_rows], TARGET_CATS)

    def test_stage2_13_readiness_audit_and_no_forced_split(self) -> None:
        for p in (
            OUT_COMBINED_MANIFEST,
            OUT_CATEGORY_SUMMARY,
            OUT_DUPLICATE_AUDIT,
            OUT_CREATOR_AUDIT,
            OUT_LICENSE_AUDIT,
            OUT_QUALITY_AUDIT,
            OUT_STAGE2_13_REPORT,
        ):
            self.assertTrue(p.exists(), f"Missing Stage 2.13 output: {p}")

        # Split must NOT be forced while 4 categories < 20 and all 15 < 50
        self.assertFalse(OUT_PROPOSED_SPLITS.exists(), "proposed_grouped_splits_v1.csv must not be forced")

        comb = read_csv_rows(OUT_COMBINED_MANIFEST)
        self.assertEqual(len(comb), 420)
        self.assertEqual(len({r["record_id"] for r in comb}), 420)
        self.assertEqual(len({r["sha256"] for r in comb}), 420)
        self.assertTrue(all(r["human_final_decision"] == "KEEP" for r in comb))

        cat_sum = read_csv_rows(OUT_CATEGORY_SUMMARY)
        self.assertEqual(len(cat_sum), 15)
        self.assertEqual({r["food_label"] for r in cat_sum}, set(PRIORITY_ORDER))
        self.assertEqual(sum(int(r["combined_keep"]) for r in cat_sum), 420)
        below_20 = [r["food_label"] for r in cat_sum if int(r["combined_keep"]) < 20]
        self.assertEqual(set(below_20), {"dal", "dabeli", "kathi_roll", "naan"})

    def test_finalized_v1_and_protected_hashes_unchanged(self) -> None:
        orig_all = read_csv_rows(MASTER_FINAL_CSV)
        orig_acc = read_csv_rows(ACCEPTED_MANIFEST_CSV)
        self.assertEqual(len(orig_all), 554)
        self.assertEqual(len(orig_acc), 343)
        for p, expected in PROTECTED_BASELINE_HASHES.items():
            self.assertEqual(sha256_file(p), expected)


if __name__ == "__main__":
    unittest.main()
