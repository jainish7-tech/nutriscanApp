import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

import {
  DEFAULT_NUTRITION_GOALS,
  computeLocalDashboardSummary,
  computeNutrientProgress,
  computePeriodSummaryAndSeries,
  computeWaterProgress,
  computeWeightTrend,
  formatShortChartDateLabel,
  isDuplicateWeightEntry,
  normalizeWeightChartPoints,
  resolveEffectiveGoals,
  shiftIsoDate,
  validateNutritionGoals,
  validateWeightEntry
} from "../src/utils/nutritionCalculator.js";
import {
  addLocalCustomFoodRecord,
  addLocalDiaryRecord,
  addLocalWaterRecord,
  addLocalWeightRecord,
  deleteLocalDiaryRecord,
  deleteLocalWaterRecord,
  deleteLocalWeightRecord,
  loadTrackingSnapshot,
  saveLocalGoals,
  toggleLocalFavoriteRecord,
  updateLocalDiaryRecord,
  updateLocalWaterRecord,
  updateLocalWeightRecord
} from "../src/services/nutritionTrackingStore.v1.js";
import {
  getBaseDatabaseRecordCount,
  getUnifiedOfflineFoodsCount,
  searchIndianFoods
} from "../src/services/indianFoodService.js";
import { MODEL_CLASSES } from "../src/utils/foodImagePreprocess.js";
import { predictNovaFromIngredients } from "../src/services/foodApi.js";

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

test("Stage 2.51: daily nutrition goals validation, missing profile handling & never silently overwriting user-saved goals", async () => {
  const valid = validateNutritionGoals({
    calories_kcal: 2250,
    protein_g: 135,
    carbs_g: 260,
    fat_g: 70,
    fiber_g: 34,
    water_ml: 2500
  });
  assert.equal(valid.valid, true);
  assert.equal(valid.goals.fiber_g, 34);

  const outOfBounds = validateNutritionGoals({
    calories_kcal: 400,
    protein_g: 100,
    carbs_g: 250,
    fat_g: 65,
    fiber_g: 30,
    water_ml: 2000
  });
  assert.equal(outOfBounds.valid, false);
  assert.match(outOfBounds.error, /800/);

  const fiberBounds = validateNutritionGoals({
    calories_kcal: 2000,
    protein_g: 100,
    carbs_g: 250,
    fat_g: 65,
    fiber_g: 2,
    water_ml: 2000
  });
  assert.equal(fiberBounds.valid, false);
  assert.match(fiberBounds.error, /Fibre/i);

  // Incomplete / empty profile resolves safely to defaults without crashing
  const fallbackFromNull = resolveEffectiveGoals(null, null);
  assert.deepEqual(fallbackFromNull, DEFAULT_NUTRITION_GOALS);

  // User-saved custom goals must take precedence over profile/server defaults
  const storage = createMemoryStorage();
  await saveLocalGoals({ calories_kcal: 1850, protein_g: 120, fiber_g: 38, water_ml: 2750 }, 42, storage);
  const reloaded = await loadTrackingSnapshot(42, storage);
  assert.equal(reloaded.hasCustomSavedGoals, true);
  const resolved = resolveEffectiveGoals(reloaded.goals, {
    daily_calorie_goal: 2400,
    protein_goal_g: 90,
    daily_water_goal_ml: 2000
  });
  assert.equal(resolved.calories_kcal, 1850);
  assert.equal(resolved.protein_g, 120);
  assert.equal(resolved.fiber_g, 38);
  assert.equal(resolved.water_ml, 2750);
});

test("Stage 2.51: diary add, edit, delete & exceeded vs remaining calorie bars + missing nutrient safety", async () => {
  const storage = createMemoryStorage();
  const d = "2026-12-08";

  const add1 = await addLocalDiaryRecord(
    {
      client_request_id: "d1",
      meal_type: "breakfast",
      consumed_date: d,
      food_name: "Poha",
      calories_kcal: 280,
      protein_g: 6,
      carbs_g: 48,
      fat_g: 7,
      fiber_g: null // intentionally missing nutrient
    },
    null,
    storage
  );
  const add2 = await addLocalDiaryRecord(
    {
      client_request_id: "d2",
      meal_type: "lunch",
      consumed_date: d,
      food_name: "Dal Rice & Curd",
      calories_kcal: 550,
      protein_g: 20,
      carbs_g: 85,
      fat_g: 12,
      fiber_g: null // intentionally missing across all entries
    },
    null,
    storage
  );

  // Save goals to 700 kcal to explicitly test exceeded goal clamping
  const goalSnap = await saveLocalGoals(
    { calories_kcal: 700, protein_g: 40, carbs_g: 120, fat_g: 30, fiber_g: 25, water_ml: 2000 },
    null,
    storage
  );

  const summaryExceeded = computeLocalDashboardSummary(
    goalSnap.diaryEntries,
    {},
    d,
    goalSnap.waterEntries,
    goalSnap.weightEntries,
    goalSnap.goals
  );
  assert.equal(summaryExceeded.totals.calories_kcal, 830);
  assert.equal(summaryExceeded.progress.calories_remaining_clamped, 0);
  assert.equal(summaryExceeded.progress.calories_exceeded_by, 130);
  assert.ok(summaryExceeded.progress.calories_pct > 100);
  assert.equal(summaryExceeded.reported_nutrient_entries.fiber_g, 0);

  // Missing nutrient progress helper preserves unavailable flag instead of verified 0
  const missingFiber = computeNutrientProgress(0, 25, false);
  assert.equal(missingFiber.isReported, false);
  assert.equal(missingFiber.barPct, 0);

  // Edit entry 2 calories down -> remaining becomes positive cleanly
  await updateLocalDiaryRecord(add2.entry.id, { calories_kcal: 220, fiber_g: 9 }, null, storage);
  const afterEditSnap = await loadTrackingSnapshot(null, storage);
  const summaryAfterEdit = computeLocalDashboardSummary(afterEditSnap.diaryEntries, {}, d, [], [], afterEditSnap.goals);
  assert.equal(summaryAfterEdit.totals.calories_kcal, 500);
  assert.equal(summaryAfterEdit.progress.calories_remaining_clamped, 200);
  assert.equal(summaryAfterEdit.progress.calories_exceeded_by, 0);
  assert.equal(summaryAfterEdit.reported_nutrient_entries.fiber_g, 1);

  // Delete entry 1 -> only entry 2 remains
  const afterDeleteSnap = await deleteLocalDiaryRecord(add1.entry.id, null, storage);
  const summaryAfterDelete = computeLocalDashboardSummary(afterDeleteSnap.diaryEntries, {}, d, [], [], afterDeleteSnap.goals);
  assert.equal(summaryAfterDelete.entry_count, 1);
  assert.equal(summaryAfterDelete.totals.calories_kcal, 220);
});

test("Stage 2.51: water presets, date isolation, remove/edit & separation from food calories", async () => {
  const storage = createMemoryStorage();
  const today = "2026-12-08";
  const yesterday = "2026-12-07";

  const w1 = await addLocalWaterRecord({ consumed_date: today, amount_ml: 100 }, null, storage);
  await addLocalWaterRecord({ consumed_date: today, amount_ml: 200 }, null, storage);
  await addLocalWaterRecord({ consumed_date: today, amount_ml: 250 }, null, storage);
  await addLocalWaterRecord({ consumed_date: today, amount_ml: 500 }, null, storage);
  await addLocalWaterRecord({ consumed_date: yesterday, amount_ml: 1500 }, null, storage);

  let snap = await loadTrackingSnapshot(null, storage);
  let todayWater = computeWaterProgress(snap.waterEntries, 1000, today);
  assert.equal(todayWater.total_ml, 1050);
  assert.equal(todayWater.remaining_ml, 0);
  assert.equal(todayWater.exceeded_ml, 50);
  assert.equal(todayWater.bar_pct, 100);
  assert.equal(todayWater.entries.length, 4);

  // Remove the 100 ml entry
  await deleteLocalWaterRecord(w1.entry.id, null, storage);
  snap = await loadTrackingSnapshot(null, storage);
  todayWater = computeWaterProgress(snap.waterEntries, 1000, today);
  assert.equal(todayWater.total_ml, 950);
  assert.equal(todayWater.remaining_ml, 50);
  assert.equal(todayWater.exceeded_ml, 0);

  // Food calories remain unaffected (0 kcal even with 950 ml + 1500 ml water logged)
  const summary = computeLocalDashboardSummary(snap.diaryEntries, {}, today, snap.waterEntries, [], snap.goals);
  assert.equal(summary.totals.calories_kcal, 0);
  assert.equal(summary.water_summary.total_ml, 950);

  // Update yesterday water entry cleanly and confirm isolation
  const yEntry = snap.waterEntries.find((w) => w.consumed_date === yesterday);
  await updateLocalWaterRecord(yEntry.id, { amount_ml: 300 }, null, storage);
  snap = await loadTrackingSnapshot(null, storage);
  const yWater = computeWaterProgress(snap.waterEntries, 2000, yesterday);
  assert.equal(yWater.total_ml, 300);
  assert.equal(computeWaterProgress(snap.waterEntries, 1000, today).total_ml, 950);
});

test("Stage 2.51: weight validation, duplicate guard, edit/delete, previous-entry diff & history points", async () => {
  const storage = createMemoryStorage();
  assert.equal(validateWeightEntry(12, "2026-12-08").valid, false);
  assert.equal(validateWeightEntry(380, "2026-12-08").valid, false);
  assert.equal(validateWeightEntry(74.4, "2026-12-08").valid, true);

  const r1 = await addLocalWeightRecord(
    { recorded_date: "2026-12-01", recorded_time: "07:30", weight_kg: 76.0 },
    null,
    storage
  );
  const r2 = await addLocalWeightRecord(
    { recorded_date: "2026-12-08", recorded_time: "07:30", weight_kg: 74.8 },
    null,
    storage
  );
  assert.equal(r1.created, true);
  assert.equal(r2.created, true);

  // Accidental duplicate prevention
  const dupAttempt = await addLocalWeightRecord(
    { recorded_date: "2026-12-08", recorded_time: "07:30", weight_kg: 74.8 },
    null,
    storage
  );
  assert.equal(dupAttempt.duplicate, true);
  assert.equal(isDuplicateWeightEntry(dupAttempt.snapshot.weightEntries, { recorded_date: "2026-12-08", recorded_time: "07:30", weight_kg: 74.8 }), true);

  let snap = await loadTrackingSnapshot(null, storage);
  let trend = computeWeightTrend(snap.weightEntries);
  assert.equal(trend.entries.length, 2);
  assert.equal(trend.latest.weight_kg, 74.8);
  assert.equal(trend.previous.weight_kg, 76.0);
  assert.equal(trend.change_from_previous_kg, -1.2);
  assert.equal(trend.weekly_points.length, 1);
  assert.equal(trend.monthly_points.length, 2);

  await updateLocalWeightRecord(r2.entry.id, { weight_kg: 75.0 }, null, storage);
  snap = await loadTrackingSnapshot(null, storage);
  trend = computeWeightTrend(snap.weightEntries);
  assert.equal(trend.latest.weight_kg, 75.0);
  assert.equal(trend.change_from_previous_kg, -1.0);

  await deleteLocalWeightRecord(r1.entry.id, null, storage);
  snap = await loadTrackingSnapshot(null, storage);
  trend = computeWeightTrend(snap.weightEntries);
  assert.equal(trend.entries.length, 1);
  assert.equal(trend.change_from_previous_kg, null);
});

test("Stage 2.51: weekly & monthly summaries exclude empty days from averages and build all 4 chart series", () => {
  const endDate = "2026-12-08";
  const d1 = shiftIsoDate(endDate, -1); // 2026-12-07
  const d15 = shiftIsoDate(endDate, -15); // inside 30d window, outside 7d window

  const diary = [
    { id: 1, consumed_date: endDate, food_name: "Idli", calories_kcal: 400, protein_g: 15, carbs_g: 70, fat_g: 5, fiber_g: 6 },
    { id: 2, consumed_date: endDate, food_name: "Paneer Bowl", calories_kcal: 800, protein_g: 45, carbs_g: 40, fat_g: 45, fiber_g: 8 },
    { id: 3, consumed_date: d1, food_name: "Dal Khichdi", calories_kcal: 600, protein_g: 20, carbs_g: 90, fat_g: 14, fiber_g: 10 },
    { id: 4, consumed_date: d15, food_name: "Rajma Chawal", calories_kcal: 900, protein_g: 30, carbs_g: 140, fat_g: 18, fiber_g: 14 }
  ];
  const water = [
    { id: 1, consumed_date: endDate, amount_ml: 2000 },
    { id: 2, consumed_date: d1, amount_ml: 1600 }
  ];
  const weight = [
    { id: 1, recorded_date: d15, recorded_time: "08:00", weight_kg: 76.5 },
    { id: 2, recorded_date: endDate, recorded_time: "08:00", weight_kg: 75.2 }
  ];

  const weekly = computePeriodSummaryAndSeries(diary, water, weight, { endDate, period: "weekly", goals: DEFAULT_NUTRITION_GOALS });
  assert.equal(weekly.logged_days, 2); // Only active logged days count in 7d window!
  assert.equal(weekly.total_days, 7);
  assert.equal(weekly.totals.calories_kcal, 1800); // 1200 + 600
  assert.equal(weekly.averages_per_logged_day.calories_kcal, 900); // 1800 / 2 (NOT 1800 / 7!)
  assert.equal(weekly.averages_per_logged_day.protein_g, 40); // (60 + 20) / 2
  assert.equal(weekly.averages_per_logged_day.fiber_g, 12); // (14 + 10) / 2
  assert.equal(weekly.water_summary.days_logged, 2);
  assert.equal(weekly.water_summary.avg_per_water_day_ml, 1800); // (2000 + 1600) / 2
  assert.equal(weekly.daily_series.length, 7);
  assert.equal(weekly.weight_series.length, 1);

  const monthly = computePeriodSummaryAndSeries(diary, water, weight, { endDate, period: "monthly", goals: DEFAULT_NUTRITION_GOALS });
  assert.equal(monthly.logged_days, 3);
  assert.equal(monthly.total_days, 30);
  assert.equal(monthly.totals.calories_kcal, 2700);
  assert.equal(monthly.averages_per_logged_day.calories_kcal, 900);
  assert.equal(monthly.weight_trend.change_kg, -1.3);
  assert.equal(monthly.weight_series.length, 2);
  assert.equal(monthly.daily_series.length, 30);
});

test("Stage 2.51: offline snapshot persists goals, diary, water, weight, favorites & custom foods across restart", async () => {
  const storage = createMemoryStorage();
  await saveLocalGoals({ calories_kcal: 2150, protein_g: 115, carbs_g: 240, fat_g: 60, fiber_g: 32, water_ml: 2400 }, 99, storage);
  await addLocalDiaryRecord({ consumed_date: "2026-12-08", food_name: "Masala Dosa", calories_kcal: 380, protein_g: 8, carbs_g: 56, fat_g: 13, fiber_g: 4 }, 99, storage);
  await addLocalWaterRecord({ consumed_date: "2026-12-08", amount_ml: 500 }, 99, storage);
  await addLocalWeightRecord({ recorded_date: "2026-12-08", weight_kg: 72.4 }, 99, storage);
  await toggleLocalFavoriteRecord({ food_key: "indian_db:dosa", food_name: "Masala Dosa", calories_kcal: 380 }, false, null, 99, storage);
  await addLocalCustomFoodRecord({ food_name: "Homemade Khakhra", calories_kcal: 420 }, 99, storage);

  // Simulate cold restart by reading fresh snapshot from same AsyncStorage backend
  const restarted = await loadTrackingSnapshot(99, storage);
  assert.equal(restarted.goals.calories_kcal, 2150);
  assert.equal(restarted.goals.fiber_g, 32);
  assert.equal(restarted.diaryEntries.length, 1);
  assert.equal(restarted.waterEntries.length, 1);
  assert.equal(restarted.weightEntries.length, 1);
  assert.equal(restarted.favoriteFoods.length, 1);
  assert.equal(restarted.customFoods.length, 1);
});

test("Stage 2.51: UI integration, 4-tab Daily Nutrition bottom nav & Stage 2.50 / AI / Core DB preservation", async () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const historySrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryAndDiaryScreen.js"), "utf8");
  const waterWeightSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/WaterWeightScreen.js"), "utf8");
  const reportsSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/ReportsScreen.js"), "utf8");

  // Exact bottom nav preservation: Home, Scan, Daily Nutrition, Profile (never Diary)
  assert.match(appSrc, />\s*Home\s*</);
  assert.match(appSrc, />\s*Scan\s*</);
  assert.match(appSrc, />\s*Daily Nutrition\s*</);
  assert.match(appSrc, />\s*Profile\s*</);
  assert.doesNotMatch(appSrc, />\s*Diary\s*</);

  // Home card displays remaining kcal, protein progress, and water progress
  assert.match(appSrc, /TODAY&apos;S NUTRITION/);
  assert.match(appSrc, /kcal remaining/);
  assert.match(appSrc, /over target/);

  // HistoryAndDiaryScreen includes Daily Dashboard, Trends tab, Edit Goals & quick water presets
  assert.match(historySrc, /Daily/);
  assert.match(historySrc, /Trends/);
  assert.match(historySrc, /Edit Goals/);
  assert.match(waterWeightSrc, /100, 200, 250, 500/);
  assert.match(reportsSrc, /Weight/);

  // Protected Core DB & Unified 8,773 food DB untouched
  const corePath = path.join(APP_ROOT, "src/data/indianFoodsCore.json");
  const coreHash = crypto.createHash("sha256").update(fs.readFileSync(corePath)).digest("hex");
  assert.equal(coreHash, "b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987");
  assert.equal(getBaseDatabaseRecordCount(), 8768);
  assert.equal(getUnifiedOfflineFoodsCount(), 8773);

  const searchRes = await searchIndianFoods({ q: "paneer butter masala", limit: 10 });
  assert.ok(searchRes.results.length >= 1);

  // Active 15-class AI model & NOVA API client untouched
  assert.equal(MODEL_CLASSES.length, 15);
  const nova = await predictNovaFromIngredients(
    "sugar, palm oil, emulsifier (E322), artificial flavour",
    async () => ({ ok: true, status: 200, text: async () => JSON.stringify({ nova_group: 4 }) }),
    "http://localhost:8000"
  );
  assert.equal(nova.ok, true);
  assert.equal(nova.novaGroup, 4);
});

test("Stage 2.51 Weight render regression: reproduces undefined pt.date.slice(5) & validates safe handling across empty/incomplete/edited records", async () => {
  // 1. Reproduce original condition: weight chart points emitted from recorded_date without .date, plus undefined/null dates
  const trend = computeWeightTrend([
    { id: 1, recorded_date: "2026-12-06", recorded_time: "08:00", weight_kg: 74.2 },
    { id: 2, recorded_date: "2026-12-08", recorded_time: "08:00", weight_kg: 73.6 }
  ]);
  assert.equal(trend.weekly_points.length, 2);
  assert.equal(trend.weekly_points[0].date, "2026-12-06");
  assert.equal(trend.weekly_points[0].recorded_date, "2026-12-06");
  assert.equal(trend.weekly_points[1].date, "2026-12-08");

  // 2. Directly test chart normalization on points missing `date` completely (original WaterWeightScreen:562 failure case)
  const legacyRecordedOnly = [
    { id: 10, recorded_date: "2026-12-07", weight_kg: 71.5 },
    { id: 11, date: undefined, recorded_date: null, weight_kg: 71.0 },
    { id: 12, date: "", weight_kg: 70.8 },
    { id: 13, date: "invalid", weight_kg: 70.5 },
    null,
    { id: 14, date: "2026-12-08", weight_kg: null },
    { id: 15, date: "2026-12-08", weight_kg: "NaN" }
  ];
  const normalized = normalizeWeightChartPoints(legacyRecordedOnly);
  assert.equal(normalized.length, 4);
  assert.equal(normalized[0].label, "12-07");
  assert.equal(normalized[1].date, null);
  assert.equal(normalized[1].label, "—");
  assert.equal(normalized[2].label, "—");
  assert.equal(normalized[3].label, "—");

  // 3. Date helper never crashes on undefined, null, empty strings, short strings, or objects without .date
  assert.equal(formatShortChartDateLabel(undefined), "—");
  assert.equal(formatShortChartDateLabel(null), "—");
  assert.equal(formatShortChartDateLabel(""), "—");
  assert.equal(formatShortChartDateLabel("2026-12-08"), "12-08");
  assert.equal(formatShortChartDateLabel({ recorded_date: "2026-12-08" }), "12-08");
  assert.equal(formatShortChartDateLabel({}), "—");

  // 4. Empty & incomplete weight history produces safe non-NaN state and empty chart series without inventing dates
  const emptyTrend = computeWeightTrend([]);
  assert.equal(emptyTrend.entries.length, 0);
  assert.equal(emptyTrend.weekly_points.length, 0);
  assert.equal(emptyTrend.latest_kg, null);

  const mixedIncomplete = computeWeightTrend([
    null,
    { id: 1, recorded_date: null, weight_kg: null },
    { id: 2, recorded_date: "", weight_kg: "bad" },
    { id: 3, recorded_date: null, weight_kg: 68.4 }
  ]);
  assert.equal(mixedIncomplete.count, 1);
  assert.equal(mixedIncomplete.latest_kg, 68.4);
  assert.equal(mixedIncomplete.latest_date, null);
  assert.equal(mixedIncomplete.weekly_points[0].date, null);
  assert.equal(formatShortChartDateLabel(mixedIncomplete.weekly_points[0]), "—");

  // 5. Full lifecycle: empty -> add -> add second date -> edit -> delete -> restart persistence
  const storage = createMemoryStorage();
  const s0 = await loadTrackingSnapshot(null, storage);
  assert.equal(computeWeightTrend(s0.weightEntries).weekly_points.length, 0);
  const a1 = await addLocalWeightRecord({ recorded_date: "2026-12-06", recorded_time: "07:30", weight_kg: 75.2 }, null, storage);
  const a2 = await addLocalWeightRecord({ recorded_date: "2026-12-08", recorded_time: "07:30", weight_kg: 74.6 }, null, storage);
  await updateLocalWeightRecord(a2.entry.id, { weight_kg: 74.4 }, null, storage);
  await deleteLocalWeightRecord(a1.entry.id, null, storage);
  const afterRestart = await loadTrackingSnapshot(null, storage);
  const restartTrend = computeWeightTrend(afterRestart.weightEntries);
  assert.equal(restartTrend.entries.length, 1);
  assert.equal(restartTrend.latest_kg, 74.4);
  assert.equal(restartTrend.weekly_points[0].date, "2026-12-08");

  // 6. Verify no unsafe raw `.date.slice(` remains in chart screens
  for (const relPath of [
    "src/screens/WaterWeightScreen.js",
    "src/screens/DashboardScreen.js",
    "src/screens/HistoryAndDiaryScreen.js",
    "src/screens/ReportsScreen.js"
  ]) {
    const src = fs.readFileSync(path.join(APP_ROOT, relPath), "utf8");
    assert.equal(/\.\s*date\.slice\s*\(/.test(src), false, `Unsafe .date.slice() still present in ${relPath}`);
    assert.match(src, /formatShortChartDateLabel/);
  }
});
