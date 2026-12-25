# NutriScan Stage 2.46.3 — Remaining Issues & Manual Device Testing Instructions

- **Timestamp:** `2026-12-07T18:50:15+05:30`

## 1. Status & Compliance

- **Physical device installation:** Not performed (prohibited by policy; awaiting user install & testing).
- **Standalone APK (`com.nutriscan.app`) & Stage 2.47:** Standalone build untouched; Stage 2.47 not started; no Play Store/production release performed.
- **On-device Android inference (`NOT_TESTED_ON_DEVICE`):** DEX verification confirms `PackageList` (`classes4.dex`) now includes `OnnxruntimePackage` and `classes2.dex` includes the Bridgeless `getLastInstallError()` patch; live on-device execution inside the rebuilt APK awaits user testing.

## 2. Manual Real-Device Verification Steps

1. Uninstall or replace only the older **NutriScan Dev** (`com.nutriscan.app.dev`) on the Android phone (leave **NutriScan** `com.nutriscan.app` alone) and install the new build from:
   https://expo.dev/artifacts/eas/c3vR2y46SeL56QVLwvke1-OI66V82MY-j0-JM97bthk.apk
2. Keep the FastAPI backend running on `http://10.72.22.198:8000` (`uvicorn api:app --host 0.0.0.0 --port 8000`).
3. Start Metro in `J:\Nutriscan\NutriScanApp` (`npx expo start --dev-client --clear` recommended so the phone reloads updated `foodRecognitionService.js`, `nutritionCalculator.js`, and `ManualFoodEntryScreen.js` JS cleanly).
4. Test on the phone inside **NutriScan Dev**:
   - **Food Photo Recognition:** Select/capture a food photo and verify `OrtApi` / `Onnxruntime` initializes cleanly and returns top-1/top-3 food predictions.
   - **Food Diary Entry:** Search an Indian DB dish (e.g., `Khaman Dhokla` or `Dal Tadka`), choose a serving quantity, and tap **Add Verified Food to Diary** to verify it saves and reloads without any `defaultCategory` error.

## 3. Non-Blocking Note

- `npx expo-doctor` remains at `19 / 20` due to the non-blocking `app.json` `"splash"` schema warning while `expo-splash-screen` is absent.
