# Stage 2.46.3 — Automated Tests, Expo Doctor, Bundle & Native Config Checks

- **Timestamp:** `2026-12-07T17:41:30+05:30`

## 1. Automated Test Suites

| Suite | Command | Result |
| --- | --- | --- |
| React Native / App Tests | `node --test tests\*.test.mjs` | **`45 / 45` PASS** (`0` fail, `0` skip, `20848.3276ms`) |
| Backend API Tests | `J:\Nutriscan\ai_model\venv\Scripts\python.exe -m unittest test_phase4_backend_api.py` | **`Ran 3 tests in 3.241s` (`OK`)** |
| Stage 2.44 ONNX & Protected Asset Tests | `J:\Nutriscan\ai_model\food_vision_env\Scripts\python.exe J:\Nutriscan\ai_model\validate_stage2_44.py` | **`Ran 3 tests in 27.935s` (`OK`)** |

## 2. Expo Doctor (`npx.cmd --yes expo-doctor --verbose`)

- **Passed:** `19 / 20` checks (`expo-doctor v1.21.9`).
- **Remaining Non-Blocking Check:** `Field: splash - Additional property "splash" is not allowed.` on `app.json` (`expo-splash-screen` is not installed and was intentionally not added to avoid installing unrequested dependencies; EAS prebuild and Gradle completed cleanly).

## 3. Android Metro Bundle Validation (`expo export --platform android`)

Exported cleanly into a temporary output directory (`%TEMP%\nutriscan_bundle_46_3`, deleted after validation) with `APP_VARIANT=development`, `EAS_BUILD_PROFILE=development`:
- Exit code: `0`
- JS bundle: `_expo/static/js/android/index-de0d54faffd27bd31c50b4e0dedf076b.hbc` (`2.3MB`, `700` modules, `12495ms`)
- Exported assets:
  - `assets/icon.png` (`34KB`)
  - `assets/models/food_recognition_v2_mobilenetv3/food_recognition_v2_mobilenetv3.onnx` (`17MB`)
- `metro.config.js` includes `"onnx"` in `config.resolver.assetExts`.

## 4. Native Configuration & Preview Preservation Checks

- **`npx.cmd --yes expo config --type introspect` (`APP_VARIANT=development`):**
  - Resolved `name: 'NutriScan Dev'`, `android.package: 'com.nutriscan.app.dev'`, `sdkVersion: '58.0.0'`.
  - Confirmed autolinked modules include `expo-dev-client`, `expo-dev-launcher`, `expo-dev-menu`, `onnxruntime-react-native`, `expo-camera`, `expo-image-picker`, `expo-image-manipulator`, `expo-file-system`, `expo-secure-store`, `expo-asset`.
  - Verified `strings` mod includes `app_name: 'NutriScan Dev'` and all 6 config plugins resolved without errors.
- **`npx.cmd --yes eas-cli config --platform android --profile development`:**
  - `name: "NutriScan Dev"`, `android.package: "com.nutriscan.app.dev"`, `developmentClient: true`, `buildType: "apk"`, `APP_VARIANT: "development"`, `EXPO_PUBLIC_API_URL: "http://10.72.22.198:8000"`.
- **`npx.cmd --yes eas-cli config --platform android --profile preview-lan` & `build:view e6c7ce63...`:**
  - `preview-lan` remains `name: "NutriScan"`, `android.package: "com.nutriscan.app"`, `buildType: "apk"`.
  - Existing preview APK build `e6c7ce63-91e1-4a75-b012-4344caf65cbf` remains intact (`FINISHED`, `appIdentifier: "com.nutriscan.app"`).
