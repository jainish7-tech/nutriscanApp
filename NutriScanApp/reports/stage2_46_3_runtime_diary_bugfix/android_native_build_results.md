# NutriScan Stage 2.46.3 — Android Native Build & APK Inspection Results

- **Timestamp:** `2026-12-07T18:50:15+05:30`
- **EAS Build Command:** `npx.cmd --yes eas-cli build --platform android --profile development --non-interactive --no-wait`
- **New Build ID:** `772174ae-58ca-44f5-b411-3b8384054452`
- **Status:** `FINISHED`
- **Profile / Distribution:** `development` / `INTERNAL`
- **App Identifier:** `com.nutriscan.app.dev`
- **SDK Version / Version / VersionCode:** `58.0.0` / `1.0.0` / `1`
- **Project Fingerprint Hash:** `20c3ae98084573ec502192e3cfcec72d18613939`
- **Created / Completed (UTC):** `2026-12-07T12:55:40.526Z` -> `2026-12-07T13:12:07.353Z` (Build duration `520,589 ms`; Expires `2026-12-21T12:55:40.573Z`)
- **APK Artifact URL:** https://expo.dev/artifacts/eas/c3vR2y46SeL56QVLwvke1-OI66V82MY-j0-JM97bthk.apk
- **EAS Build Logs URL:** https://expo.dev/accounts/jainish07/projects/NutriScanApp/builds/772174ae-58ca-44f5-b411-3b8384054452

## 1. Inspected APK Archive & Native Registration Proof

The new APK was downloaded into memory for verification and never saved to disk or installed on any device:

- **APK Size:** `362,470,309` bytes (`345.68 MB`)
- **APK SHA-256:** `db7461ca430e2209395fd4cfd20e64c3bf77426edad8ce8879c07646e9fd4c37`
- **Total ZIP Entries:** `1,428`

### DEX Bytecode Verification — `PackageList` Fix Confirmed

| Build | `classes4.dex` (`Lcom/facebook/react/PackageList;`) Type References | Result |
| --- | --- | --- |
| Previous (`787181e1`, `3b458842`) | `MainReactPackage`, `AsyncStoragePackage`, `RNScreensPackage`, `SafeAreaContextPackage`, `ExpoModulesPackage` | Missing `OnnxruntimePackage` (runtime `NativeModules.Onnxruntime === undefined`) |
| **New (`772174ae-58ca-44f5-b411-3b8384054452`)** | **`Lai/onnxruntime/reactnative/OnnxruntimePackage;`**, `MainReactPackage`, `AsyncStoragePackage`, `RNScreensPackage`, `SafeAreaContextPackage`, `ExpoModulesPackage` | **Fixed — `OnnxruntimePackage` registered in `PackageList`** |

- **`classes2.dex`:** Confirms `OnnxruntimePackage`, `OnnxruntimeModule`, `OnnxruntimeExtensions`, `DevLauncherPackage`, `ExpoModulesPackageList`, plus new Bridgeless JSI strings `['JSCallInvokerHolder unavailable in ReactContext.', 'Onnxruntime', 'getLastInstallError', 'lastInstallError']`.
- **`classes5.dex`:** Confirms `Lcom/nutriscan/app/dev/MainApplication;` referencing `Lcom/facebook/react/PackageList;`.
- **`assets/app.config`:** `"name":"NutriScan Dev"`, `"android":{"package":"com.nutriscan.app.dev", ...}`, `"sdkVersion":"58.0.0"`.
- **`AndroidManifest.xml` Tokens:** `com.nutriscan.app.dev: True`, `usesCleartextTraffic: True`, `expo.modules.devlauncher: True`, `android.permission.CAMERA: True`, `android.permission.INTERNET: True`, `RECORD_AUDIO: False`.
- **Native ONNX Runtime `.so` Libraries (all 4 ABIs):**
  - `lib/arm64-v8a/`: `libonnxruntime.so` (`36,307,776` B), `libonnxruntimejsi.so` (`375,488` B)
  - `lib/armeabi-v7a/`: `libonnxruntime.so` (`25,791,800` B), `libonnxruntimejsi.so` (`240,860` B)
  - `lib/x86/`: `libonnxruntime.so` (`43,328,148` B), `libonnxruntimejsi.so` (`367,116` B)
  - `lib/x86_64/`: `libonnxruntime.so` (`44,970,176` B), `libonnxruntimejsi.so` (`365,168` B)

## 2. Standalone Demo Preservation

- `preview-lan` profile resolves `com.nutriscan.app` (`"NutriScan"`), and prior standalone build `e6c7ce63-91e1-4a75-b012-4344caf65cbf` remains untouched.
