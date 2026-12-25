# NutriScan Stage 2.54 — Phase 1: Reference Inspection, UI Audit & Design Integration Plan

> **Phase Constraint:** Inspection and Planning ONLY. Zero application code, navigation, AI/NOVA logic, backend schemas, or build assets were modified in this phase.

---

## A. Pre-Inspection Backup & Baseline Verification

- **Stage 2.54 Pre-Inspection Backup:** [`J:\Nutriscan\backups\stage2_54_pre_inspection_20261208`](file:///J:/Nutriscan/backups/stage2_54_pre_inspection_20261208) (`46` files covering `App.js` and full `src/` tree; all Phase 1, Phase 2, Stage 2.52, and Stage 2.53 backups preserved intact).
- **Existing Automated Test Baseline (`node --test tests\*.test.mjs`):** `126` passed, `0` failed, `0` skipped (`duration_ms: 17172.6367`).
- **Google Stitch Reference Location:**
  - Expected workspace path `J:\Nutriscan\design_reference` and `J:\Nutriscan\NutriScanApp\design_reference`: **Not present** (`False`).
  - Uploaded Stitch ZIP archive inspected read-only: [`stitch_nutriscan_ui_design_system.zip`](file:///C:/Users/Jainish/.gemini/antigravity/brain/b7c8d8db-5f72-48fc-99ef-a95e86d09a81/.user_uploaded/media_1796681515180_5276c4da.zip) (`184` ZIP entries: `90` HTML screens, `1` Markdown spec `nutriscan_design_system.md`, `1` PNG logo asset `designer_dab751.png/screen.png`).
  - *(Optional hygiene step prior to Phase 2: extract a read-only copy to `J:\Nutriscan\design_reference\` only if you want it checked alongside the workspace, leaving source code untouched.)*

---

## B. Stitch Export Inventory (`stitch_nutriscan_ui_design_system.zip`)

| Category | Folders / Files | Count | Key Reference Screen(s) |
|---|---|---:|---|
| Design System Spec & Docs | `nutriscan_design_system.md`, `01_brand_identity` .. `07_states_dialogs` | 8 | `01_brand_identity`, `02_colour_typography`, `05_nova_classification`, `06_navigation_components` |
| Official Logo PNG | `designer_dab751.png/screen.png` | 1 | Official white-bg green apple + barcode scan frame + `"NutriScan"` + `"Scan. Track. Eat Smarter."` |
| Splash & Onboarding | `splash_screen`, `onboarding_scan_your_food`, `onboarding_understand_your_nutrition`, `onboarding_track_your_daily_health` | 4 | `splash_screen`, `onboarding_*` |
| Authentication | `login_screen`, `login_validation_error_state`, `registration_screen`, `registration_success_state`, `forgot_password_screen` | 5 | `login_screen`, `registration_screen`, `forgot_password_screen` |
| Home Dashboard | `home_dashboard_main_state`, `home_dashboard_nutrition_progress_state`, `home_dashboard_empty_recent_activity_state`, `home_dashboard_loading_state` | 4 | `home_dashboard_main_state` |
| Scanner Flows (Main + AI + Barcode) | `scanner_main_ai_food_scan`, `scanner_main_barcode_scan`, `ai_scanner_*` (6), `barcode_scanner_*` (5) | 13 | `scanner_main_ai_food_scan`, `scanner_main_barcode_scan` |
| AI Recognition Results | `food_recognition_result_complete`, `food_result_*` (7) | 8 | `food_recognition_result_complete` |
| Barcode Product Details | `barcode_product_details_complete`, `barcode_product_custom_quantity_added`, `barcode_product_missing_data_unavailable` | 3 | `barcode_product_details_complete` |
| Daily Nutrition | `daily_nutrition_main_dashboard`, `daily_nutrition_add_food_item_actions`, `daily_nutrition_goal_exceeded`, `daily_nutrition_previous_date_feedback`, `daily_nutrition_empty_future_date`, `daily_nutrition_loading_offline` | 6 | `daily_nutrition_main_dashboard` |
| Food Search | `search_food_main_results`, `search_food_typing_suggestions`, `search_food_filters_sorting`, `search_food_preview_quantity`, `search_food_added_to_daily_nutrition`, `search_food_loading_empty_error` | 6 | `search_food_main_results`, `search_food_preview_quantity` |
| Manual Entry & Food Details | `manual_food_entry_*` (4), `food_details_complete_serving_sizes`, `food_details_added_validation`, `food_details_custom_food_actions`, `food_details_loading_missing_offline` | 8 | `manual_food_entry_form`, `food_details_complete_serving_sizes` |
| Custom Foods & Favorites (`My Foods`) | `my_foods_custom_foods_list`, `my_foods_favorites_quick_add`, `my_foods_create_edit_custom_food`, `my_foods_validation_saved_delete`, `my_foods_empty_search_offline` | 5 | `my_foods_custom_foods_list`, `my_foods_favorites_quick_add` |
| Profile & Health Info | `profile_main_health_summary`, `health_information_measurements_activity`, `profile_nutrition_goals_management`, `profile_edit_personal_information`, `profile_states_validation_logout` | 5 | `profile_main_health_summary`, `health_information_measurements_activity` |
| Water & Weight Tracking | `water_tracking_dashboard_history`, `water_tracking_custom_amount_goal`, `weight_tracking_progress_history`, `weight_tracking_add_edit_weight`, `water_weight_empty_goal_exceeded_offline` | 5 | `water_tracking_dashboard_history`, `weight_tracking_progress_history` |
| Reports & Analytics | `reports_analytics_daily_overview`, `reports_analytics_weekly_macro_meal`, `reports_analytics_monthly_water_weight`, `reports_custom_date_range_export`, `reports_empty_loading_offline_states` | 5 | `reports_analytics_daily_overview`, `reports_analytics_weekly_macro_meal` |
| Settings & Notifications | `settings_main`, `settings_nutrition_preferences`, `settings_loading_permission_validation_offline`, `notifications_preferences_master_switch`, `notifications_reminder_time_master_disabled`, `privacy_data_logout_about_nutriscan` | 6 | `settings_main`, `notifications_preferences_master_switch`, `privacy_data_logout_about_nutriscan` |

**Verified Stitch Standards Across All Screens:**
- Bottom Nav (`75` sub-screens checked): Strictly **Home**, **Scan**, **Daily Nutrition**, **Profile** (zero `"Diary"` occurrences), using an inline `24x24` stroke SVG clock icon (`circle r=9 + path M12 7v5l3.2 2.2`) for **Daily Nutrition**.
- Viewport / Spacing: Android-first `max-w-md` (`448px` max container), `4px` base grid (`16px` page margin & card padding), `44px–48px` min touch heights, `tabular-nums` on calories/macros.

---

## C. Current Android App Inventory

- **Routing Architecture ([App.js](file:///J:/Nutriscan/NutriScanApp/App.js)):** Single-state `screen` router (`home`, `auth`, `manual_entry`, `profile`, `settings`, `settings_notifications`, `settings_nutrition`, `settings_privacy`, `settings_about`, `food_history`, `food_history_detail`, `history`, `dashboard`, `water_weight`, `reports`, `nova_guide`, `food_recognition`, `indian_detail`, `indian_search`, `product`, `scanner`). React Navigation libraries are in `package.json` but **unused** (state-driven routing must be preserved).
- **Theme & Primitives:** [designSystem.js](file:///J:/Nutriscan/NutriScanApp/src/theme/designSystem.js), [UiPrimitives.js](file:///J:/Nutriscan/NutriScanApp/src/components/UiPrimitives.js), [SettingsUi.js](file:///J:/Nutriscan/NutriScanApp/src/components/SettingsUi.js), [NutriScanLogo.js](file:///J:/Nutriscan/NutriScanApp/src/components/NutriScanLogo.js), [InAppFoodCameraModal.js](file:///J:/Nutriscan/NutriScanApp/src/components/InAppFoodCameraModal.js).
- **Screens (`src/screens/`):** `AuthScreen.js`, `DashboardScreen.js`, `FoodDetailsScreen.js`, `FoodRecognitionScreen.js`, `HealthProfileScreen.js`, `HistoryAndDiaryScreen.js`, `HistoryRecordDetailScreen.js`, `HistoryScreen.js`, `ManualFoodEntryScreen.js`, `NotificationSettingsScreen.js`, `NovaGuideScreen.js`, `NutritionPreferencesScreen.js`, `PrivacyDataScreen.js`, `ReportsScreen.js`, `SettingsScreen.js`, `WaterWeightScreen.js`, `AboutNutriScanScreen.js` (`17` screen modules + inline Home/Barcode Scanner/Indian Search in `App.js`).
- **Native Capabilities Constraint (`package.json`):** Expo `~58.1.1`, React Native `0.88.1`; **no** `expo-font`, `@expo/vector-icons`, or `react-native-svg` installed in `node_modules`. Since Stage 2.54 must **not** rebuild or install an APK, UI updates must stay **100% pure JS / React Native Views + local PNG assets**.

---

## D. Screen-by-Screen Comparison (All 18 Areas)

| # | Area | Current Implementation | Stitch Reference(s) | Key Design Differences & Missing Pieces | Preservation / Complexity / Status |
|---|---|---|---|---|---|
| 1 | **Splash & Onboarding** | None (`App.js` boots into `home`; static native `app.json` splash `#123828`) | `splash_screen`, `onboarding_*` (3) | App lacks JS splash transition & first-run onboarding carousel; `icon.png` uses old white-leaf art instead of apple logo | Optional JS overlay using `AsyncStorage` flag; **Low–Med**; Stitch: **Current** *(Note: native OS splash cannot change without APK rebuild)* |
| 2 | **Authentication** | [AuthScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/AuthScreen.js) | `login_*`, `registration_*`, `forgot_password_screen` | Stitch has cleaner segmented Login/Register header + subtle health-probe badge + Forgot Password mockup | Preserve JWT, SecureStore, server probe, offline guest flow; `forgot_password_screen` is **Unsupported** (no backend route); **Medium**; Stitch: **Current (except Forgot Password)** |
| 3 | **Home Dashboard** | [App.js](file:///J:/Nutriscan/NutriScanApp/App.js#L2150-L2481) | `home_dashboard_*` (4) | Stitch features Search Entry Bar at top, Forest calorie hero card with circular progress ring, 3-col Macro cards + compact Fibre bar, Quick Actions grid, Water preview, Recent Activity, plus Apple Logo left + Notification/Profile avatar pills | Preserve Goals, Water/Weight/Reports/History shortcuts, theme toggle, AI/Barcode cards, 4-tab nav; **High**; Stitch: **Current** |
| 4 | **AI Food Scanner** | [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js) + [InAppFoodCameraModal.js](file:///J:/Nutriscan/NutriScanApp/src/components/InAppFoodCameraModal.js) | `scanner_main_ai_food_scan`, `ai_scanner_*` (6) | Stitch unifies top Mode Tabs (`AI Food Scan` \| `Barcode Scan`) on Forest backdrop, 4 corner brackets, guidance pill, gallery/flash/shutter/flip controls | Keep ONNX MobileNetV3 model, 15 classes, preprocessing, pending camera recovery, `onRecordAiScan`; verify flash/flip support on camera modal; **High**; Stitch: **Current** |
| 5 | **Barcode Scanner** | Inline in [App.js](file:///J:/Nutriscan/NutriScanApp/App.js#L1990-L2090) | `scanner_main_barcode_scan`, `barcode_scanner_*` (5) | Stitch shares scanner mode switcher, dimmed backdrop with rectangular barcode target, manual barcode action, rich loading/not-found/error cards | Preserve `scanLockRef`, `lookupInFlightRef`, Stage 2.53 Retry flows (`handleRetryLookup`, `handleRetryScanCamera`, `handleRetryProductFromAnalysis`); **Medium**; Stitch: **Current** |
| 6 | **AI Recognition Results** | [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js#L710-L850) | `food_recognition_result_complete`, `food_result_*` (7) | Stitch displays dish card + confidence pill + serving presets (`Standard/Small/Medium/Large/Custom`), Calorie Anchor Card, stacked macro bar, Top-3 disambiguation | Preserve 15-class thresholds, low-confidence ambiguity card, Top-3 override, `handleRecordAiFoodScan`, Indian DB lookup; **High**; Stitch: **Current** |
| 7 | **Barcode Product Details** | [FoodDetailsScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodDetailsScreen.js) (`mode="product"`) | `barcode_product_*` (3) | Stitch elevates Forest Calorie summary, prominent human-readable NOVA badge card, portion presets + custom input, nutrient tiles & meal picker | Keep Open Food Facts image carousel, NOVA classifier & Retry AI, exact scaling, Favorites toggle, Dairy logging; **Medium**; Stitch: **Current** |
| 8 | **Daily Nutrition** | [HistoryAndDiaryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryAndDiaryScreen.js) + [DashboardScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/DashboardScreen.js) | `daily_nutrition_*` (6) | Stitch integrates Date Selector strip, Forest Calorie Overview, 2x2 Macro cards (`P/C/F/Fibre`), Water strip, collapsible meal sections + Add Food bottom sheet | Preserve 5 sub-tabs (`Diary`, `Trends`, `Favs`, `Custom`, `Scans`), Goals editor, edit/delete meal, History link; **High**; Stitch: **Current (Ambiguity: `DashboardScreen` overlaps partially with Stitch `Daily Nutrition` + `Reports`)** |
| 9 | **Food Search** | Inline `indian_search` in [App.js](file:///J:/Nutriscan/NutriScanApp/App.js#L1629-L1945) | `search_food_*` (6) | Stitch adds recent searches, category quick cards, preview-with-portion card, refined region/dietary/type filter chips & empty/error states | Preserve 8,773-food unified DB + custom foods search, offline fallback banner, server retry; **Medium–High**; Stitch: **Current** |
| 10 | **Manual Food Entry** | [ManualFoodEntryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/ManualFoodEntryScreen.js) | `manual_food_entry_*` (4) | Stitch uses clean grouped cards (`Food Info`, `Nutrition`, `Meal Selection`), inline validation messages, discard confirmation dialog | Preserve 3-way entry (`Search`, `Manual`, `Custom`), draft preservation, zero vs null semantics, photo upload; **Medium**; Stitch: **Current** |
| 11 | **Food Details** | [FoodDetailsScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodDetailsScreen.js) (`mode="indian"`) | `food_details_*` (4) | Stitch unifies hero nutrition summary, `Small/Medium/Large/Custom` portion pills, micronutrients, calculated-recipe review notice | Preserve micronutrient cards (`Ca/Fe/K/VitC`), calculated-estimate badge, back-origin handling (`food_recognition` vs `indian_search`); **Medium**; Stitch: **Current** |
| 12 | **Custom Foods & Favorites** | Sub-tabs in [HistoryAndDiaryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryAndDiaryScreen.js#L1085-L1232) | `my_foods_*` (5) | Stitch provides dedicated "My Foods" layout for Favorites quick-add cards & Custom Food create/edit/delete sheets | Preserve local/server CRUD & 1-tap meal logging without duplicating `HistoryAndDiaryScreen` state; **Medium**; Stitch: **Current** |
| 13 | **Profile** | [HealthProfileScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HealthProfileScreen.js) | `profile_*` (4), `health_information_measurements_activity` | Stitch splits Profile summary card (`Name, BMI, Goal`), Health Info form, and Nutrition Goals into crisp grouped sections with Sign Out modal | Keep BMI/TDEE estimator, fiber/water goal persistence, change password, export/delete links to Privacy; **Medium**; Stitch: **Current** |
| 14 | **Water & Weight Tracking** | [WaterWeightScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/WaterWeightScreen.js) | `water_tracking_*` (2), `weight_tracking_*` (2), `water_weight_empty_*` | Stitch enhances Quick Add Water (`+100/+200/+250/+500 ml`), hydration ring/progress bar, weight delta pill & trend card | Keep all Stage 2.51 crash fixes (`normalizeWeightChartPoints`, date safety), edit/delete, duplicate weight guard; **Medium**; Stitch: **Current** |
| 15 | **Reports & Analytics** | [ReportsScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/ReportsScreen.js) | `reports_*` (5) | Stitch shows Daily/Weekly/Monthly segmented bar, macro split summary, meal-wise calories, data-grounded insights strip | Keep non-empty-day average math, weekly/monthly bar charts, water/weight trends (`Custom Date Range / Export` in Stitch partially beyond current backend); **Medium**; Stitch: **Current (`Custom Export` unbacked)** |
| 16 | **Settings & Notifications** | `SettingsScreen`, `NotificationSettingsScreen`, `NutritionPreferencesScreen`, `PrivacyDataScreen`, `AboutNutriScanScreen` | `settings_*` (3), `notifications_*` (2), `privacy_data_logout_about_nutriscan` | **Already aligned in Stage 2.52** (`SettingsRow`, `SettingsToggleRow`, `TimePickerModal`, `ConfirmActionModal`); minor token/icon polish only | Keep offline preference persistence & honest native-notification notice; **Low**; Stitch: **Current (Already Integrated)** |
| 17 | **History & Scan History** | [HistoryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryScreen.js), [HistoryRecordDetailScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryRecordDetailScreen.js) | **None in ZIP** (`0` HTML refs) | No Stitch screen exported for History; Stage 2.53 already uses clean `AppCard`, `FilterChip`, `StatusBadge`, `ConfirmActionModal` | Preserve all Stage 2.53 source/date/NOVA/sort filters & local TZ logic; only adopt updated shared tokens/header styling; **Low**; Stitch: **Missing** |
| 18 | **Loading, Empty, Error & Success States** | Inline + `UiPrimitives.js` (`ErrorBanner`, `SuccessBanner`, `EmptyStateCard`, `LoadingStateCard`) + `ConfirmActionModal` | `07_states_dialogs` + `*_states*` variants | Stitch adds consistent skeleton-like/loading cards, compact inline field error text, and modal dialog styling | Preserve every retry/offline/validation message; upgrade shared primitives once; **Low**; Stitch: **Current** |

---

## E. Outdated / Duplicated Assets & Missing Stitch References

### Outdated / Duplicate / Unusable Assets Flagged
1. **App Icon & Wordmark Mismatch:** Current `NutriScanLogo.js` uses `assets/icon.png` (old dark-green circular white leaf) and subtitle `"YOUR PERSONAL FOOD INTELLIGENCE"`. Stitch `01_brand_identity` & `designer_dab751.png/screen.png` specify the **official apple barcode logo** + `"Scan. Track. Eat Smarter."`. *(Note: Home/Auth/JS components can bundle `designer_dab751.png/screen.png` via `require()`, while Android launcher `assets/icon.png` & native splash only apply if an APK is rebuilt later.)*
2. **Expiring External CDN URLs & 3 Bloated Base64 HTMLs:** All `<img>` tags in Stitch HTML point to Googleusercontent temporary URLs (`lh3.googleusercontent.com/aida/...`), plus `3` HTML files (`barcode_product_details_complete`, `food_result_custom_quantity_unit_dropdown`, `food_result_invalid_quantity_state`) embed ~1.37 MB identical `data:image/png;base64` blobs. None should be hotlinked in RN; use local assets / Open Food Facts product URLs / food DB placeholders cleanly.
3. **Uninstalled Font/Icon Tooling:** Stitch HTML uses Tailwind + Google Fonts (`Red Hat Text`, `Instrument Sans`, `Fira Code`) and `Material Symbols Outlined` font + external URLs; current Expo APK does **not** contain `expo-font`, `@expo/vector-icons`, or `react-native-svg`.
4. **Referenced Missing Component Folder:** `nutriscan_design_system.md` references `@components/badge.html`, `button.html`, `card.html`, `input-field.html`, `loading.html`, `tabs.html` which are not present in the ZIP (their implementations live inline inside `03_buttons_inputs`..`07_states_dialogs`).
5. **Minor Palette / Label Mismatches in Current App:**
   - `NovaGuideScreen.js` & `productHelpers.js` should use consistent NOVA 2 amber `#B45309`/`#FEF3C7` and label `"Culinary Ingredients"` as specified in `05_nova_classification`.

### Missing / Non-Backed References
- **Missing Stitch Screens:** Dedicated `History` & `HistoryRecordDetail` screens (already implemented cleanly in Stage 2.53). Dedicated dark-mode HTML previews (tokens exist, HTML uses light classes only).
- **Non-Backed Stitch Features (Do Not Mock/Break Backend):** `forgot_password_screen` (no `/auth/forgot-password` backend endpoint), `reports_custom_date_range_export` file export sheet, and flash/flip toggles on scanners (check `CameraView` hardware props carefully first).

---

## F. Design Token Compatibility Report (`designSystem.js` vs Stitch)

| Token Group | Current `src/theme/designSystem.js` | Stitch `nutriscan_design_system.md` | Compatibility Impact |
|---|---|---|---|
| **Primary Green** | Light `#15804E` / Dark `#34D399` | Light `#008048` / Dark `#58BF80` | Very close emerald match; adopting `#008048` / `#58BF80` preserves WCAG AA contrast (`>= 4.5:1` on white) |
| **Hero Forest Card** | Light `#123828` (`#1D4D39`) / Dark `#0F2B1E` | `#003824` (`#285444` muted forest) | Almost identical deep forest; seamless upgrade |
| **Canvas / Surface** | Light `#F4F8F5` bg, `#FFFFFF` card, `#EAF2EC` muted | Light `#F0F8F4` bg, `#FCFCFC` card, `#E4F0E8` muted | Clean mint-tinted warmth upgrade; Dark bg shifts `#0D1712` -> `#0B1611` (`#11221B` card) |
| **Macros & Water** | Protein `#15804E`, Carbs `#2563EB`, Fat `#D97706`, Water `#0284C7` | Protein `#008048`, Carbs `#0060F0`, Fat `#E07000`, Fibre `#009080`, Water `#0080C0` (`#DCF0FC`) | Add missing `fiberColor: "#009080"` (`#14B8A6` dark) and `nova2Bg` / `nova3Bg` tokens cleanly without breaking existing keys |
| **Radii & Spacing** | `SPACING` (`4,8,12,16,22,28`), `RADII` (`8,12,18,22,999`) | `4px` base grid (`4,8,12,16,20,24,32`), `RADII` (`8,12,16,20,9999`) | Nearly 1:1; minor normalization (`18 -> 16`, `22 -> 20`) preserves visual rhythm |
| **Typography** | System fonts (`28,22,18,16,14,12,11`) | `Red Hat Text` / `Instrument Sans` / `Fira Code` + `tabular-nums` | Without `expo-font` in APK, keep RN system font weights + add `fontVariant: ["tabular-nums"]` on numeric tokens |

---

## G. Shared Component Integration Plan & Reusable UI Architecture

1. **Preserve Existing Component APIs:** Upgrade shared components in place without breaking existing prop signatures (`UiPrimitives.js`, `SettingsUi.js`, `NutriScanLogo.js`):
   - **Theme Tokens (`designSystem.js`):** Update palette tokens (light + dark), add `fiberColor`, NOVA 1–4 surface/text tokens, `surfaceContainerLow`, and `tabular-nums` style helpers.
   - **Official Logo (`NutriScanLogo.js`):** Support bundling `assets/nutriscan_official_logo.png` (verbatim copy of Stitch `designer_dab751.png/screen.png` when approved) inside a white container (`#FFFFFF`), preserving exact tagline `"Scan. Track. Eat Smarter."` while retaining existing `theme`, `size`, `showWordmark` props.
   - **Persistent Bottom Navigation Component (`BottomNavBar.js`):** Extract the inline bottom nav from `App.js` into a reusable 4-tab component (`Home`, `Scan`, `Daily Nutrition`, `Profile`) preserving the exact circular clock SVG path built with pure React Native views (or crisp clock glyph matching `<circle cx="12" cy="12" r="9" /> + clock hands`) and exact 4 labels—never `"Diary"`.
   - **Shared `UiPrimitives.js` Enhancements:** Upgrade `TopNavBar` (`44x44` min touch hit area, crisp surface border), `AppCard`, `PrimaryButton`, `SecondaryButton`, `StatusBadge`, `MacroProgressBar` (tabular numbers), `EmptyStateCard`, `LoadingStateCard`, and segmented `FilterChip` tabs.
   - **Reusable Nutrition Breakdown / Portion Card (`NutritionBreakdownCard.js` optional):** Share clean Calorie Forest Hero + 4 Macro Tiles (`P/C/F/Fibre`) + NOVA Badge card across `FoodDetailsScreen`, `FoodRecognitionScreen`, and `HistoryAndDiaryScreen` without altering calculation logic (`nutritionCalculator.js`).

---

## H. Proposed Phased Implementation Order (Wait for Approval)

1. **Group 1 — Design Tokens, Official Logo Lockup, Shared Primitives & Bottom Nav:** `designSystem.js`, `NutriScanLogo.js` (+ verbatim official logo PNG), `UiPrimitives.js`, `NovaGuideScreen.js` (NOVA 2 amber alignment), extracted `BottomNavBar.js`. *(Zero screen logic risk, immediate app-wide lift.)*
2. **Group 2 — Flagship Entry & Scanning Experience:** `Home` dashboard (`App.js`), Unified `Scanner` header/frame overlay (`App.js` Barcode + `FoodRecognitionScreen` AI + `InAppFoodCameraModal`), `FoodRecognitionScreen` results UI, and optional 1-time JS onboarding intro (`AsyncStorage`).
3. **Group 3 — Daily Nutrition, Search, Entry & Details:** `HistoryAndDiaryScreen.js`, `DashboardScreen.js`, `ManualFoodEntryScreen.js`, `FoodDetailsScreen.js`, and `App.js` `indian_search`.
4. **Group 4 — Tracking, Analytics, Profile & Final Polish:** `WaterWeightScreen.js`, `ReportsScreen.js`, `HealthProfileScreen.js`, `AuthScreen.js`, plus minor alignment pass on `HistoryScreen.js` / `SettingsScreen.js` to match final Group 1 tokens.

---

## I. Risk Assessment

- **Navigation & Routing Risk:** Changing routes or introducing `@react-navigation/native` would break deep back-links (`indianDetailOrigin`, `authReturnScreen`, `food_history_detail`). **Mitigation:** Keep `App.js` state-driven `screen` state 100% intact; only extract visual `BottomNavBar` / style components.
- **Functionality Regression Risk:** Complex flows (`scanLockRef`, `lookupInFlightRef`, Stage 2.53 Retry callbacks, `normalizeHistoryTimestamp` local timezone math, offline persistence, 8,773 food search, ONNX camera memory lifecycle) live inside `App.js` and screen callbacks. **Mitigation:** Do not refactor state/service logic during visual updates; run all existing 126 Node tests after each group.
- **Native APK / Asset Risk:** Using `react-native-svg`, `@expo/vector-icons`, `expo-font`, or remote `lh3.googleusercontent.com` image URLs would crash or fail in the existing Dev Client APK. **Mitigation:** Pure React Native views/primitives + bundled local PNGs only; zero native dependency additions; zero APK rebuilds.
- **Performance Risk:** Heavy nested shadows or unoptimized lists on Android. **Mitigation:** Rely on Stitch tonal contrast + `1px` borders with minimal elevation (`cardShadowStyle`), preserve `FlatList`/`ScrollView` optimizations and `FoodRecognitionScreen` image cleanup.

---

## J. Recommended Verification Plan Per Implementation Group

- **After Every Group (Groups 1–4):**
  1. Run focused regression tests for touched modules (`node --test tests\stage2_50...`, `stage2_51...`, `stage2_52...`, `stage2_53...`) + full baseline suite (`node --test tests\*.test.mjs` maintaining >= `126` passing, `0` failures).
  2. Run `node node_modules\expo\bin\cli export --platform android --output-dir <scratch> --dev` to confirm Metro bundles cleanly with zero broken imports/assets.
  3. Inspect rendered checks + light/dark contrast tokens, 4-tab Bottom Nav labels (`Home`, `Scan`, `Daily Nutrition`, `Profile`), official Apple logo integrity, and zero `"Diary"` regressions.
- **Before Final Acceptance:** Physical Android test checklist via Metro Dev Client reload across Home, AI Scan, Barcode Scan (+ Retry), Food Search, Manual Entry, Daily Nutrition, Water/Weight, Reports, History (+ Today & AI filter), Settings, and Dark Mode.

---

> **Phase 1 Complete — Awaiting User Approval.** No UI edits have been applied. Please confirm which implementation option/group order you approve to begin Stage 2.54 Phase 2.
