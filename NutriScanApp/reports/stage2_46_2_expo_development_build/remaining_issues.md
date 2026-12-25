# NutriScan Stage 2.46.2 — Remaining Issues & Required Next Steps

- **Timestamp:** `2026-12-07T17:18:52+05:30`

1. **Physical Device Installation & Live Testing Not Executed (`NOT_TESTED_ON_DEVICE`):**
   - Per Stage 2.46.2 rules, the built `NutriScan Dev` APK (`com.nutriscan.app.dev`) was **not** installed on a phone and live device behavior (Metro dev-client connection, live camera/gallery intents, on-device ONNX Runtime `OnnxruntimeModule.install()` under Hermes Bridgeless, and LAN login) remains to be verified manually by the user.

2. **Local FastAPI Server & Metro Server Required at Dev Runtime:**
   - Port `8000` is currently inactive, so login/auth, Indian food lookup, and NOVA API calls require starting FastAPI manually on the host:
     ```powershell
     cd J:\Nutriscan\ai_model
     .\venv\Scripts\uvicorn.exe api:app --host 0.0.0.0 --port 8000
     ```
   - Because `app-debug.apk` fetches its JS bundle and `.onnx` asset dynamically, Metro must also be running on the host during development testing:
     ```powershell
     cd J:\Nutriscan\NutriScanApp
     npx expo start --dev-client
     ```
   - Both the phone and the Windows host (`10.72.22.198`) must be on the same reachable Wi-Fi network with Windows Firewall allowing inbound TCP `8000` and Metro (`8081`). If the host DHCP IP changes later, update `EXPO_PUBLIC_API_URL` accordingly.

3. **User Account Registration Required Before Sign-In:**
   - Per Stage 2.46.1 diagnostics (`reports/stage2_46_1_bugfix/remaining_issues.md`), `nutriscan_users_v1.db` had `0` user accounts (`user_count = 0`); register a user via the **Register** screen before attempting **Sign In**.

4. **Non-Blocking `expo-doctor` `splash` Schema Warning:**
   - `npx expo-doctor` reports `19 / 20` passed with `Field: splash - Additional property "splash" is not allowed.` in `app.json` because `expo-splash-screen` is not installed. This did not block EAS prebuild or the Android APK build and can be cleaned up later if desired.

5. **Updated Standalone Preview Build & Stage 2.47 Pending:**
   - Note that `com.nutriscan.app` (`preview-lan`) has not yet been rebuilt since Stage 2.46.1 bug fixes; Stage 2.47 (Food Quantity Selection & Nutrition Calculation) remains paused until development testing is validated.
