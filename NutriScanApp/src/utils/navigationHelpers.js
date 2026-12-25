/**
 * Pure Navigation State & Back-Stack Helpers for NutriScan Stage 2.55.
 * Preserves the state-driven router in `App.js` and approved 4-item bottom navigation
 * (`Home`, `Scan`, `Daily Nutrition`, `Profile`) without external router dependencies.
 */

export const PRIMARY_SCAN_SCREEN = "food_recognition";

const ALL_KNOWN_SCREENS = new Set([
  "home",
  "auth",
  "food_recognition",
  "scanner",
  "product",
  "indian_detail",
  "indian_search",
  "manual_entry",
  "history",
  "dashboard",
  "water_weight",
  "food_history",
  "food_history_detail",
  "reports",
  "profile",
  "settings",
  "settings_nutrition",
  "settings_notifications",
  "settings_privacy",
  "settings_about",
  "nova_guide"
]);

const DEFAULT_FALLBACK_ORIGINS = Object.freeze({
  auth: "home",
  settings: "home",
  settings_nutrition: "settings",
  settings_notifications: "settings",
  settings_privacy: "settings",
  settings_about: "settings",
  nova_guide: "home",
  reports: "home",
  food_history: "home",
  food_history_detail: "food_history",
  water_weight: "home",
  dashboard: "home",
  indian_search: "home",
  manual_entry: "home",
  indian_detail: "indian_search",
  product: "scanner",
  scanner: "home",
  food_recognition: "home",
  history: "home",
  profile: "home"
});

const BACK_LABEL_BY_ORIGIN = Object.freeze({
  home: "← Home",
  profile: "← Profile",
  settings: "← Settings",
  settings_about: "← About",
  history: "← Daily Nutrition",
  dashboard: "← Summary",
  food_history: "← History",
  food_history_detail: "← Scan Details",
  food_recognition: "← Scan Result",
  scanner: "← Scanner",
  indian_search: "← Search",
  indian_detail: "← Food Details",
  product: "← Product Details"
});

/**
 * Resolves consistent destination & no-op guard for the 4 primary bottom-nav tabs
 * across every screen in the app.
 */
export function resolvePrimaryTabNavigation(tab, currentScreen) {
  switch (tab) {
    case "home":
      return {
        target: "home",
        isNoop: currentScreen === "home",
        resetHistorySubTab: false
      };
    case "scan":
      return {
        target: PRIMARY_SCAN_SCREEN,
        isNoop: currentScreen === "food_recognition" || currentScreen === "scanner",
        resetHistorySubTab: false
      };
    case "history":
      return {
        target: "history",
        subTab: "diary",
        isNoop: currentScreen === "history",
        resetHistorySubTab: true
      };
    case "profile":
      return {
        target: "profile",
        isNoop: currentScreen === "profile",
        resetHistorySubTab: false
      };
    default:
      return {
        target: "home",
        isNoop: false,
        resetHistorySubTab: false
      };
  }
}

/**
 * Normalizes a candidate return screen so it never loops back onto `currentScreen`
 * or points to an unknown screen key.
 */
export function sanitizeReturnScreen(candidate, currentScreen, fallback = "home") {
  const clean = typeof candidate === "string" ? candidate.trim() : "";
  if (clean && clean !== currentScreen && ALL_KNOWN_SCREENS.has(clean)) {
    return clean;
  }
  return fallback !== currentScreen && ALL_KNOWN_SCREENS.has(fallback) ? fallback : "home";
}

/**
 * Computes the consistent Back destination used by both TopNavBar buttons and
 * Android Hardware Back (`BackHandler`).
 */
export function resolveBackDestination(currentScreen, returnMap = {}, legacyOrigins = {}) {
  if (!currentScreen || currentScreen === "home") {
    return null;
  }
  if (currentScreen === "auth") {
    return sanitizeReturnScreen(
      legacyOrigins.authReturnScreen ?? returnMap.auth,
      "auth",
      "home"
    );
  }
  if (currentScreen === "indian_detail") {
    return sanitizeReturnScreen(
      returnMap.indian_detail ?? legacyOrigins.indianDetailOrigin,
      "indian_detail",
      "indian_search"
    );
  }
  if (currentScreen === "settings_nutrition") {
    return sanitizeReturnScreen(
      returnMap.settings_nutrition ?? legacyOrigins.nutritionPrefsReturnScreen,
      "settings_nutrition",
      "settings"
    );
  }
  if (currentScreen === "product") {
    return sanitizeReturnScreen(
      returnMap.product ?? legacyOrigins.productOrigin,
      "product",
      "scanner"
    );
  }
  const fallback = DEFAULT_FALLBACK_ORIGINS[currentScreen] || "home";
  return sanitizeReturnScreen(returnMap[currentScreen], currentScreen, fallback);
}

/**
 * Returns a contextual, beginner-friendly Back button label matching the actual origin screen.
 */
export function getScreenBackLabel(currentScreen, resolvedOrigin) {
  if (!resolvedOrigin) return "← Home";
  if (resolvedOrigin === "food_recognition" && currentScreen !== "indian_detail") {
    return "← Food Scan";
  }
  return BACK_LABEL_BY_ORIGIN[resolvedOrigin] || "← Back";
}

/**
 * Determines actionable next destinations from a Scan or Diary History Record Detail screen
 * without fabricating diary links for unlinked preview scans.
 */
export function buildHistoryDetailActions(record, { findFoodByIdFn = null, findClassFoodFn = null } = {}) {
  if (!record || typeof record !== "object") {
    return {
      canViewDiary: false,
      diaryDateKey: null,
      indianFoodCandidate: null,
      barcodeCandidate: ""
    };
  }

  const raw = record.rawRecord && typeof record.rawRecord === "object" ? record.rawRecord : {};
  const canViewDiary = Boolean(record.recordKind === "diary" || record.isLoggedInDiary);
  const diaryDateKey = canViewDiary && record.dateKey ? record.dateKey : null;

  let indianFoodCandidate = null;
  const dbId = String(raw.database_record_id || "").trim();
  if (dbId && typeof findFoodByIdFn === "function") {
    indianFoodCandidate = findFoodByIdFn(dbId) || null;
  }

  if (!indianFoodCandidate && record.sourceType === "ai_scan" && record.predictedLabel) {
    if (typeof findClassFoodFn === "function") {
      indianFoodCandidate = findClassFoodFn(record.predictedLabel) || null;
    }
  }

  const barcode = String(record.barcode || raw.barcode || "").trim();
  if (!indianFoodCandidate && barcode && typeof findFoodByIdFn === "function") {
    indianFoodCandidate = findFoodByIdFn(`PACK100G_${barcode}`) || null;
  }

  return {
    canViewDiary,
    diaryDateKey,
    indianFoodCandidate,
    barcodeCandidate: barcode
  };
}
