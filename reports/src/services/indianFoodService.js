import { AI_API_BASE_URL, fetchWithTimeout } from "./foodApi.js";
import {
  normalizeIndianFoodItem,
  searchLocalIndianFoods
} from "../utils/indianFoodSearch.js";
import indianFoodsCore from "../data/indianFoodsCore.v1.js";
import { getPackSenseIndianFoods } from "../data/indianFoodsPackSense.v1.js";
import recognitionExtensionRecords from "../data/indianFoodsRecognitionExtension.v1.js";
import calculatedRecipeRecords from "../data/indianFoodsCalculatedRecipes.v1.js";

const INDIAN_SEARCH_TIMEOUT_MS = 3500;

let cachedUnifiedFoods = null;
let cachedExtensionItems = null;

function getExtensionAndRecipeRecords() {
  if (cachedExtensionItems) return cachedExtensionItems;
  const nonNullExtensions = recognitionExtensionRecords.filter(
    (r) => r && r.kcal !== null && r.kcal !== undefined
  );
  const seen = new Set(nonNullExtensions.map((r) => r.id));
  const combined = [...nonNullExtensions];
  for (const calc of calculatedRecipeRecords) {
    if (calc?.id && !seen.has(calc.id)) {
      seen.add(calc.id);
      combined.push(calc);
    }
  }
  cachedExtensionItems = combined;
  return cachedExtensionItems;
}

/**
 * Returns the lazily built, memoized unified offline Indian food dataset:
 * - 1,014 Core Anuvaad INDB 2024.11 records (`indianFoodsCore.json` mirror)
 * - 7,754 PackSense India records (`indianFoodsPackSense.v1.js`)
 * - Verified & Calculated Recognition Extension dish records (`RECOG_EXT_PAV_BHAJI`,
 *   `RECOG_EXT_CHOLE_BHATURE`, `RECOG_CALC_VADA_PAV`, `RECOG_CALC_JALEBI`, `RECOG_CALC_PANI_PURI`)
 */
export function getUnifiedOfflineFoods() {
  if (cachedUnifiedFoods) return cachedUnifiedFoods;
  const packSense = getPackSenseIndianFoods();
  const extItems = getExtensionAndRecipeRecords();
  const rawList = [...indianFoodsCore, ...packSense, ...extItems];
  const seenIds = new Set();
  const normalizedList = [];
  for (const raw of rawList) {
    const norm = normalizeIndianFoodItem(raw);
    if (!norm || !norm.id || seenIds.has(norm.id)) continue;
    seenIds.add(norm.id);
    norm._preNormalized = true;
    normalizedList.push(norm);
  }
  cachedUnifiedFoods = normalizedList;
  return cachedUnifiedFoods;
}

export function getBaseDatabaseRecordCount() {
  return indianFoodsCore.length + getPackSenseIndianFoods().length;
}

export function getUnifiedOfflineFoodsCount() {
  return getUnifiedOfflineFoods().length;
}

export function getOfflineIndianFoodsCount() {
  return getUnifiedOfflineFoodsCount();
}

/**
 * Searches the unified NutriScan Indian Food Database (all 8,768+ records):
 * 1. Queries the FastAPI backend (`/indian-foods/search`) when reachable and augments with
 *    any matching verified extension / calculated recipe records.
 * 2. Falls back seamlessly to the full unified offline index (Core 1,014 + PackSense 7,754 +
 *    Recognition Extension & Calculated Recipe records).
 */
export async function searchIndianFoods(options = {}, fetchImpl = fetch, baseUrl = AI_API_BASE_URL) {
  const {
    q = "",
    region = "",
    category = "",
    dietaryType = "",
    recordType = "",
    basis = "",
    includeFlagged = true,
    dedupe = true,
    limit = 35,
    offset = 0
  } = options;

  const cleanRegion = region && region !== "All" ? region : "";

  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  if (cleanRegion) params.set("region", cleanRegion);
  if (category && category !== "All") params.set("category", category);
  if (dietaryType) params.set("dietary_type", dietaryType);
  if (recordType) params.set("record_type", recordType);
  if (basis) params.set("basis", basis);
  params.set("include_flagged", includeFlagged ? "true" : "false");
  params.set("dedupe", dedupe ? "true" : "false");
  params.set("limit", String(limit));
  params.set("offset", String(offset));

  try {
    const response = await fetchWithTimeout(
      `${baseUrl}/indian-foods/search?${params.toString()}`,
      {
        method: "GET",
        headers: { Accept: "application/json" }
      },
      INDIAN_SEARCH_TIMEOUT_MS,
      fetchImpl
    );

    if (!response.ok) {
      throw new Error(`Server returned HTTP ${response.status}`);
    }

    const payload = await response.json();
    const serverResults = Array.isArray(payload?.results)
      ? payload.results.map(normalizeIndianFoodItem).filter(Boolean)
      : [];

    let mergedResults = serverResults;
    let extraCount = 0;
    if (offset === 0) {
      const extSearch = searchLocalIndianFoods(getExtensionAndRecipeRecords(), {
        q,
        region: cleanRegion,
        category,
        dietaryType,
        recordType,
        basis,
        includeFlagged,
        dedupe: false,
        limit: 10
      });
      if (extSearch.results.length > 0 && q.trim()) {
        const seenIds = new Set(serverResults.map((r) => r.id));
        const newExt = extSearch.results.filter((r) => !seenIds.has(r.id));
        if (newExt.length > 0) {
          extraCount = newExt.length;
          const verifiedExt = newExt.filter((r) => r.nutritionStatus === "verified");
          const calcExt = newExt.filter((r) => r.nutritionStatus !== "verified");
          mergedResults = [...verifiedExt, ...serverResults, ...calcExt].slice(0, limit);
        }
      }
    }

    return {
      source: "server",
      total: (typeof payload?.total === "number" ? payload.total : serverResults.length) + extraCount,
      results: mergedResults,
      fallbackReason: ""
    };
  } catch (error) {
    const local = searchLocalIndianFoods(getUnifiedOfflineFoods(), {
      q,
      region: cleanRegion,
      category,
      dietaryType,
      recordType,
      basis,
      includeFlagged,
      dedupe,
      limit,
      offset
    });

    return {
      source: "offline",
      total: local.total,
      results: local.results,
      fallbackReason: error?.message || "Backend unreachable; using offline unified Indian food database."
    };
  }
}
