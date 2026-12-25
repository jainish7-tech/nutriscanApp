# NutriScan Stage 2.46.1 — Diagnostic Logs & Evidence Captured

- **Generated at:** `2026-12-07T16:50:00+05:30`

## 1. Android Device / ADB Connection Check
```text
where.exe adb
-> NO_ADB_ON_HOST
```
- No Android device or emulator is attached on this Windows host, and the project policy forbids auto-installing onto personal devices. Therefore no live `adb logcat` trace from hardware is available; instead, source-level native inspection, host server checks, Metro bundle compilation, and Stage 2.44/2.46.1 test diagnostics were collected below.

## 2. Backend & Local Database Diagnostics
```text
ipconfig | findstr /R "IPv4"
-> IPv4 Address. . . . . . . . . . . : 10.72.22.198

netstat -ano | findstr ":8000"
-> (empty — no process listening on port 8000)

python check_user_db.py
-> tables=['schema_migrations', 'users', 'sqlite_sequence', 'auth_sessions', 'user_health_profiles', 'food_diary_entries', 'scan_history', 'water_entries', 'weight_entries', 'favorite_foods', 'custom_foods']
-> user_count=0, active_or_total_sessions=0
```

## 3. Native Expo & ONNX Source Inspection Evidence
- **`node_modules/expo-file-system/build/legacyWarnings.js` (lines 1–15):**
  ```js
  const message = `Method ${methodName} imported from "expo-file-system" is deprecated.\nYou can migrate to the new filesystem API using "File" and "Directory" classes or import the legacy API from "expo-file-system/legacy".`;
  export async function readAsStringAsync(fileUri, options = {}) {
      throw errorOnLegacyMethodUse('readAsStringAsync');
  }
  ```
- **`node_modules/expo-image-manipulator/.../CropTransformer.kt` (lines 11–19):**
  ```kotlin
  val isInBounds = rect.originX <= bitmap.width &&
    rect.originY <= bitmap.height &&
    rect.width <= bitmap.width &&
    rect.height <= bitmap.height
  ...
  return Bitmap.createBitmap(bitmap, rect.originX.toInt(), rect.originY.toInt(), rect.width.toInt(), rect.height.toInt())
  ```
- **`node_modules/onnxruntime-react-native/android/.../OnnxruntimeModule.java` (lines 48–56):**
  ```java
  System.loadLibrary("onnxruntimejsi");
  JavaScriptContextHolder jsContext = getReactApplicationContext().getJavaScriptContextHolder();
  CallInvokerHolderImpl jsCallInvokerHolder =
    (CallInvokerHolderImpl) getReactApplicationContext().getCatalystInstance().getJSCallInvokerHolder();
  nativeInstall(jsContext.get(), jsCallInvokerHolder);
  ```
- **Observed `jpeg-js` Memory Bound Behavior During Test Run (`task-3915`):**
  Running full-resolution dataset JPEG decode with a tight `128 MB` limit threw:
  ```text
  Error: maxMemoryUsageInMB limit exceeded by at least 28MB
      at constructor.requestMemoryAllocation (J:\Nutriscan\NutriScanApp\node_modules\jpeg-js\lib\decoder.js:1071:13)
  ```
  confirming full-resolution photos require significant scratch memory (`>128 MB`) in `jpeg-js` unless pre-resized via `ImageManipulator` before JS decoding.
