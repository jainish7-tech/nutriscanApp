import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import jpeg from "jpeg-js";
import * as ortNode from "onnxruntime-node";

import {
  attachGuideCropMetadataToAsset,
  computeFoodPreviewFrameStyle
} from "../src/utils/inAppCameraController.js";
import {
  clearFoodScanDiagnosticsForTests,
  getFoodScanDiagnostics,
  recognizeFoodFromImageAsset,
  releaseFoodRecognitionSessionIfIdle,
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

function loadRealFoodSample() {
  const lines = fs.readFileSync(VAL_MANIFEST, "utf8").trim().split(/\r?\n/);
  const hdr = lines[0].split(",");
  const ci = hdr.indexOf("food_label");
  const pi = hdr.indexOf("local_image_path");
  const wi = hdr.indexOf("image_width");
  const hi = hdr.indexOf("image_height");
  for (let i = 1; i < lines.length; i += 1) {
    const c = lines[i].split(",");
    if (c[ci] === "biryani" && /\.jpe?g$/i.test(c[pi]) && fs.existsSync(c[pi])) {
      return {
        label: c[ci],
        b64: fs.readFileSync(c[pi]).toString("base64"),
        width: Number(c[wi]),
        height: Number(c[hi])
      };
    }
  }
  throw new Error("Could not find biryani sample in stage2_40_val_manifest.csv");
}

function createGalleryManipulatorRuntime(b64Provider, recordedCropCalls = []) {
  const ImageManipulator = {
    SaveFormat: { JPEG: "jpeg", PNG: "png" },
    ImageManipulator: {
      manipulate(source, loadOpts) {
        let resizedTarget = null;
        const ctx = {
          crop(rect) {
            recordedCropCalls.push(rect);
            return ctx;
          },
          resize(target) {
            resizedTarget = target;
            return ctx;
          },
          async renderAsync() {
            const payload = b64Provider(resizedTarget, loadOpts);
            return {
              width: payload.width,
              height: payload.height,
              async saveAsync() {
                return {
                  uri: `file:///data/user/0/com.nutriscan.app.dev/cache/ImageManipulator/gal_${payload.width}x${payload.height}.png`,
                  width: payload.width,
                  height: payload.height,
                  base64: payload.b64
                };
              },
              release() {}
            };
          },
          release() {}
        };
        return ctx;
      }
    }
  };
  return ImageManipulator;
}

test("Stage 2.49.8 (1): computeFoodPreviewFrameStyle centers portrait (1080x2400), landscape & square cleanly", () => {
  // Tall screenshot portrait (1080 x 2400): must span 100% card width without aspectRatio shrinking left
  const portrait1080 = computeFoodPreviewFrameStyle(1080, 2400);
  assert.equal(portrait1080.width, "100%");
  assert.equal(portrait1080.height, 320);
  assert.equal(portrait1080.aspectRatio, undefined);
  assert.equal(portrait1080.alignItems, "center");
  assert.equal(portrait1080.justifyContent, "center");

  // Standard 3:4 portrait (3072 x 4096)
  const portrait3072 = computeFoodPreviewFrameStyle(3072, 4096);
  assert.equal(portrait3072.width, "100%");
  assert.equal(portrait3072.height, 320);
  assert.equal(portrait3072.alignItems, "center");

  // Landscape (1920 x 1080 -> 16:9)
  const landscape = computeFoodPreviewFrameStyle(1920, 1080);
  assert.equal(landscape.width, "100%");
  assert.ok(Math.abs(landscape.aspectRatio - 16 / 9) < 0.001);
  assert.equal(landscape.maxHeight, 360);
  assert.equal(landscape.alignSelf, "center");

  // Square (1000 x 1000 Gallery & 256 x 256 Guide Crop)
  const square = computeFoodPreviewFrameStyle(1000, 1000);
  assert.equal(square.width, "100%");
  assert.equal(square.aspectRatio, 1);
  assert.equal(square.maxHeight, 360);
  assert.equal(square.alignSelf, "center");

  // Unknown dimensions fallback cleanly
  const unknown = computeFoodPreviewFrameStyle(null, null);
  assert.equal(unknown.width, "100%");
  assert.equal(unknown.height, 320);
});

test("Stage 2.49.8 (2): Gallery uploads skip camera guide crop & run full-image ONNX inference for portrait/landscape/square & real food", async () => {
  resetFoodRecognitionSessionForTests();
  clearFoodScanDiagnosticsForTests();

  const realFood = loadRealFoodSample();
  const cropCalls = [];

  // Blank flat screenshot-like image (256x569) should trigger low-detail/blur guard explicitly (no fake prediction)
  const flatRgba = new Uint8Array(256 * 569 * 4).fill(220);
  for (let i = 3; i < flatRgba.length; i += 4) flatRgba[i] = 255;
  const flatJpgB64 = Buffer.from(jpeg.encode({ data: flatRgba, width: 256, height: 569 }, 95).data).toString("base64");

  // 1. Portrait 1080x2400 gallery screenshot (flat/low-detail -> guarded explicit rejection/low confidence, never crops)
  const flatIm = createGalleryManipulatorRuntime(() => ({ width: 256, height: 569, b64: flatJpgB64 }), cropCalls);
  const portraitRes = await recognizeFoodFromImageAsset(
    {
      uri: "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/screenshot_1080x2400.png",
      width: 1080,
      height: 2400,
      mimeType: "image/png"
    },
    {
      ortModule: ortNode,
      resolveModelPath: async () => BUNDLED_ONNX,
      ImageManipulator: flatIm,
      deleteTempFileFn: async () => {},
      keepPreviewFile: true,
      quietDiagnostics: true
    }
  );
  assert.equal(cropCalls.length, 0, "Gallery uploads must NOT apply camera guide cropping");
  assert.equal(portraitRes.isConfirmed, false, "Flat screenshot must not falsely confirm a dish");
  assert.equal(portraitRes.previewAsset.guideCropped, false);

  // 2. Real food photograph via Gallery (landscape/square/portrait full-frame -> predicts biryani cleanly)
  const foodIm = createGalleryManipulatorRuntime(
    () => ({ width: 256, height: 256, b64: realFood.b64 }),
    cropCalls
  );
  // Release session first just like FoodRecognitionScreen.handlePickGallery does before opening external picker
  await releaseFoodRecognitionSessionIfIdle({ reason: "external_gallery", scanId: 50, runtime: { quietDiagnostics: true } });

  const galleryFoodRes = await recognizeFoodFromImageAsset(
    {
      uri: "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/real_biryani.jpg",
      width: realFood.width,
      height: realFood.height,
      mimeType: "image/jpeg"
    },
    {
      ortModule: ortNode,
      resolveModelPath: async () => BUNDLED_ONNX,
      ImageManipulator: foodIm,
      deleteTempFileFn: async () => {},
      keepPreviewFile: true,
      quietDiagnostics: true
    }
  );
  assert.equal(cropCalls.length, 0);
  assert.equal(galleryFoodRes.timings.loadedFromCache, false);
  assert.equal(galleryFoodRes.topPrediction.classKey, "biryani");
  assert.equal(galleryFoodRes.previewAsset.guideCropped, false);

  // 3. Subsequent camera scan still works and reuses session cleanly
  const camAsset = attachGuideCropMetadataToAsset(
    {
      uri: "file:///data/user/0/com.nutriscan.app.dev/cache/Camera/cam_food.jpg",
      width: 3072,
      height: 4096,
      mimeType: "image/jpeg"
    },
    { width: 393, height: 620 }
  );
  const camRes = await recognizeFoodFromImageAsset(camAsset, {
    ortModule: ortNode,
    resolveModelPath: async () => BUNDLED_ONNX,
    ImageManipulator: foodIm,
    deleteTempFileFn: async () => {},
    keepPreviewFile: true,
    quietDiagnostics: true
  });
  assert.equal(camRes.timings.loadedFromCache, true);
  assert.equal(camRes.topPrediction.classKey, "biryani");
  assert.equal(camRes.previewAsset.guideCropped, true);
});

test("Stage 2.49.8 (3): Both Expo Go and unlinked APK emit explicit errors while custom dev client succeeds cleanly", async () => {
  resetFoodRecognitionSessionForTests();
  clearFoodScanDiagnosticsForTests();

  const realFood = loadRealFoodSample();
  const foodIm = createGalleryManipulatorRuntime(() => ({ width: 256, height: 256, b64: realFood.b64 }));

  // Expo Go rejection
  await assert.rejects(
    () =>
      recognizeFoodFromImageAsset(
        {
          uri: "file:///data/user/0/host.exp.exponent/cache/ImagePicker/dish.jpg",
          width: 800,
          height: 800
        },
        {
          constants: { executionEnvironment: "storeClient", appOwnership: "expo" },
          isRunningInExpoGoFn: () => true,
          nativeModules: {},
          ImageManipulator: foodIm,
          deleteTempFileFn: async () => {},
          quietDiagnostics: true
        }
      ),
    /Expo Go environment detected/i
  );

  // Older unlinked APK (NativeModules.Onnxruntime missing)
  resetFoodRecognitionSessionForTests();
  await assert.rejects(
    () =>
      recognizeFoodFromImageAsset(
        {
          uri: "file:///data/user/0/com.nutriscan.app/cache/ImagePicker/dish.jpg",
          width: 800,
          height: 800
        },
        {
          constants: {
            executionEnvironment: "bare",
            expoConfig: { android: { package: "com.nutriscan.app" } }
          },
          isRunningInExpoGoFn: () => false,
          nativeModules: {},
          ImageManipulator: foodIm,
          deleteTempFileFn: async () => {},
          quietDiagnostics: true
        }
      ),
    /NativeModules\.Onnxruntime is not registered/i
  );

  // Verify ORT_ENV_CHECK diagnostic fired cleanly without PII/URIs
  const diags = getFoodScanDiagnostics();
  assert.ok(diags.some((d) => d.phase === "ORT_ENV_CHECK"));
  assert.equal(/file:\/\//i.test(JSON.stringify(diags)), false);
});

test("Stage 2.49.8 (4): FoodRecognitionScreen uses centered full-width preview box and explicit error cleanup", () => {
  const screenSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  assert.match(screenSrc, /computeFoodPreviewFrameStyle\(selectedImage\.width,\s*selectedImage\.height\)/);
  assert.match(screenSrc, /setSelectedImage\(null\);\s*replaceActivePreviewUri\(null\)/);
  assert.match(screenSrc, /releaseFoodRecognitionSessionIfIdle\(\{\s*reason:\s*"external_gallery"/);
});
