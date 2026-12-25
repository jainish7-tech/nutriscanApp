<p align="center">
  <img src="NutriScanApp/assets/nutriscan_official_logo.png" alt="NutriScan AI Official Logo" width="200" />
</p>

<h1 align="center">NutriScan AI</h1>

<p align="center">
  <strong>Scan. Track. Eat Smarter.</strong><br/>
  Full-stack Android nutrition intelligence powered by Expo React Native, On-Device MobileNetV3-Large ONNX, FastAPI, and an 8,768+ Indian Food Database.
</p>

<p align="center">
  <img alt="Expo SDK 58" src="https://img.shields.io/badge/Expo-SDK%2058-000020?logo=expo&logoColor=white" />
  <img alt="React Native 0.88" src="https://img.shields.io/badge/React%20Native-0.88.1-61DAFB?logo=react&logoColor=black" />
  <img alt="ONNX Runtime" src="https://img.shields.io/badge/On--Device%20AI-MobileNetV3%20ONNX-005CED?logo=onnx&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white" />
  <img alt="MIT License" src="https://img.shields.io/badge/License-MIT-15804E" />
</p>

---

## Brand & App Identity

| Official Brand Logo | Android Launcher Icon | Launch Screen Mark |
| :---: | :---: | :---: |
| <img src="NutriScanApp/assets/nutriscan_official_logo.png" alt="NutriScan Logo" width="120" /> | <img src="NutriScanApp/assets/icon.png" alt="NutriScan Android App Icon" width="120" /> | <img src="NutriScanApp/assets/splash-icon.png" alt="NutriScan Splash Mark" width="120" /> |
| `NutriScanApp/assets/nutriscan_official_logo.png` | `NutriScanApp/assets/icon.png` | `NutriScanApp/assets/splash-icon.png` |

---

## Architecture Overview

```mermaid
flowchart LR
    U[Android User] --> APP[NutriScanApp - Expo React Native]
    APP -->|On-Device Camera / Gallery 224x224| ONNX[MobileNetV3-Large ONNX<br/>15 Indian Dishes]
    APP -->|EAN / UPC Barcode Scan| OFF[Open Food Facts v3 API]
    APP -->|Ingredients Text| API[FastAPI Backend - api.py]
    API -->|POST /predict| NOVA[NOVA Classifier<br/>nova_model.joblib]
    API -->|/indian-foods/search| CSV[(Indian Food DB v3 CSV)]
    API -->|/auth, /diary, /history, /reports| SQL[(SQLite Tracker DB)]
    APP -->|Offline Fallback & Cache| LOCAL[(AsyncStorage + Bundled INDB JSON)]
```

---

## App Screenshots

### Core Scanning & Food Recognition

| Home Dashboard | AI Food Scanner | AI Recognition Result | Barcode Product & NOVA |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/home_dashboard.png" alt="Home Dashboard" width="190" /> | <img src="docs/screenshots/ai_food_scanner.png" alt="AI Food Scanner" width="190" /> | <img src="docs/screenshots/ai_result_vada_pav.png" alt="AI Food Recognition Result" width="190" /> | <img src="docs/screenshots/barcode_product_nova.png" alt="Barcode Product Details & NOVA" width="190" /> |

### Food Search, Manual Entry & Daily Nutrition

| Indian Food Search | Manual Food Entry | Daily Nutrition | Nutrition Dashboard |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/food_search.png" alt="Indian Food Search" width="190" /> | <img src="docs/screenshots/manual_food_entry.png" alt="Manual Food Entry" width="190" /> | <img src="docs/screenshots/daily_nutrition.png" alt="Daily Nutrition" width="190" /> | <img src="docs/screenshots/nutrition_dashboard.png" alt="Nutrition Dashboard" width="190" /> |

### Analytics, History & Profile

| Reports & Analytics | History & Filters | Profile Overview | Settings |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/reports_analytics.png" alt="Reports and Analytics" width="190" /> | <img src="docs/screenshots/history_filters.png" alt="History and Scan History" width="190" /> | <img src="docs/screenshots/profile_screen.png" alt="Profile Screen" width="190" /> | <img src="docs/screenshots/settings_screen.png" alt="Settings Screen" width="190" /> |

---

## Key Capabilities

### 1. On-Device AI Indian Food Scanner
- Runs **MobileNetV3-Large** quantized/exported to ONNX (`food_recognition_v2_mobilenetv3.onnx`) directly on the Android device via `onnxruntime-react-native` — works **100% offline**.
- Unified live camera preview (`CameraView`) and gallery image picker with EXIF-aware JPEG/PNG decoding and crop/normalization preprocessing (`224×224`, ImageNet mean/std).
- Supports **15 Indian dish classes**:
  `Biryani` · `Chole Bhature` · `Samosa` · `Dal` · `Dhokla` · `Dosa` · `Jalebi` · `Poha` · `Gulab Jamun` · `Naan` · `Pakora` · `Paneer Dish` · `Pani Puri` · `Pav Bhaji` · `Vada Pav`
- Includes blur-variance quality checks, low-confidence (`< 0.60`) and ambiguous top-2 margin (`< 0.15`) safeguards, manual dish correction fallback, confidence score persistence in scan history, and direct mapping to Indian nutrition records (`ai_scan` attribution).

### 2. Packaged Barcode Scanner & NOVA Classifier
- Scans `EAN-13`, `EAN-8`, `UPC-A`, and `UPC-E` barcodes in real time with `expo-camera`.
- Fetches product nutrition & ingredients from **Open Food Facts v3** (`world.openfoodfacts.org`).
- Runs an independent **scikit-learn TF-IDF / linear classifier** (`ai_model/models/nova_model.joblib`) via FastAPI (`POST /predict`) to predict human-readable **NOVA processing groups (NOVA 1–4)** completely separate from food-image recognition.

### 3. Unified Indian Food Database (8,768+ Records)
- Combines **INDB Core (`1,014` traditional foods & recipes)**, **PackSense Packaged Foods (`7,754` products)**, and **AI Recognition Extension / Calculated Composite Recipes** into an offline-capable client index (`NutriScanApp/src/data/`) synchronized with the backend CSV index (`ai_model/dataset/processed/nutriscan_indian_food_database_v3.csv`).
- Supports fuzzy/alias search, regional & dietary filters (`Vegetarian`, `Non-Vegetarian`, `Eggetarian`), record-type filters, food-specific serving weights (e.g., plate, piece, katori, bowl, grams/ml), and explicit data-verification badges (`Verified`, `Calculated Estimate · Needs Review`, missing nutrients preserved honestly as `Not reported`).

### 4. Daily Nutrition Diary, Hydration, Weight & Analytics
- **Daily Nutrition (`HistoryAndDiaryScreen`):** Meal-grouped diary (`Breakfast`, `Lunch`, `Dinner`, `Snacks`) with calorie progress ring, macro bars (`Protein`, `Carbs`, `Fat`, `Fibre`), date navigation, inline edit with automatic food-specific rescaling, Favorites, and Reusable Custom Foods.
- **Hydration & Weight (`WaterWeightScreen`):** Quick water presets, custom intake/goals, and weekly/monthly weight trend tracking.
- **Reports & Searchable History (`ReportsScreen`, `HistoryScreen`, `HistoryRecordDetailScreen`):** Local-timezone weekly/monthly reports without fabricated days, unified Scan + Diary history with source/date/NOVA filters, and direct navigation links to logged Daily Nutrition entries or interactive Food Details.
- **Offline-First Sync:** Guest mode works offline immediately with AsyncStorage persistence (`nutriscan.tracking_v1`); signing in syncs idempotently (`client_request_id`) with SQLite on the FastAPI backend.

### 5. Security, Navigation & Design System
- Complete Light & Dark themes (`src/theme/designSystem.js`), 4-item state-driven bottom navigation (`Home`, `Scan`, `Daily Nutrition`, `Profile`), unified Android hardware Back handling, `expo-secure-store` session tokens, CORS/HTTPS middleware, and sliding-window rate limiting on auth & API routes.

---

## Repository Structure

```text
NutriScan/
├── NutriScanApp/                        # Expo React Native Android application
│   ├── App.js                           # State-driven router, Home, Scanner & sync orchestration
│   ├── src/
│   │   ├── components/                  # BottomNavBar, UiPrimitives, NutriScanLogo, SettingsUi, InAppFoodCameraModal
│   │   ├── data/                        # Embedded Indian Food DB JSON bundles (INDB + PackSense + Extensions)
│   │   ├── screens/                     # 16 modular screens (FoodRecognition, FoodDetails, Diary, Profile, Reports, etc.)
│   │   ├── services/                    # On-device ONNX service, offline/online DB service, userApi, foodApi, local store
│   │   ├── theme/                       # Light/Dark design tokens & typography
│   │   └── utils/                       # Nutrition scaling, preprocessing, history merging, navigation helpers
│   ├── assets/
│   │   ├── models/food_recognition_v2_mobilenetv3/   # Bundled ONNX model (.onnx) & class mapping
│   │   └── nutriscan_official_logo.png
│   ├── plugins/                         # Expo config plugin (LAN cleartext HTTP permission for local dev)
│   ├── tests/                           # 195 automated Node unit & regression tests
│   └── reports/                         # Stage-by-stage verification & audit reports
├── ai_model/                            # FastAPI backend, ML models & dataset pipelines
│   ├── api.py                           # FastAPI app entrypoint, /health, /predict, /indian-foods/*
│   ├── auth_and_tracker_routes.py       # /auth/*, /profile, /diary, /history, /water, /weight, /goals, /reports, /account/*
│   ├── indian_food_service.py           # Pure-stdlib search & lookup over nutriscan_indian_food_database_v3.csv
│   ├── security_middleware.py           # Rate limiting, CORS & HTTPS enforcement middleware
│   ├── user_db.py & tracker_db.py       # SQLite persistence layer for accounts, scans, diary & analytics
│   ├── models/
│   │   ├── nova_model.joblib            # Trained NOVA text classifier
│   │   └── food_recognition_v2_mobilenetv3/   # MobileNetV3 checkpoints, ONNX export & evaluation reports
│   ├── dataset/
│   │   ├── nova_training_data.csv       # NOVA classifier training dataset
│   │   └── processed/                   # Curated INDB & PackSense CSV databases (v2, v3)
│   ├── test_*.py                        # Backend API, DB, security & regression test suites
│   ├── requirements.txt                 # Lean production/runtime Python dependencies
│   └── .env.production.example          # Template environment variables for cloud hosting
├── .gitignore
├── LICENSE
└── README.md
```

> **Note:** Multi-gigabyte raw training image archives (`ai_model/dataset/image_recognition_v1/`, `image_recognition_v2_15class_samosa/`, `stage2_36_poha_gulab_jamun_audit/`), Python virtual environments, `node_modules/`, and private runtime `.db` files are intentionally excluded from Git via `.gitignore`.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Mobile Frontend** | React Native `0.88.1` · React `19.3.0` · Expo SDK `58` (`expo-camera`, `expo-image-picker`, `expo-image-manipulator`, `expo-secure-store`, `expo-dev-client`) |
| **On-Device ML** | `onnxruntime-react-native` · MobileNetV3-Large ONNX (`food_recognition_v2_mobilenetv3.onnx`) · `jpeg-js` |
| **Backend API** | Python · FastAPI `0.165` · Uvicorn · Pydantic v2 · SQLite |
| **Packaged NOVA ML** | `scikit-learn` · `joblib` (`nova_model.joblib`) |
| **Testing** | Node.js built-in test runner (`node --test`) · Python `unittest` · Expo Android Metro bundler |

---

## Getting Started

### Prerequisites
- **Node.js** (18+ recommended) and **npm**
- **Python** (3.10+ recommended)
- **Expo Dev Client** build on Android (or emulator / EAS dev build)

### 1. Run the FastAPI Backend (`ai_model/`)

```powershell
cd ai_model
python -m venv venv

# Windows PowerShell
.\venv\Scripts\Activate.ps1
# macOS / Linux: source venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

python -m uvicorn api:app --host 0.0.0.0 --port 8000
```

Verify the server is live at `http://127.0.0.1:8000/health` (or `http://<YOUR_LAN_IP>:8000/docs` for interactive Swagger UI).

### 2. Run the Android App (`NutriScanApp/`)

Point the app to your PC's LAN IPv4 address if testing on a physical phone (replace `<YOUR_LAN_IP>` with your host IP; loopback `localhost`/`127.0.0.1` is automatically rejected on device by `resolveApiBaseUrl` in `src/services/foodApi.js`):

```powershell
cd NutriScanApp
npm ci

$env:EXPO_PUBLIC_API_URL = "http://<YOUR_LAN_IP>:8000"
npx expo start --dev-client --lan
```

To verify the Android production JS/HBC bundle compiles cleanly:

```powershell
npx expo export --platform android --output-dir .metro_export_tmp --clear
```

---

## Backend API Overview

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check (`model_loaded`, `indian_food_db_loaded`, record count, DB readiness) |
| `POST` | `/predict` | Predict NOVA processing group (`1–4`) from ingredient list text |
| `GET` | `/indian-foods/search` | Search Indian food database with region, category, dietary & record-type filters |
| `GET` | `/indian-foods/filters` | Retrieve available food database filters & total counts |
| `GET` | `/indian-foods/{record_id}` | Fetch detailed nutrition record by ID |
| `POST` | `/auth/register`, `/auth/login`, `/auth/logout` | Account creation, token auth & session teardown |
| `GET` / `PUT` | `/profile`, `/goals` | Read/update health profile & daily nutrition/water goals |
| `GET` / `POST` / `PUT` / `DELETE` | `/diary`, `/water`, `/weight`, `/custom-foods` | Daily nutrition entries, water intake, weight trend & custom food CRUD |
| `GET` / `POST` / `DELETE` | `/history`, `/history/link-diary` | Scan history logging (`ai_scan` / `barcode`) and linking to diary entries |
| `GET` / `POST` / `DELETE` | `/favorites`, `/reports/summary`, `/dashboard/summary` | Favorites management, daily summary & weekly/monthly analytics |
| `GET` / `POST` | `/account/privacy`, `/account/export`, `/account/delete` | Account transparency, JSON data export & permanent deletion |

For production deployments, review [ai_model/.env.production.example](ai_model/.env.production.example) and attach persistent storage for `NUTRISCAN_DATA_DIR`.

---

## Running Automated Tests

### Frontend Tests (195 tests)
```powershell
node --test NutriScanApp\tests\*.test.mjs
```

### Backend Tests
```powershell
cd ai_model
python -m unittest test_stage2_55_ai_scan_corrections.py test_phase2_indian_db.py test_phase4_backend_api.py test_phase9_10_backend_api.py test_phase11_security_reliability.py test_phase12_security.py
```

---

## Model Integrity & Data Governance

- The **on-device food-image classifier** (`food_recognition_v2_mobilenetv3.onnx`) and the **NOVA ingredient-processing classifier** (`nova_model.joblib`) operate **strictly independently** — image classification never guesses or overwrites NOVA group labels.
- Missing nutrients remain explicitly **`Not reported`** and are never fabricated as `0`. Calculated composite recipes carry a clear **`Calculated Estimate · Needs Review`** status badge.

---

## License

Licensed under the [MIT License](LICENSE).
