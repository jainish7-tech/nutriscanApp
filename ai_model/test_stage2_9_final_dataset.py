from __future__ import annotations

import unittest
from collections import defaultdict
from pathlib import Path
from PIL import Image

from consolidate_stage2_9_final_dataset import (
    ACCEPTED_MANIFEST_CSV,
    AUDIT_TXT,
    CATEGORY_SUMMARY_CSV,
    FINALIZED_DIR,
    FINAL_REPORT_TXT,
    FLAGGED_MANIFEST_CSV,
    MASTER_FINAL_CSV,
    REJECTED_MANIFEST_CSV,
)
from prepare_stage2_8b_review_system import (
    BASE_DIR,
    PROTECTED_BASELINE_HASHES,
    REPORTS_DIR,
    V1_ALL_554_CSV,
    V2_ALL_554_CSV,
)
from sync_stage2_8b_review_progress import PRIORITY_ORDER, read_csv_rows, sha256_file


class Stage29FinalDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.w2_rows = read_csv_rows(V2_ALL_554_CSV)
        cls.master = read_csv_rows(MASTER_FINAL_CSV)
        cls.accepted = read_csv_rows(ACCEPTED_MANIFEST_CSV)
        cls.flagged = read_csv_rows(FLAGGED_MANIFEST_CSV)
        cls.rejected = read_csv_rows(REJECTED_MANIFEST_CSV)
        cls.cat_summary = read_csv_rows(CATEGORY_SUMMARY_CSV)

    def test_files_and_record_counts(self) -> None:
        expected_files = {
            MASTER_FINAL_CSV.name,
            ACCEPTED_MANIFEST_CSV.name,
            FLAGGED_MANIFEST_CSV.name,
            REJECTED_MANIFEST_CSV.name,
            CATEGORY_SUMMARY_CSV.name,
            AUDIT_TXT.name,
        }
        actual_files = {p.name for p in FINALIZED_DIR.iterdir()}
        # Confirm strictly the 6 required files exist (and no unsafe training split file was generated)
        self.assertEqual(actual_files, expected_files)
        self.assertTrue(FINAL_REPORT_TXT.exists())

        self.assertEqual(len(self.master), 554)
        self.assertEqual(len(self.accepted) + len(self.flagged) + len(self.rejected), 554)
        self.assertEqual(len(self.cat_summary), 15)
        self.assertEqual({r["food_label"] for r in self.cat_summary}, set(PRIORITY_ORDER))

    def test_decision_parity_and_no_pending(self) -> None:
        w2_by_fn = {r["filename"]: r for r in self.w2_rows}
        master_by_fn = {r["filename"]: r for r in self.master}
        self.assertEqual(set(w2_by_fn.keys()), set(master_by_fn.keys()))

        diff_from_rec = 0
        for fn, m_row in master_by_fn.items():
            w_row = w2_by_fn[fn]
            self.assertIn(m_row["human_final_decision"], {"KEEP", "FLAG", "REJECT"})
            self.assertEqual(m_row["human_final_decision"], w_row["human_final_decision"])
            self.assertEqual(m_row["reviewer_status"], "confirmed")
            if m_row["human_final_decision"] != m_row["antigravity_recommendation"]:
                diff_from_rec += 1
        self.assertGreater(diff_from_rec, 0)

    def test_training_eligibility_strictly_keep_only(self) -> None:
        acc_fns = {r["filename"] for r in self.accepted}
        flg_fns = {r["filename"] for r in self.flagged}
        rej_fns = {r["filename"] for r in self.rejected}
        self.assertTrue(acc_fns.isdisjoint(flg_fns))
        self.assertTrue(acc_fns.isdisjoint(rej_fns))
        self.assertTrue(flg_fns.isdisjoint(rej_fns))

        for r in self.accepted:
            self.assertEqual(r["human_final_decision"], "KEEP")
            self.assertEqual(r["reviewer_status"], "confirmed")
            self.assertEqual(r["training_eligible"], "True")
        for r in self.flagged:
            self.assertEqual(r["human_final_decision"], "FLAG")
            self.assertEqual(r["training_eligible"], "False")
        for r in self.rejected:
            self.assertEqual(r["human_final_decision"], "REJECT")
            self.assertEqual(r["training_eligible"], "False")

        # Verify summary sums add up cleanly
        self.assertEqual(sum(int(r["total_reviewed"]) for r in self.cat_summary), 554)
        self.assertEqual(sum(int(r["keep_count"]) for r in self.cat_summary), len(self.accepted))
        self.assertEqual(sum(int(r["flag_count"]) for r in self.cat_summary), len(self.flagged))
        self.assertEqual(sum(int(r["reject_count"]) for r in self.cat_summary), len(self.rejected))

    def test_paths_readability_metadata_and_no_duplicates(self) -> None:
        self.assertEqual(len({r["filename"] for r in self.master}), 554)
        self.assertEqual(len({r["sha256"] for r in self.master}), 554)

        sha_splits = defaultdict(set)
        for r in self.master:
            p = Path(r["original_image_path"])
            self.assertTrue(p.exists(), f"Missing image {p}")
            self.assertEqual(sha256_file(p), r["sha256"])
            with Image.open(p) as im:
                im.load()
                self.assertEqual(im.size, (int(r["image_width"]), int(r["image_height"])))
            self.assertTrue(r["source_dataset"])
            self.assertTrue(r["original_source_url"])
            self.assertTrue(r["creator_or_attribution"])
            self.assertTrue(r["license"])
            self.assertNotEqual(r["license"].lower(), "unknown")
            if r["human_final_decision"] == "KEEP":
                sha_splits[r["sha256"]].add(r["v1_split_reference"])

        for sha_val, sp_set in sha_splits.items():
            self.assertEqual(len(sp_set), 1, f"SHA {sha_val} spans splits: {sp_set}")

    def test_protected_files_and_v1_reviews_unchanged(self) -> None:
        for p, expected in PROTECTED_BASELINE_HASHES.items():
            self.assertEqual(sha256_file(p), expected)
        for p in (
            REPORTS_DIR / "dabeli_human_decisions_v1.csv",
            REPORTS_DIR / "remaining_14_categories_human_decisions_v1.csv",
            V1_ALL_554_CSV,
        ):
            rows = read_csv_rows(p)
            self.assertTrue(all(r["human_final_decision"] == "pending" for r in rows))


if __name__ == "__main__":
    unittest.main()
