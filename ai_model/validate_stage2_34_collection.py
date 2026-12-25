from __future__ import annotations

import sys
import unittest
from pathlib import Path
from PIL import Image, ImageOps

from audit_and_split_food_images_v1 import compute_dhash, hamming_distance
from collect_stage2_11_supplemental import OUT_SUPP_MANIFEST_CSV
from collect_stage2_15_supplemental_v2 import OUT_V2_MANIFEST_CSV
from collect_stage2_17_supplemental_v3 import OUT_V3_MANIFEST_CSV
from collect_stage2_21_supplemental_v4 import OUT_V4_MANIFEST_CSV
from collect_stage2_23_supplemental_v5 import OUT_V5_MANIFEST_CSV
from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from collect_stage2_27_acquisition import OUT_S227_MANIFEST_CSV
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_34_targeted_collection"
S29_INT_CSV = DATASET_DIR / "stage2_29_training_readiness" / "stage2_29_image_integrity_report.csv"


class TestStage234TargetedCollection(unittest.TestCase):
    def test_01_protected_hashes_and_prior_decisions_preserved(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Hash mismatch: {p}")

        c25 = read_csv_rows(DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(sum(int(r["confirmed_keep"]) for r in c25), 849)
        self.assertEqual(len(read_csv_rows(OUT_S226_MANIFEST_CSV)), 129)
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

    def test_02_all_required_reports_and_source_registry_present(self):
        required = [
            "stage2_34_collection_manifest.csv",
            "stage2_34_source_license_audit.csv",
            "stage2_34_quality_report.csv",
            "stage2_34_duplicate_report.csv",
            "stage2_34_source_registry.csv",
            "stage2_34_dataset_discovery_report.md",
            "stage2_34_collection_summary.md",
            "stage2_34_human_review_queue.csv",
        ]
        for fn in required:
            self.assertTrue((OUT_DIR / fn).is_file(), f"Missing output: {fn}")

        reg = read_csv_rows(OUT_DIR / "stage2_34_source_registry.csv")
        self.assertGreaterEqual(len(reg), 7)
        names = " | ".join(r["source_name"] for r in reg)
        for must in ["Openverse", "Wikimedia Commons", "Flickr", "Massive Indian Foods", "SohlHealth", "Khana", "RASOI"]:
            self.assertIn(must, names)

    def test_03_candidates_integrity_pending_only_and_no_global_dups(self):
        man = read_csv_rows(OUT_DIR / "stage2_34_collection_manifest.csv")
        rev = read_csv_rows(OUT_DIR / "stage2_34_human_review_queue.csv")
        self.assertEqual(len(man), len(rev))

        prior_shas: set[str] = set()
        prior_urls: set[str] = set()
        prior_dhashes: list[int] = []
        for p in [
            MANIFEST_V1_CSV,
            DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
            DATASET_DIR / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
            OUT_SUPP_MANIFEST_CSV, OUT_V2_MANIFEST_CSV, OUT_V3_MANIFEST_CSV,
            OUT_V4_MANIFEST_CSV, OUT_V5_MANIFEST_CSV, OUT_S226_MANIFEST_CSV,
            OUT_S227_MANIFEST_CSV, S29_INT_CSV,
            DATASET_DIR / "supplemental_dataset_api_v1" / "candidate_image_manifest_v1.csv",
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
        verified_sheets: set[Path] = set()
        for m, r in zip(man, rev):
            # Strict Rule 9: strictly PENDING and blank human fields
            self.assertEqual(m["collection_status"], "PENDING_HUMAN_REVIEW")
            self.assertEqual(r["collection_status"], "PENDING_HUMAN_REVIEW")
            self.assertEqual(r["human_decision"], "")
            self.assertEqual(r["reviewer_notes"], "")

            lp = Path(m["local_image_path"])
            self.assertTrue(lp.is_file(), f"Missing file: {lp}")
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
            self.assertNotIn(m["original_source_url"], prior_urls)
            self.assertFalse(any(hamming_distance(dh, kd) <= 8 for kd in prior_dhashes))
            self.assertFalse(any(hamming_distance(dh, sd) <= 8 for sd in seen_dhashes))
            seen_shas.add(sh)
            seen_dhashes.append(dh)

            cs = OUT_DIR / r["contact_sheet_file"]
            self.assertTrue(cs.is_file(), f"Missing contact sheet: {cs}")
            if cs not in verified_sheets:
                with Image.open(cs) as sim:
                    sim.verify()
                verified_sheets.add(cs)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage234TargetedCollection)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
