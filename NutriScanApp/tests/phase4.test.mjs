import test from "node:test";
import assert from "node:assert/strict";

import { getTheme } from "../src/theme/designSystem.js";
import {
  calculateCustomNutrition,
  calculateProfileMetrics,
  calculateScaledNutrition,
  computeLocalDashboardSummary,
  inferGramEquivalent
} from "../src/utils/nutritionCalculator.js";
import {
  addDiaryEntry,
  loadStoredSession,
  loginUser,
  logoutUser
} from "../src/services/userApi.js";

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

test("designSystem exports complete light and dark themes", () => {
  const light = getTheme("light");
  const dark = getTheme("dark");
  assert.equal(light.mode, "light");
  assert.equal(dark.mode, "dark");
  assert.equal(light.statusBarStyle, "dark-content");
  assert.equal(dark.statusBarStyle, "light-content");
  assert.notEqual(light.bg, dark.bg);
  assert.notEqual(light.surface, dark.surface);
  assert.notEqual(light.text, dark.text);
  assert.ok(light.primary && dark.primary && dark.primaryText);
});

test("calculateCustomNutrition handles per_portion vs per_100 scaling, zero, and missing null values", () => {
  const portionOnly = calculateCustomNutrition(
    { calories_kcal: 0, protein_g: 2.5, carbs_g: null, fat_g: "", sugars_g: -5 },
    "per_portion",
    1,
    "piece"
  );
  assert.equal(portionOnly.gramsEquivalent, 80);
  assert.equal(portionOnly.calories_kcal, 0);
  assert.equal(portionOnly.protein_g, 2.5);
  assert.equal(portionOnly.carbs_g, null);
  assert.equal(portionOnly.fat_g, null);
  assert.equal(portionOnly.sugars_g, null);

  const per100Scaled = calculateCustomNutrition(
    { calories_kcal: 450, protein_g: 8, carbs_g: 70, fat_g: 14, sodium_mg: 220 },
    "per_100",
    1,
    "piece"
  );
  assert.equal(per100Scaled.gramsEquivalent, 80);
  assert.equal(per100Scaled.calories_kcal, 360);
  assert.equal(per100Scaled.protein_g, 6.4);
  assert.equal(per100Scaled.carbs_g, 56);
  assert.equal(per100Scaled.fat_g, 11.2);
  assert.equal(per100Scaled.sodium_mg, 176);
  assert.equal(per100Scaled.fiber_g, null);
});

test("calculateScaledNutrition scales quantities accurately and preserves null missing nutrients", () => {
  const dal = {
    kcal: 120,
    protein: 6.4,
    carbs: 18.0,
    fat: 2.5,
    fiber: null,
    sugars: null,
    sodiumMg: 310,
    servingUnit: "bowl",
    servingKcal: 240
  };

  assert.equal(inferGramEquivalent(1, "bowl", dal), 200);
  const res = calculateScaledNutrition(dal, 1.5, "bowl");
  assert.equal(res.gramsEquivalent, 300);
  assert.equal(res.calories_kcal, 360);
  assert.equal(res.protein_g, 19.2);
  assert.equal(res.fiber_g, null);
  assert.equal(res.sugars_g, null);
});

test("calculateProfileMetrics computes BMI and calorie estimates with medical disclaimer", () => {
  const metrics = calculateProfileMetrics({
    age_years: 30,
    sex: "female",
    height_cm: 165,
    weight_kg: 60,
    activity_level: "moderate",
    fitness_goal: "maintain"
  });

  assert.equal(metrics.bmi, 22.0);
  assert.equal(metrics.bmi_category, "Standard healthy range");
  assert.ok(metrics.estimated_daily_calories >= 1600 && metrics.estimated_daily_calories <= 2400);
  assert.match(metrics.disclaimer.toLowerCase(), /not a medical diagnosis/);
});

test("computeLocalDashboardSummary aggregates meals and missing nutrients without inventing data", () => {
  const summary = computeLocalDashboardSummary(
    [
      {
        consumed_date: "2026-12-05",
        meal_type: "breakfast",
        calories_kcal: 300,
        protein_g: 10,
        carbs_g: 45,
        fat_g: 8,
        fiber_g: null
      },
      {
        consumed_date: "2026-12-05",
        meal_type: "lunch",
        calories_kcal: 550,
        protein_g: 22,
        carbs_g: 70,
        fat_g: 18,
        fiber_g: 7.5
      }
    ],
    { daily_calorie_goal: 2000 },
    "2026-12-05"
  );

  assert.equal(summary.totals.calories_kcal, 850);
  assert.equal(summary.totals.protein_g, 32);
  assert.equal(summary.totals.fiber_g, 7.5);
  assert.equal(summary.missing_nutrient_entries.fiber_g, 1);
  assert.equal(summary.progress.calories_remaining, 1150);
  assert.equal(summary.meals.breakfast.entry_count, 1);
  assert.equal(summary.meals.lunch.entry_count, 1);
});

test("userApi never stores plaintext passwords locally and enforces idempotent request IDs", async () => {
  const storage = createMemoryStorage();
  const mockFetch = async (url, init) => {
    if (url.endsWith("/auth/login")) {
      return {
        ok: true,
        status: 200,
        text: async () =>
          JSON.stringify({
            access_token: "tok_abc_1234567890",
            user: { id: 1, email: "test@example.com", full_name: "Test User", password_hash: "leak_check" }
          })
      };
    }
    if (url.endsWith("/diary")) {
      const body = JSON.parse(init.body);
      assert.ok(body.client_request_id);
      return {
        ok: true,
        status: 201,
        text: async () => JSON.stringify({ created: true, entry: { id: 42, ...body } })
      };
    }
    return { ok: true, status: 200, text: async () => "{}" };
  };

  await loginUser({ email: "test@example.com", password: "Password123" }, { fetchImpl: mockFetch, storage });
  const stored = await loadStoredSession(storage);
  assert.equal(stored.access_token, "tok_abc_1234567890");
  assert.equal(stored.user.password, undefined);
  assert.equal(stored.user.password_hash, undefined);

  const dRes = await addDiaryEntry(
    stored.access_token,
    {
      entry_source: "custom_manual",
      nutrition_source_type: "user_entered_estimate",
      meal_type: "snacks",
      consumed_date: "2026-12-05",
      consumed_time: "16:00",
      food_name: "Roasted Makhana",
      quantity_value: 30,
      quantity_unit: "g",
      calories_kcal: 110
    },
    { fetchImpl: mockFetch, storage }
  );
  assert.equal(dRes.entry.id, 42);

  await logoutUser(stored.access_token, { fetchImpl: mockFetch, storage });
  const afterOut = await loadStoredSession(storage);
  assert.equal(afterOut, null);
});
