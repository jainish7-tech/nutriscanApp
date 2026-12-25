from __future__ import annotations

import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from prepare_stage2_8b_review_system import (
    PROTECTED_BASELINE_HASHES,
    V1_ALL_554_CSV,
    V1_WORKSHEETS_DIR,
    V2_ALL_554_CSV,
    V2_DASHBOARD_HTML,
    V2_PROGRESS_CSV,
    V2_PROGRESS_TXT,
    WORKFLOW_DIR,
)
from sync_stage2_8b_review_progress import (
    PRIORITY_ORDER,
    STATE_BLOCK_RE,
    create_non_overwriting_backup,
    read_csv_rows,
    run_sync,
    sha256_file,
    write_csv_rows,
    V2_WORKSHEET_COLS,
)


class Stage28BReviewSystemTests(unittest.TestCase):
    def test_v2_structure_counts_and_links(self) -> None:
        self.assertTrue(V2_DASHBOARD_HTML.exists())
        self.assertTrue(V2_ALL_554_CSV.exists())
        self.assertTrue(V2_PROGRESS_CSV.exists())
        self.assertTrue(V2_PROGRESS_TXT.exists())
        self.assertTrue((WORKFLOW_DIR / "backups").exists())

        dash_text = V2_DASHBOARD_HTML.read_text(encoding="utf-8")
        self.assertIn('name="viewport"', dash_text)
        m = STATE_BLOCK_RE.search(dash_text)
        self.assertIsNotNone(m)

        all_rows = read_csv_rows(V2_ALL_554_CSV)
        self.assertEqual(len(all_rows), 554)
        self.assertEqual(len({r["filename"] for r in all_rows}), 554)
        self.assertEqual(len({r["original_image_path"] for r in all_rows}), 554)

        cat_total = 0
        for idx, cat in enumerate(PRIORITY_ORDER, start=1):
            c_csv = WORKFLOW_DIR / "worksheets_v2" / f"{idx:02d}_{cat}_review_v2.csv"
            c_html = WORKFLOW_DIR / "visual_review" / f"{idx:02d}_{cat}_visual_review_v2.html"
            self.assertTrue(c_csv.exists())
            self.assertTrue(c_html.exists())
            c_rows = read_csv_rows(c_csv)
            cat_total += len(c_rows)
            html_txt = c_html.read_text(encoding="utf-8")
            self.assertIn('name="viewport"', html_txt)
            self.assertIn("Export Safe-Save JSON", html_txt)
            self.assertIn("Attribution:", html_txt)
            self.assertIn("License:", html_txt)
            self.assertIsNotNone(STATE_BLOCK_RE.search(html_txt))
        self.assertEqual(cat_total, 554)

    def test_no_recommendations_converted_and_v1_preserved(self) -> None:
        v1_rows = read_csv_rows(V1_ALL_554_CSV)
        v2_rows = read_csv_rows(V2_ALL_554_CSV)
        self.assertEqual(len(v1_rows), 554)
        for r in v1_rows:
            self.assertEqual(r["human_final_decision"], "pending")
            self.assertEqual(r["reviewer_status"], "pending")
        for r in v2_rows:
            self.assertEqual(r["human_final_decision"], "pending")
            self.assertEqual(r["reviewer_status"], "pending")
            self.assertTrue(Path(r["original_image_path"]).exists())

        for p, expected in PROTECTED_BASELINE_HASHES.items():
            self.assertEqual(sha256_file(p), expected)
        for idx, cat in enumerate(PRIORITY_ORDER, start=1):
            self.assertTrue((V1_WORKSHEETS_DIR / f"{idx:02d}_{cat}_review_v1.csv").exists())

    def test_safe_backup_non_overwrite_and_progress_sync_in_temp_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_wf = Path(tmp) / "wf"
            shutil.copytree(WORKFLOW_DIR / "worksheets_v2", tmp_wf / "worksheets_v2")
            shutil.copytree(WORKFLOW_DIR / "progress", tmp_wf / "progress")
            shutil.copytree(WORKFLOW_DIR / "visual_review", tmp_wf / "visual_review")

            # 1) Create two backups in the same second -> second must not overwrite first
            b1 = create_non_overwriting_backup(tmp_wf, reason_tag="unit")
            b2 = create_non_overwriting_backup(tmp_wf, reason_tag="unit")
            self.assertNotEqual(b1, b2)
            self.assertTrue(b1.exists() and b2.exists())

            # 2) Import JSON decisions -> updates CSVs, progress, and HTML embedded state
            json_path = Path(tmp) / "decisions.json"
            json_path.write_text(
                json.dumps(
                    {
                        "decisions": {
                            "dabeli_0001.jpg": {"human_final_decision": "KEEP", "human_reason": "Clear assembled bun"},
                            "dabeli_0004.jpg": {"human_final_decision": "REJECT", "human_reason": "Not food"},
                            "dal_0001.jpg": {"human_final_decision": "FLAG", "human_reason": "Mixed thali"},
                        }
                    }
                ),
                encoding="utf-8",
            )
            res = run_sync(tmp_wf, import_json=json_path, reason_tag="json_test")
            self.assertEqual(res["summary"]["reviewed_count"], 3)
            self.assertEqual(res["summary"]["pending_count"], 551)
            self.assertEqual(res["summary"]["human_keep"], 1)
            self.assertEqual(res["summary"]["human_flag"], 1)
            self.assertEqual(res["summary"]["human_reject"], 1)
            self.assertTrue(Path(res["backup_path"]).exists())

            # Verify dashboard and dabeli HTML embed updated decisions
            dash_txt = (tmp_wf / "visual_review" / "00_review_dashboard_v2.html").read_text(encoding="utf-8")
            self.assertIn('"d": "KEEP"', dash_txt)
            dabeli_html = (tmp_wf / "visual_review" / "01_dabeli_visual_review_v2.html").read_text(encoding="utf-8")
            self.assertIn('"d": "REJECT"', dabeli_html)

            # 3) Partial pending import must NOT erase previously confirmed KEEP unless allow_reset_pending=True
            partial_csv = Path(tmp) / "partial_dabeli.csv"
            dabeli_rows = read_csv_rows(tmp_wf / "worksheets_v2" / "01_dabeli_review_v2.csv")
            for r in dabeli_rows:
                if r["filename"] == "dabeli_0001.jpg":
                    r["human_final_decision"] = "pending"
                    r["human_reason"] = ""
                    r["reviewer_status"] = "pending"
                elif r["filename"] == "dabeli_0002.jpg":
                    r["human_final_decision"] = "KEEP"
                    r["human_reason"] = "Clear close-up"
            write_csv_rows(partial_csv, V2_WORKSHEET_COLS, dabeli_rows)

            res2 = run_sync(tmp_wf, import_csv=partial_csv, reason_tag="csv_merge")
            self.assertEqual(res2["summary"]["reviewed_count"], 4)
            self.assertEqual(res2["summary"]["human_keep"], 2)

            # 4) Invalid decision must raise ValueError cleanly
            bad_json = Path(tmp) / "bad.json"
            bad_json.write_text(json.dumps({"decisions": {"dabeli_0003.jpg": {"human_final_decision": "MAYBE"}}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                run_sync(tmp_wf, import_json=bad_json, reason_tag="bad_test")


if __name__ == "__main__":
    unittest.main()
