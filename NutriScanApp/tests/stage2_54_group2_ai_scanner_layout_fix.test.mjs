import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  computeAiCameraFrameRect,
  computeAiScannerViewfinderMetrics
} from "../src/utils/group2UiHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 2 AI Layout (1): computeAiScannerViewfinderMetrics scales proportionally across Android screen sizes", () => {
  const compact = computeAiScannerViewfinderMetrics(320, 568);
  assert.equal(compact.isCompactHeight, true);
  assert.equal(compact.sectionGap, 10);
  assert.ok(compact.viewfinderHeight >= 148 && compact.viewfinderHeight <= 170);
  assert.ok(compact.instructionMaxWidth <= 200);
  assert.equal(compact.cornerSize, 20);

  const typical = computeAiScannerViewfinderMetrics(393, 851);
  assert.equal(typical.isCompactHeight, false);
  assert.equal(typical.sectionGap, 12);
  assert.equal(typical.viewfinderWidth, 329);
  assert.ok(typical.viewfinderHeight >= 190 && typical.viewfinderHeight <= 220);
  assert.ok(typical.viewfinderWidth - typical.instructionMaxWidth >= 80, "keeps horizontal buffer inside frame");

  const tall = computeAiScannerViewfinderMetrics(412, 915);
  assert.equal(tall.viewfinderHeight, 216);
  assert.equal(tall.viewfinderWidth, 340);

  const tablet = computeAiScannerViewfinderMetrics(720, 960);
  assert.equal(tablet.viewfinderHeight, 220);
  assert.equal(tablet.viewfinderWidth, 340);

  const invalid = computeAiScannerViewfinderMetrics(0, null);
  assert.ok(invalid.viewfinderWidth >= 220 && invalid.viewfinderHeight >= 148);
  assert.ok(Number.isFinite(invalid.sectionGap));
});

test("Stage 2.54 Group 2 AI Layout (2): FoodRecognitionScreen uses Barcode-matched full-width CameraView with centered overlay, bottom CTAs & zero fake gear", () => {
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");

  assert.match(foodRecSrc, /computeAiCameraFrameRect\(inlinePreviewBounds\.width,\s*inlinePreviewBounds\.height\)/);
  assert.match(foodRecSrc, /left:\s*aiFrameRect\.x,\s*top:\s*aiFrameRect\.y,\s*width:\s*aiFrameRect\.width,\s*height:\s*aiFrameRect\.height/);
  assert.match(foodRecSrc, /top:\s*aiFrameRect\.pillTop/);
  assert.match(foodRecSrc, /maxWidth:\s*aiFrameRect\.instructionMaxWidth/);
  assert.match(foodRecSrc, /Place your food inside the frame/);
  assert.match(foodRecSrc, /Center a single Indian dish in bright lighting\./);
  assert.match(foodRecSrc, /📷 Take Photo/);
  assert.match(foodRecSrc, /🖼 Gallery/);

  // No nested recognition card wrapping the live preview & no fake gear control
  assert.doesNotMatch(foodRecSrc, /On-Device Dish Recognition/);
  assert.doesNotMatch(foodRecSrc, /⚙/);

  // Camera, gallery, modal & ONNX inference preserved
  assert.match(foodRecSrc, /if \(inAppCameraOpen\) \{\s*return \(\s*<InAppFoodCameraModal/);
  assert.match(foodRecSrc, /onPress=\{handleOpenInAppCamera\}/);
  assert.match(foodRecSrc, /onPress=\{handlePickGallery\}/);
  assert.equal(typeof computeAiCameraFrameRect, "function");
});
