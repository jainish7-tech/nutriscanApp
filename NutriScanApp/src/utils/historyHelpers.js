import { getNovaClassificationInfo } from "./productHelpers.js";
import { formatFriendlyDate, shiftIsoDate, todayIsoDate } from "./nutritionCalculator.js";

export const HISTORY_SOURCE_FILTERS = Object.freeze([
  { key: "all", label: "All" },
  { key: "ai_scan", label: "AI Scan" },
  { key: "barcode_scan", label: "Barcode Scan" },
  { key: "manual_entry", label: "Manual Entry" }
]);

export const HISTORY_DATE_RANGES = Object.freeze([
  { key: "all", label: "All Dates" },
  { key: "today", label: "Today" },
  { key: "7d", label: "Last 7 Days" },
  { key: "30d", label: "Last 30 Days" },
  { key: "custom", label: "Custom" }
]);

export const HISTORY_NOVA_FILTERS = Object.freeze([
  { key: "all", label: "All NOVA" },
  { key: "1", label: "NOVA 1" },
  { key: "2", label: "NOVA 2" },
  { key: "3", label: "NOVA 3" },
  { key: "4", label: "NOVA 4" }
]);

export const HISTORY_SORT_ORDERS = Object.freeze([
  { key: "newest", label: "Newest First" },
  { key: "oldest", label: "Oldest First" }
]);

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const TIME_HM_RE = /^([01]\d|2[0-3]):([0-5]\d)$/;
const EXPLICIT_TZ_RE = /(?:Z|GMT|[+-]\d{2}:?\d{2})$/i;
const NUMERIC_UNIX_RE = /^\d{10,13}$/;

function optFiniteNum(val) {
  if (val === null || val === undefined || val === "" || typeof val === "boolean") return null;
  const num = Number(val);
  return Number.isFinite(num) && num >= 0 ? num : null;
}

export function optConfidencePct(val) {
  if (val === null || val === undefined || val === "" || typeof val === "boolean") return null;
  const num = Number(val);
  if (!Number.isFinite(num) || num < 0 || num > 100) return null;
  return Math.round(num * 10) / 10;
}

export function formatScanConfidenceLabel(confidencePct) {
  const valid = optConfidencePct(confidencePct);
  if (valid === null) return "Not available";
  return `${valid.toFixed(1)}%`;
}

function formatMsInCalendarTz(ms, tzOffsetMinutes = null) {
  if (!Number.isFinite(ms)) {
    return { dateKey: null, timeLabel: "" };
  }
  const hasExplicitOffset =
    tzOffsetMinutes !== null && tzOffsetMinutes !== undefined && Number.isFinite(Number(tzOffsetMinutes));
  if (hasExplicitOffset) {
    const shifted = new Date(ms + Number(tzOffsetMinutes) * 60000);
    const y = shifted.getUTCFullYear();
    const m = String(shifted.getUTCMonth() + 1).padStart(2, "0");
    const d = String(shifted.getUTCDate()).padStart(2, "0");
    const hh = String(shifted.getUTCHours()).padStart(2, "0");
    const mm = String(shifted.getUTCMinutes()).padStart(2, "0");
    return { dateKey: `${y}-${m}-${d}`, timeLabel: `${hh}:${mm}` };
  }
  const local = new Date(ms);
  const y = local.getFullYear();
  const m = String(local.getMonth() + 1).padStart(2, "0");
  const d = String(local.getDate()).padStart(2, "0");
  const hh = String(local.getHours()).padStart(2, "0");
  const mm = String(local.getMinutes()).padStart(2, "0");
  return { dateKey: `${y}-${m}-${d}`, timeLabel: `${hh}:${mm}` };
}

function parseLocalWallClockMs(dateStr, timeStr = "00:00", secStr = "00") {
  const m = ISO_DATE_RE.exec(String(dateStr || "").trim());
  if (!m) return 0;
  const hhmm = TIME_HM_RE.exec(String(timeStr || "00:00").trim());
  const hh = hhmm ? Number(hhmm[1]) : 0;
  const mm = hhmm ? Number(hhmm[2]) : 0;
  const ss = Number(secStr) || 0;
  const dt = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), hh, mm, Number.isFinite(ss) ? ss : 0, 0);
  const ms = dt.getTime();
  return Number.isFinite(ms) ? ms : 0;
}

function parseScannedTimestamp(scannedAt, tzOffsetMinutes = null) {
  if (scannedAt === null || scannedAt === undefined || scannedAt === "") {
    return { dateKey: null, timeLabel: "", sortMs: 0 };
  }

  // 1. Date object
  if (scannedAt instanceof Date) {
    const ms = scannedAt.getTime();
    if (!Number.isFinite(ms)) return { dateKey: null, timeLabel: "", sortMs: 0 };
    const formatted = formatMsInCalendarTz(ms, tzOffsetMinutes);
    return { ...formatted, sortMs: ms };
  }

  // 2. Numeric Unix seconds or milliseconds
  if (typeof scannedAt === "number" || (typeof scannedAt === "string" && NUMERIC_UNIX_RE.test(scannedAt.trim()))) {
    const num = Number(scannedAt);
    if (Number.isFinite(num) && num > 0) {
      const ms = num < 1e12 ? num * 1000 : num;
      const formatted = formatMsInCalendarTz(ms, tzOffsetMinutes);
      return { ...formatted, sortMs: ms };
    }
  }

  if (typeof scannedAt !== "string") {
    return { dateKey: null, timeLabel: "", sortMs: 0 };
  }

  const raw = scannedAt.trim();
  if (!raw) return { dateKey: null, timeLabel: "", sortMs: 0 };

  // 3. ISO timestamp with explicit timezone offset (`Z`, `+00:00`, `+05:30`, `GMT`):
  // Convert the instant to the device local calendar date (or explicit tzOffsetMinutes) so
  // e.g. 2026-12-07T21:57:20+00:00 resolves to 2026-12-08 (03:27) in Asia/Kolkata (+05:30).
  if (EXPLICIT_TZ_RE.test(raw)) {
    const isoCandidate = /^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}/.test(raw) ? raw.replace(/\s+/, "T") : raw;
    const ms = Date.parse(isoCandidate);
    if (Number.isFinite(ms)) {
      const formatted = formatMsInCalendarTz(ms, tzOffsetMinutes);
      return { ...formatted, sortMs: ms };
    }
  }

  // 4. Timezone-naive local calendar date / SQL datetime (`YYYY-MM-DD`, `YYYY-MM-DD HH:MM[:SS]`):
  const datePrefix = raw.slice(0, 10);
  if (ISO_DATE_RE.test(datePrefix)) {
    const hmSecMatch = /[T\s](\d{2}:\d{2})(?::(\d{2}))?/.exec(raw);
    const timeLabel = hmSecMatch && TIME_HM_RE.test(hmSecMatch[1]) ? hmSecMatch[1] : "";
    const secStr = hmSecMatch && hmSecMatch[2] ? hmSecMatch[2] : "00";
    const sortMs = parseLocalWallClockMs(datePrefix, timeLabel || "00:00", secStr);
    return { dateKey: datePrefix, timeLabel, sortMs };
  }

  // 5. Fallback Date.parse for non-standard date strings
  const parsed = Date.parse(raw);
  if (Number.isFinite(parsed)) {
    const formatted = formatMsInCalendarTz(parsed, tzOffsetMinutes);
    return { ...formatted, sortMs: parsed };
  }

  return { dateKey: null, timeLabel: "", sortMs: 0 };
}

/**
 * Resolves a safe image URI / HTTP(S) URL for a history record if already stored.
 * Rejects ephemeral cache URIs unless explicitly marked as persistent external URL or saved map entry.
 */
function resolveSafeImageUri(rawCandidate) {
  if (typeof rawCandidate !== "string") return null;
  const clean = rawCandidate.trim();
  if (!clean) return null;
  if (/^https?:\/\/.+/i.test(clean)) return clean;
  if (/^(file|content):\/\/.+/i.test(clean)) {
    // Avoid broken references to temporary ImagePicker / ImageManipulator caches
    if (/\/(ImagePicker|ImageManipulator|cache)\//i.test(clean)) return null;
    return clean;
  }
  return null;
}

/**
 * Normalizes a scan or diary timestamp into a device-local calendar `dateKey` (`YYYY-MM-DD`),
 * `HH:MM` `timeLabel`, and chronological `sortMs`.
 *
 * Documented strategy:
 * - Authoritative local diary fields (`consumedDate`, `consumedTime`) always win for `dateKey`/`timeLabel`
 *   so UTC `created_at` metadata from the server never shifts a diary entry to the wrong local day.
 * - Timezone-aware timestamps (`Z`, `+00:00`, `+05:30`) and Unix timestamps (seconds or ms) are converted
 *   into local calendar date/time (or `tzOffsetMinutes` when supplied in deterministic tests).
 * - Timezone-naive `YYYY-MM-DD[ HH:MM]` strings are preserved as local calendar dates without UTC drift.
 */
export function normalizeHistoryTimestamp({
  consumedDate = null,
  consumedTime = null,
  scannedAt = null,
  tzOffsetMinutes = null
} = {}) {
  const cleanConsumedDate =
    typeof consumedDate === "string" && ISO_DATE_RE.test(consumedDate.trim()) ? consumedDate.trim() : null;
  const cleanConsumedTime =
    typeof consumedTime === "string" && TIME_HM_RE.test(consumedTime.trim()) ? consumedTime.trim() : "";

  const scanned = parseScannedTimestamp(scannedAt, tzOffsetMinutes);

  const dateKey = cleanConsumedDate || scanned.dateKey || null;
  const timeLabel = cleanConsumedTime || scanned.timeLabel || "";

  let sortMs = 0;
  if (cleanConsumedDate) {
    // Use scanned.sortMs (e.g. server created_at) as sub-minute tiebreaker only when it matches
    // the diary entry's consumedDate in local calendar time; otherwise sort under consumedDate.
    if (scanned.sortMs > 0 && scanned.dateKey === cleanConsumedDate) {
      sortMs = scanned.sortMs;
    } else {
      sortMs = parseLocalWallClockMs(cleanConsumedDate, timeLabel || "12:00", "00");
    }
  } else {
    sortMs = scanned.sortMs || (dateKey ? parseLocalWallClockMs(dateKey, timeLabel || "00:00", "00") : 0);
  }

  return {
    dateKey,
    timeLabel,
    sortMs
  };
}

const AI_SCAN_SOURCE_TYPES = new Set([
  "image_recognition_preview",
  "ai_scan",
  "ai_food_scan",
  "food_recognition",
  "image_recognition"
]);

const BARCODE_SCAN_SOURCE_TYPES = new Set([
  "barcode",
  "barcode_scan"
]);

const MANUAL_ENTRY_SOURCE_TYPES = new Set([
  "indian_db_manual",
  "custom_manual",
  "user_corrected",
  "indian_lookup",
  "manual_entry",
  "manual"
]);

export function resolveHistorySourceMeta(recordKind, rawSourceType, record = null) {
  const fallbackRaw =
    rawSourceType !== null && rawSourceType !== undefined && String(rawSourceType).trim() !== ""
      ? rawSourceType
      : record && typeof record === "object"
      ? (record.scan_type ?? record.entry_source ?? record.source_type ?? record.scanType ?? record.entrySource ?? "")
      : "";
  const normalized = String(fallbackRaw || "").trim().toLowerCase();

  if (AI_SCAN_SOURCE_TYPES.has(normalized)) {
    return { sourceType: "ai_scan", sourceLabel: "AI Scan", icon: "📷" };
  }
  if (BARCODE_SCAN_SOURCE_TYPES.has(normalized)) {
    return { sourceType: "barcode_scan", sourceLabel: "Barcode Scan", icon: "⌗" };
  }
  if (MANUAL_ENTRY_SOURCE_TYPES.has(normalized)) {
    return { sourceType: "manual_entry", sourceLabel: "Manual Entry", icon: "✍️" };
  }

  // Only infer when source type field is completely absent/empty on a scan record with verified indicators.
  if (recordKind === "scan" && !normalized && record && typeof record === "object") {
    const hasBarcode = Boolean(String(record.barcode || "").trim());
    const hasPredictedLabel = Boolean(String(record.predicted_label || "").trim());
    const reqId = String(record.client_request_id || "").trim().toLowerCase();
    const isAiClientReq = reqId.startsWith("ai-scan-");

    if (!hasBarcode && (hasPredictedLabel || isAiClientReq)) {
      return { sourceType: "ai_scan", sourceLabel: "AI Scan", icon: "📷" };
    }
    if (hasBarcode && !hasPredictedLabel) {
      return { sourceType: "barcode_scan", sourceLabel: "Barcode Scan", icon: "⌗" };
    }
  }

  return { sourceType: "unknown", sourceLabel: "Unknown Source", icon: "❔" };
}

function lookupFoodImageFromMap(foodImageMap, foodName = "", brandOrRegion = "", barcode = "", databaseRecordId = "") {
  if (!foodImageMap || typeof foodImageMap !== "object") return null;
  if (barcode && foodImageMap[`open_food_facts:${barcode}`]) {
    return resolveSafeImageUri(foodImageMap[`open_food_facts:${barcode}`]);
  }
  if (databaseRecordId && foodImageMap[`indian_db:${databaseRecordId}`]) {
    return resolveSafeImageUri(foodImageMap[`indian_db:${databaseRecordId}`]);
  }
  const cleanName = String(foodName || "").trim().toLowerCase();
  const cleanBrand = String(brandOrRegion || "").trim().toLowerCase();
  if (cleanName) {
    const customKey = `custom_food:${cleanName}|${cleanBrand}`;
    if (foodImageMap[customKey]) return resolveSafeImageUri(foodImageMap[customKey]);
    const dbKey = `indian_db:${cleanName}`;
    if (foodImageMap[dbKey]) return resolveSafeImageUri(foodImageMap[dbKey]);
  }
  return null;
}

/**
 * Normalizes separate `scanHistory` and `diaryEntries` records into unified UI-safe
 * history items without merging separate records or inventing missing nutrition/NOVA data.
 */
export function buildUnifiedHistoryItems(
  scanHistory = [],
  diaryEntries = [],
  foodImageMap = {},
  { tzOffsetMinutes = null } = {}
) {
  const items = [];
  const seenKeys = new Set();
  const seenScanReqIds = new Set();
  const seenDiaryReqIds = new Set();

  for (let i = 0; i < (Array.isArray(scanHistory) ? scanHistory.length : 0); i++) {
    const s = scanHistory[i];
    if (!s || typeof s !== "object") continue;

    const reqId = String(s.client_request_id || "").trim();
    if (reqId) {
      if (seenScanReqIds.has(reqId)) continue;
      seenScanReqIds.add(reqId);
    }

    let uid = `scan:${s.id ?? (reqId || i)}`;
    if (seenKeys.has(uid)) {
      if (!reqId) continue;
      uid = `scan:${s.id ?? i}:${reqId}`;
      if (seenKeys.has(uid)) continue;
    }
    seenKeys.add(uid);

    const ts = normalizeHistoryTimestamp({
      scannedAt: s.scanned_at ?? s.scannedAt ?? s.created_at ?? null,
      tzOffsetMinutes
    });
    const srcMeta = resolveHistorySourceMeta(
      "scan",
      s.scan_type ?? s.source_type ?? s.entry_source ?? s.scanType,
      s
    );
    const novaInfo = getNovaClassificationInfo(s.nova_group);
    const foodName =
      String(s.confirmed_food_name || s.scanned_food_name || s.predicted_label || "").trim() ||
      (s.barcode ? `Scanned Product #${s.barcode}` : "Unnamed Scan");

    const imageUri =
      resolveSafeImageUri(s.image_url || s.thumbnail_uri) ||
      lookupFoodImageFromMap(foodImageMap, foodName, s.brand, s.barcode, "");

    items.push({
      uid,
      recordKind: "scan",
      rawId: s.id ?? null,
      clientRequestId: s.client_request_id || "",
      linkedDiaryEntryId: s.diary_entry_id ?? null,
      isLoggedInDiary: s.diary_entry_id !== null && s.diary_entry_id !== undefined,
      foodName,
      brand: String(s.brand || "").trim(),
      category: String(s.food_category || "").trim(),
      barcode: String(s.barcode || "").trim(),
      predictedLabel: String(s.predicted_label || "").trim(),
      confidencePct: optConfidencePct(s.confidence_pct ?? s.confidencePct),
      confirmationStatus: String(s.confirmation_status || "preview_only"),
      sourceType: srcMeta.sourceType,
      sourceLabel: srcMeta.sourceLabel,
      sourceIcon: srcMeta.icon,
      dateKey: ts.dateKey,
      timeLabel: ts.timeLabel,
      sortMs: ts.sortMs,
      scannedAt: s.scanned_at || null,
      quantityValue: optFiniteNum(s.quantity_value),
      quantityUnit: String(s.quantity_unit || "").trim(),
      mealType: "",
      novaGroup: novaInfo.group,
      novaInfo,
      imageUri,
      nutrition: {
        calories_kcal: optFiniteNum(s.calories_kcal),
        protein_g: optFiniteNum(s.protein_g),
        carbs_g: optFiniteNum(s.carbs_g),
        fat_g: optFiniteNum(s.fat_g),
        fiber_g: optFiniteNum(s.fiber_g),
        sugars_g: optFiniteNum(s.sugars_g),
        sat_fat_g: optFiniteNum(s.sat_fat_g),
        sodium_mg: optFiniteNum(s.sodium_mg)
      },
      notes: "",
      editable: false,
      rawRecord: s
    });
  }

  for (let i = 0; i < (Array.isArray(diaryEntries) ? diaryEntries.length : 0); i++) {
    const d = diaryEntries[i];
    if (!d || typeof d !== "object") continue;

    const reqId = String(d.client_request_id || "").trim();
    if (reqId) {
      if (seenDiaryReqIds.has(reqId)) continue;
      seenDiaryReqIds.add(reqId);
    }

    let uid = `diary:${d.id ?? (reqId || i)}`;
    if (seenKeys.has(uid)) {
      if (!reqId) continue;
      uid = `diary:${d.id ?? i}:${reqId}`;
      if (seenKeys.has(uid)) continue;
    }
    seenKeys.add(uid);

    const ts = normalizeHistoryTimestamp({
      consumedDate: d.consumed_date,
      consumedTime: d.consumed_time,
      scannedAt: d.created_at || d.updated_at || null,
      tzOffsetMinutes
    });
    const srcMeta = resolveHistorySourceMeta(
      "diary",
      d.entry_source ?? d.source_type ?? d.entrySource,
      d
    );
    const novaInfo = getNovaClassificationInfo(d.nova_group);
    const foodName = String(d.food_name || "").trim() || "Unnamed Food Entry";
    const imageUri =
      resolveSafeImageUri(d.image_url || d.thumbnail_uri) ||
      lookupFoodImageFromMap(foodImageMap, foodName, d.brand_or_region, d.barcode, d.database_record_id);

    items.push({
      uid,
      recordKind: "diary",
      rawId: d.id ?? null,
      clientRequestId: d.client_request_id || "",
      linkedDiaryEntryId: d.id ?? null,
      isLoggedInDiary: true,
      foodName,
      brand: String(d.brand_or_region || "").trim(),
      category: String(d.food_category || "").trim(),
      barcode: String(d.barcode || "").trim(),
      predictedLabel: "",
      confidencePct: null,
      confirmationStatus: "confirmed",
      sourceType: srcMeta.sourceType,
      sourceLabel: srcMeta.sourceLabel,
      sourceIcon: srcMeta.icon,
      dateKey: ts.dateKey,
      timeLabel: ts.timeLabel,
      sortMs: ts.sortMs,
      scannedAt: d.consumed_date ? `${d.consumed_date} ${d.consumed_time || ""}`.trim() : null,
      quantityValue: optFiniteNum(d.quantity_value),
      quantityUnit: String(d.quantity_unit || "").trim(),
      mealType: String(d.meal_type || "").trim(),
      novaGroup: novaInfo.group,
      novaInfo,
      imageUri,
      nutrition: {
        calories_kcal: optFiniteNum(d.calories_kcal),
        protein_g: optFiniteNum(d.protein_g),
        carbs_g: optFiniteNum(d.carbs_g),
        fat_g: optFiniteNum(d.fat_g),
        fiber_g: optFiniteNum(d.fiber_g),
        sugars_g: optFiniteNum(d.sugars_g),
        sat_fat_g: optFiniteNum(d.sat_fat_g),
        sodium_mg: optFiniteNum(d.sodium_mg)
      },
      notes: String(d.notes || "").trim(),
      editable: true,
      rawRecord: d
    });
  }

  return items;
}

/**
 * Shared idempotent sync merger preserving server records plus unsynced local entries
 * (`id < 0` or missing from server response) without duplicates.
 */
function mergeIdempotentSyncLists(serverItems = [], localItems = [], secondaryKeyFn = null) {
  const merged = [];
  const seenReqIds = new Set();
  const seenServerIds = new Set();
  const seenSecondary = new Set();

  for (const s of Array.isArray(serverItems) ? serverItems : []) {
    if (!s || typeof s !== "object") continue;
    if (typeof s.id === "number" && s.id > 0) seenServerIds.add(s.id);
    if (typeof s.id === "string" && s.id.trim()) seenServerIds.add(s.id.trim());
    const reqId = String(s.client_request_id || "").trim();
    if (reqId) seenReqIds.add(reqId);
    const secKey = secondaryKeyFn ? secondaryKeyFn(s) : "";
    if (secKey) seenSecondary.add(secKey);
    merged.push(s);
  }

  for (const l of Array.isArray(localItems) ? localItems : []) {
    if (!l || typeof l !== "object") continue;
    const reqId = String(l.client_request_id || "").trim();
    if (reqId && seenReqIds.has(reqId)) continue;
    if (typeof l.id === "number" && l.id > 0 && seenServerIds.has(l.id)) continue;
    if (typeof l.id === "string" && l.id.trim() && seenServerIds.has(l.id.trim())) continue;
    const secKey = secondaryKeyFn ? secondaryKeyFn(l) : "";
    if (secKey && seenSecondary.has(secKey)) continue;
    merged.push(l);
  }

  return merged;
}

/**
 * Merges server and local scan history lists idempotently without duplicating records.
 */
export function mergeScanHistoryLists(serverItems = [], localItems = []) {
  return mergeIdempotentSyncLists(serverItems, localItems);
}

/**
 * Merges server and local diary entries idempotently so unsynced offline entries
 * (`id < 0` or missing from server response) are never lost on refresh.
 */
export function mergeDiaryEntryLists(serverEntries = [], localEntries = []) {
  return mergeIdempotentSyncLists(serverEntries, localEntries);
}

/**
 * Merges server and local water logs idempotently so offline water entries persist across sync.
 */
export function mergeWaterEntryLists(serverEntries = [], localEntries = []) {
  return mergeIdempotentSyncLists(serverEntries, localEntries);
}

/**
 * Merges server and local weight logs idempotently, matching natural `(date, time, kg)` keys.
 */
export function mergeWeightEntryLists(serverEntries = [], localEntries = []) {
  return mergeIdempotentSyncLists(serverEntries, localEntries, (w) => {
    const d = String(w?.recorded_date || "").trim();
    const t = String(w?.recorded_time || "").trim();
    const kg = Number.isFinite(Number(w?.weight_kg)) ? String(Math.round(Number(w.weight_kg) * 100) / 100) : "";
    return d && kg ? `${d}|${t}|${kg}` : "";
  });
}

/**
 * Merges server and local favorite foods idempotently by `food_key` or `(source_type, food_name)`.
 */
export function mergeFavoriteFoodLists(serverItems = [], localItems = []) {
  return mergeIdempotentSyncLists(serverItems, localItems, (f) => {
    const fk = String(f?.food_key || "").trim().toLowerCase();
    if (fk) return `fk:${fk}`;
    const name = String(f?.food_name || "").trim().toLowerCase();
    const src = String(f?.source_type || "").trim().toLowerCase();
    return name ? `nm:${src}|${name}` : "";
  });
}

/**
 * Merges server and local custom foods idempotently without losing offline creations.
 */
export function mergeCustomFoodLists(serverItems = [], localItems = []) {
  return mergeIdempotentSyncLists(serverItems, localItems);
}

/**
 * Combines text search, date range, source filter, NOVA group filter (valid 1..4 only),
 * and chronological sort cleanly.
 */
export function filterAndSortHistoryItems(
  items = [],
  {
    query = "",
    dateRange = "all",
    startDate = "",
    endDate = "",
    sourceFilter = "all",
    novaFilter = "all",
    sortOrder = "newest",
    todayDate = todayIsoDate()
  } = {}
) {
  const q = String(query || "").trim().toLowerCase();
  const validStart = ISO_DATE_RE.test(String(startDate || "").trim()) ? String(startDate).trim() : null;
  const validEnd = ISO_DATE_RE.test(String(endDate || "").trim()) ? String(endDate).trim() : null;

  let rangeMin = null;
  let rangeMax = null;
  if (dateRange === "today") {
    rangeMin = todayDate;
    rangeMax = todayDate;
  } else if (dateRange === "7d") {
    rangeMin = shiftIsoDate(todayDate, -6);
    rangeMax = todayDate;
  } else if (dateRange === "30d") {
    rangeMin = shiftIsoDate(todayDate, -29);
    rangeMax = todayDate;
  } else if (dateRange === "custom") {
    rangeMin = validStart;
    rangeMax = validEnd;
  }

  const targetNova = ["1", "2", "3", "4"].includes(String(novaFilter)) ? Number(novaFilter) : null;

  const filtered = (Array.isArray(items) ? items : []).filter((item) => {
    if (!item || typeof item !== "object") return false;

    if (sourceFilter && sourceFilter !== "all" && item.sourceType !== sourceFilter) {
      return false;
    }

    if (targetNova !== null && item.novaGroup !== targetNova) {
      return false;
    }

    if (rangeMin || rangeMax) {
      if (!item.dateKey) return false;
      if (rangeMin && item.dateKey < rangeMin) return false;
      if (rangeMax && item.dateKey > rangeMax) return false;
    }

    if (q) {
      const hay = [
        item.foodName,
        item.brand,
        item.category,
        item.barcode,
        item.predictedLabel,
        item.sourceLabel
      ]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }

    return true;
  });

  filtered.sort((a, b) => {
    if (a.sortMs !== b.sortMs) {
      return sortOrder === "oldest" ? a.sortMs - b.sortMs : b.sortMs - a.sortMs;
    }
    return String(a.uid).localeCompare(String(b.uid));
  });

  return filtered;
}

/**
 * Groups sorted history items under date headings without altering sort order.
 */
export function groupHistoryItemsByDate(sortedItems = [], todayDate = todayIsoDate()) {
  const groups = [];
  const byKey = new Map();
  const yesterdayDate = shiftIsoDate(todayDate, -1);

  for (const item of Array.isArray(sortedItems) ? sortedItems : []) {
    const key = item?.dateKey || "unknown";
    let group = byKey.get(key);
    if (!group) {
      let headerLabel = "Date Unavailable";
      if (key === todayDate) {
        headerLabel = `Today • ${formatFriendlyDate(key)}`;
      } else if (key === yesterdayDate) {
        headerLabel = `Yesterday • ${formatFriendlyDate(key)}`;
      } else if (key !== "unknown") {
        headerLabel = formatFriendlyDate(key);
      }
      group = { dateKey: key, headerLabel, items: [] };
      byKey.set(key, group);
      groups.push(group);
    }
    group.items.push(item);
  }

  return groups;
}
