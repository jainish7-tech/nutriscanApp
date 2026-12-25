# NutriScan — Stage 2.49.1: Offline Food Database Mapping Correction Report

**Date:** 2026-12-07
**Scope:** Fix misleading/missing offline Indian food database mappings for the 15 MobileNetV3-Large recognition classes using a separate, versioned resolution layer (`stage2_49_1.v1`), without modifying `indianFoodsCore.json` (`1,014` records), its columns/schema, `MODEL_CLASSES`, confidence thresholds, ONNX/PyTorch models, or manual search behavior.

---

## 1. Root Causes & Resolution Design

Inspection of `src/services/foodRecognitionService.js` (`resolveNutritionForFoodClass`) and `src/data/indianFoodsCore.json` (`1,014` records, `35` fields per record derived from the 39-column nutrition schema) identified why the 5 reported issues occurred:

1. **`dal` -> `Moong dal halwa` (`INDB_ASC299`):** `MODEL_CLASSES` queried `"Moong dal"`, which prefix-matched `"Moong dal halwa"` (`349.8 kcal/100g`, `25.59g` free sugar; stored under category `"Dal & Lentils"`). A generic savory cooked dal record (`INDB_ASC155`, **`Mixed dal`**, `61.9 kcal/100g`, verified vegetarian) exists in `indianFoodsCore.json` but was never prioritized.
2. **`pakora` -> `Fish pakora/pakoda` (`INDB_BFP421`):** `searchLocalIndianFoods` scored all `"X pakora/pakoda"` matches equally, and the previous length-proximity tie-breaker (`Math.abs(norm.length - qNorm.length)`) picked `"Fish pakora/pakoda"` (`non_vegetarian`, `577 kcal`) purely because its name was shortest, ahead of **`INDB_ASC354` (`Mixed vegetable pakora/pakoda`)** (`vegetarian`, `verified`, `673.8 kcal/100g`).
3. **`jalebi` (`null`):** Verified across all `1,014` records of `indianFoodsCore.json` and all `8,768` records of `nutriscan_indian_food_database_v3.csv` — `0` records match `jalebi`, `jilebi`, or `imarti`. Rather than inventing nutrition or picking an unrelated sweet (e.g., `Gulab Jamun`), Stage 2.49.1 returns `found: false` with `resolutionStatus: "unresolved_manual"` and clear Search DB / Add Manually guidance.
4. **`pani_puri` (`null` offline):** Verified `0` records for `pani puri`, `golgappa`, or `puchka` exist in the `1,014`-record offline `indianFoodsCore.json` (only plain `Poori` `737.6 kcal` or `Bhel puri` `509.9 kcal` exist). In the full `8,768`-record CSV (`PackSense India`), `"pani puri"` (`270.0 kcal`, `vegetarian`) exists alongside spice mixes (`Badshah Pani Puri Masala`, `Everest Pani Puri Masala`). Stage 2.49.1 rejects spice mixes/pastes/chips/unrelated chaats so **online** resolution selects `"pani puri"` (`270 kcal`), while **offline** resolution cleanly returns `found: false` (`unresolved_manual`) instead of substituting plain `Poori` or `Bhel puri`.
5. **`vada_pav` (`null`):** Verified `0` records matching `vada pav`, `wada pav`, or `batata vada` exist in `indianFoodsCore.json` (`1,014`) or `v3.csv` (`8,768`). Stage 2.49.1 returns `found: false` (`unresolved_manual`) with Search DB / Add Manually guidance instead of substituting `Plain urad dal vada / Medu vada` or `Pav bhaji`.

---

## 2. Before / After Offline Mapping Table (All 15 Classes)

| # | Class Key | Before (Stage 2.49) | After (Stage 2.49.1 Offline) | Status | Selected Record ID & Name | Dietary / Verification Status |
| ---: | --- | --- | --- | --- | --- | --- |
| 0 | `biryani` | `INDB_ASC123` (`Vegetable biryani/biriyani`) | `INDB_ASC123` | `matched` | `INDB_ASC123` — `Vegetable biryani/biriyani` | `vegetarian` / `verified` |
| 1 | `chole_bhature` | `INDB_ASC143` (`Bhatura`) | `INDB_ASC143` | `partial_match` | `INDB_ASC143` — `Bhatura` *(partial; see §3)* | `vegetarian` / `verified` |
| 2 | `samosa` | `INDB_BFP431` (`Vegetable samosa`) | `INDB_BFP431` | `matched` | `INDB_BFP431` — `Vegetable samosa` | `vegetarian` / `verified` |
| 3 | `dal` | **`INDB_ASC299` (`Moong dal halwa`)** *(Wrong)* | **`INDB_ASC155` (`Mixed dal`)** | `matched` | `INDB_ASC155` — `Mixed dal` | `vegetarian` / `verified` |
| 4 | `dhokla` | `INDB_ASC474` (`Dhokla`) | `INDB_ASC474` | `matched` | `INDB_ASC474` — `Dhokla` | `vegetarian` / `verified` |
| 5 | `dosa` | `INDB_ASC146` (`Masala dosa`) | `INDB_ASC146` | `matched` | `INDB_ASC146` — `Masala dosa` | `vegetarian` / `verified` |
| 6 | `jalebi` | `null` (bare `"Jalebi"` query) | `null` (`unresolved_manual`) | `unresolved_manual` | None in 1,014-record DB -> Search DB / Add Manually | — |
| 7 | `poha` | `INDB_BFP044` (`Poha`) | `INDB_BFP044` | `matched` | `INDB_BFP044` — `Poha` | `vegetarian` / `needs_review` *(duplicate flag)* |
| 8 | `gulab_jamun` | `INDB_ASC348` (`Gulab Jamun with khoya`) | `INDB_ASC348` | `matched` | `INDB_ASC348` — `Gulab Jamun with khoya` | `vegetarian` / `verified` |
| 9 | `naan` | `INDB_ASC142` (`Naan`) | `INDB_ASC142` | `matched` | `INDB_ASC142` — `Naan` | `vegetarian` / `verified` |
| 10 | `pakora` | **`INDB_BFP421` (`Fish pakora/pakoda`)** *(Wrong)* | **`INDB_ASC354` (`Mixed vegetable pakora/pakoda`)** | `matched` | `INDB_ASC354` — `Mixed vegetable pakora/pakoda` | `vegetarian` / `verified` |
| 11 | `paneer_dish` | `INDB_ASC195` (`Paneer curry`) | `INDB_ASC195` | `matched` | `INDB_ASC195` — `Paneer curry` | `vegetarian` / `verified` |
| 12 | `pani_puri` | `null` (bare `"Pani puri"` query) | `null` offline (`resolved` online to `"pani puri"`) | `unresolved_manual` *(offline)* | None in 1,014-record DB (online `v3.csv` has `"pani puri"`, spice mixes filtered out) | — |
| 13 | `pav_bhaji` | `INDB_OSR112` (`Pav bhaji`) | `INDB_OSR112` | `matched` | `INDB_OSR112` — `Pav bhaji` | `vegetarian` / `needs_review` *(missing unit)* |
| 14 | `vada_pav` | `null` (bare `"Vada pav"` query) | `null` (`unresolved_manual`) | `unresolved_manual` | None in 1,014-record DB -> Search DB / Add Manually | — |

---

## 3. Ambiguous or Unresolved Mappings

- **`jalebi` (`unresolved_manual`):** Absent from both the `1,014`-record offline JSON and `8,768`-record CSV. Prompts user with clear message `"Jalebi is not included in the bundled 1,014-record offline Indian food database. Search the database or add Jalebi nutrition manually."`
- **`pani_puri` (`unresolved_manual` offline / resolved online):** Absent from offline `1,014`-record JSON (`Poori` / `Bhel puri` are rejected so wrong nutrition is never auto-selected). Online against the `8,768`-record backend, `isValidClassNutritionCandidate` rejects spice mixes (`Badshah Pani Puri Masala 50g`, `Everest Pani Puri Masala`), pastes, khakhra, and chips, selecting `"pani puri"` (`270.0 kcal/100g`, vegetarian).
- **`vada_pav` (`unresolved_manual`):** Absent from both `1,014` and `8,768` datasets (`Medu vada` / `Pav bhaji` are explicitly excluded). Prompts user for Search DB / Add Manually.
- **`chole_bhature` (`partial_match`):** No combined `"Chole bhature"` single row exists in `indianFoodsCore.json` (`1,014`). Continues resolving `INDB_ASC143` (`Bhatura`) for backward compatibility while marking `isPartialComposite: true` and exposing `partialMatchNote` noting users can search `"Chickpeas curry"` (`INDB_ASC162`) separately if logging both components.
- **`poha` & `pav_bhaji` (`needs_review` DB flags preserved):** `INDB_BFP044` (`Poha`, duplicate/cross-source flag; verified `Vegetable poha` `INDB_BFP045` remains in candidates) and `INDB_OSR112` (`Pav bhaji`, `missing_servings_unit` flag, `servingKcal: 561`) are exact dish matches with unchanged upstream quality metadata preserved.

---

## 4. Nutrition & Serving-Size Verification (`calculateScaledNutrition`)

Verified using unaltered `indianFoodsCore.json` values via `src/utils/nutritionCalculator.js`:

| Class | Selected Record (`ID`) | Per `100g` | Default Serving Scaling Tested |
| --- | --- | --- | --- |
| `biryani` | `INDB_ASC123` (`Vegetable biryani/biriyani`) | `174.6 kcal`, `P 3.2g`, `C 18.6g`, `F 9.5g` | `1 plate` (`301.5g`) -> `526.4 kcal` |
| `chole_bhature` | `INDB_ASC143` (`Bhatura`) | `793.2 kcal`, `P 1.6g`, `C 10.7g`, `F 82.6g` | `1 serving` (`150g`) -> `1189.8 kcal` |
| `samosa` | `INDB_BFP431` (`Vegetable samosa`) | `443.1 kcal`, `P 2.2g`, `C 13.2g`, `F 42.2g` | `1 serving` (`150g`) -> `664.7 kcal` |
| **`dal`** | **`INDB_ASC155` (`Mixed dal`)** | **`61.9 kcal`, `P 2.5g`, `C 5.8g`, `F 3.1g`, `Fiber 1.6g`, `Na 141.4mg`** | **`1 bowl` (`297.9g`) -> `184.4 kcal`** |
| `dhokla` | `INDB_ASC474` (`Dhokla`) | `216.5 kcal`, `P 13.5g`, `C 30.7g`, `F 5.3g` | `1 piece` (`40g`) -> `86.6 kcal` |
| `dosa` | `INDB_ASC146` (`Masala dosa`) | `164.6 kcal`, `P 3.3g`, `C 19.6g`, `F 7.8g` | `1 serving` (`150g`) -> `246.9 kcal` |
| `poha` | `INDB_BFP044` (`Poha`) | `294.5 kcal`, `P 6.1g`, `C 35.1g`, `F 14.1g` | `1 bowl` (`54.6g`) -> `160.8 kcal` |
| `gulab_jamun` | `INDB_ASC348` (`Gulab Jamun with khoya`) | `586.1 kcal`, `P 2.0g`, `C 26.1g`, `F 53.2g` | `1 serving` (`150g`) -> `879.2 kcal` |
| `naan` | `INDB_ASC142` (`Naan`) | `286.4 kcal`, `P 8.1g`, `C 51.8g`, `F 5.0g` | `1 serving` (`150g`) -> `429.6 kcal` |
| **`pakora`** | **`INDB_ASC354` (`Mixed vegetable pakora/pakoda`)** | **`673.8 kcal`, `P 1.9g`, `C 5.1g`, `F 71.9g`, `Fiber 1.1g`** | **`1 plate` (`674.5g`) -> `4544.8 kcal`** |
| `paneer_dish` | `INDB_ASC195` (`Paneer curry`) | `176.5 kcal`, `P 7.8g`, `C 8.4g`, `F 12.4g` | `1 bowl` (`202.3g`) -> `357.1 kcal` |
| `pav_bhaji` | `INDB_OSR112` (`Pav bhaji`) | `96.5 kcal`, `P 2.7g`, `C 12.0g`, `F 4.3g` | `1 serving` (`150g`) -> `144.8 kcal` |

Manual user DB search (`searchLocalIndianFoods`) was verified completely intact: searching `"Moong dal halwa"` and `"Fish pakora"` directly in the manual Search DB screen still returns `INDB_ASC299` and `INDB_BFP421`.

---

## 5. Files Added / Modified

- **Added:** `J:\Nutriscan\NutriScanApp\src\utils\foodClassNutritionMap.v1.js` — versioned `stage2_49_1.v1` resolution map, dietary/category/spice-mix/sweet/fish exclusion validators, deterministic scorer, and unresolved manual guidance builder.
- **Modified:** `J:\Nutriscan\NutriScanApp\src\services\foodRecognitionService.js` — updated `resolveNutritionForFoodClass` to use `foodClassNutritionMap.v1.js` rules cleanly while staying backward-compatible (`found`, `food`, `candidates`).
- **Modified:** `J:\Nutriscan\NutriScanApp\src\screens\FoodRecognitionScreen.js` — uses `match.message`, `match.recommendedSearchQuery`, and `getRecommendedSearchQueryForClass` for `"Search DB"` / `"Search Full Indian Food Database"` / `"Add Manually"` guidance on unresolved dishes or generic overrides.
- **Added:** `J:\Nutriscan\NutriScanApp\tests\stage2_49_1_food_database_mapping.test.mjs` — automated tests for DB/model immutability, all 15 recognition classes, adversarial rejection of misleading foods (`Moong dal halwa`, `Fish pakora`, spice mixes), online `pani_puri` filtering, serving/macro calculations, and manual search preservation.
- **Added:** `J:\Nutriscan\NutriScanApp\reports\stage2_49_1_food_database_mapping\stage2_49_1_report.md` — this report.

---

## 6. Test Results & Integrity Confirmation

All checks were executed after the final code edit:

- **Full Node Test Suite (`node --test tests\*.test.mjs`):** **`69/69` passed** (`0` failed, `0` skipped, `27,509.12 ms`), including:
  - `phase2.test.mjs` (`5/5` Indian food DB tests)
  - `phase4.test.mjs` (nutrition scaling & dashboard calculations)
  - `stage2_45_food_recognition.test.mjs`
  - `stage2_49_ai_validation_parity.test.mjs` (`3/3`)
  - `stage2_49_1_food_database_mapping.test.mjs` (`4/4`)
- **Backend Indian DB Tests (`python test_phase2_indian_db.py` in `J:\Nutriscan\ai_model`):** **`6/6` passed** (`11.570 s`).
- **Backend FastAPI Tests (`python test_phase4_backend_api.py` in `J:\Nutriscan\ai_model`):** **`3/3` passed** (`3.152 s`).
- **Immutability Confirmed:**
  - `src/data/indianFoodsCore.json`: `1,014` records, `35` fields per record, SHA-256 `b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987` (unchanged).
  - `assets/models/food_recognition_v2_mobilenetv3/food_recognition_v2_mobilenetv3.onnx`: SHA-256 `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` (unchanged).
  - `MODEL_CLASSES` (`0..14`), `LOW_CONFIDENCE_THRESHOLD` (`0.6`), `AMBIGUOUS_MARGIN_THRESHOLD` (`0.15`), and `BLUR_VARIANCE_THRESHOLD` (`45.0`) in `src/utils/foodImagePreprocess.js` untouched.

**Status:** Stage 2.49.1 complete. Awaiting user approval before continuing to Stage 2.47 (Food Quantity Selection & Nutrition Calculation) or any dataset/model work.
