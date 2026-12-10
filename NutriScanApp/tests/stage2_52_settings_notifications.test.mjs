import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

import {
  DEFAULT_USER_PREFERENCES,
  createDefaultUserPreferences,
  formatTime12h,
  getNotificationCapabilityStatus,
  loadUserPreferences,
  resetUserPreferences,
  saveUserPreferences,
  updateNotificationPreferences,
  validateNotificationPrefs,
  validateTimeHm
} from "../src/services/userPreferencesStore.v1.js";
import {
  DEFAULT_NUTRITION_GOALS,
  computeLocalDashboardSummary,
  resolveEffectiveGoals,
  validateNutritionGoals
} from "../src/utils/nutritionCalculator.js";
import { loadTrackingSnapshot, saveLocalGoals } from "../src/services/nutritionTrackingStore.v1.js";
import { loadThemeMode, saveThemeMode } from "../src/services/userApi.js";
import { MODEL_CLASSES } from "../src/utils/foodImagePreprocess.js";
import { getUnifiedOfflineFoodsCount } from "../src/services/indianFoodService.js";
import { getNovaClassificationInfo } from "../src/utils/productHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

function createMemoryStorage() {
  const map = new Map();
  return {
    async getItem(k) {
      return map.has(k) ? map.get(k) : null;
    },
    async setItem(k, v) {
      map.set(k, String(v));
    },
    async removeItem(k) {
      map.delete(k);
    }
  };
}

test("Stage 2.52: reminder time validation, formatting & preference validation rules", () => {
  assert.deepEqual(validateTimeHm("08:30"), { valid: true, error: "", time: "08:30" });
  assert.deepEqual(validateTimeHm("23:59"), { valid: true, error: "", time: "23:59" });
  assert.equal(validateTimeHm("25:00").valid, false);
  assert.equal(validateTimeHm("8:30").valid, false);
  assert.equal(validateTimeHm("invalid").valid, false);
  assert.equal(validateTimeHm(null).valid, false);

  assert.equal(formatTime12h("00:15"), "12:15 AM");
  assert.equal(formatTime12h("08:30"), "8:30 AM");
  assert.equal(formatTime12h("13:05"), "1:05 PM");
  assert.equal(formatTime12h("bad", "—"), "—");

  const validPrefs = createDefaultUserPreferences().notifications;
  assert.equal(validateNotificationPrefs(validPrefs).valid, true);

  // Reject water reminder window where startTime >= endTime
  const badWindow = createDefaultUserPreferences().notifications;
  badWindow.waterReminders.startTime = "21:00";
  badWindow.waterReminders.endTime = "09:00";
  const checkWindow = validateNotificationPrefs(badWindow);
  assert.equal(checkWindow.valid, false);
  assert.match(checkWindow.error, /earlier than end time/i);

  // Reject invalid meal reminder time
  const badMealTime = createDefaultUserPreferences().notifications;
  badMealTime.mealReminders.lunch.time = "99:99";
  assert.equal(validateNotificationPrefs(badMealTime).valid, false);
});

test("Stage 2.52: reminder preferences & master toggle persist offline across restart without losing sub-schedules", async () => {
  const storage = createMemoryStorage();
  const initial = await loadUserPreferences(7, storage);
  assert.equal(initial.notifications.masterEnabled, false);
  assert.equal(initial.notifications.mealReminders.breakfast.time, "08:30");

  // Enable master + customize lunch & water reminders
  const next = createDefaultUserPreferences().notifications;
  next.masterEnabled = true;
  next.mealReminders.breakfast = { enabled: true, time: "07:45" };
  next.mealReminders.lunch = { enabled: true, time: "13:15" };
  next.waterReminders = { enabled: true, intervalHours: 3, startTime: "09:00", endTime: "20:00" };
  next.weightReminders = { enabled: true, time: "07:00", frequency: "weekly" };

  await updateNotificationPreferences(next, 7, storage);
  let reloaded = await loadUserPreferences(7, storage);
  assert.equal(reloaded.notifications.masterEnabled, true);
  assert.equal(reloaded.notifications.mealReminders.breakfast.enabled, true);
  assert.equal(reloaded.notifications.mealReminders.breakfast.time, "07:45");
  assert.equal(reloaded.notifications.waterReminders.intervalHours, 3);
  assert.equal(reloaded.notifications.weightReminders.frequency, "weekly");

  // Turn master switch OFF -> individual times & switches stay saved for when user re-enables
  await updateNotificationPreferences({ ...reloaded.notifications, masterEnabled: false }, 7, storage);
  reloaded = await loadUserPreferences(7, storage);
  assert.equal(reloaded.notifications.masterEnabled, false);
  assert.equal(reloaded.notifications.mealReminders.breakfast.enabled, true);
  assert.equal(reloaded.notifications.mealReminders.breakfast.time, "07:45");

  // Guest ('local') namespace stays isolated from user 7
  const guest = await loadUserPreferences(null, storage);
  assert.equal(guest.notifications.mealReminders.breakfast.time, "08:30");

  // Reset restores defaults cleanly
  await resetUserPreferences(7, storage);
  const resetSnap = await loadUserPreferences(7, storage);
  assert.deepEqual(resetSnap.notifications, DEFAULT_USER_PREFERENCES.notifications);
});

test("Stage 2.52: honest notification capability reporting & zero native notification packages installed", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "package.json"), "utf8"));
  assert.equal(Boolean(pkg.dependencies?.["expo-notifications"]), false);

  const cap = getNotificationCapabilityStatus();
  assert.equal(cap.nativeSupported, false);
  assert.equal(cap.canScheduleOSNotifications, false);
  assert.equal(cap.mode, "preferences_only");
  assert.match(cap.bannerMessage, /future APK rebuild|future native/i);
});

test("Stage 2.52: theme persistence, nutrition goal fiber_goal_g preservation & offline privacy snapshot", async () => {
  const storage = createMemoryStorage();
  await saveThemeMode("dark", storage);
  assert.equal(await loadThemeMode(storage), "dark");
  await saveThemeMode("light", storage);
  assert.equal(await loadThemeMode(storage), "light");

  // Nutrition preferences validation + fiber_goal_g preservation over server sync profile
  const check = validateNutritionGoals({
    calories_kcal: 2100,
    protein_g: 125,
    carbs_g: 230,
    fat_g: 68,
    fiber_g: 36,
    water_ml: 2600
  });
  assert.equal(check.valid, true);
  await saveLocalGoals(check.goals, 12, storage);
  const snap = await loadTrackingSnapshot(12, storage);
  const eff = resolveEffectiveGoals(snap.goals, {
    daily_calorie_goal: 2000,
    protein_goal_g: 100
  });
  assert.equal(eff.calories_kcal, 2100);
  assert.equal(eff.fiber_g, 36);
  const dash = computeLocalDashboardSummary([], {}, "2026-12-08", [], [], eff);
  assert.equal(dash.goals.fiber_g, 36);
  assert.equal(dash.goals.water_ml, 2600);
});

test("Stage 2.52: Settings screens wiring, logout confirmation modal & core/AI/NOVA/nav preservation", () => {
  const requiredScreens = [
    "src/components/SettingsUi.js",
    "src/services/userPreferencesStore.v1.js",
    "src/screens/SettingsScreen.js",
    "src/screens/NotificationSettingsScreen.js",
    "src/screens/NutritionPreferencesScreen.js",
    "src/screens/PrivacyDataScreen.js",
    "src/screens/AboutNutriScanScreen.js"
  ];
  for (const rel of requiredScreens) {
    assert.ok(fs.existsSync(path.join(APP_ROOT, rel)), `Missing expected Stage 2.52 file: ${rel}`);
  }

  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  for (const route of [
    'screen === "settings"',
    'screen === "settings_notifications"',
    'screen === "settings_nutrition"',
    'screen === "settings_privacy"',
    'screen === "settings_about"'
  ]) {
    assert.ok(appSrc.includes(route), `Missing route in App.js: ${route}`);
  }

  // Logout confirmation modal wired on both SettingsScreen & HealthProfileScreen
  const settingsSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/SettingsScreen.js"), "utf8");
  const profileSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HealthProfileScreen.js"), "utf8");
  const notifSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/NotificationSettingsScreen.js"), "utf8");
  const privacySrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/PrivacyDataScreen.js"), "utf8");
  const aboutSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/AboutNutriScanScreen.js"), "utf8");

  assert.match(settingsSrc, /ConfirmActionModal/);
  assert.match(profileSrc, /ConfirmActionModal/);
  assert.match(profileSrc, /onOpenSettings/);
  assert.match(notifSrc, /getNotificationCapabilityStatus/);
  assert.match(notifSrc, /TimePickerModal/);
  assert.match(privacySrc, /fetchAccountPrivacy/);
  assert.match(privacySrc, /onExportAccountData/);
  assert.match(privacySrc, /onDeleteAccount/);
  assert.match(aboutSrc, /NutriScanLogo/);

  // Exact bottom navigation preserved (Home, Scan, Daily Nutrition, Profile)
  const bottomNavBlock = appSrc.slice(appSrc.indexOf("{/* BOTTOM NAVIGATION */}"));
  assert.ok(bottomNavBlock.includes(">Home<"));
  assert.ok(bottomNavBlock.includes(">Scan<"));
  assert.ok(bottomNavBlock.includes(">Daily Nutrition<"));
  assert.ok(bottomNavBlock.includes(">Profile<"));
  assert.equal(bottomNavBlock.includes(">Diary<"), false);

  // Preserved datasets, AI model & NOVA labels
  const coreHash = crypto
    .createHash("sha256")
    .update(fs.readFileSync(path.join(APP_ROOT, "src/data/indianFoodsCore.json")))
    .digest("hex");
  assert.equal(coreHash, "b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987");
  assert.equal(getUnifiedOfflineFoodsCount(), 8773);
  assert.equal(MODEL_CLASSES.length, 15);
  assert.equal(getNovaClassificationInfo(4).label, "Ultra-Processed");
  assert.deepEqual(DEFAULT_NUTRITION_GOALS, {
    calories_kcal: 2000,
    protein_g: 100,
    carbs_g: 250,
    fat_g: 65,
    fiber_g: 30,
    water_ml: 2000
  });
});
