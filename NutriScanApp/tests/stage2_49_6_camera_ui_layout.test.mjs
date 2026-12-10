import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { computeCameraGuideBoxSize } from "../src/utils/inAppCameraController.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.49.6 (1): computeCameraGuideBoxSize stays responsive and bounded across Android screen sizes", () => {
  // Missing / initial 0x0 measurement returns safe default
  assert.equal(computeCameraGuideBoxSize(0, 0), 260);
  assert.equal(computeCameraGuideBoxSize(undefined, null), 260);

  // Small Android phone (320px wide, 440px preview height -> min(243, 282, 320) = 243)
  const smallSize = computeCameraGuideBoxSize(320, 440);
  assert.equal(smallSize, 243);
  assert.ok(smallSize < 320 && smallSize < 440);

  // Typical modern Android portrait phone (393px wide, 610px preview height -> min(299, 390, 320) = 299)
  const typicalSize = computeCameraGuideBoxSize(393, 610);
  assert.equal(typicalSize, 299);

  // Very compact/landscape viewport (500px wide, 290px tall -> 64% height = 186 >= 180)
  const compactLandscape = computeCameraGuideBoxSize(500, 290);
  assert.equal(compactLandscape, 186);
  assert.ok(compactLandscape >= 180 && compactLandscape < 290);

  // Tablet / large display capped cleanly at 320px
  const largeDisplay = computeCameraGuideBoxSize(720, 960);
  assert.equal(largeDisplay, 320);
});

test("Stage 2.49.6 (2): InAppFoodCameraModal fills full viewport behind transparent overlays without Modal Dialog clipping", () => {
  const modalSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "components", "InAppFoodCameraModal.js"),
    "utf8"
  );
  const screenSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"),
    "utf8"
  );

  // Must render inside main Activity SafeAreaProvider window (not RN <Modal> Dialog) & support BackHandler
  assert.doesNotMatch(modalSrc, /<Modal\b/);
  assert.match(modalSrc, /SafeAreaInsetsContext/);
  assert.match(modalSrc, /BackHandler\.addEventListener\("hardwareBackPress"/);
  assert.match(modalSrc, /if \(!visible\) \{\s*return null;\s*\}/);

  // Full-screen FoodRecognitionScreen integration when camera is open
  assert.match(screenSrc, /if \(inAppCameraOpen\) \{\s*return \(\s*<InAppFoodCameraModal/);

  // Camera preview must wait for measured onLayout bounds and apply explicit width/height with absolute fill
  assert.match(modalSrc, /onLayout=\{/);
  assert.match(modalSrc, /hasPreviewBounds \? \(\s*<CameraView/);
  assert.match(modalSrc, /width:\s*previewBounds\.width,\s*height:\s*previewBounds\.height/);
  assert.match(modalSrc, /previewWrap:\s*\{\s*flex:\s*1,\s*width:\s*"100%",\s*position:\s*"relative",\s*overflow:\s*"hidden"/);

  // No ratio prop (which switches Android PreviewView to FIT_CENTER letterbox black bars)
  assert.doesNotMatch(modalSrc, /\bratio\s*=/);

  // Transparent scanning guide overlay with pointerEvents="none" and dark green chrome
  assert.match(modalSrc, /pointerEvents="none"\s+style=\{styles\.guideOverlay\}/);
  assert.match(modalSrc, /guideOverlay:\s*\{\s*\.\.\.StyleSheet\.absoluteFillObject,[\s\S]*?backgroundColor:\s*"transparent"/);
  assert.match(modalSrc, /guideBox:\s*\{\s*backgroundColor:\s*"transparent"/);
  assert.match(modalSrc, /CENTER DISH IN FRAME/);

  // Header & Bottom control alignment + labels
  assert.match(modalSrc, /← Cancel/);
  assert.match(modalSrc, /Capture Dish/);
  assert.match(modalSrc, /SNAP/);
  assert.match(modalSrc, /Gallery/);
  assert.match(modalSrc, /#0E281C/);
});

test("Stage 2.49.6 (3): Capture settings, permission checks & AI recognition flow remain strictly unchanged", () => {
  const controllerSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "utils", "inAppCameraController.js"),
    "utf8"
  );
  assert.match(
    controllerSrc,
    /takePictureAsync\(\{\s*quality:\s*1,\s*base64:\s*false,\s*exif:\s*false,\s*shutterSound:\s*false\s*\}\)/
  );
  assert.match(controllerSrc, /CAPTURE_START/);
  assert.match(controllerSrc, /CAPTURE_COMPLETE/);
  assert.match(controllerSrc, /CAMERA_PERMISSION/);
});
