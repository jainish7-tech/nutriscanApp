# NutriScan — Stage 2.54 Group 2 Scanner UI Bug Fix Report

**Stage:** Stage 2.54 Phase 2, Group 2 (Scanner UI Layout & Consistency Fix)  
**Pre-Edit Backup:** `J:\Nutriscan\backups\stage2_54_group2_scanner_fix_pre_edit_20261208`  
**Automated Tests:** `140 / 140` passed (`0` failed, `0` skipped)  
**Metro Android Bundle:** `841` modules compiled cleanly (`9526 ms`)  
**Physical Android Testing:** **Pending user device verification** (not claimed as physically tested)

---

## 1. Root Causes Identified From Android Reference Screenshots

1. **Barcode Scan Camera Preview & Frame Overlap:**
   - In [App.js](file:///J:/Nutriscan/NutriScanApp/App.js), `<CameraView>` rendered with `style={{ flex: 1 }}` without measured `onLayout` bounds (`width` / `height`), causing Android CameraX to letterbox to ~4:3 height at the top of the card while leaving an unfilled black strip below it.
   - The instruction pill (`"Place the product barcode inside the frame"`) sat at `bottom: 16` inside the same overlay box where the corner brackets extended downward, overlapping the bottom green corner markers.
2. **AI Food Scan Blank Space & Control Placement:**
   - In [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js), the idle AI Food Scan view rendered a short capture card inside a `theme.bg` `ScrollView` below the `theme.heroCard` header, leaving ~50% empty light/dark space above `BottomNavBar` and placing `"Take Photo"` / `"Gallery"` higher up at mid-screen height.
3. **Floating Gear Overlay Finding (Honest Inspection):**
   - No NutriScan source file in JS renders a floating settings gear on scanner screens (`⚙` only appears inside Home, Health Profile, and Diary Goal Editor controls). The circular blue/translucent grey gear pinned at mid-right edge in the exact same screen position across both screenshots is an external Android system / device-side floating overlay rather than a NutriScan JS control.
   - Moving `"Take Photo"` and `"Gallery"` down to the anchored bottom action bar directly above `BottomNavBar` (symmetric with `"Enter Barcode Manually"` in Barcode Scan) keeps all interactive scanner buttons clear of the mid-right screen region while eliminating dead vertical whitespace.
4. **Dark Mode Header Logo Contrast & Shared Chrome:**
   - Extracted [UnifiedScannerHeader](file:///J:/Nutriscan/NutriScanApp/src/components/UiPrimitives.js) and replaced hardcoded `#FFFFFF` logo pill styling with theme tokens (`theme.surface` + `theme.border`) so both Light and Dark themes preserve clear contrast around `NutriScanLogo`.

---

## 2. Changed Files

| File | Summary of Changes |
| :--- | :--- |
| `src/utils/group2UiHelpers.js` | Added `computeBarcodeCameraFrameRect(previewWidth, previewHeight)` for proportional, non-overlapping barcode box dimensions and instruction pill spacing across compact and tall Android screen sizes. |
| `src/components/UiPrimitives.js` | Added shared `UnifiedScannerHeader` (using `NutriScanLogo`, `ScannerModeTabs`, `Tips`/status action, theme-token logo pill, `"Food Scanner"` heading/subtitle) used identically across AI Food Scan and Barcode Scan. |
| `App.js` | Measured barcode preview bounds with `onLayout` (`barcodePreviewBounds`), applied explicit `{ position: "absolute", top: 0, left: 0, width, height }` sizing to `<CameraView key={\`barcode-cam-${scannerSessionKey}\`}>` (matching `InAppFoodCameraModal`), centered the rectangular frame cleanly above `"Place the product barcode inside the frame"` with `gap: barcodeFrameRect.pillGap`, and switched header to `UnifiedScannerHeader`. Camera permissions, `InAppFoodCameraModal`, lookup, Stage 2.53 Retry buttons, and NOVA remain unchanged. |
| `src/screens/FoodRecognitionScreen.js` | Split `isIdleScannerView` (`!result && !analyzing && !selectedImage && !errorMsg`) into a clean non-scrolling `flex: 1` Forest container (`theme.heroCard`) with `UnifiedScannerHeader`, a full-height responsive viewfinder card (`On-Device Dish Recognition`), and an anchored bottom `"📷 Take Photo"` / `"🖼 Gallery"` bar matching `"Enter Barcode Manually"` above `BottomNavBar`. Preserved scrollable results/analysis/error views cleanly without modifying ONNX, classes, thresholds, or camera capture logic. |
| `tests/stage2_54_group2_core_ui.test.mjs` | Updated unified header assertion for `UnifiedScannerHeader`. |
| `tests/stage2_54_group2_scanner_ui_fix.test.mjs` | Added 4 automated tests verifying `computeBarcodeCameraFrameRect`, `UnifiedScannerHeader` Light/Dark contrast tokens, measured full-bleed `CameraView` bounds & pill spacing, and full-height idle AI Food Scan layout with bottom-anchored actions. |

---

## 3. Verification Results

- **Focused Group 2 & Scanner UI tests:** `node --test tests\stage2_54_group2_scanner_ui_fix.test.mjs tests\stage2_54_group2_core_ui.test.mjs` — **10/10 passed**
- **Complete automated test suite:** `node --test tests\*.test.mjs` — **140/140 passed, 0 failed, 0 skipped**
- **Android Metro export (`node node_modules\expo\bin\cli export --platform android --output-dir ... --dev --clear`):** Passed cleanly in `9526 ms` (`841` modules, bundled `food_recognition_v2_mobilenetv3.onnx` and `nutriscan_official_logo.png`)

---

## 4. Remaining Physical Android Checks (User Device Verification Needed)

1. **AI Food Scan (Light & Dark Modes):**
   - Confirm no blank whitespace remains above `BottomNavBar`, `"Place your food inside the frame"` sits cleanly centered inside the green viewfinder, `"Take Photo"` and `"Gallery"` sit aligned at the bottom above `BottomNavBar` (clear of any mid-right OS/device floating overlay), and tapping both launches the working camera/gallery pipeline cleanly.
2. **Barcode Scan (Light & Dark Modes):**
   - Confirm the live `<CameraView>` fills 100% of the rounded preview card with no bottom black strip, the rectangular green corner frame sits centered in the camera preview with `"Place the product barcode inside the frame"` cleanly separated underneath it, and `"Enter Barcode Manually"` aligns symmetrically with the AI buttons above `BottomNavBar`.
3. **Header & Mode Switching:**
   - Switch rapidly between `AI Food Scan` and `Barcode Scan` on different screen sizes and Light/Dark themes; verify `Back`, `NutriScanLogo` pill, `Tips` / scan counter, and `BottomNavBar` stay visually identical with zero clipping or unintended scrolling.
