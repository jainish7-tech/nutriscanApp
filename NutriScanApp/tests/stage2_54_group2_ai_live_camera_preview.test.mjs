import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { resolveInlineAiCameraMountState } from "../src/utils/group2UiHelpers.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.54 Group 2 AI Live Camera (1): resolveInlineAiCameraMountState enforces strict single-camera session gating", () => {
  const readyState = {
    isIdleScannerView: true,
    appIsForeground: true,
    permissionGranted: true,
    inAppCameraOpen: false,
    pickerActive: false,
    handoffReady: true,
    inlineMountError: ""
  };
  assert.equal(resolveInlineAiCameraMountState(readyState), true);

  assert.equal(resolveInlineAiCameraMountState({ ...readyState, isIdleScannerView: false }), false);
  assert.equal(resolveInlineAiCameraMountState({ ...readyState, appIsForeground: false }), false);
  assert.equal(resolveInlineAiCameraMountState({ ...readyState, permissionGranted: false }), false);
  assert.equal(resolveInlineAiCameraMountState({ ...readyState, inAppCameraOpen: true }), false);
  assert.equal(resolveInlineAiCameraMountState({ ...readyState, pickerActive: true }), false);
  assert.equal(resolveInlineAiCameraMountState({ ...readyState, handoffReady: false }), false);
  assert.equal(resolveInlineAiCameraMountState({ ...readyState, inlineMountError: "Camera error" }), false);
});

test("Stage 2.54 Group 2 AI Live Camera (2): FoodRecognitionScreen mounts live CameraView behind transparent overlay without distortion or lock conflict", () => {
  const src = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");

  assert.match(src, /\bStyleSheet\b/);
  assert.match(src, /import \{ CameraView, useCameraPermissions \} from "expo-camera";/);
  assert.match(src, /shouldMountInlineCamera && hasInlinePreviewBounds \? \(\s*<CameraView/);
  assert.match(src, /ref=\{inlineCameraRef\}/);
  assert.doesNotMatch(src, /ratio=/);

  // Transparent viewfinder overlay over live feed (no opaque panel covering camera)
  assert.match(src, /zIndex:\s*2,\s*elevation:\s*2,\s*overflow:\s*"hidden",\s*backgroundColor:\s*"transparent"/);
  assert.match(src, /Place your food inside the frame/);
  assert.match(src, /Center a single Indian dish in bright lighting\./);

  // Separate inlineCaptureLockRef avoids deadlock with scanLockRef during capture
  assert.match(src, /captureLockRef:\s*inlineCaptureLockRef/);
  assert.match(src, /attachGuideCropMetadataToAsset\(outcome\.asset,\s*inlinePreviewBounds\)/);
  assert.match(src, /await processAsset\(framedAsset,\s*"camera",\s*scanId\)/);

  // Permission & error fallbacks + Gallery & InAppFoodCameraModal preserved
  assert.match(src, /Allow Camera/);
  assert.match(src, /Retry Camera/);
  assert.match(src, /if \(inAppCameraOpen\) \{\s*return \(\s*<InAppFoodCameraModal/);
  assert.match(src, /onPress=\{handlePickGallery\}/);
});

test("Stage 2.54 Group 2 AI Live Camera (3): App.js & FoodRecognitionScreen isolate AI vs Barcode CameraView handoffs", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const foodRecSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");

  assert.match(appSrc, /barcodeCameraMountReady/);
  assert.match(appSrc, /hasBarcodePreviewBounds =\s*barcodeCameraMountReady && barcodePreviewBounds\.width > 0 && barcodePreviewBounds\.height > 0/);
  assert.match(appSrc, /key=\{`barcode-cam-\$\{scannerSessionKey\}`\}/);
  assert.match(foodRecSrc, /setInlineCameraHandoffReady\(false\);\s*setInlineCameraReady\(false\);/);
  assert.match(foodRecSrc, /setAppIsForeground\(nextState === "active"\)/);
});
