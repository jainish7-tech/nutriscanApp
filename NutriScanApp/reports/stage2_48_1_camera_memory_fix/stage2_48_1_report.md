# NutriScan Stage 2.48.1 — Camera Memory Optimization & Stability Fix Report

- **Timestamp:** `2026-12-07T19:35:30+05:30`
- **Project:** `J:\Nutriscan\NutriScanApp`
- **Diagnostic Baseline:** [camera_launcher_diagnostic_report.md](file:///J:/Nutriscan/NutriScanApp/reports/stage2_46_4_camera_launcher_investigation/camera_launcher_diagnostic_report.md)

---

## 1. Modified & Added Files

1. [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js)
   - Updated both `ImagePicker.launchCameraAsync` (`line 125`) and `ImagePicker.launchImageLibraryAsync` (`line 153`) from `quality: 0.85` to `quality: 1` (`MAXIMUM_QUALITY`).
   - Preserved `PENDING_PHOTO_FLOW_KEY` persistence, `getPendingResultAsync()` recovery, cancellation guards, manual 15-class fallback, and Indian DB search fallback unchanged.
2. [foodRecognitionService.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js)
   - Added `computeDecodeLoadOptions(srcWidth, srcHeight)` (`lines 418-449`) to compute Glide `.centerInside()` decode bounds and single-axis resize targets.
   - Replaced legacy `ImageManipulator.manipulateAsync(...)` in the production RN path with the installed Expo contextual API `ImageManipulator.manipulate(uri, { maxWidth, maxHeight })` (`manipulateWithContextApi`, `lines 495-551`), chaining `.resize(...)`, `.renderAsync()`, `saveAsync(...)`, in-memory `ImageRef` chaining for unknown-dimension photos, and `try/finally` native `SharedObject` `.release()` calls.
   - Added `deleteTempCacheUriBestEffort` (`lines 461-493`) to remove temporary `ImageManipulator` cache files once `base64` extraction finishes while preserving the `ImagePicker` preview URI.
   - Retained `manipulateAsync` mock compatibility for unit test harnesses and left ONNX session initialization, tensor layout `[1, 3, 224, 224]`, ImageNet normalization, `MODEL_CLASSES`, and confidence/margin/blur thresholds unchanged.
3. [stage2_48_1_camera_memory_fix.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_48_1_camera_memory_fix.test.mjs)
   - Added 6 test blocks covering all 10 Stage 2.48.1 regression scenarios (`3072×4096` camera, large gallery & unknown-dimension gallery, smaller `200×150` & `224×224` fast path, cancellation & `quality: 1` `RawImageExporter` check, invalid URIs, render/save failure cleanup & manual fallback, 6× consecutive scans, real ONNX inference, and SHA-256 / class / threshold preservation).

---

## 2. Verified Image Decode & Preprocessing Behaviour

| Stage | Before Stage 2.48.1 | After Stage 2.48.1 | Verified Implementation Evidence |
|---|---|---|---|
| **1. `expo-image-picker` Export (`launchCameraAsync` / `launchImageLibraryAsync`)** | `quality: 0.85` invoked `CompressionImageExporter`, calling `loadImageForManipulationFromURL(source)` at `Target.SIZE_ORIGINAL` (full `3072×4096` raw `Bitmap` decode before recompress). | `quality: 1` invokes `RawImageExporter`, performing a binary `copyFile(...)` plus header-only `DimensionsExporter` (`BitmapFactory.Options.inJustDecodeBounds = true` + EXIF orientation check). **Zero pixel allocation.** | `MediaHandler.kt:50-54`, `ImagePickerConstants.kt:7`, `RawImageExporter.kt:8-22`, `DimensionsExporter.kt:11-41` |
| **2. `expo-image-manipulator` Decode (`recognizeFoodFromImageAsset`)** | Legacy `manipulateAsync(uri, ...)` called `ExpoImageManipulator.manipulate(uri)` with `options = null`, decoding a second full-resolution `Target.SIZE_ORIGINAL` `Bitmap` before `ResizeTransformer`. | Uses `ImageManipulator.manipulate(uri, { maxWidth, maxHeight })`, instructing `ImageLoaderService.kt:82-98` (`Glide.centerInside()`) to **downsample during JPEG decode** (`inSampleSize`) and clamp via `ImageDownsampling.kt:13-37` before `.resize(...)`. | `ImageManipulator.ts:32, 67`, `ImageManipulator.types.ts:128-165`, `ImageManipulatorModule.kt:31-67`, `ImageLoaderService.kt:82-98` |
| **3. Resource & Temp File Cleanup** | Shared refs released inside legacy helper; saved cache JPEGs remained until OS cache eviction. | `manipulateWithContextApi` calls `.release()` on every `ImageManipulatorContext` and `ImageRef` inside `finally`; `deleteTempCacheUriBestEffort` deletes intermediate `saveAsync` JPEG cache files after base64 read (preserving UI preview URI). | `foodRecognitionService.js:451-551, 588-652` |
| **4. Downscaled Tensor & Inference Pipeline** | Single-axis short edge `256`, bilinear center-crop `224×224`, ImageNet NCHW `Float32Array` `[1, 3, 224, 224]`, 15 classes. | **Identical** `[1, 3, 224, 224]` NCHW `Float32Array`, ImageNet normalization, class ordering, confidence (`0.6`), margin (`0.15`), blur (`45.0`), and SHA-256 (`6bee6519...94f719`). | `foodImagePreprocess.js:3-336`, `stage2_48_1_camera_memory_fix.test.mjs` |

---

## 3. Before / After Dimensions & Analytical Native Pixel Buffer Sizing

- **3072×4096 Camera Photograph (Portrait, 12.6 MP):**
  - **Before:**
    - `CompressionImageExporter` decoded bitmap: `3072 × 4096` (`48.0 MB` raw ARGB_8888).
    - `ImageManipulator.manipulateAsync` decoded bitmap: `3072 × 4096` (`48.0 MB` raw ARGB_8888) -> `ResizeTransformer` `256 × 341` (`~0.33 MB`).
  - **After:**
    - `RawImageExporter`: `0` decoded pixels (`copyFile` + `inJustDecodeBounds`).
    - `ImageManipulator.manipulate(uri, { maxWidth: 345, maxHeight: 345 })`: Glide `.centerInside()` downsamples at decode time (for `3072×4096`, `inSampleSize = 8` -> `384 × 512` `~0.75 MB` raw buffer, scaled to `~259 × 345` `~0.34 MB`) -> `.resize({ width: 256 })` -> **`256 × 341`** (`~0.33 MB`) -> center-crop **`224 × 224`** (`~0.19 MB` RGBA / `0.57 MB` NCHW Float32).
- **4032×3024 Large Gallery Photograph (Landscape, 12.2 MP):**
  - **Before:** `4032 × 3024` (`~46.5 MB` raw ARGB_8888 × 2 decodes) -> `341 × 256`.
  - **After:** `RawImageExporter` (`0` pixels) -> `manipulate(uri, { maxWidth: 345, maxHeight: 345 })` + `.resize({ height: 256 })` -> **`341 × 256`**.
- **Unknown-Dimension Large Gallery Photograph:**
  - **Before:** Unbounded `Target.SIZE_ORIGINAL` decode + pass-1 disk file + pass-2 `Target.SIZE_ORIGINAL` decode.
  - **After:** Bounded initial decode (`maxWidth: 1024, maxHeight: 1024`, `<= 4.0 MB` raw RGBA) -> inspects `ImageRef` dimensions in RAM -> chains `manipulate(rootImage)` `.resize(...)` without writing an intermediate disk JPEG -> final short edge `256`.
- **Smaller Photographs (`200×150`, `224×224`):**
  - `200×150`: `decodeBound = 345 >= 200` leaves original pixels intact at decode and resizes to `341 × 256` cleanly.
  - `224×224` with inline `base64`: fast-path unchanged (`alreadyCropped224 = true`).

> **Limitation on Live Android Memory Measurements:** No physical Android device or `adb` binary is connected on this host (`NO_ADB_ON_HOST`), so live Android `dumpsys meminfo` / Profiler native-heap measurements could not be recorded here. Buffer reductions above are computed directly from the verified `ARGB_8888` pixel dimensions passed through `ImageLoaderService.kt` and `ImageDownsampling.kt`.

---

## 4. Verification & Test Results (All Run After Final Edit)

| Check / Command | Scope | Result |
|---|---|---|
| `node --test tests\*.test.mjs` (`J:\Nutriscan\NutriScanApp`) | Full JS & ONNX Node suite (12 test files including `stage2_48_1_camera_memory_fix.test.mjs`) | **57 / 57 PASS** (`0` fail, `0` skip) |
| `.\venv\Scripts\python.exe -m unittest test_phase4_backend_api.py` (`J:\Nutriscan\ai_model`) | FastAPI backend auth & diary API tests | **3 / 3 PASS (`OK`)** |
| `.\food_vision_env\Scripts\python.exe validate_stage2_44.py` (`J:\Nutriscan\ai_model`) | ONNX model SHA-256, graph opset 17 & ORT smoke inference | **3 / 3 PASS (`OK`)** |
| `npx.cmd --no-install expo config --type prebuild --json` (`J:\Nutriscan\NutriScanApp`) | Expo SDK 58 config & plugin validation | **PASS** (exit `0`) |
| `npx.cmd --no-install expo export --platform android --output-dir <temp>` | Production Android Metro/Hermes JS bundle compilation (`700 modules`, `.hbc 2.4MB`, `.onnx 17MB`) | **PASS** (exit `0`, temp output removed) |
| Live Android Device Camera/Memory Test | Real-device camera capture & `dumpsys meminfo` on `com.nutriscan.app.dev` | **NOT RUN ON DEVICE** (no `adb` / USB device attached; awaits user reload test) |

---

## 5. APK Rebuild Requirement & Remaining Risks

- **Is an APK rebuild necessary?** **No.** All native capabilities required (`RawImageExporter` in `expo-image-picker@~58.0.10`, bounded `ImageManipulator.manipulate(uri, { maxWidth, maxHeight })` + `ImageRef` in `expo-image-manipulator@~58.0.16`, Glide `.centerInside()` in `expo-image-loader`, and `OnnxruntimeModule` in `onnxruntime-react-native@1.24.3`) are already compiled into the existing **NutriScan Dev** APK (`com.nutriscan.app.dev`, EAS build `772174ae-58ca-44f5-b411-3b8384054452`). Reloading Metro JS picks up the fix immediately.
- **Remaining Risks:**
  1. **External OEM Camera LMK Risk:** Launching an external third-party Android Camera app still transfers foreground priority away from `com.nutriscan.app.dev` while `libonnxruntime.so` and `.onnx` weights remain loaded; on very constrained 3–4 GB RAM devices, Android LMK could still reclaim the backgrounded process during camera preview before control returns to JS. If that ever recurs on low-RAM hardware, the next fallback would be an optional in-app `expo-camera` (`CameraView.takePictureAsync`) capture path.
  2. **Multiple Metro Servers / Port Mismatch:** Two simultaneous Metro processes (`8081` and `8082`) increase the chance of reconnect errors if the app resumes after an LMK restart; run a single Metro instance on the active port (`http://10.72.22.198:8082`).
