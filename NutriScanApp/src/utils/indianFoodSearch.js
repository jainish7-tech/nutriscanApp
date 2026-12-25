/**
 * Pure search, normalization, and safety helpers for NutriScan Indian Food Database v3.
 */

export const INDIAN_REGIONS = [
  "All",
  "Gujarati",
  "Punjabi",
  "South Indian",
  "Maharashtrian",
  "North Indian",
  "Bengali",
  "Rajasthani",
  "Pan-Indian",
  "Packaged (India)"
];

export const DIETARY_FILTERS = [
  { key: "", label: "All" },
  { key: "vegetarian", label: "Veg" },
  { key: "non_vegetarian", label: "Non-Veg" },
  { key: "eggetarian", label: "Egg" },
  { key: "unverified", label: "Unverified" }
];

export const RECORD_TYPE_FILTERS = [
  { key: "", label: "All" },
  { key: "traditional_food", label: "Traditional" },
  { key: "recipe", label: "Recipe" },
  { key: "packaged_product", label: "Packaged" }
];

const SPICE_MIX_RE =
  /\b(?:masala|spice\s*mix|spice\s*blend|seasoning|curry\s*powder|biryani\s*mix|gravy\s*mix|recipe\s*mix)\b/i;

const QUERY_SYNONYM_GROUPS = [
  ["pani puri", "panipuri", "golgappa", "gol gappa", "puchka", "phuchka", "gup chup"],
  ["vada pav", "wada pav", "vadapav", "batata vada pav"],
  ["jalebi", "jilebi", "jilabi", "imarti"],
  ["chole bhature", "chana bhatura", "channa bhatura", "chhole bhature"],
  ["pav bhaji", "pao bhaji"],
  ["dal", "daal", "dahl"],
  ["pakora", "pakoda", "pakori", "bhajiya"],
  ["paneer", "panir", "cottage cheese"],
  ["biryani", "biriyani", "briyani"],
  ["gulab jamun", "gulabjamun"],
  ["dosa", "dosai", "dose"],
  ["dhokla", "khaman"],
  ["poha", "pohe", "chiwda", "aval"],
  ["naan", "nan"]
];

function expandQueryVariants(normQuery) {
  if (!normQuery) return [];
  const variants = new Set([normQuery]);
  for (const group of QUERY_SYNONYM_GROUPS) {
    for (const term of group) {
      if (normQuery === term || normQuery.includes(term)) {
        for (const alt of group) {
          variants.add(normQuery.replace(term, alt));
        }
      }
    }
  }
  return Array.from(variants);
}

/**
 * Normalizes either a backend API record (snake_case) or offline JSON record (camelCase)
 * into a single consistent shape for UI rendering.
 */
export function normalizeIndianFoodItem(raw) {
  if (!raw || typeof raw !== "object") return null;

  if (raw.id && raw.name && !raw.record_id) {
    return {
      id: raw.id,
      code: raw.code || raw.id,
      barcode: raw.barcode || "",
      name: raw.name,
      indianName: raw.indianName || "",
      englishName: raw.englishName || "",
      altNames: raw.altNames || "",
      region: raw.region || "Pan-Indian",
      category: raw.category || "Other Foods",
      dietaryType: raw.dietaryType || "unverified",
      dietaryEvidence: raw.dietaryEvidence || "",
      recordType: raw.recordType || "traditional_food",
      isRecipe: Boolean(raw.isRecipe),
      basis: raw.basis || "per_100g",
      brand: raw.brand || "",
      ingredientsText: raw.ingredientsText || "",
      servingUnit: raw.servingUnit || "",
      servingKcal: raw.servingKcal ?? null,
      kcal: raw.kcal ?? null,
      protein: raw.protein ?? null,
      carbs: raw.carbs ?? null,
      fat: raw.fat ?? null,
      satFat: raw.satFat ?? null,
      sugars: raw.sugars ?? null,
      freeSugar: raw.freeSugar ?? null,
      fiber: raw.fiber ?? null,
      salt: raw.salt ?? null,
      sodiumMg: raw.sodiumMg ?? null,
      calciumMg: raw.calciumMg ?? null,
      ironMg: raw.ironMg ?? null,
      potassiumMg: raw.potassiumMg ?? null,
      vitCMg: raw.vitCMg ?? null,
      nutritionStatus: raw.nutritionStatus || (raw.needsReview ? "needs_review" : "verified"),
      qualityStatus: raw.qualityStatus || "verified_clean",
      qualityFlags: raw.qualityFlags || "",
      needsReview: Boolean(raw.needsReview),
      isDuplicateCandidate: Boolean(raw.isDuplicateCandidate),
      duplicateGroupId: raw.duplicateGroupId || "",
      duplicateVariantsCount: raw.duplicateVariantsCount || 1,
      canonicalName: raw.canonicalName || raw.name,
      recognitionClass: raw.recognitionClass || "",
      servingGrams: raw.servingGrams ?? null,
      servingDescription: raw.servingDescription || "",
      servingOptions: Array.isArray(raw.servingOptions) ? raw.servingOptions : null,
      dataQuality: raw.dataQuality || (raw.needsReview ? "needs_verification" : "verified_source_data"),
      sourceReference: raw.sourceReference || "",
      source: raw.source || "Anuvaad INDB 2024.11",
      novaGroup: raw.novaGroup ?? null,
      novaLabelStatus: raw.novaLabelStatus || "",
      isCalculatedEstimate: Boolean(raw.isCalculatedEstimate || raw.dataQuality === "calculated_recipe_estimate"),
      dedupeSignature: raw.dedupeSignature || `${String(raw.name || "").toLowerCase()}||${String(raw.brand || "").toLowerCase()}`
    };
  }

  const needsReview = Boolean(raw.needs_review);
  const source = raw.dataset_source || "Anuvaad INDB 2024.11";
  const fallbackNutritionStatus = needsReview
    ? "needs_review"
    : source === "Anuvaad INDB 2024.11"
    ? "verified"
    : "unverified";

  return {
    id: raw.record_id,
    code: raw.source_record_id || raw.record_id,
    barcode: raw.barcode || "",
    name: raw.food_name || "Unknown Food",
    indianName: raw.indian_name || "",
    englishName: raw.english_name || "",
    altNames: raw.alternative_names || "",
    region: raw.regional_cuisine || "Pan-Indian",
    category: raw.food_category || "Other Foods",
    dietaryType: raw.dietary_type || "unverified",
    dietaryEvidence: raw.dietary_evidence || "",
    recordType: raw.record_type || "traditional_food",
    isRecipe: Boolean(raw.is_recipe_record),
    basis: raw.nutrition_basis || "per_100g",
    brand: raw.brand || "",
    ingredientsText: raw.ingredients_text || "",
    servingUnit: raw.servings_unit || "",
    servingKcal: raw.unit_serving_energy_kcal ?? null,
    kcal: raw.energy_kcal ?? null,
    protein: raw.protein_g ?? null,
    carbs: raw.carbohydrates_g ?? null,
    fat: raw.fat_g ?? null,
    satFat: raw.saturated_fat_g ?? null,
    sugars: raw.sugars_g ?? null,
    freeSugar: raw.free_sugars_g ?? null,
    fiber: raw.fiber_g ?? null,
    salt: raw.salt_g ?? null,
    sodiumMg: raw.sodium_mg ?? null,
    calciumMg: raw.calcium_mg ?? null,
    ironMg: raw.iron_mg ?? null,
    potassiumMg: raw.potassium_mg ?? null,
    vitCMg: raw.vitc_mg ?? null,
    nutritionStatus: raw.nutrition_verification_status || fallbackNutritionStatus,
    qualityStatus: raw.quality_status || "verified_clean",
    qualityFlags: raw.quality_flags || "",
    needsReview,
    isDuplicateCandidate: Boolean(raw.is_duplicate_candidate),
    duplicateGroupId: raw.duplicate_group_id || "",
    duplicateVariantsCount: raw.duplicate_variants_count || 1,
    novaGroup: raw.nova_group ?? null,
    novaLabelStatus: raw.nova_label_status || "",
    dataQuality: raw.data_quality || ((raw.nutrition_verification_status || fallbackNutritionStatus) === "verified" ? "verified_source_data" : "unverified_source_data"),
    isCalculatedEstimate: Boolean(raw.data_quality === "calculated_recipe_estimate"),
    dedupeSignature: raw.dedupe_signature || `${String(raw.food_name || "").toLowerCase()}||${String(raw.brand || "").toLowerCase()}`,
    source
  };
}

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Searches and ranks normalized Indian food records locally (offline-ready).
 * Bug 1 fix: Excludes `category` from search matching so category labels do not
 * pull unrelated foods into dish searches (e.g., "Biryani" won't match "Boiled rice").
 * Stage 2.49.10: Supports synonym expansion, duplicate collapsing (`duplicateVariantsCount`),
 * spice-mix de-prioritization, and diversity ranking across all 8,768+ unified records.
 */
export function searchLocalIndianFoods(records, options = {}) {
  const {
    q = "",
    region = "",
    category = "",
    dietaryType = "",
    recordType = "",
    basis = "",
    includeFlagged = true,
    dedupe = true,
    limit = 40,
    offset = 0
  } = options;

  const query = String(q || "").trim().toLowerCase().replace(/\s+/g, " ");
  const queryVariants = expandQueryVariants(query);
  const queryMentionsSpice = /\b(?:masala|spice|mix|seasoning|powder)\b/.test(query);
  const regionFilter = region && region !== "All" ? region.toLowerCase() : "";
  const categoryFilter = category && category !== "All" ? category.toLowerCase() : "";
  const dietFilter = dietaryType ? dietaryType.toLowerCase() : "";
  const typeFilter = recordType ? recordType.toLowerCase() : "";
  const basisFilter = basis ? basis.toLowerCase() : "";

  const scored = [];

  for (const raw of records) {
    const item = raw && raw._preNormalized ? raw : normalizeIndianFoodItem(raw);
    if (!item) continue;

    if (regionFilter && item.region.toLowerCase() !== regionFilter) continue;
    if (categoryFilter && item.category.toLowerCase() !== categoryFilter) continue;
    if (dietFilter && item.dietaryType.toLowerCase() !== dietFilter) continue;
    if (typeFilter && item.recordType.toLowerCase() !== typeFilter) continue;
    if (basisFilter && item.basis.toLowerCase() !== basisFilter) continue;
    if (!includeFlagged && item.needsReview) continue;

    const nameL = item.name.toLowerCase();
    const indianL = item.indianName.toLowerCase();
    const englishL = item.englishName.toLowerCase();
    const altL = item.altNames.toLowerCase();
    const brandL = item.brand.toLowerCase();
    const haystack = `${nameL} ${indianL} ${englishL} ${altL} ${item.region.toLowerCase()} ${brandL} ${item.code.toLowerCase()} ${item.barcode.toLowerCase()}`;

    let score = 0;
    if (queryVariants.length > 0) {
      let bestVariantScore = 0;
      let matchedAnyVariant = false;

      for (let vIdx = 0; vIdx < queryVariants.length; vIdx++) {
        const vq = queryVariants[vIdx];
        const vTokens = vq.split(" ").filter(Boolean);
        if (!vTokens.length || !vTokens.every((t) => haystack.includes(t))) continue;
        matchedAnyVariant = true;

        const wordRe = new RegExp(`\\b${escapeRegExp(vq)}\\b`);
        let vs = 20;
        if (nameL === vq || indianL === vq || englishL === vq) {
          vs = 110;
        } else if (nameL.startsWith(vq) || indianL.startsWith(vq) || englishL.startsWith(vq)) {
          vs = 85;
        } else if (wordRe.test(nameL) || wordRe.test(indianL)) {
          vs = 75;
        } else if (nameL.includes(vq) || indianL.includes(vq)) {
          vs = 60;
        } else if (altL.includes(vq)) {
          vs = 50;
        } else if (brandL.includes(vq)) {
          vs = 35;
        }

        // Exact user query slightly outranks expanded synonyms
        if (vIdx > 0) {
          vs -= 4;
        }
        if (vs > bestVariantScore) {
          bestVariantScore = vs;
        }
      }

      if (!matchedAnyVariant) continue;
      score += bestVariantScore;

      if (!queryMentionsSpice && SPICE_MIX_RE.test(nameL)) {
        score -= 22;
      }
    } else {
      score += 10;
    }

    if (item.source === "Anuvaad INDB 2024.11" || item.nutritionStatus === "verified") {
      score += 35;
    } else if (item.isCalculatedEstimate || item.dataQuality === "calculated_recipe_estimate") {
      score += 22;
    } else if (item.brand) {
      score += 4;
    }

    if (!item.needsReview) score += 8;
    if (item.kcal !== null && item.kcal !== undefined) score += 3;
    if (item.isDuplicateCandidate) score -= 2;

    scored.push({ score, item });
  }

  scored.sort(
    (a, b) =>
      b.score - a.score ||
      a.item.name.localeCompare(b.item.name) ||
      String(a.item.brand || "").localeCompare(String(b.item.brand || ""))
  );

  if (!dedupe) {
    const total = scored.length;
    return {
      total,
      results: scored.slice(offset, offset + limit).map((entry) => ({
        ...entry.item,
        duplicateVariantsCount: 1
      }))
    };
  }

  // Collapse exact (norm_name, norm_brand) / dedupeSignature duplicates and diversify repeated packaged titles
  const seenSigCounts = new Map();
  const dedupedEntries = [];

  for (const entry of scored) {
    const sig =
      entry.item.dedupeSignature ||
      `${entry.item.name.toLowerCase()}||${String(entry.item.brand || "").toLowerCase()}`;
    const prevCount = seenSigCounts.get(sig) || 0;
    seenSigCounts.set(sig, prevCount + 1);
    if (prevCount === 0) {
      dedupedEntries.push({ ...entry, _sig: sig });
    }
  }

  const nameOccurrences = new Map();
  const diversified = dedupedEntries.map((entry) => {
    const nl = entry.item.name.toLowerCase();
    const occ = nameOccurrences.get(nl) || 0;
    nameOccurrences.set(nl, occ + 1);
    const adj = entry.score - (entry.item.recordType === "packaged_product" ? occ * 12 : 0);
    return { score: adj, item: entry.item, _sig: entry._sig };
  });

  diversified.sort(
    (a, b) =>
      b.score - a.score ||
      a.item.name.localeCompare(b.item.name) ||
      String(a.item.brand || "").localeCompare(String(b.item.brand || ""))
  );

  const safeOffset = Math.max(0, Number(offset) || 0);
  const safeLimit = Math.max(1, Number(limit) || 40);

  return {
    total: diversified.length,
    results: diversified.slice(safeOffset, safeOffset + safeLimit).map((entry) => ({
      ...entry.item,
      duplicateVariantsCount: seenSigCounts.get(entry._sig) || 1
    }))
  };
}

export function formatDietaryLabel(dietaryType) {
  switch (dietaryType) {
    case "vegetarian":
      return "Veg";
    case "non_vegetarian":
      return "Non-Veg";
    case "eggetarian":
      return "Egg";
    default:
      return "Unverified";
  }
}

export function formatRecordTypeLabel(recordType) {
  switch (recordType) {
    case "recipe":
      return "Recipe";
    case "calculated_composite_recipe":
      return "Recipe Estimate";
    case "prepared_street_food":
      return "Street Food";
    case "prepared_sweet":
      return "Indian Sweet";
    case "packaged_product":
      return "Packaged";
    default:
      return "Traditional Dish";
  }
}

export function formatNutritionStatusLabel(nutritionStatus, dataQuality = "") {
  if (dataQuality === "calculated_recipe_estimate" || nutritionStatus === "calculated_recipe_estimate") {
    return "Calculated Estimate";
  }
  if (dataQuality === "user_entered" || nutritionStatus === "user_entered") {
    return "User-Entered";
  }
  switch (nutritionStatus) {
    case "verified":
      return "Verified";
    case "needs_review":
      return "Needs Review";
    case "needs_verification":
      return "Needs Verification";
    default:
      return "Unverified";
  }
}

export function hasSaltSodiumWarning(qualityFlags) {
  const f = String(qualityFlags || "");
  return (
    f.includes("suspected_mg_entered_as_g_salt") ||
    f.includes("salt_sodium_unit_mismatch")
  );
}

export function hasEnergyMacroWarning(qualityFlags) {
  const f = String(qualityFlags || "");
  return (
    f.includes("energy_macro_mismatch_gt_150") ||
    f.includes("energy_kj_kcal_ratio_mismatch") ||
    f.includes("macro_sum_gt_105")
  );
}
