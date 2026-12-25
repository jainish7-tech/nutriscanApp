# NutriScan — Backend Connectivity Investigation & Offline Mode Fix Report

**Date:** `2026-12-10`  
**Verified Running Backend URL:** `http://10.199.171.198:8000` (confirmed via `ipconfig` Wireless LAN Wi-Fi IPv4 `10.199.171.198` and live `GET /health` + `GET /indian-foods/search?q=dal&limit=3` probes)  
**Pre-Edit Timestamped Backup:** `J:\Nutriscan\backups\stage2_55_backend_connectivity_pre_edit_20261210` (`App.js`, `AuthScreen.js`, `eas.json`, `foodApi.js`, `indianFoodService.js`, `phase12.test.mjs`, `stage2_46_1_bugfix.test.mjs`, `userApi.js`).

---

## 1. Inspected Backend URL Configuration Across All Services

All Android app backend requests resolve through `AI_API_BASE_URL` in [foodApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodApi.js):

| Feature / Module | Source File | Endpoint(s) | Timeout | Base URL Resolution |
| :--- | :--- | :--- | :--- | :--- |
| **Food Search & Indian Food DB** | [indianFoodService.js](file:///J:/Nutriscan/NutriScanApp/src/services/indianFoodService.js) | `GET /indian-foods/search?...` | `3500 ms` | `AI_API_BASE_URL` (imported from `foodApi.js`) |
| **NOVA Classification** | [foodApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodApi.js) | `POST /predict` | `8000 ms` | `AI_API_BASE_URL` (`resolveApiBaseUrl(EXPO_PUBLIC_API_URL, DEFAULT_LAN_API_URL)`) |
| **Login & Authentication** | [userApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/userApi.js) | `POST /auth/login`, `/auth/register`, `/auth/logout`, `/auth/me`, `/auth/change-password` | `9000 ms` | `AI_API_BASE_URL` (imported from `foodApi.js`) |
| **Nutrition Tracking & Sync** | [userApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/userApi.js) | `/diary`, `/water`, `/weight`, `/favorites`, `/custom-foods`, `/scans`, `/dashboard`, `/reports`, `/profile` | `9000 ms` | `AI_API_BASE_URL` (imported from `foodApi.js`) |
| **Health Check** | [userApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/userApi.js) & [AuthScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/AuthScreen.js) | `GET /health` | `3000 ms` | `AI_API_BASE_URL` |

### Cleartext HTTP, Loopback & Environment Inspection
- **Loopback (`localhost` / `127.0.0.1`) Guard:** `resolveApiBaseUrl` in `foodApi.js` intentionally rejects `http://localhost:*`, `http://127.0.0.1:*`, and `http://0.0.0.0:*` and falls back to `DEFAULT_LAN_API_URL`.
- **`.env` Files:** Checked `J:\Nutriscan\NutriScanApp` (`Get-ChildItem -Filter ".env*"`) — no `.env` file overrides `EXPO_PUBLIC_API_URL`.
- **Android Cleartext HTTP Config:** Verified [withCleartextLanHttp.js](file:///J:/Nutriscan/NutriScanApp/plugins/withCleartextLanHttp.js) is registered in [app.json](file:///J:/Nutriscan/NutriScanApp/app.json) and injects `android:usesCleartextTraffic="true"` cleanly into `<application>`. No native manifest change or APK rebuild is required for Metro Dev Client (`com.nutriscan.app.dev`).
- **Live FastAPI Backend Probes (`http://10.199.171.198:8000`):**
  - `GET http://10.199.171.198:8000/health` returned `200 OK`: `{"status": "healthy", "model_loaded": true, "indian_food_db_loaded": true, "indian_food_records": 8768, "user_db_ready": true, "https_enforced": false}`.
  - `GET http://10.199.171.198:8000/indian-foods/search?q=dal&limit=3` returned `200 OK` with `total: 108` and 3 normalized records (`INDB_OSR145`, `INDB_ASC101`, `INDB_ASC110`).

---

## 2. Verified Root Cause

1. **Outdated Hardcoded LAN IP (`10.72.22.198:8000` instead of `10.199.171.198:8000`):**
   - `DEFAULT_LAN_API_URL` in [foodApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodApi.js) and `EXPO_PUBLIC_API_URL` in [eas.json](file:///J:/Nutriscan/NutriScanApp/eas.json) (`development` and `preview-lan` profiles) were still set to `http://10.72.22.198:8000` (the PC's previous network IP), whereas the active PC Wi-Fi IPv4 address and verified FastAPI server are `http://10.199.171.198:8000`.
   - Because `EXPO_PUBLIC_API_URL` was unset in the local Metro environment, `AI_API_BASE_URL` resolved to `http://10.72.22.198:8000`.
   - When Food Search (`searchIndianFoods`) called `http://10.72.22.198:8000/indian-foods/search?...` (`3500 ms` timeout), the request timed out / failed to connect to the old IP, causing `indianFoodService.js` to catch the error and return `source: "offline"` (triggering the yellow Offline Mode banner in `App.js`).

2. **Secondary Diagnostic & Health-Check Gaps:**
   - `App.js` stored the failure reason in `indianFallbackNote`, checked `indianFallbackNote !== ""`, and rendered `"Offline mode: ... (server unreachable)."` without displaying the configured API URL or failure reason on screen.
   - `checkBackendHealth` in `userApi.js` treated `Boolean(res)` (even an empty `{}` object) as `reachable: true`, and malformed non-search JSON with `200 OK` in `indianFoodService.js` could return `results: []` labeled `source: "server"`.

---

## 3. Changes Made

| File | Summary of Changes |
| :--- | :--- |
| [foodApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodApi.js) | Updated `DEFAULT_LAN_API_URL` to `"http://10.199.171.198:8000"`. Added non-sensitive network diagnostic helpers (`recordNetworkDiagnostic`, `getNetworkDiagnostics`, `clearNetworkDiagnosticsForTests`, `getBackendConnectionDiagnostics`) filtering out `token`, `auth`, `password`, `secret`, `email`, and `body` keys; added `NOVA_PREDICT_OK` / `NOVA_PREDICT_ERROR` logging for `/predict`. |
| [eas.json](file:///J:/Nutriscan/NutriScanApp/eas.json) | Updated `build.development.env.EXPO_PUBLIC_API_URL` and `build["preview-lan"].env.EXPO_PUBLIC_API_URL` to `"http://10.199.171.198:8000"` (kept `preview` and `production` HTTPS placeholders untouched). |
| [indianFoodService.js](file:///J:/Nutriscan/NutriScanApp/src/services/indianFoodService.js) | Added strict `Array.isArray(payload.results)` validation, returned `serverBaseUrl: baseUrl`, and recorded non-sensitive `INDIAN_SEARCH_OK` / `INDIAN_SEARCH_OFFLINE` diagnostics. |
| [userApi.js](file:///J:/Nutriscan/NutriScanApp/src/services/userApi.js) | Recorded non-sensitive endpoint/status diagnostics (`API_TIMEOUT`, `API_NETWORK_ERROR`, `API_HTTP_ERROR`, `HEALTH_CHECK`, `HEALTH_CHECK_ERROR`) without tokens/credentials, and hardened `checkBackendHealth` (`status === "healthy" \| "ok"` or backend readiness flags). |
| [App.js](file:///J:/Nutriscan/NutriScanApp/App.js) | Imported `getBackendConnectionDiagnostics` and surfaced `{getBackendConnectionDiagnostics().configuredBaseUrl}` + `{indianFallbackNote}` inside the existing Food Search offline banner when unreachable. |
| [phase12.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/phase12.test.mjs), [stage2_46_1_bugfix.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_46_1_bugfix.test.mjs), [stage2_55_backend_connectivity.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_55_backend_connectivity.test.mjs) | Updated outdated `10.72.22.198` fallback test expectation to `DEFAULT_LAN_API_URL`, ensured production EAS config excludes `10.199.*` as well as `10.72.*`, and added 3 connectivity, health-check, and credential-redaction tests. |

---

## 4. Verification Results (All Run After Final Edit)

- **Syntax Checks (`node --check` on `foodApi.js`, `indianFoodService.js`, `userApi.js`):** **PASS** (exit `0`).
- **Focused Connectivity & Integration Tests (`stage2_55_backend_connectivity.test.mjs`, `phase12.test.mjs`, `phase13.test.mjs`, `stage2_46_1_bugfix.test.mjs`, `stage2_49_10_complete_nutrition_integration.test.mjs`):** **21 / 21 PASS** (`0` fail, `0` skipped, `4445.4276 ms`).
- **Complete Automated Test Suite (`node --test tests\*.test.mjs`):** **182 / 182 PASS** (`0` fail, `0` cancelled, `0` skipped, `23154.8071 ms`).
- **Android Metro Bundle Export (`node node_modules\expo\bin\cli export --platform android --dev --clear`):** **PASS** (exit `0`, **843 modules** bundled in `12482 ms`, `_expo/static/js/android/index-d41d8cd98f00b204e9800998ecf8427e.js` `9.8 MB`).
- **APK Rebuild Needed?** **No** for Metro Dev Client (`com.nutriscan.app.dev`) reloading JS on your device; standalone `preview-lan` APKs built earlier with `10.72.22.198:8000` baked into EAS `env` would only pick up `eas.json` if rebuilt later.
- **Physical Android Device Status:** Pending physical device retest (cannot be claimed from automated tests alone).

---

## 5. Physical Android Retest Instructions

1. Confirm FastAPI is running on the PC (`http://10.199.171.198:8000/health` accessible in Android Chrome) and phone + PC remain on the same Wi-Fi/hotspot (`10.199.171.x`).
2. Reload the Metro bundle (`r` in the Metro terminal or reopen `NutriScan Dev` on your phone).
3. Open **Search Food** from Home and search e.g. `dal` or `paneer`:
   - Confirm the yellow **Offline mode** banner disappears and **Retry Server** is absent when connected, and Metro console logs `[NutriScan Network] {"phase":"INDIAN_SEARCH_OK","baseUrl":"http://10.199.171.198:8000",...}`.
4. Open **Profile → Sign In / Register**:
   - Confirm the status pill displays **Server Online** (from `GET http://10.199.171.198:8000/health`), and test login/sync.
5. Scan a packaged barcode with ingredients (or trigger retry AI prediction) to verify **NOVA classification** (`POST /predict`) returns a NOVA group without network errors.
6. Temporarily stop `api.py` (or disable phone Wi-Fi) and retry **Search Food** to verify offline-first fallback to the `8,773` local food records still works cleanly while displaying `http://10.199.171.198:8000 unreachable`.
