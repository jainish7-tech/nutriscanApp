# NutriScan Stage 2.55 — AI Scan Nutrition Source and Food Mapping Investigation

**Date:** 2026-12-10
**Scope:** Investigation and forensic report only (no source files, models, datasets, or database schemas modified).
**Recognition Clarification:** The Dinner AI Scan photo was genuinely **Chole Bhature**, and the on-device MobileNetV3 model **correctly predicted `chole_bhature` (`Chole Bhature`)**. This incident is **not** a food-recognition failure; the confusion arises from nutrition-source labeling, dataset category/oil-density metadata, and serving-weight fallback during diary editing.
**Incident Under Investigation (Physical Android Testing):**
- **Manual Entry (Lunch):** `Chole Bhature (Composite Plate Estimate)` — Quantity `75 g`, Calories `334 kcal`, Source `Unverified Database` (`Indian DB Entry`)
- **AI Scan (Dinner):** `Chole Bhature (Composite Plate Estimate)` — Quantity `1 plate`, Calories `1,335 kcal`, Displayed label `Indian DB Entry`, Nutrition status `Calculated Estimate (Needs Review)`, Category `Breads & Rotis`

---

## Direct Answers to Verification Questions (1–6)

1. **Was the actual MobileNetV3 prediction Chole Bhature?**
   **Yes.** `scan_history` row `51` (`client_request_id = "ai-scan-1796900290092-1-chole_bhature"`, `2026-12-10T11:03:20.752558+00:00`) confirms `scan_type = "image_recognition_preview"`, `predicted_label = "chole_bhature"`, `scanned_food_name = "Chole Bhature"`, and `confirmation_status = "confirmed"`. MobileNetV3 (`nutriscan_food_recognition_v2_mobilenetv3`) recognized the dish accurately.
2. **What was its actual confidence score?**
   The exact decimal percentage from that phone session is **not persisted in the database or on disk**, so its exact numeric value cannot be read retrospectively (`FoodRecognitionScreen.js` renders `confidencePct` transiently on-screen and `foodRecognitionService.js` holds it only in volatile memory; `handleRecordAiFoodScan` in `App.js:667-693` and `ScanHistoryCreateRequest` / `scan_history` in SQLite have no confidence column).
   However, because `App.js:670-681` sets `confirmation_status: "confirmed"` solely when `prediction.isConfirmed === true` (`analyzeFoodLogits` in `foodImagePreprocess.js:336-344`), the prediction mathematically satisfied **confidence >= 60.0%** (`LOW_CONFIDENCE_THRESHOLD = 0.6`) and **top-1 vs top-2 margin >= 15.0 percentage points** (`AMBIGUOUS_MARGIN_THRESHOLD = 0.15`).
3. **Which nutrition database record was selected?**
   `RECOG_EXT_CHOLE_BHATURE` (**`Chole Bhature (Composite Plate Estimate)`**) from `NutriScanApp/src/data/indianFoodsRecognitionExtension.v1.json:189-242` (`445.12 kcal / 100 g`, `40.71 g fat / 100 g`).
4. **Why is its category `Breads & Rotis`?**
   `RECOG_EXT_CHOLE_BHATURE` hardcodes `"category": "Breads & Rotis"` at line `198` of `indianFoodsRecognitionExtension.v1.json`, inherited from the primary bread rule (`INDB_ASC143` Bhatura) instead of a composite/main-meal category.
5. **Is `1,335 kcal` for one plate based on a verified serving size or an estimated conversion?**
   **Both the nutrition profile and the `300 g` (`1,335 kcal`) serving conversion are unverified estimates:**
   - First, `RECOG_EXT_CHOLE_BHATURE` is flagged `calculated_recipe_estimate` / `needs_verification` / `nutrition_source_type: "unverified_database"`, derived from `INDB_ASC143` Bhatura (`793.2 kcal / 100 g`, `82.56 g fat / 100 g`, flagged `high_recipe_oil_density_in_indb_asc143`) + `INDB_ASC162` Chickpeas curry (`163.4 kcal / 100 g`). Its defined plate weight is `325.5 g` (`1,448.9 kcal`).
   - Second, SQLite row `39` (`created_at: 11:03:42Z`, `updated_at: 11:06:00Z`) was initially saved at `100 g` (`445.1 kcal`) and edited 2m18s later in `HistoryAndDiaryScreen` to `1 plate`. Because `rescaleDiaryEntryForServing` passes `foodItem = null` to `inferGramEquivalent`, it ignored `325.5 g` and applied the generic `UNIT_GRAM_MAP["plate"].defaultGrams = 300 g` estimate (`445.1 * 3 = 1335.3 kcal`, displayed as `1,335 kcal`).
6. **Are AI recognition source and nutrition database source represented separately in the saved record and UI?**
   **No.** While `scan_history` row `51` stores `scan_type = "image_recognition_preview"` and `predicted_label = "chole_bhature"` (with `diary_entry_id = NULL`), the saved `food_diary_entries` row `39` overwrites origin with `entry_source = "indian_db_manual"` and `nutrition_source_type = "unverified_database"`. Daily Nutrition therefore displays `"Indian DB Entry"` for both AI-scanned and manually entered foods, and History shows two unlinked rows (`AI Scan` at `100 g` vs `Manual Entry` at `1 plate`).

---

## Executive Summary

1. **AI Recognition Worked Correctly:** On-device inference runs `nutriscan_food_recognition_v2_mobilenetv3` (MobileNetV3-Large ONNX v2.0.0, 15 classes) — **not** the NOVA classifier. Forensic inspection of `nutriscan_users_v1.db` confirms `scan_history` row `51` (`2026-12-10T11:03:20.752558+00:00`) predicted `predicted_label = 'chole_bhature'` (`Chole Bhature`) with `confirmation_status = 'confirmed'`. Exact softmax confidence percentage is displayed transiently in the UI and Metro diagnostics (`analyzeFoodLogits` / `INFERENCE_COMPLETE`), but is **not stored** in `scan_history` because the table has no confidence column.
2. **Selected Nutrition Record:** `resolveNutritionForFoodClass("chole_bhature")` intentionally skipped single-item `INDB_ASC143` (*Bhatura*) because `foodClassNutritionMap.v1.js` marks `chole_bhature` with `isPartialComposite: true`, and selected Priority 5 (`calculated_recipe_estimate`): `RECOG_EXT_CHOLE_BHATURE` (**Chole Bhature (Composite Plate Estimate)**) from `indianFoodsRecognitionExtension.v1.json`.
3. **Why Category Is `Breads & Rotis`:** `RECOG_EXT_CHOLE_BHATURE` hardcodes `"category": "Breads & Rotis"` inherited from its primary bread rule (`INDB_ASC143` Bhatura) rather than a composite/main-meal category.
4. **Why `1,335 kcal` (`300 g`) Was Logged for `1 plate` (vs `1,448.9 kcal` for `325.5 g`):**
   - `RECOG_EXT_CHOLE_BHATURE` defines `445.12 kcal / 100 g` (`40.71 g fat / 100 g`, driven by `INDB_ASC143` Bhatura's raw recipe `793.2 kcal / 100 g`, `82.56 g fat / 100 g`, already flagged `high_recipe_oil_density_in_indb_asc143`) and `1 plate = 325.5 g = 1,448.9 kcal`.
   - Row `39` in `food_diary_entries` proves via timestamps (`created_at = 11:03:42Z`, `updated_at = 11:06:00Z`) and exact 1-decimal arithmetic that it was originally saved from `FoodDetailsScreen` at `100 g` (`445.1 kcal`, `15.8 g carbs`, `2.8 g fiber`, `210.5 mg sodium`), and then edited 2m18s later in `HistoryAndDiaryScreen` (`commitEdit` -> `rescaleDiaryEntryForServing(editingEntry, 1, "plate")`).
   - `rescaleDiaryEntryForServing` calls `inferGramEquivalent(1, "plate", null)` without passing the source food record, so it falls back to generic `UNIT_GRAM_MAP["plate"].defaultGrams = 300`, multiplying the `100 g` entry by `3.0` to produce **exact database values**: `1335.3 kcal` (`1,335 kcal`), `12.3 g` protein, `47.4 g` carbs, `122.1 g` fat, `8.4 g` fiber.
   - Lunch (`75 g`, Row `38`) used `445.12 * 0.75 = 333.84 -> 333.8 kcal` (`334 kcal`).
5. **Why `Indian DB Entry` Appears Instead of Distinguishing AI Scan:**
   - `FoodRecognitionScreen.js` passes `{ recognizedClass, prediction, resolution, imageUri }` as the 2nd argument to `onContinueToNutrition(...)`, but `App.js:1791` drops that 2nd argument.
   - `FoodDetailsScreen.js:260` hardcodes `entry_source: "indian_db_manual"` for all Indian DB records (ignoring `indianDetailOrigin === "food_recognition"`).
   - Backend `DiaryCreateRequest.entry_source` (`auth_and_tracker_routes.py:182`) restricts diary entries to `Literal["barcode_scan", "indian_db_manual", "custom_manual", "user_corrected"]`, lacking an AI scan `entry_source`.
   - `HistoryAndDiaryScreen.js` maps `"indian_db_manual"` -> `"Indian DB Entry"`, while distinguishing Dinner vs Lunch nutrition quality solely because `FoodDetailsScreen` writes `"calculated_recipe_estimate (needs verification)"` into `notes` whereas `ManualFoodEntryScreen` leaves `notes` empty.
   - Unlike Barcode scans (`scan_history.id = 50 -> diary_entry_id = 37`), `scan_history.id = 51` has `diary_entry_id = NULL` (two unlinked records).

---

## 1. End-to-End Trace: AI Capture to Prediction Result

| Stage | File & Symbol | Verified Behavior |
|---|---|---|
| 1. Capture / Picker | `NutriScanApp/src/screens/FoodRecognitionScreen.js` (`handleOpenInAppCamera`, `handlePickGallery`, `processAsset`) | Captures photo via `executeInAppCameraCapture` (inline `CameraView` or `InAppFoodCameraModal`) or `ImagePicker.launchImageLibraryAsync`, attaching optional crop box metadata via `attachGuideCropMetadataToAsset`. |
| 2. Preprocessing | `NutriScanApp/src/services/foodRecognitionService.js` (`recognizeFoodImageAsset`, `manipulateWithContextApi`) & `src/utils/foodImagePreprocess.js` (`preprocessRgbaToNchwFloat32`) | Downscales/crops safely with `expo-image-manipulator`, decodes JPEG/PNG to RGBA with EXIF orientation applied, resizes short edge to `256` and center-crops to `224x224`, normalizes with ImageNet mean/std into NCHW Float32 tensor `[1, 3, 224, 224]`. |
| 3. ONNX Inference | `NutriScanApp/src/services/foodRecognitionService.js` (`getOrCreateFoodSession`) | Loads bundled ONNX model `nutriscan_food_recognition_v2_mobilenetv3` (version `2.0.0`, opset `17`, 15 classes, input `"input"`, output `"logits"`, SHA-256 `6bee6519...`) via `onnxruntime-react-native` (`InferenceSession.create`). **NOVA (`nova_model.joblib`) is NOT involved.** |
| 4. Logit Analysis | `NutriScanApp/src/utils/foodImagePreprocess.js` (`softmaxLogits`, `analyzeFoodLogits`) | Applies softmax over `MODEL_CLASSES` (`0..14`). Confirms top class only if `top1.probability >= 0.6` (`LOW_CONFIDENCE_THRESHOLD`) and `margin >= 0.15` (`AMBIGUOUS_MARGIN_THRESHOLD`). Index `1` is `{ key: "chole_bhature", displayName: "Chole Bhature" }`. |
| 5. Scan Logging | `FoodRecognitionScreen.js:237-256` -> `onRecordAiScan` -> `/api/v1/history` (`scan_history`) | Logs a `scan_history` row with `scan_type = "image_recognition_preview"`, `predicted_label`, `confirmed_food_name`, `confirmation_status`, and `100 g` baseline preview nutrients, with `diary_entry_id = None`. |

---

## 2. Verification of AI Model, Predicted Class, and Confidence

Inspection of `J:\Nutriscan\ai_model\user_data\nutriscan_users_v1.db` (`scan_history` row `51`):

- **Predicted Class (`predicted_label`):** `chole_bhature` (`MODEL_CLASSES[1]`, display name `"Chole Bhature"`).
- **Client Request ID:** `ai-scan-1796900290092-1-chole_bhature`.
- **Scan Type:** `image_recognition_preview`.
- **Confirmation Status:** `confirmed` (meaning `top1.probability >= 0.60` and `margin >= 0.15`, or manual class confirmation; `predicted_label === 'chole_bhature'`).
- **Confirmed Food Name Recorded in Scan History:** `Chole Bhature (Composite Plate Estimate)` (`food_category: 'Breads & Rotis'`, `quantity_value: 100.0`, `quantity_unit: 'g'`, `calories_kcal: 445.12`).
- **Confidence Availability:** `analyzeFoodLogits` computes `confidencePct` (`Math.round(probs[idx] * 1000) / 10`) for on-screen display and logs `confidencePct` in transient in-memory diagnostics (`INFERENCE_COMPLETE`, `SCAN_END`), **but `scan_history` schema (`SCAN_COLS`) has no `confidence` column**, and `post_history` (`ScanHistoryCreateRequest`) does not accept or persist confidence. Therefore, historical confidence is not stored in SQLite.

---

## 3. Food Mapping (`foodClassNutritionMap.v1.js` -> Indian Food Database)

1. `FoodRecognitionScreen.js` calls `resolveNutritionForFoodClass("chole_bhature")` (`src/services/foodRecognitionService.js:1151-1334`).
2. `foodClassNutritionMap.v1.js` defines for `chole_bhature`:
   - `isPartialComposite: true`
   - `preferredRecordIds: ["INDB_ASC143", "INDB_ASC162"]` (Bhatura `INDB_ASC143` + Chickpeas curry `INDB_ASC162`)
   - `preferredCategories: ["Breads & Rotis", "Dal & Lentils"]`
3. Resolution priorities in `resolveNutritionForFoodClass`:
   - **Priority 1–2 (Verified exact match):** None exists for whole Chole Bhature.
   - **Priority 3–4 (Single DB fallback):** Because `rule.isPartialComposite === true` and a `calculated_recipe_estimate` exists (`hasCalculatedEstimateMatch`), the resolver intentionally **skips** selecting standalone Bhatura (`INDB_ASC143`), preventing Chole Bhature from misreporting pure bread nutrition.
   - **Priority 5 (`calculated_recipe_estimate_v1`):** Selects `RECOG_EXT_CHOLE_BHATURE` from `src/data/indianFoodsRecognitionExtension.v1.json:189-242`.
4. **Why Category Shows `Breads & Rotis`:**
   - Line `198` of `indianFoodsRecognitionExtension.v1.json` sets `"category": "Breads & Rotis"` on `RECOG_EXT_CHOLE_BHATURE`, copied from its primary bread rule (`INDB_ASC143`) rather than a composite meal category such as `"Composite Meals"` or `"Snacks & Street Food"`.

---

## 4. Nutrient, Serving-Size, and `1,335 kcal` Calculation Audit

### 4.1 Selected Record (`RECOG_EXT_CHOLE_BHATURE`)

From `NutriScanApp/src/data/indianFoodsRecognitionExtension.v1.json:189-242`:
- `id`: `RECOG_EXT_CHOLE_BHATURE`
- `name`: `Chole Bhature (Composite Plate Estimate)`
- `region`: `Punjabi` | `category`: `Breads & Rotis` | `basis`: `per_100g`
- `kcal`: `445.12` | `protein`: `4.1` | `carbs`: `15.84` | `fat`: `40.71` | `fiber`: `2.78` | `satFat`: `4.91` | `freeSugar`: `2.95` | `sodiumMg`: `210.52`
- `servingUnit`: `"plate"` | `servingGrams`: `325.5` | `servingKcal`: `1448.9`
- `dataQuality`: `"calculated_recipe_estimate"` | `nutritionStatus`: `"needs_verification"` | `needsReview`: `true`
- **Why calories/fat are so high:** Built from weighted recipe `INDB_ASC143` Bhatura (`137.7 g` = `793.2 kcal/100g`, `82.56 g fat/100g`) + `INDB_ASC162` Chickpeas curry (`187.8 g` = `163.4 kcal/100g`, `6.84 g fat/100g`). The dataset's own `qualityFlags` already note `high_recipe_oil_density_in_indb_asc143` (1 plate = `1,448.9 kcal`, `132.5 g` fat at `325.5 g`).

### 4.2 Why Lunch (`75 g`) = `334 kcal` vs Dinner (`1 plate`) = `1,335 kcal`

Verified rows in `nutriscan_users_v1.db` (`food_diary_entries`):

| Field | Row `38` (Lunch) | Row `39` (Dinner) |
|---|---|---|
| `client_request_id` | `manual-1796900148932-dactfme3` | `indb-detail-1796900312195-c10g78j9` |
| `entry_source` | `indian_db_manual` | `indian_db_manual` |
| `nutrition_source_type` | `unverified_database` | `unverified_database` |
| `consumed_time` | `16:25` | `16:28` |
| `created_at` | `2026-12-10T11:01:21.411564+00:00` | `2026-12-10T11:03:42.887993+00:00` |
| `updated_at` | `2026-12-10T11:01:21.411564+00:00` | **`2026-12-10T11:06:00.157500+00:00`** |
| `database_record_id` | `RECOG_EXT_CHOLE_BHATURE` | `RECOG_EXT_CHOLE_BHATURE` |
| `quantity_value` / `quantity_unit` | `75.0` / `g` | `1.0` / `plate` |
| `grams_equivalent` | `75.0` | **`300.0`** |
| `calories_kcal` | `333.8` (`334 kcal` displayed) | **`1335.3` (`1,335 kcal` displayed)** |
| `protein_g` / `carbs_g` / `fat_g` / `fiber_g` | `3.1` / `11.9` / `30.5` / `2.1` | `12.3` / `47.4` / `122.1` / `8.4` |
| `sugars_g` / `sat_fat_g` / `sodium_mg` | `2.2` / `3.7` / `157.9` | `9.0` / `14.7` / `631.5` |
| `notes` | `""` (empty) | `"calculated_recipe_estimate (needs verification)"` |

**Exact Mathematical Proof for `1,335 kcal` (`300.0 g`) instead of `1,448.9 kcal` (`325.5 g`):**
1. At `11:03:42Z` (22 seconds after AI scan `51`), `FoodDetailsScreen` initially saved the default `100 g` serving (`445.1 kcal`, `4.1 g P`, `15.8 g C`, `40.7 g F`, `2.8 g Fiber`, `3.0 g Sugars`, `4.9 g SatFat`, `210.5 mg Sodium`, rounded to 1 decimal by `calculateScaledNutrition`).
2. At `11:06:00Z` (2m18s later), Row `39` was updated via `HistoryAndDiaryScreen.commitEdit()` (`HistoryAndDiaryScreen.js:325`) to `1 plate`.
3. `commitEdit` calls `rescaleDiaryEntryForServing(editingEntry, 1, "plate")` (`nutritionCalculator.js:1186`), which calls `inferGramEquivalent(1, "plate", null)` **with `foodItem = null`**.
4. Passing `foodItem = null` ignores `RECOG_EXT_CHOLE_BHATURE.servingGrams` (`325.5 g`) and falls back to `SERVING_UNITS` / `UNIT_GRAM_MAP["plate"].defaultGrams = 300`, computing `ratio = 300 / 100 = 3.0`:
   - `445.1 * 3 = 1335.3 kcal` (displayed as `1,335 kcal`; whereas `445.12 * 3.255 = 1448.9`)
   - `4.1 * 3 = 12.3 g protein`
   - `15.8 * 3 = 47.4 g carbs` (notice `15.84 * 3 = 47.52`, proving rescaling ran on the stored 1-decimal `100 g` entry!)
   - `40.7 * 3 = 122.1 g fat` (`40.71 * 3 = 122.13`)
   - `2.8 * 3 = 8.4 g fiber` (`2.78 * 3 = 8.34`)
   - `3.0 * 3 = 9.0 g sugars`, `4.9 * 3 = 14.7 g sat fat`, `210.5 * 3 = 631.5 mg sodium`.
   *(Note: A secondary path via Favorites — `FoodDetailsScreen.buildFavoritePayload` — also omits `servingGrams`/`servingKcal`/`servingOptions`, causing the same `300 g` fallback when re-adding from Favorites.)*

---

## 5. Manual Entry vs AI Scan Data Paths & Why Labels Differ

| Aspect | Manual Food Entry Path (Row `38`) | AI Scan -> Food Details Path (Row `39`) |
|---|---|---|
| Entry Screen | `ManualFoodEntryScreen` (`buildSelectedFoodDiaryPayload`, `nutritionCalculator.js:886`) | `FoodRecognitionScreen` -> `FoodDetailsScreen` (`handleLogToDiary`, `FoodDetailsScreen.js:260`) |
| Metadata Hand-off | Directly selects Indian DB item | `FoodRecognitionScreen.js:699` passes `{ recognizedClass, prediction, resolution, imageUri }` as arg 2 of `onContinueToNutrition`, but **`App.js:1791` drops arg 2** and only stores `indianDetailOrigin = "food_recognition"`. |
| `scan_history` Link | None | Creates `scan_history` row `51` (`scan_type = "image_recognition_preview"`, `diary_entry_id = NULL`). Never linked to diary row `39`. |
| `food_diary_entries.entry_source` | `"indian_db_manual"` | Hardcoded `"indian_db_manual"` (`FoodDetailsScreen.js:260`). Backend `DiaryCreateRequest.entry_source` (`auth_and_tracker_routes.py:182`) only allows `["barcode_scan", "indian_db_manual", "custom_manual", "user_corrected"]`. |
| Daily Nutrition Primary Label (`sourceMeta`) | `"Indian DB Entry"` (`HistoryAndDiaryScreen.js:59-60`) | `"Indian DB Entry"` (`HistoryAndDiaryScreen.js:59-60`) — identical to manual! |
| Daily Nutrition Quality Subtitle (`sourceLabel`) | `"Unverified Database"` (because `notes` is `""`, falling back to `nutrition_source_type: "unverified_database"`) | `"Calculated Estimate (Needs Review)"` (because `FoodDetailsScreen.js:267-270` sets `notes = "calculated_recipe_estimate (needs verification)"` and `HistoryAndDiaryScreen.js:1242` checks `notes.includes("calculated_recipe_estimate")`). |
| History Screen Classification | Treated as `"Manual Entry"` | `scan_history` row `51` shows as `"AI Scan"` (`100 g`), while `food_diary_entries` row `39` shows as `"Manual Entry"` (`1 plate`), creating two unlinked records. |

---

## 6. Confirmed Root Causes

1. **Source Attribution Loss (`Indian DB Entry`):**
   - `App.js:1791` discards the AI recognition context passed by `FoodRecognitionScreen.onContinueToNutrition`.
   - `FoodDetailsScreen.js` does not receive or persist AI scan provenance (`entry_source` is hardcoded to `"indian_db_manual"`, and backend `DiaryCreateRequest.entry_source` does not allow an AI scan entry source like `"ai_scan"` / `"image_recognition"`).
   - `scan_history.diary_entry_id` is never linked when an AI-scanned dish is later logged to the diary (unlike barcode scans).
2. **Inconsistent Nutrition Status Subtitle (`Unverified Database` vs `Calculated Estimate (Needs Review)`):**
   - `ManualFoodEntryScreen` (`buildSelectedFoodDiaryPayload`) omits the `"calculated_recipe_estimate (needs verification)"` marker in `notes`, whereas `FoodDetailsScreen` adds it. Because `HistoryAndDiaryScreen.js:1242` keys off `notes`, the same food (`RECOG_EXT_CHOLE_BHATURE`) shows different status labels depending on the entry screen.
3. **Generic `300 g` Plate Fallback on Diary Edit (`1,335 kcal` vs `1,448.9 kcal`):**
   - `HistoryAndDiaryScreen.commitEdit` -> `rescaleDiaryEntryForServing` passes `foodItem = null` to `inferGramEquivalent`, discarding `RECOG_EXT_CHOLE_BHATURE.servingGrams` (`325.5 g`) and falling back to generic `UNIT_GRAM_MAP["plate"] = 300 g`.
4. **Category Label (`Breads & Rotis`):**
   - `RECOG_EXT_CHOLE_BHATURE` carries `"category": "Breads & Rotis"` inherited from Bhatura (`INDB_ASC143`), even though the entry represents a composite plate of Bhatura + Chole curry.

---

## 7. Recommended Minimal Correction (Awaiting Approval Before Implementation)

To resolve the issues with minimal, architecture-safe edits and without changing ML models, NOVA datasets, or breaking offline sync:

1. **Preserve AI Provenance End-to-End (Frontend + Minimal Allowed Metadata):**
   - Update `App.js` (`onContinueToNutrition`) to retain the AI scan context alongside `indianDetailOrigin === "food_recognition"` (e.g., recognized class key, predicted display name, confidence percentage for UI display) and pass an `isAiScanOrigin` / `aiRecognitionMeta` prop to `FoodDetailsScreen`.
   - Keep backend contract compatibility unless approved to extend `DiaryCreateRequest.entry_source`: either
     - **(Option A — Zero backend schema/API change):** Tag `notes` with an `[ai_scan]` / `ai_recognition:<classKey>` marker when saved from `food_recognition` and teach `HistoryAndDiaryScreen` / `historyHelpers` to display an explicit **AI Scan + Indian DB Estimate** badge cleanly, OR
     - **(Option B — Clean schema-compatible API addition, recommended if backend edit approved):** Add `"ai_scan"` (or `"image_recognition"`) to `DiaryCreateRequest.entry_source` `Literal` in `auth_and_tracker_routes.py`, add optional `ai_scan` mapping in `HistoryAndDiaryScreen.sourceMeta` and `historyHelpers.MANUAL_ENTRY_SOURCE_TYPES` vs `AI_SCAN_SOURCE_TYPES`, and link `scan_history.diary_entry_id` (mirroring Barcode scan behavior so History does not split into unlinked scan + manual rows).
2. **Unify `Calculated Estimate (Needs Review)` Status Across Manual Entry & Food Details:**
   - Ensure `buildSelectedFoodDiaryPayload` in `nutritionCalculator.js` preserves `"calculated_recipe_estimate (needs verification)"` when `foodItem.isCalculatedEstimate || foodItem.dataQuality === "calculated_recipe_estimate"`, so Lunch and Dinner display consistent nutrition quality metadata for `RECOG_EXT_CHOLE_BHATURE`.
3. **Fix Serving-Weight Lookup When Editing Diary Entries (and Favorites):**
   - In `HistoryAndDiaryScreen.commitEdit` (or inside `rescaleDiaryEntryForServing`), resolve the underlying `foodItem` by `entry.database_record_id` from the bundled local Indian Food dataset when available instead of passing `null`, so `1 plate` consistently uses `RECOG_EXT_CHOLE_BHATURE.servingGrams` (`325.5 g`, `1,448.9 kcal`) rather than drifting to `300 g` (`1,335.3 kcal`) on edit. Also preserve `servingGrams` / `servingKcal` in `buildFavoritePayload` if needed.
4. **Correct Category Metadata for `RECOG_EXT_CHOLE_BHATURE` (Optional Data Metadata Polish):**
   - If approved to update display category metadata in `indianFoodsRecognitionExtension.v1.json` (while preserving all nutrient figures and model mappings), reclassify `RECOG_EXT_CHOLE_BHATURE.category` from `"Breads & Rotis"` to an accurate composite/meal category (e.g., `"Main Meals"` or `"Composite Meals"` — matching or aligning with existing category filters). Do **not** alter `foodClassNutritionMap.v1.js` class mappings or nutrition numbers without explicit verification.

---

**Next Step:** Review findings above and confirm whether to proceed with implementation (and confirm preference between Option A zero-backend-change vs Option B adding `"ai_scan"` to `DiaryCreateRequest.entry_source` + linking `diary_entry_id`, plus whether to update `RECOG_EXT_CHOLE_BHATURE.category`).
