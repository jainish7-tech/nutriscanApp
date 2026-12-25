/**
 * Pure helper functions for normalizing Open Food Facts product images
 * and nutrition fields in NutriScan.
 */

const VALID_IMAGE_URL_RE = /^https?:\/\/.+/i;

/**
 * Collects unique, valid HTTP(S) image URLs for a product in priority order.
 * Prevents duplicate URLs and rejects empty/invalid values.
 *
 * @param {object|null|undefined} product
 * @returns {string[]}
 */
export function getUniqueProductImageUrls(product) {
  if (!product || typeof product !== "object") {
    return [];
  }

  const candidates = [
    product.image_front_url,
    product.image_url,
    product.image_front_small_url
  ];

  const displayImages = product.selected_images?.front?.display;
  if (displayImages && typeof displayImages === "object") {
    for (const val of Object.values(displayImages)) {
      if (typeof val === "string") {
        candidates.push(val);
      }
    }
  }

  const seen = new Set();
  const uniqueUrls = [];

  for (const raw of candidates) {
    if (typeof raw !== "string") continue;
    const trimmed = raw.trim();
    if (!trimmed || !VALID_IMAGE_URL_RE.test(trimmed)) continue;

    // Normalize protocol/trailing slash only for deduplication comparison
    const dedupeKey = trimmed.replace(/^http:\/\//i, "https://").toLowerCase();
    if (seen.has(dedupeKey)) continue;

    seen.add(dedupeKey);
    uniqueUrls.push(trimmed);
  }

  return uniqueUrls;
}

/**
 * Parses a nutrition metric into a non-negative finite number, or null if missing/invalid.
 * Preserves 0 as a valid value.
 *
 * @param {unknown} value
 * @returns {number|null}
 */
export function parseNutritionNumber(value) {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  if (typeof value === "boolean") {
    return null;
  }
  const num = typeof value === "number" ? value : Number(String(value).trim());
  if (!Number.isFinite(num) || num < 0) {
    return null;
  }
  return num;
}

/**
 * Formats a numeric nutrition value cleanly for display.
 *
 * @param {number|null} value
 * @param {number} decimals
 * @returns {string}
 */
export function formatNutritionValue(value, decimals = 1) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Not reported";
  }
  const factor = 10 ** decimals;
  const rounded = Math.round(value * factor) / factor;
  const safeValue = Object.is(rounded, -0) ? 0 : rounded;
  return Number.isInteger(safeValue) ? String(safeValue) : safeValue.toFixed(decimals).replace(/\.0+$/, "");
}

function extractEnergyKcal(nutriments, basisLabel) {
  const directKcal = parseNutritionNumber(nutriments["energy-kcal_100g"]);
  if (directKcal !== null) {
    return directKcal;
  }

  const energyKj100g = parseNutritionNumber(nutriments["energy-kj_100g"]);
  if (energyKj100g !== null) {
    return energyKj100g / 4.184;
  }

  const energy100g = parseNutritionNumber(nutriments.energy_100g);
  if (energy100g !== null) {
    const unit = String(nutriments.energy_unit || "kJ").trim().toLowerCase();
    return unit === "kcal" ? energy100g : energy100g / 4.184;
  }

  // Fallback to *_value only when the product's declared nutrition basis is per 100g/100ml
  if (basisLabel === "100g" || basisLabel === "100ml") {
    const valueKcal = parseNutritionNumber(nutriments["energy-kcal_value"]);
    if (valueKcal !== null) {
      const unit = String(nutriments["energy-kcal_unit"] || "kcal").trim().toLowerCase();
      if (unit === "kcal") {
        return valueKcal;
      }
    }
  }

  return null;
}

/**
 * Maps Open Food Facts `nutriments` into clean, structured nutrition cards
 * with proper fallback handling for missing values and unit conversions.
 *
 * @param {object|null|undefined} product
 */
export function extractProductNutrition(product) {
  const nutriments = (product && typeof product.nutriments === "object" && product.nutriments) || {};
  const rawPer = String(product?.nutrition_data_per || "").trim().toLowerCase();
  const basisLabel = rawPer === "100ml" ? "100ml" : "100g";
  const servingSize = typeof product?.serving_size === "string" && product.serving_size.trim()
    ? product.serving_size.trim()
    : null;

  const energyKcal = extractEnergyKcal(nutriments, basisLabel);
  const fat = parseNutritionNumber(nutriments.fat_100g);
  const saturatedFat = parseNutritionNumber(nutriments["saturated-fat_100g"]);
  const carbohydrates = parseNutritionNumber(nutriments.carbohydrates_100g);
  const sugars = parseNutritionNumber(nutriments.sugars_100g);
  const fiber = parseNutritionNumber(nutriments.fiber_100g);
  const protein = parseNutritionNumber(nutriments.proteins_100g);

  const rawSalt = parseNutritionNumber(nutriments.salt_100g);
  const rawSodium = parseNutritionNumber(nutriments.sodium_100g);
  const salt = rawSalt !== null ? rawSalt : (rawSodium !== null ? rawSodium * 2.5 : null);
  const sodium = rawSodium !== null ? rawSodium : (rawSalt !== null ? rawSalt / 2.5 : null);

  const metricSpecs = [
    { key: "energyKcal", name: "Energy", value: energyKcal, unit: "kcal", decimals: energyKcal !== null && energyKcal < 10 ? 1 : 0 },
    { key: "protein", name: "Protein", value: protein, unit: "g", decimals: 1 },
    { key: "carbohydrates", name: "Carbs", value: carbohydrates, unit: "g", decimals: 1 },
    { key: "fat", name: "Fat", value: fat, unit: "g", decimals: 1 },
    { key: "sugars", name: "Sugar", value: sugars, unit: "g", decimals: 1 },
    { key: "saturatedFat", name: "Sat. Fat", value: saturatedFat, unit: "g", decimals: 1 },
    { key: "fiber", name: "Fiber", value: fiber, unit: "g", decimals: 1 },
    { key: "salt", name: "Salt", value: salt, unit: "g", decimals: 2 }
  ];

  const cards = metricSpecs.map((spec) => {
    const isMissing = spec.value === null;
    return {
      key: spec.key,
      name: spec.name,
      value: spec.value,
      displayValue: isMissing ? "Not reported" : formatNutritionValue(spec.value, spec.decimals),
      unit: spec.unit,
      basisText: isMissing ? "Unavailable" : `${spec.unit} / ${basisLabel}`,
      isMissing
    };
  });

  const reportedCount = cards.filter((card) => !card.isMissing).length;

  return {
    basisLabel,
    servingSize,
    energyKcal,
    fat,
    saturatedFat,
    carbohydrates,
    sugars,
    fiber,
    protein,
    salt,
    sodium,
    cards,
    reportedCount,
    hasAnyNutrition: reportedCount > 0
  };
}

/**
 * Builds a consistent placeholder product object when a barcode is not found in Open Food Facts.
 *
 * @param {string} barcode
 */
export function createUnknownProduct(barcode) {
  return {
    code: barcode,
    product_name: "Unknown Product",
    brands: "Brand unavailable",
    quantity: "Not available",
    ingredients_text: "",
    nutriments: {},
    nova_group: null,
    image_url: null,
    image_front_url: null
  };
}

export const NOVA_GROUP_METADATA = Object.freeze({
  1: { group: 1, shortCode: "NOVA 1", label: "Minimally Processed", tone: "success" },
  2: { group: 2, shortCode: "NOVA 2", label: "Culinary Ingredients", tone: "info" },
  3: { group: 3, shortCode: "NOVA 3", label: "Processed Foods", tone: "warning" },
  4: { group: 4, shortCode: "NOVA 4", label: "Ultra-Processed", tone: "danger" }
});

/**
 * Maps a numeric NOVA group (1..4) to a human-readable label and badge tone.
 * Returns a neutral unavailable state for missing or unknown values.
 *
 * @param {unknown} rawNovaGroup
 */
export function getNovaClassificationInfo(rawNovaGroup) {
  if (rawNovaGroup === null || rawNovaGroup === undefined || rawNovaGroup === "" || typeof rawNovaGroup === "boolean") {
    return {
      available: false,
      group: null,
      shortCode: null,
      label: "NOVA Unavailable",
      tone: "neutral"
    };
  }
  const num = typeof rawNovaGroup === "number" ? rawNovaGroup : Number(String(rawNovaGroup).trim());
  if (!Number.isInteger(num) || !NOVA_GROUP_METADATA[num]) {
    return {
      available: false,
      group: null,
      shortCode: null,
      label: "NOVA Unavailable",
      tone: "neutral"
    };
  }
  return {
    available: true,
    ...NOVA_GROUP_METADATA[num]
  };
}
