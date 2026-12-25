# NutriScan Stage 2.46.2 — EAS Cloud Development APK Build & Inspection Report

- **Timestamp:** `2026-12-07T17:18:52+05:30`
- **Command Run:** `npx.cmd --yes eas-cli build --platform android --profile development --non-interactive --no-wait`
- **Build ID:** `787181e1-81f8-41fd-9756-82dfd9102117`
- **Status:** `FINISHED`
- **Profile / Distribution:** `development` / `INTERNAL`
- **Resolved App Identifier:** `com.nutriscan.app.dev`
- **Expo SDK / Version / VersionCode:** `58.0.0` / `1.0.0` / `1`
- **Created / Updated:** `2026-12-07T11:25:26.738Z` -> `2026-12-07T11:37:28.672Z`
- **Artifact Expiration:** `2026-12-21T11:25:26.761Z`
- **Fingerprint Hash:** `fa55ca3a54dd50bd30992b4dfbb52a7fed463ee8`
- **EAS Build Logs URL:** `https://expo.dev/accounts/jainish07/projects/NutriScanApp/builds/787181e1-81f8-41fd-9756-82dfd9102117`
- **EAS APK Download URL:** `https://expo.dev/artifacts/eas/o0ZgntkjrEEzP6H9QM6-ivNIXBTDuHcrfHOrFbNKNng.apk`

## 1. EAS Cloud Build Steps Verified

1. Generated and stored a dedicated Android keystore for `com.nutriscan.app.dev` (leaving the `com.nutriscan.app` keystore untouched).
2. Executed Expo prebuild cleanly: `[PREBUILD] ✔ Finished prebuild`.
3. Compiled native Android CMake/JNI targets for all 4 ABIs (`arm64-v8a`, `armeabi-v7a`, `x86`, `x86_64`) via `./plugins/withOnnxRuntimeGradleFix.js` and Gradle: `BUILD SUCCESSFUL in 10m 40s` (`425 actionable tasks: 425 executed`).

## 2. Downloaded APK Artifact Inspection

The APK was temporarily downloaded to `%TEMP%` for structural verification and deleted afterward without any device or emulator installation:

- **APK File Size:** `362,470,277` bytes (`345.68 MB`)
- **Total ZIP Entries:** `1,428`

### Verified Manifest, Config & DEX Contents

- **`AndroidManifest.xml` Binary Tokens:** `['com.nutriscan.app.dev', 'com.nutriscan.app', 'usesCleartextTraffic', 'expo.modules.devlauncher', 'android.permission.CAMERA', 'android.permission.INTERNET']`
- **`assets/app.config` JSON Inside APK:** `"name":"NutriScan Dev"`, `"android":{"package":"com.nutriscan.app.dev", ...}`, `"sdkVersion":"58.0.0"`.
- **DEX Bytecode Verification (`DEV_CLIENT_IN_DEX=True`):**
  - `classes2.dex`: `expo.modules.devlauncher` (`hasDevLauncher=True`), `expo.modules.devmenu` (`hasDevMenu=True`), and `ai.onnxruntime.reactnative.OnnxruntimeModule` (`hasOnnxruntimeModule=True`).
  - `classes3.dex`: `hasDevLauncher=True`.
- **Dev Menu UI Assets:** `res/drawable-*/dev_menu_fab_icon.png` present.
- **Barcode Models Preserved:** `assets/mlkit_barcode_models/*` present.

### Verified Native ONNX Runtime Libraries (All 4 ABIs Present)

| ABI | Native Library | Size (Bytes) |
| --- | --- | --- |
| `arm64-v8a` | `lib/arm64-v8a/libonnxruntime.so` | `36,307,776` |
| `arm64-v8a` | `lib/arm64-v8a/libonnxruntimejsi.so` | `375,488` |
| `armeabi-v7a` | `lib/armeabi-v7a/libonnxruntime.so` | `25,791,800` |
| `armeabi-v7a` | `lib/armeabi-v7a/libonnxruntimejsi.so` | `240,860` |
| `x86` | `lib/x86/libonnxruntime.so` | `43,328,148` |
| `x86` | `lib/x86/libonnxruntimejsi.so` | `367,116` |
| `x86_64` | `lib/x86_64/libonnxruntime.so` | `44,970,176` |
| `x86_64` | `lib/x86_64/libonnxruntimejsi.so` | `365,168` |

### Important Note on `.onnx` Model & JS Bundle Delivery in Development Builds

Unlike standalone `assembleRelease` builds (`preview-lan`), an Expo `development` client APK (`assembleDebug`) intentionally **does not embed** `index.android.bundle` or `.onnx` inside the `.apk` (`0` `.onnx` entries found in the APK ZIP). At runtime, the installed `NutriScan Dev` APK connects to the Metro development server (`npx expo start --dev-client`) to fetch the JS bundle and downloads/caches `food_recognition_v2_mobilenetv3.onnx` (`16,875,863` bytes, verified by `expo export --platform android`) via `expo-asset`.

## 3. Compliance with Safety Restrictions

- **Phone installation:** NOT performed (`adb` not present on host and explicitly prohibited).
- **Existing demo app (`com.nutriscan.app`):** NOT modified or overwritten.
- **Play Store / submission:** NOT run.
