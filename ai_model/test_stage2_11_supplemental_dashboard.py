from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from prepare_stage2_8b_review_system import BASE_DIR, PROTECTED_BASELINE_HASHES, REPORTS_DIR
from sync_stage2_11_supplemental_review import (
    SUPP_DIR,
    SUPP_VISUAL_DIR,
    TARGET_CATS,
    V1_REVIEW_CSV,
    V2_REVIEW_CSV,
    read_csv_rows,
    sync_supplemental_reviews,
)
from sync_stage2_8b_review_progress import sha256_file


class Stage211SupplementalDashboardTests(unittest.TestCase):
    def test_nodejs_dom_and_behavior_all_7_categories(self) -> None:
        proc = subprocess.run(
            ["node", str(BASE_DIR / "test_stage2_11_dashboard_dom.js")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node DOM tests failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("ALL_DOM_TESTS_PASSED", proc.stdout)

    def test_safe_sync_backup_and_conflict_guard_in_temp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_supp = Path(tmp) / "supp"
            tmp_supp.mkdir()
            shutil.copy2(V2_REVIEW_CSV, tmp_supp / V2_REVIEW_CSV.name)
            shutil.copytree(SUPP_DIR / "progress", tmp_supp / "progress")
            shutil.copytree(SUPP_VISUAL_DIR, tmp_supp / "visual_review")

            j1 = Path(tmp) / "batch1.json"
            j1.write_text(
                json.dumps(
                    {
                        "decisions": {
                            "dal_supp_0001.jpg": {"human_final_decision": "KEEP", "human_reason": "Clean dal"},
                            "naan_supp_0001.jpg": {"human_final_decision": "REJECT", "human_reason": "Blurry"},
                        }
                    }
                ),
                encoding="utf-8",
            )
            res = sync_supplemental_reviews(tmp_supp, import_json=j1, reason_tag="unit1")
            self.assertEqual(res["summary"]["reviewed"], 2)
            self.assertEqual(res["summary"]["KEEP"], 1)
            self.assertEqual(res["summary"]["REJECT"], 1)
            self.assertEqual(res["summary"]["pending"], 209)
            self.assertTrue(Path(res["backup_path"]).exists())

            # Verify conflicting import (REJECT over KEEP) raises unless forced
            j2 = Path(tmp) / "conflict.json"
            j2.write_text(
                json.dumps({"decisions": {"dal_supp_0001.jpg": {"human_final_decision": "FLAG", "human_reason": "Override"}}}),
                encoding="utf-8",
            )
            with self.assertRaises(RuntimeError):
                sync_supplemental_reviews(tmp_supp, import_json=j2, reason_tag="unit2")

    def test_v1_backups_finalized_and_protected_hashes_unchanged(self) -> None:
        v1_rows = read_csv_rows(V1_REVIEW_CSV)
        v2_rows = read_csv_rows(V2_REVIEW_CSV)
        self.assertEqual(len(v1_rows), 211)
        self.assertEqual(len(v2_rows), 211)
        self.assertTrue(all(r["human_final_decision"] == "pending" for r in v1_rows))
        self.assertTrue(all(r["human_final_decision"] == "pending" for r in v2_rows))

        # Preserve v1 HTML backups
        self.assertTrue((SUPP_VISUAL_DIR / "00_supplemental_dashboard_v1.html").exists())
        for c in TARGET_CATS:
            self.assertTrue((SUPP_VISUAL_DIR / f"{c}_review_v1.html").exists())
            self.assertTrue((SUPP_VISUAL_DIR / f"{c}_review_v2.html").exists())

        for p, expected in PROTECTED_BASELINE_HASHES.items():
            self.assertEqual(sha256_file(p), expected)


if __name__ == "__main__":
    unittest.main()
