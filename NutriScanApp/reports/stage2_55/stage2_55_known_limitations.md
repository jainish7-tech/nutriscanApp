# NutriScan — Stage 2.55 Known Limitations & Demo Environment Notes

## 1. Connectivity & Backend Dependencies

- **FastAPI Backend (`http://10.72.22.198:8000` / `EXPO_PUBLIC_API_URL`):**
  - Authentication (`Sign In`, `Register`, `Change Password`), cloud profile edits (`PUT /profile`), NOVA ingredient classification (`POST /predict`), server-side Indian Food search, and multi-device sync require the Python FastAPI server running on port `8000` on the same LAN/hotspot as the Android device.
  - Loopback URLs (`localhost`, `127.0.0.1`) are intentionally rejected on Android because they resolve to the phone itself rather than the host computer.
  - When the backend is unreachable, NutriScan falls back automatically to the `8,773`-record unified offline Indian Food database and offline local AsyncStorage tracking (`nutritionTrackingStore.v1.js`), and displays clear status notices instead of fabricated server predictions.
- **Open Food Facts Barcode Lookup & Product Images:**
  - Barcode product lookups (`world.openfoodfacts.org/api/v3/product`) and remote product photos require active internet access. Previously unknown barcodes prompt manual entry (`Add Product Manually`) rather than inventing product macros.

## 2. Offline-First & Sync Scope Boundaries

- **Offline Sync Queue:** Offline logs (`diary`, `water`, `weight`, `scanHistory`, `customFoods`, `favoriteFoods`) remain preserved across refreshes via idempotent negative-ID & `client_request_id` merge helpers; however, local offline creations written *while completely signed out (`local` key)* stay under the guest namespace and do not automatically migrate into a subsequently registered/logged-in user's server database without re-entry or manual export.
- **Dietary Fibre Target Persistence:** `fiber_goal_g` is persisted locally via AsyncStorage alongside synced targets (`calories_kcal`, `protein_g`, `carbs_g`, `fat_g`, `water_ml`) because the backend SQLite `/profile` schema was kept unchanged per project safeguards.
- **Personal Identity Edits Offline:** Editing Personal/Health identity fields (`Full Name`, `Age`, `DOB`, `Height`, `Profile Weight`, `Activity`) requires an authenticated session (`PUT /profile`), and account email remains account-managed read-only (`forgot_password_screen` omitted because SMTP email reset is unsupported).

## 3. Native APK & Platform Boundaries (No APK Rebuild Performed)

- **Native Notifications (`NotificationSettingsScreen`):** Reminder master switch, meal/water/weight reminder times, and weekly summary toggles persist locally, while OS background alarm scheduling is explicitly reported as unavailable (`"Saved Locally Only"`) because `expo-notifications` is not linked in the current Dev Client APK.
- **Native Launcher Icon / Boot Splash & Web Fonts:** Updating Android launcher `icon.png`, native splash screen, or linking custom fonts (`expo-font`) requires an EAS/native APK rebuild and was intentionally omitted; in-app JS headers/cards render `nutriscan_official_logo.png` cleanly with system typography and `tabular-nums`.
- **Report File Downloads:** Reports & Analytics intentionally omits CSV/PDF file export triggers because file-system download generation is not backed by an export endpoint in the current APK (account JSON summary view/export is available in `Privacy & Data` / `Profile -> Account Security`).

## 4. Physical Device Verification Status

- Automated Node checks and Android Metro bundle verification passed cleanly on the development workstation; **physical Android end-to-end walkthrough verification remains pending** until your live device check is completed.
