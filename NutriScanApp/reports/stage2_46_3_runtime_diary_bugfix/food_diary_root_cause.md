# NutriScan Stage 2.46.3 — Food Diary `defaultCategory` Root-Cause Report

- **Timestamp:** `2026-12-07T18:50:15+05:30`
- **Reported Real-Device Error:** `Property 'defaultCategory' doesn't exist`

## 1. Confirmed Root Cause

A project-wide search located all occurrences of `defaultCategory` exclusively in [`src/screens/ManualFoodEntryScreen.js`](file:///J:/Nutriscan/NutriScanApp/src/screens/ManualFoodEntryScreen.js):

1. `handleSaveCustom()` (originally lines 273–363) declared:
   ```js
   const defaultCategory = customKind === "packaged_product" ? "Packaged Food" : "Custom Food";
   ```
   and used it inside `if (saveToLibrary && onSaveCustomFood) { ... food_category: customCategory.trim() || defaultCategory ... }`.
2. In `handleSaveSelected()` (originally lines 192–271, used when selecting a food from the Indian Food Database and tapping **"Add Verified Food to Diary"**), lines 213–239 contained a stray copy-pasted `if (saveToLibrary && onSaveCustomFood) { ... food_category: customCategory.trim() || defaultCategory ... }` block referencing `customName`, `customBrand`, `customCategory`, `defaultCategory`, and `parsedCustomRaw`.
3. Because `saveToLibrary` state defaults to `true` (and its toggle UI is hidden on the `"selected"` tab), and `defaultCategory` is **not declared** in `handleSaveSelected()`, every attempt to save a selected database food to the diary threw:
   `ReferenceError: Property 'defaultCategory' doesn't exist` before `onSaveDiaryEntry()` could run.

## 2. Database Schema & Category Mapping Verification

- **Indian Food DB (`src/utils/indianFoodSearch.js` + `src/data/indianFoodsCore.json`):**
  - `normalizeIndianFoodItem()` maps `raw.food_category || "Other Foods"` (or `raw.category || "Other Foods"`) into `category`.
  - Backend `/diary` (`DiaryEntryCreateRequest` in `auth_and_tracker_routes.py`) accepts `food_category: Optional[str] = Field(default="", max_length=100)`.
  - Backend `/custom-foods` (`CustomFoodCreateRequest`) accepts `food_category: Optional[str] = Field(default="Custom Food", max_length=100)`.

## 3. Fixes Implemented

1. **Extracted Shared Pure Helpers in [`src/utils/nutritionCalculator.js`](file:///J:/Nutriscan/NutriScanApp/src/utils/nutritionCalculator.js):**
   - `resolveFoodCategory(foodOrCategory, fallbackCategory = "")`: preserves non-empty category strings cleanly and applies an explicit fallback only when supplied (`""` for database foods so missing optional categories are never mislabeled, `"Custom Food"` / `"Packaged Food"` for user-entered items).
   - `buildSelectedFoodDiaryPayload(...)`: computes serving-scaled nutrition (`calculateScaledNutrition`), sets `entry_source: "indian_db_manual"`, sets `nutrition_source_type` (`"verified_database"` or `"unverified_database"`), preserves `selectedFood.category` cleanly, and sets `database_record_id` & `nova_group`.
   - `getCustomFoodDefaultCategory(customKind)`, `buildCustomFoodLibraryPayload(...)`, `buildCustomFoodDiaryPayload(...)`: handle custom food library and diary payloads cleanly.
2. **Updated [`src/screens/ManualFoodEntryScreen.js`](file:///J:/Nutriscan/NutriScanApp/src/screens/ManualFoodEntryScreen.js):**
   - Removed the stray `if (saveToLibrary && onSaveCustomFood)` block from `handleSaveSelected()`.
   - Wired `handleSaveSelected()` to `buildSelectedFoodDiaryPayload()` and `handleSaveCustom()` to `buildCustomFoodLibraryPayload()` + `buildCustomFoodDiaryPayload()`.
   - Existing Indian DB records, NOVA workflow, barcode scanning, diary tracking, and custom food library saving are preserved unchanged.
