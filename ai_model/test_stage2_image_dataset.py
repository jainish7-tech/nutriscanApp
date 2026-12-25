"""
Verification tests for NutriScan Phase 3 – Stage 2 (Indian Food Image Dataset v1).
"""

import csv
import hashlib
import unittest
from collections import defaultdict
from pathlib import Path

from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
V1_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
MANIFEST_PATH = V1_DIR / "manifests" / "dataset_manifest_v1.csv"
SPLITS_PATH = V1_DIR / "manifests" / "dataset_splits_v1.csv"
LABEL_MAP_PATH = V1_DIR / "labels" / "indian_food_image_label_map_v1.csv"
PHASE2_DB_PATH = BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class Stage2ImageDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
            cls.manifest = list(csv.DictReader(fh))
        with SPLITS_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
            cls.splits = list(csv.DictReader(fh))
        with LABEL_MAP_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
            cls.label_map = list(csv.DictReader(fh))
        with PHASE2_DB_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
            cls.phase2_ids = {r["record_id"] for r in csv.DictReader(fh)}

    def test_all_manifest_paths_exist_and_provenance_recorded(self):
        self.assertGreater(len(self.manifest), 0)
        for row in self.manifest:
            raw_p = V1_DIR / row["relative_image_path"]
            rev_p = V1_DIR / row["reviewed_relative_path"]
            self.assertTrue(raw_p.exists(), f"Missing raw image: {raw_p}")
            self.assertTrue(rev_p.exists(), f"Missing reviewed image: {rev_p}")
            self.assertTrue(row["source_dataset"])
            self.assertTrue(row["original_source_url"])
            self.assertTrue(row["creator_or_attribution"])
            self.assertTrue(row["license"])
            self.assertNotEqual(row["license"].lower(), "unknown")
            self.assertTrue(row["download_date"])

    def test_every_accepted_image_opens_and_matches_hash_and_label(self):
        valid_labels = {r["food_label"] for r in self.label_map}
        self.assertEqual(len(valid_labels), 15)

        accepted = [r for r in self.manifest if r["review_status"] == "accepted"]
        self.assertGreater(len(accepted), 0)

        for row in accepted:
            self.assertIn(row["food_label"], valid_labels)
            p = V1_DIR / row["reviewed_relative_path"]
            self.assertEqual(sha256(p), row["sha256"], row["image_id"])
            with Image.open(p) as im:
                im.verify()
            with Image.open(p) as im:
                im.load()
                self.assertEqual(im.size[0], int(row["image_width"]))
                self.assertEqual(im.size[1], int(row["image_height"]))

    def test_splits_prevent_duplicate_and_creator_leakage(self):
        accepted_ids = {r["image_id"] for r in self.manifest if r["review_status"] == "accepted"}
        split_ids = {r["image_id"] for r in self.splits}
        self.assertEqual(accepted_ids, split_ids)

        sha_to_splits = defaultdict(set)
        dupgroup_to_splits = defaultdict(set)
        label_splits = defaultdict(lambda: defaultdict(int))

        for row in self.splits:
            sha_to_splits[row["sha256"]].add(row["split"])
            if row["duplicate_group"]:
                dupgroup_to_splits[row["duplicate_group"]].add(row["split"])
            label_splits[row["food_label"]][row["split"]] += 1

        for s, sp_set in sha_to_splits.items():
            self.assertEqual(len(sp_set), 1, f"SHA {s} leaked across splits: {sp_set}")
        for dg, sp_set in dupgroup_to_splits.items():
            self.assertEqual(len(sp_set), 1, f"Duplicate group {dg} leaked across splits: {sp_set}")

        for lbl in {r["food_label"] for r in self.label_map}:
            self.assertGreater(label_splits[lbl]["train"], 0, f"No train images for {lbl}")

    def test_phase2_mappings_valid_and_flagged_where_ambiguous(self):
        self.assertEqual(len(self.label_map), 15)
        for m in self.label_map:
            ids = [x for x in m["matching_phase2_food_ids"].split(";") if x]
            for fid in ids:
                self.assertIn(fid, self.phase2_ids, f"Invalid Phase 2 ID {fid} for {m['food_label']}")
            if m["matching_status"] != "exact_single_match":
                self.assertEqual(m["manual_review_required"], "True")

    def test_nova_model_and_training_data_unchanged(self):
        self.assertEqual(
            sha256(BASE_DIR / "models" / "nova_model.joblib"),
            "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
        )
        self.assertEqual(
            sha256(BASE_DIR / "dataset" / "nova_training_data.csv"),
            "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
        )


if __name__ == "__main__":
    unittest.main()
