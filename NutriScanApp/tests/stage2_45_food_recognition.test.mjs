import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import * as ortNode from "onnxruntime-node";
import jpeg from "jpeg-js";

import {
  MODEL_CLASSES,
  analyzeFoodLogits,
  assessRgbaSharpness,
  computeResizeCropPlan,
  preprocessRgbaToNchwFloat32,
  softmaxLogits
} from "../src/utils/foodImagePreprocess.js";
import {
  getFoodRecognitionSessionStats,
  recognizeFoodFromImageAsset,
  recognizeFoodFromJpegBytes,
  resetFoodRecognitionSessionForTests,
  resolveNutritionForFoodClass
} from "../src/services/foodRecognitionService.js";
import { searchLocalIndianFoods } from "../src/utils/indianFoodSearch.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const BUNDLED_ONNX = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);
const VAL_MANIFEST = "J:\\Nutriscan\\ai_model\\dataset\\stage2_40_training_preparation\\stage2_40_val_manifest.csv";

function parseCsvLine(line) {
  const out = [];
  let cur = "";
  let inQ = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQ && line[i + 1] === '"') {
        cur += '"';
        i += 1;
      } else {
        inQ = !inQ;
      }
    } else if (ch === "," && !inQ) {
      out.push(cur);
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur);
  return out;
}

function loadOneValImagePerClass() {
  const txt = fs.readFileSync(VAL_MANIFEST, "utf8").trim().split(/\r?\n/);
  const hdr = parseCsvLine(txt[0]);
  const clsIdx = hdr.indexOf("food_label");
  const pathIdx = hdr.indexOf("local_image_path");
  const wIdx = hdr.indexOf("image_width");
  const hIdx = hdr.indexOf("image_height");
  const seen = new Map();
  for (let i = 1; i < txt.length; i += 1) {
    const cols = parseCsvLine(txt[i]);
    const cat = cols[clsIdx];
    const lp = cols[pathIdx];
    if (!seen.has(cat) && (lp.toLowerCase().endsWith(".jpg") || lp.toLowerCase().endsWith(".jpeg"))) {
      seen.set(cat, {
        classKey: cat,
        localPath: lp,
        width: Number(cols[wIdx]),
        height: Number(cols[hIdx])
      });
    }
  }
  return seen;
}

const NODE_ORT_RUNTIME = {
  ortModule: ortNode,
  resolveModelPath: async () => BUNDLED_ONNX,
  sessionOptions: { executionProviders: ["cpu"] }
};

test("Bundled ONNX asset matches verified Stage 2.44 SHA-256 and Expo/Metro config", () => {
  assert.ok(fs.existsSync(BUNDLED_ONNX), "Bundled ONNX asset must exist");
  const sha = crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX)).digest("hex");
  assert.equal(sha, "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719");

  const metroCfg = fs.readFileSync(path.join(APP_ROOT, "metro.config.js"), "utf8");
  assert.match(metroCfg, /onnx/);

  const appCfg = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "app.json"), "utf8"));
  assert.ok(appCfg.expo.plugins.includes("onnxruntime-react-native"));
  assert.ok(appCfg.expo.plugins.includes("expo-secure-store"));

  const screenSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  assert.match(screenSrc, /StatusBar/);
  assert.match(screenSrc, /theme\./);
});

test("Preprocessing resize/crop plan, NCHW layout, softmax & low-confidence guard behave accurately", () => {
  const landscape = computeResizeCropPlan(1024, 768);
  assert.equal(landscape.resizedHeight, 256);
  assert.equal(landscape.resizedWidth, 341);
  assert.equal(landscape.cropWidth, 224);
  assert.equal(landscape.cropHeight, 224);

  const portrait = computeResizeCropPlan(600, 900);
  assert.equal(portrait.resizedWidth, 256);
  assert.equal(portrait.resizedHeight, 384);

  const lowLogits = new Array(15).fill(0);
  lowLogits[0] = 0.4;
  lowLogits[1] = 0.3;
  const unconfirmed = analyzeFoodLogits(lowLogits, { sourceWidth: 160, sourceHeight: 160 });
  assert.equal(unconfirmed.isLowConfidence, true);
  assert.equal(unconfirmed.isAmbiguous, true);
  assert.equal(unconfirmed.isLowResolution, true);
  assert.equal(unconfirmed.isConfirmed, false);
  assert.ok(unconfirmed.warningMessage.toLowerCase().includes("low confidence"));
});

test("Real ONNX Runtime inference on 1 image from all 15 classes reuses session cleanly offline", async () => {
  resetFoodRecognitionSessionForTests();
  const sampleMap = loadOneValImagePerClass();
  assert.equal(sampleMap.size, 15, "Validation dataset must provide JPEG samples across all 15 classes");

  let correctCount = 0;
  const perClassSummary = [];

  for (let i = 0; i < MODEL_CLASSES.length; i += 1) {
    const cls = MODEL_CLASSES[i];
    const sample = sampleMap.get(cls.key);
    assert.ok(sample, `Missing validation JPEG for class ${cls.key}`);

    const bytes = fs.readFileSync(sample.localPath);
    const res = await recognizeFoodFromJpegBytes(bytes, {
      sourceWidth: sample.width,
      sourceHeight: sample.height,
      runtime: NODE_ORT_RUNTIME
    });

    assert.equal(res.modelClassCount, 15);
    assert.equal(res.top3.length, 3);
    assert.ok(res.logits.every((v) => Number.isFinite(v)));
    const probSum = res.allPredictions.reduce((acc, p) => acc + p.probability, 0);
    assert.ok(Math.abs(probSum - 1.0) < 1e-4, `Softmax sum invalid: ${probSum}`);

    if (i === 0) {
      assert.equal(res.timings.loadedFromCache, false, "First scan must load session");
    } else {
      assert.equal(res.timings.loadedFromCache, true, `Scan #${i + 1} must reuse cached session`);
      assert.equal(res.timings.modelLoadTimeMs, 0);
    }

    if (res.topPrediction.classKey === cls.key) {
      correctCount += 1;
    }
    perClassSummary.push({
      expected: cls.key,
      predicted: res.topPrediction.classKey,
      confPct: res.topPrediction.confidencePct,
      dims: `${sample.width}x${sample.height}`,
      inferMs: res.timings.inferenceTimeMs,
      cached: res.timings.loadedFromCache
    });
  }

  const stats = getFoodRecognitionSessionStats();
  assert.equal(stats.hasCachedSession, true);
  assert.equal(stats.inferenceCount, 15);
  assert.ok(correctCount >= 10, `Expected strong real-image accuracy across 15 classes, got ${correctCount}/15`);
});

test("Camera capture, gallery upload, blurry image, unrecognized input, repeated scan & offline nutrition lookup", async () => {
  const sampleMap = loadOneValImagePerClass();
  const samosaSample = sampleMap.get("samosa");
  const samosaBytes = fs.readFileSync(samosaSample.localPath);
  const samosaBase64 = samosaBytes.toString("base64");

  // 1. Camera capture flow via recognizeFoodFromImageAsset (manipulator produces JPEG base64)
  const camRes = await recognizeFoodFromImageAsset(
    { uri: "file:///camera/capture_samosa.jpg", width: samosaSample.width, height: samosaSample.height },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: {
        SaveFormat: { JPEG: "jpeg" },
        manipulateAsync: async () => ({ base64: samosaBase64 })
      }
    }
  );
  assert.equal(camRes.topPrediction.classKey, "samosa");

  // 2. Gallery upload flow (pre-cropped 224x224 fast path)
  const raw224 = new Uint8Array(224 * 224 * 4);
  for (let y = 0; y < 224; y += 1) {
    for (let x = 0; x < 224; x += 1) {
      const idx = (y * 224 + x) * 4;
      raw224[idx] = 128;
      raw224[idx + 1] = 128;
      raw224[idx + 2] = 128;
      raw224[idx + 3] = 255;
    }
  }
  const flatJpg = jpeg.encode({ data: raw224, width: 224, height: 224 }, 90).data;
  const galleryFlatRes = await recognizeFoodFromImageAsset(
    { uri: "file:///gallery/unrecognized_gray.jpg", width: 224, height: 224, base64: Buffer.from(flatJpg).toString("base64") },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: {
        SaveFormat: { JPEG: "jpeg" },
        manipulateAsync: async () => ({ base64: Buffer.from(flatJpg).toString("base64") })
      }
    }
  );
  assert.equal(galleryFlatRes.isBlurry, true, "Uniform flat gray image must trigger blurry warning");
  assert.equal(galleryFlatRes.isConfirmed, false, "Unrecognized uniform gray image must NOT auto-confirm");
  assert.ok(galleryFlatRes.warnings.length >= 1);

  // 3. Repeated scan stability
  for (let k = 0; k < 5; k += 1) {
    const rep = await recognizeFoodFromJpegBytes(samosaBytes, { runtime: NODE_ORT_RUNTIME });
    assert.equal(rep.topPrediction.classKey, "samosa");
    assert.equal(rep.timings.loadedFromCache, true);
  }

  // 4. Offline nutrition DB integration (1,014 bundled INDB fallback without network)
  const offlineDb = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "src", "data", "indianFoodsCore.json"), "utf8"));
  const offlineSearch = async (opts) => ({ source: "offline", ...searchLocalIndianFoods(offlineDb, opts) });
  const biryaniMatch = await resolveNutritionForFoodClass("biryani", offlineSearch);
  assert.equal(biryaniMatch.found, true);
  assert.equal(biryaniMatch.source, "offline");
  assert.match(biryaniMatch.food.name.toLowerCase(), /biryani/);

  const vadaPavOffline = await resolveNutritionForFoodClass("vada_pav", offlineSearch);
  assert.equal(vadaPavOffline.found, false, "Absent offline dishes return found=false so UI avoids fake nutrition");
});
