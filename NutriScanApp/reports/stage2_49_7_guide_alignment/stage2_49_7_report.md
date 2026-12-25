# NutriScan Stage 2.49.7 — Camera Guide Alignment & Image Consistency Report

**Status:** **NEEDS REVIEW** (Guide centering, exact guide-to-image coordinate mapping, intermediate guide cropping, preview card fix, 84/84 automated Node tests, and Android Metro bundle export passed; physical Android phone verification is pending user test.)

---

## 1. Root Cause Analysis

1. **Green Guide Positioning inside Camera Preview:**
   - In Stage 2.49.6, `guideBox` used flex centering inside `guideOverlay` without locking explicit pixel coordinates (`left`, `top`, `width`, `height`) to the measured `previewBounds` of `<CameraView>`.
   - Computing explicit integer bounds `computeCenteredGuideRect(previewBounds.width, previewBounds.height)` places `guideBox` at exact `(x = Math.round((w - side) / 2), y = Math.round((h - side) / 2))` relative only to the actual `<CameraView>` viewport (not screen height), guaranteeing horizontal & vertical centering (`<= 1 px` rounding tolerance) and decoupling pill placement cleanly inside `guideBox`.

2. **Mismatch Between Green Square Guide, Captured `3072 × 4096` Photo, and Preview Card:**
   - **Capture vs Preview Scale Transform:** `ResolveTakenPicture.kt` returns the upright oriented photo (`3072 × 4096` portrait or `4096 × 3072` landscape). Because `<CameraView>` has no `ratio` prop, `ExpoCameraView.kt` / Android CameraX `PreviewView` uses `ScaleType.FILL_CENTER` (`scale = Math.max(vw / iw, vh / ih)`, centered offset). Thus only the inner square corresponding to `guideRect` inside that `FILL_CENTER` projection represents the dish region framed inside the green box.
   - **Preview Card Cropping (`FoodRecognitionScreen.js`):** Previously, the Recognize Dish `<Image>` used fixed `style={{ width: "100%", height: 220 }}` with `resizeMode="cover"`. On a portrait capture/PNG (`256 × 341`), `width: 100%, height: 220` (~`1.57:1` landscape box) cropped top & bottom off the image while labeling it `3072 × 4096 px`.

---

## 2. Implemented Changes (Image Cropping Implemented — Original Preserved)

**Was image cropping implemented?** **Yes.** Exact `FILL_CENTER` guide-to-image coordinate mapping and memory-safe intermediate guide cropping were implemented, while preserving the original captured image (`originalAsset.uri`).

### 2.1 `src/utils/inAppCameraController.js`
- Added `computeCenteredGuideRect(previewWidth, previewHeight)` to compute exact `{ x, y, width, height }` centered inside the measured `<CameraView>` dimensions.
- Added `mapGuideRectToImageCrop({ previewWidth, previewHeight, guideRect, imageWidth, imageHeight, scaleMode = "cover" })` implementing the exact inverse of Android CameraX `PreviewView.ScaleType.FILL_CENTER` (`scale = Math.max(vw / iw, vh / ih)`, centered offsets `(vw - iw * scale) / 2`, `(vh - ih * scale) / 2`), returning clamped image coordinates `{ originX, originY, width, height }` plus normalized fractions `{ leftFrac, topFrac, widthFrac, heightFrac }`. Returns `null` cleanly if exact mapping cannot be established.
- Added `attachGuideCropMetadataToAsset(asset, previewBounds)` to attach `previewBounds`, `guideRect`, and `guideCropRect` without modifying `takePictureAsync` capture settings (`quality: 1, base64: false, exif: false, shutterSound: false`).

### 2.2 `src/components/InAppFoodCameraModal.js`
- Uses `computeCenteredGuideRect(previewBounds.width, previewBounds.height)` so the green rounded square (`guideBox`) is positioned explicitly inside `<CameraView>` (`{ left: guideRect.x, top: guideRect.y, width: guideRect.width, height: guideRect.height }`) with the translucent `"CENTER DISH IN FRAME"` pill anchored inside its bottom edge.
- Attaches `previewBounds`, `guideRect`, and `guideCropRect` via `attachGuideCropMetadataToAsset(outcome.asset, previewBounds)` upon capture.

### 2.3 `src/services/foodRecognitionService.js`
- Updated `manipulateWithContextApi` and `recognizeFoodFromImageAsset` to validate `imageAsset.guideCropRect` via `normalizeValidGuideCropRect`.
- When valid (in-app camera capture), decodes the image within bounded RAM (`guideDecodeMax <= 1536`), applies `.crop({ originX, originY, width: finalCropW, height: finalCropH })` at scaled decoded bitmap coordinates, resizes `1:1` cleanly to `256 × 256` (`RESIZE_SHORT_EDGE`), and saves a lossless **intermediate PNG** (`previewAsset` with `guideCropped: true`, `cropRect`).
- Feeds that exact intermediate PNG to MobileNetV3 ONNX (`recognizeFoodFromJpegBytes`) AND returns it as `previewAsset` alongside preserved `originalAsset: { uri: validAsset.uri, width: srcW, height: srcH }`.
- When `guideCropRect` is absent (Gallery upload or pending recovery), leaves the existing full-frame preprocessing path completely untouched.

### 2.4 `src/screens/FoodRecognitionScreen.js`
- Tracks `activeOriginalUriRef` alongside `activePreviewUriRef` so the original uncropped capture (`selectedImage.originalUri` / `result.originalAsset.uri`) remains preserved on disk during the active scan and is only cleaned up on scan replacement, Clear, or screen unmount (preventing unbounded cache growth).
- Updated the Recognize Dish preview `<Image>` to use dynamic `aspectRatio: selectedImage.width / selectedImage.height` (which is `1:1` for guide-cropped scans and natural photo aspect for Gallery) with `resizeMode="contain"` and `maxHeight: 340`, eliminating cover cropping and image stretching.
- Updated metadata text below preview (`Source: Camera Guide Frame`, `Guide 256×256 · Raw 3072×4096`).

---

## 3. Preservation Verified

- MobileNetV3-Large ONNX model, SHA-256, 15 `MODEL_CLASSES`, confidence/margin thresholds, PNG/EXIF math, NOVA logic, `indianFoodsCore.json`, manual food entry, Gallery upload, Cancel, hardware Back, and permissions: **Unchanged**.
- No APK rebuild, no native code edits.

---

## 4. Automated Test & Build Results (Observed After Final Edit)

1. **Full Node Test Suite (`node --test tests\*.test.mjs`):**
   - **84 tests ran, 84 passed, 0 failed, 0 skipped, 0 cancelled** (`16,915.53 ms`), including all 4 new tests in `tests/stage2_49_7_guide_alignment.test.mjs` covering:
     - Portrait & landscape `computeCenteredGuideRect` symmetry (`<= 1 px`).
     - Portrait (`393×620` -> `3072×4096`) & landscape (`680×320` -> `4096×3072`) `mapGuideRectToImageCrop` accuracy + invalid-bound guard.
     - End-to-end bounded intermediate `.crop()` + `.resize(256)` + PNG save + preserved `originalAsset` + zero native ref leaks with `onnxruntime-node`.
     - Screen/modal UI & preview `resizeMode="contain"` contracts.
2. **Android Metro Bundle Export (`node node_modules\expo\bin\cli export --platform android --output-dir ... --dev`):**
   - Exited `0` (`Android Bundled 8722ms index.js (824 modules)`, bundle `index-d41d8cd98f00b204e9800998ecf8427e.js` `5.7MB`).

---

## 5. Physical Phone Test Checklist (Pending User Verification)

Reload the JS bundle on Metro (`http://10.72.22.198:8081`) in `NutriScan Dev` and verify:
1. Green square guide sits symmetrically centered (left/right & top/bottom) inside the live camera preview.
2. Snap a dish centered in the green square; verify the Recognize Dish preview displays the **exact square region** framed inside the green box (no banner cropping/stretching) with `Source: Camera Guide Frame` and accurate `Guide 256×256 · Raw 3072×4096` metadata.
3. Verify Gallery upload, Cancel, hardware Back, prediction accuracy, and 3+ consecutive scans without Dev Launcher disconnect.
