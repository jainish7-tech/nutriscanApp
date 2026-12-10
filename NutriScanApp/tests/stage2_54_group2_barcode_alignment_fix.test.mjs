import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { computeBarcodeCameraFrameRect } from "../src/utils/group2UiHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 2 Barcode Alignment (1): centers barcode frame horizontally & vertically across multiple Android preview aspect ratios", () => {
  const cases = [
    { name: "compact-square", w: 320, h: 260 },
    { name: "narrow-portrait", w: 280, h: 420 },
    { name: "typical-portrait", w: 361, h: 440 },
    { name: "tall-16-9", w: 360, h: 640 },
    { name: "tablet-portrait", w: 680, h: 720 },
    { name: "landscape-compact", w: 600, h: 260 }
  ];

  for (const tc of cases) {
    const r = computeBarcodeCameraFrameRect(tc.w, tc.h);

    // Horizontally symmetric inside measured preview
    const leftMargin = r.x;
    const rightMargin = tc.w - (r.x + r.width);
    assert.ok(Math.abs(leftMargin - rightMargin) <= 1, `${tc.name}: left/right mismatch`);
    assert.ok(leftMargin >= 12, `${tc.name}: leftMargin ${leftMargin} too narrow`);

    // Vertically centered with clear top & bottom margins (never hugs top edge)
    const minExpectedTop = Math.max(16, Math.round(tc.h * 0.08));
    assert.ok(r.y >= minExpectedTop, `${tc.name}: top y=${r.y} too close to top edge`);
    assert.ok(r.y >= 40 || tc.h < 220, `${tc.name}: expected generous top margin, got y=${r.y}`);

    const bottomMargin = tc.h - (r.y + r.height);
    assert.ok(Math.abs(r.y - bottomMargin) <= 2, `${tc.name}: frame vertical center mismatch (y=${r.y}, bottom=${bottomMargin})`);

    // Scan line sits strictly inside frame vertically & horizontally
    assert.ok(r.scanLineInset >= 12 && r.scanLineInset * 2 < r.width);
    assert.ok(r.scanLineTop > 0 && r.scanLineTop < r.height - 2);
    assert.ok(Math.abs(r.scanLineTop + 1 - r.height / 2) <= 1);

    // Instruction pill sits below frame bottom border + gap and stays inside preview height
    assert.equal(r.pillTop, r.y + r.height + r.pillGap);
    assert.ok(r.pillTop > r.y + r.height);
    assert.ok(r.pillTop + 32 <= tc.h - minExpectedTop + 1, `${tc.name}: pill overflows preview bottom`);
  }
});

test("Stage 2.54 Group 2 Barcode Alignment (2): invalid or zero bounds fall back safely without NaN or clipping", () => {
  const zero = computeBarcodeCameraFrameRect(0, 0);
  const bad = computeBarcodeCameraFrameRect(undefined, -50);
  for (const r of [zero, bad]) {
    assert.ok(Number.isFinite(r.x) && Number.isFinite(r.y));
    assert.ok(r.width >= 180 && r.height >= 96);
    assert.ok(r.pillTop > r.y + r.height);
    assert.ok(r.scanLineTop > 0 && r.scanLineTop < r.height);
  }
});

test("Stage 2.54 Group 2 Barcode Alignment (3): App.js uses explicit measured overlay & frame coordinates clipped cleanly inside preview", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  // Container clips to rounded bounds & recalculates onLayout
  assert.match(appSrc, /overflow:\s*"hidden"[\s\S]*?collapsable=\{false\}/);
  assert.match(appSrc, /setBarcodePreviewBounds\(\{\s*width:\s*nextW,\s*height:\s*nextH\s*\}\)/);

  // Explicit pixel-sized overlay matching CameraView (no flex collapse)
  assert.match(
    appSrc,
    /width:\s*barcodePreviewBounds\.width,\s*height:\s*barcodePreviewBounds\.height,\s*zIndex:\s*2,\s*elevation:\s*2,\s*overflow:\s*"hidden"/
  );
  assert.match(appSrc, /left:\s*barcodeFrameRect\.x,\s*top:\s*barcodeFrameRect\.y,\s*width:\s*barcodeFrameRect\.width,\s*height:\s*barcodeFrameRect\.height/);
  assert.match(appSrc, /left:\s*barcodeFrameRect\.scanLineInset,\s*right:\s*barcodeFrameRect\.scanLineInset,\s*top:\s*barcodeFrameRect\.scanLineTop/);
  assert.match(appSrc, /top:\s*barcodeFrameRect\.pillTop/);

  // CameraView, detection & Stage 2.53 Retry preservation
  assert.match(appSrc, /key=\{`barcode-cam-\$\{scannerSessionKey\}`\}/);
  assert.match(appSrc, /onBarcodeScanned=\{/);
  assert.match(appSrc, /Retry Lookup/);
  assert.match(appSrc, /Enter Barcode Manually/);
});
