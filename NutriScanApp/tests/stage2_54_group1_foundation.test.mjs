import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  DARK_THEME,
  LIGHT_THEME,
  RADII,
  SPACING,
  TABULAR_NUMS,
  TYPOGRAPHY,
  buildInputStyle,
  cardShadowStyle,
  getNovaVisualTokens,
  getTheme
} from "../src/theme/designSystem.js";
import { getNovaClassificationInfo } from "../src/utils/productHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 1: Official Stitch logo PNG & NutriScanLogo preservation", () => {
  const logoPath = path.join(APP_ROOT, "assets", "nutriscan_official_logo.png");
  assert.equal(fs.existsSync(logoPath), true);

  const buf = fs.readFileSync(logoPath);
  assert.equal(buf.length, 1027602);
  // Verify exact PNG IHDR square 1254x1254 (no distortion or cropping)
  assert.equal(buf.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
  assert.equal(buf.readUInt32BE(16), 1254);
  assert.equal(buf.readUInt32BE(20), 1254);

  const logoSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/NutriScanLogo.js"), "utf8");
  assert.match(logoSrc, /nutriscan_official_logo\.png/);
  assert.match(logoSrc, /Scan\. Track\. Eat Smarter\./);
  assert.match(logoSrc, /resizeMode="contain"/);
  assert.match(logoSrc, /aspectRatio:\s*1/);
  assert.match(logoSrc, /backgroundColor:\s*"#FFFFFF"/);
  assert.match(logoSrc, /showWordmark\s*=\s*true/);
  assert.match(logoSrc, /subtitle\s*=\s*OFFICIAL_TAGLINE/);

  // Launcher icon & native splash config must remain untouched (no APK rebuild needed)
  const appJson = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "app.json"), "utf8"));
  assert.equal(appJson.expo.icon, "./assets/icon.png");
  assert.equal(appJson.expo.splash.image, "./assets/splash-icon.png");
});

test("Stage 2.54 Group 1: Design system tokens preserve existing light/dark colours & add Stitch tokens", () => {
  assert.equal(LIGHT_THEME.primary, "#15804E");
  assert.equal(LIGHT_THEME.heroCard, "#123828");
  assert.equal(LIGHT_THEME.bg, "#F4F8F5");
  assert.equal(DARK_THEME.primary, "#34D399");
  assert.equal(DARK_THEME.bg, "#0D1712");

  for (const mode of ["light", "dark"]) {
    const t = getTheme(mode);
    assert.ok(t.surfaceContainerLow);
    assert.ok(t.fiberColor);
    assert.ok(t.amberText && t.amberBg);
    assert.ok(t.nova1 && t.nova1Bg);
    assert.ok(t.nova2 && t.nova2Bg);
    assert.ok(t.nova3 && t.nova3Bg);
    assert.ok(t.nova4 && t.nova4Bg);
    assert.ok(t.novaUnavailable && t.novaUnavailableBg);
    assert.equal(buildInputStyle(t).minHeight, 48);
  }

  assert.deepEqual(TABULAR_NUMS, { fontVariant: ["tabular-nums"] });
  assert.ok(TYPOGRAPHY.mono);
  assert.ok(SPACING.lg === 16 && RADII.pill === 999);
  assert.equal(cardShadowStyle(DARK_THEME).elevation, 0);
  assert.ok(cardShadowStyle(LIGHT_THEME).elevation > 0);
});

test("Stage 2.54 Group 1: Shared UI primitives APIs & BottomNavBar with exact Daily Nutrition clock icon", () => {
  const uiSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/UiPrimitives.js"), "utf8");
  for (const sym of [
    "AppCard",
    "TopNavBar",
    "PrimaryButton",
    "SecondaryButton",
    "StatusBadge",
    "MacroProgressBar",
    "ErrorBanner",
    "EmptyStateCard",
    "DisclaimerNote",
    "SuccessBanner",
    "LoadingStateCard",
    "SectionHeader",
    "FilterChip"
  ]) {
    assert.match(uiSrc, new RegExp(`export function ${sym}\\b`));
  }
  assert.match(uiSrc, /TABULAR_NUMS/);
  assert.match(uiSrc, /minHeight:\s*48/);
  assert.match(uiSrc, /minHeight:\s*44/);

  // BottomNavBar & exact 4 labels + pure-RN clock geometry matching Stitch SVG
  const navSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/BottomNavBar.js"), "utf8");
  assert.ok(navSrc.includes('"Home"'));
  assert.ok(navSrc.includes('"Scan"'));
  assert.ok(navSrc.includes('"Daily Nutrition"'));
  assert.ok(navSrc.includes('"Profile"'));
  assert.equal(navSrc.includes('"Diary"'), false);
  assert.match(navSrc, /export function DailyNutritionClockIcon/);
  assert.match(navSrc, /rotate:\s*"34\.5deg"/);
  assert.match(navSrc, /18 \* scale/);

  // App.js uses reusable BottomNavBar without duplicate nav bars or Diary label
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(appSrc, /import BottomNavBar, \{ BottomNavTab, DailyNutritionClockIcon \} from "\.\/src\/components\/BottomNavBar"/);
  const bottomNavBlock = appSrc.slice(appSrc.indexOf("{/* BOTTOM NAVIGATION */}"));
  assert.ok(bottomNavBlock.includes("<BottomNavBar"));
  assert.ok(bottomNavBlock.includes("DailyNutritionClockIcon"));
  assert.ok(bottomNavBlock.includes(">Home<"));
  assert.ok(bottomNavBlock.includes(">Scan<"));
  assert.ok(bottomNavBlock.includes(">Daily Nutrition<"));
  assert.ok(bottomNavBlock.includes(">Profile<"));
  assert.equal(bottomNavBlock.includes(">Diary<"), false);
});

test("Stage 2.54 Group 1: NOVA Guide visuals align with Stitch without mutating NOVA classifier logic", () => {
  const novaSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/NovaGuideScreen.js"), "utf8");
  assert.match(novaSrc, /DISPLAY HIERARCHY/);
  assert.match(novaSrc, /Classification Unavailable/);
  assert.match(novaSrc, /getNovaVisualTokens/);
  assert.match(novaSrc, /tone:\s*"nova1"/);
  assert.match(novaSrc, /tone:\s*"nova2"/);
  assert.match(novaSrc, /tone:\s*"nova3"/);
  assert.match(novaSrc, /tone:\s*"nova4"/);

  // Underlying NOVA classifier labels/logic remain untouched
  assert.equal(getNovaClassificationInfo(1).label, "Minimally Processed");
  assert.equal(getNovaClassificationInfo(2).label, "Culinary Ingredients");
  assert.equal(getNovaClassificationInfo(3).label, "Processed Foods");
  assert.equal(getNovaClassificationInfo(4).label, "Ultra-Processed");
  assert.equal(getNovaClassificationInfo(null).available, false);
});
