# NutriScan — Stage 2.55 College Demonstration Walkthrough

## Prerequisites Before Starting Demo

1. **Android Device / Dev Client:** Open the NutriScan Expo Dev Client APK on the Android phone connected via ADB/LAN to Metro (`npx expo start --dev-client`) or running the latest JS bundle.
2. **Backend Dependency Checklist:**
   - **Works Completely Offline (No Internet / No Backend Required):** Home Dashboard, AI Food Scanner (`MobileNetV3-Large` ONNX on-device inference + camera/gallery capture), Offline Unified Indian Food DB Search (`8,773` records), Manual Food Entry, Food Details serving scaling, Daily Nutrition logging, Water & Weight tracking, Custom Foods & Favorites local storage, History filtering, and Reports & Analytics from local data.
   - **Requires Local FastAPI Backend (`port 8000` on LAN, matching `DEFAULT_LAN_API_URL` / `EXPO_PUBLIC_API_URL`):** User Registration & Login (`POST /auth/register`, `/auth/login`), Profile & Measurement cloud updates (`PUT /profile`), AI NOVA processing level prediction on barcode ingredient strings (`POST /predict`), server-side Indian Food search results, and cloud synchronization (`POST /diary`, `/water`, `/weight`, `/custom-foods`, `/favorites`, `/scan-history`, `/reports/summary`).
   - **Requires Public Internet:** Open Food Facts v3 Barcode product lookup (`world.openfoodfacts.org`) and loading remote product photos.

---

## Recommended 13-Step Live Demonstration Sequence

1. **Home Dashboard (`screen === "home"`):**
   - Point out the official **NutriScan** logo (`Scan. Track. Eat Smarter.`), **Light / Dark theme toggle** (`☀️` / `🌙`), and persistent 4-item bottom navigation (`Home | Scan | Daily Nutrition | Profile`).
   - Highlight the Forest **Today's Nutrition** calorie ring card, Protein/Carbs/Fat/Fibre breakdown (noting how missing fibre explicitly displays `"Unavailable"` rather than inventing `0`), Water progress, Quick Actions, Recent Food Activity, and NOVA Guide card.

2. **Open AI Food Scanner (`Scan` -> `AI Food Scan`):**
   - Switch between `AI Food Scan` and `Barcode Scan` using the top segmented mode tabs to demonstrate unified scanner framing and smooth camera handoffs.

3. **Capture or Select a Food Image:**
   - Frame a supported Indian dish inside the emerald corner guide (or tap **Gallery** to choose a clear test image from the 15 supported classes such as *Biriyani*, *Dosa*, *Dhokla*, *Samosa*, *Paneer Dish*, *Pav Bhaji*, or *Gulab Jamun*).

4. **AI Recognition Results & Nutrition Preview:**
   - Explain the on-device `MobileNetV3-Large` (`224×224`) ONNX execution timing (`Preprocess ms` + `Infer ms`), confidence badge (`High Confidence` vs `Needs Manual Confirm`), Top 3 candidates, 15-class manual override chips, and interactive `0.5× / 1× / 1.5× / 2×` serving multipliers.
   - Mention safety guards: blurry/low-confidence photos never claim high certainty and prompt manual confirmation or Indian Food DB search.

5. **Continue to Nutrition & Save to Daily Nutrition:**
   - Tap `Continue to ... Nutrition →` -> verify active serving calories, macros, micronutrients (if available in INDB), and tap `Add to <Meal>` -> note Daily Nutrition updates immediately.

6. **Barcode Scanner (`Scan` -> `Barcode Scan`):**
   - Scan a packaged food barcode (or use `Enter Barcode Manually` with a valid barcode when demoing indoors without a barcode packet; requires internet for Open Food Facts lookup).

7. **Barcode Product Details & NOVA Classification:**
   - Show product details, extracted nutrition per 100 g/100 ml, serving presets (`100 g`, `1 piece`, `1 bowl`, `1 plate`, `Custom grams`), `- / +` steppers, missing nutrition clarity (`"Not reported"` / `"Missing (not 0)"`), and the human-readable **NOVA Group (`1` Minimally Processed to `4` Ultra-Processed)** classification predicted from ingredients via the FastAPI `/predict` service (distinct from image recognition). Open **NOVA Guide** to show all 4 visual tiers.

8. **Food Search (`Search Food`) & Manual Food Entry:**
   - Tap the Home Search bar to show keyboard focus, recent search chips, regional/dietary/type filters, tabular macro strips, and `★ Favs` shortcut.
   - Open `Manual Entry` -> demonstrate `per_100` vs `per_portion` scaling preview, `- / +` steppers, category suggestion chips, and saving an optional reusable Custom Food.

9. **Daily Nutrition, Water Tracking & Nutrition Goals:**
   - Open `Daily Nutrition` -> demonstrate quick water presets (`+100 / +200 / +250 / +500 ml`), date switcher (`Yesterday` / `Today` banner), Meal Split percentages, Favorites/Custom sub-tabs (`Recent` vs `A–Z`, `View Details`, 1-tap `Add`), and `⚙ Edit Goals` (live calorie target update).

10. **History (`Settings` / Home / Daily Nutrition -> Full History):**
    - Show unified chronological History mixing AI Scans (`Image AI`), Barcode Scans (`Barcode`), and Diary meals (`Today` / `Yesterday` grouping), demonstrating source filters, date range filters, NOVA `1–4` filter, search, Record Details screen, and safe deletion confirmation.

11. **Profile & Health Information (`Profile` bottom tab):**
    - Show the Profile Dashboard (`NutriScanLogo`, initials, `YOUR HEALTH & GOAL SUMMARY` hero card), open `Personal Information` (preserving health targets on save), and open `Health Information` (showing the `"Estimate Only"` BMI & TDEE badge distinctly separated from user-entered height/weight/preferences, plus the direct shortcut to `Nutrition Preferences`).

12. **Reports & Analytics (`Profile -> Reports & Analytics`):**
    - Toggle `Weekly (7 Days)` and `Monthly (30 Days)`, step backward (`←`) into an earlier period to demonstrate historical isolation (noting `"Today's Daily Nutrition totals remain unchanged"`), and cycle across all 7 trend metrics (`Calories | Protein | Carbs | Fat | Fibre | Water | Weight`) plus Meal Averages and Frequent Foods.

13. **Settings, Privacy & About NutriScan (`Settings` gear):**
    - Toggle **Light / Dark theme**, open **Notifications & Reminders** (honestly showing `"Saved Locally Only"` for OS alarms), **Privacy & Data** (showing on-device AsyncStorage + private SQLite summary & JSON view), and **About NutriScan** (`Scan. Track. Eat Smarter.` + data sources & `MobileNetV3-Large` summary).
