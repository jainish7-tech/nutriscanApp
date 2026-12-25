# NutriScan Stage 2.46.3 — Native ONNX Runtime Unavailability Root-Cause Report

- **Timestamp:** `2026-12-07T18:50:15+05:30`
- **Reported Real-Device Error (`NutriScan Dev`, `com.nutriscan.app.dev`):**
  `Food AI model initialization failed: Native ONNX Runtime module is unavailable. Use an EAS Android Development/Preview APK (not Expo Go).`

## 1. Confirmed Root Cause

### Primary Cause — Missing `OnnxruntimePackage` Registration in Expo SDK 58 Android `PackageList`
1. `onnxruntime-react-native@1.24.3` includes **both** a legacy `unimodule.json` and `android/build.gradle`, without a `react-native.config.js` or `expo-module.config.json`.
2. In Expo SDK 58's `expo-modules-autolinking` (`node_modules/expo-modules-autolinking/src/reactNativeConfig/androidResolver.ts`, lines 40–46):
   - When `reactNativeConfig === undefined` and `unimodule.json` declares Android support without `android.gradlePath`, `resolveDependencyConfigImplAndroidAsync()` deliberately returns `null`.
   - Running `npx expo-modules-autolinking react-native-config --platform android --json` confirmed `onnxruntime-react-native` was completely omitted from React Native Android autolinking (unlike `@react-native-community/cli config`, which included it).
3. Meanwhile, `onnxruntime-react-native/app.plugin.js` only injected `implementation project(':onnxruntime-react-native')` into `app/build.gradle`. As a result, earlier APKs (`787181e1` and `3b458842`) compiled `OnnxruntimePackage`, `OnnxruntimeModule`, and all 8 `.so` native libraries into the archive, **but `com.facebook.react.PackageList` (`classes4.dex`) never referenced or instantiated `new OnnxruntimePackage()`**:
   - **Pre-fix DEX (`787181e1` / `3b458842` `classes4.dex`):** `PackageList` referenced only `MainReactPackage`, `AsyncStoragePackage`, `RNScreensPackage`, `SafeAreaContextPackage`, and `ExpoModulesPackage`.
   - Therefore, at runtime on Android, `NativeModules.Onnxruntime` was `undefined` inside `com.nutriscan.app.dev`.

### Secondary Cause — Error Masking in Metro Module Loading & Lack of Granular Diagnostics
1. `foodRecognitionService.js` loaded `"onnxruntime-react-native"` via dynamic `await import("onnxruntime-react-native")`.
2. Inside `onnxruntime-react-native/lib/binding.ts`, evaluating `Module = NativeModules.Onnxruntime; Module.install();` threw `TypeError` because `NativeModules.Onnxruntime` was `undefined`.
3. In Metro's module runtime (`node_modules/metro-runtime/src/polyfills/require.js`, `guardedLoadModule`, lines 183–196), an uncaught error during `loadModuleImplementation()` is passed to `global.ErrorUtils.reportFatalError(e)` (which reports to LogBox in `__DEV__` without rethrowing synchronously), causing `metroRequire()` to return `undefined` and `metroImportAll()` to return `{ default: undefined }`.
4. `foodRecognitionService.js` then saw `!ortModule?.InferenceSession?.create` and threw the generic message mentioning Expo Go even inside `com.nutriscan.app.dev`.

## 2. Fixes Implemented

1. **Added [`react-native.config.js`](file:///J:/Nutriscan/NutriScanApp/react-native.config.js):**
   Explicitly configures Android autolinking for `onnxruntime-react-native`:
   - `packageImportPath: "import ai.onnxruntime.reactnative.OnnxruntimePackage;"`
   - `packageInstance: "new OnnxruntimePackage()"`
   Verified immediately with `npx expo-modules-autolinking react-native-config --platform android --json` and confirmed in rebuilt APK `772174ae-58ca-44f5-b411-3b8384054452` (`classes4.dex` `PackageList` now references `Lai/onnxruntime/reactnative/OnnxruntimePackage;`).
2. **Hardened [`plugins/withOnnxRuntimeGradleFix.js`](file:///J:/Nutriscan/NutriScanApp/plugins/withOnnxRuntimeGradleFix.js):**
   - Preserved Gradle 9 `VersionNumber.parse` fix and Bridgeless `ctx.getJSCallInvokerHolder()` patch.
   - Wrapped `nativeInstall(...)` in `synchronized (jsContext)` and added `@ReactMethod(isBlockingSynchronousMethod = true) public String getLastInstallError()` so any native JSI install failure reason is readable from JavaScript.
3. **Granular Environment & Initialization Diagnostics in [`src/services/foodRecognitionService.js`](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js):**
   - Added `detectFoodRecognitionEnvironment()` distinguishing:
     - **Expo Go** (`isRunningInExpoGo()` / `Constants.appOwnership === "expo"`; explicitly avoids false positives when `expo-dev-client` sets `executionEnvironment === "storeClient"` alongside `NativeModules.EXDevLauncher`).
     - **Custom Development Client** (`EXDevLauncher` present).
     - **Missing `NativeModules.Onnxruntime`** registration.
     - **Native JSI `install()` failure** (surfacing `getLastInstallError()`).
     - **ONNX `.onnx` asset loading failure** vs **`InferenceSession.create(...)` failure**.
   - Added `unwrapOnnxRuntimeModule()` for `.default` interop safety.
   - Never falls back to mock predictions.
