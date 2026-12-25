# NutriScan Stage 2.47 — Pre-Modification Inspection Report

- **Generated at:** `2026-12-07T16:40:00+05:30`
- **Inspected Targets:**
  - App UI & Navigation: `App.js`, `src/screens/FoodRecognitionScreen.js`, `src/screens/FoodDetailsScreen.js`, `src/screens/HistoryAndDiaryScreen.js`
  - Services & Helpers: `src/services/foodRecognitionService.js`, `src/services/indianFoodService.js`, `src/services/userApi.js`, `src/utils/foodImagePreprocess.js`, `src/utils/nutritionCalculator.js`, `src/utils/indianFoodSearch.js`, `src/utils/productHelpers.js`
  - Database & Backend: `src/data/indianFoodsCore.json`, `J:\Nutriscan\ai_model\dataset\processed\nutriscan_indian_food_database_v3.csv`, `J:\Nutriscan\ai_model\indian_food_service.py`, `J:\Nutriscan\ai_model\auth_and_tracker_routes.py`, `J:\Nutriscan\ai_model\tracker_db.py`, `J:\Nutriscan\ai_model\api.py`
  - Tests: `tests\phase4.test.mjs`, `tests\phase9_10.test.mjs`, `tests\stage2_45_food_recognition.test.mjs`

---

## 1. Database Schema, Units & Source of Truth Discovered

1. **Full CSV (`nutriscan_indian_food_database_v3.csv`, `8,768` rows, `117` columns — Protected Baseline SHA-256 `edfbd8cd...`):**
   - **Documented Nutrition Bases:** `per_100g` (`8,329` rows) and `per_100ml` (`439` rows).
   - **Serving Availability:** `serving_values_available = True` for `917` rows; `False` for `7,851` rows (`servings_unit = ""`).
   - **39 `unit_serving_*` Columns Preserved:** Columns 78–116 (`unit_serving_energy_kj` through `unit_serving_carotenoids_ug`) store Anuvaad INDB per-unit nutrients alongside per-100g normalized columns (`energy_kcal`, `protein_g`, `carbohydrates_g`, `fat_g`, `saturated_fat_g`, `sugars_g`, `free_sugars_g`, `fiber_g`, `salt_g`, `sodium_g`, `sodium_mg`) and 35 raw Anuvaad columns (`energy_kj` through `carotenoids_ug`).
   - **Serving Weight Consistency:** Verified across sample INDB rows (`Hot tea`, `Coffee`, `Iced tea`, etc.) that `(unit_serving_energy_kcal / energy_kcal) * 100` matches `(unit_serving_protein_g / protein_g) * 100`, giving an exact database-derived gram/ml weight for 1 `servings_unit`.
2. **Offline Bundled Core (`indianFoodsCore.json`, `1,014` rows):**
   - Stores `basis` (`per_100g` / `per_100ml`), `servingUnit`, `servingKcal`, `kcal`, `protein`, `carbs`, `fat`, `satFat`, `freeSugar`, `fiber`, `sodiumMg`, `calciumMg`, `ironMg`, `potassiumMg`, `vitCMg`.
   - Note: `INDB_OSR112` (`Pav bhaji`) has `servingUnit = ""` (`serving_values_available = False` in CSV) while retaining `unit_serving_energy_kcal = 561.0`; without a non-empty `servings_unit`, its unit cannot be safely assumed.
3. **API / Backend Contracts:**
   - FastAPI `POST /indian-foods/search` returns `normalizeIndianFoodItem()` records.
   - FastAPI `POST /diary` (`DiaryCreateRequest` in `auth_and_tracker_routes.py`) enforces:
     - `entry_source`: `"barcode_scan" | "indian_db_manual" | "custom_manual" | "user_corrected"`
     - `quantity_unit`: `"g" | "ml" | "piece" | "bowl" | "plate" | "cup" | "tbsp" | "serving"`
     - Idempotency key: `(user_id, client_request_id)` in `tracker_db.py`.

---

## 2. Specific Deficiencies Found in Existing Code (To Fix in Stage 2.47)

1. **Universal Fallback Serving Weights Were Fabricated (`nutritionCalculator.js`):**
   - `SERVING_UNITS` always exposes `piece (~80g)`, `serving (~150g)`, `bowl (~200g)`, `plate (~300g)`, `cup (~240g/ml)`, `tbsp (~15g/ml)` for every food even when no serving weight exists in the DB.
   - Even when verified serving weights *did* exist (`Vegetable samosa` `servingUnit: "samosa"` = `100.9 g`, `Dhokla` `servingUnit: "piece"` = `40 g`, `Masala dosa` `servingUnit: "dosa"` = `209.7 g`, `Naan` `servingUnit: "naan"` = `53.2 g`, `Vegetable biryani` `servingUnit: "plate"` = `301.6 g`), `inferGramEquivalent` checked `servingUnit.includes(quantityUnit)` — failing on `"samosa"`, `"dosa"`, `"naan"`, etc. and falling back to generic `80g` or `150g`!
2. **Misleading / Ambiguous AI-to-DB Matches (`foodImagePreprocess.js` & `foodRecognitionService.js`):**
   - `chole_bhature` fell back to `"Bhatura"` (`INDB_ASC143`), returning Bhatura alone instead of flagging that a complete `Chole Bhature` record is absent.
   - `dal` matched `Moong dal halwa` (a sweet dessert) offline instead of savory cooked `Mixed dal` (`INDB_ASC155`) / `Washed moong dal` (`INDB_ASC151`).
   - `pakora` selected `Fish pakora/pakoda` instead of default `Mixed vegetable pakora/pakoda` (`INDB_ASC354`).
   - `pani_puri` in full CSV matched packaged masala/chips/pastes or unverified packaged rows instead of returning unavailable/ambiguous.
3. **Quantity UI, Live Micronutrient Scaling, Navigation & Double-Tap Diary Protection (`FoodDetailsScreen.js` & `App.js`):**
   - `FoodDetailsScreen.js` lacked `+`/`-` stepper buttons for quantity, did not scale micronutrients (`calcium`, `iron`, `potassium`, `vitamin C`) with quantity, did not support arbitrary documented non-100g bases, and showed generic unverified serving units.
   - `FoodDetailsScreen.js` generated a fresh `client_request_id` inside every tap handler, allowing accidental double-taps after network completion to insert duplicate diary rows.
   - `App.js` dropped the `meta` argument from `FoodRecognitionScreen.onContinueToNutrition(food, meta)` and hardcoded `FoodDetailsScreen.onBack` to `"indian_search"` instead of returning to `"food_recognition"` when launched from AI recognition.
