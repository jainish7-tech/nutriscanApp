from __future__ import annotations

import json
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
from collect_stage2_27_acquisition import OUT_S227_MANIFEST_CSV, S227_CKPT_DIR, S227_DIR
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "supplemental_dataset_api_v1"
EXPECTED_15_CLASSES = {
    "biryani", "chole_bhature", "dabeli", "dal", "dhokla",
    "dosa", "jalebi", "kathi_roll", "kofta", "naan",
    "pakora", "paneer_dish", "pani_puri", "pav_bhaji", "vada_pav",
}


class TestSupplementalDatasetApiV1(unittest.TestCase):
    def test_01_protected_assets_and_existing_decisions_preserved(self):
        for p_str, exp_hash in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_hash.lower(), f"Protected hash mismatch: {p}")

        # Verify reconciled Stage 2.25 baseline untouched
        c25 = read_csv_rows(DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(len(c25), 15)
        self.assertEqual(sum(int(r["confirmed_keep"]) for r in c25), 849)

        # Verify Stage 2.26 untouched
        s226 = read_csv_rows(OUT_S226_MANIFEST_CSV)
        self.assertEqual(len(s226), 129)
        self.assertEqual(len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()]), 19)

    def test_02_all_8_required_outputs_and_15_classes_present(self):
        required_files = [
            "candidate_image_manifest_v1.csv",
            "per_class_image_count_report_v1.csv",
            "license_verification_report_v1.csv",
            "duplicate_report_v1.csv",
            "failed_source_report_v1.csv",
            "human_review_queue_v1.csv",
            "sha256_integrity_report_v1.csv",
            "final_collection_summary_v1.md",
        ]
        for fn in required_files:
            self.assertTrue((OUT_DIR / fn).is_file(), f"Missing required output: {fn}")

        cls_rows = read_csv_rows(OUT_DIR / "per_class_image_count_report_v1.csv")
        self.assertEqual(len(cls_rows), 15)
        self.assertEqual({r["food_label"] for r in cls_rows}, EXPECTED_15_CLASSES)

        skipped = [r["food_label"] for r in cls_rows if r["collection_status"] == "SKIPPED_ALREADY_MEETS_TARGET_50"]
        completed = [r["food_label"] for r in cls_rows if r["collection_status"] == "COMPLETED"]
        self.assertEqual(len(skipped), 10)
        self.assertEqual(set(completed), {"dabeli", "dal", "kathi_roll", "kofta", "vada_pav"})

    def test_03_candidates_integrity_no_auto_keep_and_no_duplicates(self):
        man_rows = read_csv_rows(OUT_DIR / "candidate_image_manifest_v1.csv")
        rev_rows = read_csv_rows(OUT_DIR / "human_review_queue_v1.csv")
        sha_rows = read_csv_rows(OUT_DIR / "sha256_integrity_report_v1.csv")
        self.assertEqual(len(man_rows), len(rev_rows))
        self.assertTrue(all(r["integrity_status"] == "PASS_MATCH" for r in sha_rows))

        prior_shas: set[str] = set()
        prior_dhashes: list[int] = []
        prior_urls: set[str] = set()
        for p in [
            MANIFEST_V1_CSV,
            DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
            DATASET_DIR / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
            OUT_SUPP_MANIFEST_CSV,
            OUT_V2_MANIFEST_CSV,
            OUT_V3_MANIFEST_CSV,
            OUT_V4_MANIFEST_CSV,
            OUT_V5_MANIFEST_CSV,
            OUT_S226_MANIFEST_CSV,
            OUT_S227_MANIFEST_CSV,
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
                    else:
                        for col in ("final_image_path", "original_image_path", "local_image_path"):
                            lp_s = (r.get(col) or "").strip()
                            if lp_s and Path(lp_s).is_file():
                                prior_shas.add(sha256_file(Path(lp_s)))
                                with Image.open(lp_s) as im:
                                    prior_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
                                break
        for extra_dir in [S226_DIR / "pakora"] + [
            d for d in S227_DIR.iterdir() if d.is_dir() and d.name not in ("_checkpoints", "visual_review", "contact_sheets", "logs")
        ]:
            if extra_dir.is_dir():
                for ep in extra_dir.iterdir():
                    if ep.is_file():
                        prior_shas.add(sha256_file(ep))
                        with Image.open(ep) as im:
                            prior_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
        for ck in S227_CKPT_DIR.glob("*.json"):
            ckd = json.loads(ck.read_text(encoding="utf-8"))
            for r in ckd.get("manifest_rows", []):
                if r.get("sha256"):
                    prior_shas.add(r["sha256"].strip())
                if r.get("dhash"):
                    prior_dhashes.append(int(r["dhash"].strip(), 16))
                if r.get("original_source_url"):
                    prior_urls.add(r["original_source_url"].strip())

        seen_shas: set[str] = set()
        seen_dhashes: list[int] = []
        for r in man_rows:
            self.assertEqual(r["human_final_decision"], "pending")
            self.assertEqual(r["reviewer_status"], "pending")
            self.assertEqual(r["commercial_use_permission"], "YES")
            self.assertTrue(r["license_url"])
            self.assertTrue(r["creator_or_attribution"])
            self.assertTrue(r["original_source_url"])
            lp = Path(r["local_image_path"])
            self.assertTrue(lp.is_file(), f"Missing candidate image: {lp}")
            with Image.open(lp) as im:
                im.verify()
            with Image.open(lp) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
                self.assertGreaterEqual(min(rgb.size), 224)

            sh = r["sha256"]
            dh = int(r["dhash"], 16)
            self.assertEqual(sha256_file(lp), sh)
            self.assertNotIn(sh, prior_shas, f"SHA collision vs prior: {r['filename']}")
            self.assertNotIn(sh, seen_shas, f"Internal SHA collision: {r['filename']}")
            self.assertNotIn(r["original_source_url"], prior_urls, f"URL collision vs prior: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, kd) <= 8 for kd in prior_dhashes), f"Near dup vs prior: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, sd) <= 8 for sd in seen_dhashes), f"Internal near dup: {r['filename']}")
            seen_shas.add(sh)
            seen_dhashes.append(dh)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestSupplementalDatasetApiV1)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
