/**
 * NutriScan Stage 2.49.1 — Versioned Food Class -> Indian Food DB Resolution Mapping
 *
 * Kept separate from `foodImagePreprocess.js` so MobileNetV3-Large class indices (0..14),
 * labels, preprocessing math, and confidence thresholds remain untouched.
 * Also preserves `indianFoodsCore.json` (1,014 records, 39 CSV source nutrient columns) unchanged.
 */

export const FOOD_CLASS_NUTRITION_MAP_VERSION = "stage2_49_1.v1";

const SPICE_MIX_EXCLUSIONS = [
  /\b(?:(?:pav\s*bhaji|pani\s*puri|biryani|samosa|chole|channa|dal|pakora|paneer|dhokla|dosa|poha|vada\s*pav)\s+masala|masala\s*(?:mix|powder|blend|paste)|spice\s*mix|spice\s*blend|seasoning|curry\s*powder|premix|recipe\s*mix|mix\s*paste)\b/i
];

export const FOOD_CLASS_NUTRITION_MAP_V1 = Object.freeze({
  biryani: Object.freeze({
    classKey: "biryani",
    displayName: "Biryani",
    recommendedSearchQuery: "Vegetable biryani",
    searchAliases: Object.freeze(["Vegetable biryani", "biryani"]),
    preferredRecordIds: Object.freeze(["INDB_ASC123"]),
    preferredCategories: Object.freeze(["Rice & Biryani"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:essence|flavour)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Biryani could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  chole_bhature: Object.freeze({
    classKey: "chole_bhature",
    displayName: "Chole Bhature",
    recommendedSearchQuery: "Bhatura",
    searchAliases: Object.freeze(["Chole bhature", "Bhatura", "Chickpeas curry"]),
    preferredRecordIds: Object.freeze(["INDB_ASC143", "INDB_ASC162"]),
    preferredCategories: Object.freeze(["Breads & Rotis", "Dal & Lentils"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([...SPICE_MIX_EXCLUSIONS]),
    isPartialComposite: true,
    partialMatchNote:
      "Combined Chole Bhature is not a single record in the 1,014-record offline database; matched Bhatura (use Search DB for Chickpeas curry if logging both components separately).",
    unresolvedMessage:
      "Combined Chole Bhature was not found in this database. Search for Bhatura and Chickpeas curry separately or add custom nutrition manually."
  }),

  samosa: Object.freeze({
    classKey: "samosa",
    displayName: "Samosa",
    recommendedSearchQuery: "Vegetable samosa",
    searchAliases: Object.freeze(["Vegetable samosa", "Potato samosa", "Samosa"]),
    preferredRecordIds: Object.freeze(["INDB_BFP431", "INDB_ASC361"]),
    preferredCategories: Object.freeze(["Snacks & Street Food"]),
    excludedCategories: Object.freeze(["Eggs, Meat & Seafood"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:keema|minced\s*meat|chicken|mutton)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Samosa could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  dal: Object.freeze({
    classKey: "dal",
    displayName: "Dal",
    recommendedSearchQuery: "Mixed dal",
    searchAliases: Object.freeze(["Mixed dal", "Washed moong dal", "Whole moong", "dal"]),
    preferredRecordIds: Object.freeze([
      "INDB_ASC155",
      "INDB_ASC151",
      "INDB_OSR144",
      "INDB_ASC156",
      "INDB_ASC157",
      "INDB_OSR142"
    ]),
    preferredCategories: Object.freeze(["Dal & Lentils"]),
    excludedCategories: Object.freeze(["Sweets & Desserts", "Breads & Rotis", "Snacks & Street Food"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian", "eggetarian"]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:halwa|halva|sheera|burfi|barfi|fudge|kheer|payasam|ladoo|laddu|parantha|paratha|parotta|poori|puri|vada|wada|bada|kachori|idli|dosa|chilla|cheela|bhatura|cutlet|roti|puranpoli|pulao|mixture|porridge|daliya|soup|chat|chaat)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Generic cooked dal could not be matched safely. Search for Mixed dal, Moong dal, or add custom nutrition manually."
  }),

  dhokla: Object.freeze({
    classKey: "dhokla",
    displayName: "Dhokla",
    recommendedSearchQuery: "Dhokla",
    searchAliases: Object.freeze(["Dhokla", "Khaman"]),
    preferredRecordIds: Object.freeze(["INDB_ASC474", "INDB_BFP439", "INDB_BFP440"]),
    preferredCategories: Object.freeze(["Breakfast & Tiffin"]),
    excludedCategories: Object.freeze([]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([...SPICE_MIX_EXCLUSIONS]),
    isPartialComposite: false,
    unresolvedMessage:
      "Dhokla could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  dosa: Object.freeze({
    classKey: "dosa",
    displayName: "Dosa",
    recommendedSearchQuery: "Masala dosa",
    searchAliases: Object.freeze(["Masala dosa", "Plain dosa", "Dosa"]),
    preferredRecordIds: Object.freeze(["INDB_ASC146", "INDB_BFP148"]),
    preferredCategories: Object.freeze(["Breakfast & Tiffin", "Chutneys, Pickles & Condiments"]),
    excludedCategories: Object.freeze([]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([...SPICE_MIX_EXCLUSIONS]),
    isPartialComposite: false,
    unresolvedMessage:
      "Dosa could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  jalebi: Object.freeze({
    classKey: "jalebi",
    displayName: "Jalebi",
    recommendedSearchQuery: "Jalebi",
    searchAliases: Object.freeze(["Jalebi"]),
    preferredRecordIds: Object.freeze([]),
    preferredCategories: Object.freeze(["Sweets & Desserts"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    requiredIncludePatterns: Object.freeze([/\b(?:jalebi|jilebi|imarti)\b/i]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:jam|jelly|biscuit|cake|flavour|essence)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Jalebi is not included in the bundled 1,014-record offline Indian food database. Search the database or add Jalebi nutrition manually."
  }),

  poha: Object.freeze({
    classKey: "poha",
    displayName: "Poha",
    recommendedSearchQuery: "Poha",
    searchAliases: Object.freeze(["Poha", "Vegetable poha"]),
    preferredRecordIds: Object.freeze(["INDB_BFP044", "INDB_BFP045"]),
    preferredCategories: Object.freeze(["Rice & Biryani", "Breakfast & Tiffin"]),
    excludedCategories: Object.freeze([]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:cutlet|curd|dahi)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Poha could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  gulab_jamun: Object.freeze({
    classKey: "gulab_jamun",
    displayName: "Gulab Jamun",
    recommendedSearchQuery: "Gulab Jamun",
    searchAliases: Object.freeze(["Gulab Jamun with khoya", "Gulab Jamun"]),
    preferredRecordIds: Object.freeze(["INDB_ASC348", "INDB_BFP386"]),
    preferredCategories: Object.freeze(["Sweets & Desserts"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([...SPICE_MIX_EXCLUSIONS]),
    isPartialComposite: false,
    unresolvedMessage:
      "Gulab Jamun could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  naan: Object.freeze({
    classKey: "naan",
    displayName: "Naan",
    recommendedSearchQuery: "Naan",
    searchAliases: Object.freeze(["Naan"]),
    preferredRecordIds: Object.freeze(["INDB_ASC142"]),
    preferredCategories: Object.freeze(["Breads & Rotis"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([...SPICE_MIX_EXCLUSIONS]),
    isPartialComposite: false,
    unresolvedMessage:
      "Naan could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  pakora: Object.freeze({
    classKey: "pakora",
    displayName: "Pakora",
    recommendedSearchQuery: "Mixed vegetable pakora",
    searchAliases: Object.freeze(["Mixed vegetable pakora", "Onion pakora", "Potato pakora", "Pakora"]),
    preferredRecordIds: Object.freeze(["INDB_ASC354", "INDB_ASC352", "INDB_ASC351", "INDB_ASC353"]),
    preferredCategories: Object.freeze(["Snacks & Street Food"]),
    excludedCategories: Object.freeze(["Eggs, Meat & Seafood", "Breads & Rotis", "Dal & Lentils"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian", "eggetarian"]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:fish|chicken|mutton|keema|meat|prawn|shrimp|egg|ande|kadhi|bread|jackfruit|kathal|mulik)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Generic vegetable pakora could not be matched safely. Search for Mixed vegetable pakora, Onion pakora, or add custom nutrition manually."
  }),

  paneer_dish: Object.freeze({
    classKey: "paneer_dish",
    displayName: "Paneer Dish",
    recommendedSearchQuery: "Paneer curry",
    searchAliases: Object.freeze(["Paneer curry", "Paneer"]),
    preferredRecordIds: Object.freeze(["INDB_ASC195", "INDB_ASC226", "INDB_ASC215", "INDB_ASC191"]),
    preferredCategories: Object.freeze(["Curries & Sabzi"]),
    excludedCategories: Object.freeze(["Sweets & Desserts", "Salads & Raita", "Soups"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:kheer|payasam|sandwich|salad|soup|biscuit|patties|spaghetti|pulao)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Paneer curry could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  pani_puri: Object.freeze({
    classKey: "pani_puri",
    displayName: "Pani Puri",
    recommendedSearchQuery: "Pani puri",
    searchAliases: Object.freeze(["Pani puri", "Golgappa"]),
    preferredRecordIds: Object.freeze([]),
    preferredCategories: Object.freeze(["Snacks & Street Food", "Breads & Rotis"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    requiredIncludePatterns: Object.freeze([/\b(?:pani\s*puri|panipuri|golgapp\w*|puchka|phuchka)\b/i]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:paste|khakhra|chips|bites|slim)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Pani Puri is not available in the bundled 1,014-record offline Indian food database. Connect to the server database to search packaged/street entries or add Pani Puri nutrition manually."
  }),

  pav_bhaji: Object.freeze({
    classKey: "pav_bhaji",
    displayName: "Pav Bhaji",
    recommendedSearchQuery: "Pav bhaji",
    searchAliases: Object.freeze(["Pav bhaji"]),
    preferredRecordIds: Object.freeze(["INDB_OSR112"]),
    preferredCategories: Object.freeze(["Breads & Rotis", "Snacks & Street Food", "Curries & Sabzi"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    excludePatterns: Object.freeze([...SPICE_MIX_EXCLUSIONS]),
    isPartialComposite: false,
    unresolvedMessage:
      "Pav Bhaji could not be matched automatically. Search the Indian Food Database or log nutrition manually."
  }),

  vada_pav: Object.freeze({
    classKey: "vada_pav",
    displayName: "Vada Pav",
    recommendedSearchQuery: "Vada pav",
    searchAliases: Object.freeze(["Vada pav", "Wada pav"]),
    preferredRecordIds: Object.freeze([]),
    preferredCategories: Object.freeze(["Snacks & Street Food", "Breads & Rotis"]),
    excludedCategories: Object.freeze(["Chutneys, Pickles & Condiments"]),
    preferDietary: "vegetarian",
    excludeDietary: Object.freeze(["non_vegetarian"]),
    requiredIncludePatterns: Object.freeze([/\b(?:vada\s*pav|wada\s*pav|vadapav|batata\s*vada)\b/i]),
    excludePatterns: Object.freeze([
      ...SPICE_MIX_EXCLUSIONS,
      /\b(?:pav\s*bhaji|pavlova|urad|medu|sabudana|sago|dahi\s*vada|suji)\b/i
    ]),
    isPartialComposite: false,
    unresolvedMessage:
      "Vada Pav is not included in the bundled 1,014-record offline Indian food database. Search the database or add Vada Pav nutrition manually."
  })
});

export function getFoodClassResolutionRule(classKey) {
  return FOOD_CLASS_NUTRITION_MAP_V1[classKey] || null;
}

export function getRecommendedSearchQueryForClass(classKey, fallback = "") {
  const rule = getFoodClassResolutionRule(classKey);
  if (rule?.recommendedSearchQuery) return rule.recommendedSearchQuery;
  return fallback || "";
}

function normalizeCandidateText(item) {
  return [item?.name, item?.indianName, item?.englishName, item?.altNames]
    .filter(Boolean)
    .join(" | ")
    .toLowerCase();
}

/**
 * Validates that a candidate DB item is safe and semantically appropriate
 * for the target food class (rejecting sweets for dal, meat/fish for veg pakora,
 * spice mixes for dishes, and unrelated foods for unrepresented dishes).
 */
export function isValidClassNutritionCandidate(item, rule) {
  if (!item || typeof item !== "object" || !item.name) return false;
  if (!rule) return true;

  const diet = String(item.dietaryType || "").toLowerCase();
  if (Array.isArray(rule.excludeDietary) && rule.excludeDietary.includes(diet)) {
    return false;
  }

  const category = String(item.category || "").trim();
  if (Array.isArray(rule.excludedCategories) && rule.excludedCategories.includes(category)) {
    return false;
  }

  const nameOnly = `${item.name || ""} ${item.indianName || ""} ${item.englishName || ""}`.toLowerCase();
  const fullText = normalizeCandidateText(item);

  if (Array.isArray(rule.excludePatterns)) {
    for (const pat of rule.excludePatterns) {
      if (pat.test(fullText)) return false;
    }
  }

  if (Array.isArray(rule.requiredIncludePatterns) && rule.requiredIncludePatterns.length > 0) {
    const matched = rule.requiredIncludePatterns.some((pat) => pat.test(nameOnly) || pat.test(fullText));
    if (!matched) return false;
  }

  return true;
}

/**
 * Deterministic scoring for candidates matching a target class rule.
 */
export function scoreClassNutritionCandidate(item, rule, activeQuery = "") {
  const norm = String(item?.name || "").toLowerCase().trim();
  const indianNorm = String(item?.indianName || "").toLowerCase().trim();
  const qNorm = String(activeQuery || rule?.recommendedSearchQuery || "").toLowerCase().trim();

  let score = 0;

  if (rule?.preferredRecordIds?.length) {
    const idx = rule.preferredRecordIds.indexOf(item?.id);
    if (idx >= 0) {
      score += 200 - idx * 10;
    }
  }

  if (qNorm) {
    const qTokens = qNorm.split(/\s+/).filter(Boolean);
    if (norm === qNorm || indianNorm === qNorm) {
      score += 95;
    } else if (norm.startsWith(`${qNorm} `) || norm.includes(`(${qNorm})`) || indianNorm.startsWith(qNorm)) {
      score += 80;
    } else if (qTokens.length > 0 && qTokens.every((t) => norm.includes(t) || indianNorm.includes(t))) {
      score += 55;
    }
  }

  if (rule?.preferredCategories?.includes(item?.category)) {
    score += 35;
  }

  if (rule?.preferDietary && item?.dietaryType === rule.preferDietary) {
    score += 30;
  }

  if (item?.nutritionStatus === "verified") {
    score += 15;
  }
  if (!item?.needsReview) {
    score += 10;
  }
  if (item?.kcal != null && Number.isFinite(Number(item.kcal))) {
    score += 5;
  }

  return score;
}

export function buildUnresolvedFoodResolution(
  classKey,
  displayName,
  source = "offline",
  rule = null,
  extensionRecord = null
) {
  const recommended = rule?.recommendedSearchQuery || displayName || classKey || "";
  return {
    found: false,
    food: null,
    candidates: [],
    extensionRecord: extensionRecord || null,
    resolutionStatus: "unresolved_manual",
    manualRecommended: true,
    isPartialComposite: Boolean(rule?.isPartialComposite),
    searchQuery: recommended,
    recommendedSearchQuery: recommended,
    manualEntryDishName: displayName || rule?.displayName || classKey || "",
    source: source || "offline",
    mappingVersion: FOOD_CLASS_NUTRITION_MAP_VERSION,
    message:
      rule?.unresolvedMessage ||
      `"${displayName || classKey}" was not found in the local offline core dataset. Search the database or log custom nutrition.`
  };
}

/**
 * Audits every active recognition model class against both the original Core dataset
 * and the versioned Recognition Extension dataset without modifying core records.
 */
export function auditAllActiveModelClasses({
  modelClasses = [],
  coreRecords = [],
  extensionRecords = []
} = {}) {
  const byId = new Map(coreRecords.map((r) => [r?.id, r]));
  const extByClass = new Map();
  for (const ext of extensionRecords) {
    if (ext?.recognitionClass && !extByClass.has(ext.recognitionClass)) {
      extByClass.set(ext.recognitionClass, ext);
    }
  }

  const entries = modelClasses.map((cls) => {
    const rule = getFoodClassResolutionRule(cls.key);
    const matchedCore = (rule?.preferredRecordIds || [])
      .map((id) => byId.get(id))
      .filter((item) => item && isValidClassNutritionCandidate(item, rule));
    const primaryCore = matchedCore[0] || null;
    const ext = extByClass.get(cls.key) || null;

    let auditStatus = "missing_needs_verification";
    if (primaryCore && primaryCore.nutritionStatus === "verified" && !rule?.isPartialComposite) {
      auditStatus = "verified_core";
    } else if (ext && ext.nutritionStatus === "verified") {
      auditStatus = "verified_extension";
    } else if (primaryCore && rule?.isPartialComposite) {
      auditStatus = "partial_core";
    } else if (primaryCore && primaryCore.needsReview) {
      auditStatus = "flagged_core";
    } else if (ext && ext.dataQuality === "calculated_recipe_estimate") {
      auditStatus = "calculated_estimate_needs_verification";
    } else if (ext) {
      auditStatus = "needs_verification";
    }

    const hasVerifiedNutrition = auditStatus === "verified_core" || auditStatus === "verified_extension";
    return {
      classIndex: cls.index,
      classKey: cls.key,
      displayName: cls.displayName,
      auditStatus,
      hasVerifiedNutrition,
      primaryCoreMatch: primaryCore
        ? {
            id: primaryCore.id,
            name: primaryCore.name,
            kcal: primaryCore.kcal ?? null,
            nutritionStatus: primaryCore.nutritionStatus,
            needsReview: Boolean(primaryCore.needsReview),
            qualityFlags: primaryCore.qualityFlags || "",
            servingUnit: primaryCore.servingUnit || ""
          }
        : null,
      extensionMatch: ext
        ? {
            id: ext.id,
            name: ext.name,
            kcal: ext.kcal ?? null,
            nutritionStatus: ext.nutritionStatus,
            dataQuality: ext.dataQuality,
            servingUnit: ext.servingUnit || "",
            servingGrams: ext.servingGrams ?? null,
            source: ext.source || ""
          }
        : null
    };
  });

  const verifiedCount = entries.filter((e) => e.hasVerifiedNutrition).length;
  return {
    totalClasses: entries.length,
    verifiedCount,
    needsVerificationCount: entries.length - verifiedCount,
    allClassesNutritionVerified: verifiedCount === entries.length && entries.length > 0,
    entries
  };
}
