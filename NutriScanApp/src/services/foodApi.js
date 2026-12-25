import { createUnknownProduct } from "../utils/productHelpers.js";

export const OFF_BASE_URL = "https://world.openfoodfacts.org/api/v3/product";
export const DEFAULT_LAN_API_URL = "http://10.199.171.198:8000";

const LOCALHOST_RE = /^https?:\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d+)?(\/|$)/i;
const MAX_NETWORK_DIAGNOSTICS = 60;
let networkDiagnostics = [];

function isNodeTestRuntime() {
  return (
    typeof process !== "undefined" &&
    Boolean(
      process.env?.NODE_TEST_CONTEXT ||
        (Array.isArray(process.execArgv) && process.execArgv.some((a) => a.includes("--test")))
    )
  );
}

/**
 * Resolves the Android-reachable backend base URL.
 * Preserves EXPO_PUBLIC_API_URL while rejecting loopback addresses (localhost / 127.0.0.1)
 * that cannot resolve to the host machine from a physical Android device.
 */
export function resolveApiBaseUrl(rawEnvUrl, fallbackUrl = DEFAULT_LAN_API_URL) {
  const cleaned = typeof rawEnvUrl === "string" ? rawEnvUrl.trim().replace(/\/+$/, "") : "";
  if (cleaned && /^https?:\/\/.+/i.test(cleaned) && !LOCALHOST_RE.test(cleaned)) {
    return cleaned;
  }
  return fallbackUrl;
}

const ENV_API_URL =
  typeof process !== "undefined" && process.env ? process.env.EXPO_PUBLIC_API_URL : "";
export const AI_API_BASE_URL = resolveApiBaseUrl(ENV_API_URL, DEFAULT_LAN_API_URL);

/**
 * Records non-sensitive network diagnostics (URL/endpoint, status, timing, error code).
 * Never logs or retains tokens, Authorization headers, passwords, or user profile payloads.
 */
export function recordNetworkDiagnostic(phase, details = {}, runtime = {}) {
  const cleanDetails = {};
  for (const [k, v] of Object.entries(details || {})) {
    if (/token|auth|password|secret|email|body/i.test(k)) continue;
    cleanDetails[k] = v;
  }
  const entry = {
    ts: new Date().toISOString(),
    phase: String(phase || "NETWORK"),
    ...cleanDetails
  };
  networkDiagnostics.push(entry);
  if (networkDiagnostics.length > MAX_NETWORK_DIAGNOSTICS) {
    networkDiagnostics.shift();
  }
  if (!runtime.quietDiagnostics && !isNodeTestRuntime() && typeof console?.info === "function") {
    console.info("[NutriScan Network]", JSON.stringify(entry));
  }
  return entry;
}

export function getNetworkDiagnostics() {
  return networkDiagnostics.map((e) => ({ ...e }));
}

export function clearNetworkDiagnosticsForTests() {
  networkDiagnostics = [];
}

export function getBackendConnectionDiagnostics() {
  const rawEnv = typeof ENV_API_URL === "string" ? ENV_API_URL.trim() : "";
  return {
    configuredBaseUrl: AI_API_BASE_URL,
    defaultLanUrl: DEFAULT_LAN_API_URL,
    envUrlConfigured: Boolean(rawEnv),
    envUrlRejectedLoopback: Boolean(rawEnv && LOCALHOST_RE.test(rawEnv))
  };
}

const OFF_FIELDS = [
  "code",
  "product_name",
  "brands",
  "quantity",
  "serving_size",
  "nutrition_data_per",
  "ingredients_text",
  "nutriments",
  "nova_group",
  "image_url",
  "image_front_url",
  "image_front_small_url",
  "selected_images"
].join(",");

const OFF_TIMEOUT_MS = 12000;
const AI_TIMEOUT_MS = 8000;

/**
 * Fetch wrapper with AbortController timeout and friendly timeout error message.
 */
export async function fetchWithTimeout(url, options = {}, timeoutMs = OFF_TIMEOUT_MS, fetchImpl = fetch) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    return await fetchImpl(url, {
      ...options,
      signal: controller.signal
    });
  } catch (error) {
    if (error && error.name === "AbortError") {
      throw new Error("Request timed out. Please check your connection and try again.");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Looks up a barcode from Open Food Facts API v3.
 * Distinguishes between "not_found" (404 / failure) and transient network/API errors.
 */
export async function fetchProductByBarcode(rawBarcode, fetchImpl = fetch) {
  const barcode = String(rawBarcode || "").trim();
  if (!barcode) {
    throw new Error("Invalid barcode scanned. Please try scanning again.");
  }

  const url = `${OFF_BASE_URL}/${encodeURIComponent(barcode)}?fields=${OFF_FIELDS}`;
  const response = await fetchWithTimeout(
    url,
    {
      method: "GET",
      headers: {
        Accept: "application/json"
      }
    },
    OFF_TIMEOUT_MS,
    fetchImpl
  );

  const responseText = await response.text();
  let result = null;

  if (responseText) {
    try {
      result = JSON.parse(responseText);
    } catch {
      if (!response.ok) {
        throw new Error(`Open Food Facts error (HTTP ${response.status}).`);
      }
      throw new Error("Invalid response received from Open Food Facts.");
    }
  }

  if (
    response.status === 404 ||
    (result && result.status === "failure" && !result.product)
  ) {
    return {
      status: "not_found",
      barcode,
      product: createUnknownProduct(barcode)
    };
  }

  if (response.status === 429) {
    throw new Error("Too many requests to Open Food Facts. Please wait a moment and retry.");
  }

  if (!response.ok) {
    throw new Error(`Open Food Facts API error (HTTP ${response.status}).`);
  }

  if (!result || !result.product) {
    return {
      status: "not_found",
      barcode,
      product: createUnknownProduct(barcode)
    };
  }

  return {
    status: "found",
    barcode,
    product: result.product
  };
}

/**
 * Calls the NutriScan Python NOVA classification API for an ingredients string.
 * Never throws; returns structured status so UI can show clear error + retry.
 */
export async function predictNovaFromIngredients(ingredientsText, fetchImpl = fetch, baseUrl = AI_API_BASE_URL) {
  const ingredients = typeof ingredientsText === "string" ? ingredientsText.trim() : "";
  if (!ingredients) {
    return {
      ok: false,
      novaGroup: null,
      error: "Ingredients are not available for AI prediction.",
      canRetry: false
    };
  }

  const t0 = Date.now();
  try {
    const response = await fetchWithTimeout(
      `${baseUrl}/predict`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json"
        },
        body: JSON.stringify({ ingredients })
      },
      AI_TIMEOUT_MS,
      fetchImpl
    );

    const responseText = await response.text();
    let parsed = null;
    try {
      parsed = responseText ? JSON.parse(responseText) : null;
    } catch {
      parsed = null;
    }

    if (!response.ok) {
      const detail = parsed?.detail || responseText || `HTTP ${response.status}`;
      recordNetworkDiagnostic("NOVA_PREDICT_ERROR", {
        baseUrl,
        endpoint: "/predict",
        status: response.status,
        durationMs: Math.max(0, Date.now() - t0)
      });
      return {
        ok: false,
        novaGroup: null,
        error: `AI API error: ${detail}`,
        canRetry: true
      };
    }

    const novaGroup = parsed?.nova_group;
    if (typeof novaGroup !== "number" || !Number.isInteger(novaGroup) || novaGroup < 1 || novaGroup > 4) {
      return {
        ok: false,
        novaGroup: null,
        error: "AI API returned an invalid NOVA prediction.",
        canRetry: true
      };
    }

    recordNetworkDiagnostic("NOVA_PREDICT_OK", {
      baseUrl,
      endpoint: "/predict",
      status: response.status,
      durationMs: Math.max(0, Date.now() - t0)
    });
    return {
      ok: true,
      novaGroup,
      error: "",
      canRetry: false
    };
  } catch (error) {
    recordNetworkDiagnostic("NOVA_PREDICT_ERROR", {
      baseUrl,
      endpoint: "/predict",
      error: String(error?.message || "Network error"),
      durationMs: Math.max(0, Date.now() - t0)
    });
    return {
      ok: false,
      novaGroup: null,
      error: error?.message || "Unable to reach NutriScan AI service.",
      canRetry: true
    };
  }
}
