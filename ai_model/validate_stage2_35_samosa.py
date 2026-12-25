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


V1_ROOT = DATASET_DIR
V2_ROOT = DATASET_DIR.parent / "image_recognition_v2_15class_samosa"


class TestStage235SamosaV2(unittest.TestCase):
    def test_01_protected_hashes_and_dabeli_v1_preserved(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower(), f"Hash mismatch: {p}")

        # Verify Dabeli files and Stage 2.25 readiness intact in v1
        c25 = read_csv_rows(V1_ROOT / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        dab = [r for r in c25 if r["food_label"] == "dabeli"][0]
        self.assertEqual(int(dab["confirmed_keep"]), 15)
        self.assertTrue((V1_ROOT / "reviewed" / "accepted" / "dabeli" / "dabeli_0001.jpg").is_file())
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

    def test_02_v2_files_and_updated_15class_mapping(self):
        for fn in [
            "v2_15class_mapping.csv",
            "v2_15class_specification.md",
            "samosa_source_registry.csv",
            "samosa_collection_manifest.csv",
            "samosa_source_license_audit.csv",
            "samosa_quality_and_duplicate_report.csv",
            "samosa_human_review_queue.csv",
            "stage2_35_samosa_replacement_report.md",
        ]:
            self.assertTrue((V2_ROOT / fn).is_file(), f"Missing v2 file: {fn}")

        mp = read_csv_rows(V2_ROOT / "v2_15class_mapping.csv")
        active_15 = [r["class_slug"] for r in mp if not r["v2_status"].startswith("ARCHIVED")]
        archived = [r["class_slug"] for r in mp if r["v2_status"].startswith("ARCHIVED")]
        self.assertEqual(len(active_15), 15)
        self.assertIn("samosa", active_15)
        self.assertNotIn("dabeli", active_15)
        self.assertEqual(archived, ["dabeli"])

    def test_03_samosa_candidates_pending_quality_license_and_dedup(self):
        man = read_csv_rows(V2_ROOT / "samosa_collection_manifest.csv")
        rev = read_csv_rows(V2_ROOT / "samosa_human_review_queue.csv")
        self.assertGreaterEqual(len(man), 70)
        self.assertEqual(len(man), len(rev))

        prior_shas: set[str] = set()
        prior_dhashes: list[int] = []
        prior_urls: set[str] = set()
        for p in [
            MANIFEST_V1_CSV,
            V1_ROOT / "finalized_v1" / "master_human_review_final_v1.csv",
            V1_ROOT / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
            OUT_SUPP_MANIFEST_CSV, OUT_V2_MANIFEST_CSV, OUT_V3_MANIFEST_CSV,
            OUT_V4_MANIFEST_CSV, OUT_V5_MANIFEST_CSV, OUT_S226_MANIFEST_CSV,
            OUT_S227_MANIFEST_CSV,
            V1_ROOT / "stage2_29_training_readiness" / "stage2_29_image_integrity_report.csv",
            V1_ROOT / "supplemental_dataset_api_v1" / "candidate_image_manifest_v1.csv",
            V1_ROOT / "stage2_34_targeted_collection" / "stage2_34_collection_manifest.csv",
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
            self.assertEqual(m["license_verification_result"], "VERIFIED_COMMERCIAL_OPEN_LICENSE")
            self.assertTrue(m["creator_or_attribution"])
            self.assertTrue(m["license_url"])

            lp = Path(m["local_image_path"])
            self.assertTrue(lp.is_file(), f"Missing samosa image: {lp}")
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

            cs = V2_ROOT / r["contact_sheet_file"]
            self.assertTrue(cs.is_file(), f"Missing samosa contact sheet: {cs}")
            if cs not in sheets:
                with Image.open(cs) as sim:
                    sim.verify()
                sheets.add(cs)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage235SamosaV2)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
