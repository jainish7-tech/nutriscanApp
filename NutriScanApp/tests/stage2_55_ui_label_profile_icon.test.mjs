import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("UI Update (1): Home Food Recognition action uses concise 'Food Scan' label while keeping icon & navigation", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.doesNotMatch(appSrc, /Recognize Indian Dish/);
  assert.match(appSrc, /onPress=\{openFoodRecognition\}[\s\S]*?📷\s+Food Scan/);
});

test("UI Update (2): Bottom navigation Profile tab uses ProfilePersonIcon silhouette while preserving order & Daily Nutrition clock icon", () => {
  const navSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/BottomNavBar.js"), "utf8");
  assert.match(navSrc, /export function ProfilePersonIcon/);
  assert.match(navSrc, /export function DailyNutritionClockIcon/);
  assert.match(navSrc, /labelText === "Profile" \?\s*\(\s*<ProfilePersonIcon[\s\S]*color=\{color\}[\s\S]*size=\{22\}[\s\S]*strokeWidth=\{active \? 2\.1 : 1\.65\}/);

  const navConsumers = [
    "App.js",
    "src/screens/FoodRecognitionScreen.js",
    "src/screens/HealthProfileScreen.js",
    "src/screens/HistoryAndDiaryScreen.js",
    "src/screens/ReportsScreen.js"
  ];
  for (const rel of navConsumers) {
    const src = fs.readFileSync(path.join(APP_ROOT, rel), "utf8");
    assert.doesNotMatch(src, /<BottomNavTab[^>]*icon=["'][○●]["'][^>]*>Profile<\/BottomNavTab>/, `${rel} still uses circle glyph on Profile tab`);
    assert.match(src, /DailyNutritionClockIcon/, `${rel} must preserve DailyNutritionClockIcon`);
    assert.match(src, />Profile<\/BottomNavTab>/, `${rel} missing Profile BottomNavTab`);
  }
});
