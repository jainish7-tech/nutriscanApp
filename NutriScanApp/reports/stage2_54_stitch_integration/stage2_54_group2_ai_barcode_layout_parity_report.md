# NutriScan — Stage 2.54 Group 2: AI Food Scan & Barcode Scan Layout Parity Report

**Stage:** Stage 2.54 Phase 2, Group 2 (AI Scanner Layout Matching Barcode Scanner)  
**Pre-Edit Backup:** `J:\Nutriscan\backups\stage2_54_group2_ai_barcode_parity_pre_edit_20261208`  
**Automated Tests:** `150 / 150` passed (`0` failed, `0` skipped)  
**Metro Android Bundle:** `841` modules compiled cleanly (`9976 ms`)  
**Physical Android Testing:** **Pending user device verification** (not claimed as physically tested)

---

## 1. Visual Structure Alignment

Both **AI Food Scan** (`FoodRecognitionScreen.js` idle scanner state) and **Barcode Scan** (`App.js` `screen === "scanner"`) now share the exact same full-bleed layout hierarchy:

| Region | Shared Structure | Barcode Scan Difference | AI Food Scan Difference |
| :--- | :--- | :--- | :--- |
| Outer Stage | `SafeAreaView` (`flex: 1, backgroundColor: theme.heroCard`), `StatusBar` `light-content` | Identical | Identical |
| Header | Shared `UnifiedScannerHeader` (`Back`, theme-aware `NutriScanLogo` pill, `Tips`, `"Food Scanner"`, `ScannerModeTabs`) | `activeMode="barcode"` | `activeMode="ai"` |
| Camera Preview Container | `flex: 1, marginHorizontal: 16, borderRadius: 18, overflow: "hidden", borderWidth: 1, borderColor: "rgba(255,255,255,0.16)", backgroundColor: "#0B1E15"`, `onLayout` bounds | `<CameraView key={\`barcode-cam-${scannerSessionKey}\`}>` (`width x height` full-bleed) | `<CameraView ref={inlineCameraRef}>` (`width x height` full-bleed), nested recognition card removed |
| Transparent Overlay | `position: "absolute", top: 0, left: 0, width, height, zIndex: 2, elevation: 2, overflow: "hidden", backgroundColor: "transparent"` | Rectangular barcode frame + interior green scan line + `"Place the product barcode inside the frame"` pill | Centered dish-framing corner brackets (no barcode scan line) + `"Place your food inside the frame"` + `"Center a single Indian dish in bright lighting."` below frame |
| Bottom Action Zone | `paddingHorizontal: 16, paddingTop: 10, paddingBottom: 10` (`minHeight: 48` controls) | `"⌨ Enter Barcode Manually"` | `"📷 Take Photo"` + `"🖼 Gallery"` side-by-side |
| Navigation Bar | Group 1 `BottomNavBar` (`Home`, `Scan` active, `Daily Nutrition`, `Profile`) | Identical | Identical |

---

## 2. Modified Files

| File | Summary of Changes |
| :--- | :--- |
| `src/utils/group2UiHelpers.js` | Added `computeAiCameraFrameRect(previewWidth, previewHeight)` mirroring `computeBarcodeCameraFrameRect` to compute centered square dish-framing bounds (`x, y, width, height, cornerSize, pillTop, instructionMaxWidth`) relative to the full-bleed preview area. |
| `src/screens/FoodRecognitionScreen.js` | Removed the nested `On-Device Dish Recognition` wrapper card in `isIdleScannerView`, matching Barcode Scan's exact `flex: 1, marginHorizontal: 16, borderRadius: 18` preview box dimensions and full-bleed `<CameraView>` overlay. Kept `"Place your food inside the frame"` + `"Center a single Indian dish in bright lighting."` readable cleanly over live video without any barcode horizontal line or solid green cover. Preserved inline capture (`inlineCaptureLockRef`), `attachGuideCropMetadataToAsset`, `InAppFoodCameraModal`, `Gallery`, permission UI, retry UI, and ONNX recognition intact. |
| `tests/stage2_54_group2_scanner_ui_fix.test.mjs` | Updated Group 2 AI idle container assertion to match full-bleed container styling. |
| `tests/stage2_54_group2_ai_scanner_layout_fix.test.mjs` | Updated AI overlay source assertions for `computeAiCameraFrameRect` and removal of nested card wrapper. |
| `tests/stage2_54_group2_ai_live_camera_preview.test.mjs` | Updated transparent overlay style check to match `overflow: "hidden"`. |
| `tests/stage2_54_group2_ai_barcode_layout_parity.test.mjs` | Added 2 tests verifying side-by-side AI & Barcode overlay centering, preview container style parity, matching bottom action padding, presence/absence of horizontal scan line, and full preservation. |

---

## 3. Verification Results

- **Complete automated test suite:** `node --test tests\*.test.mjs` — **150/150 passed, 0 failed, 0 skipped**
- **Android Metro export (`--platform android --dev --clear`):** Passed cleanly in `9976 ms` (`841` modules bundled, including `food_recognition_v2_mobilenetv3.onnx` and `nutriscan_official_logo.png`)

---

## 4. Remaining Physical Android Checks

1. Open **Scan** on your Android dev build and switch back and forth between **AI Food Scan** and **Barcode Scan** in both Light and Dark modes.
2. Verify both modes have the **exact same** large rounded full-width live camera preview box size, header placement, and bottom button alignment above `BottomNavBar` (with zero nested card shrinking the AI preview).
3. Verify **AI Food Scan** displays four emerald corner brackets cleanly centered, **no horizontal scanning line**, and readable translucent `"Place your food inside the frame"` + `"Center a single Indian dish in bright lighting."` pills below the dish frame with live video clearly visible behind everything.
4. Tap **📷 Take Photo** to capture straight from the live AI preview and run ONNX dish recognition, tap **🖼 Gallery** to test gallery dish recognition, and verify **Barcode Scan** + **Enter Barcode Manually** continue scanning and detecting barcodes smoothly with no black frames or freezes.
