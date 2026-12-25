from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from setup_stage2_42_training import (
    EXPECTED_PRETRAINED_SHA256,
    MODEL_V2_DIR,
    OUT_CLASS_MAPPING,
    OUT_CONFIG_SNAPSHOT,
    OUT_SETUP_REPORT,
    PRETRAINED_CKPT_PATH,
    S39_MANIFEST,
    S40_ALL,
    S40_TEST,
    S40_TRAIN,
    S40_VAL,
)
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from train_food_recognition_v2_mobilenetv3 import build_offline_mobilenet_v3_large
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


AI_ROOT = Path(r"J:\Nutriscan\ai_model")


class TestStage242FinalTrainingSetup(unittest.TestCase):
    def test_01_protected_hashes_and_nova_untouched(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower())

    def test_02_output_dir_prepared_with_zero_trained_weights(self):
        self.assertTrue(MODEL_V2_DIR.is_dir())
        self.assertTrue(OUT_CONFIG_SNAPSHOT.is_file())
        self.assertTrue(OUT_CLASS_MAPPING.is_file())
        self.assertTrue(OUT_SETUP_REPORT.is_file())

        ckpt_files = list((MODEL_V2_DIR / "checkpoints").rglob("*"))
        self.assertEqual([p for p in ckpt_files if p.is_file()], [], "Checkpoints folder must be empty before approval")
        self.assertEqual(
            [p for p in MODEL_V2_DIR.rglob("*") if p.is_file() and p.suffix.lower() in {".pt", ".pth", ".onnx", ".joblib"}],
            [],
        )

        snap = json.loads(OUT_CONFIG_SNAPSHOT.read_text(encoding="utf-8"))
        self.assertFalse(snap["training_executed"])
        self.assertEqual(snap["random_seed"], 42)
        self.assertEqual(snap["training"]["model_backbone"], "mobilenet_v3_large")
        self.assertEqual(snap["training"]["weights"], "IMAGENET1K_V2")
        self.assertEqual(snap["training"]["input_image_size"], [224, 224])
        self.assertEqual(snap["training"]["batch_size"], 16)
        self.assertEqual(snap["training"]["optimizer"], "AdamW")
        self.assertEqual(snap["training"]["weight_decay"], 0.0001)
        self.assertEqual(snap["training"]["schedule"]["phase_1_head_warmup_epochs"], 5)
        self.assertEqual(snap["training"]["schedule"]["phase_2_finetune_max_epochs"], 25)
        self.assertEqual(snap["training"]["early_stopping"]["monitor_metric"], "val_macro_f1")

        cm = json.loads(OUT_CLASS_MAPPING.read_text(encoding="utf-8"))
        self.assertEqual(cm["num_classes"], 15)
        self.assertEqual(sum(d["total_count"] for d in cm["per_class_details"]), 1045)
        self.assertEqual(sum(d["train_count"] for d in cm["per_class_details"]), 730)
        self.assertEqual(sum(d["val_count"] for d in cm["per_class_details"]), 156)
        self.assertEqual(sum(d["test_count"] for d in cm["per_class_details"]), 159)

    def test_03_dataset_splits_and_offline_checkpoint_valid(self):
        self.assertEqual(len(read_csv_rows(S39_MANIFEST)), 1045)
        self.assertEqual(len(read_csv_rows(S40_ALL)), 1045)
        self.assertEqual(len(read_csv_rows(S40_TRAIN)), 730)
        self.assertEqual(len(read_csv_rows(S40_VAL)), 156)
        self.assertEqual(len(read_csv_rows(S40_TEST)), 159)

        self.assertTrue(PRETRAINED_CKPT_PATH.is_file())
        self.assertEqual(sha256_file(PRETRAINED_CKPT_PATH).lower(), EXPECTED_PRETRAINED_SHA256)
        model = build_offline_mobilenet_v3_large(PRETRAINED_CKPT_PATH, 15)
        self.assertEqual(sum(p.numel() for p in model.parameters()), 4221247)
        self.assertEqual(model.classifier[3].out_features, 15)

    def test_04_training_script_guard_and_dry_run(self):
        py = sys.executable
        script = str(AI_ROOT / "train_food_recognition_v2_mobilenetv3.py")
        res_no_flag = subprocess.run([py, script], capture_output=True, text=True)
        self.assertNotEqual(res_no_flag.returncode, 0)
        self.assertIn("--approve-training", res_no_flag.stderr + res_no_flag.stdout)

        res_dry = subprocess.run([py, script, "--dry-run-verify"], capture_output=True, text=True)
        self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
        self.assertIn("DRY_RUN_VERIFY_OK", res_dry.stdout)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage242FinalTrainingSetup)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
