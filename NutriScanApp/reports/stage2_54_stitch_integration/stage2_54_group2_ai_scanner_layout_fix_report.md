# NutriScan — Stage 2.54 Group 2: AI Food Scanner UI Layout Correction Report

**Stage:** Stage 2.54 Phase 2, Group 2 (AI Food Scan Viewfinder & Card Spacing Refinement)  
**Pre-Edit Backup:** `J:\Nutriscan\backups\stage2_54_group2_ai_scanner_layout_pre_edit_20261208`  
**Automated Tests:** `145 / 145` passed (`0` failed, `0` skipped)  
**Metro Android Bundle:** `841` modules compiled cleanly (`10523 ms`)  
**Physical Android Testing:** **Pending user device verification** (not claimed as physically tested)

---

## 1. Floating Android Overlay Verification

- Inspected `FoodRecognitionScreen.js`, `App.js`, `UiPrimitives.js`, `BottomNavBar.js`, and `InAppFoodCameraModal.js`.
- **Confirmed external:** No floating gear overlay button (`⚙`) is rendered on any scanner screen by NutriScan JS source (`⚙` exists solely as a static button inside Home Header, Health Profile, and Diary Goal Editor). The translucent/blue circular gear at the mid-right screen edge is an external Android system/device floating overlay.
- **Handling:** No fake gear button or Android system-overlay control was added. Instead, centered viewfinder instructions are bounded via `instructionMaxWidth` (`<= 236dp` centered inside the viewfinder) and `"📷 Take Photo"` / `"🖼 Gallery"` remain anchored cleanly at the bottom above `BottomNavBar` so important text and action controls sit clear of the mid-right overlay region without shifting the centered food frame off-center.

---

## 2. Changed Files & Implemented Layout Refinement

| File | Summary of Changes |
| :--- | :--- |
| `src/utils/group2UiHelpers.js` | Added `computeAiScannerViewfinderMetrics(screenWidth, screenHeight)` calculating proportional `viewfinderWidth` (`220–340dp`), `viewfinderHeight` (`148–220dp` scaled to screen aspect and height), `cardPaddingHorizontal`, `cardPaddingVertical`, `sectionGap` (`10dp` compact / `12dp` standard), `cornerSize` / `cornerInset`, and centered `instructionMaxWidth` (`176–236dp`). |
| `src/screens/FoodRecognitionScreen.js` | Updated `isIdleScannerView` to drive card padding, consistent vertical `gap: aiMetrics.sectionGap`, proportional centered viewfinder box (`maxWidth: aiMetrics.viewfinderWidth, height: aiMetrics.viewfinderHeight`), four crisp corner brackets (`aiMetrics.cornerSize`, `aiMetrics.cornerInset`), centered `"Place your food inside the frame"` pill, compact `"Center a single Indian dish in bright lighting."` subtext (`maxWidth: aiMetrics.instructionMaxWidth`), and a compact footer info strip (`"15 supported dishes • Runs locally via MobileNetV3-Large (224×224)"`), eliminating excessive internal blank gaps while keeping the card vertically balanced inside the `theme.heroCard` container and keeping `"📷 Take Photo"` / `"🖼 Gallery"` anchored cleanly above `BottomNavBar`. |
| `tests/stage2_54_group2_ai_scanner_layout_fix.test.mjs` | Added 2 tests verifying `computeAiScannerViewfinderMetrics` across compact (`320×568`), typical portrait (`393×851`), tall (`412×915`), tablet (`720×960`), and invalid inputs, centered text margins, proportional gap spacing, bottom CTA preservation, and absence of fake gear controls. |

---

## 3. Preserved Behavior

- `Take Photo` (`handleOpenInAppCamera`) and `Gallery` (`handlePickGallery`) launch the existing `InAppFoodCameraModal` and system picker flows unchanged.
- `App.js` Barcode Scan alignment, `CameraView` initialization, ONNX model inference, 15 supported dish classes, NOVA classifier, Light/Dark themes, and Group 1 `BottomNavBar` / branding remain untouched.
- No packages or native dependencies were added.

---

## 4. Verification Summary

- **Complete automated test suite:** `node --test tests\*.test.mjs` — **145/145 passed, 0 failed, 0 skipped**
- **Android Metro export (`--platform android --dev --clear`):** Passed cleanly in `10523 ms` (`841` modules bundled, including `food_recognition_v2_mobilenetv3.onnx` and `nutriscan_official_logo.png`)

---

## 5. Exact Physical Android Retest Instructions

1. Reload Metro on your Android dev build and open **Scan → AI Food Scan** (verify in both Light and Dark themes).
2. Confirm the `On-Device Dish Recognition` card has compact, balanced vertical rhythm with zero excessive blank voids above or below the viewfinder.
3. Verify the green dish viewfinder sits proportionally sized inside the card, all four emerald corner brackets are clearly visible, `"Place your food inside the frame"` sits centered, and the supporting instruction line sits cleanly beneath it without colliding with the corners or the mid-right floating system gear overlay.
4. Verify `"📷 Take Photo"` and `"🖼 Gallery"` stay crisp and aligned directly above `BottomNavBar`, and tap both to confirm camera capture and gallery picking still recognize dishes properly.
5. Toggle to **Barcode Scan** to confirm the barcode frame centering and scan line alignment remain intact.
