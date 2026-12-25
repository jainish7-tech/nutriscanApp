import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.55 Settings Icon (1): UiPrimitives defines standard 8-tooth mechanical SettingsGearIcon & TopNavBar rightIcon", () => {
  const uiSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/UiPrimitives.js"), "utf8");

  assert.match(uiSrc, /export function SettingsGearIcon\(/);
  assert.match(uiSrc, /\["0deg",\s*"45deg",\s*"90deg",\s*"135deg"\]\.map/);
  assert.match(uiSrc, /borderWidth:\s*sw/);
  assert.match(uiSrc, /borderColor:\s*color/);
  assert.match(uiSrc, /rightIcon\s*=\s*null/);
  assert.match(uiSrc, /\{rightIcon\}/);
});

test("Stage 2.55 Settings Icon (2): App.js Home header replaces raw Unicode gear with theme-aware SettingsGearIcon & preserves Settings navigation", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.match(
    appSrc,
    /accessibilityLabel="Open Settings"[\s\S]*?onPress=\{\(\)\s*=>\s*navigateToScreen\("settings",\s*\{\s*returnTo:\s*"home"\s*\}\)\}[\s\S]*?<SettingsGearIcon size=\{20\} color=\{theme\.text\} \/>/
  );
  assert.doesNotMatch(appSrc, />⚙</);
  assert.match(appSrc, /resolveBackDestination/);
  assert.match(appSrc, /screen === "settings"[\s\S]*?onBack=\{handleGoBack\}/);

  // Approved 4-item BottomNavBar preserved
  const navSrc = fs.readFileSync(path.join(APP_ROOT, "src/components/BottomNavBar.js"), "utf8");
  assert.match(navSrc, /label:\s*"Home"/);
  assert.match(navSrc, /label:\s*"Scan"/);
  assert.match(navSrc, /label:\s*"Daily Nutrition"/);
  assert.match(navSrc, /label:\s*"Profile"/);
});

test("Stage 2.55 Settings Icon (3): HealthProfileScreen uses SettingsGearIcon in header and shortcut card for Light/Dark modes", () => {
  const profileSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HealthProfileScreen.js"), "utf8");

  assert.match(profileSrc, /rightIcon=\{sectionView === "overview" && onOpenSettings \? <SettingsGearIcon size=\{15\} color=\{theme\.primary\} \/> : null\}/);
  assert.match(profileSrc, /renderIcon:\s*\(\)\s*=>\s*<SettingsGearIcon size=\{17\} color=\{theme\.text\} \/>/);
  assert.doesNotMatch(profileSrc, /⚙ Settings/);
  assert.doesNotMatch(profileSrc, /icon:\s*"⚙️"/);
});
