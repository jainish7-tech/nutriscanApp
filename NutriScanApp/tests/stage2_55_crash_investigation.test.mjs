import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  CAMERA_TEARDOWN_COOLDOWN_MS,
  computeCameraMountDelayMs,
  recordCameraSessionUnmounted,
  resetCameraSessionCooldownForTests
} from "../src/utils/inAppCameraController.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.55 Crash Fix (1): openFoodRecognition is defined in App.js and handles all entry/navigation call sites", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.match(appSrc, /const openFoodRecognition\s*=\s*\(\)\s*=>\s*\{/);
  const callSites = (appSrc.match(/\bopenFoodRecognition\b/g) || []).length;
  // Declaration + Home CTA + Profile tab + Reports tab + FoodHistory + switchToAiFoodScan (>= 5)
  assert.ok(callSites >= 5, `Expected openFoodRecognition declaration and call sites, found ${callSites}`);
});

test("Stage 2.55 Crash Fix (2): shared CameraX teardown cooldown prevents overlapping CameraView mounts across 10x transitions", () => {
  resetCameraSessionCooldownForTests();

  // First open before any teardown uses baseline 180ms settle delay
  assert.equal(computeCameraMountDelayMs({ minDelayMs: 180, nowMs: 1000 }), 180);

  // Immediately after closing AI Scan / Barcode Scan / Modal, enforce full teardown cooldown
  recordCameraSessionUnmounted(2000);
  assert.equal(
    computeCameraMountDelayMs({ minDelayMs: 180, cooldownMs: CAMERA_TEARDOWN_COOLDOWN_MS, nowMs: 2010 }),
    CAMERA_TEARDOWN_COOLDOWN_MS - 10
  );

  // Simulate 10 consecutive Home <-> AI Scan <-> Barcode cycles quickly
  for (let i = 0; i < 10; i += 1) {
    const unmountTs = 5000 + i * 300;
    recordCameraSessionUnmounted(unmountTs);
    const delayAtImmediateReopen = computeCameraMountDelayMs({
      minDelayMs: 180,
      cooldownMs: CAMERA_TEARDOWN_COOLDOWN_MS,
      nowMs: unmountTs + 5
    });
    assert.ok(delayAtImmediateReopen >= 235, `Cycle ${i + 1} delay too short: ${delayAtImmediateReopen}`);
  }

  // After sufficient quiet period (> 240ms), drops back to baseline 180ms
  recordCameraSessionUnmounted(10000);
  assert.equal(
    computeCameraMountDelayMs({ minDelayMs: 180, cooldownMs: CAMERA_TEARDOWN_COOLDOWN_MS, nowMs: 10300 }),
    180
  );

  resetCameraSessionCooldownForTests();
});

test("Stage 2.55 Crash Fix (3): App.js includes Android BackHandler, foreground camera gating, and ErrorBoundary recovery", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.match(appSrc, /BackHandler\.addEventListener\("hardwareBackPress"/);
  assert.match(appSrc, /scannerAppForeground/);
  assert.match(appSrc, /barcodeCameraWasMountedRef/);
  assert.match(appSrc, /recordCameraSessionUnmounted\(\)/);
  assert.match(appSrc, /computeCameraMountDelayMs\(\{\s*minDelayMs:\s*180\s*\}\)/);
  assert.match(appSrc, /class NutriScanErrorBoundary extends React\.Component/);
  assert.match(appSrc, /Return to Home/);
});

test("Stage 2.55 Crash Fix (4): FoodRecognitionScreen & InAppFoodCameraModal isolate CameraView keys, warm-up guard, permission refresh, and unmount safety", () => {
  const recSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  const modalSrc = fs.readFileSync(path.join(APP_ROOT, "src", "components", "InAppFoodCameraModal.js"), "utf8");

  // Unique native keys + shared cooldown across inline camera and modal camera
  assert.match(recSrc, /key=\{`inline-ai-cam-\$\{inlineCameraSessionKey\}`\}/);
  assert.match(recSrc, /CAMERA_WARMING_WAIT/);
  assert.match(recSrc, /prepareNavigationExit/);
  assert.match(recSrc, /onBack=\{handleBackNavigation\}/);
  assert.match(recSrc, /onLeft=\{handleBackNavigation\}/);
  assert.match(recSrc, /getCameraPermissionRef\.current/);
  assert.match(recSrc, /Linking\.openSettings/);
  assert.match(recSrc, /if \(!mountedRef\.current\)\s*\{\s*if \(nextUri\)/);

  assert.match(modalSrc, /modalCameraMountReady/);
  assert.match(modalSrc, /key=\{`modal-ai-cam-\$\{scanId \|\| 0\}-\$\{cameraSessionKey\}`\}/);
  assert.match(modalSrc, /recordCameraSessionUnmounted\(\)/);
  assert.match(modalSrc, /computeCameraMountDelayMs\(\{\s*minDelayMs:\s*180\s*\}\)/);
});
