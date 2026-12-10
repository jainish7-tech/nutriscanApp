import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  computeAiCameraFrameRect,
  computeBarcodeCameraFrameRect
} from "../src/utils/group2UiHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 2 Parity (1): AI and Barcode camera overlays stay centered & unclipped across Android preview sizes", () => {
  const sizes = [
    { w: 320, h: 260 },
    { w: 280, h: 420 },
    { w: 361, h: 440 },
    { w: 380, h: 520 },
    { w: 680, h: 720 }
  ];

  for (const s of sizes) {
    const ai = computeAiCameraFrameRect(s.w, s.h);
    const barcode = computeBarcodeCameraFrameRect(s.w, s.h);

    assert.equal(ai.previewWidth, barcode.previewWidth);
    assert.equal(ai.previewHeight, barcode.previewHeight);

    // Horizontally centered inside preview container
    assert.ok(Math.abs(ai.x - (s.w - (ai.x + ai.width))) <= 1);
    assert.ok(ai.x >= 16);

    // Balanced vertical margins and non-overlapping instructions below frame
    assert.ok(ai.y >= Math.max(16, Math.round(s.h * 0.08)));
    assert.equal(ai.pillTop, ai.y + ai.height + ai.pillGap);
    assert.ok(ai.pillTop + 60 <= s.h);
    assert.ok(ai.instructionMaxWidth <= s.w - 32);
  }
});

test("Stage 2.54 Group 2 Parity (2): AI Food Scan & Barcode Scan share identical preview container, header & bottom zone layout", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");

  const sharedPreviewStyle = /flex:\s*1,\s*marginHorizontal:\s*16,\s*borderRadius:\s*18,\s*overflow:\s*"hidden",\s*borderWidth:\s*1,\s*borderColor:\s*"rgba\(255,255,255,0\.16\)",\s*backgroundColor:\s*"#0B1E15",\s*position:\s*"relative"/;
  assert.match(appSrc, sharedPreviewStyle);
  assert.match(foodRecSrc, sharedPreviewStyle);

  // Both use UnifiedScannerHeader & matching bottom control bar padding
  assert.match(appSrc, /<UnifiedScannerHeader[\s\S]*activeMode="barcode"/);
  assert.match(foodRecSrc, /<UnifiedScannerHeader[\s\S]*activeMode="ai"/);
  assert.match(appSrc, /paddingHorizontal:\s*16,\s*paddingTop:\s*10,\s*paddingBottom:\s*10[\s\S]*Enter Barcode Manually/);
  assert.match(foodRecSrc, /paddingHorizontal:\s*16,\s*paddingTop:\s*10,\s*paddingBottom:\s*10,\s*flexDirection:\s*"row",\s*gap:\s*10[\s\S]*Take Photo[\s\S]*Gallery/);

  // Barcode keeps scan line; AI omits barcode scan line and keeps food framing instructions
  assert.match(appSrc, /barcodeFrameRect\.scanLineTop/);
  assert.doesNotMatch(foodRecSrc, /scanLineTop/);
  assert.match(foodRecSrc, /Place your food inside the frame/);
  assert.match(foodRecSrc, /Center a single Indian dish in bright lighting\./);
});
