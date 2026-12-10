import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { buildInputStyle, cardShadowStyle, getTheme } from "../src/theme/designSystem.js";
import {
  MEAL_TYPES,
  calculateCustomNutrition,
  calculateMacroSplitPercentages,
  calculateProductScaledNutrition,
  calculateScaledNutrition,
  computeLocalDashboardSummary,
  computeWaterProgress,
  computeWeightTrend,
  formatFriendlyDate
} from "../src/utils/nutritionCalculator.js";
import {
  addCustomFood,
  addFavoriteFood,
  addWaterEntry,
  addWeightEntry,
  deleteCustomFood,
  deleteWaterEntry,
  deleteWeightEntry,
  editWaterEntry,
  editWeightEntry,
  fetchNutritionGoals,
  fetchNutritionReport,
  removeFavoriteFood,
  updateNutritionGoals
} from "../src/services/userApi.js";

test("Phase 9 Design System supports light & dark themes with complete macro/water tokens", () => {
  const light = getTheme("light");
  const dark = getTheme("dark");
  for (const t of [light, dark]) {
    assert.ok(t.proteinColor && t.carbsColor && t.fatColor && t.waterColor && t.waterBg);
    assert.ok(t.statusBarStyle === "dark-content" || t.statusBarStyle === "light-content");
    const inp = buildInputStyle(t);
    assert.equal(inp.backgroundColor, t.inputBg);
    assert.equal(inp.color, t.text);
  }
  assert.equal(cardShadowStyle(dark).elevation, 0);
  assert.ok(cardShadowStyle(light).elevation > 0);
});

test("Food Details calculations distinguish zero from missing and scale 100g, 100ml & servings", () => {
  const scaledProd = calculateProductScaledNutrition(
    {
      energyKcal: 250,
      protein: 0, // declared 0g protein must stay 0!
      carbohydrates: 40,
      fat: 10,
      fiber: null, // missing fiber must stay null!
      sugars: 12,
      saturatedFat: 4,
      sodium: 0.4 // 400 mg per 100g
    },
    150,
    "ml"
  );
  assert.equal(scaledProd.gramsEquivalent, 150);
  assert.equal(scaledProd.calories_kcal, 375);
  assert.equal(scaledProd.protein_g, 0);
  assert.equal(scaledProd.fiber_g, null);
  assert.equal(scaledProd.sugars_g, 18);
  assert.equal(scaledProd.sodium_mg, 600);

  const indb = { kcal: 140, protein: 5, carbs: 20, fat: 4, fiber: 3, servingUnit: "bowl", servingKcal: 280 };
  const bowlScaled = calculateScaledNutrition(indb, 2, "bowl");
  assert.equal(bowlScaled.gramsEquivalent, 400);
  assert.equal(bowlScaled.calories_kcal, 560);
  assert.equal(bowlScaled.fiber_g, 12);
});

test("Diary meal categorization, macro splits, water progress & weight trend accuracy", () => {
  assert.deepEqual(
    MEAL_TYPES.map((m) => m.key),
    ["breakfast", "lunch", "dinner", "snacks"]
  );

  const summary = computeLocalDashboardSummary(
    [
      { consumed_date: "2026-12-05", meal_type: "breakfast", calories_kcal: 300, protein_g: 15, carbs_g: 40, fat_g: 8 },
      { consumed_date: "2026-12-05", meal_type: "dinner", calories_kcal: 500, protein_g: 25, carbs_g: 60, fat_g: 16 }
    ],
    { daily_calorie_goal: 2000 },
    "2026-12-05"
  );
  assert.equal(summary.meals.breakfast.calories_kcal, 300);
  assert.equal(summary.meals.dinner.calories_kcal, 500);
  assert.equal(summary.meals.lunch.entry_count, 0);
  assert.equal(summary.totals.calories_kcal, 800);

  const split = calculateMacroSplitPercentages({ protein_g: 25, carbs_g: 50, fat_g: 20 });
  // P=100, C=200, F=180 -> 480 kcal
  assert.equal(split.macro_calories_kcal, 480);
  assert.ok(Math.abs(split.protein_pct + split.carbs_pct + split.fat_pct - 100) < 0.2);

  const wp = computeWaterProgress([{ amount_ml: 250 }, { amount_ml: 500 }], 2000);
  assert.equal(wp.total_ml, 750);
  assert.equal(wp.progress_pct, 37.5);
  assert.equal(wp.remaining_ml, 1250);

  const wt = computeWeightTrend([
    { recorded_date: "2026-12-01", recorded_time: "08:00", weight_kg: 72.0 },
    { recorded_date: "2026-12-05", recorded_time: "08:00", weight_kg: 70.6 }
  ]);
  assert.equal(wt.latest_kg, 70.6);
  assert.equal(wt.change_kg, -1.4);
  assert.ok(formatFriendlyDate("2026-12-05").includes("2026"));
});

test("Custom nutrition helper preserves 0, rejects negatives cleanly, and auto-scales per_100", () => {
  const zeroEntry = calculateCustomNutrition(
    { calories_kcal: 0, protein_g: 0, carbs_g: "", fat_g: -1 },
    "per_portion",
    1,
    "serving"
  );
  assert.equal(zeroEntry.calories_kcal, 0);
  assert.equal(zeroEntry.protein_g, 0);
  assert.equal(zeroEntry.carbs_g, null);
  assert.equal(zeroEntry.fat_g, null);

  const per100 = calculateCustomNutrition({ calories_kcal: 300, protein_g: 10 }, "per_100", 2, "bowl");
  assert.equal(per100.gramsEquivalent, 400);
  assert.equal(per100.calories_kcal, 1200);
  assert.equal(per100.protein_g, 40);
});

test("Phase 10 userApi endpoints enforce auth headers, request IDs, and route shapes", async () => {
  const calls = [];
  const mockFetch = async (url, init) => {
    calls.push({ url, method: init.method, headers: init.headers, body: init.body ? JSON.parse(init.body) : null });
    return { ok: true, status: 200, text: async () => JSON.stringify({ ok: true, entry: { id: 1 }, item: { id: 2 }, goals: {} }) };
  };
  const tok = "test_bearer_token_123456";
  const opts = { fetchImpl: mockFetch, baseUrl: "http://localhost:8000" };

  await addWaterEntry(tok, { consumed_date: "2026-12-05", consumed_time: "10:00", amount_ml: 250 }, opts);
  await editWaterEntry(tok, 1, { amount_ml: 300 }, opts);
  await deleteWaterEntry(tok, 1, opts);
  await addWeightEntry(tok, { recorded_date: "2026-12-05", recorded_time: "07:00", weight_kg: 70 }, opts);
  await editWeightEntry(tok, 1, { weight_kg: 69.8 }, opts);
  await deleteWeightEntry(tok, 1, opts);
  await fetchNutritionGoals(tok, opts);
  await updateNutritionGoals(tok, { daily_water_goal_ml: 2500 }, opts);
  await addFavoriteFood(tok, { source_type: "indian_db", food_name: "Poha" }, opts);
  await removeFavoriteFood(tok, 2, opts);
  await addCustomFood(tok, { food_name: "Homemade Chilla" }, opts);
  await deleteCustomFood(tok, 2, opts);
  await fetchNutritionReport(tok, "monthly", "2026-12-05", opts);

  assert.equal(calls.length, 13);
  for (const c of calls) {
    assert.equal(c.headers.Authorization, `Bearer ${tok}`);
  }
  assert.ok(calls[0].body.client_request_id);
  assert.ok(calls[3].body.client_request_id);
  assert.ok(calls[10].body.client_request_id);
  assert.match(calls[12].url, /\/reports\/summary\?period=monthly&date=2026-12-05$/);
});

test("All mobile screens use theme tokens, StatusBar, and preserve core navigation", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const files = [
    "App.js",
    "src/screens/FoodDetailsScreen.js",
    "src/screens/WaterWeightScreen.js",
    "src/screens/ReportsScreen.js",
    "src/screens/DashboardScreen.js",
    "src/screens/HistoryAndDiaryScreen.js",
    "src/screens/HealthProfileScreen.js",
    "src/screens/ManualFoodEntryScreen.js",
    "src/screens/AuthScreen.js",
    "src/screens/NovaGuideScreen.js"
  ];
  for (const rel of files) {
    const content = fs.readFileSync(path.join(root, rel), "utf8");
    assert.match(content, /StatusBar/, `${rel} must configure StatusBar`);
    assert.match(content, /theme\./, `${rel} must use theme tokens`);
  }

  const appSrc = fs.readFileSync(path.join(root, "App.js"), "utf8");
  for (const navLabel of ["Home", "Scan", "Daily Nutrition", "Profile"]) {
    assert.ok(appSrc.includes(`>${navLabel}<`), `Bottom navigation must preserve ${navLabel}`);
  }
});
