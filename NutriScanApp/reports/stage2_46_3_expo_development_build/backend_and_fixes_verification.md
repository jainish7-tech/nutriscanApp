# Stage 2.46.3 — Live Backend & Stage 2.46.1 Fixes Verification

- **Timestamp:** `2026-12-07T17:41:30+05:30`

## 1. Confirmed Live Backend Endpoints (`http://10.72.22.198:8000`)

Direct HTTP probes (bypassing local proxy) confirmed the backend is reachable and healthy on the LAN IP:

- `GET http://10.72.22.198:8000/` -> `{"message":"NutriScan AI API is running"}`
- `GET http://10.72.22.198:8000/health` ->
  `{"status":"healthy","model_loaded":true,"indian_food_db_loaded":true,"indian_food_records":8768,"user_db_ready":true,"https_enforced":false}`

In [`eas.json`](file:///J:/Nutriscan/NutriScanApp/eas.json), the `"development"` profile defines:
- `"APP_VARIANT": "development"`
- `"EXPO_PUBLIC_API_URL": "http://10.72.22.198:8000"`

In [`foodApi.js`](file:///J:/Nutriscan/NutriScanApp/src/services/foodApi.js), `DEFAULT_LAN_API_URL` is `"http://10.72.22.198:8000"`, and `resolveApiBaseUrl()` preserves `EXPO_PUBLIC_API_URL` while rejecting loopback hosts (`localhost`, `127.0.0.1`, `0.0.0.0`).

## 2. Stage 2.46.1 Login Fixes Verified Included

1. **Android Cleartext LAN HTTP:** [`withCleartextLanHttp.js`](file:///J:/Nutriscan/NutriScanApp/plugins/withCleartextLanHttp.js) is registered in [`app.json`](file:///J:/Nutriscan/NutriScanApp/app.json) and sets `android:usesCleartextTraffic="true"` (confirmed in the built APK's `AndroidManifest.xml`).
2. **Backend Diagnostics & Auth Validation:**
   - [`userApi.js`](file:///J:/Nutriscan/NutriScanApp/src/services/userApi.js) provides `checkBackendHealth()` (3s probe on `/health`), typed `ApiError` error codes, and session/token validation.
   - [`AuthScreen.js`](file:///J:/Nutriscan/NutriScanApp/src/screens/AuthScreen.js) displays the live server reachability status (`probeServer()`), uses `submitLockRef` to block duplicate submits, and preserves real authentication.
3. **Post-Login Navigation:** [`App.js`](file:///J:/Nutriscan/NutriScanApp/App.js) returns cleanly from `"auth"` to the originating route or `"home"`.

## 3. Stage 2.46.1 Food Photo Crash Fixes Verified Included

1. **Native ORT Bridgeless + Gradle 9 Patch:** [`withOnnxRuntimeGradleFix.js`](file:///J:/Nutriscan/NutriScanApp/plugins/withOnnxRuntimeGradleFix.js) patches:
   - `VersionNumber.parse(...)` in `onnxruntime-react-native/android/build.gradle` for Gradle 9 compatibility.
   - `OnnxruntimeModule.java` `install()` to obtain `ctx.getJSCallInvokerHolder()` under React Native `0.88.1` Bridgeless mode cleanly (with null guards and `catch (Throwable)`).
2. **SDK 58 FileSystem & Image Manipulation Fixes:** [`foodRecognitionService.js`](file:///J:/Nutriscan/NutriScanApp/src/services/foodRecognitionService.js):
   - Uses `readBase64FromFileUri()` trying `expo-file-system` `new File(uri).base64()` first and falling back to `expo-file-system/legacy`.
   - Enforces local `file://` resolution in `defaultResolveOnnxAssetPath()` with existence check before `InferenceSession.create()`.
   - Uses single-axis `ImageManipulator` resizing (`width` or `height`, fallback `320`, plus short-edge follow-up guard) instead of native `{ crop }`.
   - Validates input asset URI/MIME/file size via `validateFoodImageAsset()` and serializes inference via `enqueueSessionTask()`.
3. **JPEG Decode Memory Cap & Picker Recovery:**
   - [`foodImagePreprocess.js`](file:///J:/Nutriscan/NutriScanApp/src/utils/foodImagePreprocess.js) caps decoding at `MAX_DECODE_PIXELS` (`8192 * 8192`), `maxMemoryUsageInMB: 512`, `maxResolutionInMP: 64`.
   - [`FoodRecognitionScreen.js`](file:///J:/Nutriscan/NutriScanApp/src/screens/FoodRecognitionScreen.js) includes `pickerBusyRef`, `<Image>` error fallback, and `ImagePicker.getPendingResultAsync()` recovery after Android activity restarts.
   - [`app.json`](file:///J:/Nutriscan/NutriScanApp/app.json) configures `expo-image-picker` with `microphonePermission: false` and keeps `android.permission.RECORD_AUDIO` in `blockedPermissions`.
