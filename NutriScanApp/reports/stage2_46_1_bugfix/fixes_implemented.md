# NutriScan Stage 2.46.1 — Fixes Implemented

- **Generated at:** `2026-12-07T16:50:00+05:30`

## 1. Authentication & LAN Reachability Fixes
1. **`plugins/withCleartextLanHttp.js` + `app.json`:** Added Expo AndroidManifest plugin setting `android:usesCleartextTraffic="true"` so Android SDK 36 (`preview-lan`) APKs can reach `http://10.72.22.198:8000` over local LAN HTTP.
2. **`src/services/userApi.js`:**
   - Added typed `ApiError` error codes (`TIMEOUT`, `NETWORK_ERROR`, `UNAUTHORIZED`, `VALIDATION_ERROR`, `RATE_LIMITED`, `INVALID_RESPONSE`).
   - Included the configured `baseUrl` and actionable instructions in timeout & network failure messages.
   - Added `checkBackendHealth()` probing `GET /health` with a 3s timeout, plus shared pure `validateAuthForm()` helper and response session completeness validation (`access_token` + `user`).
3. **`src/screens/AuthScreen.js`:**
   - Added non-intrusive live backend status badge (`Server Online` / `Checking Server...` / `Server Unreachable` with configured URL and `Retry Server`), double-submit `submitLockRef`, and disabled inputs (`editable={!submitting}`) during requests. Preserved exact real authentication & existing design layout.
4. **`App.js`:**
   - Safely normalized post-login/post-register return navigation (`authReturnScreen && authReturnScreen !== "auth" ? authReturnScreen : "home"`) and reset `authReturnScreen`.

## 2. Food Photo Recognition Crash & Recovery Fixes
1. **`plugins/withOnnxRuntimeGradleFix.js`:**
   - Extended existing Expo config plugin cleanly with `patchOnnxRuntimeModuleJava()` so `OnnxruntimeModule.java` resolves `ctx.getJSCallInvokerHolder()` directly in React Native `0.88.1` Bridgeless mode (before falling back to `CatalystInstance` only if needed), checks `jsContext` / `holder` nullability, and catches `Throwable` safely instead of hard-crashing the JVM.
2. **`src/services/foodRecognitionService.js`:**
   - Replaced deprecated root `expo-file-system` `readAsStringAsync` call with `readBase64FromFileUri()` using Expo SDK 58 `new File(uri).base64()` first and `expo-file-system/legacy` second.
   - Hardened `defaultResolveOnnxAssetPath()` to enforce local `file://` resolution, decode percent-encoded paths via `normalizeLocalFilePath()`, and verify `.onnx` existence before invoking C++ `InferenceSession.create()`.
   - Replaced native `ImageManipulator` chained `{ resize } + { crop }` with a single-axis safe resize (`{ resize: { width } }` or `{ resize: { height } }`, and `{ resize: { width: 320 } }` fallback when dimensions are absent plus follow-up short-edge cap if `> 320px`) to prevent `CropTransformer` out-of-bounds crashes and huge-photo Hermes OOM.
   - Serialized ONNX `recognizeFoodFromJpegBytes` calls with `enqueueSessionTask()` to prevent concurrent C++ `AsyncWorker` races, and added `validateFoodImageAsset()` input checks.
3. **`src/utils/foodImagePreprocess.js`:**
   - Added `MAX_DECODE_PIXELS` (`8192 * 8192`) and explicit resolution/memory bounds (`maxMemoryUsageInMB: 512, maxResolutionInMP: 64`) in `decodeJpegBytesToRgba`.
4. **`src/screens/FoodRecognitionScreen.js` + `App.js` + `app.json`:**
   - Wrapped `handleCapturePhoto` and `handlePickGallery` in `try/catch/finally` with `pickerBusyRef` locks and `<Image onError />` fallback.
   - Added Android `MainActivity` destruction recovery using `AsyncStorage` (`nutriscan.pending_photo_flow.v1`) and `ImagePicker.getPendingResultAsync()`.
   - Registered `expo-image-picker` plugin in `app.json` with `microphonePermission: false` so `RECORD_AUDIO` stays blocked.
