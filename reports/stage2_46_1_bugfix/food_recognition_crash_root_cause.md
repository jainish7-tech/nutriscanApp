# NutriScan Stage 2.46.1 — Food Photo Recognition Crash Root Cause Analysis

- **Generated at:** `2026-12-07T16:50:00+05:30`
- **Target Model:** `food_recognition_v2_mobilenetv3.onnx` (`16,875,863` bytes, SHA-256 `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`)
- **Runtime Stack:** `expo-image-picker@~58.0.10`, `expo-image-manipulator@~58.0.16`, `expo-file-system@~58.0.16`, `expo-asset@~58.0.21`, `jpeg-js@^0.4.4`, `onnxruntime-react-native@^1.24.3`, React Native `0.88.1` (Bridgeless New Architecture)

---

## Five Confirmed Crash / Unexpected-Close / Return Defects Found

1. **Android `Activity` Destruction Drops Camera/Gallery Flow Back to Home ("Return unexpectedly" — `App.js`, `FoodRecognitionScreen.js`, `ImagePickerModule.kt`):**
   - `expo-image-picker`'s `ImagePickerModule.kt` explicitly stores interrupted results in `pendingMediaPickingResult` when Android kills backgrounded `MainActivity` during external Camera/Gallery intents, requiring `ImagePicker.getPendingResultAsync()` on restart.
   - `App.js` initialized `screen` unconditionally to `"home"`, and neither `App.js` nor `FoodRecognitionScreen.js` persisted active photo state or called `ImagePicker.getPendingResultAsync()`, causing the user to unexpectedly return to the Home screen after taking a photo.

2. **`expo-file-system` v58 Deprecated `readAsStringAsync` Runtime Error (`foodRecognitionService.js:202`, `legacyWarnings.js`):**
   - Verified in `node_modules/expo-file-system/build/legacyWarnings.js`: calling `FileSystem.readAsStringAsync(...)` from root `"expo-file-system"` in Expo SDK 58 unconditionally throws `Error: Method readAsStringAsync imported from "expo-file-system" is deprecated...`.
   - Whenever `ImageManipulator.manipulateAsync` returned a file URI without inline `base64`, `foodRecognitionService.js` crashed into that deprecation throw.

3. **Native Out-of-Bounds Crop Crash & Large-Photo JS/Hermes OOM ("Crash / Close" — `foodRecognitionService.js` + `CropTransformer.kt`):**
   - `CropTransformer.kt` (lines 11–19 of `expo-image-manipulator`) validates only `originX <= bitmap.width` and `width <= bitmap.width`, **not** `originX + width <= bitmap.width`. On EXIF-rotated Android photos or `.toInt()` rounding in `ResizeTransformer.kt`, chaining `{ resize }` + `{ crop: { width: 224, height: 224 } }` can throw `ImageInvalidCropException` / `IllegalArgumentException` inside `Bitmap.createBitmap`.
   - Conversely, when `imageAsset.width` or `imageAsset.height` was absent/0 on Android picker URIs, `foodRecognitionService.js` passed `actions = []` (`compress: 1`), decoding unresized multi-megapixel photos (`48+ MB` RGBA `Uint8Array` + `jpeg-js` scratch buffers > `128 MB`) inside Hermes JS — triggering Android `OutOfMemoryError` and sudden process close.

4. **ONNX Runtime Bridgeless Native Binding & Unserialized `AsyncWorker` Execution (`OnnxruntimeModule.java`, `foodRecognitionService.js`):**
   - `onnxruntime-react-native@1.24.3`'s `OnnxruntimeModule.java` accessed deprecated `getReactApplicationContext().getCatalystInstance().getJSCallInvokerHolder()` instead of `getReactApplicationContext().getJSCallInvokerHolder()` on React Native `0.88.1` Bridgeless `ReactContext`, and caught only `Exception` instead of `Throwable` (leaving `UnsatisfiedLinkError` uncaught at JVM level).
   - `defaultResolveOnnxAssetPath()` did not guard against `file://` URL-encoded characters or non-local URIs before invoking native C++ `Ort::Session`, and `session.run()` lacked async serialization against concurrent rapid photo scans on C++ `AsyncWorker`.

5. **Missing `expo-image-picker` Config Plugin & Uncaught Picker Promise Rejections (`app.json`, `FoodRecognitionScreen.js`):**
   - `handleCapturePhoto` and `handlePickGallery` lacked `try/catch` and busy-lock guards around `ImagePicker` permission & launcher calls, and `app.json` did not configure `expo-image-picker` plugin (`microphonePermission: false`).
