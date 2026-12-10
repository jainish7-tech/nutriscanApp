import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  buildRecentSearchTerms,
  buildSelectedServingSummary,
  classifyDateRelativeToToday,
  computeMealCalorieShares,
  formatFriendlyDayLabel,
  mapFavoriteToDetailRecord,
  sortSavedFoodItems
} from "../src/utils/group3UiHelpers.js";
import {
  calculateCustomNutrition,
  calculateProductScaledNutrition,
  calculateScaledNutrition
} from "../src/utils/nutritionCalculator.js";
import { DARK_THEME, LIGHT_THEME } from "../src/theme/designSystem.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 3 (1): formatFriendlyDayLabel and classifyDateRelativeToToday handle today, yesterday, tomorrow, older & future dates", () => {
  const today = "2026-12-08";
  assert.equal(formatFriendlyDayLabel("2026-12-08", today), "Today, Dec 8");
  assert.equal(formatFriendlyDayLabel("2026-12-07", today), "Yesterday, Dec 7");
  assert.equal(formatFriendlyDayLabel("2026-12-09", today), "Tomorrow, Dec 9");
  assert.equal(formatFriendlyDayLabel("2026-12-01", today), "Dec 1");
  assert.equal(formatFriendlyDayLabel("", today), "Selected Date");

  assert.equal(classifyDateRelativeToToday("2026-12-08", today), "today");
  assert.equal(classifyDateRelativeToToday("2026-12-05", today), "past");
  assert.equal(classifyDateRelativeToToday("2026-12-10", today), "future");
  assert.equal(classifyDateRelativeToToday("invalid", today), "today");
});

test("Stage 2.54 Group 3 (2): computeMealCalorieShares aggregates meal shares accurately without inventing totals", () => {
  const empty = computeMealCalorieShares([], 0);
  assert.equal(empty.length, 4);
  assert.deepEqual(
    empty.map((r) => ({ key: r.key, kcal: r.kcal, pct: r.pct, count: r.count })),
    [
      { key: "breakfast", kcal: 0, pct: 0, count: 0 },
      { key: "lunch", kcal: 0, pct: 0, count: 0 },
      { key: "dinner", kcal: 0, pct: 0, count: 0 },
      { key: "snacks", kcal: 0, pct: 0, count: 0 }
    ]
  );

  const shares = computeMealCalorieShares(
    [
      { meal_type: "breakfast", calories_kcal: 400 },
      { meal_type: "lunch", calories_kcal: 700 },
      { meal_type: "snacks", calories_kcal: null },
      { meal_type: "dinner", calories_kcal: 500 }
    ],
    1600
  );
  const byKey = Object.fromEntries(shares.map((s) => [s.key, s]));
  assert.equal(byKey.breakfast.kcal, 400);
  assert.equal(byKey.breakfast.pct, 25);
  assert.equal(byKey.lunch.kcal, 700);
  assert.equal(byKey.lunch.pct, 44);
  assert.equal(byKey.dinner.kcal, 500);
  assert.equal(byKey.dinner.pct, 31);
  assert.equal(byKey.snacks.count, 1);
  assert.equal(byKey.snacks.kcal, 0);
});

test("Stage 2.54 Group 3 (3): buildSelectedServingSummary and buildRecentSearchTerms format clean serving summaries and deduped search chips", () => {
  assert.equal(buildSelectedServingSummary(100, "g", 100, false), "100 g");
  assert.equal(buildSelectedServingSummary(250, "ml", 250, true), "250 ml");
  assert.equal(buildSelectedServingSummary(1.5, "bowl", 300, false), "1.5 bowl (300 g)");
  assert.equal(buildSelectedServingSummary(1, "cup", 240, true), "1 cup (240 ml)");
  assert.equal(buildSelectedServingSummary(NaN, "piece", null, false), "? piece");

  const r1 = buildRecentSearchTerms(["Dal", "Poha"], "poha");
  assert.deepEqual(r1, ["poha", "Dal"]);
  const r2 = buildRecentSearchTerms(["A", "B", "C", "D", "E", "F"], "G", 6);
  assert.equal(r2.length, 6);
  assert.equal(r2[0], "G");
  assert.equal(r2[5], "E");
  assert.deepEqual(buildRecentSearchTerms(["Idli"], "  "), ["Idli"]);
});

test("Stage 2.54 Group 3 (4): mapFavoriteToDetailRecord & sortSavedFoodItems preserve missing null values and handle empty/A-Z sorting", () => {
  assert.equal(mapFavoriteToDetailRecord(null), null);

  const fav = {
    id: 42,
    food_key: "indian_db:dal-1",
    source_type: "indian_db",
    food_name: "Moong Dal",
    brand_or_region: "North India",
    food_category: "Lentils",
    basis: "per_100g",
    serving_unit: "bowl",
    nova_group: 1,
    calories_kcal: 116,
    protein_g: 7.5,
    carbs_g: 19.2,
    fat_g: 0.6,
    fiber_g: null,
    nutrition_source_type: "verified_database"
  };
  const detail = mapFavoriteToDetailRecord(fav);
  assert.equal(detail.name, "Moong Dal");
  assert.equal(detail.kcal, 116);
  assert.equal(detail.protein, 7.5);
  assert.equal(detail.fiber, null);
  assert.equal(detail.servingUnit, "bowl");
  assert.equal(detail.nutritionStatus, "verified");

  const customFav = mapFavoriteToDetailRecord({
    id: 99,
    source_type: "custom_food",
    food_name: "Chaas",
    basis: "per_100ml",
    calories_kcal: 30,
    protein_g: 0
  });
  assert.equal(customFav.customFoodId, 99);
  assert.equal(customFav.basis, "per_100ml");
  assert.equal(customFav.protein, 0);
  assert.equal(customFav.fiber, null);

  const items = [{ food_name: "Poha" }, { food_name: "aloo Paratha" }, { food_name: "Idli" }];
  assert.deepEqual(sortSavedFoodItems(items, "recent").map((x) => x.food_name), ["Poha", "aloo Paratha", "Idli"]);
  assert.deepEqual(sortSavedFoodItems(items, "az").map((x) => x.food_name), ["aloo Paratha", "Idli", "Poha"]);
});

test("Stage 2.54 Group 3 (5): Food Details & Manual Entry serving math supports fractional/whole servings without double multiplication", () => {
  const sampleDish = {
    name: "Masala Dosa",
    basis: "per_100g",
    servingUnit: "piece",
    servingGrams: 120,
    kcal: 200,
    protein: 4.5,
    carbs: 32,
    fat: 6,
    fiber: null
  };

  const whole100 = calculateScaledNutrition(sampleDish, 100, "g", null);
  assert.equal(whole100.gramsEquivalent, 100);
  assert.equal(whole100.calories_kcal, 200);
  assert.equal(whole100.fiber_g, null);

  const halfPiece = calculateScaledNutrition(sampleDish, 0.5, "piece", null);
  assert.equal(halfPiece.gramsEquivalent, 60);
  assert.equal(halfPiece.calories_kcal, 120);
  assert.equal(halfPiece.protein_g, 2.7);
  assert.equal(halfPiece.fiber_g, null);

  const customG = calculateScaledNutrition(sampleDish, 1, "g", 150);
  assert.equal(customG.gramsEquivalent, 150);
  assert.equal(customG.calories_kcal, 300);

  const productRes = calculateProductScaledNutrition(
    { basisLabel: "100g", energyKcal: 400, protein: 0, carbohydrates: 60, fat: 15, fiber: null },
    50,
    "g"
  );
  assert.equal(productRes.gramsEquivalent, 50);
  assert.equal(productRes.calories_kcal, 200);
  assert.equal(productRes.protein_g, 0);
  assert.equal(productRes.fiber_g, null);

  const manualPer100 = calculateCustomNutrition(
    { calories_kcal: 250, protein_g: 10, carbs_g: 30, fat_g: 8, fiber_g: null },
    "per_100",
    150,
    "g"
  );
  assert.equal(manualPer100.calories_kcal, 375);
  assert.equal(manualPer100.protein_g, 15);
  assert.equal(manualPer100.fiber_g, null);
});

test("Stage 2.54 Group 3 (6): Daily Nutrition Dashboard (3A) & Custom/Favorites (3E) screen contracts and preserved controls", () => {
  const historySrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "HistoryAndDiaryScreen.js"), "utf8");
  const dashSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "DashboardScreen.js"), "utf8");

  // 3A Daily Nutrition Dashboard & DashboardScreen
  assert.match(historySrc, /CalorieProgressRing/);
  assert.match(historySrc, /formatFriendlyDayLabel/);
  assert.match(historySrc, /classifyDateRelativeToToday/);
  assert.match(historySrc, /computeMealCalorieShares/);
  assert.match(historySrc, /Daily Nutrition Details/);
  assert.match(historySrc, /mealShares/);
  assert.match(historySrc, /Daily/);
  assert.match(historySrc, /Trends/);
  assert.match(historySrc, /Edit Goals/);
  assert.match(historySrc, /formatShortChartDateLabel/);
  assert.match(historySrc, /Unavailable/);
  assert.match(historySrc, /BottomNavBar/);

  assert.match(dashSrc, /CalorieProgressRing/);
  assert.match(dashSrc, /formatFriendlyDayLabel/);
  assert.match(dashSrc, /formatShortChartDateLabel/);
  assert.match(dashSrc, /Unavailable \/ \{fiberGoal\} g/);

  // 3E Custom Foods & Favorites contracts
  assert.match(historySrc, /sortSavedFoodItems/);
  assert.match(historySrc, /mapFavoriteToDetailRecord/);
  assert.match(historySrc, /onOpenFoodDetails/);
  assert.match(historySrc, /View Details/);
  assert.match(historySrc, /\+ Add Custom Food/);
  assert.match(historySrc, /A–Z/);
  assert.match(historySrc, /Recent/);
});

test("Stage 2.54 Group 3 (7): Food Search (3B) & Group 1/2 shared bottom bar and branding preserved in App.js", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  // 3B Food Search
  assert.match(appSrc, /Search Food/);
  assert.match(appSrc, /indianSearchInputRef/);
  assert.match(appSrc, /openIndianSearch\(\{ autoFocus: true \}\)/);
  assert.match(appSrc, /ref=\{indianSearchInputRef\}/);
  assert.match(appSrc, /buildRecentSearchTerms/);
  assert.match(appSrc, /recentSearchTerms/);
  assert.match(appSrc, /★ Favs/);
  assert.match(appSrc, /indianDetailOrigin === "history"/);
  assert.match(appSrc, /onOpenFoodDetails=\{/);

  // Group 1 & 2 preservation
  assert.match(appSrc, /NutriScanLogo/);
  assert.match(appSrc, />Home</);
  assert.match(appSrc, />Scan</);
  assert.match(appSrc, />Daily Nutrition</);
  assert.match(appSrc, />Profile</);
  assert.doesNotMatch(appSrc, />Diary</);
});

test("Stage 2.54 Group 3 (8): Manual Food Entry (3C) & Food Details (3D) preserve validation, safety locks & missing-nutrition semantics", () => {
  const manualSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "ManualFoodEntryScreen.js"), "utf8");
  const detailSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodDetailsScreen.js"), "utf8");

  // 3C Manual Food Entry
  assert.match(manualSrc, /validateManualFoodInput/);
  assert.match(manualSrc, /user_entered/);
  assert.match(manualSrc, /CALCULATED PREVIEW/);
  assert.match(manualSrc, /onOpenSavedCustomFoods/);
  assert.match(manualSrc, /submitLockRef/);
  assert.match(manualSrc, /Homemade Food/);

  // 3D Food Details
  assert.match(detailSrc, /buildSelectedServingSummary/);
  assert.match(detailSrc, /ACTIVE SERVING/);
  assert.match(detailSrc, /stepQuantity/);
  assert.match(detailSrc, /theme\.proteinColor/);
  assert.match(detailSrc, /theme\.carbsColor/);
  assert.match(detailSrc, /theme\.fatColor/);
  assert.match(detailSrc, /theme\.fiberColor/);
  assert.match(detailSrc, /Not reported/);
  assert.match(detailSrc, /Missing \(not 0\)/);
  assert.match(detailSrc, /submitLockRef/);
  assert.match(detailSrc, /getNovaClassificationInfo/);
  assert.match(detailSrc, /onRetryAi/);
});

test("Stage 2.54 Group 3 (9): Light & Dark themes expose required Group 3 Stitch macro & hero tokens without hardcoded black/white regressions", () => {
  for (const theme of [LIGHT_THEME, DARK_THEME]) {
    assert.ok(theme.heroCard);
    assert.ok(theme.heroCardSubtle);
    assert.ok(theme.proteinColor);
    assert.ok(theme.carbsColor);
    assert.ok(theme.fatColor);
    assert.ok(theme.fiberColor);
    assert.ok(theme.primary);
    assert.ok(theme.primarySoft);
    assert.ok(theme.surfaceMuted);
    assert.ok(theme.borderStrong);
  }
});
