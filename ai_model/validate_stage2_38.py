from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path
from PIL import Image, ImageOps

from audit_and_split_food_images_v1 import hamming_distance
from collect_stage2_11_supplemental import OUT_SUPP_MANIFEST_CSV
from collect_stage2_15_supplemental_v2 import OUT_V2_MANIFEST_CSV
from collect_stage2_17_supplemental_v3 import OUT_V3_MANIFEST_CSV
from collect_stage2_21_supplemental_v4 import OUT_V4_MANIFEST_CSV
from collect_stage2_23_supplemental_v5 import OUT_V5_MANIFEST_CSV
from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from collect_stage2_27_acquisition import OUT_S227_MANIFEST_CSV
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from run_stage2_38_flag_and_vada_pav import (
    OUT_FLAG_EXCL_CSV,
    OUT_READINESS_MD,
    OUT_REVIEW_CSV,
    OUT_VADA_DUP_CSV,
    OUT_VADA_LIC_CSV,
    OUT_VADA_MAN_CSV,
    OUT_VADA_QUAL_CSV,
    OUT_VALIDATION_MD,
    S36_ROOT,
    S37_DECISIONS_CSV,
    S37_MASTER_CSV,
    S38_ROOT,
    V1_ROOT,
    V2_ROOT,
)
from run_stage2_38_review_server import make_handler
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


class TestStage238FlagAndVadaPav(unittest.TestCase):
    def test_01_protected_hashes_and_prior_stages_untouched(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Hash mismatch: {p}")

        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)
        self.assertEqual(len(read_csv_rows(V2_ROOT / "samosa_collection_manifest.csv")), 100)
        self.assertEqual(len(read_csv_rows(S37_DECISIONS_CSV)), 724)

    def test_02_exact_11_flag_exclusions_preserved_files_intact(self):
        for p in [
            OUT_FLAG_EXCL_CSV, OUT_VADA_MAN_CSV, OUT_VADA_LIC_CSV,
            OUT_VADA_QUAL_CSV, OUT_VADA_DUP_CSV, OUT_REVIEW_CSV,
            OUT_READINESS_MD, OUT_VALIDATION_MD,
        ]:
            self.assertTrue(p.is_file(), f"Missing Stage 2.38 file: {p}")

        flags = read_csv_rows(OUT_FLAG_EXCL_CSV)
        self.assertEqual(len(flags), 11)
        self.assertEqual(dict(Counter(r["food_label"] for r in flags)), {"samosa": 6, "poha": 5})
        for r in flags:
            self.assertEqual(r["original_human_decision"], "FLAG")
            self.assertEqual(r["exclusion_status"], "EXCLUDED_FLAG_HUMAN_REVIEW")
            self.assertEqual(r["include_in_training_manifest"], "NO")
            self.assertTrue(Path(r["local_image_path"]).is_file(), "FLAG file must NOT be deleted")

    def test_03_vada_pav_candidates_pending_unique_and_server_isolated(self):
        man = read_csv_rows(OUT_VADA_MAN_CSV)
        rev = read_csv_rows(OUT_REVIEW_CSV)
        self.assertGreaterEqual(len(man), 2)
        self.assertLessEqual(len(man), 10)
        self.assertEqual(len(man), len(rev))

        prior_shas: set[str] = set()
        prior_dhashes: list[int] = []
        prior_urls: set[str] = set()
        for p in [
            MANIFEST_V1_CSV,
            V1_ROOT / "finalized_v1" / "master_human_review_final_v1.csv",
            V1_ROOT / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
            OUT_SUPP_MANIFEST_CSV, OUT_V2_MANIFEST_CSV, OUT_V3_MANIFEST_CSV,
            OUT_V4_MANIFEST_CSV, OUT_V5_MANIFEST_CSV, OUT_S226_MANIFEST_CSV, OUT_S227_MANIFEST_CSV,
            V1_ROOT / "stage2_29_training_readiness" / "stage2_29_image_integrity_report.csv",
            V1_ROOT / "supplemental_dataset_api_v1" / "candidate_image_manifest_v1.csv",
            V1_ROOT / "stage2_34_targeted_collection" / "stage2_34_collection_manifest.csv",
            V2_ROOT / "samosa_collection_manifest.csv",
            S36_ROOT / "stage2_36_candidate_manifest.csv",
            S37_MASTER_CSV,
        ]:
            if p.exists():
                for r in read_csv_rows(p):
                    if r.get("sha256"):
                        prior_shas.add(r["sha256"].strip())
                    if r.get("original_source_url"):
                        prior_urls.add(r["original_source_url"].strip())
                    if r.get("dhash"):
                        try:
                            prior_dhashes.append(int(r["dhash"].strip(), 16))
                        except Exception:
                            pass

        seen_shas: set[str] = set()
        seen_dhashes: list[int] = []
        sheets: set[Path] = set()
        for m, r in zip(man, rev):
            self.assertEqual(m["collection_status"], "PENDING_HUMAN_REVIEW")
            self.assertEqual(r["collection_status"], "PENDING_HUMAN_REVIEW")
            self.assertEqual(r["human_decision"], "")
            self.assertEqual(r["reviewer_notes"], "")
            lp = Path(m["local_image_path"])
            self.assertTrue(lp.is_file())
            with Image.open(lp) as im:
                im.verify()
            with Image.open(lp) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
                self.assertGreaterEqual(min(rgb.size), 224)

            sh = m["sha256"]
            dh = int(m["dhash"], 16)
            self.assertEqual(sha256_file(lp), sh)
            self.assertNotIn(sh, prior_shas)
            self.assertNotIn(sh, seen_shas)
            self.assertFalse(any(hamming_distance(dh, kd) <= 8 for kd in prior_dhashes))
            self.assertFalse(any(hamming_distance(dh, sd) <= 8 for sd in seen_dhashes))
            seen_shas.add(sh)
            seen_dhashes.append(dh)

            cs = S38_ROOT / r["contact_sheet_file"]
            self.assertTrue(cs.is_file())
            if cs not in sheets:
                with Image.open(cs) as sim:
                    sim.verify()
                sheets.add(cs)

        # Test Stage 2.38 review server inside isolated tempdir
        with tempfile.TemporaryDirectory() as tmp:
            qtmp = Path(tmp) / OUT_REVIEW_CSV.name
            shutil.copy2(OUT_REVIEW_CSV, qtmp)
            srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(qtmp))
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(f"http://127.0.0.1:{port}/api/queue") as resp:
                    items = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(items), len(man))
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage238FlagAndVadaPav)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
