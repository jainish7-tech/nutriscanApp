from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from build_stage2_37_human_review import (
    OUT_AUDIT_LOG_CSV,
    OUT_DECISIONS_CSV,
    OUT_DUP_EXCL_CSV,
    OUT_LIC_EXCL_CSV,
    OUT_MASTER_CSV,
    OUT_PROGRESS_CSV,
    OUT_READINESS_MD,
    OUT_VALIDATION_MD,
    S37_ROOT,
    UI_DIR,
    V1_ROOT,
    V2_ROOT,
)
from collect_stage2_26_expanded import S226_DIR
from run_stage2_37_review_server import make_handler
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


class TestStage237HumanVerificationWorkspace(unittest.TestCase):
    def test_01_protected_hashes_and_v1_v2_untouched(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Hash mismatch: {p}")

        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)
        self.assertTrue((V1_ROOT / "reviewed" / "accepted" / "dabeli" / "dabeli_0001.jpg").is_file())
        self.assertEqual(len(read_csv_rows(V2_ROOT / "samosa_collection_manifest.csv")), 100)

    def test_02_all_required_files_exist_and_zero_fabricated_decisions(self):
        for p in [
            OUT_MASTER_CSV, OUT_DECISIONS_CSV, OUT_AUDIT_LOG_CSV, OUT_PROGRESS_CSV,
            OUT_LIC_EXCL_CSV, OUT_DUP_EXCL_CSV, OUT_READINESS_MD, OUT_VALIDATION_MD,
            UI_DIR / "index.html",
        ]:
            self.assertTrue(p.is_file(), f"Missing Stage 2.37 file: {p}")

        master = read_csv_rows(OUT_MASTER_CSV)
        self.assertGreater(len(master), 700)
        self.assertEqual(len(read_csv_rows(OUT_DECISIONS_CSV)), 0)
        self.assertEqual(len(read_csv_rows(OUT_AUDIT_LOG_CSV)), 0)

        seen_ids: set[str] = set()
        seen_paths: set[str] = set()
        for r in master:
            self.assertNotIn(r["candidate_id"], seen_ids)
            seen_ids.add(r["candidate_id"])
            rp = str(Path(r["local_image_path"]).resolve())
            self.assertNotIn(rp, seen_paths)
            seen_paths.add(rp)
            self.assertTrue(Path(r["local_image_path"]).is_file(), f"Missing image: {r['local_image_path']}")
            self.assertEqual(r["human_decision"], "")
            self.assertEqual(r["reviewer_name"], "")
            self.assertEqual(r["reviewer_notes"], "")

    def test_03_local_review_server_end_to_end_isolated_tempdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for p in [OUT_MASTER_CSV, OUT_DECISIONS_CSV, OUT_AUDIT_LOG_CSV, OUT_PROGRESS_CSV]:
                shutil.copy2(p, tmp_dir / p.name)

            handler = make_handler(tmp_dir, UI_DIR)
            srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                base = f"http://127.0.0.1:{port}"
                with opener.open(f"{base}/") as r:
                    self.assertEqual(r.status, 200)
                    self.assertIn("NutriScan Stage 2.37", r.read().decode("utf-8"))

                with opener.open(f"{base}/api/state") as r:
                    st = json.loads(r.read().decode("utf-8"))
                self.assertGreater(len(st["items"]), 700)

                eligible = next(x for x in st["items"] if x["eligibility_precheck"] == "ELIGIBLE_FOR_HUMAN_REVIEW")
                with opener.open(f"{base}/image?candidate_id={eligible['candidate_id']}") as r:
                    self.assertEqual(r.status, 200)
                    self.assertGreater(len(r.read()), 1000)

                def post_dec(cid, dec, note):
                    req = urllib.request.Request(
                        f"{base}/api/decision",
                        data=json.dumps({"candidate_id": cid, "human_decision": dec, "reviewer_name": "tester", "reviewer_notes": note}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with opener.open(req) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                # Initial KEEP, duplicate no-op prevention, then update to REJECT
                r1 = post_dec(eligible["candidate_id"], "KEEP", "clear samosa")
                self.assertEqual(r1["status"], "SAVED")
                r2 = post_dec(eligible["candidate_id"], "KEEP", "clear samosa")
                self.assertEqual(r2["status"], "NO_OP_DUPLICATE_PREVENTED")
                r3 = post_dec(eligible["candidate_id"], "REJECT", "changed mind")
                self.assertEqual(r3["status"], "SAVED")

                audit_rows = read_csv_rows(tmp_dir / OUT_AUDIT_LOG_CSV.name)
                self.assertEqual(len(audit_rows), 2)
                self.assertEqual(audit_rows[0]["action_type"], "INITIAL_DECISION")
                self.assertEqual(audit_rows[1]["action_type"], "UPDATE_DECISION")
                self.assertEqual(audit_rows[1]["previous_decision"], "KEEP")
                self.assertEqual(audit_rows[1]["new_decision"], "REJECT")

                # Hard license exclusion must block KEEP with 409
                lic_excl = next((x for x in st["items"] if x["eligibility_precheck"] == "LICENSE_PROVENANCE_EXCLUSION"), None)
                if lic_excl:
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        post_dec(lic_excl["candidate_id"], "KEEP", "should fail")
                    self.assertEqual(ctx.exception.code, 409)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage237HumanVerificationWorkspace)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
