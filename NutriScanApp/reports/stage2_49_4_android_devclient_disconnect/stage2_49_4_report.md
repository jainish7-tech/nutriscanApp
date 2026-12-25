# NutriScan Stage 2.49.4 — Android Dev Client Disconnect Investigation Report

**Date:** `2026-12-07`
**Status:** **`NEEDS REVIEW`** *(Investigation only — no code, config, native Android files, model, DB, or APK modified; awaiting `adb`/logcat evidence or user approval before implementing proposed JS-only fix).*

---

## 1. Confirmed Observations vs Hypotheses

### Directly Confirmed Observations (Evidence From Logs, Host & Source Code)
1. **Stage 2.49.2 PNG Pipeline Ruled Out on Scan 3:**
   - Both **Scan 1** (`loadedFromCache: false`) and **Scan 2** (`loadedFromCache: true`) completed cleanly with `requestedFormat: "png"`, `decodedFormat: "png"`, `compress: 1`, `outputWidth: 256`, `outputHeight: 341`, `tensorShape: [1,3,224,224]`.
   - On **Scan 3**, `PICKER_RETURNED`, `IMAGE_CONVERSION`, `EXIF_ORIENTATION`, `PREPROCESS_COMPLETE`, `INFERENCE_COMPLETE`, and `SCAN_END` **never fired**. Disconnect occurred **inside the `ImagePicker.launchCameraAsync` / OS activity transition before any JS preprocessing or ONNX code ran**.
2. **Exact Scan 3 Event Signature:**
   - After Scan 3 `SCAN_START`, Metro received `APPSTATE: "background"` -> `"active"` -> `"background"`, followed by Metro reporting:
     `No apps connected. Sending "reload" to all React Native apps failed.`
     and the phone landed on Expo Dev Launcher's `"http://"` server-URL entry screen (`DevLauncherActivity`).
3. **Caught JS Errors, React Navigation Resets & Unhandled JVM Crashes Ruled Out:**
   - Neither `App.js` nor any file under `src/` imports or calls `DevLauncher`, `navigateToLauncher`, `Updates.reloadAsync`, or `DevSettings.reload`.
   - All picker/preprocessing/inference async blocks in `FoodRecognitionScreen.js` (`lines 84-144`, `155-185`, `198-304`) catch rejections and render `<ErrorBanner>` + `"Continue Manually Instead"`.
   - Inspected `expo-dev-launcher` Kotlin sources (`DevLauncherUncaughtExceptionHandler.kt:51-93`, `DevLauncherBridgelessDevSupportManager.kt:52-70`): uncaught JVM exceptions while `mode == Mode.APP` open **`DevLauncherErrorActivity`** (red error screen), **not** `DevLauncherActivity` (`"http://"` URL prompt).
4. **How `DevLauncherActivity` (`"http://"`) Screen Reopens (`DevLauncherController.kt`):**
   - Exhaustive search of `expo-dev-launcher` confirms `Mode.LAUNCHER` + `navigateToLauncher()` opens `DevLauncherActivity` (excluding manual Dev Menu `"Go to home"` taps or AuthActivity) **only when a fresh Android process starts** (`DevLauncherController.kt:103`: `override var mode = Mode.LAUNCHER`) and `handleIntent` (`lines 349-386`) either sees `intent.action != Intent.ACTION_MAIN` or fails `loadApp(lastOpenedApp.url)` (`lines 367-374`).
   - Reconnecting/clearing the host (`ensureHostWasCleared`, `lines 399-415`) destroys ReactHost, closing Metro's HMR/DevSupport WebSocket -> `"No apps connected"`.
5. **Confirmed Host Multi-Metro Condition:**
   - Host `Get-NetTCPConnection` + `Win32_Process` checks confirmed **two simultaneous Metro dev-client servers** running on this PC:
     - Port `8081` (`PID 21604`, `expo start --dev-client --clear`, started `6:57:18 PM`)
     - Port `8082` (`PID 10024`, `expo start --dev-client --clear`, started `8:20:55 PM`)
6. **Device Diagnostics Unavailable on Host (`NO_ADB`):**
   - Verified `adb` is not installed (`Get-Command adb` -> null) and no Android device is attached over USB, so `logcat`, `ApplicationExitInfo`, `tombstones`, and `dumpsys meminfo` could not be inspected directly.

### Hypotheses (Awaiting ADB `ApplicationExitInfo` / `logcat` Confirmation)
- **Primary Hypothesis — Android OS Background Process Kill (`lmkd`) on External OEM Camera Return/Transition:**
  - When Scan 3 opened the external OEM Camera (`MediaStore.ACTION_IMAGE_CAPTURE` via `ImagePickerModule.kt:69-83`), `com.nutriscan.app.dev` was backgrounded while holding Expo Dev Client debug UI + Hermes + `libonnxruntime.so` (`36.3 MB`) + the `16.88 MB` `.onnx` `Ort::Session` from Scans 1–2 (`enableCpuMemArena: false` reduces BFC arena growth, but `Ort::Session` weights & execution plan stay allocated until disposed).
  - External OEM Camera captures (`400 MB–1.2+ GB` ISP/HDR buffers) push total RAM past Android `lmkd` thresholds right around Scan 3's camera return (`background` -> brief `MainActivity` focus `active` / secondary transition `background`), killing `com.nutriscan.app.dev` (`SIGKILL`), wiping volatile `ImagePickerModule.pendingMediaPickingResult` (`line 134`), and triggering cold restart in `Mode.LAUNCHER` where non-`ACTION_MAIN` intent or `8081`/`8082` Metro manifest mismatch drops to the `"http://"` Dev Launcher screen.
- **Secondary Hypothesis — Unhandled Native C++ Exception / `MainActivity` Destruction:**
  - A native `SIGSEGV`/`SIGABRT` inside `libonnxruntime.so` (less likely because `INFERENCE_START` never started on Scan 3), camera vendor binder/ActivityResult handling, or `MainActivity` destruction + OS kill before `pendingMediaPickingResult` recovery would produce the exact same symptoms (no `DevLauncherErrorActivity`, silent drop to `Mode.LAUNCHER`).

---

## 2. Classification Summary

| Category | Assessment | Notes |
| --- | --- | --- |
| **Caught JS Error / Navigation Reset** | **Ruled Out** | Zero calls to DevLauncher/reload; `try/catch` guards intact; no JS error logged. |
| **Stage 2.49.2 PNG / Preprocessing** | **Ruled Out** | Scans 1 & 2 succeeded; Scan 3 terminated before `PICKER_RETURNED`. |
| **Picker Activity Lifecycle + OS Process Kill (`lmkd`)** | **Primary Suspect** | External OEM Camera RAM + backgrounded `com.nutriscan.app.dev` with cached `Ort::Session`; `pendingMediaPickingResult` lost on process kill. |
| **Native Crash (`SIGSEGV` / `SIGABRT`)** | **Possible (Unconfirmed)** | Requires `adb logcat` / tombstone / `ApplicationExitInfo` to distinguish from `lmkd`. |
| **Dev Client Connection / Multi-Metro** | **Confirmed Contributor** | Dual Metro instances (`8081` & `8082`) + `Mode.LAUNCHER` non-`ACTION_MAIN` / manifest-fetch fallback cause URL re-entry after restart. |

---

## 3. Files & Functions Involved

- [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js): `handleCapturePhoto` (`lines 198-250`), `useEffect` (`ImagePicker.getPendingResultAsync`, `lines 146-196`), `AppState` listener (`lines 148-153`).
- [foodRecognitionService.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js): `getOrCreateFoodSession` (`lines 366-426`), `recognizeFoodFromImageAsset` (`lines 700-885`), `cleanupTempImageFile` (`lines 580-614`).
- [App.js](file:///J:/Nutriscan/NutriScanApp/App.js): cold-start `PENDING_PHOTO_FLOW_KEY` restore (`lines 228-238`).
- Inspected Native Modules (Read-Only):
  - `node_modules/expo-image-picker/.../ImagePickerModule.kt` (`launchCameraAsync` `lines 69-83`, `pendingMediaPickingResult` `line 134`, `handleResultUponActivityDestruction` `lines 235-239`)
  - `node_modules/expo-image-picker/.../MediaHandler.kt` (`handleImage`, `RawImageExporter`)
  - `node_modules/expo-image-picker/.../contracts/CameraContract.kt` (`ACTION_IMAGE_CAPTURE`)
  - `node_modules/expo-dev-launcher/.../DevLauncherController.kt` (`Mode.LAUNCHER` `line 103`, `navigateToLauncher` `lines 267-278`, `handleIntent` `lines 290-387`)
  - `node_modules/expo-dev-launcher/.../DevLauncherUncaughtExceptionHandler.kt` (`lines 51-93`)
  - `node_modules/onnxruntime-react-native/lib/backend.ts` (`OnnxruntimeSessionHandler.dispose()`, `lines 148-150`)
  - `node_modules/expo-camera/build/CameraView.d.ts` (`CameraView.takePictureAsync`, `line 106` — already linked in `app.json:41`)

---

## 4. Commands for User to Collect Device Evidence (ADB Unavailable on Host)

If you connect the Android phone via USB with USB Debugging enabled (`platform-tools` / `adb`), run:

```powershell
# 1. Confirm device connection & PID
adb devices -l
adb shell pidof com.nutriscan.app.dev

# 2. Check OS process exit reasons (confirms lmkd REASON_LOW_MEMORY vs Crash)
adb shell dumpsys activity exit-info com.nutriscan.app.dev

# 3. Clear buffer, reproduce Scan 1..3, and capture filtered crash/LMK/DevLauncher logs
adb logcat -c
adb logcat -v time | findstr /I "nutriscan lmkd lowmemorykiller ActivityManager AndroidRuntime libc FATAL DevLauncher ReactNativeJS ImagePicker"

# 4. Check live memory footprint before Scan 1 vs after Scan 2
adb shell dumpsys meminfo com.nutriscan.app.dev
```

---

## 5. Safest Proposed Fix (JS-Only Possible — Zero APK Rebuild)

A **JS-only fix is sufficient** (`0` native Java/Gradle edits, `0` APK rebuilds required) because `expo-camera@~58.0.14` (`CameraView.takePictureAsync`) is **already compiled into the existing `NutriScan Dev` APK** (`app.json:41`, `package.json:11`):

1. **Proposed Fix A (Primary — In-App `CameraView` Capture Modal in `FoodRecognitionScreen.js`):**
   - Replace external `ImagePicker.launchCameraAsync` as the default **Take Photo** action with an in-app `<CameraView>` capture modal (`takePictureAsync({ quality: 1 })` + bounded `ImageManipulator` PNG `256px` downscale + immediate raw temp-file deletion), keeping **Gallery** (`ImagePicker.launchImageLibraryAsync`) and an optional **"System Camera"** fallback button.
   - **Why this fixes the root cause safely:**
     - `NutriScan Dev` stays in the **foreground (`oom_score_adj = 0`)** — Android `lmkd` never kills the visible foreground app.
     - No external heavyweight OEM Camera APK (`400–1200 MB`) is launched alongside `libonnxruntime.so`.
     - Eliminates `MainActivity` destruction, volatile `pendingMediaPickingResult` loss, and `background -> active -> background` picker transitions completely.
2. **Proposed Fix B (Complementary — Release Native `Ort::Session` When Leaving App):**
   - Export a safe `releaseFoodRecognitionSessionIfIdle()` helper in `foodRecognitionService.js` calling `session.release()` (`OnnxruntimeSessionHandler.dispose()`), invoked before launching external Gallery / System Camera (and optionally on sustained backgrounding), freeing native `.onnx` model & execution memory while external activities hold the foreground.
3. **Host Hygiene (Immediate, Zero Code Change):**
   - Close one of the two duplicate Metro processes (`8081` vs `8082`) so only **one** Metro dev server runs while testing.

---

## 6. Required Next Physical Phone Test (After Optional Logcat & Approved Fix)

1. Run **one** Metro server only, load updated JS, and repeat **10 consecutive in-app camera scans** (`Scan 1..10`) + **3 gallery scans** + **3 portrait/rotated scans**.
2. Confirm Metro prints complete `SCAN_START -> PICKER_RETURNED/CAPTURE -> IMAGE_CONVERSION (png 256x341) -> EXIF_ORIENTATION -> PREPROCESS_COMPLETE -> INFERENCE_COMPLETE -> SCAN_END` on all 10 scans with zero disconnects or Dev Launcher resets.

**Next Step:** Stopping here prior to editing code — please either share `adb shell dumpsys activity exit-info com.nutriscan.app.dev` / `logcat` output if available, or confirm approval to implement **Proposed JS Fix A + B** (without rebuilding an APK).
