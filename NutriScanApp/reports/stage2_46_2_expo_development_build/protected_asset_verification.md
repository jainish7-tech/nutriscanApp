# NutriScan Stage 2.46.2 — Protected Models & Dataset Verification

- **Timestamp:** `2026-12-07T17:18:52+05:30`
- **Verification Script:** `J:\Nutriscan\ai_model\validate_stage2_44.py` -> **`Ran 3 tests in 26.021s` (`OK`)**
- **Direct SHA-256 Re-Check (`Get-FileHash` & Python `hashlib`):** All hashes match unchanged baselines.

## 1. Protected Dataset & NOVA Model SHA-256 Hashes

| Protected File | Verified SHA-256 | Status |
| --- | --- | --- |
| `J:\Nutriscan\ai_model\models\nova_model.joblib` | `1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a` | Match (`OK`) |
| `J:\Nutriscan\ai_model\dataset\nova_training_data.csv` | `62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05` | Match (`OK`) |
| `J:\Nutriscan\ai_model\dataset\processed\nutriscan_indian_food_database_v3.csv` | `edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57` | Match (`OK`) |
| `J:\Nutriscan\ai_model\dataset\image_recognition_v1\finalized_v1\accepted_training_manifest_v1.csv` | `8428a9f9ac67541587412ae2bd5eb669cada5c3e8fbd62449f211487eda8b6fa` | Match (`OK`) |
| `J:\Nutriscan\ai_model\dataset\image_recognition_v1\supplemental_finalized_v1\supplemental_accepted_manifest_v1.csv` | `1f55c508441ae2db038d2a200d3b2aff6b982ec768e8156ece10b8111d048fb9` | Match (`OK`) |

## 2. MobileNetV3 Food Recognition Model & Checkpoint Hashes

| File Path | Size (Bytes) | Verified SHA-256 | Status |
| --- | --- | --- | --- |
| `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\checkpoints\best_mobilenetv3_large.pt` | — | `f857fffc2055b7a24b3bed835d0db00238f443dfc2dcc789ec6afcfbbf42393d` | Unchanged |
| `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\exports\food_recognition_v2_mobilenetv3.onnx` | `16,875,863` | `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` | Unchanged |
| `J:\Nutriscan\NutriScanApp\assets\models\food_recognition_v2_mobilenetv3\food_recognition_v2_mobilenetv3.onnx` | `16,875,863` | `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` | Byte-identical to export |
| `J:\Nutriscan\NutriScanApp\assets\models\food_recognition_v2_mobilenetv3\export_config.json` | `1,856` | `795e1675d4ba6ff85965ca52568c11e0ce96e79e2893f2d99dd64c62b754aac8` | Present & verified |
| `J:\Nutriscan\NutriScanApp\assets\models\food_recognition_v2_mobilenetv3\model_metadata.json` | `2,907` | `501f05a9592345eb4f38723bd5f6b4bf2f92405b5a505f5e47ddb5c0d64b51fd` | Present & verified |
| `J:\Nutriscan\NutriScanApp\assets\models\food_recognition_v2_mobilenetv3\food_recognition_v2_mobilenetv3.sha256` | `197` | `cd4cba0ea0a3c59d8df13f21c13a19b3bf61ac2b3a8ca10a75b9c9eb591b34b4` | Present & verified |

- **NOVA Feature & App Preservation:** No NOVA prediction logic, training datasets, historical checkpoints, or Stage 2.47 features were added, altered, or retrained.
