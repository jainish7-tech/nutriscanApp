# NutriScan Stage 2.46.2 — Expo Config, Metro & Test Validation Report

- **Timestamp:** `2026-12-07T17:18:52+05:30`
- **Project:** `J:\Nutriscan\NutriScanApp`

## 1. Profile Config Resolution (`eas-cli config`)

Verified resolved Android Expo configs with `npx.cmd --yes eas-cli config --platform android --profile <profile>`:

| Field | `development` Profile | `preview-lan` Profile |
| --- | --- | --- |
| `name` | `"NutriScan Dev"` | `"NutriScan"` |
| `android.package` | `"com.nutriscan.app.dev"` | `"com.nutriscan.app"` |
| `developmentClient` | `true` | N/A |
| `buildType` | `"apk"` | `"apk"` |
| `APP_VARIANT` | `"development"` | unset |
| `EXPO_PUBLIC_API_URL` | `"http://10.72.22.198:8000"` | `http://10.72.22.198:8000` (unchanged) |

All 6 registered config plugins from `app.json` remained intact:
1. `expo-secure-store`
2. `expo-camera`
3. `onnxruntime-react-native`
4. `expo-image-picker`
5. `./plugins/withCleartextLanHttp.js`
6. `./plugins/withOnnxRuntimeGradleFix.js`

## 2. `expo-doctor` Check (`npx.cmd --yes expo-doctor --verbose`)

- **Result:** **`19 / 20` checks passed**.
- **Single Non-Blocking Warning/Failure:** `Field: splash - Additional property "splash" is not allowed.` on `app.json`.
  - **Investigation:** `expo-splash-screen` is not installed (`Test-Path node_modules/expo-splash-screen` -> `False`). Because Stage 2.46.2 explicitly forbids adding/upgrading unrelated dependencies unless required, `expo-splash-screen` was not added and `app.json` was left untouched.
  - **Impact:** Non-blocking. EAS prebuild completed cleanly (`[PREBUILD] ✔ Finished prebuild`) and the Android Gradle build succeeded (`BUILD SUCCESSFUL in 10m 40s`).

## 3. Metro Production-Style Export Test (`expo.cmd export --platform android`)

- **Exit Code:** `0`
- **Output Summary:** `Android Bundled 11993ms index.js (700 modules)`, generated Hermes bytecode bundle (`.hbc`, `2.3MB`) and exported ONNX asset (`food_recognition_v2_mobilenetv3.onnx`, `17MB`).

## 4. Automated Test Suites

- **React Native / App Tests (`node --test tests\*.test.mjs`):** **`45 / 45` PASS** (`0` fail, `0` skipped, duration `18065.941ms`).
- **Backend API Tests (`test_phase4_backend_api.py`):** **`Ran 3 tests in 2.968s` — `OK`**.
- **Stage 2.44 ONNX Export & Protected Hashes (`validate_stage2_44.py`):** **`Ran 3 tests in 26.021s` — `OK`**.
