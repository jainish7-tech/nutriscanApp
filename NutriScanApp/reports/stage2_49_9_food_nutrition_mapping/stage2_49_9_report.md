# NutriScan Stage 2.49.9 — Complete AI Food Class Nutrition Mapping Report

**Status:** **COMPLETE (Implementation & Automated Verification) / HONEST GAP DISCLOSURE** (All 15 active recognition classes are usable end-to-end in Add Diary via Priority Lookup + Manual Entry fallback; **10 of 15** classes have primary verified nutrition records while **5** classes remain honestly flagged `needs_verification` / partial / source-flagged with zero fabricated nutrient values.)

---

## 1. Active Model Class Mapping Source Verified

Active model (`assets/models/food_recognition_v2_mobilenetv3/model_metadata.json` & `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\class_mapping.json`) defines exactly **15 classes** (indices `0..14`). All indices, ONNX weights (`6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`), thresholds (`60%` confidence, `15%` margin), `indianFoodsCore.json` (`1,014` records, SHA-256 `b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987`), and NOVA model/dataset remain **strictly unmodified**.

---

## 2. Complete 15-Class Nutrition Audit Table

| Index | Class Key | Display Name | Existing Core Match (`indianFoodsCore.json`) | Extension Record (`indianFoodsRecognitionExtension.v1.json`) | Final Audit Status & Provenance |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 0 | `biryani` | Biryani | `INDB_ASC123` — Vegetable biryani/biriyani (`174.6 kcal`, `1 plate ≈ 301.6g`) | — | **`verified_core`** (Anuvaad INDB 2024.11) |
| 1 | `chole_bhature` | Chole Bhature | Partial composite only (`INDB_ASC143` Bhatura `793.2 kcal`, `INDB_ASC162` Chickpeas curry `163.4 kcal`) | `RECOG_EXT_CHOLE_BHATURE` (`445.12 kcal`, `1 plate ~325.5g`, `calculated_recipe_estimate`, `needs_verification`) | **`partial_core` / `calculated_recipe_estimate`** (`needs_verification` due to high INDB Bhatura oil density `82.56g/100g`) |
| 2 | `samosa` | Samosa | `INDB_BFP431` — Vegetable samosa (`443.1 kcal`, `1 samosa ≈ 100.9g`) | — | **`verified_core`** (Anuvaad INDB 2024.11; high recipe oil density noted in source CSV) |
| 3 | `dal` | Dal | `INDB_ASC155` — Mixed dal (`61.9 kcal`, `1 bowl ≈ 297.9g`) + 5 verified cooked dals | — | **`verified_core`** (Anuvaad INDB 2024.11) |
| 4 | `dhokla` | Dhokla | `INDB_ASC474` — Dhokla (`216.5 kcal`, `1 piece ≈ 40.0g`) + Khaman / Instant | — | **`verified_core`** (Anuvaad INDB 2024.11) |
| 5 | `dosa` | Dosa | `INDB_ASC146` — Masala dosa (`164.6 kcal`, `1 dosa ≈ 209.7g`) + Plain dosa `INDB_BFP148` | — | **`verified_core`** (Anuvaad INDB 2024.11; minor category tag quirk `"Chutneys, Pickles & Condiments"` on `ASC146`) |
| 6 | `jalebi` | Jalebi | **None** (`0` in Core, `0` in 8,768 v3 CSV) | `RECOG_EXT_JALEBI` (`kcal: null`, `1 piece ~35g [25–50g]`, `needs_verification`) | **`needs_verification`** (No verified IFCT 2017 / Anuvaad INDB / USDA SR Legacy prepared record; manual Add Diary fallback) |
| 7 | `poha` | Poha | `INDB_BFP044` (`294.5 kcal`, `needs_review`: duplicate flag) & `INDB_BFP045` Vegetable poha (`180.5 kcal`, `verified`) | — | **`flagged_core` primary (`INDB_BFP044`)** / Verified Core alternative `INDB_BFP045` exists |
| 8 | `gulab_jamun` | Gulab Jamun | `INDB_ASC348` — Gulab Jamun with khoya (`586.1 kcal`, `servKcal=918.5`) | — | **`verified_core`** (Anuvaad INDB 2024.11; source CSV reflects frying-oil sum `53.23g fat/100g`) |
| 9 | `naan` | Naan | `INDB_ASC142` — Naan (`286.4 kcal`, `1 naan ≈ 53.2g`) | — | **`verified_core`** (Anuvaad INDB 2024.11) |
| 10 | `pakora` | Pakora | `INDB_ASC354` — Mixed vegetable pakora/pakoda (`673.8 kcal`, `1 plate 4544.8 kcal`) | — | **`verified_core`** (Anuvaad INDB 2024.11; source CSV reflects frying-oil pot anomaly `71.86g fat/100g`) |
| 11 | `paneer_dish` | Paneer Dish | `INDB_ASC195` — Paneer curry (`176.5 kcal`, `1 bowl ≈ 202.3g`) + Kadhai / Palak / Matar Paneer | — | **`verified_core`** (Anuvaad INDB 2024.11) |
| 12 | `pani_puri` | Pani Puri | **None** in Core (`8,768` v3 has PackSense spice mixes/dry chips only) | `RECOG_EXT_PANI_PURI` (`kcal: null`, `1 plate 6 pcs ~180g`, `needs_verification`) | **`needs_verification`** (No verified IFCT 2017 / Anuvaad INDB / USDA SR Legacy assembled dish record; manual Add Diary fallback) |
| 13 | `pav_bhaji` | Pav Bhaji | `INDB_OSR112` — Pav bhaji (`96.5 kcal`, flagged `missing_servings_unit`, `servKcal=561.0`) | `RECOG_EXT_PAV_BHAJI` (`kcal: 96.5`, `1 plate 581.3g`, **`verified`**) | **`verified_extension`** (Identical Anuvaad INDB `INDB_OSR112` macros with resolved plate serving unit `581.3g`) |
| 14 | `vada_pav` | Vada Pav | **None** (`0` in Core, `0` in 8,768 v3 CSV) | `RECOG_EXT_VADA_PAV` (`kcal: null`, `1 piece ~120g [100–150g]`, `needs_verification`) | **`needs_verification`** (No verified IFCT 2017 / Anuvaad INDB / USDA SR Legacy prepared record; manual Add Diary fallback) |

---

## 3. Lookup Priority, Serving Sizes & Add Diary Integration

- **Lookup Priority (`resolveNutritionForFoodClass` in `src/services/foodRecognitionService.js`):**
  1. Verified Core DB match (`indianFoodsCore.json` with `nutritionStatus === "verified"`).
  2. Verified Recognition Extension match (`src/data/indianFoodsRecognitionExtension.v1.json` / `.v1.js` with `nutritionStatus === "verified"`, e.g., `RECOG_EXT_PAV_BHAJI`). Records marked `needs_verification` are **never** presented as verified nutrition.
  3. Existing Food Search DB (server 8,768 DB or flagged Core candidate).
  4. Manual / Custom Add Diary prefilled with recognized dish name, variable serving reference hints (`servingDescription`), and custom `per_100` / `per_portion` calculation without fabricated values.
- **Serving-Size Support (`src/utils/nutritionCalculator.js`, `FoodDetailsScreen.js`):**
  - `inferGramEquivalent` now checks `foodItem.servingOptions` (and `servingGrams`) alongside `servingKcal / kcal * 100` before `SERVING_UNITS` defaults (`g`, `ml`, `piece`, `serving`, `plate`, `bowl`, `cup`, `tbsp`).
  - Proportional scaling (`nutrient per 100g * servingGrams / 100`) keeps unreported values strictly `null`.
  - Users can tap quick serving pills (`1 piece`, `1 plate`, `1 serving`, `100 g`), edit quantities, **edit/correct the dish name** (`customFoodName` / `"✎ Edit Name"` in `FoodDetailsScreen.js`), and save directly to Add Diary.

---

## 4. Modified & Added Files

- Added [src/data/indianFoodsRecognitionExtension.v1.json](file:///J:/Nutriscan/NutriScanApp/src/data/indianFoodsRecognitionExtension.v1.json) & runtime mirror [src/data/indianFoodsRecognitionExtension.v1.js](file:///J:/Nutriscan/NutriScanApp/src/data/indianFoodsRecognitionExtension.v1.js)
- Updated [src/utils/indianFoodSearch.js](file:///J:/Nutriscan/NutriScanApp/src/utils/indianFoodSearch.js) (`normalizeIndianFoodItem` extension metadata fields)
- Updated [src/utils/nutritionCalculator.js](file:///J:/Nutriscan/NutriScanApp/src/utils/nutritionCalculator.js) (`inferGramEquivalent` extension `servingOptions` / `servingGrams`)
- Updated [src/utils/foodClassNutritionMap.v1.js](file:///J:/Nutriscan/NutriScanApp/src/utils/foodClassNutritionMap.v1.js) (`auditAllActiveModelClasses`)
- Updated [src/services/foodRecognitionService.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js) (`resolveRecognitionExtensionForClass` & 4-tier priority lookup)
- Updated [src/screens/FoodDetailsScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodDetailsScreen.js) (editable dish name, `servingOptions` pills, `sourceReference`)
- Updated [src/screens/FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js) (typical serving reference passed into manual fallback dialog)
- Added [tests/stage2_49_9_food_nutrition_mapping.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_49_9_food_nutrition_mapping.test.mjs)

---

## 5. Verification Results (Observed After Final Edit)

1. **`node --test tests\*.test.mjs`:**
   - **92 tests ran, 92 passed, 0 failed, 0 skipped, 0 cancelled** (`17,166.79 ms`), including all 4 Stage 2.49.9 tests verifying extension uniqueness, unchanged Core SHA-256 (`1,014` records) & ONNX/thresholds/15 classes, 15-class audit, 4-tier priority lookup, `servingGrams * per_100 / 100` math, `null` preservation for `Vada Pav`/`Jalebi`/`Pani Puri`, Add Diary custom entry, and Stage 2.46–2.49.8 regression suites.
2. **`node node_modules\expo\bin\cli export --platform android --output-dir ... --dev`:**
   - Exited `0` (`Android Bundled 1826ms index.js (825 modules)`, `_expo/static/js/android/index-d41d8cd98f00b204e9800998ecf8427e.js` `5.7MB`).
3. **APK Build:** None performed; native APK untouched.
