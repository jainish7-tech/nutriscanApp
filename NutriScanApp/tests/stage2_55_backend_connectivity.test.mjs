import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  AI_API_BASE_URL,
  DEFAULT_LAN_API_URL,
  clearNetworkDiagnosticsForTests,
  getBackendConnectionDiagnostics,
  getNetworkDiagnostics,
  predictNovaFromIngredients,
  resolveApiBaseUrl
} from "../src/services/foodApi.js";
import { searchIndianFoods } from "../src/services/indianFoodService.js";
import { checkBackendHealth, loginUser } from "../src/services/userApi.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const VERIFIED_URL = "http://10.199.171.198:8000";

test("Backend Connectivity (1): verified LAN URL 10.199.171.198:8000 is configured across foodApi & eas.json", () => {
  assert.equal(DEFAULT_LAN_API_URL, VERIFIED_URL);
  assert.equal(resolveApiBaseUrl(""), VERIFIED_URL);
  assert.equal(resolveApiBaseUrl("http://localhost:8000"), VERIFIED_URL);
  assert.equal(resolveApiBaseUrl("http://127.0.0.1:8000"), VERIFIED_URL);
  if (!process.env.EXPO_PUBLIC_API_URL) {
    assert.equal(AI_API_BASE_URL, VERIFIED_URL);
  }

  const easCfg = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "eas.json"), "utf8"));
  assert.equal(easCfg.build.development.env.EXPO_PUBLIC_API_URL, VERIFIED_URL);
  assert.equal(easCfg.build["preview-lan"].env.EXPO_PUBLIC_API_URL, VERIFIED_URL);
  assert.ok(easCfg.build.production.env.EXPO_PUBLIC_API_URL.startsWith("https://"));
});

test("Backend Connectivity (2): Food Search returns online server results when reachable and degrades cleanly when unreachable", async () => {
  clearNetworkDiagnosticsForTests();
  let seenUrl = "";
  const okFetch = async (url) => {
    seenUrl = url;
    return {
      ok: true,
      status: 200,
      async json() {
        return {
          total: 1,
          results: [
            {
              record_id: "INDB_TEST_DAL",
              dataset_source: "Anuvaad INDB 2024.11",
              food_name: "Dal Tadka",
              record_type: "recipe",
              nutrition_basis: "per_100g",
              energy_kcal: 120,
              protein_g: 6.2,
              carbohydrates_g: 14.5,
              fat_g: 3.8,
              fiber_g: 2.9,
              nutrition_verification_status: "verified"
            }
          ]
        };
      }
    };
  };

  const onlineRes = await searchIndianFoods({ q: "dal", limit: 10 }, okFetch, DEFAULT_LAN_API_URL);
  assert.ok(seenUrl.startsWith(`${VERIFIED_URL}/indian-foods/search?`));
  assert.equal(onlineRes.source, "server");
  assert.equal(onlineRes.serverBaseUrl, VERIFIED_URL);
  assert.equal(onlineRes.fallbackReason, "");
  assert.ok(onlineRes.results.length >= 1);

  const invalidPayloadFetch = async () => ({
    ok: true,
    status: 200,
    async json() {
      return { message: "not_search_payload" };
    }
  });
  const invalidFallback = await searchIndianFoods({ q: "dal", limit: 5 }, invalidPayloadFetch, DEFAULT_LAN_API_URL);
  assert.equal(invalidFallback.source, "offline");
  assert.equal(invalidFallback.serverBaseUrl, VERIFIED_URL);
  assert.match(invalidFallback.fallbackReason, /Invalid Indian food search payload/i);

  const diags = getNetworkDiagnostics();
  assert.ok(diags.some((d) => d.phase === "INDIAN_SEARCH_OK" && d.baseUrl === VERIFIED_URL));
  assert.ok(diags.some((d) => d.phase === "INDIAN_SEARCH_OFFLINE" && d.baseUrl === VERIFIED_URL));
});

test("Backend Connectivity (3): checkBackendHealth validates /health response and never logs sensitive credentials", async () => {
  clearNetworkDiagnosticsForTests();

  const healthyFetch = async (url) => {
    assert.equal(url, `${VERIFIED_URL}/health`);
    return {
      ok: true,
      status: 200,
      async text() {
        return JSON.stringify({
          status: "healthy",
          model_loaded: true,
          indian_food_db_loaded: true,
          indian_food_records: 8768,
          user_db_ready: true
        });
      }
    };
  };

  const healthy = await checkBackendHealth({ fetchImpl: healthyFetch, baseUrl: DEFAULT_LAN_API_URL });
  assert.equal(healthy.reachable, true);
  assert.equal(healthy.baseUrl, VERIFIED_URL);
  assert.equal(healthy.details.indian_food_records, 8768);
  assert.equal(healthy.error, "");

  const emptyBodyFetch = async () => ({ ok: true, status: 200, async text() { return "{}"; } });
  const emptyHealth = await checkBackendHealth({ fetchImpl: emptyBodyFetch, baseUrl: DEFAULT_LAN_API_URL });
  assert.equal(emptyHealth.reachable, false);
  assert.match(emptyHealth.error, /Unexpected health response/i);

  // Verify auth & NOVA failures never leak tokens or passwords into diagnostics
  const netErrFetch = async () => {
    throw new TypeError("Network request failed");
  };
  await assert.rejects(
    () =>
      loginUser(
        { email: "secret_user@example.com", password: "SuperSecretPassword123!" },
        { fetchImpl: netErrFetch, baseUrl: DEFAULT_LAN_API_URL }
      ),
    (err) => err.code === "NETWORK_ERROR" && err.message.includes(VERIFIED_URL)
  );
  const novaRes = await predictNovaFromIngredients("sugar, palm oil", netErrFetch, DEFAULT_LAN_API_URL);
  assert.equal(novaRes.ok, false);

  const diagText = JSON.stringify(getNetworkDiagnostics());
  assert.equal(diagText.includes("SuperSecretPassword123!"), false);
  assert.equal(diagText.includes("secret_user@example.com"), false);
  assert.equal(/bearer\s+/i.test(diagText), false);

  const cfgDiag = getBackendConnectionDiagnostics();
  assert.equal(cfgDiag.defaultLanUrl, VERIFIED_URL);
});
