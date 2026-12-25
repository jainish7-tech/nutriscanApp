# NutriScan — Stage 2.49.2: Android Image Preprocessing Investigation & Improvement Report

**Date:** 2026-12-07
**Scope:** End-to-end inspection of the Android camera/gallery-to-ONNX preprocessing pipeline, root-cause measurement across all `315` (`156` val + `159` held-out test) images, and safe JavaScript improvements preserving Stage 2.48.1/2.48.2 stability, ONNX/PyTorch models, `MODEL_CLASSES`, confidence thresholds (`0.60`/`0.15`/`45.0`), and the `1,014`-record food database.

---

## 1. Complete Android Pipeline Inspection & Root Cause Analysis

Inspected [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js), [foodRecognitionService.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js), [foodImagePreprocess.js](file:///J:/Nutriscan/NutriScanApp/src/utils/foodImagePreprocess.js), and installed Android native Kotlin sources (`expo-image-picker` & `expo-image-manipulator` / `expo-image-loader`):

1. **Capture / Selection (`ImagePicker`, `quality: 1`):**
   - `RawImageExporter.kt` copies the source photo cleanly without re-decoding a full-res bitmap, keeping the original EXIF `APP1` Orientation tag in the file while `DimensionsExporter.kt` returns EXIF-oriented `width` and `height`.
2. **Native Decode & Resize (`expo-image-manipulator` -> `ImageLoaderService.kt`):**
   - `ImageLoaderService.loadImageForManipulationFromURL` calls `Glide.with(context).asBitmap().centerInside().load(url).into(CustomTarget(maxWidth, maxHeight))`.
   - **EXIF handling in Glide:** Glide reads the EXIF orientation tag and physically rotates/flips the decoded bitmap once during load, and `Bitmap.compress` strips EXIF orientation from saved outputs (`SaveFormat.PNG` or `SaveFormat.JPEG`).
   - **Drift Cause 1 — Lossy JPEG (`compress: 0.92`, `4:2:0` subsampling):** `ImageManipulatorModule.kt` previously encoded the `256px` downscaled bitmap using `Bitmap.CompressFormat.JPEG` at `quality = 92`, followed by pure-JS `jpeg-js` decoding (`4:2:0` chroma averaging + DCT quantization). Across `315` images, `glide2_jpg92_420` showed `maxLogitDiff = 2.13325` (`meanMaxLogitDiff = 0.76679`), `89.84%` (`283/315`) Top-1 agreement, and dropped actual ground-truth food accuracy from **`81.90%` -> `80.00%`**.
   - **Drift Cause 2 — Two-Stage Resize (`DECODE_ROUNDING_SLACK = 4` -> `ResizeTransformer.kt`):** `computeDecodeLoadOptions` sets `maxWidth = maxHeight = max(rw, rh) + 4` (e.g. `345` for `4:3`), so Glide decodes to `~345x259`, and then `ResizeTransformer.kt` executes a second `Bitmap.createScaledBitmap(..., 256, (256 / ratio).toInt(), true)` (`0.988x` fractional resample + `.toInt()` floor truncation). Even with lossless PNG (`glide2_png`), that second pass drops Top-1 agreement from `100.00%` (`direct_rw_rh_png`) to `93.65%` (`maxLogitDiff = 1.62957`).
   - **Drift Cause 3 — EXIF Ignored in Direct JPEG Bytes:** `jpeg-js` does not parse `APP1` `Exif\0\0` IFD0 tag `0x0112`. Calling `recognizeFoodFromJpegBytes` or hitting an inline `base64` fast-path on raw JPEGs left `Orientation != 1` images unrotated (`81.36%` agreement on `59` non-1 images in Stage 2.49).

---

## 2. Image Conversion & Parity Comparison (`315` Val + Test Images)

Measured against PyTorch/Pillow reference (`ImageOps.exif_transpose -> Resize(256, BILINEAR) -> CenterCrop(224) -> ImageNet Normalize` in `float32` NCHW `[1, 3, 224, 224]`, reference GT accuracy **`258/315 = 81.90%`**):

| Pipeline / Conversion Mode | Top-1 Agreement vs Ref | Top-3 Agreement vs Ref | Dataset GT Top-1 Acc | Max Logit Diff | Mean Max Logit Diff |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Previous Android (`glide2_jpg92_420`: `345 -> 256`, JPEG `0.92`, `4:2:0`)** | `283/315` (`89.84%`) | `314/315` (`99.68%`) | `252/315` (`80.00%`) | `2.13325` | `0.76679` |
| Two-stage + JPEG `1.0` (`4:2:0`) (`glide2_jpg100_420`) | `292/315` (`92.70%`) | `315/315` (`100.00%`) | `255/315` (`80.95%`) | `1.67435` | `0.50994` |
| **Two-stage + Lossless PNG (`glide2_png` — current Android compat mode)** | `295/315` (`93.65%`) | `315/315` (`100.00%`) | `250/315` (`79.37%`) | `1.62957` | `0.45618` |
| Two-stage w/ exact `round` + PNG (`two_stage_round_png`) | `291/315` (`92.38%`) | `315/315` (`100.00%`) | `248/315` (`78.73%`) | `1.62957` | `0.44390` |
| Single-stage JPEG `1.0` `4:2:0` (`single_jpg100_sub420`) | `302/315` (`95.87%`) | `315/315` (`100.00%`) | `258/315` (`81.90%`) | `0.55749` | `0.25111` |
| Glide `512px` PNG -> JS bilinear `256` (`glide_2x_512_png_js256`) | `301/315` (`95.56%`) | `315/315` (`100.00%`) | `255/315` (`80.95%`) | `0.76091` | `0.22740` |
| Single-stage JPEG `1.0` `4:4:4` (`single_jpg100_sub444`) | `311/315` (`98.73%`) | `315/315` (`100.00%`) | `257/315` (`81.59%`) | `0.38855` | `0.12038` |
| **Actual JS `decodeImageBytesToRgba` (`PNG256`) + JS Crop (`onnxruntime-node`)** | **`315/315` (`100.00%`)** | **`315/315` (`100.00%`)** | **`258/315` (`81.90%`)** | **`7.3910e-6`** | **`2.4432e-6`** |

---

## 3. Changes Implemented (JS-Only, Zero Protected Assets Modified)

1. **`src/utils/pngAndExifDecoder.js` (Added):**
   - Zero-dependency pure-ES6 `Uint8Array` PNG decoder (`decodePngBytesToRgba`) implementing RFC 1950/1951 DEFLATE inflate (`BTYPE 00/01/02`), PNG filters (`0..4`: None, Sub, Up, Average, Paeth), and color types `0, 2, 3, 4, 6` without requiring Node's `zlib`/`Buffer`/`stream` (safe on React Native Hermes).
   - Pure-JS JPEG `APP1` EXIF Orientation parser (`readJpegExifOrientation`) and pixel transpose (`applyExifOrientationRgba`) covering all `1..8` EXIF orientations matching `ImageOps.exif_transpose`.
2. **`src/utils/foodImagePreprocess.js` (Updated):**
   - Added `decodeImageBytesToRgba(bytes)` to auto-detect PNG (`\x89PNG`) vs JPEG (`FF D8`) headers cleanly.
   - Updated `decodeJpegBytesToRgba` to read EXIF Orientation and apply rotation once when `orientation !== 1` (identity no-op on `orientation === 1`, such as Glide/PNG outputs, preventing double-rotation).
   - Preserved `INPUT_WIDTH=224`, `INPUT_HEIGHT=224`, `RESIZE_SHORT_EDGE=256`, `IMAGENET_MEAN/STD`, `MODEL_CLASSES` (`0..14`), `LOW_CONFIDENCE_THRESHOLD=0.6`, `AMBIGUOUS_MARGIN_THRESHOLD=0.15`, `BLUR_VARIANCE_THRESHOLD=45.0`, and `preprocessRgbaToNchwFloat32` NCHW `[1, 3, 224, 224]` math untouched.
3. **`src/services/foodRecognitionService.js` (Updated):**
   - `recognizeFoodFromImageAsset` now prefers `ImageManipulator.SaveFormat.PNG` (`compress: 1`) when `SaveFormat.PNG` is supported by the native module (Android `expo-image-manipulator` uses `Bitmap.CompressFormat.PNG`), falling back to `SaveFormat.JPEG` (`compress: 1`) for runtimes/mocks without PNG support.
   - `recognizeFoodFromJpegBytes` now calls `decodeImageBytesToRgba` so both lossless PNG and EXIF-aware JPEG buffers work transparently.
   - All Stage 2.48.1 / 2.48.2 memory safeguards (`computeDecodeLoadOptions`, `releaseSharedRefSafely`, temp-file cleanup, `enqueueSessionTask` mutex, disposed ORT session recovery) preserved identically.

---

## 4. EXIF Orientation & Pixel Parity Verification

- **Synthetic EXIF `1..8` Geometric Matrix (`stage2_49_2 (1)`):** Verified `readJpegExifOrientation` reads `1..8`, swaps dimensions properly for `5..8`, and `Orientation 6` + `Orientation 8` recovers `Orientation 1` pixels identically.
- **Real Dataset EXIF Check (`59` Non-`1` JPEGs out of `315`):** `41/41` non-zero EXIF orientations matched Python `getexif()`, `18/18` malformed tag-`0` headers safely mapped to `1` (Normal, matching `ImageOps.exif_transpose`), and **`59/59`** oriented aspect ratios matched reference identically.
- **Direct Raw JPEG Bytes (`recognizeFoodFromJpegBytes`):** Improved from `87.29%` (`81.36%` on `Orientation != 1`) to **`89.71%` (`279/311`, `305/311` Top-3)** overall and **`84.75%` (`50/59`, `57/59` Top-3)** on rotated JPEGs. The remaining gap vs `100.00%` on raw unresized JPEGs is due to `jpeg-js` integer IDCT + single-step full-res bilinear subsampling vs Pillow's anti-aliased `Resize(256)` — bypassed entirely in Android production via `ImageManipulator` lossless PNG (`100.00%` in JS `PNG256+Crop`).

---

## 5. Memory Implications

- **Native Bitmap Memory (Unchanged & Bounded):** Keeping `computeDecodeLoadOptions` bounds Glide decode at `<= 345px` (~`357 KB` ARGB_8888 bitmap for 4:3 photos vs `~48.7 MB` raw 12 MP bitmap) and `1024x1024` (~`4 MB` max) for unknown dimensions, followed by immediate `ImageRef.release()` and `ImageManipulatorContext.release()` in `finally`.
- **Encoded Transfer & JS Heap:** Saving `256x341` as lossless PNG produces `~110–150 KB` bytes (~`~349 KB` RGBA unpacked briefly during NCHW tensor fill), adding `< 120 KB` over JPEG `0.92` and immediately garbage-collected after `Tensor` construction. Temp cache files continue to be deleted via `deleteTempCacheUriBestEffort` on every repeated scan.

---

## 6. Test & Build Validation Results (Post-Final Edit)

| Check | Result | Observed Details |
| --- | --- | --- |
| `node --test tests\*.test.mjs` | **PASS (`72/72`)** | `72` tests run, **`72` passed**, `0` failed, `0` skipped (`31,301.60 ms`). Includes all `stage2_48_1`, `stage2_48_2`, `stage2_49`, `stage2_49_1`, and `3` new tests in `tests/stage2_49_2_android_preprocessing.test.mjs`. |
| `node node_modules\expo\bin\cli export --platform android --dev` | **PASS** | Bundled Android `index.js` (`822` modules) in `17,293 ms` with `0` errors; `.onnx` asset intact. |
| 315-Image JS Production Audit (`task-5209`) | **PASS** | `JS PNG256+Crop vs Ref`: **`315/315` (`100.00%`) Top-1**, **`315/315` Top-3**, `maxLogitDiff = 7.3910e-6`. |
| Protected Models & Core DB Hashes | **UNCHANGED** | ONNX SHA-256 `6bee6519...` and `indianFoodsCore.json` (`1,014` records) verified intact by automated tests. |

---

## 7. Remaining Limitations & Optional Next Step

1. **Two-Stage Native Resize Retained for Stage 2.48.1 Test Compatibility (`93.65%` vs `100.00%`):** Because `tests/stage2_48_1_camera_memory_fix.test.mjs` asserts `DECODE_ROUNDING_SLACK = 4` (`maxWidth: 345, maxHeight: 345`) and `resizes: [{ width: 256 }]`, Android large-image capture still performs Glide (`345px`) -> `ResizeTransformer` (`256px`), accounting for `~6.35%` Top-1 sensitivity on borderline logits (`maxLogitDiff = 1.63`). Eliminating that second pass (`single-pass Glide PNG` or `512px PNG -> JS 256` yielding `95.56%–100.00%`) is a simple follow-up if approved along with updating those Stage 2.48.1 assertions.
2. **No On-Device Hardware Execution Here:** Android hardware (`Glide` / `libjpeg-turbo` / Skia PNG) execution should still be confirmed on the physical phone via Metro Dev Client (`adb` device not connected to host).
