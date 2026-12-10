import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

import {
  buildUnifiedHistoryItems,
  filterAndSortHistoryItems,
  groupHistoryItemsByDate,
  mergeDiaryEntryLists,
  mergeScanHistoryLists,
  normalizeHistoryTimestamp,
  resolveHistorySourceMeta
} from "../src/utils/historyHelpers.js";
import {
  buildResetScannerState,
  canAttemptBarcodeRetry,
  resolveCameraRetryOutcome
} from "../src/utils/scannerRetryHelpers.js";
import {
  addLocalDiaryRecord,
  addLocalScanHistoryRecord,
  deleteLocalDiaryRecord,
  deleteLocalScanHistoryRecord,
  loadTrackingSnapshot
} from "../src/services/nutritionTrackingStore.v1.js";
import { computeLocalDashboardSummary, resolveEffectiveGoals } from "../src/utils/nutritionCalculator.js";
import { loadUserPreferences } from "../src/services/userPreferencesStore.v1.js";
import { MODEL_CLASSES } from "../src/utils/foodImagePreprocess.js";
import { getUnifiedOfflineFoodsCount } from "../src/services/indianFoodService.js";
import { getNovaClassificationInfo } from "../src/utils/productHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

function createMemoryStorage() {
  const map = new Map();
  return {
    async getItem(k) {
      return map.has(k) ? map.get(k) : null;
    },
    async setItem(k, v) {
      map.set(k, String(v));
    },
    async removeItem(k) {
      map.delete(k);
    }
  };
}

test("Stage 2.53 (1-4): Loads existing history & distinguishes AI Scan, Barcode Scan, and Manual Entry", () => {
  const scans = [
    {
      id: 1,
      client_request_id: "ai-1",
      scan_type: "image_recognition_preview",
      scanned_food_name: "Samosa",
      predicted_label: "samosa",
      confirmation_status: "confirmed",
      nova_group: null,
      calories_kcal: 262,
      protein_g: 5.2,
      scanned_at: "2026-12-08T09:15:00Z"
    },
    {
      id: 2,
      client_request_id: "bc-1",
      scan_type: "barcode",
      barcode: "8901234567890",
      scanned_food_name: "Masala Oats",
      brand: "Saffola",
      confirmation_status: "preview_only",
      nova_group: 4,
      calories_kcal: 380,
      quantity_value: 100,
      quantity_unit: "g",
      image_url: "https://images.openfoodfacts.org/oats.jpg",
      diary_entry_id: null,
      scanned_at: "2026-12-07T14:20:00Z"
    }
  ];
  const diary = [
    {
      id: 10,
      client_request_id: "man-1",
      entry_source: "indian_db_manual",
      meal_type: "lunch",
      consumed_date: "2026-12-06",
      consumed_time: "13:10",
      food_name: "Dal Tadka",
      food_category: "Dal & Lentils",
      quantity_value: 200,
      quantity_unit: "g",
      calories_kcal: 210,
      protein_g: 11,
      carbs_g: 24,
      fat_g: 7,
      fiber_g: 5,
      nova_group: 1
    }
  ];

  const items = buildUnifiedHistoryItems(scans, diary, {});
  assert.equal(items.length, 3);

  const aiItem = items.find((i) => i.uid === "scan:1");
  assert.equal(aiItem.sourceType, "ai_scan");
  assert.equal(aiItem.sourceLabel, "AI Scan");
  assert.equal(aiItem.isLoggedInDiary, false);
  assert.equal(aiItem.novaGroup, null);

  const bcItem = items.find((i) => i.uid === "scan:2");
  assert.equal(bcItem.sourceType, "barcode_scan");
  assert.equal(bcItem.sourceLabel, "Barcode Scan");
  assert.equal(bcItem.novaGroup, 4);
  assert.equal(bcItem.novaInfo.label, "Ultra-Processed");
  assert.equal(bcItem.imageUri, "https://images.openfoodfacts.org/oats.jpg");
  assert.equal(bcItem.isLoggedInDiary, false);

  const manItem = items.find((i) => i.uid === "diary:10");
  assert.equal(manItem.sourceType, "manual_entry");
  assert.equal(manItem.sourceLabel, "Manual Entry");
  assert.equal(manItem.isLoggedInDiary, true);
  assert.equal(manItem.novaGroup, 1);
});

test("Stage 2.53 (5-10): Search, date ranges, source, NOVA (excluding missing), newest/oldest sort & combined filters", () => {
  const today = "2026-12-08";
  const items = buildUnifiedHistoryItems(
    [
      {
        id: 1,
        scan_type: "image_recognition_preview",
        scanned_food_name: "Paneer Tikka",
        predicted_label: "paneer_tikka",
        nova_group: null,
        calories_kcal: 310,
        scanned_at: "2026-12-08T11:00:00Z"
      },
      {
        id: 2,
        scan_type: "barcode",
        barcode: "111222333",
        scanned_food_name: "Paneer Noodles",
        brand: "SnackCo",
        nova_group: 4,
        calories_kcal: 450,
        scanned_at: "2026-12-05T10:00:00Z"
      }
    ],
    [
      {
        id: 3,
        entry_source: "custom_manual",
        consumed_date: "2026-11-20",
        consumed_time: "09:00",
        food_name: "Homemade Paneer Bhurji",
        nova_group: 3,
        calories_kcal: 280
      }
    ]
  );

  // Search by name
  const qRes = filterAndSortHistoryItems(items, { query: "noodles", todayDate: today });
  assert.equal(qRes.length, 1);
  assert.equal(qRes[0].uid, "scan:2");

  // Date filters
  assert.equal(filterAndSortHistoryItems(items, { dateRange: "today", todayDate: today }).length, 1);
  assert.equal(filterAndSortHistoryItems(items, { dateRange: "7d", todayDate: today }).length, 2);
  assert.equal(filterAndSortHistoryItems(items, { dateRange: "30d", todayDate: today }).length, 3);
  assert.equal(
    filterAndSortHistoryItems(items, { dateRange: "custom", startDate: "2026-12-01", endDate: "2026-12-06", todayDate: today }).length,
    1
  );

  // Source filtering
  assert.equal(filterAndSortHistoryItems(items, { sourceFilter: "ai_scan" }).length, 1);
  assert.equal(filterAndSortHistoryItems(items, { sourceFilter: "barcode_scan" }).length, 1);
  assert.equal(filterAndSortHistoryItems(items, { sourceFilter: "manual_entry" }).length, 1);

  // NOVA filtering ignores missing classifications unless "all"
  const nova4 = filterAndSortHistoryItems(items, { novaFilter: "4" });
  assert.equal(nova4.length, 1);
  assert.equal(nova4[0].uid, "scan:2");
  const nova1 = filterAndSortHistoryItems(items, { novaFilter: "1" });
  assert.equal(nova1.length, 0);

  // Sort newest vs oldest + date grouping
  const newest = filterAndSortHistoryItems(items, { sortOrder: "newest" });
  assert.deepEqual(newest.map((x) => x.uid), ["scan:1", "scan:2", "diary:3"]);
  const oldest = filterAndSortHistoryItems(items, { sortOrder: "oldest" });
  assert.deepEqual(oldest.map((x) => x.uid), ["diary:3", "scan:2", "scan:1"]);
  const oldestGroups = groupHistoryItemsByDate(oldest, today);
  assert.equal(oldestGroups[0].dateKey, "2026-11-20");

  // Multiple filters together
  const combined = filterAndSortHistoryItems(items, {
    query: "paneer",
    dateRange: "7d",
    sourceFilter: "barcode_scan",
    novaFilter: "4",
    sortOrder: "newest",
    todayDate: today
  });
  assert.equal(combined.length, 1);
  assert.equal(combined[0].uid, "scan:2");
});

test("Stage 2.53 (11-12): Empty history and malformed/incomplete records never crash and reject temp cache URIs", () => {
  assert.deepEqual(buildUnifiedHistoryItems([], []), []);
  assert.deepEqual(groupHistoryItemsByDate([]), []);

  const tsBad = normalizeHistoryTimestamp({ consumedDate: "not-a-date", scannedAt: null });
  assert.equal(tsBad.dateKey, null);
  assert.equal(tsBad.sortMs, 0);

  const items = buildUnifiedHistoryItems(
    [
      null,
      undefined,
      { id: 1 },
      {
        id: 2,
        scan_type: "barcode",
        scanned_food_name: "",
        nova_group: "invalid",
        calories_kcal: "NaN",
        image_url: "file:///data/user/0/app/cache/ImageManipulator/temp.png",
        scanned_at: "bad-timestamp"
      }
    ],
    [null, { id: 3, food_name: null, calories_kcal: -5, nova_group: 9 }]
  );
  assert.equal(items.length, 3);
  const corrupt = items.find((i) => i.uid === "scan:2");
  assert.equal(corrupt.nutrition.calories_kcal, null);
  assert.equal(corrupt.novaGroup, null);
  assert.equal(corrupt.imageUri, null);

  const grouped = groupHistoryItemsByDate(filterAndSortHistoryItems(items, { sortOrder: "newest" }));
  assert.ok(grouped.length >= 1);
  assert.equal(grouped[grouped.length - 1].dateKey, "unknown");
});

test("Stage 2.53 (13-17): User-scoped offline persistence, independent deletion, non-mutation of today's nutrition & preserved history", async () => {
  const storage = createMemoryStorage();
  const today = "2026-12-08";

  // Account 11 vs Account 22 vs Guest (null) strict isolation
  const s11 = await addLocalScanHistoryRecord(
    {
      client_request_id: "scan-acc11",
      scan_type: "barcode",
      barcode: "555111",
      scanned_food_name: "Account 11 Bar",
      calories_kcal: 220,
      protein_g: 10,
      quantity_value: 50,
      quantity_unit: "g",
      nova_group: 4,
      diary_entry_id: 99,
      scanned_at: "2026-12-06T12:00:00Z"
    },
    11,
    storage
  );
  // Idempotent duplicate client_request_id must not create a second record
  const s11Dup = await addLocalScanHistoryRecord(
    { client_request_id: "scan-acc11", scan_type: "barcode", scanned_food_name: "Account 11 Bar" },
    11,
    storage
  );
  assert.equal(s11Dup.created, false);
  assert.equal(s11Dup.snapshot.scanHistory.length, 1);

  await addLocalDiaryRecord(
    {
      id: 99,
      client_request_id: "diary-acc11",
      entry_source: "indian_db_manual",
      consumed_date: "2026-12-06",
      food_name: "Historical Thali",
      calories_kcal: 640,
      protein_g: 22,
      quantity_value: 1,
      quantity_unit: "plate"
    },
    11,
    storage
  );

  // Account 22 and Guest must never see Account 11 records
  const snap22 = await loadTrackingSnapshot(22, storage);
  const snapGuest = await loadTrackingSnapshot(null, storage);
  assert.equal(snap22.scanHistory.length, 0);
  assert.equal(snap22.diaryEntries.length, 0);
  assert.equal(snapGuest.scanHistory.length, 0);

  // Viewing history & having historical scans must NOT alter today's Daily Nutrition totals
  const snap11 = await loadTrackingSnapshot(11, storage);
  const todaySummary = computeLocalDashboardSummary(
    snap11.diaryEntries,
    {},
    today,
    snap11.waterEntries,
    snap11.weightEntries,
    resolveEffectiveGoals(snap11.goals, null)
  );
  assert.equal(todaySummary.totals.calories_kcal, 0);
  assert.equal(todaySummary.entry_count, 0);

  // Preserved historical nutrient & serving values remain untouched
  const historyItems = buildUnifiedHistoryItems(snap11.scanHistory, snap11.diaryEntries, {});
  const oldScan = historyItems.find((h) => h.recordKind === "scan");
  assert.equal(oldScan.nutrition.calories_kcal, 220);
  assert.equal(oldScan.quantityValue, 50);
  assert.equal(oldScan.quantityUnit, "g");

  // Deleting scan history record deletes ONLY that scan record and preserves linked/separate diary entry
  const afterScanDel = await deleteLocalScanHistoryRecord(s11.item.id, 11, storage);
  assert.equal(afterScanDel.scanHistory.length, 0);
  assert.equal(afterScanDel.diaryEntries.length, 1);
  assert.equal(afterScanDel.diaryEntries[0].calories_kcal, 640);

  // Deleting diary entry removes only that diary entry cleanly
  const afterDiaryDel = await deleteLocalDiaryRecord(99, 11, storage);
  assert.equal(afterDiaryDel.diaryEntries.length, 0);

  // Merge scan lists without duplicating records synced from backend
  const merged = mergeScanHistoryLists(
    [{ id: 50, client_request_id: "scan-acc11", scanned_food_name: "Account 11 Bar" }],
    [
      { id: -1, client_request_id: "scan-acc11", scanned_food_name: "Account 11 Bar" },
      { id: -2, client_request_id: "offline-only", scanned_food_name: "Offline Poha" }
    ]
  );
  assert.equal(merged.length, 2);
});

test("Stage 2.53 (18-19): App wiring, confirmation dialogs, Settings, AI/NOVA/Core DB & 4-tab bottom nav preserved", async () => {
  const storage = createMemoryStorage();
  const prefs = await loadUserPreferences(null, storage);
  assert.equal(prefs.notifications.masterEnabled, false);

  const historyScreenSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryScreen.js"), "utf8");
  const detailScreenSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryRecordDetailScreen.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.match(historyScreenSrc, /title="History"/);
  assert.match(historyScreenSrc, /ConfirmActionModal/);
  assert.match(historyScreenSrc, /Reset Filters/);
  assert.match(detailScreenSrc, /ConfirmActionModal/);
  assert.match(detailScreenSrc, /Original saved value/);
  assert.match(appSrc, /screen === "food_history"/);
  assert.match(appSrc, /screen === "food_history_detail"/);
  assert.match(appSrc, /handleRecordAiFoodScan/);

  // Exact bottom navigation labels preserved (Home, Scan, Daily Nutrition, Profile)
  const bottomNavBlock = appSrc.slice(appSrc.indexOf("{/* BOTTOM NAVIGATION */}"));
  assert.ok(bottomNavBlock.includes(">Home<"));
  assert.ok(bottomNavBlock.includes(">Scan<"));
  assert.ok(bottomNavBlock.includes(">Daily Nutrition<"));
  assert.ok(bottomNavBlock.includes(">Profile<"));
  assert.equal(bottomNavBlock.includes(">Diary<"), false);

  // Core DB, unified foods, AI classes & NOVA label helper unchanged
  const coreHash = crypto
    .createHash("sha256")
    .update(fs.readFileSync(path.join(APP_ROOT, "src/data/indianFoodsCore.json")))
    .digest("hex");
  assert.equal(coreHash, "b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987");
  assert.equal(getUnifiedOfflineFoodsCount(), 8773);
  assert.equal(MODEL_CLASSES.length, 15);
  assert.equal(getNovaClassificationInfo(4).label, "Ultra-Processed");
});

test("Stage 2.53 Bugfix (1-6): AI Scan source mapping, unknown safety, AI filter & cross-session uniqueness", () => {
  // 1. Explicit image_recognition_preview (and case/whitespace variations) map strictly to AI Scan
  assert.deepEqual(resolveHistorySourceMeta("scan", "image_recognition_preview"), {
    sourceType: "ai_scan",
    sourceLabel: "AI Scan",
    icon: "📷"
  });
  assert.deepEqual(resolveHistorySourceMeta("scan", " IMAGE_RECOGNITION_PREVIEW "), {
    sourceType: "ai_scan",
    sourceLabel: "AI Scan",
    icon: "📷"
  });
  assert.deepEqual(resolveHistorySourceMeta("scan", "ai_scan"), {
    sourceType: "ai_scan",
    sourceLabel: "AI Scan",
    icon: "📷"
  });

  // 2. Barcode & Manual sources stay strictly separated
  assert.equal(resolveHistorySourceMeta("scan", "barcode").sourceType, "barcode_scan");
  assert.equal(resolveHistorySourceMeta("scan", "barcode_scan").sourceType, "barcode_scan");
  assert.equal(resolveHistorySourceMeta("diary", "indian_db_manual").sourceType, "manual_entry");
  assert.equal(resolveHistorySourceMeta("diary", "custom_manual").sourceType, "manual_entry");

  // 3. Unknown or missing metadata MUST map safely to "unknown" (never silently Manual Entry or AI Scan)
  assert.deepEqual(resolveHistorySourceMeta("scan", null, { id: 1 }), {
    sourceType: "unknown",
    sourceLabel: "Unknown Source",
    icon: "❔"
  });
  assert.deepEqual(resolveHistorySourceMeta("scan", "legacy_import_v9", { id: 2 }), {
    sourceType: "unknown",
    sourceLabel: "Unknown Source",
    icon: "❔"
  });
  assert.deepEqual(resolveHistorySourceMeta("diary", undefined, { id: 3 }), {
    sourceType: "unknown",
    sourceLabel: "Unknown Source",
    icon: "❔"
  });

  // 4. Verified indicator recovery ONLY when source field is missing on a scan record
  assert.equal(
    resolveHistorySourceMeta("scan", "", { predicted_label: "masala_dosa", barcode: "" }).sourceType,
    "ai_scan"
  );
  assert.equal(
    resolveHistorySourceMeta("scan", null, { client_request_id: "ai-scan-1765-1-idli", barcode: "" }).sourceType,
    "ai_scan"
  );
  assert.equal(
    resolveHistorySourceMeta("scan", "", { barcode: "8901234567890", predicted_label: "" }).sourceType,
    "barcode_scan"
  );

  // 5. History source filter "ai_scan" isolates AI Scan items cleanly and excludes unknown & manual
  const mixedItems = buildUnifiedHistoryItems(
    [
      {
        id: 101,
        client_request_id: "ai-scan-1000-1-samosa",
        scan_type: "image_recognition_preview",
        scanned_food_name: "Samosa",
        predicted_label: "samosa",
        scanned_at: "2026-12-08T08:00:00Z"
      },
      {
        id: 102,
        client_request_id: "ai-scan-2000-1-samosa",
        scan_type: "image_recognition_preview",
        scanned_food_name: "Samosa",
        predicted_label: "samosa",
        scanned_at: "2026-12-08T09:00:00Z"
      },
      {
        id: 103,
        scan_type: "barcode",
        barcode: "8901491101837",
        scanned_food_name: "Lay's Classic",
        nova_group: 4,
        scanned_at: "2026-12-08T09:30:00Z"
      },
      {
        id: 104,
        scan_type: "unexpected_type",
        scanned_food_name: "Mystery Record",
        scanned_at: "2026-12-08T10:00:00Z"
      }
    ],
    [
      {
        id: 201,
        entry_source: "indian_db_manual",
        consumed_date: "2026-12-08",
        consumed_time: "10:15",
        food_name: "Poha",
        calories_kcal: 250
      }
    ]
  );

  assert.equal(mixedItems.length, 5);
  const aiFiltered = filterAndSortHistoryItems(mixedItems, { sourceFilter: "ai_scan" });
  assert.equal(aiFiltered.length, 2);
  assert.ok(aiFiltered.every((item) => item.sourceType === "ai_scan" && item.sourceLabel === "AI Scan"));

  const manualFiltered = filterAndSortHistoryItems(mixedItems, { sourceFilter: "manual_entry" });
  assert.equal(manualFiltered.length, 1);
  assert.equal(manualFiltered[0].foodName, "Poha");

  const unknownItem = mixedItems.find((i) => i.uid === "scan:104");
  assert.equal(unknownItem.sourceType, "unknown");
  assert.equal(unknownItem.sourceLabel, "Unknown Source");

  // 6. Cross-session unique client_request_id in App.js prevents cold-restart AI scan collisions
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(appSrc, /ai-scan-\$\{Date\.now\(\)\}-\$\{scanId\}-\$\{top\.classKey\}/);
});

test("Stage 2.53 Bugfix (7-12): Barcode Scanner Retry state reset, permission checks, duplicate prevention & wiring", async () => {
  // 7. Reset state cleanly re-enables barcode scanning
  assert.deepEqual(buildResetScannerState(), {
    scanned: false,
    isFetchingProduct: false,
    lookupError: null,
    cameraError: "",
    scanLock: false
  });

  // 8. Duplicate lookup / missing barcode prevention guard
  assert.equal(
    canAttemptBarcodeRetry({ barcode: "8901234567890", isFetchingProduct: false, isLookupInFlight: false }),
    true
  );
  assert.equal(
    canAttemptBarcodeRetry({ barcode: "8901234567890", isFetchingProduct: true, isLookupInFlight: false }),
    false
  );
  assert.equal(
    canAttemptBarcodeRetry({ barcode: "8901234567890", isFetchingProduct: false, isLookupInFlight: true }),
    false
  );
  assert.equal(
    canAttemptBarcodeRetry({ barcode: "   ", isFetchingProduct: false, isLookupInFlight: false }),
    false
  );

  // 9. Camera permission preserved or cleanly requested on retry
  let permCalls = 0;
  const alreadyGranted = await resolveCameraRetryOutcome({
    permission: { granted: true },
    requestPermissionFn: async () => {
      permCalls += 1;
      return { granted: true };
    }
  });
  assert.deepEqual(alreadyGranted, { granted: true, error: "" });
  assert.equal(permCalls, 0);

  const newlyGranted = await resolveCameraRetryOutcome({
    permission: { granted: false },
    requestPermissionFn: async () => {
      permCalls += 1;
      return { granted: true };
    }
  });
  assert.deepEqual(newlyGranted, { granted: true, error: "" });
  assert.equal(permCalls, 1);

  // 10. Helpful errors surfaced if camera permission denied or camera API throws
  const deniedOutcome = await resolveCameraRetryOutcome({
    permission: { granted: false },
    requestPermissionFn: async () => ({ granted: false })
  });
  assert.equal(deniedOutcome.granted, false);
  assert.match(deniedOutcome.error, /Camera permission is required/i);

  const errorOutcome = await resolveCameraRetryOutcome({
    permission: { granted: false },
    requestPermissionFn: async () => {
      throw new Error("Camera hardware busy");
    }
  });
  assert.equal(errorOutcome.granted, false);
  assert.equal(errorOutcome.error, "Camera hardware busy");

  // 11-12. Verify App.js Retry wiring (remount key, in-flight guard, Camera Unavailable Retry, FoodDetails notFound Retry -> scanner)
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(appSrc, /key=\{`barcode-cam-\$\{scannerSessionKey\}`\}/);
  assert.match(appSrc, /lookupInFlightRef\.current/);
  assert.match(appSrc, /onPress=\{handleRetryScanCamera\}/);
  assert.match(appSrc, /resolveCameraRetryOutcome/);
  assert.match(appSrc, /resetScannerState\(\{ clearSelectedProduct: true, remountCamera: true \}\)/);
  assert.match(appSrc, /onRetryScan=\{handleRetryProductFromAnalysis\}/);

  // Ensure handleRetryProductFromAnalysis does NOT immediately re-call lookupBarcode on an already notFound barcode
  const retryAnalysisStart = appSrc.indexOf("const handleRetryProductFromAnalysis");
  const retryAiStart = appSrc.indexOf("const handleRetryAiPrediction");
  const retryAnalysisBody = appSrc.slice(retryAnalysisStart, retryAiStart);
  assert.ok(retryAnalysisBody.includes('setScreen("scanner")'));
  assert.equal(retryAnalysisBody.includes("lookupBarcode("), false);
});

test("Stage 2.53 Critical Filter & Today Fix (1-9): India local-date boundary, UTC/Unix timestamps & strict source filters", () => {
  const IST_OFFSET_MIN = 330; // Asia/Kolkata UTC+05:30
  const todayIst = "2026-12-08";

  // 1 & 5. Source classification: never infer AI Scan from food_name or nutrition values, tolerate legacy fields
  assert.equal(resolveHistorySourceMeta("scan", "", { scanned_food_name: "Samosa", calories_kcal: 260 }).sourceType, "unknown");
  assert.equal(resolveHistorySourceMeta("scan", null, { source_type: "IMAGE_RECOGNITION_PREVIEW" }).sourceType, "ai_scan");
  assert.equal(resolveHistorySourceMeta("diary", null, { entrySource: "custom_manual" }).sourceType, "manual_entry");

  // 8 & 9. India local-date boundary (18:29:59Z = 23:59 IST previous day; 18:30:00Z = 00:00 IST today!)
  const justBeforeMidnightIst = normalizeHistoryTimestamp({
    scannedAt: "2026-12-07T18:29:59+00:00",
    tzOffsetMinutes: IST_OFFSET_MIN
  });
  assert.equal(justBeforeMidnightIst.dateKey, "2026-12-07");
  assert.equal(justBeforeMidnightIst.timeLabel, "23:59");

  const midnightIst = normalizeHistoryTimestamp({
    scannedAt: "2026-12-07T18:30:00Z",
    tzOffsetMinutes: IST_OFFSET_MIN
  });
  assert.equal(midnightIst.dateKey, "2026-12-08");
  assert.equal(midnightIst.timeLabel, "00:00");

  // Unix seconds & milliseconds convert cleanly to local India calendar date
  const pavBhajiUtcMs = Date.parse("2026-12-07T21:57:20.000Z"); // 2026-12-08 03:27 IST
  const pavBhajiSec = Math.floor(pavBhajiUtcMs / 1000);
  assert.equal(
    normalizeHistoryTimestamp({ scannedAt: pavBhajiSec, tzOffsetMinutes: IST_OFFSET_MIN }).dateKey,
    "2026-12-08"
  );
  assert.equal(
    normalizeHistoryTimestamp({ scannedAt: pavBhajiUtcMs, tzOffsetMinutes: IST_OFFSET_MIN }).timeLabel,
    "03:27"
  );

  // Authoritative diary consumed_date is never overwritten by earlier UTC created_at
  const syncedDiaryTs = normalizeHistoryTimestamp({
    consumedDate: "2026-12-08",
    consumedTime: "03:22",
    scannedAt: "2026-12-07T21:57:43.738615+00:00",
    tzOffsetMinutes: IST_OFFSET_MIN
  });
  assert.equal(syncedDiaryTs.dateKey, "2026-12-08");
  assert.equal(syncedDiaryTs.timeLabel, "03:22");

  // 2-7. Today includes AI scans, Barcode scans & Manual entries created in early-morning IST, excludes yesterday & filters cleanly
  const items = buildUnifiedHistoryItems(
    [
      {
        id: 13,
        client_request_id: "ai-scan-1796680329776-7-pav_bhaji",
        scan_type: "image_recognition_preview",
        scanned_food_name: "Pav Bhaji",
        predicted_label: "pav_bhaji",
        confirmed_food_name: "Pav Bhaji",
        confirmation_status: "confirmed",
        scanned_at: "2026-12-07T21:57:20.000928+00:00"
      },
      {
        id: 12,
        client_request_id: "ai-scan-1796680315758-6-dosa",
        scan_type: "image_recognition_preview",
        scanned_food_name: "Dosa",
        predicted_label: "dosa",
        confirmation_status: "preview_only",
        scanned_at: "2026-12-08T03:27:06+05:30"
      },
      {
        id: 5,
        client_request_id: "scan-lookup-716270001660-5",
        scan_type: "barcode",
        barcode: "716270001660",
        scanned_food_name: "Ginger Crystallized In Dark Chocolate",
        nova_group: 4,
        scanned_at: "2026-12-07T21:43:08.633470+00:00"
      },
      {
        id: 3,
        client_request_id: "scan-hist-6410500098393-1",
        scan_type: "barcode",
        barcode: "6410500098393",
        scanned_food_name: "Finn Crisp Hi-fiber Crisp Bread",
        nova_group: 3,
        scanned_at: "2026-12-07T14:55:34.299035+00:00" // 20:25 IST yesterday
      },
      {
        id: 99,
        scan_type: "",
        scanned_food_name: "Mystery Item",
        scanned_at: "2026-12-07T22:10:00+00:00" // 03:40 IST today
      }
    ],
    [
      {
        id: 23,
        client_request_id: "indb-detail-1796680353378-4uitybtx",
        entry_source: "indian_db_manual",
        consumed_date: "2026-12-08",
        consumed_time: "03:22",
        food_name: "Pav Bhaji",
        calories_kcal: 380,
        created_at: "2026-12-07T21:57:43.738615+00:00"
      },
      {
        id: 19,
        client_request_id: "indb-detail-1796667792822-jlioemqr",
        entry_source: "indian_db_manual",
        consumed_date: "2026-12-07",
        consumed_time: "23:53",
        food_name: "Yesterday Pav Bhaji",
        calories_kcal: 350,
        created_at: "2026-12-07T18:28:22.879693+00:00"
      }
    ],
    {},
    { tzOffsetMinutes: IST_OFFSET_MIN }
  );

  // Combined Today must contain Today's 2 AI scans + 1 Barcode scan + 1 Unknown scan + 1 Manual entry = 5, and ZERO from yesterday!
  const todayItems = filterAndSortHistoryItems(items, { dateRange: "today", todayDate: todayIst });
  assert.equal(todayItems.length, 5);
  assert.ok(todayItems.every((x) => x.dateKey === todayIst));
  assert.equal(todayItems.some((x) => x.uid === "scan:3" || x.uid === "diary:19"), false);

  // Today + Source filters isolate each source cleanly
  const todayAi = filterAndSortHistoryItems(items, { dateRange: "today", sourceFilter: "ai_scan", todayDate: todayIst });
  assert.equal(todayAi.length, 2);
  assert.ok(todayAi.every((x) => x.sourceType === "ai_scan" && x.sourceLabel === "AI Scan"));

  const todayBarcode = filterAndSortHistoryItems(items, { dateRange: "today", sourceFilter: "barcode_scan", todayDate: todayIst });
  assert.equal(todayBarcode.length, 1);
  assert.equal(todayBarcode[0].foodName, "Ginger Crystallized In Dark Chocolate");

  const todayManual = filterAndSortHistoryItems(items, { dateRange: "today", sourceFilter: "manual_entry", todayDate: todayIst });
  assert.equal(todayManual.length, 1);
  assert.equal(todayManual[0].foodName, "Pav Bhaji");

  // Unknown item is NOT inside Manual Entry filter
  const allManual = filterAndSortHistoryItems(items, { sourceFilter: "manual_entry", todayDate: todayIst });
  assert.equal(allManual.some((x) => x.uid === "scan:99"), false);
});

test("Stage 2.53 Critical Filter & Today Fix (10-16): Offline persistence, merge safety, restart & nutrition isolation", async () => {
  const storage = createMemoryStorage();
  const IST_OFFSET_MIN = 330;
  const todayIst = "2026-12-08";

  // 10 & 14. Save offline AI Scan, Barcode Scan & Manual Entry -> reload snapshot ("app restart") -> source metadata preserved
  await addLocalScanHistoryRecord(
    {
      client_request_id: "ai-offline-1",
      scan_type: "image_recognition_preview",
      scanned_food_name: "Idli",
      predicted_label: "idli",
      confirmation_status: "preview_only",
      scanned_at: "2026-12-07T20:00:00.000Z" // 01:30 IST on 2026-12-08
    },
    null,
    storage
  );
  await addLocalScanHistoryRecord(
    {
      client_request_id: "ai-offline-2",
      scan_type: "image_recognition_preview",
      scanned_food_name: "Vada Pav",
      predicted_label: "vada_pav",
      confirmation_status: "preview_only",
      scanned_at: "2026-12-07T20:05:00.000Z"
    },
    null,
    storage
  );
  await addLocalDiaryRecord(
    {
      client_request_id: "diary-offline-1",
      entry_source: "custom_manual",
      consumed_date: todayIst,
      consumed_time: "01:40",
      food_name: "Homemade Upma",
      calories_kcal: 240,
      protein_g: 6,
      quantity_value: 1,
      quantity_unit: "bowl"
    },
    null,
    storage
  );

  // Simulate cold restart reload from AsyncStorage
  const reloadedSnap = await loadTrackingSnapshot(null, storage);
  assert.equal(reloadedSnap.scanHistory.length, 2);
  assert.equal(reloadedSnap.diaryEntries.length, 1);
  // Distinct negative IDs allocated cleanly (-1, -2, -3)
  assert.notEqual(reloadedSnap.scanHistory[0].id, reloadedSnap.scanHistory[1].id);

  // 11 & 12. Server sync merge preserves offline entries and deduplicates synced copies cleanly
  const mergedScans = mergeScanHistoryLists(
    [{ id: 500, client_request_id: "ai-offline-1", scan_type: "image_recognition_preview", scanned_food_name: "Idli", scanned_at: "2026-12-07T20:00:00Z" }],
    reloadedSnap.scanHistory
  );
  assert.equal(mergedScans.length, 2);

  const mergedDiary = mergeDiaryEntryLists(
    [{ id: 700, client_request_id: "diary-server-only", entry_source: "indian_db_manual", consumed_date: todayIst, consumed_time: "02:00", food_name: "Dal Rice", calories_kcal: 360 }],
    reloadedSnap.diaryEntries
  );
  assert.equal(mergedDiary.length, 2);

  // 13. Distinct scans sharing a colliding negative id (e.g. legacy snapshot corruption) but distinct client_request_id are NOT discarded
  const distinctCollisionItems = buildUnifiedHistoryItems(
    [
      { id: -1, client_request_id: "scan-a", scan_type: "image_recognition_preview", scanned_food_name: "Poha", scanned_at: "2026-12-08T03:00:00+05:30" },
      { id: -1, client_request_id: "scan-b", scan_type: "image_recognition_preview", scanned_food_name: "Dosa", scanned_at: "2026-12-08T03:05:00+05:30" }
    ],
    mergedDiary,
    {},
    { tzOffsetMinutes: IST_OFFSET_MIN }
  );
  assert.equal(distinctCollisionItems.length, 4);

  // 15 & 16. History filtering & grouping never alters today's nutrition totals
  const beforeSummary = computeLocalDashboardSummary(
    mergedDiary,
    {},
    todayIst,
    reloadedSnap.waterEntries,
    reloadedSnap.weightEntries,
    resolveEffectiveGoals(reloadedSnap.goals, null)
  );
  const filteredToday = filterAndSortHistoryItems(distinctCollisionItems, { dateRange: "today", todayDate: todayIst });
  const groupedToday = groupHistoryItemsByDate(filteredToday, todayIst);
  assert.equal(groupedToday.length, 1);
  assert.equal(groupedToday[0].items.length, 4);

  const afterSummary = computeLocalDashboardSummary(
    mergedDiary,
    {},
    todayIst,
    reloadedSnap.waterEntries,
    reloadedSnap.weightEntries,
    resolveEffectiveGoals(reloadedSnap.goals, null)
  );
  assert.deepEqual(afterSummary.totals, beforeSummary.totals);
  assert.equal(afterSummary.totals.calories_kcal, 600);

  // Verify App.js hydration & diary merge wiring
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(appSrc, /isHydratingTracker/);
  assert.match(appSrc, /mergeDiaryEntryLists/);
  assert.match(appSrc, /resolvedConfirmedName/);
});
