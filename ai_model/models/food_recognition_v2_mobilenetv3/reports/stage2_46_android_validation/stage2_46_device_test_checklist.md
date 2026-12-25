# NutriScan Stage 2.46 — Android Device & Release Checklist

- **Demo APK Built:** `https://expo.dev/artifacts/eas/1R8_q7qnAkVo0HE63Yaq1RnE1dJ_HMOAvMbh1-xoCqQ.apk` (`e6c7ce63-91e1-4a75-b012-4344caf65cbf`)
- **Host Status:** Windows workstation has no Android SDK / `adb` / Android emulator; Demo-Only Policy forbids automatic installation onto personal devices. Every on-device execution item below is honestly marked `NOT_TESTED_NO_DEVICE_OR_EMULATOR`.

| # | Check Area | Check Description | Status | Evidence / Notes |
|---|---|---|---|---|
| 1 | Build & Packaging | Standalone `preview-lan` Android APK compiled cleanly | `VERIFIED_BUILD` | EAS Build `e6c7ce63-91e1-4a75-b012-4344caf65cbf` `FINISHED` (`456` tasks, `8m 23s`) |
| 2 | Model Bundling | Stage 2.44 `.onnx` packaged unchanged inside APK | `VERIFIED_BUILD` | `res/t5.onnx` (`16,875,863` B, SHA-256 `6bee6519...94f719`) |
| 3 | Native ORT Libs | `libonnxruntime.so` & `libonnxruntimejsi.so` in APK (`arm64-v8a`, `armeabi-v7a`, `x86`, `x86_64`) | `VERIFIED_BUILD` | Inspected ZIP entries of built APK directly |
| 4 | App Launch & Auth | Install demo APK on test device/emulator, launch without crash, verify home/auth screens | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Pending manual install on test device/emulator |
| 5 | Existing Flows | Scan barcode + run NOVA prediction + search offline Indian food DB | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Code & assets preserved; unit tests pass (`36/36`), device UI pending |
| 6 | Native ORT Init | Open `FoodRecognitionScreen`, verify `OnnxruntimeModule.install()` & `InferenceSession.create` succeed without JSI/Bridgeless error | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Must verify live on RN `0.88.1` Android runtime |
| 7 | Camera Capture | Capture live dish photo with Android camera & verify Top-1/Top-3 predictions | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Camera permission & manipulator mocked only in Node tests |
| 8 | Gallery Upload | Pick JPEG and PNG food images from gallery & verify `ImageManipulator` conversion | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Pending manual device verification |
| 9 | Quality & Confidence Guards | Test blurry/low-res/non-food image triggers warning instead of confident false prediction | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Verified in JS/Node; device sensor testing pending |
| 10 | Nutrition Resolution | Test confirmed class (`Biriyani`/`Dosa`) + missing offline classes (`Jalebi`, `Pani Puri`, `Vada Pav`, `Chole Bhature`) with backend LAN/offline fallback | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Offline gap verified in Node DB lookup (`NONE` / `Bhatura`) |
| 11 | Stability & Memory | Run 10+ consecutive scans on device without OOM or session re-load crash | `NOT_TESTED_NO_DEVICE_OR_EMULATOR` | Pending Android Profiler / hardware run |
| 12 | Play Store / Publish | App remains demo-only (not published or submitted to Google Play) | `VERIFIED_POLICY` | Internal APK only; no Play submission created |
