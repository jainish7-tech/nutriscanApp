# NutriScan

**Scan. Track. Eat Smarter.**

NutriScan is a mobile nutrition application with an Expo React Native frontend and a FastAPI backend.

## Project structure

- `NutriScanApp/` - Android/mobile application source.
- `ai_model/` - FastAPI backend and runtime model.
- `ai_model/models/nova_model.joblib` - Existing NOVA classification model.
- `ai_model/dataset/processed/` - Indian food nutrition database required by the backend.

## Requirements

- Node.js and npm
- Python
- A working Android development environment or compatible Expo development client

## Backend setup

Open PowerShell in the `ai_model` directory:

```powershell
cd ai_model

python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt

python -m uvicorn api:app --host 0.0.0.0 --port 8000
```

The FastAPI application is `api:app`.

For local network testing, configure the mobile application's existing API base URL to use the computer's LAN IPv4 address and port `8000`.

## Android application setup

Open another terminal:

```powershell
cd NutriScanApp
npm ci
node node_modules\expo\bin\cli start --lan
```

Use the appropriate existing development build on the Android device.

## Backend environment configuration

Review `ai_model/.env.production.example` before deploying.

Configure production environment variables through the hosting provider's secure environment settings. Do not commit real secrets or private environment files.

For production, configure persistent storage for the SQLite user database and backups.

## Important data protection

The public source package intentionally excludes:

- Python virtual environments
- Node.js dependencies
- Private user SQLite databases
- Local secrets and `.env` files
- Large image-training datasets
- Development caches and Git history
- Private backup folders and training checkpoints

These exclusions do not delete or modify the original files in the development project.

## Model integrity

The existing NOVA model is retained separately from the food-image recognition model. The app's existing ONNX recognition asset is preserved in the Android application assets.

Do not replace either model or its class mappings without a separately validated version.

## Notes

This repository package is intended as a source-code release. Production deployment, API URL configuration, and Android build configuration must be reviewed for the target environment.
