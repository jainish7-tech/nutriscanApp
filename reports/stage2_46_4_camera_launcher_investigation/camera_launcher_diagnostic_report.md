# NutriScan Stage 2.46.4 — Camera Return-to-Development-Launcher Diagnostic Report

- **Timestamp:** `2026-12-07T19:26:00+05:30`
- **Project:** `J:\Nutriscan\NutriScanApp`
- **Scope:** Read-only root-cause investigation (no production source, config, APK, or model changes made).
- **Environment Checked:** Expo SDK `~58.1.1`, React Native `0.88.1` (Bridgeless), `expo-dev-client@~58.0.22`, `expo-image-picker@~58.0.10`, `expo-image-manipulator@~58.0.16`, `onnxruntime-react-native@^1.24.3`, dev package `com.nutriscan.app.dev`.

---

## 1. Executive Summary

- **Is JS code intentionally resetting or navigating to the Expo Dev Launcher?** **No.** Neither `App.js` nor any file under `src/` imports or invokes `EXDevLauncher`, `DevLauncher`, `Updates.reloadAsync`, or `DevSettings.reload`. Unhandled JS promise rejections are also caught in `FoodRecognitionScreen.js` (`setErrorMsg`), and even uncaught JS/Java errors open `DevLauncherErrorActivity` (`ErrorScreen.kt`), not the URL prompt directly.
- **Exact Root Cause:** Intermittent **Android OS process termination (Low-Memory Killer / native OOM)** during or immediately after external OEM camera capture, combined with **`expo-dev-launcher` cold-start fallback to `DevLauncherActivity` (`HomeScreen.kt` -> `ServerUrlInput.kt` `"http://"`)** when the restarted process cannot auto-reconnect to Metro or receives a non-`ACTION_MAIN` restart `Intent`.
- **Two Concrete App-Side Triggers Causing High Native Memory Pressure Right Around Camera Return:**
  1. `FoodRecognitionScreen.js:125` passes `quality: 0.85` (`< 1.0`) to `ImagePicker.launchCameraAsync`, forcing `expo-image-picker` (`MediaHandler.kt:50-54` -> `CompressionImageExporter.kt:53-63`) to decode the **entire full-resolution camera `Bitmap` (`Target.SIZE_ORIGINAL`)** into native RAM just to recompress it (`48–200+ MB` raw ARGB_8888 depending on phone megapixel setting).
  2. Immediately on return, `foodRecognitionService.js:447` calls legacy `ImageManipulator.manipulateAsync(...)`, which in `expo-image-manipulator/src/ImageManipulator.ts:32` calls `ExpoImageManipulator.manipulate(uri)` **without `maxWidth`/`maxHeight`**. That forces `ImageManipulatorModule.kt:48-52` -> `ImageLoaderService.kt:68-80` to decode a **second full-resolution native `Bitmap` (`Target.SIZE_ORIGINAL`)** before `ResizeTransformer.kt:29` scales it down.
  - Because `NutriScan Dev` already holds Hermes, React Native Fabric/Bridgeless, `libonnxruntime.so` (`36.3 MB` on `arm64-v8a`), and (on repeat scans) the `16.88 MB` `.onnx` model while the OEM Android Camera app takes `300 MB – 1+ GB` in the foreground, Android LMK or native OOM kills `com.nutriscan.app.dev` intermittently — especially on higher-resolution camera captures or after a prior ONNX scan.

---

## 2. Detailed Causal Chain (Step-by-Step Evidence)

### A. Process Death Wipes In-Memory App & Picker State
1. **OEM Camera Launch & `ImagePicker` Persistence Gap (`ImagePickerModule.kt`):**
   - `FoodRecognitionScreen.js:122-127` sets `AsyncStorage` key `nutriscan.pending_photo_flow.v1` and invokes `ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.85, allowsEditing: false })`.
   - In `ImagePickerModule.kt:73-82`, `launchCameraAsync` creates `tempFile` in `cacheDirectory`, passes `tempFile.toContentUri(context)` to `CameraContract`, and deletes `tempFile` in a `finally` block (`tempFile.delete()`).
   - `ImagePickerModule.kt:134, 235-239` stores `pendingMediaPickingResult` **only in an in-memory Kotlin property** (`private var pendingMediaPickingResult: PendingMediaPickingResult? = null`). That survives *in-process* `MainActivity` destruction, **not** an Android OS process kill (`LMK`).

### B. Double Full-Resolution Bitmap Decode Before Any Downscaling
1. **Decode #1 in `expo-image-picker` (`quality: 0.85`):**
   - `MediaHandler.kt:50-54`: `RawImageExporter` is only used when `options.quality == ImagePickerConstants.MAXIMUM_QUALITY` (`1.0`). Because `FoodRecognitionScreen.js:125` specifies `quality: 0.85`, `MediaHandler` uses `CompressionImageExporter`.
   - `CompressionImageExporter.kt:53-56` calls `imageLoader.loadImageForManipulationFromURL(source.toString())` without bounds -> `ImageLoaderService.kt:68-80` decodes via Glide at `Target.SIZE_ORIGINAL`.
   - By contrast, `RawImageExporter.kt:8-22` only copies the file bytes and reads dimensions (`DimensionsExporter`) without allocating a full-resolution `Bitmap`.
2. **Decode #2 in `expo-image-manipulator` (`manipulateAsync`):**
   - `foodRecognitionService.js:447-451` calls `manipulateFn(validAsset.uri, resizeActions, { compress: 0.92, format: saveJpeg, base64: true })`.
   - `node_modules/expo-image-manipulator/src/ImageManipulator.ts:32` implements legacy `manipulateAsync` as `ExpoImageManipulator.manipulate(uri)` with no `ImageLoadOptions`.
   - `ImageManipulatorModule.kt:35-55` checks `options?.maxWidth` / `options?.maxHeight`; when both are `null`, lines `48-52` invoke the 2-arg `loadImageForManipulationFromURL(url.toString(), resultListener)` -> `Target.SIZE_ORIGINAL` again (`ImageLoaderService.kt:68-80`).
   - Only `ImageManipulator.manipulate(uri, { maxWidth, maxHeight })` (`ImageManipulatorModule.kt:72-74`, `ImageLoaderService.kt:82-98`) triggers Glide `.centerInside()` downsampling during decode.

### C. Why Process Restart Lands on the Expo Dev Launcher (`"http://"` Prompt)
When `com.nutriscan.app.dev` dies (LMK during OEM Camera or native OOM on return) and Android restarts the task in a fresh process:
1. `DevLauncherController.mode` initializes to `Mode.LAUNCHER` (`DevLauncherController.kt:103`).
2. `DevLauncherController.getCurrentReactActivityDelegate(...)` (`lines 417-423`) returns `DevLauncherReactActivityRedirectDelegate`, whose `redirectFromStartActivity(intent)` (`lines 425-429`) calls `navigateToLauncher()` whenever `!handleIntent(intent, null)`.
3. Inside `DevLauncherController.handleIntent(...)` (`lines 349-386`):
   - **Condition 1 (Non-`ACTION_MAIN` restart intent):** Line `351` checks `if (mode == Mode.APP || intent.action != Intent.ACTION_MAIN) return@let`. If Android recreates/resumes the killed task without `Intent.ACTION_MAIN`, `handleIntent` skips `lastOpenedApp` auto-launch completely, returns `false` at line `386`, and `redirectFromStartActivity` immediately invokes `navigateToLauncher()` (`line 427`).
   - **Condition 2 (Transient Metro fetch failure or port/network hiccup on restart):** Otherwise line `367` calls `loadApp(lastOpenedApp.url.toUri(), ...)`, which runs `DevLauncherManifestParser.isManifestUrl()` (`HEAD`) and `parseManifest()` (`GET`) (`DevLauncherAppLoaderFactory.kt:55-80`, `DevLauncherManifestParser.kt:20-41`). If Metro (`http://10.72.22.198:8082`) is momentarily unreachable on Android resume (Wi-Fi power-save/socket drop, OkHttp timeout, or confusion between two active Metro instances on `8081` and `8082`), the `catch (_: Throwable)` block at `DevLauncherController.kt:368-374` checks `useDefaultLaunchUrlFallback` (`false`, because `app.json` has no `DEV_CLIENT_DEFAULT_LAUNCHER_URL`) and silently falls back to `navigateToLauncher()`.
4. `navigateToLauncher()` (`DevLauncherController.kt:267-278`) launches `DevLauncherActivity` (`HomeScreen.kt` -> `DevelopmentSessionSection.kt` -> `ServerUrlInput.kt:98-120`), displaying the `"http://"` server URL input and `"Connect"` button.

### D. Other Factors Checked & Ruled Out
- **JS/React Navigation:** `App.js:228-238` and `FoodRecognitionScreen.js:87-110` cleanly restore `"food_recognition"` screen state when `MainActivity` is recreated *within* an active JS runtime, and `FoodRecognitionScreen.js` wraps picker & inference promises in `try/catch` (`lines 77-81, 100-105, 132-135, 160-163`).
- **ONNX Runtime JSI & Inference:**
  - `AsyncWorker.h`, `InferenceSessionHostObject.cpp`, `TensorUtils.cpp`, and `SessionUtils.cpp` run inference off the JS thread via `RunAsyncWorker` serialized by `enqueueSessionTask` (`foodRecognitionService.js:136-140`).
  - Preprocessed NCHW tensor input is bounded to `[1, 3, 224, 224]` `float32` (`602,112` bytes), which is negligible once downscaled.
  - Note: In `com.nutriscan.app.dev`, `expo-dev-launcher` wraps the whole app (`DevLauncherController`), whereas a standalone release/preview APK (`preview-lan`, `com.nutriscan.app`) does **not** include `expo-dev-launcher` at all, so it cannot drop to the `"http://"` launcher UI (though an LMK process kill would still restart the app cold and lose in-memory `ImagePickerModule.pendingMediaPickingResult`).

---

## 3. Logs & Reproduction Status

- **Expo / Metro Disk Logs:** Inspected `J:\Nutriscan\NutriScanApp\.expo` (`devices.json`, `README.md`), `C:\Users\Jainish\.expo`, and `%LOCALAPPDATA%\Temp`. No Metro crash/error log files are persisted on disk; Expo/Metro writes logs interactively to its console windows.
- **Host Process State & ADB:** Earlier host checks in this workspace recorded two simultaneous `expo start --dev-client --clear` Metro processes (`8081` and `8082`) alongside the FastAPI backend (`8000`), and confirmed `adb` is not installed on the host (`NO_ADB_ON_HOST`).
- **Reproduction Status:** Not directly executed on a physical phone from this environment because no `adb` binary or tethered Android device is attached to the host. However, the failure path is deterministic whenever Android LMK kills `com.nutriscan.app.dev` during camera capture/bitmap decode and restarts `DevLauncherController` with `mode = Mode.LAUNCHER` under either a non-`ACTION_MAIN` intent or a transient Metro manifest-fetch failure.

---

## 4. Affected File Paths

- `J:\Nutriscan\NutriScanApp\src\screens\FoodRecognitionScreen.js` (`lines 112-166`)
- `J:\Nutriscan\NutriScanApp\src\services\foodRecognitionService.js` (`lines 412-495`)
- `J:\Nutriscan\NutriScanApp\App.js` (`lines 228-238`, `897-923`)
- `J:\Nutriscan\NutriScanApp\app.json` (dev-launcher config / permissions)
- Upstream `node_modules` inspected (do not edit in place):
  - `node_modules/expo-image-picker/android/src/main/java/expo/modules/imagepicker/ImagePickerModule.kt`
  - `node_modules/expo-image-picker/android/src/main/java/expo/modules/imagepicker/MediaHandler.kt`
  - `node_modules/expo-image-picker/android/src/main/java/expo/modules/imagepicker/exporters/CompressionImageExporter.kt`
  - `node_modules/expo-image-picker/android/src/main/java/expo/modules/imagepicker/exporters/RawImageExporter.kt`
  - `node_modules/expo-image-manipulator/src/ImageManipulator.ts`
  - `node_modules/expo-image-manipulator/android/src/main/java/expo/modules/imagemanipulator/ImageManipulatorModule.kt`
  - `node_modules/expo-image-loader/android/src/main/java/expo/modules/imageloader/ImageLoaderService.kt`
  - `node_modules/expo-dev-launcher/android/src/debug/java/expo/modules/devlauncher/DevLauncherController.kt`
  - `node_modules/expo-dev-launcher/android/src/debug/java/expo/modules/devlauncher/launcher/loaders/DevLauncherAppLoaderFactory.kt`
  - `node_modules/expo-dev-launcher/android/src/debug/java/expo/modules/devlauncher/launcher/manifest/DevLauncherManifestParser.kt`
  - `node_modules/expo-dev-launcher/android/src/debug/java/expo/modules/devlauncher/compose/ui/ServerUrlInput.kt`

---

## 5. Minimal Proposed Fix (No Code Changes Applied Yet)

1. **Avoid full-resolution Bitmap decode in `FoodRecognitionScreen.js` (`launchCameraAsync` / `launchImageLibraryAsync`):**
   - Change `quality: 0.85` to `quality: 1` (`ImagePickerConstants.MAXIMUM_QUALITY`) so `MediaHandler.kt` uses `RawImageExporter` (stream file copy without decoding a 12–50+ MP native `Bitmap` in `CompressionImageExporter`). `foodRecognitionService.js` immediately downscales and re-encodes to JPEG right after anyway.
2. **Use bounded decode in `foodRecognitionService.js` (`ImageManipulator.manipulate(uri, { maxWidth, maxHeight })`):**
   - Replace the legacy `ImageManipulator.manipulateAsync(...)` call in `recognizeFoodFromImageAsset` with the contextual `ImageManipulator.manipulate(validAsset.uri, { maxWidth: 640, maxHeight: 640 })` API (`ImageManipulator.ts:67`, `ImageManipulatorModule.kt:72-74`), chaining `.resize(...)`, `.renderAsync()`, `.saveAsync({ compress: 0.92, format: SaveFormat.JPEG, base64: true })`, and explicit `.release()` on both `context` and `image` (with legacy `manipulateAsync` fallback only for mocked/test `runtime.manipulateAsync`).
   - This makes Glide downsample during decode (`ImageLoaderService.kt:82-98`), cutting native bitmap allocation from `~48–200+ MB` down to `< 2 MB` and eliminating the post-camera OOM/LMK memory spike.
3. **Optional / Dev-Workflow Hygiene (Zero Native Rebuild Needed First):**
   - Ensure only **one** Metro bundler is running on the intended port (`8082` or `8081`) so `DevLauncherManifestParser` and `RecentlyOpenedApps` never mismatch ports on reconnect.
   - Optionally (if a future dev-client build is ever regenerated), pass `defaultLaunchURL` in `expo-dev-launcher` config plugin (`withDevLauncher.ts:150, 215-221`) or test the memory-fix JS changes immediately via Metro reload (`r`) first, and verify on `preview-lan` (`com.nutriscan.app`) for production-like behavior without `expo-dev-launcher`.
4. **Add an in-app `expo-camera` fallback option (optional follow-up only if OEM camera LMK persists on low-RAM phones):**
   - Launching an external OEM Camera process always risks Android LMK on 3–4 GB RAM devices while `libonnxruntime.so` is loaded; capturing directly via an in-app `CameraView` (`takePictureAsync` without leaving the app process) avoids external process switching entirely if bounded bitmap decode alone does not suffice on low-RAM hardware.
