# NutriScan Stage 2.46.2 — Expo & Host Environment Report

- **Timestamp:** `2026-12-07T17:20:20+05:30`
- **Project Path:** `J:\Nutriscan\NutriScanApp`
- **Backend / Model Workspace:** `J:\Nutriscan\ai_model`

## Host Runtime & CLI Tooling

| Component | Observed Value |
| --- | --- |
| Operating System | Windows (`win32`, Windows PowerShell 5.1) |
| Node.js | `v24.13.0` |
| npm | `11.6.2` |
| EAS Authenticated User | `jainish07` (`@jainish07/NutriScanApp`, project ID `4cc558be-8ec4-4a0b-a6c5-20ef43cdbe24`) |
| ADB (`where.exe adb`) | `NO_ADB_ON_HOST` (not installed on host) |
| Active Windows Wi-Fi IPv4 | `10.72.22.198` (Subnet Mask `255.255.255.0`, Default Gateway `10.72.22.20`) |
| Port `8000` Listener | Not running during Stage 2.46.2 audit/build |

## Installed Application Packages (`package.json` & `package-lock.json`)

| Package | `package.json` Spec | Resolved `package-lock.json` Version | Notes |
| --- | --- | --- | --- |
| `expo` | `~58.1.1` | `58.1.1` | Preserved without upgrade |
| `react` | `19.3.0` | `19.3.0` | Preserved without upgrade |
| `react-native` | `0.88.1` | `0.88.1` | Preserved without upgrade |
| `expo-dev-client` | `~58.0.22` | `58.0.22` | Newly installed in Stage 2.46.2 |
| `expo-dev-launcher` | transitive | `58.1.0` | Installed with `expo-dev-client` |
| `expo-dev-menu` | transitive | `58.0.13` | Installed with `expo-dev-client` |
| `onnxruntime-react-native` | `^1.24.3` | `1.24.3` | Preserved without upgrade |
| `expo-asset` | `~58.0.21` | `58.0.21` | Preserved |
| `expo-file-system` | `~58.0.16` | `58.0.16` | Preserved |
| `expo-camera` | `~58.0.14` | `58.0.14` | Preserved |
| `expo-image-manipulator` | `~58.0.16` | `58.0.16` | Preserved |
| `expo-image-picker` | `~58.0.10` | `58.0.10` | Preserved |
| `expo-secure-store` | `~58.0.3` | `58.0.3` | Preserved |
| `expo-splash-screen` | Not installed | `false` (`node_modules/expo-splash-screen` absent) | Not added; unnecessary dependency avoided |

## Verification Summary

1. **App Unit & Integration Tests:** `node --test tests\*.test.mjs` -> **`45 / 45` PASS** (`0` fail, `0` skipped, `17572.9712ms`).
2. **Backend API Tests:** `& "J:\Nutriscan\ai_model\venv\Scripts\python.exe" -m unittest test_phase4_backend_api.py` -> **`Ran 3 tests in 2.968s` (`OK`)**.
3. **Stage 2.44 ONNX & Protected Asset Verification:** `& "J:\Nutriscan\ai_model\food_vision_env\Scripts\python.exe" "J:\Nutriscan\ai_model\validate_stage2_44.py"` -> **`Ran 3 tests in 26.021s` (`OK`)**.
