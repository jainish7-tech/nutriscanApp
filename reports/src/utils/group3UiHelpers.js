import { MEAL_TYPES, todayIsoDate } from "./nutritionCalculator.js";

/**
 * Pure helper utilities for Stage 2.54 Group 3 Stitch integration:
 * Daily Nutrition Dashboard, Food Search, Manual Food Entry, Food Details,
 * Custom Foods & Favorites.
 *
 * Strictly preserves real persisted values and missing-null semantics.
 */

const MONTH_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/**
 * Formats YYYY-MM-DD as "Today, Dec 8", "Yesterday, Dec 7", "Tomorrow, Dec 9",
 * or "Dec 5" matching Stitch Daily Nutrition header formatting.
 */
export function formatFriendlyDayLabel(isoDateStr, todayIso = todayIsoDate()) {
  const raw = String(isoDateStr || "").trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    return raw || "Selected Date";
  }
  const parsed = new Date(`${raw}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) {
    return raw;
  }
  const monthLabel = MONTH_SHORT[parsed.getMonth()] || "";
  const dayNum = parsed.getDate();
  const shortDate = `${monthLabel} ${dayNum}`;

  if (raw === todayIso) {
    return `Today, ${shortDate}`;
  }
  const todayDate = new Date(`${todayIso}T12:00:00`);
  if (!Number.isNaN(todayDate.getTime())) {
    const diffDays = Math.round((parsed.getTime() - todayDate.getTime()) / 86400000);
    if (diffDays === -1) return `Yesterday, ${shortDate}`;
    if (diffDays === 1) return `Tomorrow, ${shortDate}`;
  }
  return shortDate;
}

/**
 * Classifies selected ISO date relative to today: "past" | "today" | "future".
 */
export function classifyDateRelativeToToday(isoDateStr, todayIso = todayIsoDate()) {
  const raw = String(isoDateStr || "").trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) return "today";
  if (raw === todayIso) return "today";
  return raw > todayIso ? "future" : "past";
}

/**
 * Computes meal-level calorie totals and percentage contribution shares
 * strictly from logged diary entries without fabricating entries or totals.
 */
export function computeMealCalorieShares(entries = [], totalCalories = null) {
  const list = Array.isArray(entries) ? entries : [];
  const totalsByMeal = Object.fromEntries(MEAL_TYPES.map((m) => [m.key, { kcal: 0, count: 0 }]));

  for (const item of list) {
    if (!item) continue;
    const key = totalsByMeal[item.meal_type] ? item.meal_type : "snacks";
    const kcal = Number.isFinite(Number(item.calories_kcal)) ? Math.max(0, Number(item.calories_kcal)) : 0;
    totalsByMeal[key].kcal += kcal;
    totalsByMeal[key].count += 1;
  }

  const computedSum = Object.values(totalsByMeal).reduce((s, m) => s + m.kcal, 0);
  const denom =
    Number.isFinite(Number(totalCalories)) && Number(totalCalories) > 0
      ? Number(totalCalories)
      : computedSum;

  return MEAL_TYPES.map((m) => {
    const row = totalsByMeal[m.key];
    const kcal = Math.round(row.kcal);
    const pct = denom > 0 ? Math.round((row.kcal / denom) * 100) : 0;
    return {
      key: m.key,
      label: m.label,
      count: row.count,
      kcal,
      pct
    };
  });
}

/**
 * Formats serving quantity summary cleanly for Stitch hero & preview cards.
 */
export function buildSelectedServingSummary(qtyNum, unit = "g", gramsEquivalent = null, isLiquid = false) {
  const q = Number(qtyNum);
  const qtyText = Number.isFinite(q) && q > 0 ? String(Math.round(q * 10) / 10) : "?";
  const u = String(unit || "g");
  if (u === "g" || u === "ml") {
    return `${qtyText} ${u}`;
  }
  const eq = Number(gramsEquivalent);
  const massUnit = isLiquid ? "ml" : "g";
  if (Number.isFinite(eq) && eq > 0) {
    return `${qtyText} ${u} (${Math.round(eq * 10) / 10} ${massUnit})`;
  }
  return `${qtyText} ${u}`;
}

/**
 * Updates recent search queries case-insensitively with newest first and bounded cap.
 */
export function buildRecentSearchTerms(prevList = [], nextTerm = "", maxItems = 6) {
  const clean = String(nextTerm || "").trim();
  const base = Array.isArray(prevList) ? prevList.filter((t) => typeof t === "string" && t.trim()) : [];
  if (!clean) return base.slice(0, maxItems);
  const filtered = base.filter((t) => t.trim().toLowerCase() !== clean.toLowerCase());
  return [clean, ...filtered].slice(0, maxItems);
}

/**
 * Converts a saved Favorite Food record into the normalized item shape expected by
 * FoodDetailsScreen (`mode="indian"`) so Favorites can open full serving-size adjustment.
 */
export function mapFavoriteToDetailRecord(fav) {
  if (!fav || typeof fav !== "object") return null;
  const isMl = fav.basis === "per_100ml" || fav.serving_unit === "ml";
  return {
    id: fav.food_key || `fav-${fav.id}`,
    customFoodId: String(fav.source_type || "") === "custom_food" ? fav.id : null,
    isUserEntered: String(fav.source_type || "") === "custom_food",
    name: fav.food_name || "Saved Food",
    brand: fav.brand_or_region || "",
    region: fav.brand_or_region || "Saved",
    category: fav.food_category || "Favorite",
    barcode: fav.barcode || "",
    dietaryType: "vegetarian",
    recordType: fav.source_type === "packaged_product" ? "packaged_product" : "indian_food",
    basis: isMl ? "per_100ml" : "per_100g",
    source: fav.source_type === "open_food_facts" ? "Open Food Facts" : fav.source_type === "custom_food" ? "Custom Foods" : "Saved Favorite",
    nutritionStatus: fav.nutrition_source_type === "verified_database" ? "verified" : "user_entered",
    dataQuality: fav.nutrition_source_type === "verified_database" ? "verified" : "user_entered",
    novaGroup: fav.nova_group ?? null,
    servingUnit: fav.serving_unit || (isMl ? "ml" : "g"),
    kcal: fav.calories_kcal ?? null,
    protein: fav.protein_g ?? null,
    carbs: fav.carbs_g ?? null,
    fat: fav.fat_g ?? null,
    fiber: fav.fiber_g ?? null,
    sugars: fav.sugars_g ?? null,
    satFat: fav.sat_fat_g ?? null,
    sodiumMg: fav.sodium_mg ?? null
  };
}

/**
 * Sorts saved custom foods or favorites by recent order or alphabetical A-Z.
 */
export function sortSavedFoodItems(items = [], mode = "recent") {
  const list = Array.isArray(items) ? [...items] : [];
  if (mode === "az") {
    return list.sort((a, b) =>
      String(a?.food_name || "").localeCompare(String(b?.food_name || ""), undefined, { sensitivity: "base" })
    );
  }
  return list;
}
