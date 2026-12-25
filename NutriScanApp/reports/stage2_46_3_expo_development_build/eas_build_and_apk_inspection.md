# Stage 2.46.3 — EAS Cloud Development Build & APK Inspection

- **Timestamp:** `2026-12-07T17:41:30+05:30`
- **Command:** `npx.cmd --yes eas-cli build --platform android --profile development --non-interactive --no-wait`
- **Build ID:** `3b458842-6ce1-4c99-a176-ae0a89362206`
- **Status:** `FINISHED`
- **Profile / Distribution:** `development` / `INTERNAL`
- **App Identifier:** `com.nutriscan.app.dev`
- **Expo SDK / App Version / Version Code:** `58.0.0` / `1.0.0` / `1`
- **Fingerprint Hash:** `fa55ca3a54dd50bd30992b4dfbb52a7fed463ee8`
- **Build Timestamps (UTC):** Created `2026-12-07T11:52:40.390Z`, Completed `2026-12-07T12:03:19.947Z` (Build duration `525,677 ms`; Expiration `2026-12-21T11:52:40.428Z`)
- **APK Artifact URL:** https://expo.dev/artifacts/eas/GQxt88OYMR4TkN-qfAfZwd5U0-PJuI37GG7qEMdM8d8.apk
- **EAS Build Logs URL:** https://expo.dev/accounts/jainish07/projects/NutriScanApp/builds/3b458842-6ce1-4c99-a176-ae0a89362206

## Downloaded APK Structure Verification

The built APK was downloaded into a temporary directory, verified, and deleted immediately without installing on any phone or emulator:

- **Total APK Size:** `362,470,277` bytes (`345.68 MB`)
- **APK File SHA-256:** `75fd853edf6c37b36c3000e6edd7a1428422177ecd7ad4590b7b293fb5b9e751`
- **ZIP Entries:** `1,428`

### 1. Embedded `assets/app.config` & Binary `AndroidManifest.xml`

- `assets/app.config` confirms `"name":"NutriScan Dev"`, `"android":{"package":"com.nutriscan.app.dev", ...}`, `"sdkVersion":"58.0.0"`, and all 6 registered plugins.
- Binary `AndroidManifest.xml` token check:
  - `com.nutriscan.app.dev`: `True`
  - `usesCleartextTraffic`: `True`
  - `expo.modules.devlauncher`: `True`
  - `android.permission.CAMERA`: `True`
  - `android.permission.INTERNET`: `True`
  - `RECORD_AUDIO`: `False` (blocked as configured)

### 2. DEX Classes & Native ONNX Runtime Libraries

- **`classes2.dex`:** `hasDevLauncher: True`, `hasDevMenu: True`, `hasOnnxruntimeModule: True`
- **`classes3.dex`:** `hasDevLauncher: True`, `hasDevMenu: True`
- **All 8 Native ONNX Runtime Shared Libraries Present:**
  - `lib/arm64-v8a/libonnxruntime.so` (`36,307,776` bytes) + `libonnxruntimejsi.so` (`375,488` bytes)
  - `lib/armeabi-v7a/libonnxruntime.so` (`25,791,800` bytes) + `libonnxruntimejsi.so` (`240,860` bytes)
  - `lib/x86/libonnxruntime.so` (`43,328,148` bytes) + `libonnxruntimejsi.so` (`367,116` bytes)
  - `lib/x86_64/libonnxruntime.so` (`44,970,176` bytes) + `libonnxruntimejsi.so` (`365,168` bytes)
- **MLKit Barcode Models Present:** `barcode_ssd_mobilenet_v1_dmp25_quant.tflite`, `oned_auto_regressor_mobile.tflite`, `oned_feature_extractor_mobile.tflite`.

### 3. Development Build Runtime Asset Behavior

- `ONNX_IN_APK: []`: As expected for an Expo `development` (`assembleDebug`) client APK, JS bytecode and `.onnx` assets are served dynamically from Metro (`npx expo start --dev-client`) and cached via `expo-asset` on launch rather than baked statically inside the APK ZIP.
