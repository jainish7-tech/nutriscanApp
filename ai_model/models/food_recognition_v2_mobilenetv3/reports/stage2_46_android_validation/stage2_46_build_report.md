# NutriScan Stage 2.46 — Android APK Build Report

- **Generated at:** `2026-12-07T16:28:00+05:30`
- **Target App:** `J:\Nutriscan\NutriScanApp` (`com.nutriscan.app`, Expo SDK `58.0.0`, `expo ~58.1.1`, React Native `0.88.1`, React `19.3.0`)
- **AI Model:** `food_recognition_v2_mobilenetv3` (`16,875,863` bytes / `16.09 MB`, SHA-256 `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`)
- **Demo-Only Policy Compliance:** Standalone internal demo APK built via EAS Build (`preview-lan`). Not installed on the user's phone, not published, and not submitted to Google Play Store.

---

## 1. Environment & Dependency Inspection

- **Expo / EAS Tooling:**
  - Local Expo CLI: `58.1.23` (`node_modules\.bin\expo.cmd --version`), authenticated as `jainish07`, EAS project linked (`@jainish07/NutriScanApp`, project ID `4cc558be-8ec4-4a0b-a6c5-20ef43cdbe24`).
  - EAS CLI: `eas-cli/28.2.0` (`npx.cmd --yes eas-cli`).
  - Local Android Host Toolchain: Java `22.0.2` present, but no local Android SDK (`ANDROID_HOME` unset, `%LOCALAPPDATA%\Android\Sdk` absent) and no `adb` or Android emulator installed on this Windows host. Android compilation therefore ran on Expo EAS Build Linux workers.
- **Metro Bundler & Asset Check (`expo export --platform android`):**
  - Compiled `695` JS modules into Hermes bytecode (`2,300,799` bytes) and bundled both `assets\icon.png` and `assets\models\food_recognition_v2_mobilenetv3\food_recognition_v2_mobilenetv3.onnx` (`16,875,863` bytes).
- **`expo-doctor` Check (`v1.21.9`):**
  - Passed `19/20` checks (all dependency versions, peer dependencies, Metro config, and RN Directory metadata passed).
  - Non-blocking warning: legacy root `"splash"` field in `app.json` failed Expo config schema check, but `[PREBUILD]` succeeded cleanly in EAS Build.
- **`eas.json` Profile Selection:**
  - Selected `preview-lan` (`distribution: internal`, `android.buildType: apk`, `EXPO_PUBLIC_API_URL=http://10.72.22.198:8000`) because `development` (`developmentClient: true`) lacks `expo-dev-client` in `package.json` and `preview` still has placeholder URL `https://REPLACE-WITH-YOUR-HTTPS-BACKEND.example.com`.

---

## 2. Initial Build Failure & Root-Cause Fix

- **EAS Build #1 (`b3821e8c-a7c6-4ab1-b1e9-c9420d118c3a`, `preview-lan`):**
  - **Status:** `ERRORED` (`EAS_BUILD_UNKNOWN_GRADLE_ERROR`, `BUILD FAILED in 1m 54s`).
  - **Root Cause:** Expo SDK 58 runs **Gradle 9.4.1**, which removed `org.gradle.util.VersionNumber`. During Gradle evaluation of `:onnxruntime-react-native`, line 250 of `node_modules/onnxruntime-react-native/android/build.gradle` failed:
    `Could not get unknown property 'VersionNumber' for object of type org.gradle.api.internal.artifacts.dsl.dependencies.DefaultDependencyHandler` (`VersionNumber.parse(REACT_NATIVE_VERSION) < VersionNumber.parse("0.71")`).
- **Fix Applied:**
  - Created local Expo Config Plugin [`plugins/withOnnxRuntimeGradleFix.js`](file:///J:/Nutriscan/NutriScanApp/plugins/withOnnxRuntimeGradleFix.js) using `@expo/config-plugins` (`withDangerousMod` for `android`) to replace `VersionNumber.parse(...)` with an idempotent pure-Groovy version comparison on `REACT_NATIVE_VERSION.tokenize('.')`.
  - Registered `"./plugins/withOnnxRuntimeGradleFix.js"` in [`app.json`](file:///J:/Nutriscan/NutriScanApp/app.json).
  - Preserved `onnxruntime-react-native@^1.24.3`, Expo `~58.1.1`, React Native `0.88.1`, and all existing plugins (`expo-secure-store`, `expo-camera`, `onnxruntime-react-native`).

---

## 3. Successful EAS Android Demo APK Build

- **EAS Build #2 ID:** `e6c7ce63-91e1-4a75-b012-4344caf65cbf`
- **Logs URL:** `https://expo.dev/accounts/jainish07/projects/NutriScanApp/builds/e6c7ce63-91e1-4a75-b012-4344caf65cbf`
- **APK Artifact URL:** `https://expo.dev/artifacts/eas/1R8_q7qnAkVo0HE63Yaq1RnE1dJ_HMOAvMbh1-xoCqQ.apk`
- **Status:** `FINISHED`
- **Profile / Platform / SDK:** `preview-lan` / `ANDROID` (`INTERNAL`, `apk`) / Expo SDK `58.0.0`, `version: 1.0.0`, `versionCode: 1`, `fingerprintHash: 86ee9549d34d4318fe21e01155928a2064977a69`
- **Build Timestamps:** Created `2026-12-07T10:11:38.197Z`, Updated/Finished `2026-12-07T10:21:58.334Z` (Gradle `[RUN_GRADLEW]`: `BUILD SUCCESSFUL in 8m 23s`, `456 actionable tasks: 456 executed`)
- **Compiled APK Contents Inspected Directly (`268,745,803` bytes / `256.30 MB`, `1,340` ZIP entries):**
  - Bundled ONNX model at `res/t5.onnx`: `16,875,863` bytes (uncompressed), SHA-256 `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` (exact match to Stage 2.44 export)
  - Native ONNX Runtime & JSI libraries packaged for all 4 Android ABIs:
    - `lib/arm64-v8a/libonnxruntime.so` (`36,307,776` B) & `libonnxruntimejsi.so` (`361,608` B)
    - `lib/armeabi-v7a/libonnxruntime.so` (`25,791,800` B) & `libonnxruntimejsi.so` (`232,480` B)
    - `lib/x86/libonnxruntime.so` (`43,328,148` B) & `libonnxruntimejsi.so` (`350,636` B)
    - `lib/x86_64/libonnxruntime.so` (`44,970,176` B) & `libonnxruntimejsi.so` (`351,936` B)
  - Hermes JS bundle: `assets/index.android.bundle` (`1,919,492` bytes)
  - Existing MLKit barcode assets (`assets/mlkit_barcode_models/*`) preserved intact.
