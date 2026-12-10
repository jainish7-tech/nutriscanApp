# NutriScan Stage 2.46.3 — Expo Development APK Build Report

- **Timestamp:** `2026-12-07T17:41:30+05:30`
- **Project Root:** `J:\Nutriscan\NutriScanApp`
- **AI / Backend Root:** `J:\Nutriscan\ai_model`
- **Status:** Complete (waiting for user approval; not installed on any phone/emulator; Stage 2.47 not started)

## 1. Requirements Compliance Summary

| # | Requirement | Status | Verified Evidence |
| --- | --- | --- | --- |
| 1 | Use confirmed backend URL for `development` profile | PASS | `EXPO_PUBLIC_API_URL=http://10.72.22.198:8000` in [`eas.json`](file:///J:/Nutriscan/NutriScanApp/eas.json); live `GET /health` returned `indian_food_records: 8768` |
| 2 | Configure `expo-dev-client` without upgrading unrelated Expo/RN deps | PASS | `expo-dev-client` `~58.0.22` (`58.0.22`); `expo` `~58.1.1`, `react` `19.3.0`, `react-native` `0.88.1`, `onnxruntime-react-native` `^1.24.3` preserved |
| 3 | Keep development Android application ID separate | PASS | [`app.config.js`](file:///J:/Nutriscan/NutriScanApp/app.config.js) resolves `com.nutriscan.app.dev` & `"NutriScan Dev"` for `development` |
| 4 | Preserve existing preview application ID and existing APK | PASS | `preview-lan` config resolves `com.nutriscan.app` (`NutriScan`); prior build `e6c7ce63-91e1-4a75-b012-4344caf65cbf` remains `FINISHED` |
| 5 | Verify Stage 2.46.1 login and food-image crash fixes included | PASS | Cleartext LAN HTTP plugin, `userApi`/`AuthScreen` health & validation, ORT Bridgeless Java patch, SDK 58 `File.base64()`, single-axis resize, serialized session, and `getPendingResultAsync` recovery all verified |
| 6 | Verify ONNX model SHA-256 unchanged | PASS | `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719` (`16,875,863` bytes) verified |
| 7 | Run automated tests, Expo Doctor, Android bundle & native config checks | PASS | App tests `45/45`, backend tests `3/3`, Stage 2.44 tests `3/3`, `expo-doctor` `19/20` (non-blocking `splash` note), `expo export --platform android` exit `0`, `expo config --type introspect` + `eas config` verified |
| 8 | Build only the development APK via EAS cloud build | PASS | EAS Build `3b458842-6ce1-4c99-a176-ae0a89362206` (`development`, `INTERNAL`) `FINISHED` |
| 9 | Inspect resulting APK & provide artifact URL and build logs | PASS | Inspected downloaded APK (`362,470,277` bytes, SHA-256 `75fd853edf6c37b36c3000e6edd7a1428422177ecd7ad4590b7b293fb5b9e751`, `1,428` entries); artifact & log URLs documented below |
| 10 | Do not install APK on any device or emulator | PASS | Temp downloaded APK inspected and deleted immediately; `adb` not present on host and never invoked |
| 11 | Do not publish, distribute publicly, or create production release | PASS | Internal development APK only; no Play Store/release submission |
| 12 | Do not start Stage 2.47 | PASS | Stopped after development APK build and verification |

## 2. Cloud Build Artifact & Logs

- **Build ID:** `3b458842-6ce1-4c99-a176-ae0a89362206`
- **APK Download URL:** https://expo.dev/artifacts/eas/GQxt88OYMR4TkN-qfAfZwd5U0-PJuI37GG7qEMdM8d8.apk
- **EAS Build Page & Logs URL:** https://expo.dev/accounts/jainish07/projects/NutriScanApp/builds/3b458842-6ce1-4c99-a176-ae0a89362206
- **Fingerprint Hash:** `fa55ca3a54dd50bd30992b4dfbb52a7fed463ee8`
- **APK Size / SHA-256:** `362,470,277` bytes (`345.68 MB`) / `75fd853edf6c37b36c3000e6edd7a1428422177ecd7ad4590b7b293fb5b9e751`

## 3. Report Index (`reports/stage2_46_3_expo_development_build/`)

- [`backend_and_fixes_verification.md`](file:///J:/Nutriscan/NutriScanApp/reports/stage2_46_3_expo_development_build/backend_and_fixes_verification.md)
- [`validation_and_config_checks.md`](file:///J:/Nutriscan/NutriScanApp/reports/stage2_46_3_expo_development_build/validation_and_config_checks.md)
- [`eas_build_and_apk_inspection.md`](file:///J:/Nutriscan/NutriScanApp/reports/stage2_46_3_expo_development_build/eas_build_and_apk_inspection.md)
- [`protected_asset_verification.md`](file:///J:/Nutriscan/NutriScanApp/reports/stage2_46_3_expo_development_build/protected_asset_verification.md)
- [`remaining_issues.md`](file:///J:/Nutriscan/NutriScanApp/reports/stage2_46_3_expo_development_build/remaining_issues.md)
