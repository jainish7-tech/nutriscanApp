# NutriScan Stage 2.42 — Final Training Setup Report (PRE-TRAINING ONLY)

- **Generated at:** `2026-12-07T13:58:31+05:30`
- **Training Status:** **`NOT STARTED`** (waiting for explicit approval before executing `train_food_recognition_v2_mobilenetv3.py --approve-training`)
- **Versioned Output Directory:** `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3` (`0` pre-existing trained weights)
- **Dataset & Splits Verified:** `1045` eligible images (`train=730`, `val=156`, `test=159`, `15` classes, `seed=42`)
- **Pretrained Checkpoint Verified Offline:** `C:\Users\Jainish\.cache\torch\hub\checkpoints\mobilenet_v3_large-5c1a4163.pth` (`SHA-256=5c1a416349c4cf298f2a6a5e2600ed0ee55e604713578f5e74e6bc8bcaef7997`)
- **Configuration:** `MobileNetV3-Large` (`IMAGENET1K_V2`), `224x224`, `batch_size=16`, `AdamW(weight_decay=0.0001)`, Phase 1 warmup `5` epochs frozen (`lr=0.001`), Phase 2 fine-tune max `25` epochs (`backbone lr=0.00015`, `head lr=0.0005`, `CosineAnnealingLR`), early stopping on `val_macro_f1` (`patience=6`), CPU-only (`num_threads=6`).
- **Test Set Isolation:** `stage2_40_test_manifest.csv` (`159` images) is blocked from training/tuning and reserved exclusively for one-shot final evaluation after early stopping.
- **Protected Baseline SHA-256 Hashes (`5/5`):** `ALL PASS`

| Protected File | SHA-256 Status | Hash |
|---|---|---|
| `J:\Nutriscan\ai_model\models\nova_model.joblib` | **PASS** | `1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a` |
| `J:\Nutriscan\ai_model\dataset\nova_training_data.csv` | **PASS** | `62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05` |
| `J:\Nutriscan\ai_model\dataset\processed\nutriscan_indian_food_database_v3.csv` | **PASS** | `edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57` |
| `J:\Nutriscan\ai_model\dataset\image_recognition_v1\finalized_v1\accepted_training_manifest_v1.csv` | **PASS** | `8428a9f9ac67541587412ae2bd5eb669cada5c3e8fbd62449f211487eda8b6fa` |
| `J:\Nutriscan\ai_model\dataset\image_recognition_v1\supplemental_finalized_v1\supplemental_accepted_manifest_v1.csv` | **PASS** | `1f55c508441ae2db038d2a200d3b2aff6b982ec768e8156ece10b8111d048fb9` |
