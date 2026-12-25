# NutriScan Stage 2.46 — Remaining Issues & Open Risks

- **Generated at:** `2026-12-07T16:28:00+05:30`

1. **On-Device Native Android Runtime Not Executed Locally:**
   - Windows host lacks Android SDK / `adb` / Android emulator, and the Demo-Only Policy prohibits automatically installing the APK onto the user's phone.
   - Live on-device execution of `FoodRecognitionScreen`, `OnnxruntimeModule.install()`, `InferenceSession.create(...)`, camera capture, gallery PNG/JPEG conversion, and Android ARM64 memory/latency remains `NOT_TESTED` until manual verification of APK `1R8_q7qnAkVo0HE63Yaq1RnE1dJ_HMOAvMbh1-xoCqQ.apk`.

2. **React Native `0.88.1` Bridgeless Runtime Compatibility Must Be Smoke-Checked on Device:**
   - `onnxruntime-react-native@1.24.3`'s `OnnxruntimeModule.java` compiles cleanly against React Native `0.88.1`, invoking `getReactApplicationContext().getCatalystInstance().getJSCallInvokerHolder()`.
   - Because Expo SDK 58 enables New Architecture / Bridgeless interop by default, verify during the first manual APK scan that `OnnxruntimeModule.install()` returns `true` cleanly rather than encountering an interop runtime exception.

3. **Offline `indianFoodsCore.json` Missing / Partial Coverage for 4 Food Classes (Preserved Unchanged):**
   - Verified offline query results across all 15 classes (`1,014` bundled INDB records untouched per policy):
     - `jalebi`: `found=false` (`NONE`)
     - `pani_puri`: `found=false` (`NONE`)
     - `vada_pav`: `found=false` (`NONE`)
     - `chole_bhature`: resolves only partial component `Bhatura` (no combined Chole Bhature dish record)
     - Note also `dal` currently resolves `Moong dal halwa` and `pakora` resolves `Fish pakora/pakoda` locally when offline.
   - Full `8,768`-record coverage requires the backend API (`preview-lan` points to `http://10.72.22.198:8000`) or the `Add Manually` fallback UI.

4. **Universal Preview APK Size (`256.30 MB`):**
   - Packing all 4 uncompressed ABIs (`arm64-v8a`, `armeabi-v7a`, `x86`, `x86_64`) plus `16.09 MB` `.onnx` results in a `256.30 MB` universal APK. Production Google Play `.aab` (`app-bundle`) splits by device ABI.

5. **Non-Blocking Expo Config & EAS Housekeeping Items:**
   - `expo-doctor` (`19/20`) warns that top-level `"splash"` in `app.json` violates SDK 58 config schema (prefer `expo-splash-screen` plugin before final store release).
   - `eas-cli` warns `cli.appVersionSource` is unset in `eas.json`.
   - `eas.json` `"preview"` profile still has placeholder `EXPO_PUBLIC_API_URL` (`https://REPLACE-WITH-YOUR-HTTPS-BACKEND.example.com`) and `"development"` sets `"developmentClient": true` without `expo-dev-client` in `package.json`.
