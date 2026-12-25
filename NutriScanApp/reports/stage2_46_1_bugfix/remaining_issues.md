# NutriScan Stage 2.46.1 — Remaining Issues & Required Next Actions

- **Generated at:** `2026-12-07T16:50:00+05:30`

1. **New Demo APK Build Required Before Device Retesting:**
   - The previously built Stage 2.46 APK (`e6c7ce63-91e1-4a75-b012-4344caf65cbf`) does **not** include any of these Stage 2.46.1 fixes (`usesCleartextTraffic="true"`, `OnnxruntimeModule.java` Bridgeless patch, SDK 58 `expo-file-system` fix, single-axis resize, `getPendingResultAsync` recovery, `userApi` diagnostics).
   - A new EAS `preview-lan` build must be created after approval before testing on Android hardware.

2. **FastAPI Backend Must Be Started & Account Registered for Login Demo:**
   - Port `8000` is currently not listening and `nutriscan_users_v1.db` currently has `0` user accounts (`user_count = 0`).
   - To test Login on the phone over LAN:
     1. Run `J:\Nutriscan\ai_model\venv\Scripts\uvicorn.exe api:app --host 0.0.0.0 --port 8000` inside `J:\Nutriscan\ai_model` (ensuring Windows Firewall permits TCP 8000 on the private LAN `10.72.22.198`).
     2. In the app, tap `Register` first to create a user account, or use `Sign In` after registering. (Alternatively, use an HTTPS backend URL in `preview`/`production` profiles.)

3. **Real Android Hardware Runtime Verification Pending:**
   - Automated Node.js tests (`onnxruntime-node`, mocked `ImageManipulator`/`ImagePicker`/HTTP) passed `45 / 45`, and Metro Android export + backend API tests passed.
   - Live on-device Android verification (`OnnxruntimeModule.install()` under Hermes Bridgeless, real camera/gallery intents, and LAN `http://10.72.22.198:8000` login) remains `NOT_TESTED_ON_DEVICE` until the updated APK is built and manually tested.

4. **Stage 2.47 Intentionally Paused:**
   - Quantity selection & nutrition calculation work (Stage 2.47) was halted cleanly before any Stage 2.47 code changes; only its preliminary pre-edit inspection note (`stage2_47_inspection_report.md`) had been created.
