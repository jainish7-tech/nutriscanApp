# NutriScan — Stage 2.53 Report: History & Scan History

## 1. Initial Architecture Findings

Inspection before implementation revealed the following architecture across `J:\Nutriscan\NutriScanApp` and `J:\Nutriscan\ai_model`:
- **Two Separate Record Concepts:**
  - **`scanHistory` (`scan_history` SQLite table in `tracker_db.py`):** Stores `scan_type` (`"barcode"`, `"indian_lookup"`, `"image_recognition_preview"`), `scanned_food_name`, `brand`, `barcode`, `predicted_label`, `confirmed_food_name`, `confirmation_status` (`"confirmed"`, `"preview_only"`, `"corrected"`), `nova_group`, nutrition snapshot (`calories_kcal`, `protein_g`, `carbs_g`, `fat_g`, `fiber_g`), `quantity_value`, `quantity_unit`, `diary_entry_id`, and `scanned_at`. Note: `/history` backend API supports `GET`, `POST`, and `DELETE`, with no `PUT` edit route.
  - **`diaryEntries` (`food_diary_entries` SQLite table in `tracker_db.py`):** Stores actual logged meals with `entry_source` (`"barcode_scan"`, `"indian_db_manual"`, `"custom_manual"`, `"user_corrected"`), `consumed_date` (`YYYY-MM-DD`), `consumed_time` (`HH:MM`), full nutrition, serving quantity/unit, and notes.
- **Identified Gaps Prior to Stage 2.53:**
  1. `nutritionTrackingStore.v1.js` did not persist `scanHistory` locally (`App.js` cleared `scanHistory` to `[]` whenever signed out/offline).
  2. Barcode lookups only created a `scan_history` record when explicitly logged to Diary while signed in; preview scans were lost.
  3. On-device AI food recognition (`FoodRecognitionScreen.js`) did not record `image_recognition_preview` scan events into `scanHistory`.
  4. `HistoryAndDiaryScreen.js`'s `Scans` tab lacked NOVA filtering, source filtering (`AI Scan`, `Barcode Scan`, `Manual Entry`), newest/oldest sorting, date ranges, record detail inspection, and offline confirmation-guarded scan deletion.

---

## 2. Backup Locations

- **Stage 2.53 Pre-Edit Backup:** [`J:\Nutriscan\backups\stage2_53_pre_edit_20261208`](file:///J:/Nutriscan/backups/stage2_53_pre_edit_20261208)
  - Contains untouched copies of `App.js`, `src/services/nutritionTrackingStore.v1.js`, `src/screens/FoodRecognitionScreen.js`, `src/screens/HistoryAndDiaryScreen.js`, and `src/screens/SettingsScreen.js`.
- All existing Phase 1, Phase 2, and Stage 2.52 backups in `J:\Nutriscan\backups` remain completely untouched.

---

## 3. Files Created & Modified

### Created
- **[historyHelpers.js](file:///J:/Nutriscan/NutriScanApp/src/utils/historyHelpers.js):** Pure normalization (`buildUnifiedHistoryItems`), source/NOVA/timestamp resolution (`normalizeHistoryTimestamp`, `resolveHistorySourceMeta`), deduplicated server/local scan merging (`mergeScanHistoryLists`), combined search/date/source/NOVA/sort filtering (`filterAndSortHistoryItems`), and date-section grouping (`groupHistoryItemsByDate`). Rejects ephemeral cache image URIs and never invents missing dates, nutrients, or NOVA groups.
- **[HistoryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryScreen.js):** Dedicated **History** screen with search bar, source filter chips (`All`, `AI Scan`, `Barcode Scan`, `Manual Entry`), date range chips (`All Dates`, `Today`, `Last 7 Days`, `Last 30 Days`, `Custom` start/end `YYYY-MM-DD`), NOVA filter chips (`All NOVA`, `NOVA 1`..`NOVA 4`), sort order (`Newest First`, `Oldest First`), `Reset Filters`, date-grouped cards with thumbnails/source placeholders, NOVA badges via `getNovaClassificationInfo`, loading/error/offline/empty states, and confirmation-guarded deletion (`ConfirmActionModal`).
- **[HistoryRecordDetailScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryRecordDetailScreen.js):** Read-only historical detail view displaying saved food name, brand/category, barcode, AI prediction tag, source badge, scan vs logged status, recorded timestamp, stored serving quantity/unit, human-readable NOVA classification, original saved nutrition snapshot (never recalculated), notes, and confirmed delete action.
- **[stage2_53_history_scan_history.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_53_history_scan_history.test.mjs):** 5 test blocks covering all 19 Stage 2.53 verification scenarios.

### Modified
- **[nutritionTrackingStore.v1.js](file:///J:/Nutriscan/NutriScanApp/src/services/nutritionTrackingStore.v1.js):** Extended user-scoped snapshots with `scanHistory`, `addLocalScanHistoryRecord` (idempotent by `client_request_id`), `deleteLocalScanHistoryRecord` (deletes only the selected scan without touching `diaryEntries`), plus `updateLocalCustomFoodRecord` and `deleteLocalCustomFoodRecord`.
- **[FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js):** Added optional non-blocking `onRecordAiScan` callback in `processAsset` to persist AI recognition events as `image_recognition_preview` scans without altering today's Daily Nutrition diary totals.
- **[HistoryAndDiaryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryAndDiaryScreen.js):** Added `"Open Searchable History & Filters ->"` shortcut button inside the `Scans` tab via `onOpenFullHistory`.
- **[SettingsScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/SettingsScreen.js):** Added `"History & Scan History"` row under Privacy & About via `onOpenHistory`.
- **[App.js](file:///J:/Nutriscan/NutriScanApp/App.js):** Added offline-first `scanHistory` snapshot persistence and server/local merge (`mergeScanHistoryLists`), automatic `recordScanEventLocallyAndSync` on barcode product lookups & AI recognition scans (distinct from `diaryEntries`), offline-capable `handleDeleteScanItem`, Home `"History ->"` quick link, Settings History row wiring, and routes `"food_history"` and `"food_history_detail"` while preserving the 4-item bottom nav (`Home`, `Scan`, `Daily Nutrition`, `Profile`).

---

## 4. History Storage & Data Flow

1. **AI Dish Scan (`FoodRecognitionScreen` → `handleRecordAiFoodScan`):** Saves `scan_type: "image_recognition_preview"` with `client_request_id` into `nutriscan.tracking_store.v1.<userId|local>` (`scanHistory`) and syncs to `POST /history` when signed in & online. Attached 100g nutrition is stored only when prediction confidence is confirmed and resolved; `diaryEntries` is untouched.
2. **Barcode Scan (`lookupBarcode`):** Saves `scan_type: "barcode"` (`confirmation_status: "preview_only"`, `diary_entry_id: null`, product image URL, `nova_group`, and 100g/100ml baseline nutrition) into `scanHistory` locally & syncs when online. Logging the product later creates a separate `diaryEntries` item (`entry_source: "barcode_scan"`).
3. **Manual Entry / Custom Food (`ManualFoodEntryScreen` / `FoodDetailsScreen`):** Saved directly into `diaryEntries` (`entry_source: "indian_db_manual"` or `"custom_manual"`).
4. **Unified Read & Display (`HistoryScreen` → `HistoryRecordDetailScreen`):** `buildUnifiedHistoryItems(scanHistory, diaryEntries, foodImageMap)` reads both arrays into uniform items badged clearly as **Scan Only** / **Scan + Logged** vs **Logged**, preserving separate user isolation per `userId` (`local` when guest).

---

## 5. Features Implemented vs Intentionally Not Implemented

- **Implemented:** Unified History & Scan History screen (`History`), Food/Brand/Barcode search, Date filters (`All`, `Today`, `7d`, `30d`, `Custom`), Source filter (`All`, `AI Scan`, `Barcode Scan`, `Manual Entry`), NOVA 1–4 filter (strictly excluding missing classifications unless `All`), Newest/Oldest sorting, Reset Filters, Date grouping, Read-only Historical Record Details, Offline user-scoped storage & merge, Confirmation-guarded deletion keeping `scanHistory` independent of `diaryEntries`, Auto-recording of AI & Barcode scans without changing today's Daily Nutrition totals.
- **Intentionally Not Implemented:**
  - **Editing historical scan records (`scan_history`):** The backend SQLite `scan_history` table and `/history` REST routes (`auth_and_tracker_routes.py`) only expose `GET`, `POST`, and `DELETE` (no `PUT /history/{id}`), and scan records represent point-in-time recognition/barcode events. Rather than inventing client-only mutations that would desynchronize on sync, historical scan editing is intentionally omitted and noted clearly in the detail screen UI.
  - **Retroactive database recalculation of historical records:** Historical records display their stored `calories_kcal`, nutrients, and serving quantities as saved; changing nutrition lookup databases or today's entries never mutates historical snapshots.

---

## 6. Verification Results

- **Stage 2.53 Targeted Suite (`node --test tests\stage2_53_history_scan_history.test.mjs`):**
  - **Result:** `5` passed, `0` failed, `0` skipped (`duration_ms: 286.0506`).
- **Full Automated Test Suite (`node --test tests\*.test.mjs`):**
  - **Result:** `122` passed, `0` failed, `0` skipped (`duration_ms: 19135.6903`).
  - *(Note: Node emits standard `[MODULE_TYPELESS_PACKAGE_JSON]` ESM reparsing warnings; React Native runtime storage & network calls run against deterministic Node mocks.)*
- **Android Expo Metro Bundle Export (`node node_modules\expo\bin\cli export --platform android --output-dir <scratch>\metro_check_stage2_53 --dev`):**
  - **Result:** Exited with code `0`; `Android Bundled 4988ms index.js (838 modules)` with zero errors.

---

## 7. Known Limitations

1. **Historical Image Thumbnails:** External HTTP product URLs from Open Food Facts (`barcode` scans) require network connectivity to render thumbnails. Local temporary camera/picker cache files from `FoodRecognitionScreen` (`ImagePicker`/`ImageManipulator` cache) are cleaned up on unmount to protect Android memory and are intentionally excluded from `scanHistory` thumbnails so History never displays broken file paths; persistent custom thumbnails saved in `foodImageMap` render locally.
2. **Offline-to-Online Unsynced Scan Deletions:** Deleting a scan locally while completely offline removes it from the device's AsyncStorage immediately; if the record previously synced to SQLite on the server, full bidirectional delete-tombstone replay is not queued in this JS-only stage without backend changes.

---

## 8. Physical Android Testing Checklist (User Action Required)

Reload via Metro on your physical Android Development Client APK (no APK rebuild needed) and test:

1. **Open History:** Tap **History →** on Home (or **Daily Nutrition → Scans → Open Searchable History & Filters →** or **Settings → History & Scan History**); verify previously saved logs and scan records appear grouped by date (newest first).
2. **Search & Combined Filters:** Search by food name, filter by **Source** (`All`, `AI Scan`, `Barcode Scan`, `Manual Entry`), **Date** (`Today`, `Last 7 Days`, `Last 30 Days`, `Custom`), and **NOVA** (`NOVA 1`..`NOVA 4`), toggle **Newest First / Oldest First**, and tap **Reset Filters**.
3. **Verify NOVA Filtering Safety:** Filter by **NOVA 4** (or any NOVA 1–4) and confirm records with unavailable NOVA classifications are excluded.
4. **Open Historical Record Details:** Tap an older scan and an older diary entry; verify saved food name, source badge, date/time, serving size, NOVA classification, and stored nutrients match the original record and that **Today's Nutrition** on Home does NOT change after viewing history.
5. **Confirm Deletion:** Tap **Delete** on a scan-history record → verify confirmation modal opens (`Delete Scan Record?`), confirm deletion removes only that scan record immediately without deleting any separate Daily Nutrition diary entry.
6. **Test Offline Access & Empty State:** Enable Airplane Mode / disconnect server -> close & reopen app -> confirm saved device history still loads cleanly (and test switching filters to confirm empty-match state / Reset button).
7. **Core Regression Flows:** Perform one fresh **AI Food Scan**, one **Barcode Scan**, and one **Manual Food Entry**; verify each appears cleanly under **History** with its correct source tag and only logged entries update today's Daily Nutrition totals.

---

## 9. Stage 2.53 Bugfix Addendum — AI Scan Source Filter & Barcode Scanner Retry

Physical Android testing of Stage 2.53 surfaced two targeted bugs. A dedicated pre-edit backup was created prior to any bugfix changes:
- **Stage 2.53 Bugfix Pre-Edit Backup:** [`J:\Nutriscan\backups\stage2_53_bugfix_pre_edit_20261208`](file:///J:/Nutriscan/backups/stage2_53_bugfix_pre_edit_20261208)

### Root Causes Identified
1. **Bug 1 — AI Scan Records Displayed as Manual Entry / Missing Under `AI Scan` Filter:**
   - **Unsafe fallback in `resolveHistorySourceMeta()` ([historyHelpers.js](file:///J:/Nutriscan/NutriScanApp/src/utils/historyHelpers.js)):** Any `scan` or `diary` record whose `scan_type` / `entry_source` was missing, trimmed/cased unexpectedly, or unrecognized fell through directly to `{ sourceType: "manual_entry", sourceLabel: "Manual Entry" }`. Meanwhile, [HistoryAndDiaryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryAndDiaryScreen.js) called `s.scan_type.toUpperCase()` unsafely without null guarding.
   - **Cold-restart `client_request_id` collision in `handleRecordAiFoodScan` ([App.js](file:///J:/Nutriscan/NutriScanApp/App.js)):** `nextFoodScanId()` resets to `1` on each app cold launch, generating duplicate `ai-scan-1-<classKey>` IDs across sessions so `addLocalScanHistoryRecord()` skipped new AI scans as idempotent duplicates, leaving only subsequent Manual Entry diary logs visible in History.
2. **Bug 2 — Barcode Scanner Retry Button Did Not Re-enable Scanning / Had Incomplete Recovery:**
   - **Product-not-found `Retry` loop (`handleRetryProductFromAnalysis` in [App.js](file:///J:/Nutriscan/NutriScanApp/App.js)):** Tapping **Retry** on the `FoodDetailsScreen` `"Product not found"` banner jumped back to `"scanner"` and immediately called `lookupBarcode(selectedProduct.barcode)` again without clearing `selectedProduct`, resetting `scanned` / `scanLockRef`, checking camera permissions, or remounting `<CameraView />`, causing an immediate loop back to `"Product not found"` while keeping `onBarcodeScanned` disabled (`scanned === true`).
   - **Missing Camera Error Retry & Duplicate-Lookup Guard:** The `Camera Unavailable` overlay only offered **Back to Home** (no **Retry** button and no `key` remount on `<CameraView />`), and rapid taps during barcode retry lacked a synchronous `lookupInFlightRef` guard.

### Fixes Applied
- **[historyHelpers.js](file:///J:/Nutriscan/NutriScanApp/src/utils/historyHelpers.js):**
  - Normalized `resolveHistorySourceMeta(recordKind, rawSourceType, record)` (`trim().toLowerCase()`), mapping `image_recognition_preview` / `ai_scan` strictly to `AI Scan`, `barcode` / `barcode_scan` strictly to `Barcode Scan`, and explicit manual sources (`indian_db_manual`, `custom_manual`, `user_corrected`, `indian_lookup`, `manual_entry`, `manual`) to `Manual Entry`.
  - Added verified indicator recovery only when `scan_type` is empty/missing on a `scan` record (`!barcode && (predicted_label || ai-scan- prefix)` → `AI Scan`; `barcode && !predicted_label` → `Barcode Scan`).
  - Mapped unrecognized or missing metadata with no verified indicators safely to `{ sourceType: "unknown", sourceLabel: "Unknown Source", icon: "❔" }` so unknown items never falsely appear as `Manual Entry`.
- **[HistoryAndDiaryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryAndDiaryScreen.js):** Used `resolveHistorySourceMeta("scan", s.scan_type, s).sourceLabel.toUpperCase()` in the `Scans` tab for crash-safe, consistent labels.
- **[scannerRetryHelpers.js](file:///J:/Nutriscan/NutriScanApp/src/utils/scannerRetryHelpers.js) (New):** Added pure testable helpers `buildResetScannerState()`, `canAttemptBarcodeRetry()`, and `resolveCameraRetryOutcome()`.
- **[App.js](file:///J:/Nutriscan/NutriScanApp/App.js):**
  - Updated `handleRecordAiFoodScan` and `lookupBarcode` `client_request_id` values with `Date.now()` session timestamps (`ai-scan-${Date.now()}-${scanId}-${top.classKey}` and `scan-lookup-...-${scanEpoch}-${scanSequenceRef.current}`) to prevent cold-restart scan collisions.
  - Added `scannerSessionKey` remount key on `<CameraView key={\`barcode-cam-\${scannerSessionKey}\`} />` and `lookupInFlightRef` duplicate-lookup guard.
  - Updated `handleRetryLookup`, added `handleRetryScanCamera` (used by a new **Retry** primary button on `Camera Unavailable` and by `Scan Another Barcode`), and updated `handleRetryProductFromAnalysis` so **Retry** verifies camera permissions cleanly, resets `scanned` / `scanLockRef` / `lookupError` / `cameraError` / `selectedProduct`, remounts `<CameraView />`, stays on `"scanner"`, and re-enables barcode detection immediately.

### Bugfix Verification Results
- **Updated Tests (`tests\stage2_53_history_scan_history.test.mjs`):**
  - Added tests for AI scan source mapping (`image_recognition_preview`, uppercase/whitespace normalization), source filter (`ai_scan` vs `barcode_scan` vs `manual_entry`), unknown metadata safety (`unknown` / `Unknown Source`), verified scan-indicator fallback, cross-session unique `client_request_id` format, scanner state reset (`buildResetScannerState`), duplicate lookup guard (`canAttemptBarcodeRetry`), camera permission preservation & error surfacing (`resolveCameraRetryOutcome`), and `App.js` retry/remount wiring.
- **Targeted Stage 2.53 Run (`node --test tests\stage2_53_history_scan_history.test.mjs`):**
  - `7` passed, `0` failed, `0` skipped (`duration_ms: 280.0417`).
- **Full Automated Test Suite (`node --test tests\*.test.mjs`):**
  - `124` passed, `0` failed, `0` skipped (`duration_ms: 18054.0033`).
- **Android Expo Metro Bundle Export (`node node_modules\expo\bin\cli export --platform android --output-dir <scratch>\metro_check_stage2_53_bugfix --dev`):**
  - Exited with code `0`; `Android Bundled 3061ms index.js (839 modules)`.

### Physical Android Retest Checklist (User Action Required)
Please reload via Metro on your physical Android device and retest both bugfix flows:
1. **AI Scan History & Filter:** Perform a fresh **AI Food Scan** (gallery or camera) without logging to Diary (and optionally log one separately), then open **History → Source → AI Scan** and confirm the AI scan record appears with the **AI Scan** badge and is NOT classified as **Manual Entry**.
2. **Barcode Scanner Retry:** Scan an unindexed barcode (`Product not found`) and tap **Retry** → confirm it returns cleanly to the active barcode camera scanner ready for another scan; also test **Retry Lookup** / **Scan Another Barcode** on a lookup error (e.g., offline) and **Retry** on **Camera Unavailable** (if camera permission is toggled) to verify clean recovery and active scanning.

---

## 10. Stage 2.53 Critical History Filter & Today's Data Fix

Physical Android testing at `03:25–03:31 AM IST` (`Asia/Kolkata`, `UTC+05:30`) reported that AI Food Scan records still appeared under `Manual Entry` / were missing in `AI Scan` filter, and **Today** history omitted records created today across sources.

- **New Timestamped Pre-Edit Backup:** [`J:\Nutriscan\backups\stage2_53_filter_today_pre_edit_20261208_0335`](file:///J:/Nutriscan/backups/stage2_53_filter_today_pre_edit_20261208_0335) (9 files; all earlier backups preserved untouched).

### Confirmed Root Causes (Verified Against SQLite & Source Trace)
1. **UTC Date Prefix Bug in `normalizeHistoryTimestamp()` ([historyHelpers.js](file:///J:/Nutriscan/NutriScanApp/src/utils/historyHelpers.js)):**
   - Local storage (`new Date().toISOString()`) and backend SQLite `utc_now_iso()` (`2026-12-07T21:57:20.000928+00:00`) persist `scanned_at` and diary `created_at` in **UTC**, whereas local dates in India (`03:27 IST`) are **`2026-12-08`** (`UTC+05:30`).
   - Previously `normalizeHistoryTimestamp()` sliced `scannedAt.slice(0, 10)` **before** timezone conversion and **before** checking diary `consumedDate`. As a result:
     - Every AI scan and barcode scan created between `00:00` and `05:30 IST` received `dateKey = "2026-12-07"` (**Yesterday**) and disappeared from **Today (`2026-12-08`)** — leaving Today + `AI Scan` filter empty.
     - Even synced diary entries with `consumed_date = "2026-12-08"` had their `dateKey` overwritten by UTC `created_at` (`"2026-12-07"`).
     - `normalizeHistoryTimestamp()` also did not parse numeric Unix timestamps (seconds or ms), and [HistoryAndDiaryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryAndDiaryScreen.js) filtered scans via raw `.startsWith(dateFilter)`.
2. **AI Scan Persistence, Sync & Classification Gaps:**
   - Logging an AI-recognized dish via `FoodDetailsScreen` (`indian_detail`) writes `entry_source: "indian_db_manual"` into `food_diary_entries` alongside the separate `scan_history` AI scan (`scan_type: "image_recognition_preview"`). Because `scan_history` AI scans were pushed into Yesterday (`2026-12-07`) by the UTC bug while initial local `diaryEntries` carried `consumed_date = "2026-12-08"`, users saw their AI-scanned dish only as **Manual Entry** in Today.
   - In `handleRecordAiFoodScan()` ([App.js](file:///J:/Nutriscan/NutriScanApp/App.js)), when `isConfirmed` was true without a resolved `nutritionFood`, sending `confirmation_status: "confirmed"` with blank `confirmed_food_name: ""` hit backend `HTTP 400` in `POST /history` (`auth_and_tracker_routes.py:634`).
   - In `refreshTrackerData()`, server `diaryRes?.entries` overwrote `localSnap.diaryEntries`, risking loss of unsynced offline diary records (`id < 0`), and initial startup AsyncStorage hydration ran with `trackerLoading = false` before data arrived.

### Fixes Implemented
- **[historyHelpers.js](file:///J:/Nutriscan/NutriScanApp/src/utils/historyHelpers.js):**
  - Rewrote `normalizeHistoryTimestamp({ consumedDate, consumedTime, scannedAt, tzOffsetMinutes })` with explicit local-calendar normalization:
    - Authoritative `consumedDate` / `consumedTime` always preserve the diary entry's logged local date/time (`2026-12-08` is never overwritten by UTC `created_at`).
    - ISO timestamps with timezone offsets (`Z`, `+00:00`, `+05:30`), `Date` objects, and numeric Unix timestamps (seconds `< 1e12` or milliseconds `>= 1e12`) are converted to device local calendar `YYYY-MM-DD` and `HH:MM` (or `tzOffsetMinutes` when supplied for deterministic testing).
    - Timezone-naive local date/datetime strings remain local wall-clock dates.
  - Updated `resolveHistorySourceMeta()` and `buildUnifiedHistoryItems()` to inspect legacy field names (`source_type`, `entry_source`, `scanType`, `entrySource`) case-insensitively, classify `Unknown Source` strictly without inferring AI Scan from food names or nutrition, avoid accidental dropping of distinct scans sharing negative IDs, and support optional missing nutrition/brand fields.
  - Added `mergeDiaryEntryLists(serverEntries, localEntries)` mirroring `mergeScanHistoryLists` so offline diary records (`id < 0`) are preserved during sync.
- **[nutritionTrackingStore.v1.js](file:///J:/Nutriscan/NutriScanApp/src/services/nutritionTrackingStore.v1.js):** Added `allocateNextLocalNegativeId()` so locally persisted `scanHistory` and `diaryEntries` IDs never collide even if snapshots are restored across restarts.
- **[HistoryAndDiaryScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/HistoryAndDiaryScreen.js):** Updated `Scans` tab date filtering and timestamp formatting to use `normalizeHistoryTimestamp()` local `dateKey` & `timeLabel` instead of raw UTC `.startsWith()` / `.slice()`.
- **[App.js](file:///J:/Nutriscan/NutriScanApp/App.js):**
  - Added `isHydratingTracker` state so History shows `LoadingStateCard` until initial snapshot hydration finishes.
  - Merged `diaryEntries` via `mergeDiaryEntryLists` in `refreshTrackerData()`, preserved synced `res.item` cleanly in `recordScanEventLocallyAndSync()`, and ensured `confirmed_food_name` is never blank when `confirmation_status === "confirmed"`.

### Verification Results
- **Focused Stage 2.53 Suite (`node --test tests\stage2_53_history_scan_history.test.mjs`):**
  - `9` passed, `0` failed, `0` skipped (`duration_ms: 297.8694`).
- **Full Automated Test Suite (`node --test tests\*.test.mjs`):**
  - `126` passed, `0` failed, `0` skipped (`duration_ms: 17323.312`).
- **Android Expo Metro Bundle Export (`node node_modules\expo\bin\cli export --platform android --output-dir <scratch>\metro_check_stage2_53_today_fix --dev`):**
  - Exited with code `0`; `Android Bundled 2976ms index.js (839 modules)`.

### Remaining Physical Android Retests & Limitations
- **Physical Android retesting is still required** before accepting Stage 2.53:
  1. Reload JS via Metro on your Android phone and open **History → Date → Today** — confirm AI Scans (`Pav Bhaji`, `Dosa`, `Vada Pav`, etc.), Barcode Scans, and Manual/Diary Entries created today all appear under **Today (`2026-12-08`)** with IST times.
  2. Select **Source → AI Scan** (both on **All Dates** and **Today**) and verify AI scan records display as **AI Scan** (and `Manual Entry` does not swallow them or unknown sources).
  3. Perform one fresh **AI Food Scan**, one **Barcode Scan**, and one **Manual Entry** (plus offline toggle & reload) and confirm all three appear in Today's History without altering **Today's Daily Nutrition** calorie/macro totals unless explicitly logged to Diary.
- **Limitation:** Because backend `DiaryCreateRequest` (`auth_and_tracker_routes.py:182`) validates `entry_source` against `barcode_scan | indian_db_manual | custom_manual | user_corrected` without backend schema changes, tapping *Save to Daily Nutrition* after AI recognition creates a `Manual Entry` diary item alongside the original `AI Scan` record in Scan History.
