# NutriScan Stage 2.46 — Native ONNX Runtime & Verification Report

- **Generated at:** `2026-12-07T16:28:00+05:30`
- **Build Under Evaluation:** EAS Android `preview-lan` APK (`e6c7ce63-91e1-4a75-b012-4344caf65cbf`)

---

## 1. Native Android Build & Linking Verification (Observed in EAS Build & APK)

- **Autolinking & Gradle Subproject:** `:onnxruntime-react-native` was resolved cleanly by `expo-modules-autolinking` and linked after `withOnnxRuntimeGradleFix` patched `VersionNumber.parse(...)` in `android/build.gradle`.
- **ONNX Runtime AAR Extraction:** Task `:onnxruntime-react-native:extractLibs` succeeded, extracting headers and `.so` libraries from `com.microsoft.onnxruntime:onnxruntime-android:latest.integration@aar`.
- **Native C++ JSI Compilation (`CMake 3.22.1`, Android NDK `27.1.12297006`, C++17):**
  - `:onnxruntime-react-native:configureCMakeRelWithDebInfo` & `buildCMakeRelWithDebInfo` succeeded for `arm64-v8a`, `armeabi-v7a`, `x86`, and `x86_64`.
- **Java Native Module Compilation:**
  - `:onnxruntime-react-native:compileReleaseJavaWithJavac` succeeded against React Native `0.88.1` (`ReactContext.java` retains `getCatalystInstance()`, `getJavaScriptContextHolder()`, and `getJSCallInvokerHolder()`).
- **APK Asset & ABI Packaging Verification:**
  - Exact Stage 2.44 ONNX model verified inside the final `.apk` (`res/t5.onnx`, `16,875,863` bytes, SHA-256 `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`).
  - Both `libonnxruntime.so` and `libonnxruntimejsi.so` verified inside `lib/<abi>/` for all 4 ABIs (`arm64-v8a`, `armeabi-v7a`, `x86`, `x86_64`).

---

## 2. Automated Verification Suites Run Locally (Host JS + Python, Not Android Hardware)

- **`NutriScanApp` Automated Tests (`node --test tests\*.test.mjs`):**
  - `36 / 36` passed (`0` failures, `0` skipped) including:
    - Real `onnxruntime-node@1.24.3` CPU inference across validation JPEG samples for all 15 classes with single-session caching.
    - Camera capture / gallery image mocks, uniform gray blurry/low-confidence rejection guard, 5-scan repeated session stability, and offline `indianFoodsCore.json` matching.
    - Stage 2.46 Gradle 9 config plugin idempotency & Expo/EAS config validation (`tests\stage2_46_android_validation.test.mjs`).
- **Stage 2.44 ONNX Export Validation (`validate_stage2_44.py`):**
  - `3 / 3` tests passed (`OK`), confirming protected baseline hashes, ONNX opset 17 FP32 graph integrity, and Python ORT smoke inference.
- **Offline Indian Food Database Coverage Check (`indianFoodsCore.json`, 1,014 records):**
  - Direct check across all 15 model classes: `12 / 15` return local matches (`chole_bhature` matches `Bhatura` only; `dal` matches `Moong dal halwa`; `pakora` matches `Fish pakora/pakoda`), while `jalebi`, `pani_puri`, and `vada_pav` return `found=false` (`NONE`). No database entries were modified.

---

## 3. Honest Boundary: Native Android Runtime Execution Status

- **NOT EXECUTED ON ANDROID DEVICE / EMULATOR:** Runtime JavaScript-to-JSI calls (`OnnxruntimeModule.install()`, `InferenceSession.create(modelPath, { executionProviders: ["cpu"] })`, and `session.run(...)`) inside Hermes on Android have **not** been executed because this Windows host has no Android SDK, `adb`, or emulator, and the Demo-Only Policy forbids installing onto the user's personal phone automatically.
- Node.js (`onnxruntime-node`) passing `36/36` does **not** prove runtime compatibility inside React Native `0.88.1` Bridgeless/Interop mode on Android; manual smoke execution of the demo APK (`FoodRecognitionScreen`) is still required to confirm live on-device JSI binding (`OnnxruntimeModule.install()`).
