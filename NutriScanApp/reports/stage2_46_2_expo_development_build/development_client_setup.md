# NutriScan Stage 2.46.2 — Expo Development Client Setup Report

- **Timestamp:** `2026-12-07T17:18:52+05:30`
- **Project:** `J:\Nutriscan\NutriScanApp`

## 1. `expo-dev-client` Installation

- **Command executed:** `npx.cmd --no-install expo install expo-dev-client`
- **Result:** Added `"expo-dev-client": "~58.0.22"` (`added 7 packages, audited 534 packages`).
- **Resolved Lockfile Versions:**
  - `expo-dev-client`: `58.0.22`
  - `expo-dev-launcher`: `58.1.0`
  - `expo-dev-menu`: `58.0.13`
- **Preservation Check:** Existing `expo` (`~58.1.1`), `react` (`19.3.0`), `react-native` (`0.88.1`), `onnxruntime-react-native` (`^1.24.3`), and all Stage 2.46.1 patches remained unmodified.

## 2. Separate Development Application ID Configuration

To keep the standalone demo APK (`com.nutriscan.app`) completely isolated and installable side-by-side without replacing the demo build, a thin dynamic config wrapper was created at [`app.config.js`](file:///J:/Nutriscan/NutriScanApp/app.config.js):

```js
module.exports = ({ config }) => {
  const isDevVariant =
    process.env.APP_VARIANT === "development" ||
    process.env.EAS_BUILD_PROFILE === "development";

  return {
    ...config,
    name: isDevVariant ? "NutriScan Dev" : config.name,
    android: {
      ...config.android,
      package: isDevVariant ? "com.nutriscan.app.dev" : config.android.package
    }
  };
};
```

- When `APP_VARIANT === "development"` or `EAS_BUILD_PROFILE === "development"`:
  - `name` resolves to `"NutriScan Dev"`.
  - `android.package` resolves to `"com.nutriscan.app.dev"`.
- For `preview`, `preview-lan`, and `production`:
  - `app.json` values remain active (`name: "NutriScan"`, `android.package: "com.nutriscan.app"`).

## 3. EAS `development` Profile (`eas.json`)

The `"development"` build profile in [`eas.json`](file:///J:/Nutriscan/NutriScanApp/eas.json) was configured with:

- `"developmentClient": true`
- `"distribution": "internal"`
- `"android": { "buildType": "apk" }`
- `"env": { "APP_VARIANT": "development", "EXPO_PUBLIC_API_URL": "http://10.72.22.198:8000" }`

The `preview`, `preview-lan`, and `production` profiles in `eas.json` were left unchanged.
