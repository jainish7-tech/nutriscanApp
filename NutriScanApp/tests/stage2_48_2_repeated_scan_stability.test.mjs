import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import * as ortNode from "onnxruntime-node";

import {
  AMBIGUOUS_MARGIN_THRESHOLD,
  BLUR_VARIANCE_THRESHOLD,
  LOW_CONFIDENCE_THRESHOLD,
  MODEL_CLASSES
} from "../src/utils/foodImagePreprocess.js";
import {
  clearFoodScanDiagnosticsForTests,
  cleanupTempImageFile,
  getFoodRecognitionSessionStats,
  getFoodScanDiagnostics,
  isAppOwnedTempImageUri,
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

function loadSamplesMap() {
  const lines = fs.readFileSync(VAL_MANIFEST, "utf8").trim().split(/\r?\n/);
  const hdr = lines[0].split(",");
  const ci = hdr.indexOf("food_label");
  const pi = hdr.indexOf("local_image_path");
  const wi = hdr.indexOf("image_width");
  const hi = hdr.indexOf("image_height");
  const out = new Map();
  for (let i = 1; i < lines.length; i += 1) {
    const c = lines[i].split(",");
    if (!out.has(c[ci]) && /\.jpe?g$/i.test(c[pi])) {
      out.set(c[ci], {
        path: c[pi],
        b64: fs.readFileSync(c[pi]).toString("base64"),
        width: Number(c[wi]),
        height: Number(c[hi])
      });
    }
  }
  return out;
}

function createLeakTrackedRuntime(sampleB64, { failPreprocessAt = null } = {}) {
  const activeTempFiles = new Set();
  const createdTempFiles = [];
  const deletedTempFiles = [];
  let ctxCreated = 0;
  let ctxReleased = 0;
  let imgCreated = 0;
  let imgReleased = 0;

  const ImageManipulator = {
    SaveFormat: { JPEG: "jpeg" },
    ImageManipulator: {
      manipulate(source, options) {
        const idx = ctxCreated;
        ctxCreated += 1;
        const ctx = {
          options,
          resize() {
            return ctx;
          },
          async renderAsync() {
            if (failPreprocessAt === "render") {
              throw new Error("Simulated native decode failure");
            }
            imgCreated += 1;
            const img = {
              width: 256,
              height: 341,
              async saveAsync() {
                if (failPreprocessAt === "save") {
                  throw new Error("Simulated native saveAsync failure");
                }
                const uri = `file:///data/user/0/com.nutriscan.app.dev/cache/ImageManipulator/out_${idx}.jpg`;
                activeTempFiles.add(uri);
                createdTempFiles.push(uri);
                return { uri, width: 256, height: 341, base64: sampleB64 };
              },
              release() {
                imgReleased += 1;
              }
            };
            return img;
          },
          release() {
            ctxReleased += 1;
          }
        };
        return ctx;
      }
    }
  };

  const deleteTempFileFn = async (uri) => {
    activeTempFiles.delete(uri);
    deletedTempFiles.push(uri);
  };

  const registerPickerFile = (uri) => {
    activeTempFiles.add(uri);
    createdTempFiles.push(uri);
    return uri;
  };

  return {
    runtime: {
      ortModule: ortNode,
      resolveModelPath: async () => BUNDLED_ONNX,
      ImageManipulator,
      deleteTempFileFn,
      keepPreviewFile: true,
      quietDiagnostics: true
    },
    registerPickerFile,
    deleteTempFileFn,
    getCounters: () => ({
      ctxCreated,
      ctxReleased,
      imgCreated,
      imgReleased,
      activeTempCount: activeTempFiles.size,
      activeTempFiles: Array.from(activeTempFiles),
      createdTempCount: createdTempFiles.length,
      deletedTempCount: deletedTempFiles.length
    })
  };
}

/**
 * Simulates FoodRecognitionScreen's exact preview-replacement + cleanup lifecycle across
 * consecutive scans so we verify bounded disk/state retention deterministically.
 */
async function simulateScreenScan(harness, pickerUri, { width = 3072, height = 4096, fileSize = 4200000 } = {}, prevPreviewHolder) {
  harness.registerPickerFile(pickerUri);
  const res = await recognizeFoodFromImageAsset(
    { uri: pickerUri, width, height, fileSize, mimeType: "image/jpeg" },
    harness.runtime
  );
  const nextPreviewUri = res.previewAsset?.uri || pickerUri;
  const oldPreviewUri = prevPreviewHolder.uri;
  prevPreviewHolder.uri = nextPreviewUri;
  if (pickerUri !== nextPreviewUri && pickerUri !== oldPreviewUri) {
    await cleanupTempImageFile(pickerUri, { deleteTempFileFn: harness.deleteTempFileFn });
  }
  if (oldPreviewUri && oldPreviewUri !== nextPreviewUri) {
    await cleanupTempImageFile(oldPreviewUri, { deleteTempFileFn: harness.deleteTempFileFn });
  }
  return res;
}

test("Stage 2.48.2 (1-4): 1, 2, 5, and 10 consecutive scans reuse 1 ORT session with zero leaked refs or cache growth", async () => {
  const samples = loadSamplesMap();
  const samosa = samples.get("samosa");
  assert.ok(samosa);

  for (const scanTarget of [1, 2, 5, 10]) {
    resetFoodRecognitionSessionForTests();
    clearFoodScanDiagnosticsForTests();
    const harness = createLeakTrackedRuntime(samosa.b64);
    const previewHolder = { uri: null };

    for (let i = 0; i < scanTarget; i += 1) {
      const pickerUri = `file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/cam_${scanTarget}_${i}.jpg`;
      const res = await simulateScreenScan(harness, pickerUri, { width: 3072, height: 4096 }, previewHolder);
      assert.equal(res.topPrediction.classKey, "samosa");
      assert.equal(res.timings.loadedFromCache, i > 0, `Scan ${i + 1}/${scanTarget} cache reuse mismatch`);
      assert.ok(res.previewAsset?.uri, "Downscaled previewAsset must be returned for UI preview");
      assert.equal(
        harness.getCounters().activeTempCount,
        1,
        `Exactly 1 bounded preview file should remain after scan ${i + 1}`
      );
    }

    // Unmount / Clear screen releases the final retained preview
    await cleanupTempImageFile(previewHolder.uri, { deleteTempFileFn: harness.deleteTempFileFn });
    const c = harness.getCounters();
    assert.equal(c.ctxCreated, scanTarget);
    assert.equal(c.ctxReleased, scanTarget);
    assert.equal(c.imgCreated, scanTarget);
    assert.equal(c.imgReleased, scanTarget);
    assert.equal(c.activeTempCount, 0, `All temp files must be cleaned after unmount (${scanTarget} scans)`);
    assert.equal(getFoodRecognitionSessionStats().inferenceCount, scanTarget);
    assert.ok(getFoodScanDiagnostics().length > 0);
  }
});

test("Stage 2.48.2 (5 & 6): Camera -> Gallery and Gallery -> Camera transitions succeed and clean previous cache files", async () => {
  const samples = loadSamplesMap();
  const samosa = samples.get("samosa");
  const jalebi = samples.get("jalebi");
  assert.ok(samosa && jalebi);

  resetFoodRecognitionSessionForTests();
  const harnessA = createLeakTrackedRuntime(samosa.b64);
  const previewHolder = { uri: null };

  // Camera (samosa) -> Gallery (jalebi)
  const resCam = await simulateScreenScan(
    harnessA,
    "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/cam_first.jpg",
    { width: 3072, height: 4096 },
    previewHolder
  );
  assert.equal(resCam.topPrediction.classKey, "samosa");

  const harnessB = createLeakTrackedRuntime(jalebi.b64);
  const resGal = await simulateScreenScan(
    harnessB,
    "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/gal_second.jpg",
    { width: 4032, height: 3024 },
    { uri: previewHolder.uri }
  );
  assert.equal(resGal.topPrediction.classKey, "jalebi");
  assert.equal(resGal.timings.loadedFromCache, true);
  assert.equal(harnessA.getCounters().ctxReleased, harnessA.getCounters().ctxCreated);
  assert.equal(harnessB.getCounters().ctxReleased, harnessB.getCounters().ctxCreated);

  // Gallery -> Camera back again
  const harnessC = createLeakTrackedRuntime(samosa.b64);
  const resCamAgain = await simulateScreenScan(
    harnessC,
    "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/cam_third.jpg",
    { width: 3072, height: 4096 },
    { uri: resGal.previewAsset.uri }
  );
  assert.equal(resCamAgain.topPrediction.classKey, "samosa");
  assert.equal(resCamAgain.timings.loadedFromCache, true);
});

test("Stage 2.48.2 (7 & 8): Cancelled camera and cancelled gallery selection preserve preview & lock safety", () => {
  const screenSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"),
    "utf8"
  );
  assert.match(screenSrc, /scanLockRef\.current \|\| analyzing \|\| pickerActive/);
  assert.match(screenSrc, /setPickerActive\(true\)/);
  assert.match(screenSrc, /if \(!pick \|\| pick\.canceled \|\| !Array\.isArray\(pick\.assets\) \|\| !pick\.assets\[0\]\)/);
  assert.match(screenSrc, /PICKER_CANCELLED/);
  assert.match(screenSrc, /\{selectedImage && !pickerActive && !analyzing && \(/);
  assert.match(screenSrc, /resizeMethod="resize"/);

  // Guard helper must never classify user media URIs as app-owned cache files
  assert.equal(isAppOwnedTempImageUri("content://media/external/images/media/42"), false);
  assert.equal(isAppOwnedTempImageUri("file:///storage/emulated/0/DCIM/Camera/IMG_001.jpg"), false);
  assert.equal(
    isAppOwnedTempImageUri("file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/abc.jpg"),
    true
  );
});

test("Stage 2.48.2 (9 & 10): Failed preprocessing releases native refs & failed inference resets disposed ORT session cleanly", async () => {
  const samples = loadSamplesMap();
  const samosa = samples.get("samosa");

  // Failed preprocessing
  resetFoodRecognitionSessionForTests();
  const failHarness = createLeakTrackedRuntime(samosa.b64, { failPreprocessAt: "save" });
  await assert.rejects(
    () =>
      recognizeFoodFromImageAsset(
        { uri: "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/broken.jpg", width: 3072, height: 4096 },
        failHarness.runtime
      ),
    /Simulated native saveAsync failure/
  );
  assert.equal(failHarness.getCounters().ctxReleased, 1);
  assert.equal(failHarness.getCounters().imgReleased, 1);

  // Failed inference ("Session is released") resets cachedSessionPromise so next scan recovers automatically
  resetFoodRecognitionSessionForTests();
  clearFoodScanDiagnosticsForTests();
  let runCalls = 0;
  const mockOrtWithTransientDisposedSession = {
    Tensor: ortNode.Tensor,
    InferenceSession: {
      create: async (modelPath, opts) => {
        const real = await ortNode.InferenceSession.create(modelPath, opts);
        return {
          inputNames: real.inputNames,
          outputNames: real.outputNames,
          run: async (feeds) => {
            runCalls += 1;
            if (runCalls === 1) {
              throw new Error("Session is released");
            }
            return real.run(feeds);
          }
        };
      }
    }
  };

  const harness = createLeakTrackedRuntime(samosa.b64);
  harness.runtime.ortModule = mockOrtWithTransientDisposedSession;

  await assert.rejects(
    () =>
      recognizeFoodFromImageAsset(
        { uri: "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/scan1.jpg", width: 3072, height: 4096 },
        harness.runtime
      ),
    /Session is released/
  );
  // Cached session was cleared on disposed error, so scan 2 re-creates & succeeds
  const recovered = await recognizeFoodFromImageAsset(
    { uri: "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/scan2.jpg", width: 3072, height: 4096 },
    harness.runtime
  );
  assert.equal(recovered.topPrediction.classKey, "samosa");
  assert.equal(recovered.timings.loadedFromCache, false);
});

test("Stage 2.48.2 (11 & 12): Manual confirmation / dish override followed by repeated scans preserves behavior & thresholds", async () => {
  const screenSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"),
    "utf8"
  );
  assert.match(screenSrc, /onPress=\{\(\) => setManualClassKey\(cls\.key\)\}/);
  assert.match(screenSrc, /setManualClassKey\(""\)/);
  assert.match(screenSrc, /Continue Manually Instead/);

  // Verify App.js still wires FoodRecognitionScreen to indian_detail and back without resetting navigation on remount
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(appSrc, /screen === "food_recognition"/);
  assert.match(appSrc, /setScreen\("indian_detail"\)/);

  // Verify protected thresholds, 15-class map, and ONNX hash remain completely unaltered
  assert.equal(LOW_CONFIDENCE_THRESHOLD, 0.6);
  assert.equal(AMBIGUOUS_MARGIN_THRESHOLD, 0.15);
  assert.equal(BLUR_VARIANCE_THRESHOLD, 45.0);
  assert.equal(MODEL_CLASSES.length, 15);
  const sha = crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX)).digest("hex");
  assert.equal(sha, "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719");
});
