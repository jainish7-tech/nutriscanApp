# NutriScan Stage 2.49 — AI Food Recognition Validation Report

**Date:** 2026-12-07
**Scope:** Audit and validation of the existing MobileNetV3-Large 15-class food recognition model (`food_recognition_v2_mobilenetv3`) and the Android/JS inference pipeline in `J:\Nutriscan\NutriScanApp` (with reference artifacts under `J:\Nutriscan\ai_model`).
**Audit Constraint:** Validation-only stage. No model retraining, ONNX replacement, class-mapping edits, confidence-threshold changes, database schema changes, APK builds, or device installations were performed.

---

## Executive Summary & Stage 2.49 Status Matrix

| Validation Area | Status | Key Observed Evidence |
| --- | --- | --- |
| **A. Model, Metadata, Class Mapping & Integrity** | **PASS** | `mobilenet_v3_large`, FP32 opset 17 / IR 8, static `[1, 3, 224, 224]` -> `[1, 15]`. Protected hashes verified untouched (`6bee6519...` ONNX export & bundled app asset; `f857fffc...` PyTorch checkpoint). Zero leakage in dataset splits (`730` train / `156` val / `159` test = `1,045` total). |
| **B. Android Preprocessing Core Math (`preprocessRgbaToNchwFloat32`)** | **PASS** | Exact 224x224 center crop, RGB channel order, ImageNet mean `[0.485, 0.456, 0.406]` & std `[0.229, 0.224, 0.225]`, NCHW `[1, 3, 224, 224]`, identical `0..14` `MODEL_CLASSES`, stable softmax. Bit-exact on raw RGB pixels (`maxTensorDiff = 4.77e-7`, `maxLogitDiff = 2.68e-6`). |
| **B/G. End-to-End Android Capture -> JPEG Decode Pipeline** | **NEEDS REVIEW** | `ImageManipulator` JPEG re-encode (`compress: 0.92`, `4:2:0` subsampling) + pure-JS `jpeg-js` decode causes `maxLogitDiff` of `0.654–1.055` (clean JPEG) and up to `2.312` (simulated Glide two-stage resize), yielding `92.06%` (`290/315`) and `90.48%` (`285/315`) Top-1 agreement with Python. Bypassing EXIF rotation (raw JPEG bytes into `recognizeFoodFromJpegBytes`) drops Top-1 agreement on `Orientation != 1` images (`59/315`) to `81.36%` (`48/59`). |
| **C. PyTorch vs ONNX Parity (`315` Val+Test Images)** | **PASS** | `100.00%` Top-1 (`156/156` val, `159/159` test) and `100.00%` Top-3 (`156/156`, `159/159`) agreement. Max logit diff `1.097e-5` (val) / `1.049e-5` (test); max prob diff `2.32e-6` / `1.79e-6`. |
| **D/E. Overall & Weak-Class Generalization** | **NEEDS REVIEW** | Overall Test (`159`): Top-1 Acc `76.73%`, Top-3 Acc `91.82%`, Macro-F1 `0.7639`, Weighted-F1 `0.7686`. Val (`156`): Top-1 Acc `85.90%`, Top-3 Acc `94.87%`. Weak test F1 on `dal` (`0.5263`), `dosa` (`0.6667`, 9 false positives), `paneer_dish` (`0.6667`, val `1.0` recall -> test `0.5833`), `pav_bhaji` (`0.6667`, `0.50` recall), `vada_pav` (`0.6667`, `0.5714` recall). |
| **F. Confidence Thresholds & Manual Override** | **PASS** (Safety) / **NEEDS REVIEW** (UX Rate) | `< 60%` unconfirmed guard keeps confirmed accuracy at `95.45%` (val, `88/156` confirmed) and `95.18%` (test, `83/159` confirmed), allowing only `4` false confirmations on each split. Note `47.8%` of test images trigger `"Needs Manual Confirm"` due to `label_smoothing=0.1` flattening peak probabilities. On a 15-class simplex, `top1 >= 0.60` mathematically guarantees `margin >= 0.20 > 0.15` (`margin_below_15_while_ge60 = 0`). |
| **G. Offline DB Resolution After Recognition** | **NEEDS REVIEW** | Auditing `indianFoodService.js` against offline `indianFoodsCore.json` (`1,014` records) reveals misleading top hits for `dal` (`"Moong dal halwa"`) and `pakora` (`"Fish pakora/pakoda"`), and `0` offline core records (`null`) for `jalebi`, `pani_puri`, and `vada_pav`. |
| **H. Error Recovery & Manual Fallback** | **PASS** | `FoodRecognitionScreen.js` keeps full manual override pills (`MODEL_CLASSES`), `"Search Full Indian Food Database"`, and Stage 2.48.2 `"Continue Manually Instead"` error fallback; failures never block manual food logging. |
| **G. Physical Phone Verification (On-Device)** | **NEEDS REVIEW** | Automated Node (`65/65`), backend (`3/3`), ONNX export (`3/3`), and Stage 2.40 split checks (`2/2`) pass after final test edits, but no physical Android device (`adb`) is attached on host to confirm live camera scan repeatability or real-world phone camera predictions on hardware. |

---

## A. Model, Configuration, Class Mapping & Integrity Audit

Inspected artifacts under `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\`:
- **Architecture & Runtime Format** (`exports\model_metadata.json`, `exports\export_config.json`, `training_config_snapshot.json`):
  - Backbone/Head: `mobilenet_v3_large`, classifier linear head with `15` output classes, best checkpoint from epoch `15/21`, seed `42`.
  - Loss & Training: `AdamW`, `CrossEntropyLoss(label_smoothing=0.1, weight=inv_sqrt_class_weights)`.
  - ONNX Export: FP32, opset `17`, IR `8`, static input tensor `input: [1, 3, 224, 224]`, output tensor `logits: [1, 15]`, ImageNet normalization mean `[0.485, 0.456, 0.406]`, std `[0.229, 0.224, 0.225]`.
- **SHA-256 Integrity Verification (Re-verified via `Get-FileHash` and Python):**
  - PyTorch checkpoint (`checkpoints\best_mobilenetv3_large.pt`):
    `f857fffc2055b7a24b3bed835d0db00238f443dfc2dcc789ec6afcfbbf42393d` (matches metadata)
  - Canonical ONNX export (`exports\food_recognition_v2_mobilenetv3.onnx`, `16,875,863` bytes):
    `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` (matches metadata)
  - Bundled Android/Expo app asset (`J:\Nutriscan\NutriScanApp\assets\models\food_recognition_v2_mobilenetv3\food_recognition_v2_mobilenetv3.onnx`):
    `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` (exact byte-for-byte match)
  - Protected Stage 1/2/NOVA hashes verified intact via `validate_stage2_44.py` (`test_01_protected_hashes_and_deliverables_exist`: ok) and `final_evaluation_report.md` (`5/5` PASS).
- **Dataset Splits & Class Mapping (`class_mapping.json`):**
  - `15` classes indexed `0..14`, totaling `1,045` curated images (`730` train / `156` val / `159` test), zero train/val/test leakage verified by `validate_stage2_40.py` (`2/2` tests OK).
  - Exact index ordering `0..14` verified identical between `class_mapping.json` and `MODEL_CLASSES` in `src\utils\foodImagePreprocess.js` by `stage2_49_ai_validation_parity.test.mjs` (`Stage 2.49 Parity 1`).

---

## B. Android Preprocessing & Inference Pipeline Verification

Inspected `src\utils\foodImagePreprocess.js`, `src\services\foodRecognitionService.js`, and `src\screens\FoodRecognitionScreen.js`:

1. **Resize & Center Crop Math (`PASS`):**
   - Training/eval transform (`training_config_snapshot.json`): `Resize(256)` (shorter edge -> 256, aspect preserved), `CenterCrop(224)`.
   - JS `preprocessRgbaToNchwFloat32` applies exact centered `224x224` crop and ImageNet normalization `(pixel/255 - mean[c]) / std[c]` into `Float32Array` NCHW `[1, 3, 224, 224]`.
   - Controlled isolation on `biryani_0014.jpg`:
     - PIL `T.Compose` vs manual PIL bilinear + normalize: `0` difference.
     - JS `preprocessRgbaToNchwFloat32` on exact raw RGB pixels: `maxTensorDiff = 4.76837158203125e-7`, `maxLogitDiff = 2.682209014892578e-6`.
2. **RGB Channel Order, NCHW Layout, Class Ordering & Softmax (`PASS`):**
   - `jpeg-js` outputs RGBA; alpha channel is ignored and R, G, B planes map to channels `0, 1, 2` in NCHW stride order (`H*W`).
   - Logits `[1, 15]` pass through `analyzeFoodLogits` with numerically stable max-subtracted softmax, producing probabilities summing to `1.0` over identical `0..14` class labels.
3. **JPEG Recompression & EXIF Orientation Drift Across All `315` Val+Test Images (`NEEDS REVIEW`):**
   - Controlled audit across all `156` val + `159` test images (`315` total, containing `59` EXIF `Orientation != 1` images and `16` non-JPEG files):
     - **Clean EXIF-transposed bilinear resize -> JPEG -> `jpeg-js` -> `preprocessRgbaToNchwFloat32`:** `290/315` (`92.06%`) Top-1 agreement with PyTorch reference, `maxLogitDiffClean = 1.0547` (isolated on `biryani_0014.jpg`: JPEG `0.95` + `jpeg-js` decode adds `0.6544` logit drift).
     - **Simulated Android `ImageManipulator` (`~345px` Glide bound -> `256px` resize -> JPEG `compress: 0.92` -> `jpeg-js`):** `285/315` (`90.48%`) Top-1 agreement with PyTorch reference, `maxLogitDiffAndroid92 = 2.312`.
     - **Raw File Without EXIF Rotation (direct JPEG bytes into `recognizeFoodFromJpegBytes`):** Tested on `299` JPEGs -> `261/299` (`87.29%`) agreement overall, dropping to **`48/59` (`81.36%`)** on rotated JPEGs (`Orientation != 1`). While the camera/gallery path goes through `expo-image-manipulator` (Glide) which handles EXIF orientation, direct calls bypassing Glide lose EXIF orientation correction because `jpeg-js` decodes raw coded pixel orientation without reading EXIF orientation tags.

---

## C. PyTorch vs ONNX Reference Parity (`315` Images)

Executed read-only parity audit comparing `checkpoints\best_mobilenetv3_large.pt` (PyTorch) against `exports\food_recognition_v2_mobilenetv3.onnx` (`onnxruntime`) across all `156` validation and `159` held-out test images:

| Split | Samples | Top-1 Agreement | Top-3 Agreement | Max Logit Diff | Max Prob Diff |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Validation (`val_156`)** | `156` | `156/156` (`100.00%`) | `156/156` (`100.00%`) | `1.097e-05` | `2.32e-06` |
| **Held-Out Test (`test_159`)** | `159` | `159/159` (`100.00%`) | `159/159` (`100.00%`) | `1.049e-05` | `1.79e-06` |

Verified additionally inside Node.js (`tests\stage2_49_ai_validation_parity.test.mjs`, `Stage 2.49 Parity 2`): JS `preprocessRgbaToNchwFloat32` + `onnxruntime-node` matches PyTorch/torchvision tensor and logits cleanly.

---

## D. Per-Class Validation & Held-Out Test Performance (All 15 Classes)

Summary metrics:
- **Validation (`156` images):** Top-1 Acc `0.8590`, Top-3 Acc `0.9487`, Mean Top-1 Conf (correct `0.6758`, wrong `0.4041`).
- **Held-Out Test (`159` images):** Top-1 Acc `0.7673`, Top-3 Acc `0.9182`, Macro-F1 `0.7639`, Weighted-F1 `0.7686`, Cross-Entropy Loss `1.17034`, Mean Top-1 Conf (correct `0.6851`, wrong `0.3611`).

### Held-Out Test (`159`) & Validation (`156`) Per-Class Breakdown

| Class (Index Order / Group) | Train / Val / Test | Val P / R / F1 (Top-3) | Test P / R / F1 (Top-3) | Test Mean Top-1 p | Test Missed To (`fn_to`) / False Pos From (`fp_from`) |
| --- | --- | --- | --- | ---: | --- |
| `biryani` | — / — / 12 | — | 0.7143 / 0.8333 / 0.7692 (0.9167) | — | — |
| `chole_bhature` | — / — / 11 | — | 0.8889 / 0.7273 / 0.8000 (0.9091) | — | — |
| `samosa` | — / — / 9 | — | 1.0000 / 0.8889 / 0.9412 (0.8889) | — | — |
| `dal` *(Weak)* | 37 / 8 / 8 *(53)* | 1.0000 / 0.6250 / 0.7692 (1.0000) | 0.4545 / 0.6250 / **0.5263** (0.7500) | 0.5403 | `fn_to`: `pani_puri:3`; `fp_from`: `dosa:1, naan:1, paneer_dish:2, pav_bhaji:2` |
| `dhokla` | — / — / 14 | — | 0.8333 / 0.7143 / 0.7692 (1.0000) | — | — |
| `dosa` *(Weak Precision)* | 49 / 10 / 11 *(70)* | 0.7000 / 0.7000 / 0.7000 (0.8000) | 0.5263 / 0.9091 / **0.6667** (1.0000) | 0.6189 | `fn_to`: `dal:1`; `fp_from`: `biryani:1, chole_bhature:2, dhokla:1, naan:2, pani_puri:1, pav_bhaji:2` (`9` FP) |
| `jalebi` | — / — / 11 | — | 1.0000 / 1.0000 / 1.0000 (1.0000) | — | — |
| `poha` | — / — / 10 | — | 0.6667 / 0.8000 / 0.7273 (1.0000) | — | — |
| `gulab_jamun` | — / — / 11 | — | 0.8462 / 1.0000 / 0.9167 (1.0000) | — | — |
| `naan` | — / — / 12 | — | 0.8000 / 0.6667 / 0.7273 (1.0000) | — | — |
| `pakora` | — / — / 9 | — | 1.0000 / 0.6667 / 0.8000 (1.0000) | — | — |
| `paneer_dish` *(Weak)* | 56 / 12 / 12 *(80)* | 0.8571 / 1.0000 / 0.9231 (1.0000) | 0.7778 / 0.5833 / **0.6667** (0.6667) | 0.4914 | `fn_to`: `vada_pav:1, dal:2, dhokla:1, poha:1`; `fp_from`: `chole_bhature:1, pakora:1` |
| `pani_puri` | — / — / 12 | — | 0.7333 / 0.9167 / 0.8148 (1.0000) | — | — |
| `pav_bhaji` *(Weak)* | 43 / 9 / 10 *(62)* | 0.8571 / 0.6667 / 0.7500 (0.8889) | 1.0000 / 0.5000 / **0.6667** (0.7000) | 0.5268 | `fn_to`: `dosa:2, biryani:1, dal:2` |
| `vada_pav` *(Weak)* | 36 / 8 / 7 *(51)* | 1.0000 / 0.7500 / 0.8571 (0.8750) | 0.8000 / 0.5714 / **0.6667** (0.8571) | 0.4327 | `fn_to`: `gulab_jamun:1, naan:1, chole_bhature:1`; `fp_from`: `paneer_dish:1` |

*(Notes: Val metrics and split counts were explicitly tabulated for the 5 weak classes under Task E investigation; all 15 classes on `test_159` match `final_test_per_class_metrics.csv`. Also, under simulated Android `0.92` JPEG preprocessing on `test_159`, weak-class recall shifted slightly vs PyTorch reference: `dal` `5/8 -> 5/8`, `pav_bhaji` `5/10 -> 5/10`, `vada_pav` `4/7 -> 3/7`, `paneer_dish` `7/12 -> 6/12`, `dosa` `10/11 -> 11/11`.)*

---

## E. Investigation of Weak Classes (`dal`, `pav_bhaji`, `vada_pav`, `paneer_dish`, `dosa`)

1. **Low Sample Counts & High Split Variance:**
   - The smallest classes in the dataset are `vada_pav` (`36` train / `8` val / `7` test = `51`), `dal` (`37` train / `8` val / `8` test = `53`), and `pav_bhaji` (`43` train / `9` val / `10` test = `62`). With only `7–12` evaluation images per split, `1–2` borderline samples shift recall by `8–14%` (e.g., `paneer_dish` val recall `1.00` vs test recall `0.5833`).
2. **Gravy/Color/Texture Overlap (`dal`, `paneer_dish`, `pav_bhaji`, `pani_puri`):**
   - `dal` and `paneer_dish` show bidirectional confusion (`dal` had `fp_from: paneer_dish:2`, and `paneer_dish` had `fn_to: dal:2`), driven by yellow/orange/red gravies in bowls/katoris.
   - `dal` also absorbed `2` false positives from `pav_bhaji`, while `pav_bhaji` missed `2` samples to `dal` and `2` to `dosa` (bhaji bowl vs dal/chutney bowls alongside flat bread/crepe).
   - `dal` missed `3` of `8` test samples to `pani_puri` (yellow/beige garnished bowls/sev textures).
3. **`dosa` Over-Prediction (`9` False Positives on Test):**
   - Despite `90.91%` test recall (`10/11`, and `100%` Top-3), `dosa` has only `0.5263` precision (`9` false positives from `biryani:1`, `chole_bhature:2`, `dhokla:1`, `naan:2`, `pani_puri:1`, `pav_bhaji:2`). Flat browned breads, large thali plates, or crepe-like golden textures frequently trigger `dosa`.
4. **Top-3 Mitigation vs Hard Misses:**
   - Top-3 recall reaches `100%` on `dosa` and `85.71%` on `vada_pav`, meaning Top-3 chip suggestions already help users pick the right dish on screen. However, `paneer_dish` (`66.67%` Top-3) and `pav_bhaji` (`70.00%` Top-3) have genuine Top-3 misses that cannot be fixed by threshold tuning alone.

---

## F. Confidence Thresholds, Calibration & Manual Selection Audit

Verified `LOW_CONFIDENCE_THRESHOLD = 0.60` and `AMBIGUOUS_MARGIN_THRESHOLD = 0.15` in `src\utils\foodImagePreprocess.js` against all `315` images:

| Calibration Metric | Validation (`156`) | Held-Out Test (`159`) |
| --- | ---: | ---: |
| **Auto-Confirmed (`>= 60%` & margin `>= 15%`)** | `88 / 156` (`56.41%`) | `83 / 159` (`52.20%`) |
| **Confirmed Accuracy** | `95.45%` (`84 / 88` correct, `4` errors) | `95.18%` (`79 / 83` correct, `4` errors) |
| **Unconfirmed (`< 60%` or margin `< 15%`)** | `68 / 156` (`43.59%`) | `76 / 159` (`47.80%`) |
| **Unconfirmed Accuracy** | `73.53%` | `56.58%` |
| **Below-60% Count** | `68` | `76` |
| **`margin < 15%` while `top1 >= 60%`** | `0` | `0` |

**Key Observations:**
- **Safety Gate Effectiveness (`PASS`):** No prediction with `< 60%` probability is auto-confirmed (`needsConfirmation = true`). When Top-1 confidence reaches `>= 60%`, precision is `> 95%` on both splits.
- **Mathematical Redundancy Note (`AMBIGUOUS_MARGIN_THRESHOLD = 0.15`):** On a 15-class probability simplex summing to `1.0`, whenever `top1 >= 0.60`, `top2 <= 0.40`, so `top1 - top2 >= 0.20 > 0.15` always holds (`margin_below_15_while_ge60 = 0`). Thus the `15%` margin rule never triggers independently of `< 60%`, though keeping both checks intact satisfies Stage 2.45/2.49 safety rules.
- **Label Smoothing Impact (`43.6%–47.8%` Manual Confirm Rate):** Training used `label_smoothing=0.1`, which intentionally caps target confidence below `1.0` and keeps mean correct Top-1 probability around `0.6758–0.6851`. Consequently, nearly half of valid scans (`47.8%` on test) land below `60%` and display `"Needs Manual Confirm"` rather than auto-confirming. This preserves high precision (`95.18%`) at the cost of frequent manual confirmation taps.

---

## G & H. Android Flow, Offline Food DB Mapping & Error Fallback

1. **Offline Food Resolution Mismatches (`indianFoodsCore.json`, `indianFoodService.js`) — NEEDS REVIEW:**
   When a class is recognized offline, `FoodRecognitionScreen.js` resolves the predicted class query against the local/backend database (`indianFoodsCore.json`, `1,014` records). Auditing offline query resolution for all `15` model classes revealed:
   - **Misleading Top Offline Matches (`2/15`):**
     - `dal` (`q: "Moong dal"`) -> **`"Moong dal halwa"`** (a sweet ghee dessert rather than cooked savory dal).
     - `pakora` (`q: "Pakora"`) -> **`"Fish pakora/pakoda"`** (non-vegetarian seafood item instead of standard veg/besan pakora).
   - **Missing Offline Core Records (`3/15`):**
     - `jalebi` -> `null`
     - `pani_puri` -> `null`
     - `vada_pav` -> `null`
     *(On device offline, UI prompts `"Search DB"` / `"Add Manually"` instead of returning wrong nutrition.)*
   - **Clean Offline Matches (`10/15`):**
     `biryani` -> `Vegetable biryani/biriyani`, `chole_bhature` -> `Bhatura`, `samosa` -> `Vegetable samosa`, `dhokla` -> `Dhokla`, `dosa` -> `Masala dosa`, `poha` -> `Poha`, `gulab_jamun` -> `Gulab Jamun with khoya`, `naan` -> `Naan`, `paneer_dish` -> `Paneer curry`, `pav_bhaji` -> `Pav bhaji`.
2. **Error Recovery & Manual Food Entry (`PASS`):**
   - Verified in `FoodRecognitionScreen.js` and `stage2_48_2` / `stage2_48_1` tests: invalid image URIs, preprocessing errors, ORT errors, or unconfirmed predictions never force-confirm an item and always expose manual `MODEL_CLASSES` override pills, `"Search Full Indian Food Database"`, and Stage 2.48.2 `"Continue Manually Instead"` fallback.
3. **Real-Device Phone Testing Gap (`NEEDS REVIEW`):**
   - Stage 2.48.1/2.48.2 stability fixes (single-decode `ImageManipulator` + `ImageRef.release()` + `jpeg-js` + ORT lock & disposal recovery) passed emulator/Node stress tests up to `10` consecutive scans. However, no physical Android device is connected via USB/`adb` on this workstation, so multi-scan stability and real-world live camera lighting/plating accuracy have not been directly executed on physical phone hardware in this session.

---

## Automated Verification Run Results (Post-Final Edit)

| Suite / Command | Outcome | Observed Counts & Details |
| --- | --- | --- |
| `node --test tests\*.test.mjs` (`J:\Nutriscan\NutriScanApp`) | **PASS** | `65` tests run, **`65` passed**, `0` failed, `0` skipped (`32,248.85 ms`). Includes `3` new Stage 2.49 checks (`Parity 1`, `Parity 2` PyTorch/JS/ONNX parity, and `Confidence Boundaries`). |
| `python test_phase4_backend_api.py` | **PASS** | `3` tests run, **`3` passed** (`3.175 s`). |
| `python validate_stage2_44.py` (`J:\Nutriscan\ai_model`) | **PASS** | `3` tests run, **`3` passed** (`28.620 s`): protected hashes, ONNX graph opset/shape, ORT smoke inference. |
| `food_vision_env\Scripts\python.exe validate_stage2_40.py` | **PASS** | `2` tests run, **`2` passed** (`0.458 s`): protected hashes & zero-leakage splits. |
| `food_vision_env\Scripts\python.exe validate_stage2_42.py` | **Expected Pre-Training Guard Fail (`3/4` pass)** | `test_01`, `test_03`, `test_04` passed (`28.026 s`); `test_02_output_dir_prepared_with_zero_trained_weights` failed as expected because Stage 2.43 checkpoints now exist (`best_mobilenetv3_large.pt`, `.sha256`, `last_mobilenetv3_large.pt`). |
| Ad-hoc 315-Image Audits (`task-4936`, `task-4952`, `task-4958`, `task-4967`) | **PASS (Read-Only)** | Verified 315-image PyTorch vs ONNX parity, JS/Android JPEG `0.92` & EXIF drift, per-class metrics, and offline DB query hits without modifying any protected assets or files. |

---

## Prioritized Recommended Next Actions (Awaiting User Approval)

No fixes, model updates, database edits, or builds have been applied in Stage 2.49. Recommend reviewing and approving from the following options:

1. **High Priority — Fix Offline DB Class Queries / Alias Fallbacks (Code/Data Only, No Model Change):**
   Update the `dal` (`"Moong dal"` -> e.g. `"Dal fry"` / `"Toor dal"` / `"Plain dal"`) and `pakora` (`"Pakora"` -> veg/onion/besan pakora) search terms and add core offline alias/records for `jalebi`, `pani_puri`, and `vada_pav` so recognized dishes resolve to accurate Indian food nutrition even offline. *(Requires user approval since query mappings/offline DB entries affect nutrition lookups, leading cleanly into Stage 2.47 Quantity & Nutrition Calculation.)*
2. **Medium Priority — Verify On-Device Camera Stability & Live Lighting Accuracy (Hardware Check):**
   Test `10+` consecutive live camera scans across well-lit and plated weak classes (`dal`, `pav_bhaji`, `vada_pav`, `paneer_dish`, `dosa`) on the physical Android phone via Metro Dev Client to confirm Stage 2.48.2 stability and measure real-world top-1/top-3 hit rates.
3. **Optional (Stage 2.50 / Future Model Iteration) — Reduce JPEG Recompression Drift & Strengthen Weak Classes:**
   - **Preprocess lossless/RGBA option:** Evaluate passing lossless PNG (or direct native pixel crop without `0.92` JPEG re-encode) from Expo ImageManipulator to avoid the `0.65–2.31` logit drift and ~`8–9.5%` Top-1 divergence on compressed JPEGs, while enforcing EXIF handling on any direct-byte entry point.
   - **Targeted data & temperature scaling (only if retraining is explicitly authorized later):** Expand training data for `vada_pav` (`36`), `dal` (`37`), `pav_bhaji` (`43`), and diverse non-`dosa` thalis/breads, and optionally apply post-hoc temperature scaling if a lower manual-confirm rate than `47.8%` is desired without retraining.
