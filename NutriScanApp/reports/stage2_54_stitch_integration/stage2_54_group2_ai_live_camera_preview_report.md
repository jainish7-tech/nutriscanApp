# NutriScan — Stage 2.54 Group 2: AI Food Scanner Transparent Live Camera Preview Report

**Stage:** Stage 2.54 Phase 2, Group 2 (AI Food Scan Transparent Live Camera Preview)  
**Pre-Edit Backup:** `J:\Nutriscan\backups\stage2_54_group2_ai_live_camera_pre_edit_20261208`  
**Automated Tests:** `148 / 148` passed (`0` failed, `0` skipped)  
**Metro Android Bundle:** `841` modules compiled cleanly (`9982 ms`)  
**Physical Android Testing:** **Pending user device verification** (not claimed as physically tested)

---

## 1. Root Cause & Implementation Details

1. **Previous Static Green Viewfinder:**
   - In `FoodRecognitionScreen.js`, the idle AI Food Scan viewfinder previously rendered a dark translucent green box (`rgba(11, 31, 22, 0.36)`) with static framing corners until `"Take Photo"` opened the full-screen `InAppFoodCameraModal`.
2. **Live Transparent `<CameraView>` Integration (`FoodRecognitionScreen.js`):**
   - Added inline live `<CameraView ref={inlineCameraRef} facing="back">` inside the existing rounded viewfinder (`overflow: "hidden"`, explicit `width: inlinePreviewBounds.width`, `height: inlinePreviewBounds.height` measured by `onLayout`, and no `ratio` prop so Android CameraX `PreviewView` crops smoothly without stretching).
   - Replaced any opaque fill over the feed with a completely transparent framing overlay (`zIndex: 2`, `elevation: 2`, `backgroundColor: "transparent"`), preserving all four emerald corner brackets (`#6EE7B7`), `"Place your food inside the frame"` translucent badge, and `"Center a single Indian dish in bright lighting."` subtext pill for legibility over live video.
   - Updated `"Take Photo"` (`handleOpenInAppCamera`) so when the inline live preview is active and ready (`shouldMountInlineCamera && inlineCameraReady && inlineCameraRef.current`), tapping **Take Photo** snaps directly from `inlineCameraRef` via `executeInAppCameraCapture({ cameraRef: inlineCameraRef, captureLockRef: inlineCaptureLockRef, ... })`, applies `attachGuideCropMetadataToAsset(outcome.asset, inlinePreviewBounds)` for accurate square dish cropping, and sends the photo directly through `processAsset(framedAsset, "camera", scanId)` -> MobileNetV3-Large ONNX recognition. `InAppFoodCameraModal` remains cleanly preserved for `"Retake Photo"` on results or inline fallback cases, and **Gallery** continues opening `ImagePicker.launchImageLibraryAsync`.

---

## 2. Camera Lifecycle & Single-Session Guarantees

- **Added pure guard `resolveInlineAiCameraMountState` in `src/utils/group2UiHelpers.js`:**
  - Mounts inline `<CameraView>` ONLY when `isIdleScannerView && appIsForeground && permissionGranted && !inAppCameraOpen && !pickerActive && handoffReady && !inlineMountError`.
  - Automatically unmounts inline `<CameraView>` on screen background (`AppState` change), gallery picker launch (`pickerActive`), analysis/result transitions (`!isIdleScannerView`), modal camera open (`inAppCameraOpen`), or mode switches (`handleSwitchModeToBarcode`).
- **Mutual Mode-Switch Debounce (`180 ms` handoff cooldown):**
  - `FoodRecognitionScreen.js` waits `180 ms` via `inlineCameraHandoffReady` before binding `CameraView` and clears `inlineCameraHandoffReady` + `inlineCameraReady` immediately when switching to Barcode Scan.
  - `App.js` adds matching `barcodeCameraMountReady` (`180 ms` debounce inside `screen === "scanner"`) so rapid mode switching between **AI Food Scan** and **Barcode Scan** guarantees the outgoing Android CameraX session unbinds cleanly before the incoming `<CameraView>` mounts — ensuring only **one** `CameraView` session controls the hardware camera at any time.
- **Permission & Error Handling:**
  - Automatically requests camera permission once on idle entry if undetermined (`canAskAgain !== false`) using `requestInAppCameraPermission`, renders an in-viewfinder `"Camera Permission Needed"` overlay + `"Allow Camera"` button if not granted, and renders `"Camera Preview Unavailable"` + `"Retry Camera"` if an inline mount error occurs. Gallery stays accessible at all times.

---

## 3. Files Changed

| File | Summary of Changes |
| :--- | :--- |
| `src/utils/group2UiHelpers.js` | Added pure lifecycle guard `resolveInlineAiCameraMountState(...)` enforcing single-camera mounting rules. |
| `FoodRecognitionScreen.js` | Added `CameraView` import, `StyleSheet` import, `inlineCameraRef` / `inlineCaptureLockRef`, `AppState` foreground listener, `180 ms` handoff cooldown, auto-permission prompt hook, inline capture path inside `handleOpenInAppCamera`, transparent viewfinder overlay over live `CameraView`, and permission/retry overlays. |
| `App.js` | Added `barcodeCameraMountReady` (`180 ms` debounce) inside `hasBarcodePreviewBounds` so Barcode Scan and AI Food Scan never overlap CameraX hardware acquisition during rapid tab switching. |
| `tests/stage2_54_group2_ai_live_camera_preview.test.mjs` | Added 3 tests verifying single-camera session gating, transparent live `CameraView` overlay, zero lock conflict (`inlineCaptureLockRef`), direct AI capture handoff, fallback preservation, and AI/Barcode CameraX handoff isolation. |

---

## 4. Verification Summary

- **Focused AI camera, lifecycle, gallery & scanner tests:** `node --test tests\stage2_54_group2_ai_live_camera_preview.test.mjs tests\stage2_49_5_in_app_camera.test.mjs tests\stage2_49_6_camera_ui_layout.test.mjs tests\stage2_54_group2_barcode_alignment_fix.test.mjs tests\stage2_54_group2_ai_scanner_layout_fix.test.mjs tests\stage2_54_group2_scanner_ui_fix.test.mjs tests\stage2_54_group2_core_ui.test.mjs` — **25/25 passed**
- **Complete automated test suite:** `node --test tests\*.test.mjs` — **148/148 passed, 0 failed, 0 skipped**
- **Android Metro export (`--platform android --dev --clear`):** Passed cleanly in `9982 ms` (`841` modules bundled, including `food_recognition_v2_mobilenetv3.onnx` and `nutriscan_official_logo.png`)

---

## 5. Limitations

- Live camera rendering, Android CameraX hardware handoff latency (`180 ms` cooldown), and visual appearance across real lighting/angles can only be verified visually on physical Android hardware (not emulatable in Node unit tests).

---

## 6. Physical Android Retest Instructions

1. Reload Metro on your Android dev build and open **Scan → AI Food Scan** (test in both Light and Dark themes).
2. Confirm the live camera feed appears inside the rounded viewfinder without stretching or a solid green cover, and that `"Place your food inside the frame"`, the supporting text, and all four emerald corners stay sharp and readable over different foods/surfaces.
3. Tap **📷 Take Photo** directly on **AI Food Scan** and confirm it snaps from the active preview, runs ONNX dish recognition, displays **Food Recognition Result**, and preserves serving previews & logging under `AI Scan`.
4. Tap **🖼 Gallery** and confirm picking a gallery dish photo runs ONNX recognition normally.
5. Rapidly switch back and forth between **AI Food Scan** and **Barcode Scan** tabs (plus background/foreground app transitions) to verify there are no black screens, frozen previews, or dual-camera initialization errors, and that barcode detection + **Enter Barcode Manually** continue working cleanly.
6. Test denying/granting Camera permission to verify the in-viewfinder **Allow Camera** prompt and **Gallery** fallback behave gracefully.
