/**
 * Pure Nutrition Scaling, Health Profile BMI/TDEE Estimation & Local Dashboard Analytics
 * (Phases 4.2, 4.3, 5)
 *
 * Strictly preserves missing/unreported nutrient values as null — never fabricates data.
 */

export const MEAL_TYPES = [
  { key: "breakfast", label: "Breakfast" },
  { key: "lunch", label: "Lunch" },
  { key: "dinner", label: "Dinner" },
  { key: "snacks", label: "Snacks" }
];

export const SERVING_UNITS = [
  { key: "g", label: "Grams (g)", defaultGrams: 1 },
  { key: "ml", label: "Millilitres (ml)", defaultGrams: 1 },
  { key: "bowl", label: "Bowl (~200g)", defaultGrams: 200 },
  { key: "plate", label: "Plate (~300g)", defaultGrams: 300 },
  { key: "piece", label: "Piece (~80g)", defaultGrams: 80 },
  { key: "cup", label: "Cup (~240g/ml)", defaultGrams: 240 },
  { key: "tbsp", label: "Tbsp (~15g/ml)", defaultGrams: 15 },
  { key: "serving", label: "Serving (~150g)", defaultGrams: 150 }
];

const UNIT_GRAM_MAP = Object.fromEntries(SERVING_UNITS.map((u) => [u.key, u.defaultGrams]));

export function todayIsoDate(now = new Date()) {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function currentTimeHm(now = new Date()) {
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

export function generateClientRequestId(prefix = "ns") {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function inferGramEquivalent(quantityValue, quantityUnit, foodItem = null, customGramsOverride = null) {
  const q = Number(quantityValue);
  if (!Number.isFinite(q) || q <= 0) return null;

  if (customGramsOverride !== null && customGramsOverride !== undefined) {
    const cg = Number(customGramsOverride);
    if (Number.isFinite(cg) && cg > 0) {
      return Math.round(q * cg * 10) / 10;
    }
  }

  if (foodItem && Number.isFinite(Number(foodItem.customServingGrams)) && Number(foodItem.customServingGrams) > 0) {
    return Math.round(q * Number(foodItem.customServingGrams) * 10) / 10;
  }

  if (quantityUnit === "g" || quantityUnit === "ml") {
    return q;
  }

  // If the Indian Food DB record defines an explicit unit serving kcal & per_100g kcal,
  // derive its verified unit gram weight rather than relying on a fixed generic default.
  if (
    foodItem &&
    foodItem.servingKcal != null &&
    foodItem.kcal != null &&
    foodItem.kcal > 0 &&
    foodItem.servingUnit &&
    String(foodItem.servingUnit).toLowerCase().includes(String(quantityUnit).toLowerCase())
  ) {
    const derivedPerUnit = (Number(foodItem.servingKcal) / Number(foodItem.kcal)) * 100;
    if (Number.isFinite(derivedPerUnit) && derivedPerUnit > 0) {
      return Math.round(q * derivedPerUnit * 10) / 10;
    }
  }

  if (foodItem && Array.isArray(foodItem.servingOptions)) {
    const matchedOpt = foodItem.servingOptions.find(
      (opt) => opt && String(opt.unit || "").toLowerCase() === String(quantityUnit || "").toLowerCase()
    );
    if (matchedOpt && Number.isFinite(Number(matchedOpt.grams)) && Number(matchedOpt.grams) > 0) {
      return Math.round(q * Number(matchedOpt.grams) * 10) / 10;
    }
  }

  if (
    foodItem &&
    Number.isFinite(Number(foodItem.servingGrams)) &&
    Number(foodItem.servingGrams) > 0 &&
    foodItem.servingUnit &&
    String(foodItem.servingUnit).toLowerCase() === String(quantityUnit || "").toLowerCase()
  ) {
    return Math.round(q * Number(foodItem.servingGrams) * 10) / 10;
  }

  const perUnit = UNIT_GRAM_MAP[quantityUnit] || 100;
  return Math.round(q * perUnit * 10) / 10;
}

function roundOpt(val, decimals = 1) {
  if (val === null || val === undefined || !Number.isFinite(val)) return null;
  const f = 10 ** decimals;
  return Math.round(val * f) / f;
}

/**
 * Scales a normalized Indian Food item (per 100g/100ml) OR Open Food Facts item to user quantity.
 * Preserves null for missing fields — never invents values.
 */
export function calculateScaledNutrition(foodItem, quantityValue, quantityUnit, customGramsOverride = null) {
  const gramsEq = inferGramEquivalent(quantityValue, quantityUnit, foodItem, customGramsOverride);
  if (!foodItem || gramsEq === null) {
    return {
      gramsEquivalent: null,
      calories_kcal: null,
      protein_g: null,
      carbs_g: null,
      fat_g: null,
      fiber_g: null,
      sugars_g: null,
      sat_fat_g: null,
      sodium_mg: null
    };
  }

  const factor = gramsEq / 100.0;
  const scale = (v, dec = 1) => (v === null || v === undefined ? null : roundOpt(Number(v) * factor, dec));

  return {
    gramsEquivalent: gramsEq,
    calories_kcal: scale(foodItem.kcal, 1),
    protein_g: scale(foodItem.protein, 1),
    carbs_g: scale(foodItem.carbs, 1),
    fat_g: scale(foodItem.fat, 1),
    fiber_g: scale(foodItem.fiber, 1),
    sugars_g: scale(foodItem.sugars ?? foodItem.freeSugar, 1),
    sat_fat_g: scale(foodItem.satFat, 1),
    sodium_mg: scale(foodItem.sodiumMg, 1)
  };
}

/**
 * Scales user-entered nutrition values according to entryMode:
 * - "per_portion": user entered nutrition directly for the logged portion.
 * - "per_100": user entered nutrition per 100g / 100ml; scaled by inferGramEquivalent(qty, unit) / 100.
 * Zero remains 0; missing/empty values remain null ("Unavailable") and are never invented.
 */
export function calculateCustomNutrition(
  rawMetrics = {},
  entryMode = "per_portion",
  quantityValue = 100,
  quantityUnit = "g",
  customGramsOverride = null
) {
  const gramsEq = inferGramEquivalent(quantityValue, quantityUnit, null, customGramsOverride);
  const factor = entryMode === "per_100" ? (gramsEq !== null ? gramsEq / 100.0 : null) : 1;
  const scaleMetric = (v, dec = 1) => {
    if (v === null || v === undefined || v === "") return null;
    const n = Number(v);
    if (!Number.isFinite(n) || n < 0 || factor === null) return null;
    return roundOpt(n * factor, dec);
  };

  return {
    gramsEquivalent: gramsEq,
    calories_kcal: scaleMetric(rawMetrics.calories_kcal, 1),
    protein_g: scaleMetric(rawMetrics.protein_g, 1),
    carbs_g: scaleMetric(rawMetrics.carbs_g, 1),
    fat_g: scaleMetric(rawMetrics.fat_g, 1),
    fiber_g: scaleMetric(rawMetrics.fiber_g, 1),
    sugars_g: scaleMetric(rawMetrics.sugars_g, 1),
    sat_fat_g: scaleMetric(rawMetrics.sat_fat_g, 1),
    sodium_mg: scaleMetric(rawMetrics.sodium_mg, 1)
  };
}

/**
 * Client-side lifestyle BMI & daily calorie target calculation matching backend formulas.
 */
export function calculateProfileMetrics(profile = {}) {
  const heightCm = Number(profile.height_cm);
  const weightKg = Number(profile.weight_kg);
  const ageYears = Number(profile.age_years);
  const sex = String(profile.sex || "unspecified").toLowerCase();
  const activity = String(profile.activity_level || "moderate").toLowerCase();
  const goal = String(profile.fitness_goal || "maintain").toLowerCase();

  let bmi = null;
  let bmiCategory = null;
  if (Number.isFinite(heightCm) && heightCm > 0 && Number.isFinite(weightKg) && weightKg > 0) {
    const hM = heightCm / 100;
    bmi = Math.round((weightKg / (hM * hM)) * 10) / 10;
    if (bmi < 18.5) bmiCategory = "Underweight range";
    else if (bmi < 25) bmiCategory = "Standard healthy range";
    else if (bmi < 30) bmiCategory = "Overweight range";
    else bmiCategory = "Obesity range";
  }

  const actMult = {
    sedentary: 1.2,
    light: 1.375,
    moderate: 1.55,
    active: 1.725,
    very_active: 1.9
  }[activity] || 1.55;

  const goalDelta = {
    lose: -400,
    maintain: 0,
    gain: 300,
    general_health: 0
  }[goal] || 0;

  let estimatedCalories = null;
  if (
    Number.isFinite(heightCm) && heightCm > 0 &&
    Number.isFinite(weightKg) && weightKg > 0 &&
    Number.isFinite(ageYears) && ageYears > 0
  ) {
    const sexOffset = sex === "male" ? 5 : sex === "female" ? -161 : -78;
    const bmr = 10 * weightKg + 6.25 * heightCm - 5 * ageYears + sexOffset;
    const tdee = bmr * actMult + goalDelta;
    estimatedCalories = Math.max(1200, Math.min(4800, Math.round(tdee / 10) * 10));
  }

  const customGoal = Number(profile.daily_calorie_goal);
  const effectiveCalories =
    Number.isFinite(customGoal) && customGoal >= 800
      ? customGoal
      : estimatedCalories || 2000;

  return {
    bmi,
    bmi_category: bmiCategory,
    estimated_daily_calories: estimatedCalories,
    effective_daily_calorie_goal: effectiveCalories,
    effective_protein_goal_g: roundOpt(profile.protein_goal_g ?? (effectiveCalories * 0.2) / 4, 1),
    effective_carbs_goal_g: roundOpt(profile.carbs_goal_g ?? (effectiveCalories * 0.5) / 4, 1),
    effective_fat_goal_g: roundOpt(profile.fat_goal_g ?? (effectiveCalories * 0.3) / 9, 1),
    disclaimer: "General lifestyle estimates only — not a medical diagnosis, prescription, or clinical nutrition plan."
  };
}

export const DEFAULT_NUTRITION_GOALS = Object.freeze({
  calories_kcal: 2000,
  protein_g: 100,
  carbs_g: 250,
  fat_g: 65,
  fiber_g: 30,
  water_ml: 2000
});

export function shiftIsoDate(dateStr = todayIsoDate(), deltaDays = 0) {
  const clean = String(dateStr || "").trim() || todayIsoDate();
  const d = new Date(`${clean}T12:00:00`);
  if (Number.isNaN(d.getTime())) return todayIsoDate();
  d.setDate(d.getDate() + deltaDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function validateNutritionGoals(raw = {}) {
  const specs = [
    ["calories_kcal", "Calories (kcal)", 800, 6000, true],
    ["protein_g", "Protein (g)", 10, 400, false],
    ["carbs_g", "Carbohydrates (g)", 10, 800, false],
    ["fat_g", "Fat (g)", 10, 300, false],
    ["fiber_g", "Fibre (g)", 5, 150, false],
    ["water_ml", "Water (ml)", 250, 10000, true]
  ];
  const parsed = {};
  for (const [key, label, minV, maxV, isInt] of specs) {
    const val = raw[key];
    if (val === null || val === undefined || String(val).trim() === "") {
      return { valid: false, error: `${label} target is required and must be between ${minV} and ${maxV}.`, goals: null };
    }
    const num = Number(val);
    if (!Number.isFinite(num) || num < minV || num > maxV) {
      return { valid: false, error: `${label} target must be between ${minV} and ${maxV}.`, goals: null };
    }
    parsed[key] = isInt ? Math.round(num) : Math.round(num * 10) / 10;
  }
  return { valid: true, error: "", goals: parsed };
}

export function resolveEffectiveGoals(savedGoals = null, profile = null) {
  const sg = savedGoals && typeof savedGoals === "object" ? savedGoals : {};
  const pf = profile && typeof profile === "object" ? profile : {};
  const hasProfileDims =
    Number(pf.height_cm) > 0 && Number(pf.weight_kg) > 0 && Number(pf.age_years) > 0;
  const profileCalc = hasProfileDims ? calculateProfileMetrics(pf) : null;

  const pickPositive = (...vals) => {
    for (const v of vals) {
      if (v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)) && Number(v) > 0) {
        return Number(v);
      }
    }
    return null;
  };

  return {
    calories_kcal: pickPositive(sg.calories_kcal, pf.daily_calorie_goal, profileCalc?.effective_daily_calorie_goal) ?? DEFAULT_NUTRITION_GOALS.calories_kcal,
    protein_g: pickPositive(sg.protein_g, pf.protein_goal_g, profileCalc?.effective_protein_goal_g) ?? DEFAULT_NUTRITION_GOALS.protein_g,
    carbs_g: pickPositive(sg.carbs_g, pf.carbs_goal_g, profileCalc?.effective_carbs_goal_g) ?? DEFAULT_NUTRITION_GOALS.carbs_g,
    fat_g: pickPositive(sg.fat_g, pf.fat_goal_g, profileCalc?.effective_fat_goal_g) ?? DEFAULT_NUTRITION_GOALS.fat_g,
    fiber_g: pickPositive(sg.fiber_g, pf.fiber_goal_g) ?? DEFAULT_NUTRITION_GOALS.fiber_g,
    water_ml: pickPositive(sg.water_ml, pf.daily_water_goal_ml) ?? DEFAULT_NUTRITION_GOALS.water_ml
  };
}

export function computeNutrientProgress(consumed, goal, isReported = true) {
  const safeGoal = Number(goal) > 0 ? Number(goal) : 1;
  const safeConsumed = isReported && consumed !== null && consumed !== undefined && Number.isFinite(Number(consumed))
    ? Math.max(0, Number(consumed))
    : 0;
  const rawPct = (safeConsumed / safeGoal) * 100;
  const pct = roundOpt(rawPct, 1) || 0;
  const remaining = Math.max(0, roundOpt(safeGoal - safeConsumed, 1) || 0);
  const exceededBy = safeConsumed > safeGoal ? (roundOpt(safeConsumed - safeGoal, 1) || 0) : 0;
  return {
    consumed: isReported ? (roundOpt(safeConsumed, 1) ?? 0) : null,
    goal: roundOpt(safeGoal, 1) ?? safeGoal,
    remaining,
    exceededBy,
    pct,
    barPct: Math.min(100, Math.max(0, Math.round(rawPct))),
    isExceeded: safeConsumed > safeGoal,
    isReported: Boolean(isReported)
  };
}

/**
 * Pure dashboard aggregation used for instant optimistic UI updates & offline fallback.
 */
export function computeLocalDashboardSummary(
  entries = [],
  profile = {},
  dateStr = todayIsoDate(),
  waterEntries = [],
  weightEntries = [],
  savedGoals = null
) {
  const effectiveGoals = resolveEffectiveGoals(savedGoals, profile);
  const dayEntries = (Array.isArray(entries) ? entries : []).filter((e) => e?.consumed_date === dateStr);
  const totals = { calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0, sugars_g: 0, sat_fat_g: 0, sodium_mg: 0 };
  const reportedCounts = { calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0, sugars_g: 0, sat_fat_g: 0, sodium_mg: 0 };
  const missing = { calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0, sugars_g: 0, sat_fat_g: 0, sodium_mg: 0 };
  const meals = {
    breakfast: { meal_type: "breakfast", entry_count: 0, calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0, entries: [] },
    lunch: { meal_type: "lunch", entry_count: 0, calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0, entries: [] },
    dinner: { meal_type: "dinner", entry_count: 0, calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0, entries: [] },
    snacks: { meal_type: "snacks", entry_count: 0, calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0, entries: [] }
  };

  for (const r of dayEntries) {
    for (const k of Object.keys(totals)) {
      if (r[k] !== null && r[k] !== undefined && Number.isFinite(Number(r[k]))) {
        totals[k] += Number(r[k]);
        reportedCounts[k] += 1;
      } else {
        missing[k] += 1;
      }
    }
    const m = meals[r.meal_type] ? r.meal_type : "snacks";
    meals[m].entry_count += 1;
    meals[m].calories_kcal = roundOpt(meals[m].calories_kcal + Number(r.calories_kcal || 0), 1);
    meals[m].protein_g = roundOpt(meals[m].protein_g + Number(r.protein_g || 0), 1);
    meals[m].carbs_g = roundOpt(meals[m].carbs_g + Number(r.carbs_g || 0), 1);
    meals[m].fat_g = roundOpt(meals[m].fat_g + Number(r.fat_g || 0), 1);
    if (r.fiber_g !== null && r.fiber_g !== undefined && Number.isFinite(Number(r.fiber_g))) {
      meals[m].fiber_g = roundOpt(meals[m].fiber_g + Number(r.fiber_g), 1);
    }
    meals[m].entries.push(r);
  }

  for (const k of Object.keys(totals)) totals[k] = roundOpt(totals[k], 1);

  const calProg = computeNutrientProgress(totals.calories_kcal, effectiveGoals.calories_kcal, dayEntries.length === 0 || reportedCounts.calories_kcal > 0);
  const proProg = computeNutrientProgress(totals.protein_g, effectiveGoals.protein_g, dayEntries.length === 0 || reportedCounts.protein_g > 0);
  const carbProg = computeNutrientProgress(totals.carbs_g, effectiveGoals.carbs_g, dayEntries.length === 0 || reportedCounts.carbs_g > 0);
  const fatProg = computeNutrientProgress(totals.fat_g, effectiveGoals.fat_g, dayEntries.length === 0 || reportedCounts.fat_g > 0);
  const fiberReported = dayEntries.length === 0 ? false : reportedCounts.fiber_g > 0;
  const fiberProg = computeNutrientProgress(totals.fiber_g, effectiveGoals.fiber_g, fiberReported);

  const dayWater = (Array.isArray(waterEntries) ? waterEntries : []).filter((w) => w?.consumed_date === dateStr);
  const waterSummary = computeWaterProgress(dayWater, effectiveGoals.water_ml);
  const weightTrend = computeWeightTrend(weightEntries);

  const weekSeries = computePeriodSummaryAndSeries(entries, waterEntries, weightEntries, {
    endDate: dateStr,
    period: "weekly",
    goals: effectiveGoals
  });

  const insights = [];
  if (dayEntries.length === 0) {
    insights.push("No confirmed food entries logged for this date yet.");
  } else {
    insights.push(
      calProg.isExceeded
        ? `Logged ${dayEntries.length} entry(ies) totaling ${totals.calories_kcal} kcal (${calProg.exceededBy} kcal over goal).`
        : `Logged ${dayEntries.length} entry(ies) totaling ${totals.calories_kcal} kcal (${calProg.remaining} kcal remaining).`
    );
    if (missing.fiber_g > 0) {
      insights.push(`${missing.fiber_g} entry(ies) on ${dateStr} omitted dietary fibre and were excluded rather than converted to zero.`);
    }
  }

  return {
    date: dateStr,
    entry_count: dayEntries.length,
    goals: effectiveGoals,
    totals,
    reported_nutrient_entries: reportedCounts,
    missing_nutrient_entries: missing,
    progress: {
      calories_pct: calProg.pct,
      calories_remaining: roundOpt(effectiveGoals.calories_kcal - totals.calories_kcal, 1),
      calories_remaining_clamped: calProg.remaining,
      calories_exceeded_by: calProg.exceededBy,
      protein_pct: proProg.pct,
      carbs_pct: carbProg.pct,
      fat_pct: fatProg.pct,
      fiber_pct: fiberReported ? fiberProg.pct : 0,
      fiber_reported: fiberReported
    },
    meals,
    weekly_days: weekSeries.daily_series,
    weekly_active_days: weekSeries.logged_days,
    weekly_avg_calories_kcal: weekSeries.averages_per_logged_day?.calories_kcal ?? 0,
    weekly_avg_protein_g: weekSeries.averages_per_logged_day?.protein_g ?? 0,
    water_summary: waterSummary,
    weight_summary: {
      latest_kg: weightTrend.latest_kg,
      latest_date: weightTrend.latest_date,
      previous_kg: weightTrend.previous_kg,
      change_from_previous_kg: weightTrend.change_from_previous_kg,
      change_kg: weightTrend.change_kg,
      entry_count: weightTrend.count
    },
    recent_entries: [...(Array.isArray(entries) ? entries : [])]
      .sort((a, b) => `${b.consumed_date || ""} ${b.consumed_time || ""}`.localeCompare(`${a.consumed_date || ""} ${a.consumed_time || ""}`))
      .slice(0, 5),
    insights,
    disclaimer: "General lifestyle estimates only — not a medical diagnosis, prescription, or clinical nutrition plan."
  };
}

/**
 * Scales normalized Open Food Facts extracted nutrition (per 100g or 100ml) to user serving.
 * Preserves 0 as 0 and null/missing values as null ("Not reported").
 */
export function calculateProductScaledNutrition(productNutrition, quantityValue, quantityUnit) {
  if (!productNutrition) return calculateScaledNutrition(null, quantityValue, quantityUnit);
  const sodiumMg =
    productNutrition.sodium !== null && productNutrition.sodium !== undefined
      ? Number(productNutrition.sodium) * 1000
      : null;
  return calculateScaledNutrition(
    {
      kcal: productNutrition.energyKcal ?? null,
      protein: productNutrition.protein ?? null,
      carbs: productNutrition.carbohydrates ?? null,
      fat: productNutrition.fat ?? null,
      fiber: productNutrition.fiber ?? null,
      sugars: productNutrition.sugars ?? null,
      satFat: productNutrition.saturatedFat ?? null,
      sodiumMg
    },
    quantityValue,
    quantityUnit
  );
}

/**
 * Computes macronutrient calorie contribution percentages from logged totals (P*4, C*4, F*9).
 */
export function calculateMacroSplitPercentages(totals = {}) {
  const pKcal = Math.max(0, Number(totals.protein_g || 0) * 4);
  const cKcal = Math.max(0, Number(totals.carbs_g || 0) * 4);
  const fKcal = Math.max(0, Number(totals.fat_g || 0) * 9);
  const macroKcal = pKcal + cKcal + fKcal;
  if (macroKcal <= 0) {
    return { protein_pct: 0, carbs_pct: 0, fat_pct: 0, macro_calories_kcal: 0 };
  }
  const protein_pct = Math.round((pKcal / macroKcal) * 1000) / 10;
  const carbs_pct = Math.round((cKcal / macroKcal) * 1000) / 10;
  const fat_pct = Math.round((100 - protein_pct - carbs_pct) * 10) / 10;
  return {
    protein_pct,
    carbs_pct,
    fat_pct,
    macro_calories_kcal: Math.round(macroKcal * 10) / 10
  };
}

export function computeWaterProgress(entries = [], goalMl = 2000, dateStr = null) {
  const list = Array.isArray(entries)
    ? (dateStr ? entries.filter((e) => e?.consumed_date === dateStr) : entries)
    : [];
  const safeGoal = Number(goalMl) > 0 ? Number(goalMl) : 2000;
  const totalMl = roundOpt(
    list.reduce((acc, e) => acc + Math.max(0, Number(e?.amount_ml || 0)), 0),
    1
  ) || 0;
  const pct = roundOpt((totalMl / safeGoal) * 100, 1) || 0;
  const remainingMl = Math.max(0, roundOpt(safeGoal - totalMl, 1) || 0);
  const exceededMl = totalMl > safeGoal ? (roundOpt(totalMl - safeGoal, 1) || 0) : 0;
  return {
    entries: list,
    total_ml: totalMl,
    goal_ml: safeGoal,
    progress_pct: pct,
    bar_pct: Math.min(100, Math.max(0, Math.round(pct))),
    remaining_ml: remainingMl,
    exceeded_ml: exceededMl,
    is_exceeded: totalMl > safeGoal,
    entry_count: list.length
  };
}

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export function validateWeightEntry(weightKg, recordedDate = todayIsoDate()) {
  const kg = Number(weightKg);
  if (!Number.isFinite(kg) || kg < 20 || kg > 350) {
    return { valid: false, error: "Weight must be between 20 kg and 350 kg." };
  }
  const cleanDate = String(recordedDate || "").trim();
  if (!ISO_DATE_RE.test(cleanDate)) {
    return { valid: false, error: "Weight entry date must use YYYY-MM-DD format." };
  }
  return { valid: true, error: "", weight_kg: roundOpt(kg, 2), recorded_date: cleanDate };
}

export function isDuplicateWeightEntry(entries = [], candidate = {}) {
  if (!Array.isArray(entries) || entries.length === 0 || !candidate) return false;
  const cReq = String(candidate.client_request_id || "").trim();
  const cDate = String(candidate.recorded_date || "").trim();
  const cTime = String(candidate.recorded_time || "").trim();
  const cKg = roundOpt(Number(candidate.weight_kg), 2);
  return entries.some((w) => {
    if (!w) return false;
    if (cReq && w.client_request_id && w.client_request_id === cReq) return true;
    return (
      w.recorded_date === cDate &&
      w.recorded_time === cTime &&
      roundOpt(Number(w.weight_kg), 2) === cKg
    );
  });
}

/**
 * Safely formats a date string or record (`date`, `recorded_date`, `consumed_date`)
 * into a compact chart label (`MM-DD` for `YYYY-MM-DD`) without ever calling `.slice()` on undefined/null.
 */
export function formatShortChartDateLabel(dateValue, fallback = "—") {
  if (typeof dateValue === "string") {
    const trimmed = dateValue.trim();
    if (!trimmed) return fallback;
    const isoMatch = /^(\d{4})-(\d{2})-(\d{2})(?:[T\s].*)?$/.exec(trimmed);
    if (isoMatch) return `${isoMatch[2]}-${isoMatch[3]}`;
    return trimmed.length <= 5 ? trimmed : fallback;
  }
  if (dateValue && typeof dateValue === "object") {
    const candidate = dateValue.date ?? dateValue.recorded_date ?? dateValue.consumed_date;
    return formatShortChartDateLabel(candidate, fallback);
  }
  return fallback;
}

/**
 * Normalizes weight chart points (`date` or `recorded_date`, numeric `weight_kg`)
 * without inventing missing dates or weights.
 */
export function normalizeWeightChartPoints(points = []) {
  if (!Array.isArray(points)) return [];
  const clean = [];
  for (let i = 0; i < points.length; i++) {
    const pt = points[i];
    if (!pt || typeof pt !== "object") continue;
    if (pt.weight_kg === null || pt.weight_kg === undefined || pt.weight_kg === "") continue;
    const kg = Number(pt.weight_kg);
    if (!Number.isFinite(kg) || kg <= 0) continue;
    const rawDate = pt.date ?? pt.recorded_date ?? null;
    const cleanDate = typeof rawDate === "string" && rawDate.trim() ? rawDate.trim() : null;
    clean.push({
      id: pt.id ?? `pt-${i}`,
      date: cleanDate,
      recorded_date: cleanDate,
      label: formatShortChartDateLabel(cleanDate, "—"),
      weight_kg: roundOpt(kg, 2)
    });
  }
  return clean;
}

export function computeWeightTrend(entries = []) {
  const validEntries = Array.isArray(entries)
    ? entries.filter(
        (w) =>
          w &&
          typeof w === "object" &&
          w.weight_kg !== null &&
          w.weight_kg !== undefined &&
          w.weight_kg !== "" &&
          Number.isFinite(Number(w.weight_kg)) &&
          Number(w.weight_kg) > 0
      )
    : [];

  if (validEntries.length === 0) {
    return {
      entries: [],
      count: 0,
      latest: null,
      previous: null,
      latest_kg: null,
      latest_date: null,
      previous_kg: null,
      previous_date: null,
      change_from_previous_kg: null,
      earliest_kg: null,
      change_kg: null,
      weekly_points: [],
      monthly_points: [],
      sorted: []
    };
  }
  const sorted = [...validEntries].sort((a, b) =>
    `${a.recorded_date || a.date || ""} ${a.recorded_time || ""} ${String(a.id || "").padStart(6, "0")}`.localeCompare(
      `${b.recorded_date || b.date || ""} ${b.recorded_time || ""} ${String(b.id || "").padStart(6, "0")}`
    )
  );
  const earliestRow = sorted[0];
  const latestRow = sorted[sorted.length - 1];
  const prevRow = sorted.length >= 2 ? sorted[sorted.length - 2] : null;

  const earliest = Number(earliestRow.weight_kg);
  const latest = Number(latestRow.weight_kg);
  const previous = prevRow ? Number(prevRow.weight_kg) : null;

  const points = sorted.map((w, idx) => {
    const rawDate = w.recorded_date ?? w.date ?? null;
    const cleanDate = typeof rawDate === "string" && rawDate.trim() ? rawDate.trim() : null;
    return {
      id: w.id ?? `wt-${idx}`,
      date: cleanDate,
      recorded_date: cleanDate,
      weight_kg: roundOpt(Number(w.weight_kg), 2)
    };
  });
  const latestDate =
    (typeof latestRow.recorded_date === "string" && latestRow.recorded_date.trim()) ||
    (typeof latestRow.date === "string" && latestRow.date.trim()) ||
    todayIsoDate();
  const weekCutoff = shiftIsoDate(latestDate, -6);
  const monthCutoff = shiftIsoDate(latestDate, -29);

  return {
    entries: [...sorted].reverse(),
    count: sorted.length,
    latest: latestRow,
    previous: prevRow,
    latest_kg: roundOpt(latest, 2),
    latest_date:
      (typeof latestRow.recorded_date === "string" && latestRow.recorded_date.trim()) ||
      (typeof latestRow.date === "string" && latestRow.date.trim()) ||
      null,
    previous_kg: previous !== null ? roundOpt(previous, 2) : null,
    previous_date:
      (typeof prevRow?.recorded_date === "string" && prevRow.recorded_date.trim()) ||
      (typeof prevRow?.date === "string" && prevRow.date.trim()) ||
      null,
    change_from_previous_kg: previous !== null ? roundOpt(latest - previous, 2) : null,
    earliest_kg: roundOpt(earliest, 2),
    change_kg: sorted.length >= 2 ? roundOpt(latest - earliest, 2) : null,
    weekly_points: points.filter((p) => !p.date || p.date >= weekCutoff),
    monthly_points: points.filter((p) => !p.date || p.date >= monthCutoff),
    sorted
  };
}

/**
 * Pure 7-day (weekly) and 30-day (monthly) nutrition, water & weight summary calculator.
 * Uses actual saved records only; never treats days without food logs as zero-calorie days in averages.
 */
export function computePeriodSummaryAndSeries(
  diaryEntries = [],
  waterEntries = [],
  weightEntries = [],
  { endDate = todayIsoDate(), period = "weekly", goals = DEFAULT_NUTRITION_GOALS } = {}
) {
  const numDays = period === "monthly" ? 30 : 7;
  const startDate = shiftIsoDate(endDate, -(numDays - 1));
  const dayMap = new Map();

  for (let i = 0; i < numDays; i++) {
    const dIso = shiftIsoDate(startDate, i);
    dayMap.set(dIso, {
      date: dIso,
      calories_kcal: 0,
      protein_g: 0,
      carbs_g: 0,
      fat_g: 0,
      fiber_g: 0,
      fiber_reported_count: 0,
      water_ml: 0,
      entry_count: 0
    });
  }

  const periodFood = (Array.isArray(diaryEntries) ? diaryEntries : []).filter(
    (e) => e?.consumed_date && e.consumed_date >= startDate && e.consumed_date <= endDate
  );
  const totals = { calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: 0 };
  let totalFiberReportedEntries = 0;

  for (const r of periodFood) {
    const d = dayMap.get(r.consumed_date);
    if (!d) continue;
    d.entry_count += 1;
    const kcal = Number(r.calories_kcal || 0);
    const pro = Number(r.protein_g || 0);
    const carb = Number(r.carbs_g || 0);
    const fat = Number(r.fat_g || 0);
    d.calories_kcal = roundOpt(d.calories_kcal + kcal, 1);
    d.protein_g = roundOpt(d.protein_g + pro, 1);
    d.carbs_g = roundOpt(d.carbs_g + carb, 1);
    d.fat_g = roundOpt(d.fat_g + fat, 1);
    totals.calories_kcal += kcal;
    totals.protein_g += pro;
    totals.carbs_g += carb;
    totals.fat_g += fat;
    if (r.fiber_g !== null && r.fiber_g !== undefined && Number.isFinite(Number(r.fiber_g))) {
      const fib = Number(r.fiber_g);
      d.fiber_g = roundOpt(d.fiber_g + fib, 1);
      d.fiber_reported_count += 1;
      totals.fiber_g += fib;
      totalFiberReportedEntries += 1;
    }
  }

  for (const w of Array.isArray(waterEntries) ? waterEntries : []) {
    if (!w?.consumed_date || w.consumed_date < startDate || w.consumed_date > endDate) continue;
    const d = dayMap.get(w.consumed_date);
    if (!d) continue;
    d.water_ml = roundOpt(d.water_ml + Math.max(0, Number(w.amount_ml || 0)), 1);
  }

  const daily_series = Array.from(dayMap.values());
  const activeFoodDays = daily_series.filter((d) => d.entry_count > 0);
  const logged_days = activeFoodDays.length;
  const fiberActiveDays = daily_series.filter((d) => d.fiber_reported_count > 0);

  const waterDays = daily_series.filter((d) => d.water_ml > 0);
  const totalWaterMl = roundOpt(daily_series.reduce((s, d) => s + d.water_ml, 0), 1) || 0;

  const periodWeights = (Array.isArray(weightEntries) ? weightEntries : [])
    .filter((w) => w?.recorded_date && w.recorded_date >= startDate && w.recorded_date <= endDate);
  const weightTrend = computeWeightTrend(periodWeights);

  const averages_per_logged_day =
    logged_days > 0
      ? {
          calories_kcal: roundOpt(totals.calories_kcal / logged_days, 1),
          protein_g: roundOpt(totals.protein_g / logged_days, 1),
          carbs_g: roundOpt(totals.carbs_g / logged_days, 1),
          fat_g: roundOpt(totals.fat_g / logged_days, 1),
          fiber_g: fiberActiveDays.length > 0 ? roundOpt(totals.fiber_g / fiberActiveDays.length, 1) : null
        }
      : null;

  return {
    period: period === "monthly" ? "monthly" : "weekly",
    start_date: startDate,
    end_date: endDate,
    total_days: numDays,
    logged_days,
    total_entries: periodFood.length,
    totals: {
      calories_kcal: roundOpt(totals.calories_kcal, 1) || 0,
      protein_g: roundOpt(totals.protein_g, 1) || 0,
      carbs_g: roundOpt(totals.carbs_g, 1) || 0,
      fat_g: roundOpt(totals.fat_g, 1) || 0,
      fiber_g: totalFiberReportedEntries > 0 ? roundOpt(totals.fiber_g, 1) : null
    },
    averages_per_logged_day,
    water_summary: {
      total_ml: totalWaterMl,
      days_logged: waterDays.length,
      avg_per_water_day_ml: waterDays.length > 0 ? roundOpt(totalWaterMl / waterDays.length, 1) : null
    },
    weight_trend: {
      entry_count: weightTrend.count,
      start_kg: weightTrend.earliest_kg,
      end_kg: weightTrend.latest_kg,
      change_kg: weightTrend.change_kg,
      previous_kg: weightTrend.previous_kg,
      change_from_previous_kg: weightTrend.change_from_previous_kg
    },
    weight_series: weightTrend.sorted.map((w) => ({
      id: w.id,
      date: w.recorded_date,
      weight_kg: Number(w.weight_kg)
    })),
    daily_series,
    goals: resolveEffectiveGoals(goals, null),
    disclaimer: "Summaries reflect actual logged entries only; days without entries are excluded from active-day averages."
  };
}

export function formatFriendlyDate(isoDate = todayIsoDate()) {
  try {
    const d = new Date(`${isoDate}T12:00:00`);
    if (Number.isNaN(d.getTime())) return isoDate;
    return d.toLocaleDateString("en-IN", {
      weekday: "short",
      day: "numeric",
      month: "short",
      year: "numeric"
    });
  } catch {
    return isoDate;
  }
}

/**
 * Resolves a food category string cleanly without inventing misleading categories.
 * - Preserves any non-empty category string from the record or user input.
 * - Falls back strictly to the caller-provided explicit default (default `""` for DB items).
 */
export function resolveFoodCategory(foodOrCategory, fallbackCategory = "") {
  const raw =
    foodOrCategory && typeof foodOrCategory === "object"
      ? foodOrCategory.category ?? foodOrCategory.food_category ?? ""
      : foodOrCategory;
  const trimmed = typeof raw === "string" ? raw.trim() : "";
  if (trimmed) return trimmed;
  return typeof fallbackCategory === "string" ? fallbackCategory : "";
}

export const CALCULATED_ESTIMATE_NOTE_MARKER = "calculated_recipe_estimate (needs verification)";

export function isCalculatedEstimateFood(foodOrEntry) {
  if (!foodOrEntry || typeof foodOrEntry !== "object") return false;
  const dq = String(foodOrEntry.dataQuality || "").toLowerCase();
  const ns = String(foodOrEntry.nutritionStatus || "").toLowerCase();
  const notesLower = String(foodOrEntry.notes || "").toLowerCase();
  return Boolean(
    foodOrEntry.isCalculatedEstimate ||
      dq === "calculated_recipe_estimate" ||
      ns === "calculated_recipe_estimate" ||
      notesLower.includes("calculated_recipe_estimate")
  );
}

/**
 * Resolves the nutrition verification status label separately from how the meal was logged
 * (`entry_source`: ai_scan vs barcode_scan vs manual).
 */
export function resolveDiaryNutritionStatusInfo(entry) {
  const nst = String(entry?.nutrition_source_type || "").trim().toLowerCase();
  const calc = isCalculatedEstimateFood(entry);
  if (nst === "verified_database") {
    return { label: "Verified Database", isCalculatedEstimate: false, needsReview: false };
  }
  if (nst === "open_food_facts") {
    return { label: "Open Food Facts", isCalculatedEstimate: false, needsReview: false };
  }
  if (nst === "unverified_database") {
    if (calc) {
      return {
        label: "Calculated Estimate (Needs Review)",
        isCalculatedEstimate: true,
        needsReview: true
      };
    }
    return { label: "Unverified Database", isCalculatedEstimate: false, needsReview: true };
  }
  return { label: "User-Entered", isCalculatedEstimate: false, needsReview: true };
}

/**
 * Builds a verified/unverified Indian Food DB diary entry payload from selected DB item & serving.
 * Database items are never treated as custom foods and preserve existing DB categories safely.
 */
export function buildSelectedFoodDiaryPayload({
  selectedFood,
  mealType = "lunch",
  consumedDate = "",
  consumedTime = "",
  quantityValue,
  quantityUnit = "g",
  customServingGrams = null,
  notes = "",
  entrySource = "",
  clientRequestId = ""
}) {
  if (!selectedFood || typeof selectedFood !== "object") {
    throw new Error("Select a food first.");
  }
  const qtyNum = Number(quantityValue);
  if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
    throw new Error("Please enter a valid positive quantity.");
  }
  const scaled = calculateScaledNutrition(selectedFood, qtyNum, quantityUnit, customServingGrams);
  const nutritionType =
    selectedFood.nutritionStatus === "user_entered" ||
    selectedFood.dataQuality === "user_entered" ||
    selectedFood.source === "user_entered"
      ? "user_entered_estimate"
      : selectedFood.nutritionStatus === "verified" && !selectedFood.isCalculatedEstimate
      ? "verified_database"
      : "unverified_database";

  const cleanEntrySource = String(entrySource || "").trim();
  const resolvedEntrySource =
    cleanEntrySource || (nutritionType === "user_entered_estimate" ? "custom_manual" : "indian_db_manual");

  const cleanUserNotes = String(notes || "").trim();
  const needsCalcNote = isCalculatedEstimateFood(selectedFood);
  const hasCalcNote = cleanUserNotes.toLowerCase().includes("calculated_recipe_estimate");
  const finalNotes = needsCalcNote && !hasCalcNote
    ? (cleanUserNotes ? `${CALCULATED_ESTIMATE_NOTE_MARKER} — ${cleanUserNotes}` : CALCULATED_ESTIMATE_NOTE_MARKER)
    : cleanUserNotes;

  return {
    client_request_id: clientRequestId || generateClientRequestId("manual"),
    entry_source: resolvedEntrySource,
    nutrition_source_type: nutritionType,
    meal_type: mealType || "lunch",
    consumed_date: String(consumedDate || "").trim() || todayIsoDate(),
    consumed_time: String(consumedTime || "").trim() || currentTimeHm(),
    food_name: selectedFood.name,
    brand_or_region: selectedFood.brand || selectedFood.region || "",
    food_category: resolveFoodCategory(selectedFood, ""),
    database_record_id: selectedFood.customFoodId ? "" : (selectedFood.id || ""),
    nova_group: selectedFood.novaGroup ?? null,
    quantity_value: qtyNum,
    quantity_unit: quantityUnit,
    grams_equivalent: scaled?.gramsEquivalent ?? null,
    calories_kcal: scaled?.calories_kcal ?? null,
    protein_g: scaled?.protein_g ?? null,
    carbs_g: scaled?.carbs_g ?? null,
    fat_g: scaled?.fat_g ?? null,
    fiber_g: scaled?.fiber_g ?? null,
    sugars_g: scaled?.sugars_g ?? null,
    sat_fat_g: scaled?.sat_fat_g ?? null,
    sodium_mg: scaled?.sodium_mg ?? null,
    notes: finalNotes
  };
}

export function getCustomFoodDefaultCategory(customKind = "food") {
  return customKind === "packaged_product" ? "Packaged Food" : "Custom Food";
}

export function buildCustomFoodLibraryPayload({
  customKind = "food",
  entryMode = "per_portion",
  customName = "",
  customBrand = "",
  customCategory = "",
  customBarcode = "",
  parsedCustomRaw = {},
  quantityValue,
  quantityUnit = "g",
  notes = "",
  clientRequestId = ""
}) {
  const defaultCategory = getCustomFoodDefaultCategory(customKind);
  const qtyNum = Number(quantityValue);
  return {
    client_request_id: clientRequestId || `${generateClientRequestId("manual")}-lib`,
    food_name: String(customName || "").trim(),
    brand: String(customBrand || "").trim(),
    food_category: resolveFoodCategory(customCategory, defaultCategory),
    barcode: String(customBarcode || "").trim(),
    item_kind: customKind,
    serving_size: entryMode === "per_100" ? 100 : qtyNum,
    serving_unit: entryMode === "per_100" ? (quantityUnit === "ml" ? "ml" : "g") : quantityUnit,
    nutrition_basis:
      entryMode === "per_100"
        ? quantityUnit === "ml"
          ? "per_100ml"
          : "per_100g"
        : "per_portion",
    calories_kcal: parsedCustomRaw.calories_kcal ?? null,
    protein_g: parsedCustomRaw.protein_g ?? null,
    carbs_g: parsedCustomRaw.carbs_g ?? null,
    fat_g: parsedCustomRaw.fat_g ?? null,
    fiber_g: parsedCustomRaw.fiber_g ?? null,
    sugars_g: parsedCustomRaw.sugars_g ?? null,
    sat_fat_g: parsedCustomRaw.sat_fat_g ?? null,
    sodium_mg: parsedCustomRaw.sodium_mg ?? null,
    notes: String(notes || "").trim()
  };
}

export function buildCustomFoodDiaryPayload({
  customKind = "food",
  entryMode = "per_portion",
  customName = "",
  customBrand = "",
  customCategory = "",
  customBarcode = "",
  parsedCustomRaw = {},
  mealType = "lunch",
  consumedDate = "",
  consumedTime = "",
  quantityValue,
  quantityUnit = "g",
  notes = "",
  clientRequestId = ""
}) {
  const qtyNum = Number(quantityValue);
  if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
    throw new Error("Quantity must be greater than 0.");
  }
  const finalMetrics = calculateCustomNutrition(parsedCustomRaw, entryMode, qtyNum, quantityUnit);
  const defaultCategory = getCustomFoodDefaultCategory(customKind);
  const resolvedBrand =
    String(customBrand || "").trim() ||
    (customKind === "packaged_product" ? "User-Entered Product" : "User-Entered");

  return {
    client_request_id: clientRequestId || generateClientRequestId("manual"),
    entry_source: "custom_manual",
    nutrition_source_type: "user_entered_estimate",
    meal_type: mealType || "lunch",
    consumed_date: String(consumedDate || "").trim() || todayIsoDate(),
    consumed_time: String(consumedTime || "").trim() || currentTimeHm(),
    food_name: String(customName || "").trim(),
    brand_or_region: resolvedBrand,
    food_category: resolveFoodCategory(customCategory, defaultCategory),
    barcode: String(customBarcode || "").trim(),
    quantity_value: qtyNum,
    quantity_unit: quantityUnit,
    grams_equivalent: finalMetrics.gramsEquivalent ?? null,
    calories_kcal: finalMetrics.calories_kcal,
    protein_g: finalMetrics.protein_g,
    carbs_g: finalMetrics.carbs_g,
    fat_g: finalMetrics.fat_g,
    fiber_g: finalMetrics.fiber_g,
    sugars_g: finalMetrics.sugars_g,
    sat_fat_g: finalMetrics.sat_fat_g,
    sodium_mg: finalMetrics.sodium_mg,
    notes: String(notes || "").trim()
  };
}

/**
 * Validates Stage 2.50 manual & custom food inputs:
 * - Food name non-empty
 * - Serving weight > 0
 * - Required nutrients (calories_kcal, protein_g, carbs_g, fat_g) valid non-negative numbers (when required)
 * - Optional nutrients (fiber_g, sugars_g, sat_fat_g, sodium_mg) stay null when empty and reject negatives/NaN
 */
export function validateManualFoodInput({
  foodName = "",
  calories = "",
  protein = "",
  carbs = "",
  fat = "",
  fiber = "",
  sugars = "",
  satFat = "",
  sodium = "",
  servingWeightGrams = 100,
  requireCoreMacros = true
} = {}) {
  const cleanName = String(foodName || "").trim();
  if (!cleanName) {
    return { valid: false, error: "Food name cannot be empty.", parsed: null };
  }

  const grams = Number(servingWeightGrams);
  if (!Number.isFinite(grams) || grams <= 0) {
    return { valid: false, error: "Serving weight must be greater than 0.", parsed: null };
  }

  const parseField = (rawVal, isRequired) => {
    if (rawVal === null || rawVal === undefined) {
      return isRequired ? Number.NaN : null;
    }
    const str = String(rawVal).trim();
    if (!str) {
      return isRequired ? Number.NaN : null;
    }
    const n = Number(str);
    if (!Number.isFinite(n) || n < 0) return Number.NaN;
    return n;
  };

  const parsed = {
    calories_kcal: parseField(calories, requireCoreMacros),
    protein_g: parseField(protein, requireCoreMacros),
    carbs_g: parseField(carbs, requireCoreMacros),
    fat_g: parseField(fat, requireCoreMacros),
    fiber_g: parseField(fiber, false),
    sugars_g: parseField(sugars, false),
    sat_fat_g: parseField(satFat, false),
    sodium_mg: parseField(sodium, false)
  };

  if (requireCoreMacros) {
    const missingRequired = ["calories_kcal", "protein_g", "carbs_g", "fat_g"].some((k) =>
      Number.isNaN(parsed[k])
    );
    if (missingRequired) {
      return {
        valid: false,
        error: "Calories, protein, carbohydrates, and fat are required and must be 0 or greater.",
        parsed: null
      };
    }
  }

  if (Object.values(parsed).some((v) => Number.isNaN(v))) {
    return {
      valid: false,
      error: "Nutrition values must be valid non-negative numbers (leave optional fields blank if unavailable).",
      parsed: null
    };
  }

  return { valid: true, error: "", grams, parsed };
}

/**
 * Converts a saved Custom Food record from the user's library into a normalized searchable item
 * so saved custom foods appear in future searches, Food Details, and Favorites cleanly marked `user_entered`.
 */
export function mapCustomFoodToSearchRecord(customFood) {
  if (!customFood || typeof customFood !== "object" || !customFood.food_name) return null;
  const basis = customFood.nutrition_basis || "per_portion";
  const unit = customFood.serving_unit || "g";
  const srvQty = Number(customFood.serving_size) > 0 ? Number(customFood.serving_size) : 100;
  const inferredGrams = inferGramEquivalent(srvQty, unit, null) || 100;

  // Convert stored custom food nutrients cleanly to a per-100g/100ml baseline for unified scaling
  const factorTo100 =
    basis === "per_100g" || basis === "per_100ml"
      ? 1
      : 100.0 / inferredGrams;

  const to100 = (val, dec = 2) => {
    if (val === null || val === undefined || val === "") return null;
    const n = Number(val);
    if (!Number.isFinite(n)) return null;
    return roundOpt(n * factorTo100, dec);
  };

  const cid = customFood.id ?? customFood.client_request_id ?? customFood.food_name.toLowerCase();
  return {
    id: `CUSTOM_${cid}`,
    customFoodId: customFood.id ?? null,
    code: `CUSTOM_${cid}`,
    barcode: customFood.barcode || "",
    name: customFood.food_name,
    indianName: customFood.food_name,
    englishName: customFood.food_name,
    altNames: "",
    region: "User-Entered",
    category: customFood.food_category || "Custom Food",
    dietaryType: "unverified",
    recordType: customFood.item_kind === "packaged_product" ? "packaged_product" : "recipe",
    isRecipe: customFood.item_kind !== "packaged_product",
    basis: basis === "per_100ml" ? "per_100ml" : "per_100g",
    brand: customFood.brand || "User-Entered",
    ingredientsText: customFood.notes || "",
    servingUnit: unit,
    servingGrams: basis === "per_portion" ? inferredGrams : null,
    servingOptions:
      basis === "per_portion"
        ? [
            { unit, label: `${srvQty} ${unit} (${inferredGrams}g)`, grams: inferredGrams },
            { unit: "g", label: "100 g", grams: 100 }
          ]
        : null,
    kcal: to100(customFood.calories_kcal, 1),
    protein: to100(customFood.protein_g, 2),
    carbs: to100(customFood.carbs_g, 2),
    fat: to100(customFood.fat_g, 2),
    fiber: to100(customFood.fiber_g, 2),
    sugars: to100(customFood.sugars_g, 2),
    freeSugar: null,
    satFat: to100(customFood.sat_fat_g, 2),
    sodiumMg: to100(customFood.sodium_mg, 1),
    calciumMg: null,
    ironMg: null,
    potassiumMg: null,
    vitCMg: null,
    nutritionStatus: "user_entered",
    dataQuality: "user_entered",
    qualityStatus: "user_entered",
    qualityFlags: "user_entered",
    needsReview: true,
    isUserEntered: true,
    source: "user_entered",
    sourceReference: customFood.notes || "User-entered custom food",
    foodImageUri: customFood.food_image_uri || "",
    duplicateVariantsCount: 1
  };
}

export function buildFavoriteKeyForCandidate(candidate = {}) {
  if (!candidate || typeof candidate !== "object") return "";
  if (candidate.food_key) return String(candidate.food_key).trim().toLowerCase();
  const srcType = candidate.source_type || (candidate.customFoodId ? "custom_food" : "indian_db");
  const barcode = String(candidate.barcode || "").trim().toLowerCase();
  const dbId = String(candidate.database_record_id || candidate.id || "").trim().toLowerCase();
  const name = String(candidate.food_name || candidate.name || "").trim().toLowerCase();
  if (srcType === "open_food_facts" && barcode) return `open_food_facts:${barcode}`;
  if (srcType === "custom_food") return `custom_food:${name}|${String(candidate.brand_or_region || candidate.brand || "").trim().toLowerCase()}`;
  return `indian_db:${dbId || name}`;
}

export function rescaleDiaryEntryForServing(entry, newQty, newUnit, resolvedFoodItem = null) {
  const q = Number(newQty);
  if (!entry || !Number.isFinite(q) || q <= 0) return null;

  // When the underlying food DB record is available, rescale directly from its authoritative
  // per-100g/unit composition so food-specific serving weights (e.g. 325.5 g plate) apply and
  // repeated serving edits never accumulate 1-decimal rounding drift.
  if (
    resolvedFoodItem &&
    typeof resolvedFoodItem === "object" &&
    resolvedFoodItem.kcal !== null &&
    resolvedFoodItem.kcal !== undefined
  ) {
    const directScaled = calculateScaledNutrition(resolvedFoodItem, q, newUnit);
    if (directScaled && directScaled.gramsEquivalent !== null) {
      return {
        quantity_value: q,
        quantity_unit: newUnit,
        grams_equivalent: directScaled.gramsEquivalent,
        calories_kcal: directScaled.calories_kcal,
        protein_g: directScaled.protein_g,
        carbs_g: directScaled.carbs_g,
        fat_g: directScaled.fat_g,
        fiber_g: directScaled.fiber_g,
        sugars_g: directScaled.sugars_g,
        sat_fat_g: directScaled.sat_fat_g,
        sodium_mg: directScaled.sodium_mg
      };
    }
  }

  const oldGrams =
    entry.grams_equivalent !== null && entry.grams_equivalent !== undefined && Number(entry.grams_equivalent) > 0
      ? Number(entry.grams_equivalent)
      : inferGramEquivalent(entry.quantity_value || 100, entry.quantity_unit || "g", resolvedFoodItem) ||
        Number(entry.quantity_value) ||
        100;
  const nextGrams =
    newUnit === entry.quantity_unit
      ? Math.round(oldGrams * (q / (Number(entry.quantity_value) || 1)) * 10) / 10
      : inferGramEquivalent(q, newUnit, resolvedFoodItem);
  const ratio = nextGrams && oldGrams ? nextGrams / oldGrams : q / (Number(entry.quantity_value) || 1);
  const scaleOpt = (v) => (v === null || v === undefined ? null : Math.round(Number(v) * ratio * 10) / 10);
  return {
    quantity_value: q,
    quantity_unit: newUnit,
    grams_equivalent: nextGrams,
    calories_kcal: scaleOpt(entry.calories_kcal),
    protein_g: scaleOpt(entry.protein_g),
    carbs_g: scaleOpt(entry.carbs_g),
    fat_g: scaleOpt(entry.fat_g),
    fiber_g: scaleOpt(entry.fiber_g),
    sugars_g: scaleOpt(entry.sugars_g),
    sat_fat_g: scaleOpt(entry.sat_fat_g),
    sodium_mg: scaleOpt(entry.sodium_mg)
  };
}

export function isDuplicateFavorite(favoriteFoods = [], candidate = {}) {
  if (!Array.isArray(favoriteFoods) || favoriteFoods.length === 0) return false;
  const candKey = buildFavoriteKeyForCandidate(candidate);
  const candName = String(candidate.food_name || candidate.name || "").trim().toLowerCase();
  const candDbId = String(candidate.database_record_id || candidate.id || "").trim().toLowerCase();
  const candBarcode = String(candidate.barcode || "").trim().toLowerCase();

  return favoriteFoods.some((fav) => {
    if (!fav) return false;
    const fk = String(fav.food_key || "").trim().toLowerCase();
    if (candKey && fk && fk === candKey) return true;
    const fid = String(fav.database_record_id || "").trim().toLowerCase();
    if (candDbId && fid && fid === candDbId) return true;
    const fbc = String(fav.barcode || "").trim().toLowerCase();
    if (candBarcode && fbc && fbc === candBarcode) return true;
    const fnm = String(fav.food_name || "").trim().toLowerCase();
    return Boolean(candName && fnm && candName === fnm && fav.source_type === (candidate.source_type || fav.source_type));
  });
}
