import AsyncStorage from "@react-native-async-storage/async-storage";
import { AI_API_BASE_URL, fetchWithTimeout, recordNetworkDiagnostic } from "./foodApi.js";
import { generateClientRequestId } from "../utils/nutritionCalculator.js";

const SESSION_KEY = "nutriscan.auth.session.v1";
const SECURE_TOKEN_KEY = "nutriscan.auth.token.v2";
const THEME_KEY = "nutriscan.theme.v1";
const API_TIMEOUT_MS = 9000;

function resolveSecureStore(explicitStore) {
  if (explicitStore !== undefined) return explicitStore;
  if (typeof globalThis !== "undefined" && globalThis.__NUTRISCAN_SECURE_STORE__) {
    return globalThis.__NUTRISCAN_SECURE_STORE__;
  }
  return null;
}

export class ApiError extends Error {
  constructor(message, status = 0, code = "API_ERROR") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function requestJson(
  path,
  { method = "GET", body = null, token = null, fetchImpl = fetch, baseUrl = AI_API_BASE_URL, timeoutMs = API_TIMEOUT_MS } = {}
) {
  const headers = { Accept: "application/json" };
  if (body !== null) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const endpointPath = String(path || "").split("?")[0];
  const t0 = Date.now();
  let response;
  try {
    response = await fetchWithTimeout(
      `${baseUrl}${path}`,
      {
        method,
        headers,
        body: body !== null ? JSON.stringify(body) : undefined
      },
      timeoutMs,
      fetchImpl
    );
  } catch (err) {
    const rawMsg = String(err?.message || "");
    if (err?.name === "AbortError" || /timed out/i.test(rawMsg)) {
      recordNetworkDiagnostic("API_TIMEOUT", {
        baseUrl,
        method,
        endpoint: endpointPath,
        errorCode: "TIMEOUT",
        durationMs: Math.max(0, Date.now() - t0)
      });
      throw new ApiError(
        `Request timed out connecting to NutriScan server (${baseUrl}). Ensure the backend server is running and reachable on the same network.`,
        0,
        "TIMEOUT"
      );
    }
    recordNetworkDiagnostic("API_NETWORK_ERROR", {
      baseUrl,
      method,
      endpoint: endpointPath,
      errorCode: "NETWORK_ERROR",
      durationMs: Math.max(0, Date.now() - t0)
    });
    throw new ApiError(
      `Cannot reach NutriScan server at ${baseUrl}. Ensure the backend (api.py on port 8000) is running and phone/PC are on the same network.`,
      0,
      "NETWORK_ERROR"
    );
  }

  const rawText = await response.text();
  let parsed = null;
  if (rawText) {
    try {
      parsed = JSON.parse(rawText);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    let detail = parsed?.detail;
    if (Array.isArray(detail)) {
      detail = detail.map((d) => d?.msg || "").filter(Boolean).join("; ");
    }
    const code =
      response.status === 401
        ? "UNAUTHORIZED"
        : response.status === 429
        ? "RATE_LIMITED"
        : response.status === 422 || response.status === 400
        ? "VALIDATION_ERROR"
        : "HTTP_ERROR";
    recordNetworkDiagnostic("API_HTTP_ERROR", {
      baseUrl,
      method,
      endpoint: endpointPath,
      status: response.status,
      errorCode: code,
      durationMs: Math.max(0, Date.now() - t0)
    });
    throw new ApiError(
      detail || `Request failed (HTTP ${response.status}).`,
      response.status,
      code
    );
  }

  return parsed || {};
}

export async function checkBackendHealth({ fetchImpl = fetch, baseUrl = AI_API_BASE_URL, timeoutMs = 3000 } = {}) {
  const t0 = Date.now();
  try {
    const res = await requestJson("/health", {
      method: "GET",
      fetchImpl,
      baseUrl,
      timeoutMs
    });
    const isHealthyPayload =
      res?.status === "healthy" ||
      res?.status === "ok" ||
      Boolean(res?.indian_food_db_loaded || res?.user_db_ready || res?.model_loaded);
    recordNetworkDiagnostic("HEALTH_CHECK", {
      baseUrl,
      endpoint: "/health",
      reachable: isHealthyPayload,
      indianFoodDbLoaded: Boolean(res?.indian_food_db_loaded),
      indianFoodRecords: typeof res?.indian_food_records === "number" ? res.indian_food_records : null,
      durationMs: Math.max(0, Date.now() - t0)
    });
    return {
      reachable: isHealthyPayload,
      baseUrl,
      details: res,
      error: isHealthyPayload ? "" : `Unexpected health response from ${baseUrl}/health.`
    };
  } catch (err) {
    recordNetworkDiagnostic("HEALTH_CHECK_ERROR", {
      baseUrl,
      endpoint: "/health",
      reachable: false,
      errorCode: err?.code || "NETWORK_ERROR",
      durationMs: Math.max(0, Date.now() - t0)
    });
    return {
      reachable: false,
      baseUrl,
      details: null,
      error: err?.message || `Unable to reach ${baseUrl}`
    };
  }
}

export async function loadStoredSession(storage = AsyncStorage, secureStoreOverride = undefined) {
  try {
    const raw = await storage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !parsed.user) return null;

    const secStore = resolveSecureStore(secureStoreOverride);
    let token = typeof parsed.access_token === "string" ? parsed.access_token : null;
    if (secStore && typeof secStore.getItemAsync === "function") {
      let secToken = null;
      try {
        secToken = await secStore.getItemAsync(SECURE_TOKEN_KEY);
      } catch {
        secToken = null;
      }
      if (secToken) {
        token = secToken;
        if (parsed.access_token) {
          // Scrub any lingering plaintext token from AsyncStorage immediately
          const cleanUser = { ...parsed.user };
          delete cleanUser.password;
          delete cleanUser.password_hash;
          await storage.setItem(SESSION_KEY, JSON.stringify({ user: cleanUser, token_in_secure_store: true }));
        }
      } else if (token && typeof secStore.setItemAsync === "function") {
        // Transparently migrate legacy AsyncStorage token into hardware-backed SecureStore
        try {
          await secStore.setItemAsync(SECURE_TOKEN_KEY, token);
          const cleanUser = { ...parsed.user };
          delete cleanUser.password;
          delete cleanUser.password_hash;
          await storage.setItem(SESSION_KEY, JSON.stringify({ user: cleanUser, token_in_secure_store: true }));
        } catch {
          // If Keystore write fails temporarily, return in-memory token without crashing startup
        }
      }
    }
    if (!token || typeof token !== "string") return null;
    return { access_token: token, user: parsed.user };
  } catch {
    return null;
  }
}

export async function saveStoredSession(session, storage = AsyncStorage, secureStoreOverride = undefined) {
  if (!session || !session.access_token || !session.user) return;
  // Never store any password field locally
  const cleanUser = { ...session.user };
  delete cleanUser.password;
  delete cleanUser.password_hash;

  const secStore = resolveSecureStore(secureStoreOverride);
  if (secStore && typeof secStore.setItemAsync === "function") {
    try {
      await secStore.setItemAsync(SECURE_TOKEN_KEY, session.access_token);
      await storage.setItem(
        SESSION_KEY,
        JSON.stringify({
          token_in_secure_store: true,
          user: cleanUser
        })
      );
      return;
    } catch {
      // Do not fall back to writing raw access_token into AsyncStorage when SecureStore is active;
      // keep public metadata only so next launch safely prompts re-authentication if Keystore locked.
      await storage.setItem(SESSION_KEY, JSON.stringify({ token_in_secure_store: true, user: cleanUser }));
      return;
    }
  }

  await storage.setItem(
    SESSION_KEY,
    JSON.stringify({
      access_token: session.access_token,
      user: cleanUser
    })
  );
}

export async function clearStoredSession(storage = AsyncStorage, secureStoreOverride = undefined) {
  try {
    await storage.removeItem(SESSION_KEY);
  } catch {
    // Ignore storage removal errors cleanly
  }
  try {
    const secStore = resolveSecureStore(secureStoreOverride);
    if (secStore && typeof secStore.deleteItemAsync === "function") {
      await secStore.deleteItemAsync(SECURE_TOKEN_KEY);
    }
  } catch {
    // Ignore secure store removal errors cleanly
  }
}

export async function loadThemeMode(storage = AsyncStorage) {
  try {
    const mode = await storage.getItem(THEME_KEY);
    return mode === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

export async function saveThemeMode(mode, storage = AsyncStorage) {
  try {
    await storage.setItem(THEME_KEY, mode === "dark" ? "dark" : "light");
  } catch {
    // Non-critical UI preference
  }
}

const AUTH_EMAIL_RE = /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$/;

export function validateAuthForm({ mode = "login", email = "", password = "", fullName = "", confirmPw = "" } = {}) {
  const cleanEmail = String(email || "").trim().toLowerCase();
  if (!cleanEmail) {
    return { valid: false, error: "Please enter your email address.", cleanEmail };
  }
  if (!AUTH_EMAIL_RE.test(cleanEmail)) {
    return { valid: false, error: "Please enter a valid email address.", cleanEmail };
  }
  if (mode === "register") {
    const cleanName = String(fullName || "").trim();
    if (cleanName.length < 2) {
      return { valid: false, error: "Full name must be at least 2 characters.", cleanEmail };
    }
    if (String(password).length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      return {
        valid: false,
        error: "Password must be at least 8 characters and include a letter and a number.",
        cleanEmail
      };
    }
    if (password !== confirmPw) {
      return { valid: false, error: "Passwords do not match.", cleanEmail };
    }
    return { valid: true, error: "", cleanEmail, cleanName };
  }
  if (!password) {
    return { valid: false, error: "Please enter your password.", cleanEmail };
  }
  return { valid: true, error: "", cleanEmail };
}

export async function registerUser({ email, fullName, password }, opts = {}) {
  const cleanEmail = String(email || "").trim().toLowerCase();
  const res = await requestJson("/auth/register", {
    method: "POST",
    body: { email: cleanEmail, full_name: String(fullName || "").trim(), password },
    ...opts
  });
  if (!res?.access_token || !res?.user) {
    throw new ApiError("Server returned an incomplete registration session.", 502, "INVALID_RESPONSE");
  }
  await saveStoredSession({ access_token: res.access_token, user: res.user }, opts.storage, opts.secureStore);
  return res;
}

export async function loginUser({ email, password }, opts = {}) {
  const cleanEmail = String(email || "").trim().toLowerCase();
  const res = await requestJson("/auth/login", {
    method: "POST",
    body: { email: cleanEmail, password },
    ...opts
  });
  if (!res?.access_token || !res?.user) {
    throw new ApiError("Server returned an incomplete authentication session.", 502, "INVALID_RESPONSE");
  }
  await saveStoredSession({ access_token: res.access_token, user: res.user }, opts.storage, opts.secureStore);
  return res;
}

export async function logoutUser(token, opts = {}) {
  try {
    if (token) {
      await requestJson("/auth/logout", { method: "POST", token, ...opts });
    }
  } catch {
    // Clear local session even if backend is offline
  }
  await clearStoredSession(opts.storage);
}

export async function fetchCurrentUser(token, opts = {}) {
  const res = await requestJson("/auth/me", { method: "GET", token, ...opts });
  if (res.user) {
    await saveStoredSession({ access_token: token, user: res.user }, opts.storage);
  }
  return res;
}

export async function changeUserPassword(token, currentPassword, newPassword, opts = {}) {
  return requestJson("/auth/change-password", {
    method: "POST",
    token,
    body: { current_password: currentPassword, new_password: newPassword },
    ...opts
  });
}

export async function updateUserProfile(token, profilePayload, opts = {}) {
  const res = await requestJson("/profile", {
    method: "PUT",
    token,
    body: profilePayload,
    ...opts
  });
  if (res.user) {
    await saveStoredSession({ access_token: token, user: res.user }, opts.storage);
  }
  return res;
}

export async function fetchDiaryEntries(token, filters = {}, opts = {}) {
  const params = new URLSearchParams();
  if (filters.date) params.set("date", filters.date);
  if (filters.start_date) params.set("start_date", filters.start_date);
  if (filters.end_date) params.set("end_date", filters.end_date);
  if (filters.meal_type) params.set("meal_type", filters.meal_type);
  if (filters.category) params.set("category", filters.category);
  if (filters.source) params.set("source", filters.source);
  const qs = params.toString();
  return requestJson(`/diary${qs ? `?${qs}` : ""}`, { method: "GET", token, ...opts });
}

export async function addDiaryEntry(token, entryPayload, opts = {}) {
  const body = {
    client_request_id: entryPayload.client_request_id || generateClientRequestId("diary"),
    ...entryPayload
  };
  return requestJson("/diary", { method: "POST", token, body, ...opts });
}

export async function editDiaryEntry(token, entryId, updates, opts = {}) {
  return requestJson(`/diary/${entryId}`, { method: "PUT", token, body: updates, ...opts });
}

export async function deleteDiaryEntry(token, entryId, opts = {}) {
  return requestJson(`/diary/${entryId}`, { method: "DELETE", token, ...opts });
}

export async function fetchScanHistory(token, filters = {}, opts = {}) {
  const params = new URLSearchParams();
  if (filters.date) params.set("date", filters.date);
  if (filters.category) params.set("category", filters.category);
  if (filters.scan_type) params.set("scan_type", filters.scan_type);
  const qs = params.toString();
  return requestJson(`/history${qs ? `?${qs}` : ""}`, { method: "GET", token, ...opts });
}

export async function addScanHistoryItem(token, scanPayload, opts = {}) {
  const body = {
    client_request_id: scanPayload.client_request_id || generateClientRequestId("scan"),
    ...scanPayload
  };
  return requestJson("/history", { method: "POST", token, body, ...opts });
}

export async function linkScanHistoryDiary(token, { scan_id = null, client_request_id = "", diary_entry_id }, opts = {}) {
  const body = { diary_entry_id };
  if (typeof scan_id === "number" && scan_id > 0) body.scan_id = scan_id;
  if (client_request_id && String(client_request_id).trim()) {
    body.client_request_id = String(client_request_id).trim();
  }
  return requestJson("/history/link-diary", { method: "POST", token, body, ...opts });
}

export async function deleteScanHistoryItem(token, scanId, opts = {}) {
  return requestJson(`/history/${scanId}`, { method: "DELETE", token, ...opts });
}

export async function fetchDashboardSummary(token, dateStr, opts = {}) {
  const qs = dateStr ? `?date=${encodeURIComponent(dateStr)}` : "";
  return requestJson(`/dashboard/summary${qs}`, { method: "GET", token, ...opts });
}

// Phase 10: Water Tracking
export async function fetchWaterEntries(token, filters = {}, opts = {}) {
  const params = new URLSearchParams();
  if (filters.date) params.set("date", filters.date);
  if (filters.start_date) params.set("start_date", filters.start_date);
  if (filters.end_date) params.set("end_date", filters.end_date);
  const qs = params.toString();
  return requestJson(`/water${qs ? `?${qs}` : ""}`, { method: "GET", token, ...opts });
}

export async function addWaterEntry(token, payload, opts = {}) {
  const body = {
    client_request_id: payload.client_request_id || generateClientRequestId("water"),
    ...payload
  };
  return requestJson("/water", { method: "POST", token, body, ...opts });
}

export async function editWaterEntry(token, entryId, updates, opts = {}) {
  return requestJson(`/water/${entryId}`, { method: "PUT", token, body: updates, ...opts });
}

export async function deleteWaterEntry(token, entryId, opts = {}) {
  return requestJson(`/water/${entryId}`, { method: "DELETE", token, ...opts });
}

// Phase 10: Weight Tracking
export async function fetchWeightEntries(token, filters = {}, opts = {}) {
  const params = new URLSearchParams();
  if (filters.start_date) params.set("start_date", filters.start_date);
  if (filters.end_date) params.set("end_date", filters.end_date);
  const qs = params.toString();
  return requestJson(`/weight${qs ? `?${qs}` : ""}`, { method: "GET", token, ...opts });
}

export async function addWeightEntry(token, payload, opts = {}) {
  const body = {
    client_request_id: payload.client_request_id || generateClientRequestId("weight"),
    ...payload
  };
  return requestJson("/weight", { method: "POST", token, body, ...opts });
}

export async function editWeightEntry(token, entryId, updates, opts = {}) {
  return requestJson(`/weight/${entryId}`, { method: "PUT", token, body: updates, ...opts });
}

export async function deleteWeightEntry(token, entryId, opts = {}) {
  return requestJson(`/weight/${entryId}`, { method: "DELETE", token, ...opts });
}

// Phase 10: Daily Calorie & Macro Goals
export async function fetchNutritionGoals(token, opts = {}) {
  return requestJson("/goals", { method: "GET", token, ...opts });
}

export async function updateNutritionGoals(token, payload, opts = {}) {
  const res = await requestJson("/goals", { method: "PUT", token, body: payload, ...opts });
  if (res.user) {
    await saveStoredSession({ access_token: token, user: res.user }, opts.storage);
  }
  return res;
}

// Phase 10: Favorite Foods
export async function fetchFavoriteFoods(token, opts = {}) {
  return requestJson("/favorites", { method: "GET", token, ...opts });
}

export async function addFavoriteFood(token, payload, opts = {}) {
  return requestJson("/favorites", { method: "POST", token, body: payload, ...opts });
}

export async function removeFavoriteFood(token, favId, opts = {}) {
  return requestJson(`/favorites/${fav_id_safe(favId)}`, { method: "DELETE", token, ...opts });
}

function fav_id_safe(id) {
  return encodeURIComponent(String(id));
}

// Phase 10: Reusable Custom Foods
export async function fetchCustomFoods(token, q = "", opts = {}) {
  const qs = q ? `?q=${encodeURIComponent(q)}` : "";
  return requestJson(`/custom-foods${qs}`, { method: "GET", token, ...opts });
}

export async function addCustomFood(token, payload, opts = {}) {
  const body = {
    client_request_id: payload.client_request_id || generateClientRequestId("cfood"),
    ...payload
  };
  return requestJson("/custom-foods", { method: "POST", token, body, ...opts });
}

export async function editCustomFood(token, foodId, updates, opts = {}) {
  return requestJson(`/custom-foods/${foodId}`, { method: "PUT", token, body: updates, ...opts });
}

export async function deleteCustomFood(token, foodId, opts = {}) {
  return requestJson(`/custom-foods/${foodId}`, { method: "DELETE", token, ...opts });
}

// Phase 10: Weekly & Monthly Nutrition Reports
export async function fetchNutritionReport(token, period = "weekly", dateStr = "", opts = {}) {
  const params = new URLSearchParams();
  params.set("period", period === "monthly" ? "monthly" : "weekly");
  if (dateStr) params.set("date", dateStr);
  return requestJson(`/reports/summary?${params.toString()}`, { method: "GET", token, ...opts });
}

// Phase 11: Privacy Info, Account Data Export & Confirmed Account Deletion
export async function fetchAccountPrivacy(opts = {}) {
  return requestJson("/account/privacy", { method: "GET", ...opts });
}

export async function exportAccountData(token, opts = {}) {
  return requestJson("/account/export", { method: "GET", token, ...opts });
}

export async function deleteAccount(token, currentPassword, confirmText, opts = {}) {
  const res = await requestJson("/account/delete", {
    method: "POST",
    token,
    body: { current_password: currentPassword, confirm_text: confirmText },
    ...opts
  });
  await clearStoredSession(opts.storage, opts.secureStore);
  return res;
}

const FOOD_IMAGE_MAP_KEY = "nutriscan.food_images.v1";

export async function loadLocalFoodImages(storage = AsyncStorage) {
  try {
    const raw = await storage.getItem(FOOD_IMAGE_MAP_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export async function saveLocalFoodImage(foodKey, imageUri, storage = AsyncStorage) {
  const key = String(foodKey || "").trim();
  if (!key) return;
  try {
    const map = await loadLocalFoodImages(storage);
    if (imageUri) {
      map[key] = String(imageUri);
    } else {
      delete map[key];
    }
    await storage.setItem(FOOD_IMAGE_MAP_KEY, JSON.stringify(map));
  } catch {
    // Non-critical optional food image persistence
  }
}
