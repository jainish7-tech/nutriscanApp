import {
  MEAL_TYPES,
  calculateProfileMetrics,
  formatShortChartDateLabel,
  resolveEffectiveGoals,
  shiftIsoDate,
  todayIsoDate
} from "./nutritionCalculator.js";
import { buildUserInitials } from "./group2UiHelpers.js";

/**
 * Pure helper utilities for Stage 2.54 Group 4 Stitch integration:
 * Profile Dashboard (4A), Personal Information (4B), Health Information & Goals (4C),
 * and Reports & Analytics (4D).
 *
 * Strictly preserves persisted values, local timezone date bounds, and missing-data honesty.
 */

const MONTH_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTH_FULL = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December"
];

export const ACTIVITY_LABELS = Object.freeze({
  sedentary: "Sedentary",
  light: "Lightly Active",
  moderate: "Moderately Active",
  active: "Active",
  very_active: "Very Active"
});

export const DIET_LABELS = Object.freeze({
  none: "No Restriction",
  vegetarian: "Vegetarian",
  eggetarian: "Eggetarian",
  non_vegetarian: "Non-Veg",
  vegan: "Vegan"
});

export const FITNESS_GOAL_LABELS = Object.freeze({
  lose: "Weight Loss",
  maintain: "Maintain Weight",
  gain: "Gain Weight",
  general_health: "General Health"
});

export const SEX_LABELS = Object.freeze({
  unspecified: "Prefer not to say",
  female: "Female",
  male: "Male",
  other: "Other"
});

/**
 * Validates supported Personal & Health measurement inputs cleanly without mutating unrelated fields.
 */
export function validateHealthProfileInput({
  fullName = "",
  requireName = false,
  age = "",
  dob = "",
  heightCm = "",
  weightKg = "",
  todayIso = todayIsoDate()
} = {}) {
  const cleanName = String(fullName || "").trim();
  if (requireName && cleanName.length < 2) {
    return { valid: false, error: "Full name must be at least 2 characters." };
  }
  if (!requireName && cleanName.length > 0 && cleanName.length < 2) {
    return { valid: false, error: "Full name must be at least 2 characters if entered." };
  }

  const cleanAge = String(age ?? "").trim();
  if (cleanAge) {
    const nAge = Number(cleanAge);
    if (!Number.isInteger(nAge) || nAge < 13 || nAge > 120) {
      return { valid: false, error: "Age must be a whole number between 13 and 120." };
    }
  }

  const cleanDob = String(dob ?? "").trim();
  if (cleanDob) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(cleanDob)) {
      return { valid: false, error: "Date of birth must use YYYY-MM-DD format." };
    }
    const [yy, mm, dd] = cleanDob.split("-").map(Number);
    const parsed = new Date(`${cleanDob}T12:00:00`);
    if (
      Number.isNaN(parsed.getTime()) ||
      parsed.getFullYear() !== yy ||
      parsed.getMonth() + 1 !== mm ||
      parsed.getDate() !== dd
    ) {
      return { valid: false, error: "Date of birth is not a valid calendar date." };
    }
    if (cleanDob > todayIso) {
      return { valid: false, error: "Date of birth cannot be in the future." };
    }
  }

  const cleanHeight = String(heightCm ?? "").trim();
  if (cleanHeight) {
    const nH = Number(cleanHeight);
    if (!Number.isFinite(nH) || nH < 80 || nH > 260) {
      return { valid: false, error: "Height must be between 80 cm and 260 cm." };
    }
  }

  const cleanWeight = String(weightKg ?? "").trim();
  if (cleanWeight) {
    const nW = Number(cleanWeight);
    if (!Number.isFinite(nW) || nW < 25 || nW > 350) {
      return { valid: false, error: "Weight must be between 25 kg and 350 kg." };
    }
  }

  return { valid: true, error: "" };
}

/**
 * Merges a partial profile patch onto existing user & profile state so editing
 * one Group 4 section (e.g. Personal Info) preserves all unrelated Health/Goal values.
 */
export function mergeProfileUpdatePayload(existingUser = null, patch = {}) {
  const user = existingUser && typeof existingUser === "object" ? existingUser : {};
  const prof = user.profile && typeof user.profile === "object" ? user.profile : {};
  const src = patch && typeof patch === "object" ? patch : {};

  return {
    full_name:
      src.full_name !== undefined
        ? src.full_name
        : String(user.full_name || "").trim() || undefined,
    age_years: src.age_years !== undefined ? src.age_years : (prof.age_years ?? null),
    date_of_birth: src.date_of_birth !== undefined ? src.date_of_birth : (prof.date_of_birth ?? null),
    sex: src.sex !== undefined ? src.sex : (prof.sex || "unspecified"),
    height_cm: src.height_cm !== undefined ? src.height_cm : (prof.height_cm ?? null),
    weight_kg: src.weight_kg !== undefined ? src.weight_kg : (prof.weight_kg ?? null),
    activity_level: src.activity_level !== undefined ? src.activity_level : (prof.activity_level || "moderate"),
    dietary_preference:
      src.dietary_preference !== undefined ? src.dietary_preference : (prof.dietary_preference || "none"),
    fitness_goal: src.fitness_goal !== undefined ? src.fitness_goal : (prof.fitness_goal || "maintain"),
    daily_calorie_goal:
      src.daily_calorie_goal !== undefined ? src.daily_calorie_goal : (prof.daily_calorie_goal ?? null),
    protein_goal_g: src.protein_goal_g !== undefined ? src.protein_goal_g : (prof.protein_goal_g ?? null),
    carbs_goal_g: src.carbs_goal_g !== undefined ? src.carbs_goal_g : (prof.carbs_goal_g ?? null),
    fat_goal_g: src.fat_goal_g !== undefined ? src.fat_goal_g : (prof.fat_goal_g ?? null),
    fiber_goal_g: src.fiber_goal_g !== undefined ? src.fiber_goal_g : (prof.fiber_goal_g ?? null),
    daily_water_goal_ml:
      src.daily_water_goal_ml !== undefined ? src.daily_water_goal_ml : (prof.daily_water_goal_ml ?? null),
    dietary_restrictions:
      src.dietary_restrictions !== undefined ? src.dietary_restrictions : (prof.dietary_restrictions || ""),
    allergies: src.allergies !== undefined ? src.allergies : (prof.allergies || "")
  };
}

/**
 * Builds structured, null-safe display data for the Profile Dashboard (4A),
 * clearly distinguishing profile measurements vs weight-tracker logs vs calculated estimates.
 */
export function buildProfileDisplaySummary(userSession = null, savedNutritionGoals = null, latestWeightEntry = null) {
  const user = userSession?.user || null;
  const prof = user?.profile || {};
  const effectiveGoals = resolveEffectiveGoals(savedNutritionGoals, prof);
  const trackerWeight =
    latestWeightEntry && Number.isFinite(Number(latestWeightEntry.weight_kg))
      ? Number(latestWeightEntry.weight_kg)
      : null;
  const profileWeight =
    prof.weight_kg !== null && prof.weight_kg !== undefined && Number.isFinite(Number(prof.weight_kg))
      ? Number(prof.weight_kg)
      : null;
  const effectiveWeightKg = profileWeight ?? trackerWeight;
  const weightSourceLabel =
    profileWeight !== null ? "Profile" : trackerWeight !== null ? "Weight Log" : "Not set";

  const heightCm =
    prof.height_cm !== null && prof.height_cm !== undefined && Number.isFinite(Number(prof.height_cm))
      ? Number(prof.height_cm)
      : null;

  const metrics = calculateProfileMetrics({
    ...prof,
    height_cm: heightCm,
    weight_kg: effectiveWeightKg,
    daily_calorie_goal: effectiveGoals.calories_kcal,
    protein_goal_g: effectiveGoals.protein_g,
    carbs_goal_g: effectiveGoals.carbs_g,
    fat_goal_g: effectiveGoals.fat_g
  });

  const missingFields = [];
  if (!prof.age_years && !prof.date_of_birth) missingFields.push("Age/DOB");
  if (!heightCm) missingFields.push("Height");
  if (effectiveWeightKg === null) missingFields.push("Weight");
  if (!prof.sex || prof.sex === "unspecified") missingFields.push("Gender");

  return {
    isSignedIn: Boolean(userSession?.access_token && user),
    displayName: String(user?.full_name || "").trim() || (user ? "NutriScan User" : "Offline Guest"),
    email: String(user?.email || "").trim() || "Local device tracking active",
    initials: buildUserInitials(userSession),
    heightCm,
    effectiveWeightKg,
    weightSourceLabel,
    bmi: metrics.bmi,
    bmiCategory: metrics.bmi_category,
    estimatedCalories: metrics.estimated_daily_calories,
    activityLabel: ACTIVITY_LABELS[prof.activity_level] || "Moderately Active",
    dietLabel: DIET_LABELS[prof.dietary_preference] || "No Restriction",
    goalLabel: FITNESS_GOAL_LABELS[prof.fitness_goal] || "Maintain Weight",
    sexLabel: SEX_LABELS[prof.sex] || "Prefer not to say",
    effectiveGoals,
    missingFields,
    hasMissingOptionalInfo: missingFields.length > 0
  };
}

/**
 * Formats YYYY-MM-DD range strictly using local noon parsing so timezone offsets never shift dates.
 */
export function formatReportRangeLabel(startDate, endDate, period = "weekly") {
  const sRaw = String(startDate || "").trim();
  const eRaw = String(endDate || "").trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(sRaw) || !/^\d{4}-\d{2}-\d{2}$/.test(eRaw)) {
    return "Selected Period";
  }
  const sDate = new Date(`${sRaw}T12:00:00`);
  const eDate = new Date(`${eRaw}T12:00:00`);
  if (Number.isNaN(sDate.getTime()) || Number.isNaN(eDate.getTime())) {
    return `${sRaw} – ${eRaw}`;
  }
  if (period === "monthly") {
    return `${MONTH_SHORT[sDate.getMonth()]} ${sDate.getDate()} – ${MONTH_SHORT[eDate.getMonth()]} ${eDate.getDate()}, ${eDate.getFullYear()}`;
  }
  const sPart = `${MONTH_SHORT[sDate.getMonth()]} ${sDate.getDate()}`;
  const ePart = `${MONTH_SHORT[eDate.getMonth()]} ${eDate.getDate()}, ${eDate.getFullYear()}`;
  return `${sPart} – ${ePart}`;
}

export function formatReportMonthTitle(isoDate = todayIsoDate()) {
  const clean = String(isoDate || "").trim();
  const d = new Date(`${clean}T12:00:00`);
  if (Number.isNaN(d.getTime())) return clean;
  return `${MONTH_FULL[d.getMonth()]} ${d.getFullYear()}`;
}

/**
 * Shifts the Reports & Analytics window cleanly without exceeding maxIsoDate (today).
 */
export function shiftReportAnchorDate(anchorDate = todayIsoDate(), period = "weekly", direction = -1, maxIsoDate = todayIsoDate()) {
  const stepDays = period === "monthly" ? 30 : 7;
  const shifted = shiftIsoDate(anchorDate || maxIsoDate, direction * stepDays);
  if (direction > 0 && maxIsoDate && shifted > maxIsoDate) {
    return maxIsoDate;
  }
  return shifted;
}

/**
 * Computes real grounded Group 4D analytics (best day, incomplete day count, meal averages,
 * top logged foods, goal completion %) strictly from persisted entries & report summaries.
 */
export function computeReportAnalyticsBreakdown({
  report = null,
  diaryEntries = [],
  goals = null,
  period = "weekly"
} = {}) {
  const startDate = report?.start_date || "";
  const endDate = report?.end_date || "";
  const totalDays = Number(report?.total_days || (period === "monthly" ? 30 : 7));
  const loggedDays = Number(report?.logged_days || 0);
  const incompleteDays = Math.max(0, totalDays - loggedDays);

  const series = Array.isArray(report?.daily_series) ? report.daily_series : [];
  const activeSeries = series.filter((d) => Number(d?.entry_count || 0) > 0);
  let bestDay = null;
  for (const day of activeSeries) {
    const kcal = Number(day.calories_kcal || 0);
    if (!bestDay || kcal > bestDay.calories_kcal) {
      bestDay = {
        date: day.date,
        shortLabel: formatShortChartDateLabel(day),
        calories_kcal: Math.round(kcal)
      };
    }
  }

  const hasRange = /^\d{4}-\d{2}-\d{2}$/.test(startDate) && /^\d{4}-\d{2}-\d{2}$/.test(endDate);
  const periodEntries = (Array.isArray(diaryEntries) ? diaryEntries : []).filter((e) => {
    if (!e?.consumed_date) return false;
    if (!hasRange) return true;
    return e.consumed_date >= startDate && e.consumed_date <= endDate;
  });

  const mealBuckets = Object.fromEntries(MEAL_TYPES.map((m) => [m.key, { kcal: 0, count: 0 }]));
  const foodBuckets = new Map();

  for (const item of periodEntries) {
    const mKey = mealBuckets[item.meal_type] ? item.meal_type : "snacks";
    const kcalVal = Number.isFinite(Number(item.calories_kcal)) ? Math.max(0, Number(item.calories_kcal)) : 0;
    mealBuckets[mKey].kcal += kcalVal;
    mealBuckets[mKey].count += 1;

    const nameKey = String(item.food_name || "").trim();
    if (nameKey) {
      const prev = foodBuckets.get(nameKey.toLowerCase()) || {
        food_name: nameKey,
        log_count: 0,
        kcalSum: 0,
        kcalCount: 0
      };
      prev.log_count += 1;
      if (item.calories_kcal !== null && item.calories_kcal !== undefined && Number.isFinite(Number(item.calories_kcal))) {
        prev.kcalSum += Number(item.calories_kcal);
        prev.kcalCount += 1;
      }
      foodBuckets.set(nameKey.toLowerCase(), prev);
    }
  }

  const totalMealEntries = Object.values(mealBuckets).reduce((acc, row) => acc + row.count, 0);
  const totalPeriodKcal = Object.values(mealBuckets).reduce((acc, row) => acc + row.kcal, 0);
  const mealAverages = MEAL_TYPES.map((m) => {
    const bucket = mealBuckets[m.key];
    return {
      key: m.key,
      label: m.label,
      entryCount: bucket.count,
      totalKcal: Math.round(bucket.kcal),
      avgPerLoggedDay: loggedDays > 0 ? Math.round(bucket.kcal / loggedDays) : null,
      sharePct: totalPeriodKcal > 0 ? Math.round((bucket.kcal / totalPeriodKcal) * 100) : 0
    };
  });

  let mostLoggedMeal = null;
  if (totalMealEntries > 0) {
    const sortedMeals = [...mealAverages].sort((a, b) => b.entryCount - a.entryCount || b.totalKcal - a.totalKcal);
    if (sortedMeals[0] && sortedMeals[0].entryCount > 0) {
      mostLoggedMeal = sortedMeals[0].label;
    }
  }

  const computedTopFoods = Array.from(foodBuckets.values())
    .sort((a, b) => b.log_count - a.log_count || a.food_name.localeCompare(b.food_name))
    .slice(0, 5)
    .map((f) => ({
      food_name: f.food_name,
      log_count: f.log_count,
      avg_calories_kcal: f.kcalCount > 0 ? Math.round(f.kcalSum / f.kcalCount) : null
    }));

  const topFoods =
    Array.isArray(report?.top_foods) && report.top_foods.length > 0 ? report.top_foods : computedTopFoods;

  const effGoals = resolveEffectiveGoals(goals, report?.goals);
  const avg = report?.averages_per_logged_day || null;
  const waterAvg = report?.water_summary?.avg_per_water_day_ml ?? null;

  const buildCompletion = (actualVal, goalVal, unit) => {
    const hasActual = actualVal !== null && actualVal !== undefined && Number.isFinite(Number(actualVal));
    const g = Number(goalVal || 0);
    return {
      actual: hasActual ? Math.round(Number(actualVal) * 10) / 10 : null,
      goal: g,
      unit,
      pct: hasActual && g > 0 ? Math.round((Number(actualVal) / g) * 100) : null,
      available: hasActual
    };
  };

  const goalCompletion = {
    calories: buildCompletion(avg?.calories_kcal ?? null, effGoals.calories_kcal, "kcal"),
    protein: buildCompletion(avg?.protein_g ?? null, effGoals.protein_g, "g"),
    carbs: buildCompletion(avg?.carbs_g ?? null, effGoals.carbs_g, "g"),
    fat: buildCompletion(avg?.fat_g ?? null, effGoals.fat_g, "g"),
    fiber: buildCompletion(avg?.fiber_g ?? null, effGoals.fiber_g, "g"),
    water: buildCompletion(waterAvg, effGoals.water_ml, "ml")
  };

  const fibreTrendReady = series.some(
    (d) => Number(d?.fiber_reported_count || 0) > 0 || (d?.fiber_g !== null && d?.fiber_g !== undefined && Number(d.fiber_g) > 0)
  );
  const waterDaysLogged = Number(report?.water_summary?.days_logged || 0);
  const weightCount = Number(report?.weight_trend?.entry_count || 0);

  return {
    totalDays,
    loggedDays,
    incompleteDays,
    bestDay,
    mealAverages,
    mostLoggedMeal,
    topFoods,
    goalCompletion,
    fibreTrendReady,
    hasAnyData: loggedDays > 0 || waterDaysLogged > 0 || weightCount > 0
  };
}
