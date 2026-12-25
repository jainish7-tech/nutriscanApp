import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  buildSelectedFoodDiaryPayload,
  calculateScaledNutrition,
  rescaleDiaryEntryForServing,
  resolveDiaryNutritionStatusInfo
} from "../src/utils/nutritionCalculator.js";
import {
  buildUnifiedHistoryItems,
  formatScanConfidenceLabel,
  optConfidencePct,
  resolveHistorySourceMeta
} from "../src/utils/historyHelpers.js";
import {
  addLocalDiaryRecord,
  addLocalScanHistoryRecord,
  linkLocalScanToDiaryRecord,
  loadTrackingSnapshot
} from "../src/services/nutritionTrackingStore.v1.js";
import {
  findOfflineIndianFoodById,
  searchIndianFoods
} from "../src/services/indianFoodService.js";
import { resolveNutritionForFoodClass } from "../src/services/foodRecognitionService.js";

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

test("Stage 2.55 (1): AI Scan source attribution, barcode preservation, scan-diary linking & duplicate protection", async () => {
  const storage = createMemoryStorage();
  const chole = findOfflineIndianFoodById("RECOG_EXT_CHOLE_BHATURE");
  assert.ok(chole, "RECOG_EXT_CHOLE_BHATURE must resolve from offline food lookup");

  const scanRes = await addLocalScanHistoryRecord(
    {
      client_request_id: "ai-scan-1001-chole_bhature",
      scan_type: "image_recognition_preview",
      scanned_food_name: "Chole Bhature",
      predicted_label: "chole_bhature",
      confirmed_food_name: chole.name,
      confirmation_status: "confirmed",
      food_category: chole.category,
      quantity_value: 100,
      quantity_unit: "g",
      calories_kcal: chole.kcal,
      confidence_pct: 91.4,
      diary_entry_id: null
    },
    1,
    storage
  );
  assert.equal(scanRes.created, true);
  assert.equal(scanRes.item.confidence_pct, 91.4);

  const aiDiaryPayload = buildSelectedFoodDiaryPayload({
    selectedFood: chole,
    mealType: "dinner",
    consumedDate: "2026-12-10",
    consumedTime: "20:00",
    quantityValue: 1,
    quantityUnit: "plate",
    entrySource: "ai_scan",
    clientRequestId: "aiscan-detail-1001"
  });
  assert.equal(aiDiaryPayload.entry_source, "ai_scan");
  assert.equal(aiDiaryPayload.nutrition_source_type, "unverified_database");

  const diary1 = await addLocalDiaryRecord(aiDiaryPayload, 1, storage);
  assert.equal(diary1.created, true);

  // Duplicate retry with same client_request_id must not create a second diary entry
  const diaryDup = await addLocalDiaryRecord(aiDiaryPayload, 1, storage);
  assert.equal(diaryDup.created, false);
  assert.equal(diaryDup.entry.id, diary1.entry.id);

  // Link AI scan record to created diary entry idempotently
  await linkLocalScanToDiaryRecord("ai-scan-1001-chole_bhature", diary1.entry.id, 1, storage);
  await linkLocalScanToDiaryRecord("ai-scan-1001-chole_bhature", diary1.entry.id, 1, storage);

  const snap = await loadTrackingSnapshot(1, storage);
  assert.equal(snap.diaryEntries.length, 1);
  assert.equal(snap.scanHistory.length, 1);
  assert.equal(snap.scanHistory[0].diary_entry_id, diary1.entry.id);

  // Unified history cleanly separates AI Scan, Barcode Scan, and Manual Entry
  const unified = buildUnifiedHistoryItems(snap.scanHistory, [
    diary1.entry,
    { id: 2, entry_source: "barcode_scan", food_name: "Packaged Biscuit", consumed_date: "2026-12-10", consumed_time: "17:00" },
    { id: 3, entry_source: "indian_db_manual", food_name: "Dal Tadka", consumed_date: "2026-12-10", consumed_time: "13:00" }
  ]);
  const aiScanItem = unified.find((u) => u.uid === `scan:${snap.scanHistory[0].id}`);
  const aiDiaryItem = unified.find((u) => u.uid === `diary:${diary1.entry.id}`);
  const bcItem = unified.find((u) => u.uid === "diary:2");
  const manItem = unified.find((u) => u.uid === "diary:3");

  assert.equal(aiScanItem.sourceType, "ai_scan");
  assert.equal(aiScanItem.sourceLabel, "AI Scan");
  assert.equal(aiScanItem.isLoggedInDiary, true);
  assert.equal(aiDiaryItem.sourceType, "ai_scan");
  assert.equal(aiDiaryItem.sourceLabel, "AI Scan");
  assert.equal(bcItem.sourceLabel, "Barcode Scan");
  assert.equal(manItem.sourceLabel, "Manual Entry");
  assert.equal(resolveHistorySourceMeta("diary", "custom_manual").sourceLabel, "Manual Entry");
});

test("Stage 2.55 (2): App & Screen wiring preserves AI metadata, links scans, and separates source from nutrition status", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const detailsSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/FoodDetailsScreen.js"), "utf8");
  const recogSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/FoodRecognitionScreen.js"), "utf8");
  const diarySrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryAndDiaryScreen.js"), "utf8");

  assert.match(recogSrc, /scanClientRequestId/);
  assert.match(recogSrc, /confidencePct:\s*result\?\.topPrediction\?\.confidencePct/);
  assert.match(appSrc, /onContinueToNutrition=\{\(food,\s*aiMeta\s*=\s*null\)/);
  assert.match(appSrc, /aiRecognitionMeta=\{indianDetailOrigin === "food_recognition" \? selectedAiScanMeta : null\}/);
  assert.match(appSrc, /linkScanHistoryDiary/);
  assert.match(appSrc, /linkLocalScanToDiaryRecord/);
  assert.match(appSrc, /confidence_pct:/);
  assert.match(detailsSrc, /isAiOrigin[\s\S]*\?\s*"ai_scan"/);
  assert.match(detailsSrc, /pendingReqIdRef/);
  assert.match(diarySrc, /case "ai_scan":\s*return\s*\{\s*label:\s*"AI Scan"/);
  assert.match(diarySrc, /case "barcode_scan":\s*return\s*\{\s*label:\s*"Barcode Scan"/);
  assert.match(diarySrc, /resolveDiaryNutritionStatusInfo/);
});

test("Stage 2.55 (3): Calculated nutrition verification status stays consistent across AI Scan & Manual Entry without marking verified DB items unverified", () => {
  const chole = findOfflineIndianFoodById("RECOG_EXT_CHOLE_BHATURE");
  const dal = findOfflineIndianFoodById("INDB_ASC155");
  assert.ok(chole && dal);

  const aiChole = buildSelectedFoodDiaryPayload({
    selectedFood: chole,
    mealType: "dinner",
    quantityValue: 1,
    quantityUnit: "plate",
    entrySource: "ai_scan"
  });
  const manualChole = buildSelectedFoodDiaryPayload({
    selectedFood: chole,
    mealType: "lunch",
    quantityValue: 75,
    quantityUnit: "g"
  });
  const manualDal = buildSelectedFoodDiaryPayload({
    selectedFood: dal,
    mealType: "lunch",
    quantityValue: 150,
    quantityUnit: "g"
  });

  // Source attribution differs while nutrition verification remains consistent
  assert.equal(aiChole.entry_source, "ai_scan");
  assert.equal(manualChole.entry_source, "indian_db_manual");
  assert.equal(aiChole.nutrition_source_type, "unverified_database");
  assert.equal(manualChole.nutrition_source_type, "unverified_database");

  const aiStatus = resolveDiaryNutritionStatusInfo(aiChole);
  const manualStatus = resolveDiaryNutritionStatusInfo(manualChole);
  assert.equal(aiStatus.label, "Calculated Estimate (Needs Review)");
  assert.equal(manualStatus.label, "Calculated Estimate (Needs Review)");
  assert.equal(aiStatus.isCalculatedEstimate, true);
  assert.equal(manualStatus.isCalculatedEstimate, true);

  // Verified DB item stays Verified Database
  assert.equal(manualDal.nutrition_source_type, "verified_database");
  assert.equal(resolveDiaryNutritionStatusInfo(manualDal).label, "Verified Database");
  assert.equal(resolveDiaryNutritionStatusInfo({ nutrition_source_type: "open_food_facts" }).label, "Open Food Facts");
  assert.equal(resolveDiaryNutritionStatusInfo({ nutrition_source_type: "unverified_database", notes: "" }).label, "Unverified Database");
});

test("Stage 2.55 (4): Chole Bhature 75g & 325.5g plate serving calculations + zero rounding drift across repeated edits + generic fallback", () => {
  const chole = findOfflineIndianFoodById("RECOG_EXT_CHOLE_BHATURE");
  assert.ok(chole);

  // Direct 75g check: ~334 kcal (333.8 exact)
  const g75 = calculateScaledNutrition(chole, 75, "g");
  assert.equal(g75.gramsEquivalent, 75);
  assert.equal(Math.round(g75.calories_kcal), 334);
  assert.equal(g75.calories_kcal, 333.8);
  assert.equal(g75.protein_g, 3.1);
  assert.equal(g75.carbs_g, 11.9);
  assert.equal(g75.fat_g, 30.5);
  assert.equal(g75.fiber_g, 2.1);

  // Direct 1 plate check: 325.5g, ~1449 kcal (1448.9 exact)
  const plate1 = calculateScaledNutrition(chole, 1, "plate");
  assert.equal(plate1.gramsEquivalent, 325.5);
  assert.equal(Math.round(plate1.calories_kcal), 1449);
  assert.equal(plate1.calories_kcal, 1448.9);
  assert.equal(plate1.protein_g, 13.3);
  assert.equal(plate1.carbs_g, 51.6);
  assert.equal(plate1.fat_g, 132.5);
  assert.equal(plate1.fiber_g, 9.0);

  // Editing an existing 100g diary entry repeatedly must override generic 300g plate default
  // AND produce zero accumulated rounding drift
  let entry = buildSelectedFoodDiaryPayload({
    selectedFood: chole,
    quantityValue: 100,
    quantityUnit: "g",
    entrySource: "ai_scan"
  });
  entry = { ...entry, ...rescaleDiaryEntryForServing(entry, 1, "plate", chole) };
  assert.equal(entry.grams_equivalent, 325.5);
  assert.equal(entry.calories_kcal, 1448.9);

  entry = { ...entry, ...rescaleDiaryEntryForServing(entry, 2, "plate", chole) };
  assert.equal(entry.grams_equivalent, 651);
  assert.equal(entry.calories_kcal, 2897.7);

  entry = { ...entry, ...rescaleDiaryEntryForServing(entry, 0.5, "plate", chole) };
  assert.equal(entry.grams_equivalent, 162.8);

  entry = { ...entry, ...rescaleDiaryEntryForServing(entry, 75, "g", chole) };
  assert.equal(entry.grams_equivalent, 75);
  assert.equal(entry.calories_kcal, 333.8);
  assert.equal(entry.protein_g, 3.1);
  assert.equal(entry.carbs_g, 11.9);
  assert.equal(entry.fat_g, 30.5);
  assert.equal(entry.fiber_g, 2.1);

  // Generic serving fallback still works cleanly when no DB food record exists
  const customEntry = {
    quantity_value: 100,
    quantity_unit: "g",
    grams_equivalent: 100,
    calories_kcal: 250,
    protein_g: 8,
    carbs_g: 30,
    fat_g: 10,
    fiber_g: 2
  };
  const rescaledCustom = rescaleDiaryEntryForServing(customEntry, 1, "plate", null);
  assert.equal(rescaledCustom.grams_equivalent, 300);
  assert.equal(rescaledCustom.calories_kcal, 750);
});

test("Stage 2.55 (5): Chole Bhature category uses supported Snacks & Street Food while Bhatura stays Breads & Rotis & search/resolution continue working", async () => {
  const chole = findOfflineIndianFoodById("RECOG_EXT_CHOLE_BHATURE");
  const bhatura = findOfflineIndianFoodById("INDB_ASC143");
  assert.ok(chole && bhatura);
  assert.equal(chole.category, "Snacks & Street Food");
  assert.equal(bhatura.category, "Breads & Rotis");

  const failingFetch = async () => {
    throw new Error("offline");
  };
  const streetSearch = await searchIndianFoods(
    { q: "Chole Bhature", category: "Snacks & Street Food" },
    failingFetch,
    "http://127.0.0.1:9"
  );
  assert.ok(streetSearch.results.some((r) => r.id === "RECOG_EXT_CHOLE_BHATURE"));

  const breadSearch = await searchIndianFoods(
    { q: "Bhatura", category: "Breads & Rotis" },
    failingFetch,
    "http://127.0.0.1:9"
  );
  assert.ok(breadSearch.results.some((r) => r.id === "INDB_ASC143"));

  const aiRes = await resolveNutritionForFoodClass("chole_bhature");
  assert.equal(aiRes.found, true);
  assert.equal(aiRes.food.id, "RECOG_EXT_CHOLE_BHATURE");
  assert.equal(aiRes.food.category, "Snacks & Street Food");
});

test("Stage 2.55 (6): Confidence score helpers & history rendering show numeric % for new scans and 'Not available' for old scans", () => {
  assert.equal(optConfidencePct(87.34), 87.3);
  assert.equal(optConfidencePct(0), 0);
  assert.equal(optConfidencePct(100), 100);
  assert.equal(optConfidencePct(null), null);
  assert.equal(optConfidencePct(undefined), null);
  assert.equal(optConfidencePct(-5), null);
  assert.equal(optConfidencePct(105), null);

  assert.equal(formatScanConfidenceLabel(87.34), "87.3%");
  assert.equal(formatScanConfidenceLabel(0), "0.0%");
  assert.equal(formatScanConfidenceLabel(null), "Not available");
  assert.equal(formatScanConfidenceLabel(undefined), "Not available");

  const items = buildUnifiedHistoryItems([
    {
      id: 52,
      scan_type: "image_recognition_preview",
      scanned_food_name: "Chole Bhature",
      predicted_label: "chole_bhature",
      confidence_pct: 92.6,
      scanned_at: "2026-12-10T11:30:00Z"
    },
    {
      id: 51,
      scan_type: "image_recognition_preview",
      scanned_food_name: "Chole Bhature",
      predicted_label: "chole_bhature",
      scanned_at: "2026-12-10T11:03:20Z"
    }
  ]);

  const newer = items.find((i) => i.uid === "scan:52");
  const older = items.find((i) => i.uid === "scan:51");
  assert.equal(newer.confidencePct, 92.6);
  assert.equal(formatScanConfidenceLabel(newer.confidencePct), "92.6%");
  assert.equal(older.confidencePct, null);
  assert.equal(formatScanConfidenceLabel(older.confidencePct), "Not available");

  const histScreenSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryScreen.js"), "utf8");
  const histDetailSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryRecordDetailScreen.js"), "utf8");
  assert.match(histScreenSrc, /formatScanConfidenceLabel\(item\.confidencePct\)/);
  assert.match(histDetailSrc, /formatScanConfidenceLabel\(record\.confidencePct\)/);
});
