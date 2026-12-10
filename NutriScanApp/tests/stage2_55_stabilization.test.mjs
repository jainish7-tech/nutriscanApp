import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  mergeCustomFoodLists,
  mergeDiaryEntryLists,
  mergeFavoriteFoodLists,
  mergeScanHistoryLists,
  mergeWaterEntryLists,
  mergeWeightEntryLists
} from "../src/utils/historyHelpers.js";
import {
  addLocalCustomFoodRecord,
  addLocalDiaryRecord,
  addLocalScanHistoryRecord,
  addLocalWaterRecord,
  addLocalWeightRecord,
  deleteLocalDiaryRecord,
  loadTrackingSnapshot,
  saveTrackingSnapshot,
  toggleLocalFavoriteRecord
} from "../src/services/nutritionTrackingStore.v1.js";
import {
  computeLocalDashboardSummary,
  DEFAULT_NUTRITION_GOALS,
  todayIsoDate
} from "../src/utils/nutritionCalculator.js";
import { resolveNutritionForFoodClass } from "../src/services/foodRecognitionService.js";
import { searchIndianFoods } from "../src/services/indianFoodService.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

function createMemoryStorage() {
  const store = new Map();
  return {
    async getItem(k) {
      return store.has(k) ? store.get(k) : null;
    },
    async setItem(k, v) {
      store.set(k, String(v));
    },
    async removeItem(k) {
      store.delete(k);
    }
  };
}

test("Stage 2.55 (1): Sync mergers preserve unsynced offline water, weight, favorites & custom foods without duplicating synced items", () => {
  const serverWater = [{ id: 101, client_request_id: "w-1", amount_ml: 250, consumed_date: "2026-12-08" }];
  const localWater = [
    { id: -5, client_request_id: "w-1", amount_ml: 250, consumed_date: "2026-12-08" },
    { id: -6, client_request_id: "w-offline-2", amount_ml: 500, consumed_date: "2026-12-08" }
  ];
  const mergedWater = mergeWaterEntryLists(serverWater, localWater);
  assert.equal(mergedWater.length, 2);
  assert.equal(mergedWater[0].id, 101);
  assert.equal(mergedWater[1].client_request_id, "w-offline-2");

  const serverWeight = [{ id: 11, recorded_date: "2026-12-07", recorded_time: "08:00", weight_kg: 68.5 }];
  const localWeight = [
    { id: -1, recorded_date: "2026-12-07", recorded_time: "08:00", weight_kg: 68.5 },
    { id: -2, client_request_id: "wt-offline", recorded_date: "2026-12-08", recorded_time: "07:30", weight_kg: 68.2 }
  ];
  const mergedWeight = mergeWeightEntryLists(serverWeight, localWeight);
  assert.equal(mergedWeight.length, 2);
  assert.equal(mergedWeight[1].weight_kg, 68.2);

  const serverFavs = [{ id: 55, food_key: "indian_db:INDB_ASC146", food_name: "Dosa", source_type: "indian_db" }];
  const localFavs = [
    { id: -3, food_key: "indian_db:INDB_ASC146", food_name: "Dosa", source_type: "indian_db" },
    { id: -4, food_key: "indian_db:INDB_ASC474", food_name: "Dhokla", source_type: "indian_db" }
  ];
  const mergedFavs = mergeFavoriteFoodLists(serverFavs, localFavs);
  assert.equal(mergedFavs.length, 2);
  assert.equal(mergedFavs[1].food_name, "Dhokla");

  const serverCustom = [{ id: 70, client_request_id: "cf-1", food_name: "Home Khichdi" }];
  const localCustom = [
    { id: -8, client_request_id: "cf-1", food_name: "Home Khichdi" },
    { id: -9, client_request_id: "cf-offline", food_name: "Protein Chilla" }
  ];
  const mergedCustom = mergeCustomFoodLists(serverCustom, localCustom);
  assert.equal(mergedCustom.length, 2);
  assert.equal(mergedCustom[1].food_name, "Protein Chilla");

  // Existing diary & scan mergers still behave idempotently
  assert.equal(
    mergeDiaryEntryLists([{ id: 1, client_request_id: "d-1" }], [{ id: -1, client_request_id: "d-1" }]).length,
    1
  );
  assert.equal(
    mergeScanHistoryLists([{ id: 2, client_request_id: "s-1" }], [{ id: -2, client_request_id: "s-1" }]).length,
    1
  );
});

test("Stage 2.55 (2): Offline store allocates unique non-colliding negative IDs across water, weight, favorites, custom foods, diary & scans", async () => {
  const storage = createMemoryStorage();
  const uid = 9;
  const seed = await loadTrackingSnapshot(uid, storage);
  seed.waterEntries = [{ id: -1, client_request_id: "seed-w", amount_ml: 200, consumed_date: "2026-12-08" }];
  seed.weightEntries = [{ id: -2, recorded_date: "2026-12-07", recorded_time: "08:00", weight_kg: 69 }];
  seed.nextLocalId = 1; // Intentionally behind existing negative IDs (e.g. post partial sync)
  await saveTrackingSnapshot(seed, uid, storage);

  await addLocalDiaryRecord({ client_request_id: "d-a", food_name: "Idli", calories_kcal: 150 }, uid, storage);
  await addLocalWaterRecord({ client_request_id: "w-b", amount_ml: 300, consumed_date: "2026-12-08" }, uid, storage);
  await addLocalWeightRecord({ recorded_date: "2026-12-08", recorded_time: "08:15", weight_kg: 68.7 }, uid, storage);
  await toggleLocalFavoriteRecord({ food_key: "k1", food_name: "Poha", source_type: "indian_db" }, false, null, uid, storage);
  await addLocalCustomFoodRecord({ client_request_id: "cf-x", food_name: "Oats Chilla" }, uid, storage);
  await addLocalScanHistoryRecord({ client_request_id: "sc-x", scan_type: "barcode", barcode: "8901" }, uid, storage);

  const finalSnap = await loadTrackingSnapshot(uid, storage);
  const allNegIds = [
    ...finalSnap.diaryEntries,
    ...finalSnap.waterEntries,
    ...finalSnap.weightEntries,
    ...finalSnap.favoriteFoods,
    ...finalSnap.customFoods,
    ...finalSnap.scanHistory
  ]
    .map((x) => x.id)
    .filter((id) => typeof id === "number" && id < 0);

  assert.equal(new Set(allNegIds).size, allNegIds.length, "All offline negative IDs must remain strictly unique");
});

test("Stage 2.55 (3): Daily nutrition totals remain consistent after add and delete offline without drift", async () => {
  const storage = createMemoryStorage();
  const today = todayIsoDate();

  const { entry: e1 } = await addLocalDiaryRecord(
    { food_name: "Poha", meal_type: "breakfast", consumed_date: today, calories_kcal: 250, protein_g: 6, carbs_g: 42, fat_g: 6, fiber_g: 3.5 },
    null,
    storage
  );
  await addLocalDiaryRecord(
    { food_name: "Dal", meal_type: "lunch", consumed_date: today, calories_kcal: 300, protein_g: 14, carbs_g: 40, fat_g: 8, fiber_g: null },
    null,
    storage
  );

  let snap = await loadTrackingSnapshot(null, storage);
  let dash = computeLocalDashboardSummary(snap.diaryEntries, {}, today, [], [], DEFAULT_NUTRITION_GOALS);
  assert.equal(dash.totals.calories_kcal, 550);
  assert.equal(dash.totals.protein_g, 20);
  assert.equal(dash.totals.fiber_g, 3.5);
  assert.equal(dash.progress.fiber_reported, true);

  snap = await deleteLocalDiaryRecord(e1.id, null, storage);
  dash = computeLocalDashboardSummary(snap.diaryEntries, {}, today, [], [], DEFAULT_NUTRITION_GOALS);
  assert.equal(dash.totals.calories_kcal, 300);
  assert.equal(dash.totals.protein_g, 14);
  assert.equal(dash.progress.fiber_reported, false);
  assert.equal(dash.reported_nutrient_entries.fiber_g, 0);
});

test("Stage 2.55 (4): Pav Bhaji resolves as matched_extension with offline/injected failing search reliably", async () => {
  const offlineSearch = (opts) => searchIndianFoods(opts, async () => { throw new Error("network down"); });
  const res = await resolveNutritionForFoodClass("pav_bhaji", offlineSearch, {
    useExtension: true,
    includeCalculatedEstimates: true
  });
  assert.equal(res.found, true);
  assert.equal(res.food.id, "RECOG_EXT_PAV_BHAJI");
  assert.equal(res.resolutionStatus, "matched_extension");
  assert.equal(res.food.nutritionStatus, "verified");
});

test("Stage 2.55 (5): App.js sync merge handlers, stale-search race guard, quick-save double-tap guard & 4-tab nav intact", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(appSrc, /mergeWaterEntryLists/);
  assert.match(appSrc, /mergeWeightEntryLists/);
  assert.match(appSrc, /mergeFavoriteFoodLists/);
  assert.match(appSrc, /mergeCustomFoodLists/);
  assert.match(appSrc, /indianSearchSeqRef/);
  assert.match(appSrc, /if \(!selectedProduct \|\| savingScannedProduct\) return;/);

  // Approved 4-item navigation & no Diary label regression
  assert.match(appSrc, />Home</);
  assert.match(appSrc, />Scan</);
  assert.match(appSrc, />Daily Nutrition</);
  assert.match(appSrc, />Profile</);
  assert.doesNotMatch(appSrc, />Diary</);
});
