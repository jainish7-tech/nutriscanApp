# Stage 2.46.3 — Protected Models & Asset Integrity Verification

- **Timestamp:** `2026-12-07T17:41:30+05:30`
- **Verification Script:** `validate_stage2_44.py` -> **`Ran 3 tests in 27.935s` (`OK`)**
- **Direct Hash Check (`Get-FileHash`):** `SHA256` verified.

| Protected Asset | Verified SHA-256 | Size (Bytes) | Status |
| --- | --- | --- | --- |
| `J:\Nutriscan\NutriScanApp\assets\models\food_recognition_v2_mobilenetv3\food_recognition_v2_mobilenetv3.onnx` | `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` | `16,875,863` | Match |
| `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\exports\food_recognition_v2_mobilenetv3.onnx` | `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` | `16,875,863` | Match |
| `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\checkpoints\best_mobilenetv3_large.pt` | `f857fffc2055b7a24b3bed835d0db00238f443dfc2dcc789ec6afcfbbf42393d` | — | Unchanged |
| `J:\Nutriscan\ai_model\models\nova_model.joblib` | `1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a` | — | Verified by `validate_stage2_44.py` |
| Protected datasets (`nova_training_data.csv`, `nutriscan_indian_food_database_v3.csv`, `accepted_training_manifest_v1.csv`, `supplemental_accepted_manifest_v1.csv`) | Expected hashes matched | — | Verified by `validate_stage2_44.py` |
