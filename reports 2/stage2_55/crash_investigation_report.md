# NutriScan — Critical Android Crash Investigation Report (Home & AI Scanner)

**Date:** `2026-12-08`  
**Scope:** Investigation and targeted stabilization of recurring Android crashes involving the **Home screen**, **AI Food Scanner** (`FoodRecognitionScreen.js`, `InAppFoodCameraModal.js`), and **Barcode ↔ AI Scanner** navigation flows (**A–H**), without changing UI layout/navigation, ONNX model/thresholds, NOVA logic, backend APIs, or native APK dependencies.  
**Pre-Edit Timestamped Backup:** `J:\Nutriscan\backups\stage2_55_crash_fix_pre_edit_20261208` (`App.js`, `FoodRecognitionScreen.js`, `InAppFoodCameraModal.js`, `inAppCameraController.js`). All previous backups remain preserved.

---

## 1. Environment & Device Log Inspection

- **ADB / Physical Device Logcat Check:** Checked `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`, `C:\Android\Sdk\platform-tools\adb.exe`, and `C:\platform-tools\adb.exe` — **`NO_ADB_FOUND`**, and no USB-connected Android device is present on this workstation. Therefore, live Android `adb logcat -b crash`, native C++ tombstones, and `dumpsys meminfo` could **not** be captured directly here.
- **Native Bridge & App Code Forensic Inspection Conducted:** Inspected `App.js`, `src/screens/FoodRecognitionScreen.js`, `src/components/InAppFoodCameraModal.js`, `src/utils/inAppCameraController.js`, `src/utils/group2UiHelpers.js`, `src/services/foodRecognitionService.js`, `node_modules/expo-camera/android/src/main/java/expo/modules/camera/ExpoCameraView.kt`, `CameraViewModule.kt`, `node_modules/expo-modules-core` (`PermissionsHook.js`, `ViewManagerWrapperDelegate.kt`, `KModuleEventEmitterWrapper.kt`), and `node_modules/onnxruntime-react-native/cpp/InferenceSessionHostObject.cpp`.

---

## 2. Exact Verified Root Causes & Contributing Defects Found

1. **Undefined `openFoodRecognition()` Fatal `ReferenceError` (`App.js`):**
   - **Evidence:** `App.js` invoked `openFoodRecognition()` in `HealthProfileScreen` (`onNavigateTab`, `tab === "scan"`) and `ReportsScreen` (`onNavigateTab`, `tab === "scan"`), yet `openFoodRecognition` was **never defined anywhere** in `App.js`.
   - **Impact:** Tapping **Scan** in the bottom navigation bar from Profile or Reports immediately threw an uncaught JS `ReferenceError`, hard-crashing the app.

2. **Native CameraX (`ExpoCameraView.kt`) Unbind/Rebind Contention & Zero-Cooldown View Swaps Across Inline AI Camera, Modal Camera, and Barcode Scanner (`FoodRecognitionScreen.js`, `InAppFoodCameraModal.js`, `App.js`, `ExpoCameraView.kt`):**
   - **Evidence in `ExpoCameraView.kt`:** `configureAndBindCamera()` (`lines 470-562`) asynchronously awaits `ProcessCameraProvider.awaitInstance(context)`, calls `cameraProvider.unbindAll()`, binds `bindToLifecycle(currentActivity, ...)`, and attaches an observer via `cameraInfo.cameraState.observe(currentActivity)` (`line 689`) without removing it in `cleanupCamera()` (`line 897`, which cancels `scope` and calls `cameraProvider?.unbindAll()`).
   - **JS/RN Race Conditions Hitting CameraX:**
     - **Same-frame Inline → Modal `CameraView` Overlap (`FoodRecognitionScreen.js`):** Tapping **📷 Take Photo** before `inlineCameraReady` settled (e.g., right after Home → AI Scan, background resume, or permission grant) fell through to `setInAppCameraOpen(true)`, unmounting the inline `<CameraView>` and mounting `InAppFoodCameraModal`'s `<CameraView>` in the exact same commit (`0 ms` CameraX teardown gap).
     - **Uncoordinated Cross-Screen Cooldown (`Flows B, D, E, F`):** `App.js` (Barcode) and `FoodRecognitionScreen.js` (AI) previously tracked separate local `180 ms` timers with no shared teardown timestamp when unmounting to `Home` (`goHome()`), toggling `AppState`, or switching modes, nor did inline AI `<CameraView>` or `InAppFoodCameraModal` `<CameraView>` pass a session `key` prop on retries/remounts. Furthermore, `App.js` did not pause/unmount Barcode `<CameraView>` on `AppState` background transitions (`Flow F`).

3. **Missing Android Hardware Back Handling (`BackHandler`) on State-Driven Router (`App.js`):**
   - **Evidence:** `App.js` manages all screens via React state (`screen`), and previously had **no** `BackHandler.addEventListener("hardwareBackPress", ...)` anywhere in `App.js` (only `InAppFoodCameraModal.js` handled hardware Back).
   - **Impact:** Pressing Android's hardware/gesture Back button on **AI Food Scan** (`Home → AI Scan → Back`), **Barcode Scan**, **Food Details**, **History**, **Profile**, or **Settings** exited `MainActivity` back to the Android launcher instead of returning inside the app.

4. **Post-Unmount Async State Writes, Stale Permission State on Settings Return (`Flow G`), & Unbounded Render Crash Recovery:**
   - **Evidence:** Inside `FoodRecognitionScreen.js:processAsset`, awaiting `replaceActivePreviewUri(...)` lacked a follow-up `if (!mountedRef.current)` guard before calling `setSelectedImage` / `setResult` / `setSourceKind` and cleaning up orphan preview files if unmounted mid-await.
   - Inside `FoodRecognitionScreen.js`, returning from Android App Settings (`AppState` `"active"`) never called `getCameraPermission()` (`useCameraPermissions()` 3rd tuple element), and denied-permanently (`canAskAgain === false`) state offered no Settings/Re-check controls.
   - `App.js` root `<App />` had no React `ErrorBoundary`, allowing any uncaught component render exception to force-close the app rather than offering safe Home recovery.

---

## 3. Exact Files Modified & Targeted Fixes Implemented

| File | Changes Made |
| :--- | :--- |
| [inAppCameraController.js](file:///J:/Nutriscan/NutriScanApp/src/utils/inAppCameraController.js) | Added shared CameraX teardown tracker: `CAMERA_TEARDOWN_COOLDOWN_MS = 240`, `recordCameraSessionUnmounted()`, `computeCameraMountDelayMs()`, and `resetCameraSessionCooldownForTests()`. |
| [InAppFoodCameraModal.js](file:///J:/Nutriscan/NutriScanApp/src/components/InAppFoodCameraModal.js) | Gated modal `<CameraView>` mounting on `modalCameraMountReady` (`computeCameraMountDelayMs({ minDelayMs: 180 })`), added unique `key={`modal-ai-cam-${scanId || 0}-${cameraSessionKey}`}`, recorded teardown via `recordCameraSessionUnmounted()` on close/capture/unmount, and guarded post-async state setters with `mountedRef.current`. |
| [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js) | Used `computeCameraMountDelayMs` + `recordCameraSessionUnmounted` across inline camera mount, `AppState` background/foreground, mode switch, Back/Tab exits (`prepareNavigationExit`), and unmount; added unique `key={`inline-ai-cam-${inlineCameraSessionKey}`}`; blocked premature dual-`CameraView` modal spawn while inline camera is warming (`CAMERA_WARMING_WAIT`); added `if (!mountedRef.current)` check after `replaceActivePreviewUri`; added `getCameraPermission()` sync on `AppState` resume + **Open Settings** / **Retry Check** buttons when `canAskAgain === false`; bumped `inlineCameraSessionKey` on **Retry Camera** and `onMountError`. |
| [App.js](file:///J:/Nutriscan/NutriScanApp/App.js) | Defined missing `openFoodRecognition()` and wired it into Home CTA, Food History, Profile, and Reports; added shared `recordCameraSessionUnmounted()` & `computeCameraMountDelayMs()` + `AppState` background gating (`scannerAppForeground`) for Barcode `<CameraView>`; registered top-level `BackHandler` routing back safely inside the app (`home` exits cleanly); wrapped `<NutriScanContent />` in `NutriScanErrorBoundary` with `"Return to Home"` recovery. |
| [stage2_55_crash_investigation.test.mjs](file:///J:/Nutriscan/NutriScanApp/tests/stage2_55_crash_investigation.test.mjs) | Added 4 automated tests verifying `openFoodRecognition`, 10x shared CameraX teardown cooldown timing, `BackHandler` / foreground gating / `NutriScanErrorBoundary`, and `FoodRecognitionScreen` / `InAppFoodCameraModal` safety guards. |

---

## 4. Safeguards & APK Assessment

- **Preserved Architecture & Models:** `App.js` state-driven router, 4-tab bottom navigation (`Home`, `Scan`, `Daily Nutrition`, `Profile`), official NutriScan logo, Light/Dark themes, Stage 2.54 Group 1–5 UI parity (`stage2_54_*` assertions verified), MobileNetV3 ONNX model/classes/thresholds, NOVA classification, offline `8,773`-record DB, and FastAPI backend schemas remain **unchanged**.
- **Is an APK Rebuild Required?** **No** for these JavaScript lifecycle, navigation, cooldown, permission-refresh, BackHandler, and ErrorBoundary fixes (all native APIs used are already compiled into `com.nutriscan.app.dev`). Note only if a low-level CameraX OEM crash persists inside `ExpoCameraView.kt` (such as `observeCameraState` observer accumulation across 10+ mounts), capturing `adb logcat` from the device will be necessary before deciding whether a native patch + EAS APK rebuild is warranted.

---

## 5. Verification Results (All Run After Final Edit)

| Verification Command | Result |
| :--- | :--- |
| `node --check src\utils\inAppCameraController.js` | **PASS** (exit `0`) |
| `node --test tests\*.test.mjs` (`J:\Nutriscan\NutriScanApp`, all test files) | **177 / 177 PASS** (`0` fail, `0` skipped, `0` cancelled; duration `30255.6376 ms`) |
| `node node_modules\expo\bin\cli export --platform android --dev --clear` | **PASS** (exit `0`, **843 modules** bundled in `16360 ms`, `_expo/static/js/android/index-d41d8cd98f00b204e9800998ecf8427e.js` `9.8 MB`, ONNX `17 MB` + logo `1 MB` intact) |
| Physical Android Device Verification (Flows **A–H**) | **PENDING USER DEVICE TEST** (no ADB/device connected here) |

---

## 6. Physical Android Device Retest Checklist (With Logs if Any Issue Persists)

Reload Metro JS (`r` or reopen Expo Dev Client on `com.nutriscan.app.dev`) and test Flows **A–H**:
1. **Flow A:** Launch app → Home → **📷 Recognize Indian Dish** → confirm smooth live preview without crash.
2. **Flow B:** Home → AI Scan → tap **← Back** (and also test Android hardware Back) → confirm clean return to Home without exiting the app.
3. **Flow C:** Home → AI Scan → **📷 Take Photo** (plus **🖼 Gallery**) → Recognition Result → tap **← Back** → Home.
4. **Flow D:** Home → **Scan a Product** (Barcode Scan) → **AI Food Scan** tab → **← Back** → Home; also open **Profile → Scan** and **Reports → Scan**.
5. **Flow E:** Repeat **Home → AI Food Scan → Back → Home** **10 consecutive times**, including rapid taps right as preview starts loading.
6. **Flow F:** Background Android (Home button / switch app) while AI Scan or Barcode Scan camera is initializing, then return to NutriScan.
7. **Flow G:** Deny Camera permission → tap **📷 Take Photo** / **🖼 Gallery**, and test **Don't ask again → Open Settings → grant permission → return to app** to confirm automatic recovery.

**If any crash still reproduces on physical Android:** connect the phone via USB Debugging or keep Metro running and share either the **Expo/Metro redbox/console output** (`[NutriScan FoodScan]` / `[NutriScan ErrorBoundary]`) or **`adb logcat -d -b crash` + last 150 lines of `adb logcat -d *:E`** so the exact Android native frame is pinpointed before touching native files.
