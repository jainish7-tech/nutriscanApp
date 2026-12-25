# NutriScan — Stage 2.54 Phase 2, Group 3 Report
## Nutrition Experience Stitch Design Integration

**Date:** 2026-12-08  
**Scope:** Group 3 only (Daily Nutrition Dashboard, Food Search, Manual Food Entry, Food Details & Serving Sizes, Custom Foods & Favorites). Group 4 was not started.  
**Pre-Edit Backup:** `J:\Nutriscan\backups\stage2_54_group3_pre_edit_20261208` (contains pre-edit copies of `App.js`, `HistoryAndDiaryScreen.js`, `DashboardScreen.js`, `ManualFoodEntryScreen.js`, `FoodDetailsScreen.js`, `UiPrimitives.js`).  
**Stitch Reference Inspected (Read-Only):** 28 extracted HTML references from the approved Stitch archive under `stitch_group3/` (`daily_nutrition_main_dashboard.html`, `search_food_main_results.html`, `manual_food_entry_form.html`, `food_details_complete_serving_sizes.html`, `my_foods_custom_foods_list.html`, `my_foods_favorites_quick_add.html`, and supporting state variants).

---

## 1. Files Created and Modified

- **Created:** `J:\Nutriscan\NutriScanApp\src\utils\group3UiHelpers.js`
  - `formatFriendlyDayLabel(isoDateStr, todayIso)` — formats friendly date titles (`Today, Dec 8`, `Yesterday, Dec 7`, `Tomorrow, Dec 9`, `Dec 5`).
  - `classifyDateRelativeToToday(isoDateStr, todayIso)` — classifies selected dates as `past`, `today`, or `future`.
  - `computeMealCalorieShares(entries, totalCalories)` — aggregates breakfast, lunch, dinner, and snack calories and percentage shares strictly from logged entries.
  - `buildSelectedServingSummary(qtyNum, unit, gramsEquivalent, isLiquid)` — formats active portion summaries cleanly (`1.5 bowl (300 g)`, `250 ml`).
  - `buildRecentSearchTerms(prevList, nextTerm, maxItems)` — manages case-insensitive deduplicated recent query chips.
  - `mapFavoriteToDetailRecord(fav)` — converts a saved favorite item into a normalized detail record while preserving `null` missing nutrients and custom food IDs.
  - `sortSavedFoodItems(items, mode)` — supports `recent` ordering and case-insensitive `az` (`A–Z`) sorting.
- **Updated:** `J:\Nutriscan\NutriScanApp\src\screens\HistoryAndDiaryScreen.js` (Group 3A & 3E)
- **Updated:** `J:\Nutriscan\NutriScanApp\src\screens\DashboardScreen.js` (Group 3A)
- **Updated:** `J:\Nutriscan\NutriScanApp\App.js` (Group 3B + Group 3 navigation props)
- **Updated:** `J:\Nutriscan\NutriScanApp\src\screens\ManualFoodEntryScreen.js` (Group 3C)
- **Updated:** `J:\Nutriscan\NutriScanApp\src\screens\FoodDetailsScreen.js` (Group 3D)
- **Created:** `J:\Nutriscan\NutriScanApp\tests\stage2_54_group3_nutrition_ui.test.mjs`

---

## 2. Summary of Integration by Experience

### Group 3A — Daily Nutrition Dashboard (`HistoryAndDiaryScreen.js` & `DashboardScreen.js`)
- Integrated Forest Hero calorie card (`theme.heroCard`) with `CalorieProgressRing`, tabular numerals (`TABULAR_NUMS`), calorie remaining / exceeded guidance, and a 2×2 macro grid (`Protein`, `Carbs`, `Fat`, `Fibre` using Stitch macro accent tokens while keeping `"Unavailable"` when fibre is missing).
- Added friendly date header (`formatFriendlyDayLabel`) + relative date context (`past` / `future` banner via `classifyDateRelativeToToday` and quick `Jump to Today`).
- Preserved water quick-add controls (`100`, `200`, `250`, `500 ml` + custom ml entry and logged entry removal), `Daily Nutrition Details & Meal Split` (`Total Sugars`, `Total Sodium`, `mealShares`), inline edit/delete diary actions, Trends tab (`Weekly (Last 7 Days)` / `Monthly (Last 30 Days)`, `formatShortChartDateLabel`), `Edit Goals`, and shared `BottomNavBar` (`Home`, `Scan`, `Daily Nutrition` active, `Profile`).

### Group 3B — Food Search (`App.js` `screen === "indian_search"`)
- Upgraded header to `Search Food` with `★ Favs` quick-jump pill directly to Daily Nutrition Favorites sub-tab.
- Preserved `indianSearchInputRef` and `openIndianSearch({ autoFocus: true })` behavior, added focused input border styling (`indianSearchFocused`), and added session `recentSearchTerms` chips (`buildRecentSearchTerms`).
- Preserved offline Indian DB search + custom foods inclusion + regional/dietary/record-type filters, displaying tabular kcal + P/C/F macro strips on result cards alongside shared `BottomNavBar`.

### Group 3C — Manual Food Entry (`ManualFoodEntryScreen.js`)
- Preserved `validateManualFoodInput`, `user_entered` provenance tags, `zero` vs `null` semantics, double-submit lock (`submitLockRef`), and dual Manual / Selected entry tabs.
- Added saved custom food shortcut banner (`onOpenSavedCustomFoods`), `-` / `+` quantity stepper buttons alongside quick presets & unit chips, category suggestion pills (`Homemade Food`, `Indian Food`, `Breakfast`, `Lunch`, `Dinner`, `Snacks`, `Beverages`), and Forest `CALCULATED PREVIEW` card with `TABULAR_NUMS`.

### Group 3D — Food Details & Serving Sizes (`FoodDetailsScreen.js`)
- Added `ACTIVE SERVING` / `ENERGY` live summary strip (`buildSelectedServingSummary` + kcal + `P/C/F/Fibre` pills) inside the Forest Hero Card (`theme.heroCard`), preserving missing nutrients as `"Not reported"` / `"—"`.
- Added `-` / `+` serving quantity steppers (`stepQuantity`) supporting fractional increments (`0.5` for `piece`/`bowl`/`plate`/`cup`/`tbsp`) and mass increments (`25` for `g`/`ml`/Custom grams) without double multiplication.
- Fixed Custom grams quantity forwarding for packaged barcode items (`isProduct`) so custom gram totals scale accurately across both Indian DB and packaged foods.
- Added macro accent dots (`proteinColor`, `carbsColor`, `fatColor`, `fiberColor`) and `TABULAR_NUMS` to scaled nutrition cards while preserving `"Not reported"`, `"Missing (not 0)"`, NOVA labels (`getNovaClassificationInfo`), `onRetryAi`, Favorite toggle, and `submitLockRef`.

### Group 3E — Custom Foods & Favorites (`HistoryAndDiaryScreen.js` `"favorites"` & `"custom"` sub-tabs)
- Added `Recent` | `A–Z` sorting (`sortSavedFoodItems`), 4-macro summary strips on saved cards, `"View Details"` opening `FoodDetailsScreen` (`indianDetailOrigin === "history"` via `mapFavoriteToDetailRecord`), `+ Add Custom Food` shortcut, inline edit/delete confirmation, duplicate-favorite guard (`isDuplicateFavorite`), and empty state guidance.

---

## 3. Preserved Architecture, Models & APIs

- **No changes** were made to backend API endpoints, database schemas, `nutritionTrackingStore.v1.js` persistence schema, `App.js` state-driven routing model, ONNX recognition models/thresholds/class mappings, NOVA rules, Stage 2.52 Settings, Stage 2.53 History timestamps/viewer, or Group 1/2 shared bottom bar and logo.
- Custom foods & favorites continue persisting locally offline and syncing when signed in (`userSession?.access_token`). Offline-only sessions do not sync to backend until signed in.
- Dark and Light themes use tokens from `LIGHT_THEME` and `DARK_THEME` in `src/theme/designSystem.js` (`heroCard`, `heroCardSubtle`, `proteinColor`, `carbsColor`, `fatColor`, `fiberColor`, `primary`, `surfaceMuted`, `borderStrong`).

---

## 4. Verification Results

All automated checks were run after the final Group 3 code edit:

1. **Syntax verification (`node --check`)** on `src/utils/group3UiHelpers.js`, `src/screens/HistoryAndDiaryScreen.js`, `src/screens/DashboardScreen.js`, `src/screens/ManualFoodEntryScreen.js`, `src/screens/FoodDetailsScreen.js`, and `App.js`: **exited with code 0**.
2. **Group 3 unit & contract tests (`node --test tests\stage2_54_group3_nutrition_ui.test.mjs`):** **9/9 passed, 0 failed, 0 skipped**.
3. **Full test suite (`node --test tests\*.test.mjs`):** **159/159 passed, 0 failed, 0 cancelled, 0 skipped** (duration: `17324.0041ms`).
4. **Android Metro bundle export (`node node_modules\expo\bin\cli export --platform android --dev --clear`):** **exited with code 0**, bundled `842 modules` (`index-d41d8cd98f00b204e9800998ecf8427e.js`, `9.7MB`), including `food_recognition_v2_mobilenetv3.onnx` and `nutriscan_official_logo.png`.

Physical Android runtime testing has **not** yet been run after Group 3 changes.

---

## 5. Physical Android Retest Checklist (Group 3 Only)

1. **Daily Nutrition Dashboard (3A):** Open Daily Nutrition via bottom bar -> check Forest hero ring, 2×2 macro cards (verify missing Fibre stays `"Unavailable"`), water `+100`/`+200`/`+250`/`+500 ml` and entry removal, date switching with Past/Future banner + `Jump to Today`, Daily Nutrition Details & Meal Split, Trends toggle, and `BottomNavBar`. Test in **Light and Dark** modes.
2. **Food Search (3B):** Tap Search from Home/nav -> confirm keyboard focus (`indianSearchInputRef`), run queries -> confirm recent search chips appear and tap cleanly, verify `★ Favs` shortcut jumps to Favorites sub-tab, and confirm P/C/F strips align with no text truncation.
3. **Manual Food Entry (3C):** Open Manual Food Entry -> test `per_portion` vs `per_100` Forest preview updates, category suggestion chips, `-`/`+` quantity steppers, browse custom foods shortcut, and confirm missing optional fields stay null while `0` saves as `0`.
4. **Food Details & Serving Sizes (3D):** Open both an Indian DB item and a barcode/Favorite item -> test presets (`100 g`, `1 piece`, `1 bowl`, `1 plate`, `Custom grams`), `-`/`+` fractional/gram steppers, live `ACTIVE SERVING` / `ENERGY` hero update, `"Not reported"` preservation on missing nutrients, NOVA display/retry on barcode items, Favorite toggle, and `Add to <Meal>` without double scaling.
5. **Custom Foods & Favorites (3E):** Switch to `Favorites` and `Custom` sub-tabs -> test `Recent` vs `A–Z` sorting, `View Details`, 1-tap `Add to <Meal>`, inline Custom Food edit/delete, and offline persistence across app reload.
