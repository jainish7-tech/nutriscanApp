import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  AI_PREVIEW_MULTIPLIERS,
  buildUserInitials,
  computeCalorieRingMetrics,
  formatRecentEntrySubtitle,
  scaleAiFoodPreview
} from "../src/utils/group2UiHelpers.js";
import { DARK_THEME, LIGHT_THEME } from "../src/theme/designSystem.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 2 (1): computeCalorieRingMetrics handles 0%, 50%, 100%, exceeded and invalid inputs cleanly", () => {
  const zero = computeCalorieRingMetrics(0, 2000);
  assert.equal(zero.percent, 0);
  assert.equal(zero.remaining, 2000);
  assert.equal(zero.exceeded, 0);
  assert.equal(zero.isExceeded, false);
  assert.equal(zero.rightHalfDeg, -135);
  assert.equal(zero.leftHalfDeg, -135);

  const half = computeCalorieRingMetrics(1000, 2000);
  assert.equal(half.percent, 50);
  assert.equal(half.rightHalfDeg, 45);
  assert.equal(half.leftHalfDeg, -135);

  const exact = computeCalorieRingMetrics(2000, 2000);
  assert.equal(exact.percent, 100);
  assert.equal(exact.rightHalfDeg, 45);
  assert.equal(exact.leftHalfDeg, 45);
  assert.equal(exact.remaining, 0);
  assert.equal(exact.isExceeded, false);

  const over = computeCalorieRingMetrics(2400, 2000);
  assert.equal(over.percent, 120);
  assert.equal(over.remaining, 0);
  assert.equal(over.exceeded, 400);
  assert.equal(over.isExceeded, true);
  assert.equal(over.clampedRatio, 1);
  assert.equal(over.rightHalfDeg, 45);
  assert.equal(over.leftHalfDeg, 45);

  const bad = computeCalorieRingMetrics(NaN, 0);
  assert.equal(bad.percent, 0);
  assert.equal(bad.goal, 0);
  assert.equal(bad.rightHalfDeg, -135);
});

test("Stage 2.54 Group 2 (2): buildUserInitials and formatRecentEntrySubtitle handle real & empty user/entry states", () => {
  assert.equal(buildUserInitials(null), "NS");
  assert.equal(buildUserInitials({ user: { full_name: "Jainish Patel" } }), "JP");
  assert.equal(buildUserInitials({ user: { email: "test@nutriscan.app" } }), "T");

  const sub = formatRecentEntrySubtitle({
    meal_type: "lunch",
    quantity: 1,
    unit: "bowl",
    created_at: "2026-12-07T07:15:00Z"
  });
  assert.match(sub, /^Lunch · 1 bowl/);
  assert.equal(formatRecentEntrySubtitle(null), "Logged food");
});

test("Stage 2.54 Group 2 (3): scaleAiFoodPreview scales valid metrics and preserves missing nutrients as null", () => {
  const sampleFood = {
    name: "Dhokla",
    kcal: 160,
    protein: 5.7,
    carbs: 28.4,
    fat: 2.5,
    fiber: null,
    servingUnit: "piece",
    servingGrams: 50
  };
  const std = scaleAiFoodPreview(sampleFood, 1);
  assert.equal(std.grams, 50);
  assert.equal(std.totals.calories_kcal, 80);
  assert.equal(std.totals.protein_g, 2.9);
  assert.equal(std.totals.fiber_g, null);

  const dbl = scaleAiFoodPreview(sampleFood, 2);
  assert.equal(dbl.grams, 100);
  assert.equal(dbl.totals.calories_kcal, 160);
  assert.equal(dbl.totals.fiber_g, null);

  assert.equal(AI_PREVIEW_MULTIPLIERS.length, 4);
  assert.equal(scaleAiFoodPreview(null, 1), null);
});

test("Stage 2.54 Group 2 (4): Pure-RN CalorieProgressRing, ScannerModeTabs & no unsupported dependencies or external image URLs", () => {
  const uiSrc = fs.readFileSync(path.join(APP_ROOT, "src", "components", "UiPrimitives.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  const pkgSrc = fs.readFileSync(path.join(APP_ROOT, "package.json"), "utf8");

  assert.doesNotMatch(pkgSrc, /react-native-svg/);
  assert.doesNotMatch(pkgSrc, /@expo\/vector-icons/);
  assert.doesNotMatch(appSrc, /lh3\.googleusercontent\.com/);
  assert.doesNotMatch(foodRecSrc, /lh3\.googleusercontent\.com/);
  assert.doesNotMatch(uiSrc, /lh3\.googleusercontent\.com/);

  assert.match(uiSrc, /export function CalorieProgressRing\(/);
  assert.match(uiSrc, /export function ScannerModeTabs\(/);
  assert.match(uiSrc, /AI Food Scan/);
  assert.match(uiSrc, /Barcode Scan/);

  // Light and Dark theme tokens stay intact
  assert.equal(LIGHT_THEME.fiberColor, "#009080");
  assert.equal(DARK_THEME.fiberColor, "#2DD4BF");
});

test("Stage 2.54 Group 2 (5): Home Dashboard integrates Stitch Search focus, Hero Ring, Fibre, Water, Quick Actions & Recent Activity", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.match(appSrc, /indianSearchInputRef/);
  assert.match(appSrc, /openIndianSearch\(\{\s*autoFocus:\s*true\s*\}\)/);
  assert.match(appSrc, /ref=\{indianSearchInputRef\}/);
  assert.match(appSrc, /<CalorieProgressRing/);
  assert.match(appSrc, /theme\.fiberColor/);
  assert.match(appSrc, /Water Intake/);
  assert.match(appSrc, /Recent Food Activity/);
  assert.match(appSrc, /UNIFIED FOOD SCANNER/);
  assert.match(appSrc, />Home</);
  assert.match(appSrc, />Scan</);
  assert.match(appSrc, />Daily Nutrition</);
  assert.match(appSrc, />Profile</);
});

test("Stage 2.54 Group 2 (6): Unified Food Scanner & AI Results preserve ONNX/Barcode logic while cleanly switching modes", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");

  // Unified mode switching with safe cleanup
  assert.match(appSrc, /const switchToAiFoodScan = \(\) => \{\s*resetScannerState\(\{\s*clearSelectedProduct:\s*true\s*\}\);\s*setScreen\("food_recognition"\);/);
  assert.match(appSrc, /<UnifiedScannerHeader[\s\S]*activeMode="barcode"/);
  assert.match(appSrc, /key=\{`barcode-cam-\$\{scannerSessionKey\}`\}/);
  assert.match(appSrc, /Place the product barcode inside the frame/);
  assert.match(appSrc, /Enter Barcode Manually/);
  assert.match(appSrc, /Retry Lookup/);

  // AI Scanner & Results Stitch integration
  assert.match(foodRecSrc, /if \(inAppCameraOpen\) \{\s*return \(\s*<InAppFoodCameraModal/);
  assert.match(foodRecSrc, /<UnifiedScannerHeader[\s\S]*activeMode="ai"/);
  assert.match(foodRecSrc, /Place your food inside the frame/);
  assert.match(foodRecSrc, /Food Recognition Result/);
  assert.match(foodRecSrc, /AUTO NUTRITION LOOKUP/);
  assert.match(foodRecSrc, /Nutrition Summary/);
  assert.match(foodRecSrc, /AI_PREVIEW_MULTIPLIERS\.map/);
  assert.match(foodRecSrc, /Nutrition details are unavailable for this match/);
  assert.match(foodRecSrc, /Continue to \$\{activeClassObj\.displayName\} Nutrition/);
});
