# NutriScan Stage 2.49.8 — Gallery Preview & ONNX Runtime Investigation Report

**Status:** **NEEDS REVIEW** (Gallery preview centering fix, ONNX environment telemetry, 88/88 automated Node tests, and Android Metro bundle export passed; physical Android phone verification of Gallery preview & inference is pending manual user test.)

---

## 1. Root Cause Analysis

### 1.1 Problem 1 — Gallery Preview Left-Aligned (`1080 × 2400 px` with Blank Right Area)
In Stage 2.49.7, `FoodRecognitionScreen.js` styled `<Image>` directly with:
`{ width: "100%", height: undefined, aspectRatio: selectedImage.width / selectedImage.height, maxHeight: 340 }` inside `AppCard` (default `alignItems: "flex-start"` / `stretch`).
For a tall `1080 × 2400` portrait screenshot (`aspectRatio = 0.45`):
- At `width: "100%"` (~`345px`), `aspectRatio: 0.45` asks for `767px` height, which hits `maxHeight: 340`.
- React Native Yoga resolves `aspectRatio` + `maxHeight: 340` by shrinking the `<Image>` width down to `340 × 0.45 = 153px`, leaving it pinned on the **left** side of the card with an asymmetric `~192px` white gap on the right.

**Fix:**
- Added `computeFoodPreviewFrameStyle(imageWidth, imageHeight)` in `src/utils/inAppCameraController.js`:
  - **Portrait images (`ratio < 0.95`, including `1080 × 2400` and `3072 × 4096`):** Uses a full-width wrapper `{ width: "100%", height: 320, alignItems: "center", justifyContent: "center" }` with inner `<Image style={{ width: "100%", height: "100%" }} resizeMode="contain" />`. The wrapper fills `100%` of the card width symmetrically and centers the full portrait photo horizontally and vertically without shrinking left, stretching, or cropping.
  - **Square (`1:1`) & Landscape (`ratio >= 0.95`):** Uses `{ width: "100%", aspectRatio: Math.min(2.4, ratio), maxHeight: 360, alignSelf: "center", alignItems: "center", justifyContent: "center" }` with `<Image style={{ width: "100%", height: "100%" }} resizeMode="contain" />`.
- Updated `FoodRecognitionScreen.js` `processAsset` error handling (`catch`) to clear stale `selectedImage` (`setSelectedImage(null); replaceActivePreviewUri(null)`), preventing a previous scan's photo from appearing above a new error banner.

### 1.2 Problem 2 — `"Food AI model initialization failed: Native ONNX Runtime module unavailable. Use an EAS Android Development/Preview APK (not Expo Go)."`

**Runtime, Package & Autolinking Verification Conducted:**
1. **`package.json` & `package-lock.json`:** `onnxruntime-react-native` `^1.24.3` is installed cleanly with `plugins/withOnnxRuntimeGradleFix.js` and `react-native.config.js` registering `OnnxruntimePackage` (`import ai.onnxruntime.reactnative.OnnxruntimePackage;`, `new OnnxruntimePackage()`).
2. **Android Autolinking Check (`node node_modules/expo-modules-autolinking/bin/expo-modules-autolinking.js react-native-config --platform android --json`):** Confirmed `onnxruntime-react-native` is present and configured for Android `PackageList`.
3. **Shared Inference Path:** Both Gallery (`handlePickGallery`) and In-App Camera (`handleInAppPhotoCaptured`) execute the **identical** initialization path: `processAsset(...)` -> `recognizeFoodFromImageAsset(...)` -> `getOrCreateFoodSession()` -> `resolveVerifiedOrtModule()` -> `ortModule.InferenceSession.create(...)`.
4. **Source String Forensic Check:**
   - The exact string `"Food AI model initialization failed: Native ONNX Runtime module unavailable. Use an EAS Android Development/Preview APK (not Expo Go)."` **does not exist** anywhere in the current `NutriScanApp/src/`, `App.js`, or `plugins/` codebase (searched via `Select-String`). It existed only prior to Stage 2.46.3 (recorded in `reports/stage2_46_3_runtime_diary_bugfix/onnx_runtime_root_cause.md`).
   - Current code in `src/services/foodRecognitionService.js` always includes exact runtime diagnostics in errors: `Expo Go environment detected...`, `NativeModules.Onnxruntime is not registered`, `install() threw...`, `JSI install() returned false...`, or `nativeReg=..., ortApi=...`.
   - Furthermore, the installed `NutriScan Dev` (`com.nutriscan.app.dev`, Stage 2.46.3 APK `772174ae-58ca-44f5-b411-3b8384054452`) **already includes `OnnxruntimePackage`**—which is why in-app Camera ONNX recognition executes successfully on your phone.
   - **Conclusion on APK Rebuild:** **No native APK rebuild is needed for `NutriScan Dev` (`com.nutriscan.app.dev`).** Wait: an older standalone `NutriScan` Preview APK (`com.nutriscan.app`) built before Stage 2.46.3's `react-native.config.js` fix, or Expo Go, lacks `OnnxruntimePackage` registration and would require using `NutriScan Dev` (`com.nutriscan.app.dev`)—or a future EAS Preview APK build only when building a standalone preview APK—to execute on-device ORT inference.
   - Added `ORT_ENV_CHECK` diagnostic logging in `getOrCreateFoodSession()` (`src/services/foodRecognitionService.js`) emitting `{ scanId, isExpoGo, isDevelopmentClient, executionEnvironment, appPackageId, hasNativeOnnxModule, hasGlobalOrtApi }` cleanly in Metro logs (without hiding errors or synthesizing fake predictions).

### 1.3 Problem 3 — Gallery Preprocessing & Accuracy Preservation
- Verified Gallery uploads have `guideCropRect = null` and therefore **bypass** camera guide-frame cropping completely, using the existing Stage 2.49.2 full-image pipeline (`computeDecodeLoadOptions` -> short edge `256` lossless PNG -> EXIF orientation check -> `224 × 224` NCHW -> MobileNetV3 ONNX).
- Model weights, 15-class mapping, `60%` confidence threshold, `15%` margin threshold, NOVA model/dataset, `indianFoodsCore.json`, and manual selection fallback remain untouched.

---

## 2. Modified & Added Files

- [src/utils/inAppCameraController.js](file:///J:/Nutriscan/NutriScanApp/src/utils/inAppCameraController.js) — Added `computeFoodPreviewFrameStyle`.
- [src/screens/FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js) — Wrapped preview `<Image>` in centered responsive `computeFoodPreviewFrameStyle` box; cleared stale `selectedImage` on error.
- [src/services/foodRecognitionService.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js) — Added `ORT_ENV_CHECK` Metro telemetry inside `getOrCreateFoodSession`.
- [tests/stage2_49_7_guide_alignment.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_49_7_guide_alignment.test.mjs) — Updated preview style contract assertion to match `computeFoodPreviewFrameStyle`.
- [tests/stage2_49_8_gallery_and_onnx.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_49_8_gallery_and_onnx.test.mjs) — Added 4 tests covering `1080×2400` portrait/landscape/square layout, real `biryani` food Gallery vs flat screenshot guard, shared Camera + Gallery ONNX path after `releaseFoodRecognitionSessionIfIdle`, and Expo Go / unlinked APK error detection.

---

## 3. Verification Results (Observed After Final Edit)

1. **`node --test tests\*.test.mjs`:**
   - **88 tests ran, 88 passed, 0 failed, 0 skipped, 0 cancelled** (`16,316.63 ms`), including all 4 Stage 2.49.8 tests.
2. **`node node_modules/expo-modules-autolinking/bin/expo-modules-autolinking.js react-native-config --platform android --json`:**
   - Exited `0`; `onnxruntime-react-native` resolved cleanly (`OnnxruntimePackage`).
3. **`node node_modules\expo\bin\cli export --platform android --output-dir ... --dev`:**
   - Exited `0` (`Android Bundled 2431ms index.js (824 modules)`, `_expo/static/js/android/index-d41d8cd98f00b204e9800998ecf8427e.js` `5.7MB`).

---

## 4. Physical Device Verification Required

Open **`NutriScan Dev` (`com.nutriscan.app.dev`)** (not Expo Go and not a pre-Stage-2.46.3 Preview APK), reload Metro (`http://10.72.22.198:8081`), and test:
1. Upload a **portrait** gallery image (e.g., `1080 × 2400`): confirm it is centered across the card with zero blank right-side pinning.
2. Upload **landscape** and **square** gallery images: confirm full image renders centered with original aspect ratio.
3. Upload a **real Indian food photo** (not a UI screenshot): confirm `ORT_ENV_CHECK` logs in Metro and ONNX predicts accurately, or shows manual fallback if low confidence/blurry.
4. Capture via **in-app camera**: confirm camera guide framing and inference remain working.
