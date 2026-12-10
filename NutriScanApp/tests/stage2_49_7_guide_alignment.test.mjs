import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import * as ortNode from "onnxruntime-node";

import {
  attachGuideCropMetadataToAsset,
  computeCenteredGuideRect,
  mapGuideRectToImageCrop
} from "../src/utils/inAppCameraController.js";
import {
  clearFoodScanDiagnosticsForTests,
  recognizeFoodFromImageAsset,
  resetFoodRecognitionSessionForTests
} from "../src/services/foodRecognitionService.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const BUNDLED_ONNX = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);
const VAL_MANIFEST =
  "J:\\Nutriscan\\ai_model\\dataset\\stage2_40_training_preparation\\stage2_40_val_manifest.csv";

function loadSampleJpeg() {
  const lines = fs.readFileSync(VAL_MANIFEST, "utf8").trim().split(/\r?\n/);
  const hdr = lines[0].split(",");
  const pi = hdr.indexOf("local_image_path");
  for (let i = 1; i < lines.length; i += 1) {
    const c = lines[i].split(",");
    if (/\.jpe?g$/i.test(c[pi]) && fs.existsSync(c[pi])) {
      return fs.readFileSync(c[pi]).toString("base64");
    }
  }
  throw new Error("Could not find sample JPEG in stage2_40_val_manifest.csv");
}

test("Stage 2.49.7 (1): computeCenteredGuideRect centers horizontally and vertically in portrait & landscape views", () => {
  const viewports = [
    { name: "small portrait", w: 320, h: 440 },
    { name: "standard portrait", w: 393, h: 620 },
    { name: "tall portrait", w: 412, h: 780 },
    { name: "landscape phone", w: 680, h: 320 },
    { name: "tablet landscape", w: 900, h: 520 }
  ];

  for (const vp of viewports) {
    const rect = computeCenteredGuideRect(vp.w, vp.h);
    assert.equal(rect.width, rect.height, `${vp.name} guide must be square`);
    assert.ok(rect.width > 0 && rect.width <= vp.w && rect.height <= vp.h);

    const leftGap = rect.x;
    const rightGap = vp.w - (rect.x + rect.width);
    const topGap = rect.y;
    const bottomGap = vp.h - (rect.y + rect.height);

    assert.ok(Math.abs(leftGap - rightGap) <= 1, `${vp.name} horizontal symmetry violated: ${leftGap} vs ${rightGap}`);
    assert.ok(Math.abs(topGap - bottomGap) <= 1, `${vp.name} vertical symmetry violated: ${topGap} vs ${bottomGap}`);
  }

  assert.deepEqual(computeCenteredGuideRect(0, 0), { x: 0, y: 0, width: 0, height: 0 });
});

test("Stage 2.49.7 (2): mapGuideRectToImageCrop accurately converts portrait & landscape FILL_CENTER guide coords", () => {
  // Portrait 393x620 CameraView + 3072x4096 portrait photo
  const pGuide = computeCenteredGuideRect(393, 620);
  const pCrop = mapGuideRectToImageCrop({
    previewWidth: 393,
    previewHeight: 620,
    guideRect: pGuide,
    imageWidth: 3072,
    imageHeight: 4096
  });
  assert.ok(pCrop);
  assert.equal(pCrop.width, pCrop.height);
  assert.equal(pCrop.originX, 548);
  assert.equal(pCrop.originY, 1064);
  assert.equal(pCrop.width, 1975);
  assert.ok(pCrop.originX + pCrop.width <= 3072);
  assert.ok(pCrop.originY + pCrop.height <= 4096);
  // Check image-space symmetry
  assert.ok(Math.abs(pCrop.originX - (3072 - (pCrop.originX + pCrop.width))) <= 4);
  assert.ok(Math.abs(pCrop.originY - (4096 - (pCrop.originY + pCrop.height))) <= 12);

  // Landscape 680x320 CameraView + 4096x3072 landscape photo
  const lGuide = computeCenteredGuideRect(680, 320);
  const lCrop = mapGuideRectToImageCrop({
    previewWidth: 680,
    previewHeight: 320,
    guideRect: lGuide,
    imageWidth: 4096,
    imageHeight: 3072
  });
  assert.ok(lCrop);
  assert.equal(lCrop.width, lCrop.height);
  assert.ok(lCrop.originX + lCrop.width <= 4096);
  assert.ok(lCrop.originY + lCrop.height <= 3072);
  assert.ok(Math.abs(lCrop.originX - (4096 - (lCrop.originX + lCrop.width))) <= 12);
  assert.ok(Math.abs(lCrop.originY - (3072 - (lCrop.originY + lCrop.height))) <= 12);

  // Missing / zero bounds cleanly returns null without throwing
  assert.equal(
    mapGuideRectToImageCrop({ previewWidth: 0, previewHeight: 620, guideRect: pGuide, imageWidth: 3072, imageHeight: 4096 }),
    null
  );
  assert.equal(
    mapGuideRectToImageCrop({ previewWidth: 393, previewHeight: 620, guideRect: pGuide, imageWidth: 0, imageHeight: 4096 }),
    null
  );
});

test("Stage 2.49.7 (3): foodRecognitionService crops intermediate PNG to exact guide rect & preserves originalAsset", async () => {
  resetFoodRecognitionSessionForTests();
  clearFoodScanDiagnosticsForTests();

  const sampleB64 = loadSampleJpeg();
  const capturedAsset = {
    uri: "file:///data/user/0/com.nutriscan.app.dev/cache/Camera/orig_3072x4096.jpg",
    width: 3072,
    height: 4096,
    mimeType: "image/jpeg"
  };
  const framedAsset = attachGuideCropMetadataToAsset(capturedAsset, { width: 393, height: 620 });
  assert.ok(framedAsset.guideCropRect);

  const recordedOps = [];
  let ctxCreated = 0;
  let ctxReleased = 0;
  let imgCreated = 0;
  let imgReleased = 0;

  const ImageManipulator = {
    SaveFormat: { JPEG: "jpeg", PNG: "png" },
    ImageManipulator: {
      manipulate(source, options) {
        ctxCreated += 1;
        if (options) {
          recordedOps.push({ type: "load", options });
        }
        const ctx = {
          crop(rect) {
            recordedOps.push({ type: "crop", rect });
            return ctx;
          },
          resize(target) {
            recordedOps.push({ type: "resize", target });
            return ctx;
          },
          async renderAsync() {
            imgCreated += 1;
            const isFollowUp = typeof source !== "string";
            const imgW = isFollowUp ? 256 : 768;
            const imgH = isFollowUp ? 256 : 1024;
            return {
              width: imgW,
              height: imgH,
              async saveAsync(saveOpts) {
                recordedOps.push({ type: "save", format: saveOpts.format, compress: saveOpts.compress });
                return {
                  uri: "file:///data/user/0/com.nutriscan.app.dev/cache/ImageManipulator/guide_256x256.png",
                  width: imgW,
                  height: imgH,
                  base64: sampleB64
                };
              },
              release() {
                imgReleased += 1;
              }
            };
          },
          release() {
            ctxReleased += 1;
          }
        };
        return ctx;
      }
    }
  };

  const res = await recognizeFoodFromImageAsset(framedAsset, {
    ortModule: ortNode,
    resolveModelPath: async () => BUNDLED_ONNX,
    ImageManipulator,
    deleteTempFileFn: async () => {},
    keepPreviewFile: true,
    quietDiagnostics: true
  });

  // Verify bounded decode + scaled square crop inside decoded 768x1024 + 256 resize + PNG save
  const loadOp = recordedOps.find((o) => o.type === "load");
  assert.ok(loadOp && loadOp.options.maxWidth <= 1536);

  const cropOp = recordedOps.find((o) => o.type === "crop");
  assert.ok(cropOp, "Expected ImageContext.crop() to be called");
  assert.equal(cropOp.rect.width, cropOp.rect.height);
  assert.ok(cropOp.rect.originX + cropOp.rect.width <= 768);
  assert.ok(cropOp.rect.originY + cropOp.rect.height <= 1024);

  const resizeOp = recordedOps.find((o) => o.type === "resize");
  assert.deepEqual(resizeOp?.target, { width: 256 });

  const saveOp = recordedOps.find((o) => o.type === "save");
  assert.equal(saveOp?.format, "png");
  assert.equal(saveOp?.compress, 1);

  assert.equal(res.previewAsset.guideCropped, true);
  assert.equal(res.previewAsset.width, 256);
  assert.equal(res.previewAsset.height, 256);
  assert.equal(res.originalAsset.uri, capturedAsset.uri);
  assert.equal(res.originalAsset.width, 3072);
  assert.equal(res.originalAsset.height, 4096);
  assert.equal(ctxCreated, ctxReleased);
  assert.equal(imgCreated, imgReleased);
});

test("Stage 2.49.7 (4): Camera modal centers explicitly via guideRect & Recognize Dish preview avoids cover crop", () => {
  const modalSrc = fs.readFileSync(path.join(APP_ROOT, "src", "components", "InAppFoodCameraModal.js"), "utf8");
  const screenSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  const ctrlSrc = fs.readFileSync(path.join(APP_ROOT, "src", "utils", "inAppCameraController.js"), "utf8");

  assert.match(modalSrc, /computeCenteredGuideRect\(previewBounds\.width,\s*previewBounds\.height\)/);
  assert.match(modalSrc, /left:\s*guideRect\.x,\s*top:\s*guideRect\.y,\s*width:\s*guideRect\.width,\s*height:\s*guideRect\.height/);
  assert.match(modalSrc, /attachGuideCropMetadataToAsset\(outcome\.asset,\s*previewBounds\)/);

  // Preview Image matches aspectRatio cleanly with resizeMode="contain" instead of cropping to height: 220 cover
  assert.match(screenSrc, /resizeMode="contain"/);
  assert.match(screenSrc, /computeFoodPreviewFrameStyle\(/);
  assert.match(ctrlSrc, /aspectRatio:/);
  assert.match(screenSrc, /activeOriginalUriRef/);
});
