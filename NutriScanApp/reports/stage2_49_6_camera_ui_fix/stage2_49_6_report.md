# NutriScan Stage 2.49.6 — In-App Camera UI Layout Fix Report

**Status:** **NEEDS REVIEW** (UI/layout fixes, 80/80 automated Node tests, and Android Metro bundle export passed; physical-device visual & interactive verification on the updated UI is pending manual user test.)

---

## 1. Root Cause Identified

Inspecting `src/components/InAppFoodCameraModal.js`, `src/screens/FoodRecognitionScreen.js`, `App.js` (`scanner` screen), `node_modules/expo-camera/android/src/main/java/expo/modules/camera/ExpoCameraView.kt`, and `node_modules/react-native-safe-area-context/lib/module/SafeAreaContext.js` identified the layout mechanisms causing the partial upper-screen camera preview and black lower background:

1. **Android `<Modal>` Dialog Window vs Main Activity Window:**
   - `InAppFoodCameraModal` previously mounted inside React Native's `<Modal animationType="slide">`, which creates a separate Android `Dialog` window outside `App.js`'s `<SafeAreaProvider>`.
   - `ExpoCameraView.kt` wraps CameraX `PreviewView` (`SurfaceView`) and measures `PreviewView`'s internal surface when its child view attaches (`onChildViewAdded`), using `EXACTLY` specs from `ExpoCameraView`'s `measuredWidth` / `measuredHeight`. Inside an animated `<Modal>` + `<SafeAreaView>` without stable pre-measured bounds, the native `SurfaceView` resolved only the upper portion of `previewWrap`, leaving the rest of `previewWrap`'s `#000000` background visible below it—while the centered `guideOverlay` (`...StyleSheet.absoluteFillObject`) rendered `guideBox` directly over that black region.
2. **Pre-Layout `CameraView` Mounting:**
   - Mounting `<CameraView style={{ flex: 1 }} />` before `previewWrap` completed Yoga layout left Android `PreviewView` sizing vulnerable to stale initial layout bounds.

---

## 2. Implemented Changes (JavaScript / UI-Only — Zero APK Rebuild)

### 2.1 `src/components/InAppFoodCameraModal.js`
- **Full-Screen In-Window View + Hardware Back Support:** Removed React Native `<Modal>` Dialog wrapper and rendered `InAppFoodCameraModal` directly as a full-screen view inside the main Activity window (`if (!visible) return null;`), preserving `CAMERA_MOUNT` / `CAMERA_UNMOUNT`, capture lock, and adding Android `BackHandler.addEventListener("hardwareBackPress", ...)` -> `handleClose("back_button")`.
- **Safe-Area Insets:** Reads real Activity insets from `SafeAreaInsetsContext` (with Android `StatusBar.currentHeight` fallback) to pad the dark green header below the status bar and the dark green bottom bar above system navigation buttons/gesture bar.
- **Measured Full-Area Camera Preview:** Attached `onLayout` on `previewWrap` (`flex: 1, width: "100%", position: "relative", overflow: "hidden"`) and mounts `<CameraView>` once `previewBounds.width > 0 && previewBounds.height > 0` with explicit `{ width: previewBounds.width, height: previewBounds.height }` (`position: "absolute", top: 0, left: 0`), with no `ratio` prop so Android CameraX `PreviewView` stays in `FILL_CENTER` mode from immediately below the header to immediately above the footer.
- **Transparent Scanning Frame & Pill:** `guideOverlay` (`...StyleSheet.absoluteFillObject`, `pointerEvents="none"`, `backgroundColor: "transparent"`, `zIndex: 2`) and `guideBox` (`backgroundColor: "transparent"`, rounded `#34D399` green border sized responsively via `computeCameraGuideBoxSize`) keep the live preview completely visible inside and outside the frame, with translucent `"CENTER DISH IN FRAME"` pill (`guidePill`).
- **Dark Green Header & Bottom Controls:** Styled header (`#0E281C`) with balanced 3-slot alignment (`← Cancel` left, `Capture Dish` centered, `Ready` status dot/pill right) and footer (`#0E281C`) with `Cancel` pill left, prominent circular green `SNAP` shutter button centered, and `Gallery` pill right.

### 2.2 `src/utils/inAppCameraController.js`
- Added pure helper `computeCameraGuideBoxSize(previewWidth, previewHeight)` (clamped between `180` and `320` based on `min(w * 0.76, h * 0.64)`) without modifying permission handling, `takePictureAsync` options (`quality: 1, base64: false, exif: false, shutterSound: false`), or `captureLockRef`.

### 2.3 `src/screens/FoodRecognitionScreen.js`
- When `inAppCameraOpen` is `true`, `FoodRecognitionScreen` returns `<InAppFoodCameraModal ... />` directly at root level (after all hooks, keeping state, `mountedRef`, and cached ONNX session intact without unmounting `FoodRecognitionScreen`).

### 2.4 `tests/stage2_49_6_camera_ui_layout.test.mjs`
- Added 3 UI/layout regression tests verifying `computeCameraGuideBoxSize` responsiveness, full-viewport transparent overlay/measured `CameraView` contracts, dark green chrome controls, and untouched capture/permission logic.

---

## 3. Strict Preservation Verified

- Camera permission flow (`requestInAppCameraPermission`, `useCameraPermissions`): **Unchanged**.
- `takePictureAsync` settings & synchronous `captureLockRef` lock: **Unchanged**.
- Image preprocessing, EXIF handling, PNG conversion, and `/cache/Camera/` cleanup: **Unchanged**.
- ONNX model, inference, confidence/margin thresholds, 15 `MODEL_CLASSES`, `indianFoodsCore.json`, and `foodRecognitionService.js`: **Unchanged**.
- Native files / `app.json` / APK: **Unchanged** (no APK rebuild).

---

## 4. Verification Results (Observed After Final Edit)

1. **Full Node Test Suite (`node --test tests\*.test.mjs`):**
   - **80 tests ran, 80 passed, 0 failed, 0 skipped, 0 cancelled** (`18,050.30 ms`), including all 3 Stage 2.49.6 tests, Stage 2.49.5 tests, and Stage 2.46–2.49.3 tests.
2. **Android Metro Bundle Export (`node node_modules\expo\bin\cli export --platform android --output-dir ... --dev`):**
   - Exited `0` (`Android Bundled 2592ms index.js (824 modules)`), producing `_expo/static/js/android/index-d41d8cd98f00b204e9800998ecf8427e.js (5.7MB)`.

---

## 5. Physical Device Test Checklist (Pending User Verification)

Reload the JS bundle in `NutriScan Dev` on Metro (`http://10.72.22.198:8081`) and check:
1. Header shows dark green chrome with `← Cancel` on left, `Capture Dish` centered, and `Ready` status on right, clear of the Android status bar.
2. Live camera preview fills the entire area between header and bottom controls with **no black bar underneath** and **no stretched image**.
3. Rounded green scanning frame and `"CENTER DISH IN FRAME"` pill float transparently over the live camera preview.
4. Bottom controls sit cleanly above the Android navigation bar with `Cancel` left, circular green `SNAP` centered, and `Gallery` right.
5. `SNAP`, `Gallery`, `Cancel`, hardware Back, and **3+ consecutive scans** recognize food accurately with no Dev Launcher fallback.
