# NutriScan Stage 2.55 — AI Scan Nutrition Accuracy, Data Attribution & Persistence Corrections Report

**Date:** 2026-12-10
**Stage:** Stage 2.55 Targeted Correction Update (implementation complete; **pending physical Android verification**)
**Pre-Edit Backup Location:** `J:\Nutriscan\backups\stage2_55_ai_scan_corrections_pre_edit_20261210`
(All earlier Phase 1, Phase 2, Stage 2.54, and Stage 2.55 backups preserved untouched.)

---

## 1. Original Problems & Confirmed Root Causes

1. **AI Scan Source Attribution Lost (`Indian DB Entry` instead of `AI Scan`)**
   - *Root Cause:* `FoodRecognitionScreen.js` passed AI recognition metadata as the second argument of `onContinueToNutrition(match.food, meta)`, which `App.js` dropped (`onContinueToNutrition={(food) => ...}`). `FoodDetailsScreen.js` hardcoded `entry_source: "indian_db_manual"`, backend `DiaryCreateRequest.entry_source` disallowed `"ai_scan"`, and `scan_history.diary_entry_id` was left `NULL` instead of linking like barcode scans.
2. **Inconsistent Calculated Nutrition Verification Status**
   - *Root Cause:* `FoodDetailsScreen.js` appended `notes = "calculated_recipe_estimate (needs verification)"`, whereas `ManualFoodEntryScreen` (`buildSelectedFoodDiaryPayload`) omitted that marker in `notes`, causing Daily Nutrition (`HistoryAndDiaryScreen.js`) to display `"Unverified Database"` on manual Chole Bhature entries vs `"Calculated Estimate (Needs Review)"` on Food Details entries for the exact same `RECOG_EXT_CHOLE_BHATURE` record.
3. **Generic `300 g` Plate Fallback (`1,335 kcal`) & Rounding Drift on Serving Edits**
   - *Root Cause:* `HistoryAndDiaryScreen.commitEdit` called `rescaleDiaryEntryForServing(editingEntry, newQty, editUnit)` without resolving the source food record by `database_record_id`. `rescaleDiaryEntryForServing` passed `foodItem = null` to `inferGramEquivalent`, ignoring `RECOG_EXT_CHOLE_BHATURE.servingGrams` (`325.5 g`, `1,448.9 kcal`) and falling back to generic `UNIT_GRAM_MAP["plate"].defaultGrams = 300 g` (`445.1 * 3 = 1335.3 kcal`), while repeated edits multiplied already-rounded 1-decimal values.
4. **Chole Bhature Inherited `Breads & Rotis` Category**
   - *Root Cause:* `RECOG_EXT_CHOLE_BHATURE` in `indianFoodsRecognitionExtension.v1.js` / `.v1.json` carried `"category": "Breads & Rotis"` from Bhatura (`INDB_ASC143`).
5. **AI Confidence Not Persisted**
   - *Root Cause:* `analyzeFoodLogits` computed `confidencePct`, which was displayed transiently in `FoodRecognitionScreen.js` and volatile diagnostics, while `App.js:handleRecordAiFoodScan`, `ScanHistoryCreateRequest`, and `scan_history` lacked a `confidence_pct` field.

---

## 2. Files Created or Modified

### Frontend (`NutriScanApp`)
- `NutriScanApp/src/data/indianFoodsRecognitionExtension.v1.json` & `.v1.js` — Updated only `RECOG_EXT_CHOLE_BHATURE.category` from `"Breads & Rotis"` to `"Snacks & Street Food"` (preserving `INDB_ASC143` Bhatura and all nutrient values untouched).
- `NutriScanApp/src/services/indianFoodService.js` — Added `findOfflineIndianFoodById(recordId)` index lookup across all 8,773 unified offline records (Core + PackSense + Recognition Extension + Calculated Recipes).
- `NutriScanApp/src/services/nutritionTrackingStore.v1.js` — Added `linkLocalScanToDiaryRecord(scanRef, diaryEntryId, userId, storage)` for offline-first AI scan-to-diary linking.
- `NutriScanApp/src/services/userApi.js` — Added `linkScanHistoryDiary(token, { scan_id, client_request_id, diary_entry_id })` targeting `POST /history/link-diary`.
- `NutriScanApp/src/utils/nutritionCalculator.js` — Updated `buildSelectedFoodDiaryPayload` (`entrySource` support + automatic preservation of `"calculated_recipe_estimate (needs verification)"` notes marker), exported `isCalculatedEstimateFood` and `resolveDiaryNutritionStatusInfo`, and updated `rescaleDiaryEntryForServing(entry, newQty, newUnit, resolvedFoodItem)` to scale directly from the resolved DB record when available without rounding drift.
- `NutriScanApp/src/utils/historyHelpers.js` — Exported `optConfidencePct` and `formatScanConfidenceLabel` (`0.0%–100.0%` or `"Not available"`), and attached `confidencePct` to scan records in `buildUnifiedHistoryItems`.
- `NutriScanApp/src/screens/FoodRecognitionScreen.js` — Captured deterministic `scanClientRequestId` and `topPrediction.confidencePct`, passing both through `onRecordAiScan` and `onContinueToNutrition`.
- `NutriScanApp/src/screens/FoodDetailsScreen.js` — Accepted `aiRecognitionMeta`, persisted `entry_source: "ai_scan"` cleanly when originating from AI Food Scan, added `pendingReqIdRef` duplicate-save protection, and surfaced a distinct `AI Scan` badge separately from nutrition verification status.
- `NutriScanApp/src/screens/ManualFoodEntryScreen.js` — Displayed consistent `"Calculated Estimate (Needs Review)"` warning notice when selecting calculated composite records.
- `NutriScanApp/src/screens/HistoryAndDiaryScreen.js` — Updated `sourceMeta` to distinguish `AI Scan`, `Barcode Scan`, and `Manual Entry` separately from `resolveDiaryNutritionStatusInfo` status (`Verified Database`, `Open Food Facts`, `Calculated Estimate (Needs Review)`, `Unverified Database`, `User-Entered`), resolved `database_record_id` in `commitEdit` before rescaling servings, and displayed AI scan confidence (or `"Not available"`) in Scan History.
- `NutriScanApp/src/screens/HistoryScreen.js` & `NutriScanApp/src/screens/HistoryRecordDetailScreen.js` — Displayed `AI Confidence` (`XX.X%` for new scans, `"Not available"` for pre-migration scans).
- `NutriScanApp/App.js` — Retained `selectedAiScanMeta` for AI-scanned detail navigation, cleared it on Search/History opens, persisted `confidence_pct` on `scan_history`, linked AI `scan_history.diary_entry_id` locally and via `POST /history/link-diary` (with idempotent `addScanHistoryItem` fallback when scanned offline), and resolved DB plate weights when quick-adding Indian DB favorites.
- `NutriScanApp/tests/stage2_55_ai_scan_nutrition_corrections.test.mjs` — Added 6 focused automated test suites.

### Backend (`ai_model`)
- `ai_model/user_db.py` — Added backward-compatible migration **`v4_stage2_55_ai_scan_confidence_and_diary_link`**: adds nullable `confidence_pct REAL CHECK (confidence_pct IS NULL OR (confidence_pct >= 0 AND confidence_pct <= 100))` to `scan_history` via `ALTER TABLE` (and fresh `MIGRATION_V1_SQL`), plus indexes `idx_diary_user_source` and `idx_history_user_diary_link`. Preserves all historical scan and diary rows without fabricating confidence values.
- `ai_model/tracker_db.py` — Persisted `confidence_pct` in `create_scan_history_record`, attached `diary_entry_id` idempotently on retries with matching `client_request_id`, added `link_scan_history_to_diary`, and preserved `ai_scan` during non-rename diary edits (marking `"user_corrected"` only if `food_name` is edited).
- `ai_model/auth_and_tracker_routes.py` — Extended `DiaryCreateRequest.entry_source` `Literal` to accept `"ai_scan"`, added optional `confidence_pct` (`0..100`) to `ScanHistoryCreateRequest`, and added `POST /history/link-diary`.
- `ai_model/test_stage2_55_ai_scan_corrections.py` — Added 3 focused integration & migration tests (fresh DB, pre-v4 DB upgrade preserving rows with `NULL` confidence, API validation, scan-diary linking, cross-user isolation, and NOVA preservation).
- `ai_model/test_phase11_security_reliability.py` — Updated exact migration version assertion to expect `[v1, v2, v3, v4]`.

---

## 3. Feature Summary & Decisions

- **Database Migration & APK Rebuild:** Yes, backward-compatible SQLite schema migration `v4_stage2_55_ai_scan_confidence_and_diary_link` runs automatically in `init_user_db()` on backend startup without deleting historical data. **No APK rebuild is required** because all mobile changes are pure JS/JSON assets inside the Metro JS bundle (no native packages, permissions, or native Android config changed).
- **AI Source Attribution & Separation:** Diary `entry_source` (`"ai_scan"`, `"barcode_scan"`, `"indian_db_manual"`, `"custom_manual"`, `"user_corrected"`) now strictly tracks **how** a meal entered the app (`AI Scan`, `Barcode Scan`, `Manual Entry`), separately from `nutrition_source_type` / `notes` (`Verified Database`, `Open Food Facts`, `Calculated Estimate (Needs Review)`, `Unverified Database`, `User-Entered`). Both offline stores and FastAPI link `scan_history.diary_entry_id` idempotently via `client_request_id`.
- **Serving-Size Calculations (`RECOG_EXT_CHOLE_BHATURE`):** Editing or re-saving servings resolves `RECOG_EXT_CHOLE_BHATURE` by `database_record_id`: `75 g` computes `333.8 kcal` (~`334 kcal`) and `1 plate` computes `325.5 g` -> `1,448.9 kcal` (~`1,449 kcal`). Repeated serving changes recalculate from exact database values with zero cumulative rounding error, while custom foods without a DB record continue using generic serving defaults.
- **Category Decision:** Inspection confirmed **14** existing categories (`Packaged Foods & Snacks`, `Chutneys, Pickles & Condiments`, `Sweets & Desserts`, `Snacks & Street Food`, `Beverages`, `Breads & Rotis`, `Breakfast & Tiffin`, `Eggs, Meat & Seafood`, `Other Foods`, `Salads & Raita`, `Rice & Biryani`, `Dal & Lentils`, `Curries & Sabzi`, `Soups`); `"Composite Meals"` does **not** exist in the taxonomy. Following the constraint not to invent an unsupported category system, `RECOG_EXT_CHOLE_BHATURE` was moved from `"Breads & Rotis"` to the existing `"Snacks & Street Food"` category already shared with composite plate/street dishes (`Pav Bhaji`, `Vada Pav`, `Pani Puri`), leaving `INDB_ASC143` Bhatura unchanged in `"Breads & Rotis"`.
- **Confidence Persistence:** New AI scans persist `confidence_pct` (`0–100`, 1 decimal place) on `scan_history` and surface it on `FoodDetailsScreen`, Scan History cards, and `HistoryRecordDetailScreen`. Pre-v4 historical scans keep `confidence_pct = NULL` and display `"Not available"`.

---

## 4. Verification Results

- **Syntax Checks:** Passed (`node --check` across modified `.js` services/helpers/data modules and `python -m py_compile` across all modified `.py` backend & test modules).
- **Focused Frontend Tests (`node --test tests/stage2_55_ai_scan_nutrition_corrections.test.mjs`):** **6 / 6 passed** (`0` failed, `0` skipped).
- **Full Frontend Test Suite (`node --test tests/*.test.mjs`):** **188 / 188 passed** (`0` failed, `0` skipped).
- **Focused Backend Tests (`test_stage2_55_ai_scan_corrections.py`):** **3 / 3 passed** in `1.169s`.
- **Backend Regression Suite (`test_stage2_55_ai_scan_corrections.py`, `test_phase2_indian_db.py`, `test_phase4_backend_api.py`, `test_phase9_10_backend_api.py`, `test_phase11_security_reliability.py`, `test_phase12_security.py`):** **25 / 25 passed** in `15.239s` (`OK`). *(Note: interactive CLI script `test_nova_model.py` was not included in headless unittest runner; `/predict` NOVA inference is verified inside automated API suites.)*
- **Android Metro Bundle Export (`npx.cmd expo export --platform android --clear`):** **Succeeded (`exit 0`)** — `723 modules` bundled in `24,264 ms` (`index-6f6598fa9b8fbf1e1243f899e8f1f149.hbc`, `4.6 MB`), temporary export directory removed cleanly.

---

## 5. Known Limitations & Remaining Notes

1. **Old Historical Database Rows:** Existing `food_diary_entries` rows `38` and `39` and `scan_history` row `51` were preserved intentionally untouched:
   - Scan `51` continues to show confidence `Not available` (`confidence_pct = NULL`).
   - Existing row `39` in Dinner will retain `1,335 kcal` (`indian_db_manual`) until re-edited (`1 plate` in Edit will now recalculate to `325.5 g` / `1,449 kcal`) or re-logged from a new AI scan.
2. **Backend Process Restart Required Before Android Retest:** Port `8000` was observed running from before these backend Python edits (`PID 12012`), so the FastAPI backend must be restarted once to apply migration `v4_stage2_55_ai_scan_confidence_and_diary_link` and enable `ai_scan`, `confidence_pct`, and `POST /history/link-diary`.
3. **Physical Android Verification Pending:** Automated tests pass, but physical device verification has **not** yet been run.

---

## 6. Exact Physical Android Retest Checklist

1. **Restart Backend & Reload App:**
   - Restart the FastAPI server (`http://10.199.171.198:8000`) and verify `/health` responds `200 OK` (this triggers `v4` migration automatically on `nutriscan_users_v1.db`).
   - Reload Metro / NutriScan Android app.
2. **AI Scan + Confidence + Source Attribution:**
   - Open **Food Scan** (`AI Food Scan`) and capture or select a clear **Chole Bhature** photo.
   - Verify prediction shows **Chole Bhature** with confidence `%` and note that value.
   - Tap **Continue to Nutrition**: verify the hero card shows the `🤖 AI Scan • XX.X%` badge separately from `Calculated Recipe Estimate (Needs Verification)` and category shows `Snacks & Street Food`.
   - Select `1 plate` (verify `325.5 g` and `~1,449 kcal`), choose `Dinner`, and tap **Add to Daily Nutrition** (tap rapidly/twice to verify no duplicate entry).
3. **Daily Nutrition Separation & Serving Edit:**
   - Open **Daily Nutrition**: verify the new Dinner entry shows badge **`AI Scan`** and nutrition status **`Calculated Estimate (Needs Review)`** + **`Snacks & Street Food`** (`~1,449 kcal`).
   - Tap **Edit** on that entry, change quantity to `75 g` -> Save (`~334 kcal`), then Edit back to `1 plate` -> Save: verify it returns to `~1,449 kcal` (`325.5 g`) cleanly without `1,335 kcal` drift, and keeps its **`AI Scan`** badge.
4. **History & Legacy Confidence Honest Fallback:**
   - Open **History** -> **Scan History** / **Full History**:
     - Verify the **new** Chole Bhature AI scan shows the saved numeric confidence (`XX.X%`) and shows `"Scan + Logged"` (`linked` to diary entry).
     - Verify the **older** Chole Bhature scan (`row 51`) still exists unchanged and displays **`Not available`** for confidence.
   - Open **Daily Nutrition** via **Manual Food Entry**, search `Chole Bhature`, select `RECOG_EXT_CHOLE_BHATURE` (`75 g` in Lunch): verify it logs **`334 kcal`** with **`Manual Entry`** badge and **`Calculated Estimate (Needs Review)`** nutrition status, while `Bhatura` (`INDB_ASC143`) still shows `Breads & Rotis`.
5. **Regression Sanity Check:**
   - Verify **Barcode Scan** still logs as `Barcode Scan` with NOVA classification intact.
   - Verify adding a meal offline syncs cleanly without duplicates once connected to `http://10.199.171.198:8000`.
