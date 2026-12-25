# NutriScan Stage 2.46.2 — Backend & LAN Configuration Report

- **Timestamp:** `2026-12-07T17:18:52+05:30`

## 1. Host LAN Network Inspection

Running `ipconfig` on the Windows host confirmed the active Wi-Fi interface configuration:

- **IPv4 Address:** `10.72.22.198`
- **Subnet Mask:** `255.255.255.0`
- **Default Gateway:** `10.72.22.20`

## 2. Mobile API Base URL Resolution

In [`foodApi.js`](file:///J:/Nutriscan/NutriScanApp/src/services/foodApi.js):

- `DEFAULT_LAN_API_URL` is `"http://10.72.22.198:8000"`.
- `resolveApiBaseUrl(rawEnvUrl, fallbackUrl)` uses `process.env.EXPO_PUBLIC_API_URL` when valid HTTP/HTTPS and rejects loopback hosts (`localhost`, `127.0.0.1`, `0.0.0.0`) so a physical Android phone never tries to call its own loopback interface.
- `AI_API_BASE_URL` is shared across authentication/user API calls (`src/services/userApi.js`), NOVA predictions (`src/services/foodApi.js`), and Indian food lookup (`src/services/indianFoodService.js`).

## 3. EAS Development Profile Environment Configuration

In [`eas.json`](file:///J:/Nutriscan/NutriScanApp/eas.json), the `"development"` profile specifies:

```json
"env": {
  "APP_VARIANT": "development",
  "EXPO_PUBLIC_API_URL": "http://10.72.22.198:8000"
}
```

- **Cleartext HTTP Support:** Stage 2.46.1 plugin `./plugins/withCleartextLanHttp.js` remains active in `app.json` and sets `android:usesCleartextTraffic="true"` (verified in the compiled `AndroidManifest.xml` of the generated APK), enabling plain `http://10.72.22.198:8000` LAN requests from Android.
- **No Secrets / Placeholders:** No API secrets or placeholder IPs are stored in EAS or app configuration.

## 4. Runtime Operational Notes for Future Manual Phone Testing

1. Port `8000` was **not running** on the host during this build stage.
2. Before logging in or calling backend endpoints from `NutriScan Dev` (`com.nutriscan.app.dev`), the user must:
   - Start FastAPI manually in `J:\Nutriscan\ai_model`:
     ```powershell
     J:\Nutriscan\ai_model\venv\Scripts\uvicorn.exe api:app --host 0.0.0.0 --port 8000
     ```
   - Ensure the phone and PC (`10.72.22.198`) are on the same reachable LAN/Wi-Fi network and Windows Firewall permits inbound TCP `8000`.
   - Start Metro in `J:\Nutriscan\NutriScanApp`:
     ```powershell
     npx expo start --dev-client
     ```
   - Note that if the PC's DHCP Wi-Fi IP changes later from `10.72.22.198`, update `EXPO_PUBLIC_API_URL` before Metro bundling / rebuilding.
