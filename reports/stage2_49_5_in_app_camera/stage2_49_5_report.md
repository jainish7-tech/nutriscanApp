# NutriScan Stage 2.49.5 — In-App Camera Migration & Session Release Report

**Status:** **NEEDS REVIEW** (Code changes, 77/77 Node tests, and Android Metro bundle verification passed; physical Android phone verification of 3+ consecutive scans on the updated JS bundle is pending manual user test.)

---

## 1. Root Cause Confirmed from Physical Device Logs

With only a single Metro server active (`http://10.72.22.198:8081`), physical Android logs showed the following repeatable pattern:

1. **Scan 1:** `SCAN_START` -> external camera (`ImagePicker.launchCameraAsync`) triggered `APPSTATE` `background` / `active` transitions -> `PICKER_RETURNED` -> lossless `PNG` `256x341` conversion -> `PREPROCESS_COMPLETE: 552 ms` -> `INFERENCE_COMPLETE: 36 ms` (`pakora`, `66.2%`, `confirmed: true`) -> `SCAN_END`.
2. **Scan 2:** `SCAN_START` -> multiple `APPSTATE` `background` / `active` transitions -> **no `PICKER_RETURNED`** and **no `SCAN_END`** -> Metro started a fresh JS runtime (`scanId` reset to `0`) and returned NutriScan Dev to the Expo Dev Launcher URL screen.

Switching Android to an external OEM camera activity puts `com.nutriscan.app.dev` into the background while keeping native ONNX Runtime (`17 MB` model + ORT arena + native image memory) resident and spawning a heavy OEM camera app under Android Low Memory Killer (LMK) pressure.

---

## 2. Implemented Changes (JS-Only — Zero APK Rebuild Required)

All required native modules (`expo-camera`, `CAMERA` Android permission, `recordAudioAndroid: false`, `onnxruntime-react-native`, `expo-image-manipulator`, `expo-image-picker`) were already compiled and linked in the installed `com.nutriscan.app.dev` dev-client APK. No APK rebuild, native edit, or model/database change was made.

### 2.1 Pure In-App Camera Controller (`src/utils/inAppCameraController.js`)
- `normalizeCapturedPhotoAsset(photo)`: Validates captured URI and normalizes `{ uri, width, height, mimeType }`.
- `requestInAppCameraPermission({ currentPermission, requestPermissionFn, scanId, onDiagnostic })`: Checks/requests camera permission and emits privacy-safe `CAMERA_PERMISSION` telemetry (`{ scanId, granted, status, canAskAgain, source: "in_app_camera" }`).
- `executeInAppCameraCapture({ cameraRef, captureLockRef, isCameraReady, scanId, onDiagnostic })`: Serializes `CameraView.takePictureAsync({ quality: 1, base64: false, exif: false, shutterSound: false })` behind a synchronous `captureLockRef` lock (preventing double-taps), checks `isCameraReady`, and emits `CAPTURE_START` and `CAPTURE_COMPLETE` telemetry without logging URIs or base64 data.

### 2.2 Full-Screen In-App Camera Modal (`src/components/InAppFoodCameraModal.js`)
- Renders `expo-camera`'s `<CameraView facing="back" />` inside a full-screen React Native `<Modal>` so Android keeps `com.nutriscan.app.dev` in the foreground (`onCameraReady`, `onMountError`).
- Emits `CAMERA_MOUNT` and `CAMERA_UNMOUNT` (`cancelled`, `back_button`, `switch_gallery`, `system_fallback`, or `captured`) telemetry.
- Includes live frame guide box, ready/capturing lock state, explicit `← Cancel` / hardware back handling, permission-denied recovery UI (`Allow Camera` / `Choose From Gallery`), and mount-error fallback controls (`Try System Camera` / `Choose From Gallery`).

### 2.3 Safe Idle ONNX Session Release & `/cache/Camera/` Cleanup (`src/services/foodRecognitionService.js`)
- Added `"SESSION_RELEASED"` support via `releaseFoodRecognitionSessionIfIdle({ reason, scanId, runtime })`:
  - Serialized through `enqueueSessionTask(...)` so it **never** releases or disposes `Ort::Session` while `session.run(...)` inference is in flight.
  - Awaits cached session promise, resets cache metadata (`cachedSessionPromise = null`, `cachedSessionMeta`), calls `await session.release()` (which invokes `InferenceSessionHostObject::dispose()` -> `session_.reset()` in `onnxruntime-react-native`), and records `SESSION_RELEASED`.
  - Next scan cleanly recreates the ONNX session (`loadedFromCache: false`), verified against `onnxruntime-node` and an instrumented concurrent-inference double.
- Updated `isAppOwnedTempImageUri(uri)` to match `trimmed.includes("/cache/Camera/")` in addition to `/ImagePicker/`, `/ImageManipulator/`, and `/cache/`, so in-app `CameraView` temp files under `.../cache/Camera/` are deleted immediately after PNG preprocessing while `.../DCIM/Camera/` user photos remain protected.

### 2.4 Screen Integration (`src/screens/FoodRecognitionScreen.js`)
- Primary `"📷 Take Photo"` button now invokes `handleOpenInAppCamera` (using `useCameraPermissions()` + `<InAppFoodCameraModal />`), keeping the ONNX Runtime session cached across consecutive in-app scans (zero `APPSTATE background` transition during normal capture).
- `handleInAppPhotoCaptured(asset)` logs `RECOGNITION_HANDOFF` and routes directly into `processAsset(asset, "camera", scanId)` -> existing lossless PNG + EXIF + NCHW + MobileNetV3 ONNX + `indianFoodsCore.json` nutrition resolution pipeline -> immediate temp-file cleanup.
- Calls `releaseFoodRecognitionSessionIfIdle(...)` defensively before leaving the foreground for external `"🖼 Gallery"` (`reason: "external_gallery"`), optional `"Try System Camera"` fallback (`reason: "external_system_camera"`), and on screen unmount (`reason: "screen_unmount"`).
- Preserved existing Gallery (`ImagePicker.launchImageLibraryAsync`), Android `getPendingResultAsync`, all 15 class mappings (`MODEL_CLASSES`), confidence thresholds, nutrition lookup, and manual fallback UI (`Continue Manually Instead`).

---

## 3. Preservation & Constraint Verification

- **ONNX model & SHA-256:** Untouched (`6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`).
- **15 food classes & confidence/margin thresholds:** Untouched.
- **Offline database (`indianFoodsCore.json`, 1,014 records, 39 nutrient columns) & schemas:** Untouched.
- **Native Android files / `app.json` / APK / EAS build:** Untouched; no APK rebuild performed.

---

## 4. Automated Verification Results (Observed After Final Edit)

1. **Full Node Test Suite (`node --test tests\*.test.mjs`):**
   - **Result:** `77` tests ran, `77` passed, `0` failed, `0` skipped, `0` cancelled (`16,102.53 ms`).
   - **Stage 2.49.5 tests (`tests/stage2_49_5_in_app_camera.test.mjs`):**
     - `Stage 2.49.5: inAppCameraController permission, capture options, locking & telemetry` — **PASS**
     - `Stage 2.49.5: 10 consecutive in-app camera captures reuse ONNX session cleanly with zero cache/native leaks` — **PASS**
     - `Stage 2.49.5: releaseFoodRecognitionSessionIfIdle never interrupts active inference and cleanly reinitializes ONNX` — **PASS**
     - `Stage 2.49.5: FoodRecognitionScreen & InAppFoodCameraModal source integration contracts` — **PASS**
   - All prior Stage 2.46–2.49.3 tests (including Stage 2.48.1, Stage 2.48.2, Stage 2.49 PyTorch parity, Stage 2.49.1 nutrition mapping, and Stage 2.49.2/2.49.3 PNG + EXIF telemetry tests) — **PASS**.

2. **Android Metro Bundle Export (`node node_modules\expo\bin\cli export --platform android --output-dir ... --dev`):**
   - **Result:** Exited `0` (`Android Bundled 8620ms index.js (824 modules)`), producing `_expo/static/js/android/index-d41d8cd98f00b204e9800998ecf8427e.js (5.7MB)`.

---

## 5. Manual Physical Phone Test Checklist

Test with **only one** Metro server running (`http://10.72.22.198:8081`) in `NutriScan Dev` (`com.nutriscan.app.dev`):

1. Reload the JS bundle in NutriScan Dev so Metro pulls the Stage 2.49.5 changes.
2. Open **Recognize Dish** and tap **Take Photo**.
   - Expected: In-app full-screen camera preview opens (`CAMERA_PERMISSION`, `CAMERA_MOUNT`) with no transition to external system camera and no `APPSTATE: background`.
3. Capture **Scan 1**, confirm prediction displays, then tap **Take Photo** again and capture **Scan 2**, **Scan 3**, and **Scan 4** consecutively.
   - Expected Metro log sequence per scan: `SCAN_START` -> `CAMERA_PERMISSION` -> `CAMERA_MOUNT` -> `CAPTURE_START` -> `CAPTURE_COMPLETE` -> `CAMERA_UNMOUNT` -> `RECOGNITION_HANDOFF` -> `IMAGE_CONVERSION` (`png`) -> `PREPROCESS_COMPLETE` -> `INFERENCE_COMPLETE` (`loadedFromCache: false` on Scan 1, `true` on Scans 2–4) -> `SCAN_END`.
   - Expected stability: **No fallback to Expo Dev Launcher URL screen**, no `scanId` reset, and no `No apps connected` error.
4. Test cancelling the in-app camera (`← Cancel`), Gallery selection (`SESSION_RELEASED` with `reason: "external_gallery"` before picker opens, clean re-init on return), and navigating back off the screen (`SESSION_RELEASED` with `reason: "screen_unmount"`).
