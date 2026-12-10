import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import * as ortNode from "onnxruntime-node";
import jpeg from "jpeg-js";

import {
  AMBIGUOUS_MARGIN_THRESHOLD,
  BLUR_VARIANCE_THRESHOLD,
  INPUT_HEIGHT,
  INPUT_WIDTH,
  LOW_CONFIDENCE_THRESHOLD,
  MODEL_CLASSES,
  preprocessRgbaToNchwFloat32
} from "../src/utils/foodImagePreprocess.js";
import {
  computeDecodeLoadOptions,
  getFoodRecognitionSessionStats,
  recognizeFoodFromImageAsset,
  recognizeFoodFromJpegBytes,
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

function firstValSamosaBytes() {
  const lines = fs.readFileSync(VAL_MANIFEST, "utf8").trim().split(/\r?\n/);
  const hdr = lines[0].split(",");
  const ci = hdr.indexOf("food_label");
  const pi = hdr.indexOf("local_image_path");
  for (let i = 1; i < lines.length; i += 1) {
    const cols = lines[i].split(",");
    if (cols[ci] === "samosa" && /\.jpe?g$/i.test(cols[pi])) {
      return fs.readFileSync(cols[pi]);
    }
  }
  throw new Error("Missing samosa validation sample");
}

const NODE_ORT_RUNTIME = {
  ortModule: ortNode,
  resolveModelPath: async () => BUNDLED_ONNX,
  sessionOptions: { executionProviders: ["cpu"] }
};

function createTrackedContextManipulator({
  samosaB64,
  renderedDimsByCall = [],
  failAt = null
}) {
  const calls = [];
  const deletedTempUris = [];
  let ctxCounter = 0;
  let imgCounter = 0;
  let releasedCtx = 0;
  let releasedImg = 0;

  const ImageManipulator = {
    SaveFormat: { JPEG: "jpeg" },
    ImageManipulator: {
      manipulate(source, options) {
        const callIndex = calls.length;
        ctxCounter += 1;
        const callRecord = {
          callIndex,
          isSharedRefInput: typeof source !== "string",
          source: typeof source === "string" ? source : `<ImageRef:${source.width}x${source.height}>`,
          options: options || null,
          resizes: [],
          saveOpts: null
        };
        calls.push(callRecord);

        const ctx = {
          resize(size) {
            callRecord.resizes.push(size);
            return ctx;
          },
          async renderAsync() {
            if (failAt === "render") {
              throw new Error("Simulated native decode/render failure");
            }
            imgCounter += 1;
            const dims = renderedDimsByCall[callIndex] || { width: 256, height: 341 };
            const img = {
              width: dims.width,
              height: dims.height,
              async saveAsync(saveOpts) {
                callRecord.saveOpts = saveOpts;
                if (failAt === "save") {
                  throw new Error("Simulated native JPEG save failure");
                }
                return {
                  uri: `file:///cache/ImageManipulator/out_${callIndex}.jpg`,
                  width: dims.width,
                  height: dims.height,
                  base64: samosaB64
                };
              },
              release() {
                releasedImg += 1;
              }
            };
            return img;
          },
          release() {
            releasedCtx += 1;
          }
        };
        return ctx;
      }
    }
  };

  return {
    ImageManipulator,
    deleteTempFileFn: async (uri) => {
      deletedTempUris.push(uri);
    },
    getMetrics: () => ({
      calls,
      deletedTempUris,
      ctxCreated: ctxCounter,
      ctxReleased: releasedCtx,
      imgCreated: imgCounter,
      imgReleased: releasedImg
    })
  };
}

test("Stage 2.48.1 (1): 3072x4096 camera photo bounds decode, cleans resources & preserves tensor/ONNX prediction", async () => {
  resetFoodRecognitionSessionForTests();
  const samosaBytes = firstValSamosaBytes();
  const samosaB64 = samosaBytes.toString("base64");

  const decodePlan = computeDecodeLoadOptions(3072, 4096);
  assert.deepEqual(decodePlan.loadOptions, { maxWidth: 345, maxHeight: 345 });
  assert.deepEqual(decodePlan.resizeTarget, { width: 256 });

  const tracked = createTrackedContextManipulator({
    samosaB64,
    renderedDimsByCall: [{ width: 256, height: 341 }]
  });

  const sourceUri = "file:///cache/ImagePicker/cam_3072x4096.jpg";
  const assetResult = await recognizeFoodFromImageAsset(
    { uri: sourceUri, width: 3072, height: 4096, mimeType: "image/jpeg" },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: tracked.ImageManipulator,
      deleteTempFileFn: tracked.deleteTempFileFn
    }
  );
  const directResult = await recognizeFoodFromJpegBytes(samosaBytes, {
    sourceWidth: 3072,
    sourceHeight: 4096,
    runtime: NODE_ORT_RUNTIME
  });

  assert.equal(assetResult.topPrediction.classKey, "samosa");
  assert.equal(assetResult.topPrediction.classKey, directResult.topPrediction.classKey);
  assert.deepEqual(assetResult.logits, directResult.logits);

  const m = tracked.getMetrics();
  assert.equal(m.calls.length, 1);
  assert.deepEqual(m.calls[0].options, { maxWidth: 345, maxHeight: 345 });
  assert.deepEqual(m.calls[0].resizes, [{ width: 256 }]);
  assert.equal(m.ctxCreated, 1);
  assert.equal(m.ctxReleased, 1);
  assert.equal(m.imgCreated, 1);
  assert.equal(m.imgReleased, 1);
  assert.deepEqual(m.deletedTempUris, ["file:///cache/ImageManipulator/out_0.jpg"]);
  assert.ok(!m.deletedTempUris.includes(sourceUri), "Must never delete ImagePicker source preview URI");
});

test("Stage 2.48.1 (2): Large gallery photos (4032x3024 & unknown dims) use bounded decode and in-memory ImageRef chaining", async () => {
  resetFoodRecognitionSessionForTests();
  const samosaBytes = firstValSamosaBytes();
  const samosaB64 = samosaBytes.toString("base64");

  // Case A: Landscape 4032x3024 gallery photo
  const trackedLandscape = createTrackedContextManipulator({
    samosaB64,
    renderedDimsByCall: [{ width: 341, height: 256 }]
  });
  const resLandscape = await recognizeFoodFromImageAsset(
    { uri: "file:///cache/ImagePicker/gallery_4032x3024.jpg", width: 4032, height: 3024 },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: trackedLandscape.ImageManipulator,
      deleteTempFileFn: trackedLandscape.deleteTempFileFn
    }
  );
  assert.equal(resLandscape.topPrediction.classKey, "samosa");
  const ml = trackedLandscape.getMetrics();
  assert.deepEqual(ml.calls[0].options, { maxWidth: 345, maxHeight: 345 });
  assert.deepEqual(ml.calls[0].resizes, [{ height: 256 }]);
  assert.equal(ml.ctxReleased, ml.ctxCreated);
  assert.equal(ml.imgReleased, ml.imgCreated);

  // Case B: Large gallery photo with unknown dimensions decodes bounded at 1024x1024, then chains ImageRef
  const trackedUnknown = createTrackedContextManipulator({
    samosaB64,
    renderedDimsByCall: [
      { width: 768, height: 1024 },
      { width: 256, height: 341 }
    ]
  });
  const resUnknown = await recognizeFoodFromImageAsset(
    { uri: "file:///cache/ImagePicker/gallery_unknown.jpg", mimeType: "image/jpeg" },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: trackedUnknown.ImageManipulator,
      deleteTempFileFn: trackedUnknown.deleteTempFileFn
    }
  );
  assert.equal(resUnknown.topPrediction.classKey, "samosa");
  const mu = trackedUnknown.getMetrics();
  assert.equal(mu.calls.length, 2);
  assert.deepEqual(mu.calls[0].options, { maxWidth: 1024, maxHeight: 1024 });
  assert.equal(mu.calls[1].isSharedRefInput, true, "Second step must chain in-memory ImageRef cleanly");
  assert.deepEqual(mu.calls[1].resizes, [{ width: 256 }]);
  assert.equal(mu.ctxCreated, 2);
  assert.equal(mu.ctxReleased, 2);
  assert.equal(mu.imgCreated, 2);
  assert.equal(mu.imgReleased, 2);
  assert.deepEqual(mu.deletedTempUris, ["file:///cache/ImageManipulator/out_1.jpg"]);
});

test("Stage 2.48.1 (3): Smaller photographs (200x150 and 224x224 fast path) preserve [1,3,224,224] ImageNet tensor", async () => {
  resetFoodRecognitionSessionForTests();
  const samosaBytes = firstValSamosaBytes();
  const samosaB64 = samosaBytes.toString("base64");

  const smallPlan = computeDecodeLoadOptions(200, 150);
  assert.ok(smallPlan.loadOptions.maxWidth >= 200);
  assert.deepEqual(smallPlan.resizeTarget, { height: 256 });

  const trackedSmall = createTrackedContextManipulator({
    samosaB64,
    renderedDimsByCall: [{ width: 341, height: 256 }]
  });
  const resSmall = await recognizeFoodFromImageAsset(
    { uri: "file:///cache/ImagePicker/small_200x150.jpg", width: 200, height: 150 },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: trackedSmall.ImageManipulator,
      deleteTempFileFn: trackedSmall.deleteTempFileFn
    }
  );
  assert.equal(resSmall.isLowResolution, true);
  assert.deepEqual(trackedSmall.getMetrics().calls[0].resizes, [{ height: 256 }]);

  // 224x224 inline base64 fast-path skips native manipulator completely and preserves NCHW normalization
  const rgba224 = new Uint8Array(INPUT_WIDTH * INPUT_HEIGHT * 4);
  for (let i = 0; i < rgba224.length; i += 4) {
    rgba224[i] = 128;
    rgba224[i + 1] = 64;
    rgba224[i + 2] = 192;
    rgba224[i + 3] = 255;
  }
  const prep = preprocessRgbaToNchwFloat32(rgba224, 224, 224, { alreadyCropped224: true });
  assert.deepEqual(prep.shape, [1, 3, 224, 224]);
  assert.equal(prep.tensorData.length, 3 * 224 * 224);
  assert.ok(Math.abs(prep.tensorData[0] - (128 / 255 - 0.485) / 0.229) < 1e-5);

  const jpg224 = Buffer.from(jpeg.encode({ data: rgba224, width: 224, height: 224 }, 92).data).toString("base64");
  const tracked224 = createTrackedContextManipulator({ samosaB64: jpg224 });
  const res224 = await recognizeFoodFromImageAsset(
    { uri: "file:///cache/crop_224.jpg", width: 224, height: 224, base64: jpg224 },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: tracked224.ImageManipulator
    }
  );
  assert.equal(tracked224.getMetrics().calls.length, 0);
  assert.equal(res224.modelClassCount, 15);
});

test("Stage 2.48.1 (4 & 5): FoodRecognitionScreen uses quality: 1 RawImageExporter and keeps camera/gallery cancellation safe", () => {
  const screenSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"),
    "utf8"
  );
  const qualityMatches = screenSrc.match(/quality:\s*1\b/g) || [];
  assert.equal(
    qualityMatches.length,
    2,
    "Both launchCameraAsync and launchImageLibraryAsync must pass quality: 1 to activate RawImageExporter"
  );
  assert.ok(!/quality:\s*0\.85\b/.test(screenSrc), "Legacy quality: 0.85 must not remain");
  assert.match(screenSrc, /!pick \|\| pick\.canceled \|\| !Array\.isArray\(pick\.assets\)/);
  assert.match(screenSrc, /scanLockRef\.current\s*=\s*false;\s*\}/);

  // Verify installed expo-image-picker indeed maps quality === 1.0 to RawImageExporter
  const mediaHandlerSrc = fs.readFileSync(
    path.join(
      APP_ROOT,
      "node_modules",
      "expo-image-picker",
      "android",
      "src",
      "main",
      "java",
      "expo",
      "modules",
      "imagepicker",
      "MediaHandler.kt"
    ),
    "utf8"
  );
  assert.match(mediaHandlerSrc, /options\.quality == ImagePickerConstants\.MAXIMUM_QUALITY[\s\S]*RawImageExporter\(\)/);
});

test("Stage 2.48.1 (6, 7 & 10): Invalid image URIs, preprocessing failures, native release cleanup & manual fallback", async () => {
  // Invalid URI
  await assert.rejects(
    () => recognizeFoodFromImageAsset({ uri: "   " }, NODE_ORT_RUNTIME),
    /No valid food image URI/
  );

  // Render failure still releases ImageManipulatorContext cleanly
  const failRender = createTrackedContextManipulator({ samosaB64: "", failAt: "render" });
  await assert.rejects(
    () =>
      recognizeFoodFromImageAsset(
        { uri: "file:///cache/ImagePicker/cam.jpg", width: 3072, height: 4096 },
        {
          ...NODE_ORT_RUNTIME,
          ImageManipulator: failRender.ImageManipulator,
          deleteTempFileFn: failRender.deleteTempFileFn
        }
      ),
    /Simulated native decode\/render failure/
  );
  assert.equal(failRender.getMetrics().ctxReleased, 1);

  // Save failure still releases both ImageManipulatorContext and ImageRef cleanly
  const failSave = createTrackedContextManipulator({ samosaB64: "", failAt: "save" });
  await assert.rejects(
    () =>
      recognizeFoodFromImageAsset(
        { uri: "file:///cache/ImagePicker/cam.jpg", width: 3072, height: 4096 },
        {
          ...NODE_ORT_RUNTIME,
          ImageManipulator: failSave.ImageManipulator,
          deleteTempFileFn: failSave.deleteTempFileFn
        }
      ),
    /Simulated native JPEG save failure/
  );
  assert.equal(failSave.getMetrics().ctxReleased, 1);
  assert.equal(failSave.getMetrics().imgReleased, 1);

  // Manual food selection & database fallback remain intact in FoodRecognitionScreen
  const screenSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"),
    "utf8"
  );
  assert.match(screenSrc, /Select the Correct Dish Manually/);
  assert.match(screenSrc, /Search Full Indian Food Database/);
  assert.match(screenSrc, /onOpenManualEntry/);
});

test("Stage 2.48.1 (8 & 9): Repeated consecutive scans & Task 3 AI model/threshold preservation", async () => {
  resetFoodRecognitionSessionForTests();
  const samosaBytes = firstValSamosaBytes();
  const samosaB64 = samosaBytes.toString("base64");
  const tracked = createTrackedContextManipulator({
    samosaB64,
    renderedDimsByCall: Array.from({ length: 6 }, () => ({ width: 256, height: 341 }))
  });

  for (let i = 0; i < 6; i += 1) {
    const res = await recognizeFoodFromImageAsset(
      { uri: `file:///cache/ImagePicker/cam_${i}.jpg`, width: 3072, height: 4096 },
      {
        ...NODE_ORT_RUNTIME,
        ImageManipulator: tracked.ImageManipulator,
        deleteTempFileFn: tracked.deleteTempFileFn
      }
    );
    assert.equal(res.topPrediction.classKey, "samosa");
    assert.equal(res.timings.loadedFromCache, i > 0);
  }

  const m = tracked.getMetrics();
  assert.equal(m.ctxCreated, 6);
  assert.equal(m.ctxReleased, 6);
  assert.equal(m.imgCreated, 6);
  assert.equal(m.imgReleased, 6);
  assert.equal(m.deletedTempUris.length, 6);
  assert.equal(getFoodRecognitionSessionStats().inferenceCount, 6);

  // Task 3 preservation checks
  assert.equal(LOW_CONFIDENCE_THRESHOLD, 0.6);
  assert.equal(AMBIGUOUS_MARGIN_THRESHOLD, 0.15);
  assert.equal(BLUR_VARIANCE_THRESHOLD, 45.0);
  assert.equal(MODEL_CLASSES.length, 15);
  assert.deepEqual(
    MODEL_CLASSES.map((c) => c.key),
    [
      "biryani",
      "chole_bhature",
      "samosa",
      "dal",
      "dhokla",
      "dosa",
      "jalebi",
      "poha",
      "gulab_jamun",
      "naan",
      "pakora",
      "paneer_dish",
      "pani_puri",
      "pav_bhaji",
      "vada_pav"
    ]
  );

  const sha = crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX)).digest("hex");
  assert.equal(sha, "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719");
});
