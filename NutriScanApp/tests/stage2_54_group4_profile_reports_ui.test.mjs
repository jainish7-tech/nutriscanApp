import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  buildProfileDisplaySummary,
  computeReportAnalyticsBreakdown,
  formatReportRangeLabel,
  mergeProfileUpdatePayload,
  shiftReportAnchorDate,
  validateHealthProfileInput
} from "../src/utils/group4UiHelpers.js";
import {
  DEFAULT_NUTRITION_GOALS,
  computePeriodSummaryAndSeries,
  resolveEffectiveGoals,
  validateNutritionGoals
} from "../src/utils/nutritionCalculator.js";
import { loadTrackingSnapshot, saveLocalGoals } from "../src/services/nutritionTrackingStore.v1.js";
import { DARK_THEME, LIGHT_THEME } from "../src/theme/designSystem.js";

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

test("Stage 2.54 Group 4 (1 & 3): buildProfileDisplaySummary renders real user info and handles missing fields & guest state gracefully", () => {
  const signedIn = buildProfileDisplaySummary(
    {
      access_token: "tok",
      user: {
        id: 7,
        full_name: "Jainish Chavada",
        email: "jainish@nutriscan.app",
        profile: {
          height_cm: 174,
          weight_kg: 68,
          age_years: 26,
          sex: "male",
          activity_level: "moderate",
          dietary_preference: "vegetarian",
          fitness_goal: "maintain"
        }
      }
    },
    { calories_kcal: 2100, protein_g: 120, carbs_g: 240, fat_g: 65, fiber_g: 32, water_ml: 2500 },
    { weight_kg: 67.5, recorded_date: "2026-12-08" }
  );

  assert.equal(signedIn.isSignedIn, true);
  assert.equal(signedIn.displayName, "Jainish Chavada");
  assert.equal(signedIn.initials, "JC");
  assert.equal(signedIn.effectiveWeightKg, 68);
  assert.equal(signedIn.weightSourceLabel, "Profile");
  assert.equal(signedIn.bmi, 22.5);
  assert.equal(signedIn.activityLabel, "Moderately Active");
  assert.equal(signedIn.dietLabel, "Vegetarian");
  assert.equal(signedIn.effectiveGoals.calories_kcal, 2100);
  assert.equal(signedIn.effectiveGoals.fiber_g, 32);
  assert.equal(signedIn.hasMissingOptionalInfo, false);

  // Missing optional profile measurements fall back cleanly without inventing values
  const partialGuest = buildProfileDisplaySummary(null, DEFAULT_NUTRITION_GOALS, {
    weight_kg: 70.2,
    recorded_date: "2026-12-07"
  });
  assert.equal(partialGuest.isSignedIn, false);
  assert.equal(partialGuest.displayName, "Offline Guest");
  assert.equal(partialGuest.initials, "NS");
  assert.equal(partialGuest.effectiveWeightKg, 70.2);
  assert.equal(partialGuest.weightSourceLabel, "Weight Log");
  assert.equal(partialGuest.heightCm, null);
  assert.equal(partialGuest.bmi, null);
  assert.equal(partialGuest.hasMissingOptionalInfo, true);
  assert.ok(partialGuest.missingFields.includes("Height"));
  assert.ok(partialGuest.missingFields.includes("Age/DOB"));
});

test("Stage 2.54 Group 4 (2): mergeProfileUpdatePayload preserves unrelated Health/Goal values when editing Personal Info and vice versa", () => {
  const existingUser = {
    full_name: "Old Name",
    profile: {
      age_years: 26,
      date_of_birth: "2000-05-14",
      sex: "male",
      height_cm: 174,
      weight_kg: 68,
      activity_level: "active",
      dietary_preference: "vegetarian",
      fitness_goal: "gain",
      daily_calorie_goal: 2400,
      protein_goal_g: 130,
      carbs_goal_g: 280,
      fat_goal_g: 75,
      daily_water_goal_ml: 3000,
      dietary_restrictions: "No onion",
      allergies: "Peanuts"
    }
  };

  // Editing Personal Info keeps height, weight, activity, restrictions, and goals intact
  const personalMerged = mergeProfileUpdatePayload(existingUser, {
    full_name: "New Name",
    age_years: 27,
    sex: "male"
  });
  assert.equal(personalMerged.full_name, "New Name");
  assert.equal(personalMerged.age_years, 27);
  assert.equal(personalMerged.height_cm, 174);
  assert.equal(personalMerged.weight_kg, 68);
  assert.equal(personalMerged.activity_level, "active");
  assert.equal(personalMerged.dietary_restrictions, "No onion");
  assert.equal(personalMerged.daily_calorie_goal, 2400);

  // Editing Health Info keeps full_name and date_of_birth intact
  const healthMerged = mergeProfileUpdatePayload(existingUser, {
    weight_kg: 69.5,
    activity_level: "moderate"
  });
  assert.equal(healthMerged.full_name, "Old Name");
  assert.equal(healthMerged.date_of_birth, "2000-05-14");
  assert.equal(healthMerged.weight_kg, 69.5);
  assert.equal(healthMerged.activity_level, "moderate");
  assert.equal(healthMerged.allergies, "Peanuts");
});

test("Stage 2.54 Group 4 (4): validateHealthProfileInput enforces name, integer age, valid non-future DOB & physical measurement bounds", () => {
  assert.equal(validateHealthProfileInput({ fullName: "A", requireName: true }).valid, false);
  assert.equal(validateHealthProfileInput({ age: "12" }).valid, false);
  assert.equal(validateHealthProfileInput({ age: "26.5" }).valid, false);
  assert.equal(validateHealthProfileInput({ dob: "2026-02-30", todayIso: "2026-12-08" }).valid, false);
  assert.equal(validateHealthProfileInput({ dob: "2027-01-01", todayIso: "2026-12-08" }).valid, false);
  assert.equal(validateHealthProfileInput({ heightCm: "60" }).valid, false);
  assert.equal(validateHealthProfileInput({ weightKg: "400" }).valid, false);

  assert.equal(
    validateHealthProfileInput({
      fullName: "Jainish Chavada",
      requireName: true,
      age: "26",
      dob: "2000-05-14",
      heightCm: "174",
      weightKg: "68",
      todayIso: "2026-12-08"
    }).valid,
    true
  );
});

test("Stage 2.54 Group 4 (5 & 6): Nutrition goals validation & offline-first persistence preserve fibre goal without backend schema changes", async () => {
  const storage = createMemoryStorage();
  const check = validateNutritionGoals({
    calories_kcal: "2150",
    protein_g: "125",
    carbs_g: "245",
    fat_g: "68",
    fiber_g: "34",
    water_ml: "2600"
  });
  assert.equal(check.valid, true);

  await saveLocalGoals(check.goals, null, storage);
  const snap = await loadTrackingSnapshot(null, storage);
  const resolved = resolveEffectiveGoals(snap.goals, { daily_calorie_goal: 1800, protein_goal_g: 80 });

  // User-saved custom offline goals remain authoritative over server defaults and retain fiber_g
  assert.equal(resolved.calories_kcal, 2150);
  assert.equal(resolved.protein_g, 125);
  assert.equal(resolved.fiber_g, 34);
  assert.equal(resolved.water_ml, 2600);
});

test("Stage 2.54 Group 4 (7, 8, 9 & 10): Weekly/Monthly analytics, local TZ boundaries, empty days & missing fibre honesty", () => {
  const today = "2026-12-08";
  const diary = [
    { consumed_date: "2026-12-06", meal_type: "breakfast", food_name: "Poha", calories_kcal: 320, protein_g: 8, carbs_g: 52, fat_g: 8, fiber_g: 4 },
    { consumed_date: "2026-12-06", meal_type: "lunch", food_name: "Dal Rice", calories_kcal: 640, protein_g: 22, carbs_g: 98, fat_g: 16, fiber_g: null },
    { consumed_date: "2026-12-08", meal_type: "lunch", food_name: "Poha", calories_kcal: 300, protein_g: 7, carbs_g: 48, fat_g: 7, fiber_g: null }
  ];
  const water = [
    { consumed_date: "2026-12-06", amount_ml: 1500 },
    { consumed_date: "2026-12-08", amount_ml: 2000 }
  ];
  const weights = [
    { id: 1, recorded_date: "2026-12-01", weight_kg: 69.0 },
    { id: 2, recorded_date: "2026-12-08", weight_kg: 68.2 }
  ];

  // 7. Weekly calculation (7 days: Dec 2 .. Dec 8)
  const weekly = computePeriodSummaryAndSeries(diary, water, weights, {
    endDate: today,
    period: "weekly",
    goals: DEFAULT_NUTRITION_GOALS
  });
  assert.equal(weekly.start_date, "2026-12-02");
  assert.equal(weekly.end_date, "2026-12-08");
  assert.equal(weekly.logged_days, 2);

  const weeklyBreakdown = computeReportAnalyticsBreakdown({
    report: weekly,
    diaryEntries: diary,
    goals: DEFAULT_NUTRITION_GOALS,
    period: "weekly"
  });
  assert.equal(weeklyBreakdown.loggedDays, 2);
  assert.equal(weeklyBreakdown.incompleteDays, 5);
  assert.equal(weeklyBreakdown.bestDay.date, "2026-12-06");
  assert.equal(weeklyBreakdown.bestDay.calories_kcal, 960);
  assert.equal(weeklyBreakdown.mostLoggedMeal, "Lunch");
  assert.equal(weeklyBreakdown.topFoods[0].food_name, "Poha");
  assert.equal(weeklyBreakdown.topFoods[0].log_count, 2);
  assert.equal(weeklyBreakdown.goalCompletion.calories.actual, 630);
  assert.equal(weeklyBreakdown.goalCompletion.calories.pct, 32);
  assert.equal(weeklyBreakdown.fibreTrendReady, true);

  // 8. Monthly calculation (30 days: Nov 9 .. Dec 8) + Weight trend delta
  const monthly = computePeriodSummaryAndSeries(diary, water, weights, {
    endDate: today,
    period: "monthly",
    goals: DEFAULT_NUTRITION_GOALS
  });
  assert.equal(monthly.total_days, 30);
  assert.equal(monthly.weight_trend.change_kg, -0.8);

  // 9. Local timezone boundaries & clamped future shift
  assert.equal(formatReportRangeLabel("2026-12-02", "2026-12-08", "weekly"), "Dec 2 – Dec 8, 2026");
  assert.equal(shiftReportAnchorDate("2026-12-08", "weekly", -1, "2026-12-08"), "2026-12-01");
  assert.equal(shiftReportAnchorDate("2026-12-05", "weekly", 1, "2026-12-08"), "2026-12-08");

  // 10. Historical window with missing fibre & zero entries
  const oldEmpty = computePeriodSummaryAndSeries([], [], [], {
    endDate: "2026-11-15",
    period: "weekly",
    goals: DEFAULT_NUTRITION_GOALS
  });
  const emptyBreakdown = computeReportAnalyticsBreakdown({
    report: oldEmpty,
    diaryEntries: diary,
    goals: DEFAULT_NUTRITION_GOALS,
    period: "weekly"
  });
  assert.equal(emptyBreakdown.hasAnyData, false);
  assert.equal(emptyBreakdown.bestDay, null);
  assert.equal(emptyBreakdown.mostLoggedMeal, null);
  assert.equal(emptyBreakdown.goalCompletion.calories.pct, null);
  assert.equal(emptyBreakdown.goalCompletion.fiber.available, false);
  assert.equal(emptyBreakdown.fibreTrendReady, false);
});

test("Stage 2.54 Group 4 (11 & 12): Screens preserve theme tokens, navigation, Settings non-duplication & no fake export action", () => {
  const profileSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HealthProfileScreen.js"), "utf8");
  const prefsSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/NutritionPreferencesScreen.js"), "utf8");
  const reportsSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/ReportsScreen.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  // Profile 4A/4B/4C contracts & non-duplication of Settings Nutrition Preferences
  assert.match(profileSrc, /NutriScanLogo/);
  assert.match(profileSrc, /Personal Information/);
  assert.match(profileSrc, /Health Information/);
  assert.match(profileSrc, /Nutrition Goals & Preferences/);
  assert.match(profileSrc, /onOpenNutritionGoals/);
  assert.match(profileSrc, /onOpenSettings/);
  assert.match(profileSrc, /ConfirmActionModal/);
  assert.match(profileSrc, /BottomNavBar/);
  assert.match(profileSrc, /StatusBar/);
  assert.match(profileSrc, /theme\.bg/);

  assert.match(prefsSrc, /CONFIRMED DAILY TARGETS/);
  assert.match(prefsSrc, /backLabel/);

  // Reports 4D contracts & zero fake download/export buttons
  assert.match(reportsSrc, /Reports & Analytics/);
  assert.match(reportsSrc, /Goal Completion/);
  assert.match(reportsSrc, /Meal Averages/);
  assert.match(reportsSrc, /Daily Trend Comparison/);
  assert.match(reportsSrc, /Not Enough Data for Insights/);
  assert.match(reportsSrc, /Fibre/);
  assert.match(reportsSrc, /Weight/);
  assert.match(reportsSrc, /BottomNavBar/);
  assert.doesNotMatch(reportsSrc, /Download CSV|Export PDF|ios_share/);

  // App.js independent historical report anchor & 4-item BottomNav preservation
  assert.match(appSrc, /reportEndDate/);
  assert.match(appSrc, /nutritionPrefsReturnScreen/);
  assert.match(appSrc, />Home</);
  assert.match(appSrc, />Scan</);
  assert.match(appSrc, />Daily Nutrition</);
  assert.match(appSrc, />Profile</);
  assert.doesNotMatch(appSrc, />Diary</);

  // Light & Dark theme color parity
  for (const t of [LIGHT_THEME, DARK_THEME]) {
    assert.ok(t.bg && t.surface && t.heroCard && t.heroCardSubtle);
    assert.ok(t.proteinColor && t.carbsColor && t.fatColor && t.fiberColor && t.waterColor);
  }
});
