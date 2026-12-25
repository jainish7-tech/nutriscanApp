import AsyncStorage from "@react-native-async-storage/async-storage";
import {
  DEFAULT_NUTRITION_GOALS,
  generateClientRequestId,
  isDuplicateFavorite,
  isDuplicateWeightEntry,
  resolveEffectiveGoals,
  todayIsoDate
} from "../utils/nutritionCalculator.js";

const STORE_PREFIX = "nutriscan.tracking_store.v1";

function getStoreKey(userId = null) {
  const cleanId = userId !== null && userId !== undefined && String(userId).trim()
    ? String(userId).trim()
    : "local";
  return `${STORE_PREFIX}.${cleanId}`;
}

export function createEmptyTrackingSnapshot(goals = DEFAULT_NUTRITION_GOALS) {
  return {
    version: "stage2_51.v1",
    goals: resolveEffectiveGoals(goals, null),
    hasCustomSavedGoals: false,
    diaryEntries: [],
    waterEntries: [],
    weightEntries: [],
    customFoods: [],
    favoriteFoods: [],
    scanHistory: [],
    nextLocalId: 1
  };
}

export async function loadTrackingSnapshot(userId = null, storage = AsyncStorage) {
  const key = getStoreKey(userId);
  try {
    const raw = await storage.getItem(key);
    if (!raw) return createEmptyTrackingSnapshot();
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return createEmptyTrackingSnapshot();
    return {
      version: "stage2_51.v1",
      goals: resolveEffectiveGoals(parsed.goals, null),
      hasCustomSavedGoals: Boolean(parsed.hasCustomSavedGoals),
      diaryEntries: Array.isArray(parsed.diaryEntries) ? parsed.diaryEntries : [],
      waterEntries: Array.isArray(parsed.waterEntries) ? parsed.waterEntries : [],
      weightEntries: Array.isArray(parsed.weightEntries) ? parsed.weightEntries : [],
      customFoods: Array.isArray(parsed.customFoods) ? parsed.customFoods : [],
      favoriteFoods: Array.isArray(parsed.favoriteFoods) ? parsed.favoriteFoods : [],
      scanHistory: Array.isArray(parsed.scanHistory) ? parsed.scanHistory : [],
      nextLocalId: Number.isFinite(Number(parsed.nextLocalId)) ? Number(parsed.nextLocalId) : 1
    };
  } catch {
    return createEmptyTrackingSnapshot();
  }
}

export async function saveTrackingSnapshot(snapshot, userId = null, storage = AsyncStorage) {
  const key = getStoreKey(userId);
  try {
    await storage.setItem(key, JSON.stringify(snapshot));
  } catch {
    // Graceful degradation if storage quota is temporarily constrained
  }
  return snapshot;
}

export async function saveLocalGoals(goalsPayload, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const mergedGoals = resolveEffectiveGoals(goalsPayload, null);
  const next = {
    ...snap,
    goals: mergedGoals,
    hasCustomSavedGoals: true
  };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

function allocateNextLocalNegativeId(snap) {
  let maxNegMag = Math.max(0, (Number(snap?.nextLocalId) || 1) - 1);
  const lists = [
    snap?.diaryEntries,
    snap?.waterEntries,
    snap?.weightEntries,
    snap?.customFoods,
    snap?.favoriteFoods,
    snap?.scanHistory
  ];
  for (const arr of lists) {
    if (!Array.isArray(arr)) continue;
    for (const item of arr) {
      const idNum = Number(item?.id);
      if (Number.isFinite(idNum) && idNum < 0) {
        const mag = Math.abs(Math.trunc(idNum));
        if (mag > maxNegMag) maxNegMag = mag;
      }
    }
  }
  const nextCounter = maxNegMag + 1;
  return { id: -nextCounter, nextLocalId: nextCounter + 1 };
}

export async function addLocalDiaryRecord(entryPayload, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const reqId = entryPayload.client_request_id || generateClientRequestId("diary");
  const duplicate = snap.diaryEntries.find((e) => e?.client_request_id && e.client_request_id === reqId);
  if (duplicate) return { snapshot: snap, entry: duplicate, created: false };

  const alloc = allocateNextLocalNegativeId(snap);
  const id = entryPayload.id ?? alloc.id;
  const created = {
    consumed_date: todayIsoDate(),
    ...entryPayload,
    id,
    client_request_id: reqId
  };
  const next = {
    ...snap,
    diaryEntries: [created, ...snap.diaryEntries],
    nextLocalId: alloc.nextLocalId
  };
  await saveTrackingSnapshot(next, userId, storage);
  return { snapshot: next, entry: created, created: true };
}

export async function updateLocalDiaryRecord(entryId, updates, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const diaryEntries = snap.diaryEntries.map((e) =>
    e.id === entryId ? { ...e, ...updates } : e
  );
  const next = { ...snap, diaryEntries };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function deleteLocalDiaryRecord(entryId, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const next = {
    ...snap,
    diaryEntries: snap.diaryEntries.filter((e) => e.id !== entryId)
  };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function addLocalWaterRecord(waterPayload, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const reqId = waterPayload.client_request_id || generateClientRequestId("water");
  const duplicate = snap.waterEntries.find((w) => w?.client_request_id && w.client_request_id === reqId);
  if (duplicate) return { snapshot: snap, entry: duplicate, created: false };

  const alloc = allocateNextLocalNegativeId(snap);
  const id = waterPayload.id ?? alloc.id;
  const created = {
    consumed_date: todayIsoDate(),
    ...waterPayload,
    id,
    client_request_id: reqId
  };
  const next = {
    ...snap,
    waterEntries: [created, ...snap.waterEntries],
    nextLocalId: alloc.nextLocalId
  };
  await saveTrackingSnapshot(next, userId, storage);
  return { snapshot: next, entry: created, created: true };
}

export async function updateLocalWaterRecord(waterId, updates, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const waterEntries = snap.waterEntries.map((w) =>
    w.id === waterId ? { ...w, ...updates } : w
  );
  const next = { ...snap, waterEntries };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function deleteLocalWaterRecord(waterId, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const next = {
    ...snap,
    waterEntries: snap.waterEntries.filter((w) => w.id !== waterId)
  };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function addLocalWeightRecord(weightPayload, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  if (isDuplicateWeightEntry(snap.weightEntries, weightPayload)) {
    return { snapshot: snap, entry: null, created: false, duplicate: true };
  }
  const alloc = allocateNextLocalNegativeId(snap);
  const reqId = weightPayload.client_request_id || generateClientRequestId("weight");
  const id = weightPayload.id ?? alloc.id;
  const created = {
    recorded_date: todayIsoDate(),
    ...weightPayload,
    id,
    client_request_id: reqId
  };
  const next = {
    ...snap,
    weightEntries: [created, ...snap.weightEntries],
    nextLocalId: alloc.nextLocalId
  };
  await saveTrackingSnapshot(next, userId, storage);
  return { snapshot: next, entry: created, created: true, duplicate: false };
}

export async function updateLocalWeightRecord(weightId, updates, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const weightEntries = snap.weightEntries.map((w) =>
    w.id === weightId ? { ...w, ...updates } : w
  );
  const next = { ...snap, weightEntries };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function deleteLocalWeightRecord(weightId, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const next = {
    ...snap,
    weightEntries: snap.weightEntries.filter((w) => w.id !== weightId)
  };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function toggleLocalFavoriteRecord(favPayload, isFav, existingFavId, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  if (isFav && existingFavId !== null && existingFavId !== undefined) {
    const next = {
      ...snap,
      favoriteFoods: snap.favoriteFoods.filter((f) => f.id !== existingFavId)
    };
    await saveTrackingSnapshot(next, userId, storage);
    return { snapshot: next, added: false };
  }
  if (isDuplicateFavorite(snap.favoriteFoods, favPayload)) {
    return { snapshot: snap, added: false };
  }
  const alloc = allocateNextLocalNegativeId(snap);
  const id = favPayload.id ?? alloc.id;
  const next = {
    ...snap,
    favoriteFoods: [{ ...favPayload, id }, ...snap.favoriteFoods],
    nextLocalId: alloc.nextLocalId
  };
  await saveTrackingSnapshot(next, userId, storage);
  return { snapshot: next, added: true };
}

export async function addLocalCustomFoodRecord(customPayload, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const alloc = allocateNextLocalNegativeId(snap);
  const id = customPayload.id ?? alloc.id;
  const created = { ...customPayload, id };
  const next = {
    ...snap,
    customFoods: [created, ...snap.customFoods],
    nextLocalId: alloc.nextLocalId
  };
  await saveTrackingSnapshot(next, userId, storage);
  return { snapshot: next, item: created };
}

export async function updateLocalCustomFoodRecord(foodId, updates, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const customFoods = snap.customFoods.map((cf) => (cf.id === foodId ? { ...cf, ...updates } : cf));
  const next = { ...snap, customFoods };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function deleteLocalCustomFoodRecord(foodId, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const next = {
    ...snap,
    customFoods: snap.customFoods.filter((cf) => cf.id !== foodId)
  };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function addLocalScanHistoryRecord(scanPayload, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const reqId = String(scanPayload?.client_request_id || "").trim() || generateClientRequestId("scan");
  const duplicate = snap.scanHistory.find((s) => s?.client_request_id && s.client_request_id === reqId);
  if (duplicate) {
    return { snapshot: snap, item: duplicate, created: false };
  }
  const alloc = allocateNextLocalNegativeId(snap);
  const id = scanPayload?.id ?? alloc.id;
  const created = {
    scanned_at: new Date().toISOString(),
    ...scanPayload,
    id,
    client_request_id: reqId
  };
  const next = {
    ...snap,
    scanHistory: [created, ...snap.scanHistory],
    nextLocalId: alloc.nextLocalId
  };
  await saveTrackingSnapshot(next, userId, storage);
  return { snapshot: next, item: created, created: true };
}

export async function linkLocalScanToDiaryRecord(scanRef, diaryEntryId, userId = null, storage = AsyncStorage) {
  const cleanRef = scanRef === null || scanRef === undefined ? "" : String(scanRef).trim();
  if (!cleanRef || diaryEntryId === null || diaryEntryId === undefined) {
    return null;
  }
  const snap = await loadTrackingSnapshot(userId, storage);
  let matched = false;
  const scanHistory = snap.scanHistory.map((s) => {
    if (!s || typeof s !== "object") return s;
    const isMatch =
      (s.client_request_id && String(s.client_request_id).trim() === cleanRef) ||
      (s.id !== null && s.id !== undefined && String(s.id) === cleanRef);
    if (!isMatch) return s;
    matched = true;
    return { ...s, diary_entry_id: diaryEntryId };
  });
  if (!matched) {
    return snap;
  }
  const next = { ...snap, scanHistory };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}

export async function deleteLocalScanHistoryRecord(scanId, userId = null, storage = AsyncStorage) {
  const snap = await loadTrackingSnapshot(userId, storage);
  const next = {
    ...snap,
    scanHistory: snap.scanHistory.filter((s) => s.id !== scanId && s.client_request_id !== scanId)
  };
  await saveTrackingSnapshot(next, userId, storage);
  return next;
}
