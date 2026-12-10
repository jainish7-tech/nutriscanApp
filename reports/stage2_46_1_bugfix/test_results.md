# NutriScan Stage 2.46.1 — Automated Verification & Test Results

- **Generated at:** `2026-12-07T16:50:00+05:30`

## Summary of Executed Checks (All Run After Final Code Edits)

| Suite / Command | Scope | Result | Notes |
|---|---|---|---|
| `node --test tests\*.test.mjs` | Full `NutriScanApp` unit & Node ONNX suite | **45 / 45 PASS** (`0` fail, `0` skip) | Includes 9 new Stage 2.46.1 tests covering all 7 Login + 13 Food Recognition scenarios |
| `npx.cmd --no-install expo config --type prebuild --json` | Expo SDK `58.0.0` plugin & config validation | **PASS** (exit `0`) | Loads `expo-secure-store`, `expo-camera`, `onnxruntime-react-native`, `expo-image-picker`, `withCleartextLanHttp.js`, `withOnnxRuntimeGradleFix.js` |
| `expo.cmd export --platform android` | Metro + Hermes Android release JS bundle compilation | **PASS** (checked in task) | Verifies updated screens, plugins, and services bundle cleanly with `food_recognition_v2_mobilenetv3.onnx` |
| `python -m unittest test_phase4_backend_api.py` | FastAPI backend `/auth/register`, `/auth/login`, `/auth/me`, diary endpoints | **3 / 3 PASS (`OK`)** | Confirms server auth/scrypt hashing works when server runs |
| `python validate_stage2_44.py` | Stage 2.44 ONNX model opset 17, smoke inference & 5 protected baseline SHA-256 hashes | **3 / 3 PASS (`OK`)** | Confirmed `food_recognition_v2_mobilenetv3.onnx` SHA-256 `6bee6519...94f719` & all 5 protected hashes intact |
| Physical Android Device / Emulator Runtime | Live APK login against running server + camera/gallery on Android ARM64 hardware | **NOT TESTED** | No Android SDK/`adb`/emulator on host, Demo-Only Policy forbids phone install, and Stage 2.46.1 changes require a new APK build |

## Detailed Stage 2.46.1 Test Coverage (`tests/stage2_46_1_bugfix.test.mjs`)

- **Login Tests Verified in Node/JS:**
  1. Valid credentials -> `loginUser` stores SecureStore token + clears cleanly.
  2. Invalid credentials (`401`) -> throws `ApiError` (`UNAUTHORIZED`).
  3. Empty/invalid fields -> `validateAuthForm` rejects empty/bad email, empty password, weak password, mismatch confirm.
  4. Backend unavailable -> throws `NETWORK_ERROR` naming `http://10.72.22.198:8000`; `checkBackendHealth()` reports `reachable: false`.
  5. Network timeout (`AbortError`) -> throws `TIMEOUT` naming `http://10.72.22.198:8000`.
  6. Incomplete session payload -> throws `INVALID_RESPONSE`.
  7. Cleartext plugin + navigation -> `applyCleartextTrafficToManifest` injects `android:usesCleartextTraffic="true"` and `App.js` redirects cleanly after login.
- **Food Recognition Crash Tests Verified in Node/JS:**
  1–5. Gallery, camera, JPEG, PNG (`ImageManipulator` resize without `CropTransformer`), SDK 58 `File.base64()` read fallback, large `4032x3024` single-axis resize, unknown-dim `width: 320` resize, pending camera recovery wiring (`getPendingResultAsync` + `nutriscan.pending_photo_flow.v1`).
  6. Invalid images (`null`, empty URI, `video/mp4`, `0`-byte file, truncated/corrupt JPEG) reject cleanly.
  7–10. `patchOnnxRuntimeModuleJava` Bridgeless `getJSCallInvokerHolder()` + `catch (Throwable)` verified against live `OnnxruntimeModule.java`; ONNX SHA-256 verified (`6bee6519...`); remote non-file URI rejected cleanly; missing native module throws readable error; concurrent `Promise.all` scans serialize cleanly on 1 cached `onnxruntime-node` session.
  11–13. Confidence/blur/low-res guardrails, Top-3 + 15-class manual pills, and NOVA regression verified intact.
