# NutriScan Stage 2.46.1 — Login Failure Root Cause Analysis

- **Generated at:** `2026-12-07T16:50:00+05:30`
- **Target App:** `J:\Nutriscan\NutriScanApp` (`com.nutriscan.app`, Expo SDK `58.0.0`, `preview-lan`)
- **Backend Architecture:** FastAPI + SQLite (`J:\Nutriscan\ai_model\api.py`, `auth_and_tracker_routes.py`, `user_db.py`)

---

## 1. Is Login Intended to Work Offline or With a Backend?
Login requires the FastAPI backend (`POST /auth/login` and `POST /auth/register`). Passwords are salted and hashed with `hashlib.scrypt` (`SCRYPT_N=16384`, `r=8`, `p=1`) on the server in `J:\Nutriscan\ai_model\user_db.py`, and authenticated sessions use 30-day SHA-256 hashed Bearer tokens stored in hardware-backed `expo-secure-store` on the client. Offline-only login is intentionally not implemented so password verification stays server-authoritative.

---

## 2. Exact Root Causes of Login Failure Identified

1. **Android 9+ Cleartext HTTP Blocked by Default in Release APK (`app.json` + `eas.json`):**
   - The Stage 2.46 `preview-lan` demo APK sets `EXPO_PUBLIC_API_URL = "http://10.72.22.198:8000"` (`http://`, unencrypted LAN IP). Note `foodApi.js` rejects `localhost`/`127.0.0.1` via `resolveApiBaseUrl` and falls back to `http://10.72.22.198:8000`, which matches the Windows host IPv4 address (`10.72.22.198` verified via `ipconfig`).
   - However, `app.json` did **not** set `android:usesCleartextTraffic="true"`. On Android API 28–36 (SDK `58` targets API `36`), release APK builds enforce Android's default Network Security Policy blocking all cleartext `http://` traffic (`ERR_CLEARTEXT_NOT_PERMITTED`), causing `fetch("http://10.72.22.198:8000/auth/login")` to fail immediately in native OkHttp with `TypeError: Network request failed`.
2. **Backend API Not Running on Port `8000` (`10.72.22.198:8000`):**
   - `netstat -ano | findstr ":8000"` and `Get-Process` showed zero Python/uvicorn processes listening on port `8000` on this host.
3. **Zero User Accounts Registered in `nutriscan_users_v1.db`:**
   - Direct SQLite inspection of `J:\Nutriscan\ai_model\user_data\nutriscan_users_v1.db` confirmed all tables exist (`users`, `auth_sessions`, etc.), with **`user_count = 0`** and **`active_or_total_sessions = 0`**. Any `Sign In` attempt before registering a new account via the `Register` tab returns `HTTP 401 Invalid email or password.`
4. **Opaque Network Error Surfacing in `userApi.js` & `AuthScreen.js`:**
   - `requestJson()` surfaced raw `"Network request failed"` instead of naming the configured server URL (`http://10.72.22.198:8000`) and actionable recovery steps, and `AuthScreen.js` did not display live `/health` server reachability status or guard concurrent submit taps (`submitLockRef`).

---

## 3. Verification Status
- Backend auth & tracker endpoints (`POST /auth/register`, `POST /auth/login`, `GET /auth/me`, error status codes) passed `3 / 3` tests in `test_phase4_backend_api.py`.
- Client auth fixes (`validateAuthForm`, `ApiError` codes, `checkBackendHealth`, `withCleartextLanHttp` plugin, post-login navigation guard) passed `7 / 7` automated Login tests in `tests\stage2_46_1_bugfix.test.mjs`.
- Note: The already-built Stage 2.46 APK (`e6c7ce63-91e1-4a75-b012-4344caf65cbf`) **does not contain `usesCleartextTraffic="true"`** in `AndroidManifest.xml`, so a new demo APK build plus starting the FastAPI backend on `0.0.0.0:8000` (or HTTPS backend URL) is required for real-device login over HTTP LAN.
