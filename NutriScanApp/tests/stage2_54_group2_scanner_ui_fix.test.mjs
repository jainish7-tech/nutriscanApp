import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { computeBarcodeCameraFrameRect } from "../src/utils/group2UiHelpers.js";
import { DARK_THEME, LIGHT_THEME } from "../src/theme/designSystem.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 2 Scanner Fix (1): computeBarcodeCameraFrameRect stays proportional & separated across Android sizes", () => {
  const small = computeBarcodeCameraFrameRect(320, 260);
  assert.equal(small.boxWidth, 269);
  assert.equal(small.boxHeight, 96);
  assert.equal(small.pillGap, 10);
  assert.ok(small.boxHeight + small.pillGap + 36 < 260);

  const typical = computeBarcodeCameraFrameRect(361, 440);
  assert.equal(typical.boxWidth, 296);
  assert.equal(typical.boxHeight, 150);
  assert.equal(typical.pillGap, 16);

  const tall = computeBarcodeCameraFrameRect(400, 620);
  assert.equal(tall.boxWidth, 296);
  assert.equal(tall.boxHeight, 156);
  assert.equal(tall.pillGap, 16);

  const fallback = computeBarcodeCameraFrameRect(0, null);
  assert.ok(fallback.boxWidth >= 180 && fallback.boxHeight >= 96);
});

test("Stage 2.54 Group 2 Scanner Fix (2): UnifiedScannerHeader shares NutriScanLogo, Food Scanner heading, Tips & theme-aware logo container", () => {
  const uiSrc = fs.readFileSync(path.join(APP_ROOT, "src", "components", "UiPrimitives.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");

  assert.match(uiSrc, /export function UnifiedScannerHeader\(/);
  assert.match(uiSrc, /const pillBg = theme\?\.surface \|\| "#FFFFFF"/);
  assert.match(uiSrc, /const pillBorder = theme\?\.border \|\| "#DCE7DF"/);
  assert.match(uiSrc, /<NutriScanLogo theme=\{theme\} size=\{22\} showWordmark subtitle="" \/>/);
  assert.match(uiSrc, /Food Scanner/);
  assert.match(uiSrc, /Scan food to understand your nutrition\./);

  assert.match(appSrc, /<UnifiedScannerHeader[\s\S]*activeMode="barcode"/);
  assert.match(foodRecSrc, /<UnifiedScannerHeader[\s\S]*activeMode="ai"/);

  // Dark and light theme surface/heroCard contrast guarantees
  assert.notEqual(LIGHT_THEME.surface, LIGHT_THEME.heroCard);
  assert.notEqual(DARK_THEME.surface, DARK_THEME.text);
});

test("Stage 2.54 Group 2 Scanner Fix (3): Barcode Scan uses measured onLayout full-bleed CameraView bounds and separates pill from corner box", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.match(appSrc, /barcodePreviewBounds/);
  assert.match(appSrc, /onLayout=\{\(event\) =>/);
  assert.match(appSrc, /hasBarcodePreviewBounds \? \(\s*<CameraView/);
  assert.match(appSrc, /width:\s*barcodePreviewBounds\.width,\s*height:\s*barcodePreviewBounds\.height/);
  assert.match(appSrc, /top:\s*barcodeFrameRect\.pillTop/);
  assert.doesNotMatch(appSrc, /<CameraView[\s\S]*?ratio=/);
  assert.match(appSrc, /Enter Barcode Manually/);
});

test("Stage 2.54 Group 2 Scanner Fix (4): Idle AI Food Scan fills flex viewport uniformly with anchored Take Photo & Gallery bar above BottomNavBar", () => {
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");

  assert.match(foodRecSrc, /const isIdleScannerView = !result && !analyzing && !selectedImage && !errorMsg;/);
  assert.match(foodRecSrc, /if \(isIdleScannerView\) \{[\s\S]*backgroundColor:\s*theme\.heroCard \|\| "#123828"/);
  assert.match(foodRecSrc, /if \(isIdleScannerView\) \{[\s\S]*flex:\s*1,[\s\S]*marginHorizontal:\s*16,[\s\S]*borderRadius:\s*18/);
  assert.match(foodRecSrc, /if \(isIdleScannerView\) \{[\s\S]*Take Photo[\s\S]*Gallery[\s\S]*<BottomNavBar/);
  assert.doesNotMatch(foodRecSrc, /showUnifiedScannerHeader/);

  // Camera functionality, permissions, ONNX & NOVA stay untouched
  assert.match(foodRecSrc, /if \(inAppCameraOpen\) \{\s*return \(\s*<InAppFoodCameraModal/);
  assert.match(foodRecSrc, /handleOpenInAppCamera/);
  assert.match(foodRecSrc, /handlePickGallery/);
});
