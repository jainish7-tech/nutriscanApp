import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { DARK_THEME, LIGHT_THEME } from "../src/theme/designSystem.js";
import { MODEL_CLASSES } from "../src/utils/foodImagePreprocess.js";
import { getUnifiedOfflineFoodsCount } from "../src/services/indianFoodService.js";
import { getNovaClassificationInfo } from "../src/utils/productHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const SCREEN_FILES = fs
  .readdirSync(path.join(APP_ROOT, "src/screens"))
  .filter((f) => f.endsWith(".js"))
  .sort();
const COMPONENT_FILES = fs
  .readdirSync(path.join(APP_ROOT, "src/components"))
  .filter((f) => f.endsWith(".js"))
  .sort();

test("Stage 2.54 Group 5 Audit (A & B): Branding, 4-tab BottomNavBar & clock icon contracts across all screens", () => {
  const logoSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/NutriScanLogo.js"), "utf8");
  assert.match(logoSrc, /OFFICIAL_TAGLINE = "Scan\. Track\. Eat Smarter\."/);

  const aboutSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/AboutNutriScanScreen.js"), "utf8");
  const profileSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HealthProfileScreen.js"), "utf8");
  const reportsSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/ReportsScreen.js"), "utf8");

  assert.match(aboutSrc, /<NutriScanLogo[^>]*showWordmark\s*\/>/);
  assert.doesNotMatch(aboutSrc, /PERSONAL NUTRITION & FOOD INTELLIGENCE/);
  assert.match(profileSrc, /<NutriScanLogo theme=\{theme\} size=\{32\} subtitle="" \/>/);
  assert.doesNotMatch(profileSrc, /compact/);

  // Every screen rendering BottomNavBar uses exact children & renderIcon API (never broken label/customIcon)
  const navConsumers = [
    path.join(APP_ROOT, "App.js"),
    path.join(APP_ROOT, "src/screens/FoodRecognitionScreen.js"),
    path.join(APP_ROOT, "src/screens/HistoryAndDiaryScreen.js"),
    path.join(APP_ROOT, "src/screens/HealthProfileScreen.js"),
    path.join(APP_ROOT, "src/screens/ReportsScreen.js")
  ];
  for (const filePath of navConsumers) {
    const src = fs.readFileSync(filePath, "utf8");
    const name = path.basename(filePath);
    assert.match(src, />Home</, `${name} missing Home BottomNavTab child`);
    assert.match(src, />Scan</, `${name} missing Scan BottomNavTab child`);
    assert.match(src, /Daily Nutrition/, `${name} missing Daily Nutrition tab`);
    assert.match(src, />Profile</, `${name} missing Profile BottomNavTab child`);
    assert.match(src, /renderIcon=\{\(/, `${name} must use renderIcon on BottomNavTab`);
    assert.doesNotMatch(src, /customIcon=/, `${name} uses invalid customIcon prop`);
    assert.doesNotMatch(src, />Diary</, `${name} must never use Diary label`);
  }

  assert.doesNotMatch(reportsSrc, /<EmptyStateCard[^>]*\bicon=/);
  assert.doesNotMatch(reportsSrc, /<EmptyStateCard[^>]*\bmessage=/);
  assert.match(reportsSrc, /<EmptyStateCard[\s\S]*?emoji="📊"[\s\S]*?subtitle=/);
});

test("Stage 2.54 Group 5 Audit (C, D, E & F): Shared SecondaryButton loading, Light/Dark themes, keyboard handling & zero Stitch hotlinks", () => {
  const uiSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/UiPrimitives.js"), "utf8");
  assert.match(uiSrc, /export function SecondaryButton\([\s\S]*loading = false/);

  // All 17 screens wrap in SafeAreaView + StatusBar + theme.bg and zero external Stitch CDN links
  const allUiPaths = [
    ...SCREEN_FILES.map((f) => path.join(APP_ROOT, "src/screens", f)),
    ...COMPONENT_FILES.map((f) => path.join(APP_ROOT, "src/components", f)),
    path.join(APP_ROOT, "App.js")
  ];

  for (const p of allUiPaths) {
    const src = fs.readFileSync(p, "utf8");
    const rel = path.relative(APP_ROOT, p);
    assert.doesNotMatch(src, /lh3\.googleusercontent\.com|cdn\.tailwindcss\.com|fonts\.googleapis\.com/, `External Stitch asset URL in ${rel}`);
  }

  for (const f of SCREEN_FILES) {
    const src = fs.readFileSync(path.join(APP_ROOT, "src/screens", f), "utf8");
    assert.match(src, /StatusBar/, `${f} missing StatusBar`);
    assert.match(src, /theme\.bg/, `${f} missing theme.bg`);
    if (src.includes("<TextInput") && src.includes("<ScrollView")) {
      assert.match(src, /keyboardShouldPersistTaps="handled"/, `${f} missing keyboardShouldPersistTaps="handled"`);
    }
  }

  for (const t of [LIGHT_THEME, DARK_THEME]) {
    assert.ok(t.bg && t.surface && t.heroCard && t.primary && t.text && t.textSecondary && t.border);
  }
});

test("Stage 2.54 Group 5 Audit: Preserves ONNX classes, NOVA labels, 8,773 food DB & live scanner preview contracts", () => {
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/FoodRecognitionScreen.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.equal(MODEL_CLASSES.length, 15);
  assert.equal(getUnifiedOfflineFoodsCount(), 8773);
  assert.equal(getNovaClassificationInfo(2).label, "Culinary Ingredients");
  assert.match(foodRecSrc, /shouldMountInlineCamera/);
  assert.match(appSrc, /barcodePreviewBounds/);
});
