# NutriScan V2 15-Class MobileNetV3-Large — Final Evaluation Report

- **Completed at:** `2026-12-07T15:08:33+05:30`
- **Epochs Completed:** `21` (Best Epoch: **`15`**, val macro-F1=`0.8514`, val loss=`1.06905`)
- **Total Training Duration:** `2202.14s` (`36.7 min`)
- **Held-Out Test Accuracy (`159` images):** **`0.7673`** (Top-3: `0.9182`)
- **Held-Out Test Macro-F1:** **`0.7639`** (Weighted-F1: `0.7686`)
- **Best Checkpoint:** `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\checkpoints\best_mobilenetv3_large.pt` (`17,097,707` bytes / `16.31 MB`, SHA-256 `f857fffc2055b7a24b3bed835d0db00238f443dfc2dcc789ec6afcfbbf42393d`)
- **Confusion Matrix:** `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\reports\final_test_confusion_matrix.csv`
- **Weakest Classes (Lowest F1):** `dal` (F1=0.5263, P=0.4545, R=0.625), `pav_bhaji` (F1=0.6667, P=1.0, R=0.5), `vada_pav` (F1=0.6667, P=0.8, R=0.5714)

## Per-Class Test Metrics

| Class | Support | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| `biryani` | 12 | 0.7143 | 0.8333 | 0.7692 |
| `chole_bhature` | 11 | 0.8889 | 0.7273 | 0.8 |
| `samosa` | 9 | 1.0 | 0.8889 | 0.9412 |
| `dal` | 8 | 0.4545 | 0.625 | 0.5263 |
| `dhokla` | 14 | 0.8333 | 0.7143 | 0.7692 |
| `dosa` | 11 | 0.5263 | 0.9091 | 0.6667 |
| `jalebi` | 11 | 1.0 | 1.0 | 1.0 |
| `poha` | 10 | 0.6667 | 0.8 | 0.7273 |
| `gulab_jamun` | 11 | 0.8462 | 1.0 | 0.9167 |
| `naan` | 12 | 0.8 | 0.6667 | 0.7273 |
| `pakora` | 9 | 1.0 | 0.6667 | 0.8 |
| `paneer_dish` | 12 | 0.7778 | 0.5833 | 0.6667 |
| `pani_puri` | 12 | 0.7333 | 0.9167 | 0.8148 |
| `pav_bhaji` | 10 | 1.0 | 0.5 | 0.6667 |
| `vada_pav` | 7 | 0.8 | 0.5714 | 0.6667 |

## Protected Hashes Verified Post-Training

- `J:\Nutriscan\ai_model\models\nova_model.joblib`: `PASS` (`1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a`)
- `J:\Nutriscan\ai_model\dataset\nova_training_data.csv`: `PASS` (`62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05`)
- `J:\Nutriscan\ai_model\dataset\processed\nutriscan_indian_food_database_v3.csv`: `PASS` (`edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57`)
- `J:\Nutriscan\ai_model\dataset\image_recognition_v1\finalized_v1\accepted_training_manifest_v1.csv`: `PASS` (`8428a9f9ac67541587412ae2bd5eb669cada5c3e8fbd62449f211487eda8b6fa`)
- `J:\Nutriscan\ai_model\dataset\image_recognition_v1\supplemental_finalized_v1\supplemental_accepted_manifest_v1.csv`: `PASS` (`1f55c508441ae2db038d2a200d3b2aff6b982ec768e8156ece10b8111d048fb9`)
