# NutriScan — Stage 2.55 Navigation Usability Audit Report

**Date:** 2026-12-10
**Scope:** **Audit Only** — no application source files, router logic, UI components, models, datasets, or backend APIs modified.
**Router Preserved:** State-driven router in `NutriScanApp/App.js` (`screen` state + `BackHandler`) and the approved 4-tab bottom navigation (`Home`, `Scan`, `Daily Nutrition`, `Profile`).

---

## 1. Existing Navigation Structure

### 1.1 All Screen States in `App.js` (`18` screens)

| Screen Key | Component / Render Block | Primary Entry Points | Header Back (`onBack` / `onLeft`) | Android Hardware Back (`hardwareBackActionRef`) | Bottom Nav Present? |
|---|---|---|---|---|---|
| `home` | Inline in `App.js:2730+` | Launch, `goHome()` | Exits app (`false`) | Exits app (`false`) | Yes (4 tabs) |
| `food_recognition` | `FoodRecognitionScreen.js` | Home `Food Scan`, Profile/Reports `Scan` tab, Scanner mode tab | `goHome()` | `goHome()` (`App.js:1183`) | Yes (Idle only) |
| `scanner` | Inline Barcode Camera (`App.js:2437`) | Home `Scan Barcode`, Home/Diary/Search/Manual `Scan` tab, Product Hardware Back | `goHome()` (`App.js:2463`) | `goHome()` (`App.js:1183`) | Yes |
| `product` | `FoodDetailsScreen.js` (`mode="product"`) | Barcode Scan success | **`goHome()` (`App.js:2413`)** | **`openScanner()` (`App.js:1179`)** | No (sticky Add bar) |
| `indian_detail` | `FoodDetailsScreen.js` (`mode="indian"`) | `food_recognition`, `indian_search`, `history` (Favorites) | Origin-aware via `indianDetailOrigin` (`App.js:1899`) | Origin-aware (`App.js:1169`) | No (sticky Add bar) |
| `indian_search` | Inline Search (`App.js:1939`) | Home `Search Food`, AI Result `Search DB` | `goHome()` (`App.js:1945`) | `goHome()` | Yes |
| `manual_entry` | `ManualFoodEntryScreen.js` | Home `Manual Entry`, Diary `+ Add`, Barcode/AI/Details fallbacks | `setScreen("home")` (`App.js:1445`) | `goHome()` | Yes |
| `history` | `HistoryAndDiaryScreen.js` | Bottom Tab `Daily Nutrition`, Home cards, post-Manual Save (`App.js:620`), Profile/Dashboard | `goHome()` (`App.js:1670`) | `goHome()` | Yes |
| `dashboard` | `DashboardScreen.js` | Home Calorie Ring `"Details →"`, Daily Nutrition `"Open Dashboard"` | `goHome()` (`App.js:1756`) | `goHome()` | No |
| `water_weight` | `WaterWeightScreen.js` | Home `Water & Weight`, Daily Nutrition, Profile, Dashboard | `goHome()` (`App.js:1780`) | `goHome()` | No |
| `food_history` | `HistoryScreen.js` | Home `History →`, Daily Nutrition `Open Searchable History →`, Settings `Scan History` | `goHome()` (`App.js:1618`) | `goHome()` | No |
| `food_history_detail` | `HistoryRecordDetailScreen.js` | `HistoryScreen` tap record | `setScreen("food_history")` | `setScreen("food_history")` | No |
| `reports` | `ReportsScreen.js` | Home `Reports →`, Profile, Daily Nutrition, Dashboard | `goHome()` (`App.js:1816`) | `goHome()` | Yes |
| `profile` | `HealthProfileScreen.js` | Bottom Tab `Profile`, Home avatar/pill, Settings `Profile` | `goHome()` (`App.js:1479`) | `goHome()` | Yes |
| `settings` | `SettingsScreen.js` | Home gear icon, Profile `Settings` | `goHome()` (`App.js:1533`) | `goHome()` | No |
| `settings_nutrition` | `NutritionPreferencesScreen.js` | Profile `Nutrition Goals` or Settings `Nutrition Goals` | Return-aware via `nutritionPrefsReturnScreen` | Return-aware (`App.js:1161`) | No |
| `settings_notifications` | `NotificationSettingsScreen.js` | Settings `Notifications` | `setScreen("settings")` | `setScreen("settings")` | No |
| `settings_privacy` | `PrivacyDataScreen.js` | Settings `Privacy & Data` | `setScreen("settings")` | `setScreen("settings")` | No |
| `settings_about` | `AboutNutriScanScreen.js` | Settings `About NutriScan` | `setScreen("settings")` | `setScreen("settings")` | No |
| `nova_guide` | `NovaGuideScreen.js` | Home `Explore NOVA guide →`, Settings, About | `goHome()` (`App.js:1834`) | `goHome()` | No |
| `auth` | `AuthScreen.js` | Any Sign-In CTA (`openAuth(..., returnTo)`) | `authReturnScreen \|\| "home"` | `authReturnScreen \|\| "home"` | No |

### 1.2 Global Bottom Tab Behavior Matrix (`onNavigateTab`)

- **`Scan` tab destination varies by source screen:**
  - From `home` (`App.js:3205`), `history` (`App.js:1735`), `manual_entry` (`App.js:1460`), `indian_search` (`App.js:2381`) -> opens **Barcode Scanner** (`openScanner()`).
  - From `profile` (`App.js:1501`) and `reports` (`App.js:1821`) -> opens **AI Food Scan** (`openFoodRecognition()`).
- **`Profile` tab auth gating varies by source screen:**
  - From `home` (`App.js:3213`), `indian_search` (`App.js:2392`), `scanner` (`App.js:2723`), `reports` (`App.js:1826`) -> opens **`profile`** directly (works cleanly for signed-out guests).
  - From `manual_entry` (`App.js:1464`), `history` (`App.js:1736`), `food_recognition` (`App.js:1846`) -> checks `userSession ? "profile" : "auth"`, blocking offline/guest users from accessing Profile/Settings/Theme via the bottom tab.

---

## 2. Journey-by-Journey Audit (Journeys 1–9)

### Journey 1: Home → AI Scan → Recognition Result → Food Details → Save → Daily Nutrition
- **Current Flow:**
  1. Home `"Food Scan"` -> `food_recognition` (`TopNavBar` or `UnifiedScannerHeader` with Back -> `home`).
  2. Capture / Gallery -> `food_recognition` result view (`TopNavBar` left says `← Back` and exits to `home`; right `Clear` clears scan).
  3. Tap `Continue to <Dish> Nutrition →` -> `indian_detail` (`FoodDetailsScreen`). **Top-left Back button label still displays `"← Search"`** (`FoodDetailsScreen.js:361`) instead of `"← Scan Result"`, even though pressing it returns to `food_recognition`.
  4. Tap **Add ... to Meal**: `handleSaveFoodDetailsToDiary` (`App.js:951`) saves locally + syncs **and stays on `FoodDetailsScreen`**. `SuccessBanner` renders at the **top** of the `ScrollView` (`FoodDetailsScreen.js:379`), which is **off-screen above the fold** if the user scrolled down to tap the sticky bottom button (`line 1045`). There is **no action to view Daily Nutrition** (`screen = "history"`).

### Journey 2: Home → Barcode Scan → Product Details → Save
- **Current Flow:**
  1. Home `"Scan Barcode"` or Bottom Tab `Scan` -> `scanner`.
  2. Barcode detected -> Open Food Facts + NOVA lookup -> transitions to `product` (`FoodDetailsScreen` `mode="product"`).
  3. **Inconsistent Back behavior:** Header left says `"← Home"` and calls `goHome()` (`App.js:2413`), whereas Android **Hardware Back** calls `openScanner()` (`App.js:1179`).
  4. After tapping **Add to Meal**: stays on `product` with off-screen top `SuccessBanner` and **no "Go to Daily Nutrition" CTA** (only `"Scan Another Product →"`).
  5. Tapping `"Enter Barcode Manually"` or `"Add Product Manually"` from scanner -> opens `manual_entry`, whose Back button goes to `home` rather than back to `scanner`.

### Journey 3: Home → Food Search → Food Details → Add Food
- **Current Flow:**
  1. Home `"Search Food"` -> `indian_search` -> tap item -> `indian_detail` (`← Search`).
  2. Tap **Add to Meal**: saves, stays on `FoodDetailsScreen` with top-of-scroll banner and no link to Daily Nutrition.
  3. Search query, region, dietary filters, and recent searches live in `App.js` state (`indianQuery`, `indianRegion`, etc.), so returning from `indian_detail` preserves search state cleanly.

### Journey 4: Daily Nutrition → Edit Entry → Save → Return
- **Current Flow:**
  1. User opens `history` (`Daily Nutrition` tab -> `Meals` subtab) and scrolls down to Breakfast / Lunch / Dinner / Snacks.
  2. User taps **`Edit`** on a meal card (`HistoryAndDiaryScreen.js:1277`).
  3. **Inline Edit Card renders at line `627` near the top of the `ScrollView`**, above the Calorie Ring, macros, water card, and meal sections, **without scrolling the viewport up** or opening a modal. On a populated day, tapping `Edit` appears unresponsive until the user manually scrolls back to the top.
  4. Saving calls `onUpdateDiaryEntry`, closes the inline editor cleanly, and stays on `Daily Nutrition`. (Changing `subTab` while editing leaves no visual collision, though `editingEntry` remains in state.)

### Journey 5: Daily Nutrition → Delete Entry → Confirmation
- **Current Flow:**
  1. `HistoryAndDiaryScreen.js:382` uses native `Alert.alert("Delete Food Entry", ...)` (`Cancel` / `Delete`).
  2. Deletion removes the item immediately via `onDeleteDiaryEntry`, stays on `Daily Nutrition`, and updates totals cleanly.
  3. *(Inconsistency note: `HistoryScreen` and `HistoryRecordDetailScreen` use custom `ConfirmActionModal`, whereas `HistoryAndDiaryScreen` uses OS `Alert.alert` — both confirm reliably without extra confirmation screens.)*

### Journey 6: Home → History → Scan Details → Nutrition Details
- **Current Flow:**
  1. Home `"History →"` (or Settings `"Scan History"`, or Daily Nutrition `"Open Searchable History →"`) -> `food_history` (`HistoryScreen`).
  2. Tap scan/diary row -> `food_history_detail` (`HistoryRecordDetailScreen`).
  3. **Dead End (`No Nutrition Details` / `No Log to Diary`):** `HistoryRecordDetailScreen` displays read-only stored summary metrics (`Calories`, `Protein`, `Carbs`, `Fat`, etc.) and **`Delete`**, **with zero link** to:
     - Open interactive **Food Details & Serving Calculator** (`FoodDetailsScreen`) for that database/barcode food (unlike Favorites in `HistoryAndDiaryScreen` which has `onOpenFoodDetails`),
     - View the linked **Daily Nutrition** entry (`linkedDiaryEntryId` / `isLoggedInDiary`), or
     - Log a `"Preview Only"` scan to Daily Nutrition.
  4. Back from `food_history` ALWAYS goes to `home` (`App.js:1618`), even when opened from `Daily Nutrition` or `Settings`.

### Journey 7: Home → Profile → Settings → Return
- **Current Flow:**
  1. Home -> Bottom Tab `Profile` (or top gear icon directly to `settings`).
  2. From `Profile` -> tap Settings icon -> opens `settings` (`App.js:1481`).
  3. **Broken Return Path:** Tapping header **`← Back`** on `Settings` OR Android **Hardware Back** goes straight to **`home`** (`App.js:1533`, `App.js:1183`), NOT back to `Profile`!
  4. Similarly:
     - **Settings → About → NOVA Guide → Back** jumps to **`home`** (`App.js:1834`) instead of `About`/`Settings`.
     - **Settings → Scan History → Back** jumps to **`home`** (`App.js:1618`) instead of `Settings`.
     - *(By contrast, `settings_nutrition` already tracks `nutritionPrefsReturnScreen`, proving a simple return-screen pattern works inside `App.js`.)*

### Journey 8: Home → Reports → Return
- **Current Flow:**
  1. `Reports` can be launched from **4 screens**: `Home` (`Reports →`), `Profile` (`Reports & Analytics`), `Daily Nutrition` (`Weekly Trends`), and `Dashboard`.
  2. **Broken Return Path:** `ReportsScreen` `onBack` (`App.js:1816`) and Android Hardware Back (`App.js:1183`) ALWAYS jump back to **`home`**, even when opened from `Profile`, `Daily Nutrition`, or `Dashboard`.

### Journey 9: Any Screen → Back → Previous Relevant Screen
- **Confirmed Mismatches:**
  - `product` (`App.js:2413` vs `1179`): Top Bar Back goes to `home`; Hardware Back goes to `scanner`.
  - `settings`, `reports`, `food_history`, `water_weight`, `nova_guide`, `indian_search`, `manual_entry`, `dashboard`: Ignore which screen opened them and force return to `home`.
  - `AuthScreen`: Works cleanly via `authReturnScreen`, except when triggered via BottomNav `Profile` from `manual_entry`/`history`/`food_recognition` for guest users (forces Sign In instead of viewing Profile).

---

## 3. Confirmed Bugs vs Usability Recommendations

### A. Confirmed Bugs

| ID | Severity | Screen(s) & Location | Problem Description | Recommended Minimal Fix | Regression Risks |
|---|---|---|---|---|---|
| **BUG-NAV-01** | **High** | `App.js:2413, 1179`, `FoodDetailsScreen.js:361` | **Top Bar Back vs Hardware Back Conflict on Barcode Product Details:** Top bar `"← Home"` calls `goHome()`, whereas Android Hardware Back calls `openScanner()`. Also after saving a meal in `FoodDetailsScreen` (`App.js:951`), users stay stuck on `FoodDetailsScreen` with the `SuccessBanner` scrolled off the top above the fold and no `"View Daily Nutrition →"` action. | Make `product` top-bar Back return to `scanner` (label `"← Scanner"`, matching Hardware Back, while keeping Home reachable or via secondary link) OR unify both consistently; add inline `"View in Daily Nutrition →"` button next to the sticky save area / near bottom feedback banner after saving (and/or scroll to show confirmation clearly). | Barcode retry/camera remount tests (`stage2_48`, `stage2_54_group2`, `stage2_55_crash_fix`) expect `openScanner()` to run cleanly without active lockups; `openScanner()` resets state safely. |
| **BUG-NAV-02** | **High** | `App.js:1460, 1501, 1735, 1821, 2381, 3205` | **Inconsistent Bottom Navigation `Scan` & `Profile` Tab Targets:** `Scan` opens Barcode Scan on `home`/`history`/`manual_entry`/`indian_search`, but opens AI Food Scan on `profile`/`reports`. `Profile` opens `profile` directly on `home`/`indian_search`/`scanner`/`reports`, but redirects guest users to `auth` on `manual_entry`/`history`/`food_recognition`. | Standardize all `BottomNavBar` tabs via one shared helper `navigatePrimaryTab(tab)` in `App.js`: `home -> goHome()`, `scan -> openFoodRecognition()` or `openScanner()` consistently (both share the `[AI Food Scan \| Barcode Scan]` mode toggle, so using the same default everywhere is 100% predictable!), `history -> openDailyNutrition()`, `profile -> setScreen("profile")`. | Verify `stage2_54_group2`, `group3`, `group4`, `group5` and `crash_investigation` assertions on `openScanner` / `openFoodRecognition` tab targets before changing default Scan tab target. |
| **BUG-NAV-03** | **High** | `FoodDetailsScreen.js:361`, `App.js:1899` | **Incorrect `"← Search"` Back Label:** `FoodDetailsScreen` hardcodes `leftLabel={isProduct ? "← Home" : "← Search"}`, misleading users coming from AI Food Scan (`"food_recognition"`) or Daily Nutrition Favorites (`"history"`). | Pass `backLabel` prop cleanly from `App.js` (`"← Scan Result"` when `indianDetailOrigin === "food_recognition"`, `"← Daily Nutrition"` when `"history"`, `"← Search"` when `"indian_search"`). | Minimal (`TopNavBar` already supports custom `leftLabel`). Verify `stage2_49_10` regexes. |
| **BUG-NAV-04** | **High** | `App.js:1149-1185, 1533, 1816, 1618, 1780, 1834, 1445, 1945` | **Multi-Origin Screens Ignore Previous Screen on Back:** Entering `settings` from `profile`, `reports` from `profile`/`history`/`dashboard`, `food_history` from `settings`/`history`, `water_weight` from `profile`/`history`/`dashboard`, `nova_guide` from `settings`/`settings_about`, or `manual_entry`/`indian_search` from `food_recognition`/`scanner`/`indian_detail` drops the caller and forces Back to `home`. | Generalize the existing `nutritionPrefsReturnScreen` / `authReturnScreen` pattern into a lightweight explicit `screenReturnMap` (or small `navigateToSubScreen(target, returnTo)` helper in `App.js`) used consistently by both `TopNavBar.onBack` and `hardwareBackActionRef`. | Ensure sub-tab/`selectedProduct`/`selectedIndianFood` state remains valid when returning (avoid stale null screens). |
| **BUG-NAV-05** | **Medium** | `HistoryAndDiaryScreen.js:575-688, 1277` | **Inline `Edit Entry` Form Invisible Off-Screen After Scrolling:** Tapping `Edit` on Lunch/Dinner/Snacks opens an inline `AppCard` at the top of the `ScrollView`, leaving scrolled users staring at an unchanged meal card unless they manually scroll up. | Either convert `editingEntry` (and `editingCustom`) to a clean themed **Modal** (matching `TimePickerModal` / `ConfirmActionModal` style) OR attach a `scrollViewRef` to auto-scroll cleanly into view, or modal overlay so `Edit` works from any scroll position and stays put when saved/canceled. | Check `stage2_54_group3` & `stage2_51` UI tests that inspect `HistoryAndDiaryScreen` edit text/controls. |
| **BUG-NAV-06** | **Medium** | `App.js:3070, 3134, 3208, 1759, 1845` | **Sticky `historyInitialSubTab` Bleeds Into Later `Daily Nutrition` Visits:** Opening `Search -> ★ Favs` or `Manual Entry -> Custom Foods` sets `historyInitialSubTab` to `"favorites"` or `"custom"`, which is never reset when opening Daily Nutrition from Home bottom tab, Home cards, `FoodRecognitionScreen`, or `Dashboard`. Users unexpectedly land on `Favorites`/`Custom` instead of `Meals`. | Always clear `setHistoryInitialSubTab("diary")` (or pass a helper `openDailyNutrition(subTab = "diary")`) on every generic `Daily Nutrition` entry point (`BottomNavTab`, Home Quick Action, Recent Activity, Dashboard). | Zero risk; strictly improves predictability. |
| **BUG-NAV-07** | **Medium** | `HistoryRecordDetailScreen.js:1-258`, `App.js:1620-1648` | **History Scan Details Has No Path to Nutrition Details or Logging (`Journey 6` Broken Tail):** Tapping a scan record in `HistoryScreen` leads to `HistoryRecordDetailScreen` with no way to open interactive `FoodDetailsScreen` (`Adjust Serving` / `Add to Daily Nutrition`) for DB or barcode items or jump to the linked diary entry. | Add optional action button `"Open Food Details & Log →"` in `HistoryRecordDetailScreen` for scans/diary rows that resolve via `findOfflineIndianFoodById` or barcode/name lookup (or `"View in Daily Nutrition →"` when `isLoggedInDiary` is true). | Preserve historical read-only disclaimer when viewing history records; only open details on explicit user tap. |

---

### B. Usability & Architecture Friction Recommendations (Non-Bug Improvements)

| ID | Priority | Area Involved | Usability Friction | Recommended Improvement (Minimal, Preserving Architecture) |
|---|---|---|---|---|
| **UX-REC-01** | **Medium** | `history` (`HistoryAndDiaryScreen`) vs `dashboard` (`DashboardScreen`) vs `food_history` (`HistoryScreen`) vs `reports` (`ReportsScreen`) | **Four Overlapping Progress/History Screens:** Users have `Daily Nutrition` (containing `Meals`, `Trends`, `Favorites`, `Custom`, `Scans`), plus separate `DashboardScreen` (from Home ring `"Details →"`), `ReportsScreen` (weekly/monthly charts), and `HistoryScreen` (`Scan History` & Filters), creating confusion about where history or trends live. | Keep all existing screen modules intact (respecting feature preservation), but make labels & links explicit: rename Home ring link or consolidate quick access cleanly (`"Summary"` vs `"Weekly Reports"`), clarify `"Full Searchable History →"` vs `"Today's Scans"`, and add `"View All Scans →"` link consistently instead of competing headers. |
| **UX-REC-02** | **Medium** | `FoodDetailsScreen.js:292`, `ManualFoodEntryScreen.js`, `App.js:613, 951` | **Post-Save Behavior Differs Between `ManualFoodEntryScreen` and `FoodDetailsScreen`:** `ManualFoodEntryScreen` alerts and immediately navigates to `Daily Nutrition` (`history`), whereas `FoodDetailsScreen` stays put after saving. Beginners testing Food Search / Barcode / AI Scan think the entry wasn't added unless they look back at Daily Nutrition. | After saving in `FoodDetailsScreen`, show a clear persistent bottom-bar confirmation row right above/inside the sticky bar: **`✓ Saved to Dinner • [View Daily Nutrition →]`** (plus `[Scan Another]` in scanner modes), giving immediate visibility and a 1-tap next step without jarring forced redirects. |
| **UX-REC-03** | **Low** | `FoodRecognitionScreen.js:1143-1149` | **AI Result Header `← Back` Exits Camera Instead of Returning to Live Viewfinder:** Viewing an AI photo result shows `← Back` (exits to Home) and `Clear` (top right, resets to idle camera), alongside `Retake Photo` inside the scroll card. | Make header `← Camera` (when `result` or `errorMsg` is shown, return to idle live AI viewfinder via `clearCurrentScan()`) while keeping Home accessible via `UnifiedScannerHeader` / idle `← Back`, OR make `Retake` vs `Exit` labels explicit so users don't accidentally drop back to Home. |
| **UX-REC-04** | **Low** | `SettingsScreen.js`, `HealthProfileScreen.js`, `ReportsScreen.js`, `HistoryAndDiaryScreen.js` | **Preserving User Drafts When Switching Screens:** Switching out of `ManualFoodEntryScreen` preserves `custom` drafts (`manualDraft` in `App.js`), whereas leaving `indian_search` or `HealthProfileScreen` resets some unsaved local section states (`sectionView`, unsaved text fields on unmount). | Add an unsaved-changes confirmation or preserve simple draft state cleanly on `HealthProfileScreen` if the user taps `Settings` / tabs mid-edit. |

---

## 4. Proposed Phased Minimal Fix Plan (Awaiting Approval Before Editing)

If approved, changes should be implemented strictly in `App.js`, `FoodDetailsScreen.js`, `HistoryAndDiaryScreen.js`, `HistoryRecordDetailScreen.js`, and `FoodRecognitionScreen.js` without changing React Navigation, design tokens, bottom-nav items, AI models, or backend APIs:

1. **Fix `openDailyNutrition(subTab)` & `navigatePrimaryTab(tab)` in `App.js`** (Fixes **BUG-NAV-02** & **BUG-NAV-06**):
   - Unify BottomNav `Scan` and `Profile` actions across all screens and always reset `historyInitialSubTab` when opening Daily Nutrition generically.
2. **Add lightweight `returnScreen` tracking helper in `App.js` + dynamic `leftLabel` in `FoodDetailsScreen.js`** (Fixes **BUG-NAV-01**, **BUG-NAV-03**, **BUG-NAV-04**):
   - Align TopBar Back and Hardware Back for `product`, `settings`, `reports`, `food_history`, `water_weight`, `nova_guide`, `manual_entry`, and `indian_search` with their actual caller screen, and show accurate `← Scan Result` / `← Daily Nutrition` / `← Scanner` / `← Search` labels.
3. **Improve Post-Save Feedback & Edit Visibility** (Fixes **BUG-NAV-05** & **UX-REC-02**):
   - Show the saved confirmation + `"View Daily Nutrition →"` CTA visibly at the sticky bottom bar of `FoodDetailsScreen` after saving, and display `HistoryAndDiaryScreen`'s Diary/Custom Entry Editor as a visible modal (or auto-scrolled top panel) when tapping `Edit`.
4. **Add History Record -> Food Details / Daily Nutrition Link** (Fixes **BUG-NAV-07**):
   - Add `"View in Daily Nutrition →"` / `"Open Food Details & Serving Calculator →"` action on `HistoryRecordDetailScreen`.

---

**Next Step:** Review this audit and confirm which fixes (`BUG-NAV-01` through `BUG-NAV-07` and/or `UX-REC-01` through `UX-REC-04`) you approve for implementation. No code has been modified.
