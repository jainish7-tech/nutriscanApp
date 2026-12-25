# Stage 2.46.3 — Remaining Items & Next Actions (Awaiting User Approval)

- **Timestamp:** `2026-12-07T17:41:30+05:30`

1. **Physical Android Device Testing (`NOT_TESTED_ON_DEVICE`):**
   - Per requirements 10–12, this build (`3b458842-6ce1-4c99-a176-ae0a89362206`) has not been installed on any device or emulator, and Stage 2.47 remains unstarted pending your approval.
2. **Manual Device Testing Steps (After Approval / Manual Install):**
   - Download and install the `NutriScan Dev` APK (`com.nutriscan.app.dev`) from:
     https://expo.dev/artifacts/eas/GQxt88OYMR4TkN-qfAfZwd5U0-PJuI37GG7qEMdM8d8.apk
     (installs side-by-side without replacing `com.nutriscan.app`).
   - Keep the FastAPI backend running on `http://10.72.22.198:8000` (port `8000` open on the same Wi-Fi LAN).
   - Start Metro in `J:\Nutriscan\NutriScanApp` with `npx expo start --dev-client` so the development APK downloads JS bundles and `food_recognition_v2_mobilenetv3.onnx` over Metro.
3. **Non-Blocking `expo-doctor` Note:**
   - `app.json` `"splash"` triggers `1` schema warning (`19/20` checks pass) because `expo-splash-screen` is not installed; this did not affect prebuild or the Android build.
