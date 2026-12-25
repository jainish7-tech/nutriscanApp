# NutriScan Stage 2.48.2 — Repeated Camera Scan Crash Investigation & Stability Fix Report

- **Timestamp:** `2026-12-07T20:15:00+05:30`
- **Project:** `J:\Nutriscan\NutriScanApp`
- **Status:** Automated tests & Android Metro bundle verification passed (`62/62` Node, `3/3` FastAPI backend, `3/3` Stage 2.44 ONNX). **Stage 2.48.2 acceptance remains pending manual 10-scan verification on the physical Android phone.**

---

## 1. Exact Root Cause & Supporting Evidence

Stage 2.48.1 fixed `ImageManipulator` decoding (`ImageManipulator.manipulate(uri, { maxWidth, maxHeight })`) and switched `ImagePicker` to `quality: 1` (`RawImageExporter`). However, **repeated consecutive scans (`Scan #2+`) introduced a second memory & resource gap that was absent on `Scan #1`**:

1. **Full-Resolution `quality: 1` Image Preview Leak in React Native / Fresco (`FoodRecognitionScreen.js`):**
   - Previously, `processAsset` called `setSelectedImage(asset)` immediately with the raw `ImagePicker` asset (`quality: 1` unresized multi-megapixel `file:///.../cache/ImagePicker/<uuid>.jpg`) and kept `<Image source={{ uri: selectedImage.uri }} />` mounted **without `resizeMethod="resize"`** both after `Scan #1` finished and while `Scan #2` launched the external OEM Camera app.
   - Meanwhile, `recognizeFoodFromImageAsset` deleted the small (`~256×341`, `~35 KB`) manipulated JPEG while leaving the large raw `ImagePicker` cache file on disk (`~4–15 MB` file, multi-megapixel `ARGB_8888` decoded bitmap in Android Fresco cache).
   - **Scan #1 vs Scan #2 footprint jump:** Before `Scan #1`, `selectedImage` was `null` (0 Fresco preview bitmaps, 0 `ImagePicker` cache photos) and `Ort::Session` was not yet loaded. Before `Scan #2`, `NutriScan Dev` went to background holding: (a) `Scan #1`'s full-res `quality: 1` Fresco `<Image>` bitmap + React state, (b) `Scan #1`'s retained `ImagePicker` cache file, AND (c) the newly loaded `16.88 MB` `.onnx` `Ort::Session` + default ORT CPU memory arena (`enableCpuMemArena = true`, all-core default threads).
2. **ONNX Runtime Default Arena Retention (`foodRecognitionService.js` + `SessionUtils.cpp`):**
   - `getOrCreateFoodSession` previously passed `{ executionProviders: ["cpu"] }` with no arena/thread cap, leaving ORT's `BFCArena` and default all-core intra-op thread buffers allocated in native heap permanently once `Scan #1` ran, and did not reset `cachedSessionPromise` if a transient native error ever reported `"Session is released"`.
3. **Unserialized Pending-Recovery vs Manual Tap Race (`FoodRecognitionScreen.js`):**
   - Android `useEffect` pending recovery (`ImagePicker.getPendingResultAsync()`) was not serialized under the same lock ref as `handleCapturePhoto` and `handlePickGallery`.

---

## 2. Confirmation Status of Android Process Death

- **Was Android OS process death (`lmkd` / `ApplicationExitInfo`) directly confirmed in logs?** **No.**
- **Environment check:** Verified `where.exe adb` and `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe` are not present (`NO_ADB_FOUND`), and no physical Android device is attached to this host. Therefore, `logcat`, native crash tombstones, Android `ApplicationExitInfo`, and live `dumpsys meminfo` could **not** be captured directly.
- From Stage 2.46.4 code inspection of `expo-dev-launcher` (`DevLauncherController.kt:103, 349-386, 417-429`), returning to the `"http://"` Dev Launcher screen occurs whenever the Android OS process resets to `Mode.LAUNCHER` (process termination/restart during or right after OEM camera/bitmap spike) and either receives a non-`ACTION_MAIN` restart intent or encounters a transient Metro manifest fetch failure.

---

## 3. Modified & Added Files

1. [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js)
   - Unified serialization via `scanLockRef` (`line 58`, locking `getPendingResultAsync()`, `handleCapturePhoto`, `handlePickGallery`, and `processAsset`) and `pickerActive`.
   - Subscribed to `AppState` and emits non-sensitive telemetry via `recordFoodScanDiagnostic` (`APPSTATE`, `SCAN_START`, `PICKER_CANCELLED`, `PICKER_RETURNED`, `PENDING_RECOVERY`, `SCAN_END`, `SCAN_ERROR`).
   - Replaced raw multi-megapixel `ImagePicker` preview URI with bounded `pred.previewAsset.uri` (`~256×341` JPEG), sanitized `selectedImage` state (`lines 100-110`, no `base64`/`exif`), added `<Image resizeMethod="resize" fadeDuration={0} />` (`lines 426-434`), and hid/unmounted `<Image>` while `pickerActive || analyzing` (`line 423`) while preserving `selectedImage` in case of cancellation/error.
   - Added `replaceActivePreviewUri` (`lines 73-82`) to immediately delete the large raw `ImagePicker` cache file once preprocessing produces `previewAsset.uri`, delete the *previous* scan's `previewAsset` only after the new scan succeeds, and delete the active preview file on Clear or unmount.
   - Added *"Continue Manually Instead"* UI fallback card (`lines 400-421`) when `errorMsg && !analyzing && !result`.
2. [foodRecognitionService.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js)
   - Added `keepPreviewFile` option in `recognizeFoodFromImageAsset` to hand the small downscaled `previewAsset` cleanly back to the UI instead of retaining the huge raw `ImagePicker` file; clears intermediate temp files in `finally` and clears `base64Payload = null` before ORT inference.
   - Exported `cleanupTempImageFile` and strict `isAppOwnedTempImageUri` guard (`lines 83-92`) so only app-owned `/cache/`, `/ImagePicker/`, or `/ImageManipulator/` files can ever be deleted (never user `content://` or `/DCIM/` media).
   - Configured memory-bounded ORT `sessionOptions`: `enableCpuMemArena: false`, `enableMemPattern: true`, `intraOpNumThreads: 2`, `interOpNumThreads: 1` (`lines 386-392`), verified identical (`maxDiff = 0` logits) on `onnxruntime-node`; added safe `cachedSessionPromise = null` reset only on `"Session is released/disposed"` runtime errors (`lines 454-467`).
   - Added lightweight, non-sensitive telemetry helpers (`clearFoodScanDiagnosticsForTests`, `getFoodScanDiagnostics`, `nextFoodScanId`, `recordFoodScanDiagnostic`, `lines 48-81`).
3. [stage2_48_1_camera_memory_fix.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_48_1_camera_memory_fix.test.mjs)
   - Updated regex assertions (`lines 303-304`) to match unified `scanLockRef` and `!pick || pick.canceled` guard.
4. [stage2_48_2_repeated_scan_stability.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_48_2_repeated_scan_stability.test.mjs)
   - Added 5 multi-assertion tests covering all 12 Stage 2.48.2 regression scenarios (1, 2, 5, and 10 consecutive scans; Camera→Gallery & Gallery→Camera; cancelled camera & cancelled gallery; failed preprocessing & failed `"Session is released"` recovery; manual confirmation & dish selection before repeated scans; Stage 2.44 SHA-256 & threshold preservation).

---

## 4. Before / After Resource Lifecycle

| Resource / State | Before Stage 2.48.2 | After Stage 2.48.2 |
|---|---|---|
| **Preview `<Image>` URI & Decode** | Rendered full `quality: 1` `ImagePicker` file (`3072×4096+`) without `resizeMethod="resize"`, even during `analyzing` and while `Scan #2` camera opened. | Renders **only** after preprocessing finishes using the downscaled `previewAsset.uri` (`~256×341` JPEG) with `resizeMethod="resize"`; unmounts `<Image>` cleanly while `pickerActive || analyzing` (preserving state on cancel). |
| **Raw `ImagePicker` Cache Files** | Retained in `cache/ImagePicker/` on every scan (`N` full camera JPEGs accumulated). | Deleted immediately once bounded `previewAsset.uri` is committed (unless URI belongs to user MediaStore/DCIM). |
| **Previous Scan `previewAsset`** | N/A (`ImageManipulator` deleted small file while leaving huge `ImagePicker` file). | Kept **only** until replaced by a newer successful scan, cleared by user, or screen unmounts (`<= 1` small preview file on disk at any time). |
| **`base64` / JS Buffers** | `asset` stored directly in `selectedImage` React state; `base64Payload` stayed in closure through inference. | `selectedImage` stores only `{ uri, width, height, isDownscaledPreview }`; `base64Payload = null` released prior to ONNX run. |
| **`ImageManipulator` SharedObjects** | Released in `finally`. | Released in `finally` for both root and follow-up `ImageManipulatorContext` and `ImageRef` on every success & failure path. |
| **ONNX Runtime Session** | 1 cached session (`enableCpuMemArena` default enabled, default all-core threads). | 1 cached session reused across all scans (`enableCpuMemArena: false`, `intraOpNumThreads: 2`); resets only if native session reports disposed/released. |
| **Concurrent / Recovery Lock** | `getPendingResultAsync()` not locked against button taps. | Single `scanLockRef` mutual exclusion across `getPendingResultAsync`, `handleCapturePhoto`, `handlePickGallery`, and `processAsset`. |

---

## 5. Verification & Test Results (All Executed After Final Edit)

| Check / Command | Scope | Result |
|---|---|---|
| `node --test tests\*.test.mjs` (`J:\Nutriscan\NutriScanApp`) | Complete app & ONNX Node suite across 13 test files (including `stage2_48_2_repeated_scan_stability.test.mjs`) | **62 / 62 PASS** (`0` fail, `0` skip) |
| `.\venv\Scripts\python.exe -m unittest test_phase4_backend_api.py` (`J:\Nutriscan\ai_model`) | FastAPI backend auth & diary API suite | **3 / 3 PASS (`OK`)** |
| `.\food_vision_env\Scripts\python.exe validate_stage2_44.py` (`J:\Nutriscan\ai_model`) | ONNX SHA-256 (`6bee6519...94f719`), opset 17 graph & ORT smoke inference | **3 / 3 PASS (`OK`)** |
| `npx.cmd --no-install expo export --platform android --output-dir <temp>` | Android Metro/Hermes JS bundle compilation (`700 modules`, `.hbc 2.4MB`, `.onnx 17MB`) | **PASS** (exit `0`) |
| Physical Android Device 10-Scan Acceptance Test | Live repeated camera/gallery capture on `com.nutriscan.app.dev` | **PENDING USER PHONE TEST** |

---

## 6. Remaining Limitations & APK Rebuild Assessment

- **Is an APK rebuild necessary?** **No — not for this JS/session/preview/cleanup fix.** `NutriScan Dev` (`com.nutriscan.app.dev`, build `772174ae-58ca-44f5-b411-3b8384054452`) already includes every native capability used (`RawImageExporter`, `ImageManipulator.manipulate`, `ImageLoaderService`, `FileSystem.File`, `AppState`, `OnnxruntimeModule`). Reloading Metro JS (`r`) applies all Stage 2.48.2 changes immediately.
- **Remaining limitation:** If the phone's external OEM Camera app *still* induces Android `lmkd` process kill during `Scan #2..#10` purely from OEM Camera RAM usage while `com.nutriscan.app.dev` sits backgrounded with `libonnxruntime.so` + `.onnx` weights loaded (a native/OS-level process-switching constraint on lower-RAM phones), eliminating external camera app switching would require an **optional in-app `expo-camera` capture fallback** (since `expo-camera` is already linked in the APK, that too could likely be added in JS if diagnostic logs confirm OEM Camera background kills!).

---

## 7. Instructions for Physical Phone Acceptance Testing

1. **Run a single Metro server** in `J:\Nutriscan\NutriScanApp` (`npx expo start --dev-client --clear` on `http://10.72.22.198:8082`) and press **`r`** on Metro so **NutriScan Dev** (`com.nutriscan.app.dev`) loads the updated Stage 2.48.2 bundle. Keep the Metro terminal visible on your PC to observe live `[NutriScan FoodScan]` logs (`SCAN_START`, `APPSTATE`, `PICKER_RETURNED`, `PREPROCESS_START/CLEANUP/END`, `INFERENCE_START/END`, `SCAN_END`).
2. Perform **10+ consecutive scans** on **Recognize Dish** without returning to Home or restarting:
   - Scans 1–4: Capture 4 consecutive photos with **Take Photo** (`📷`).
   - Scans 5–6: Select 2 photos from **Gallery** (`🖼`).
   - Scan 7: Tap **Take Photo**, then press Android Back / Cancel in the camera; confirm the previous photo preview remains visible and **Take Photo** still works afterward.
   - Scan 8: Tap **Gallery**, then cancel; confirm previous preview remains visible.
   - Scan 9: Capture a photo, tap a manual dish pill override, then take Scan 10 cleanly.
   - Scan 10: Capture a photo, tap **Continue to Nutrition →**, verify nutrition/quantity works, and return to verify no Dev Launcher reset occurs.
3. **Pass criteria for closing Stage 2.48.2:** All **10 consecutive scans** complete in **NutriScan Dev** without returning to the Expo Dev Launcher `"http://"` screen, OR if any failure occurs, share the last `[NutriScan FoodScan]` lines printed in the Metro console so the exact phase is pinpointed.
