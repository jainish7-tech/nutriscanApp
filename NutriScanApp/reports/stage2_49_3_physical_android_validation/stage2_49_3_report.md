# NutriScan — Stage 2.49.3: Physical Android Recognition Validation Report

**Date:** 2026-12-07
**Overall Status:** **NEEDS REVIEW — Pre-Flight Verified; Awaiting Physical Android Phone Testing**
**Constraint Compliance:** No APK rebuilt or installed; no native Android code edited; no AI model retrained or modified; class mappings (`0..14`), confidence thresholds (`0.60`, `0.15`, `45.0`), protected datasets, and `indianFoodsCore.json` (`1,014` records) untouched.

---

## 1. Actual Android Pipeline Findings (Pre-Flight Code & Export Verification)

Inspected Stage 2.49.2/2.49.3 code in [FoodRecognitionScreen.js](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js), [foodRecognitionService.js](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js), [foodImagePreprocess.js](file:///J:/Nutriscan/NutriScanApp/src/utils/foodImagePreprocess.js), and [pngAndExifDecoder.js](file:///J:/Nutriscan/NutriScanApp/src/utils/pngAndExifDecoder.js):

1. **Lossless PNG Path Verified in Installed Expo SDK 58 Package:**
   - Verified `node_modules/expo-image-manipulator/build/ImageManipulator.types.js` exports `SaveFormat["PNG"] = "png"`, backed natively by `Bitmap.CompressFormat.PNG` (`ImageFormat.PNG` in `ImageManipulatorArguments.kt`).
   - `recognizeFoodFromImageAsset` resolves `targetSaveFormat = SaveFormat.PNG || SaveFormat.JPEG` with `compress = 1`. On Android dev client, `ImageManipulator` outputs a lossless `~256x341` (or `~341x256`) PNG (~`110–150 KB`) rather than lossy `0.92` JPEG.
   - `decodeImageBytesToRgba` detects PNG header `\x89PNG` and decodes via pure-ES6 `decodePngBytesToRgba` (`Uint8Array`-only, zero Node built-ins for Hermes compatibility).
2. **EXIF Orientation Applied Once:**
   - Native Android `Glide` (`ImageLoaderService.kt`) rotates the decoded bitmap internally and `Bitmap.compress(PNG)` emits an un-tagged pixel-oriented PNG (`EXIF_ORIENTATION` logs `format: "png", exifOrientation: 1, transposedInJs: false`).
   - Direct/inline raw JPEGs passing through `decodeJpegBytesToRgba` invoke `readJpegExifOrientation` + `applyExifOrientationRgba` (`transposedInJs: true` when `orientation != 1`).
3. **Temporary File Cleanup & Manual Selection Verified:**
   - `recognizeFoodFromImageAsset` deletes non-retained `ImageManipulator` temp PNG/JPEG files in `finally` (`PREPROCESS_CLEANUP`), while `FoodRecognitionScreen.replaceActivePreviewUri` deletes the raw `ImagePicker` cache copy and prior scan's preview URI on every new scan, `"Clear"`, or unmount.
   - Low-confidence (`< 60%`) and close-margin (`< 15%`) predictions stay unconfirmed (`isConfirmed = false`), exposing all `15` `MODEL_CLASSES` manual override pills, `"Search Full Indian Food Database"`, and Stage 2.49.1 safe DB/manual resolution (including `"Continue Manually Instead"` on errors).

---

## 2. Metro Diagnostic Logging Added (Privacy-Safe)

Updated `FoodRecognitionScreen.js` and `foodRecognitionService.js` (`MAX_DIAGNOSTIC_EVENTS = 140`) to stream structured, non-sensitive telemetry prefixed with `[NutriScan FoodScan]`:

| Diagnostic Phase | Source File | Logged Fields (No URIs, Pixels, Base64, or User Info) |
| --- | --- | --- |
| `SCAN_START` | `FoodRecognitionScreen.js` | `scanId`, `kind` (`camera` / `gallery`) |
| `PICKER_RETURNED` | `FoodRecognitionScreen.js` | `scanId`, `kind`, `width`, `height`, `fileSize` |
| `IMAGE_CONVERSION` | `foodRecognitionService.js` | `scanId`, `usedNativeManipulator`, `usedContextApi`, `requestedFormat`, `decodedFormat`, `compress`, `outputWidth`, `outputHeight`, `outputBytes`, `alreadyCropped224` |
| `EXIF_ORIENTATION` | `foodRecognitionService.js` | `scanId`, `format`, `exifOrientation`, `transposedInJs`, `width`, `height` |
| `PREPROCESS_COMPLETE` | `foodRecognitionService.js` | `scanId`, `tensorShape` (`[1,3,224,224]`), `width`, `height`, `isBlurry`, `laplacianVariance`, `preprocessTimeMs` |
| `INFERENCE_COMPLETE` | `foodRecognitionService.js` | `scanId`, `inferenceTimeMs`, `modelLoadTimeMs`, `loadedFromCache`, `inferenceCount`, `topClass`, `confidencePct`, `confirmed`, `margin` |
| `SCAN_END` | `FoodRecognitionScreen.js` | `scanId`, `kind`, `width`, `height`, `topClass`, `confidencePct`, `confirmed` |

*(Plus `PREPROCESS_START`, `PREPROCESS_CLEANUP`, `INFERENCE_START`, `PICKER_CANCELLED`, and `SCAN_ERROR` / `INFERENCE_ERROR` with sanitized error messages only.)*

---

## 3. Remaining Two-Stage Native Resizing Investigation (Tasks 3 & 4)

- **Finding:** `computeDecodeLoadOptions(srcW, srcH)` currently uses `DECODE_ROUNDING_SLACK = 4` (`maxWidth = maxHeight = max(rw, rh) + 4 = 345` for `4:3`) + `resizeTarget` (`256px` short edge) so Glide outputs `~345x259` and `ResizeTransformer.kt` scales once more to `256x341` (with Kotlin `(width / ratio).toInt()` truncation). Even with lossless PNG (`glide2_png`), that `345 -> 256` pass keeps `maxLogitDiff = 1.62957` (`93.65%` Top-1 agreement vs `100.00%` for single-stage PNG).
- **Safe JS-Only Option Available (Deferred Pending Phone Metrics):** Passing `loadOptions = { maxWidth: plan.resizedWidth, maxHeight: plan.resizedHeight }` (`256x341`) without `ResizeTransformer` (or `2x` `512px` bound -> JS bilinear `256`) IS JS-only and preserves bounded memory (`~0.35 MB` / `~1.4 MB`), **but** was intentionally **not** applied yet per Task 4 (`"Do not change the memory-safe bounded decoding without measurements and regression tests"`). Real phone `IMAGE_CONVERSION` (`outputWidth`, `outputHeight`, `outputBytes`) logs will verify actual hardware behavior first.

---

## 4. Automated Pre-Flight Results & Host Runtime Status

All automated checks ran after the final diagnostic code edits:

| Check | Result | Observed Details |
| --- | --- | --- |
| `node --test tests\*.test.mjs` | **PASS (`73/73`)** | `73` run, **`73` passed**, `0` failed, `0` skipped (`15,828.72 ms`), including `Stage 2.49.3: Metro diagnostic phases fire cleanly without sensitive data & Expo exports SaveFormat.PNG`. |
| `node node_modules\expo\bin\cli export --platform android --dev` | **PASS** | Bundled Android `index.js` (`822` modules) in `1,473 ms` with `0` errors; `.onnx` asset intact. |
| Active Host Processes | **RUNNING** | FastAPI (`uvicorn api:app --host 0.0.0.0 --port 8000`, PID `24380`) and Metro dev-client (`expo start --dev-client --clear`, ports `8081` PID `21604` & `8082` PID `10024`). |

---

## 5. Physical Phone Test Results (Pending User Execution)

Physical device validation has **not** yet been run by the user. Awaiting user testing on Android hardware for:
- **10 consecutive camera scans:** Pending (verify app stays open, camera reopens every time, ORT session reuses `loadedFromCache: true` from scan `#2` onward).
- **3 gallery image scans:** Pending (verify switching Camera <-> Gallery works cleanly).
- **3 rotated / portrait images:** Pending (verify `EXIF_ORIENTATION` & visual crop orientation).
- **5 target foods (`Dosa`, `Dal`, `Paneer Dish`, `Pav Bhaji`, `Vada Pav`):** Pending (verify Top-1/Top-3 suggestions + Stage 2.49.1 nutrition mapping: `Mixed dal` for `Dal`, `Masala dosa` for `Dosa`, `Paneer curry` for `Paneer Dish`, `Pav bhaji` for `Pav Bhaji`, and clean manual/search prompt for `Vada Pav`).
- **Manual correction of an uncertain prediction:** Pending (verify `< 60%` predictions stay unconfirmed and manual pill override logs the chosen dish cleanly).

**Next Action:** Ask the user to perform the physical phone test checklist while watching Metro logs (`[NutriScan FoodScan]`) and report observations/logs back before finalizing PASS or deciding on single-pass decode tuning.
