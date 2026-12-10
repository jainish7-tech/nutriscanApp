# NutriScan Stage 2.46.3 — Regression Test & Validation Results

- **Timestamp:** `2026-12-07T18:50:15+05:30`

## 1. Complete NutriScanApp Test Suite (`node --test tests\*.test.mjs`)

- **Result:** **`51 / 51` PASS** (`0` fail, `0` skipped, duration `9141.6829ms`).
- Includes all prior tests plus 6 new Stage 2.46.3 regression tests in [`tests/stage2_46_3_runtime_diary_bugfix.test.mjs`](file:///J:/Nutriscan/NutriScanApp/tests/stage2_46_3_runtime_diary_bugfix.test.mjs):
  1. `Stage 2.46.3 ONNX 1`: Verified `react-native.config.js` autolinks `OnnxruntimePackage` and Java patch exposes `getLastInstallError()` and `synchronized (jsContext)`.
  2. `Stage 2.46.3 ONNX 2`: Verified environment diagnostics distinguish Expo Go (`isExpoGo` rejected without fake inference), custom dev client (`EXDevLauncher` with `executionEnvironment="storeClient"`), missing `NativeModules.Onnxruntime`, JSI `install()` returning `false` + `getLastInstallError()`, ONNX asset load failure, and `InferenceSession.create` failure.
  3. `Stage 2.46.3 ONNX 3`: Verified interop `.default` unwrapping, ONNX SHA-256 integrity (`6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`), real ONNX session initialization, and `[1, 15]` logits output (`samosa` top prediction).
  4. `Stage 2.46.3 Food Diary 1`: Verified `ManualFoodEntryScreen.js` `handleSaveSelected()` contains zero references to `defaultCategory` or `onSaveCustomFood`.
  5. `Stage 2.46.3 Food Diary 2`: Verified database food selection, missing optional category handling (`""`), valid category preservation (`"Breakfast & Tiffin"`), serving scaling (`150g` / `1 bowl`), and custom category defaults (`"Custom Food"` / `"Packaged Food"`).
  6. `Stage 2.46.3 Food Diary 3`: Verified `addDiaryEntry()` (`POST /diary`) + `fetchDiaryEntries()` (`GET /diary?date=...`) round-trip save and reload via `userApi.js`.

## 2. Backend, ONNX Stage 2.44, Expo Config & Metro Checks

| Check | Command | Observed Result |
| --- | --- | --- |
| Backend API Tests | `J:\Nutriscan\ai_model\venv\Scripts\python.exe -m unittest test_phase4_backend_api.py` | **`Ran 3 tests in 1.782s` (`OK`)** |
| Stage 2.44 ONNX & Hash Check | `J:\Nutriscan\ai_model\food_vision_env\Scripts\python.exe J:\Nutriscan\ai_model\validate_stage2_44.py` | **`Ran 3 tests in 15.638s` (`OK`)** |
| Expo Autolinking (`android`) | `npx.cmd --yes expo-modules-autolinking react-native-config --platform android --json` | **Includes `onnxruntime-react-native` (`new OnnxruntimePackage()`)** |
| Expo Doctor | `npx.cmd --yes expo-doctor --verbose` | **`19 / 20` pass** (`app.json` `"splash"` non-blocking schema note when `expo-splash-screen` is absent) |
| EAS Config (`development`) | `npx.cmd --yes eas-cli config --platform android --profile development` | `com.nutriscan.app.dev`, `"NutriScan Dev"`, `EXPO_PUBLIC_API_URL=http://10.72.22.198:8000` |
| EAS Config (`preview-lan`) | `npx.cmd --yes eas-cli config --platform android --profile preview-lan` | `com.nutriscan.app`, `"NutriScan"` preserved |
| Android Metro Export | `npx.cmd --yes expo export --platform android` | Exit `0` (`700` modules, `2.4MB` `.hbc`, `17MB` `.onnx`) |
