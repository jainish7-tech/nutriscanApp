import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import * as ortNode from "onnxruntime-node";

import {
  executeInAppCameraCapture,
  normalizeCapturedPhotoAsset,
  requestInAppCameraPermission
} from "../src/utils/inAppCameraController.js";
import {
  clearFoodScanDiagnosticsForTests,
  cleanupTempImageFile,
  getFoodRecognitionSessionStats,
  getFoodScanDiagnostics,
  isAppOwnedTempImageUri,
  nextFoodScanId,
  recognizeFoodFromImageAsset,
  recordFoodScanDiagnostic,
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

function loadFirstSampleJpeg() {
  const lines = fs.readFileSync(VAL_MANIFEST, "utf8").trim().split(/\r?\n/);
  const hdr = lines[0].split(",");
  const ci = hdr.indexOf("food_label");
  const pi = hdr.indexOf("local_image_path");
  const wi = hdr.indexOf("image_width");
  const hi = hdr.indexOf("image_height");
  for (let i = 1; i < lines.length; i += 1) {
    const c = lines[i].split(",");
    if (/\.jpe?g$/i.test(c[pi]) && fs.existsSync(c[pi])) {
      return {
        label: c[ci],
        path: c[pi],
        b64: fs.readFileSync(c[pi]).toString("base64"),
        width: Number(c[wi]),
        height: Number(c[hi])
      };
    }
  }
  throw new Error("Could not find sample JPEG in stage2_40_val_manifest.csv");
}

function createCameraHarnessRuntime(sampleB64) {
  const activeFiles = new Set();
  const deletedFiles = [];
  let ctxCreated = 0;
  let ctxReleased = 0;
  let imgCreated = 0;
  let imgReleased = 0;

  const ImageManipulator = {
    SaveFormat: { JPEG: "jpeg", PNG: "png" },
    ImageManipulator: {
      manipulate(source) {
        const idx = ctxCreated;
        ctxCreated += 1;
        const ctx = {
          source,
          resize() {
            return ctx;
          },
          async renderAsync() {
            imgCreated += 1;
            return {
              width: 256,
              height: 341,
              async saveAsync() {
                const uri = `file:///data/user/0/com.nutriscan.app.dev/cache/ImageManipulator/out_${idx}.png`;
                activeFiles.add(uri);
                return { uri, width: 256, height: 341, base64: sampleB64 };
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

  return {
    runtime: {
      ortModule: ortNode,
      resolveModelPath: async () => BUNDLED_ONNX,
      ImageManipulator,
      deleteTempFileFn: async (uri) => {
        activeFiles.delete(uri);
        deletedFiles.push(uri);
      },
      readBase64Fn: async () => sampleB64,
      keepPreviewFile: true,
      quietDiagnostics: true
    },
    registerFile: (uri) => {
      activeFiles.add(uri);
      return uri;
    },
    getStats: () => ({
      activeCount: activeFiles.size,
      activeFiles: Array.from(activeFiles),
      deletedFiles: [...deletedFiles],
      ctxCreated,
      ctxReleased,
      imgCreated,
      imgReleased
    })
  };
}

test("Stage 2.49.5: inAppCameraController permission, capture options, locking & telemetry", async () => {
  clearFoodScanDiagnosticsForTests();
  const scanId = nextFoodScanId();

  const deniedPerm = await requestInAppCameraPermission({
    currentPermission: { granted: false, status: "undetermined", canAskAgain: true },
    requestPermissionFn: async () => ({ granted: false, status: "denied", canAskAgain: false }),
    scanId,
    onDiagnostic: (phase, details) => recordFoodScanDiagnostic(phase, details, { quietDiagnostics: true })
  });
  assert.equal(deniedPerm.granted, false);
  assert.equal(deniedPerm.canAskAgain, false);

  const grantedPerm = await requestInAppCameraPermission({
    currentPermission: { granted: false, status: "undetermined", canAskAgain: true },
    requestPermissionFn: async () => ({ granted: true, status: "granted", canAskAgain: true }),
    scanId,
    onDiagnostic: (phase, details) => recordFoodScanDiagnostic(phase, details, { quietDiagnostics: true })
  });
  assert.equal(grantedPerm.granted, true);

  let takePictureCalls = 0;
  let capturedOpts = null;
  let releasePendingCapture;
  const cameraRef = {
    current: {
      takePictureAsync: async (opts) => {
        takePictureCalls += 1;
        capturedOpts = opts;
        await new Promise((resolve) => {
          releasePendingCapture = resolve;
        });
        return {
          uri: "file:///data/user/0/com.nutriscan.app.dev/cache/Camera/cam-1.jpg",
          width: 3024,
          height: 4032,
          format: "jpg"
        };
      }
    }
  };
  const lockRef = { current: false };

  const notReady = await executeInAppCameraCapture({
    cameraRef,
    captureLockRef: lockRef,
    isCameraReady: false,
    scanId
  });
  assert.equal(notReady.captured, false);
  assert.equal(notReady.reason, "camera_not_ready");

  const firstPromise = executeInAppCameraCapture({
    cameraRef,
    captureLockRef: lockRef,
    isCameraReady: true,
    scanId,
    onDiagnostic: (phase, details) => recordFoodScanDiagnostic(phase, details, { quietDiagnostics: true })
  });
  // Double-tap shutter while first capture is in flight must be blocked synchronously
  const duplicateTap = await executeInAppCameraCapture({
    cameraRef,
    captureLockRef: lockRef,
    isCameraReady: true,
    scanId
  });
  assert.equal(duplicateTap.captured, false);
  assert.equal(duplicateTap.reason, "capture_locked");

  releasePendingCapture();
  const firstResult = await firstPromise;
  assert.equal(takePictureCalls, 1);
  assert.deepEqual(capturedOpts, {
    quality: 1,
    base64: false,
    exif: false,
    shutterSound: false
  });
  assert.equal(firstResult.captured, true);
  assert.equal(firstResult.asset.mimeType, "image/jpeg");
  assert.equal(lockRef.current, false);

  assert.throws(() => normalizeCapturedPhotoAsset({ width: 100, height: 100 }), /missing a local URI/i);

  const diags = getFoodScanDiagnostics();
  assert.ok(diags.some((d) => d.phase === "CAMERA_PERMISSION" && d.granted === false));
  assert.ok(diags.some((d) => d.phase === "CAMERA_PERMISSION" && d.granted === true));
  assert.ok(diags.some((d) => d.phase === "CAPTURE_START" && d.source === "in_app_camera"));
  assert.ok(diags.some((d) => d.phase === "CAPTURE_COMPLETE" && d.width === 3024 && d.height === 4032));
  const serialized = JSON.stringify(diags);
  assert.equal(/file:\/\//i.test(serialized), false, "Diagnostics must never leak local file URIs");
});

test("Stage 2.49.5: 10 consecutive in-app camera captures reuse ONNX session cleanly with zero cache/native leaks", async () => {
  resetFoodRecognitionSessionForTests();
  clearFoodScanDiagnosticsForTests();

  const sample = loadFirstSampleJpeg();
  const harness = createCameraHarnessRuntime(sample.b64);
  const cameraUri = "file:///data/user/0/com.nutriscan.app.dev/cache/Camera/photo_0.jpg";
  assert.equal(isAppOwnedTempImageUri(cameraUri), true);

  let activePreviewUri = null;
  const topClasses = [];

  for (let i = 0; i < 10; i += 1) {
    const scanId = nextFoodScanId();
    const rawCamUri = harness.registerFile(
      `file:///data/user/0/com.nutriscan.app.dev/cache/Camera/inapp_${i}.jpg`
    );
    const camRef = {
      current: {
        takePictureAsync: async () => ({
          uri: rawCamUri,
          width: sample.width,
          height: sample.height,
          format: "jpg"
        })
      }
    };
    const cap = await executeInAppCameraCapture({
      cameraRef: camRef,
      captureLockRef: { current: false },
      isCameraReady: true,
      scanId,
      onDiagnostic: (phase, details) => recordFoodScanDiagnostic(phase, details, { quietDiagnostics: true })
    });
    assert.equal(cap.captured, true);

    const res = await recognizeFoodFromImageAsset(cap.asset, {
      ...harness.runtime,
      scanId
    });
    assert.equal(res.timings.loadedFromCache, i > 0);
    topClasses.push(res.topPrediction.classKey);

    const nextPreviewUri = res.previewAsset?.uri || cap.asset.uri;
    const prevPreviewUri = activePreviewUri;
    activePreviewUri = nextPreviewUri;
    if (cap.asset.uri !== nextPreviewUri) {
      await cleanupTempImageFile(cap.asset.uri, { deleteTempFileFn: harness.runtime.deleteTempFileFn });
    }
    if (prevPreviewUri && prevPreviewUri !== nextPreviewUri) {
      await cleanupTempImageFile(prevPreviewUri, { deleteTempFileFn: harness.runtime.deleteTempFileFn });
    }
  }

  assert.equal(new Set(topClasses).size, 1);
  const stats = harness.getStats();
  assert.equal(stats.ctxCreated, 10);
  assert.equal(stats.ctxReleased, 10);
  assert.equal(stats.imgCreated, 10);
  assert.equal(stats.imgReleased, 10);
  assert.equal(stats.activeCount, 1, "Only active preview image should remain on disk");
  assert.equal(stats.deletedFiles.filter((u) => u.includes("/Camera/")).length, 10);

  const sessStats = getFoodRecognitionSessionStats();
  assert.equal(sessStats.hasCachedSession, true);
  assert.equal(sessStats.inferenceCount, 10);
});

test("Stage 2.49.5: releaseFoodRecognitionSessionIfIdle never interrupts active inference and cleanly reinitializes ONNX", async () => {
  resetFoodRecognitionSessionForTests();
  clearFoodScanDiagnosticsForTests();

  // Part A: Active-inference serialization test with instrumented session double
  let activeRunCount = 0;
  let releaseCalledWhileRunning = false;
  let releaseCalls = 0;
  let runCalls = 0;
  let finishBlockedInference;
  const mockInferenceStarted = new Promise((resolve) => {
    var notify = resolve;
    globalThis.__stage2495NotifyStart = notify;
  });

  const sample = loadFirstSampleJpeg();
  const harness = createCameraHarnessRuntime(sample.b64);

  const mockOrt = {
    Tensor: function MockTensor(type, data, dims) {
      this.type = type;
      this.data = data;
      this.dims = dims;
    },
    InferenceSession: {
      create: async () => ({
        inputNames: ["input"],
        outputNames: ["logits"],
        async run() {
          runCalls += 1;
          activeRunCount += 1;
          if (runCalls === 1) {
            globalThis.__stage2495NotifyStart?.();
            await new Promise((resolve) => {
              finishBlockedInference = resolve;
            });
          }
          activeRunCount -= 1;
          return {
            logits: { data: new Float32Array(15).fill(0.1) }
          };
        },
        async release() {
          if (activeRunCount > 0) {
            releaseCalledWhileRunning = true;
          }
          releaseCalls += 1;
        }
      })
    }
  };

  const scan1Promise = recognizeFoodFromImageAsset(
    {
      uri: "file:///data/user/0/com.nutriscan.app.dev/cache/Camera/concurrent_1.jpg",
      width: sample.width,
      height: sample.height,
      mimeType: "image/jpeg"
    },
    { ...harness.runtime, ortModule: mockOrt, scanId: 101 }
  );

  await mockInferenceStarted;
  const releasePromise = releaseFoodRecognitionSessionIfIdle({
    reason: "external_gallery",
    scanId: 102,
    runtime: { quietDiagnostics: true }
  });

  // Yield microtasks; release must stay queued behind active run()
  await Promise.resolve();
  assert.equal(releaseCalls, 0);

  finishBlockedInference();
  const [scan1Res, releaseRes] = await Promise.all([scan1Promise, releasePromise]);
  assert.ok(scan1Res.topPrediction.classKey);
  assert.equal(releaseCalledWhileRunning, false);
  assert.equal(releaseCalls, 1);
  assert.equal(releaseRes.released, true);
  assert.equal(getFoodRecognitionSessionStats().hasCachedSession, false);

  // Subsequent gallery scan re-initializes session cleanly
  const galleryRes = await recognizeFoodFromImageAsset(
    {
      uri: "file:///data/user/0/com.nutriscan.app.dev/cache/ImagePicker/gallery_1.jpg",
      width: sample.width,
      height: sample.height,
      mimeType: "image/jpeg"
    },
    { ...harness.runtime, ortModule: mockOrt, scanId: 103 }
  );
  assert.equal(galleryRes.timings.loadedFromCache, false);
  assert.equal(runCalls, 2);

  // Part B: Real onnxruntime-node release + reinit verification
  resetFoodRecognitionSessionForTests();
  const real1 = await recognizeFoodFromImageAsset(
    {
      uri: "file:///data/user/0/com.nutriscan.app.dev/cache/Camera/real_1.jpg",
      width: sample.width,
      height: sample.height,
      mimeType: "image/jpeg"
    },
    { ...harness.runtime, scanId: 201 }
  );
  assert.equal(real1.timings.loadedFromCache, false);

  const realRelease = await releaseFoodRecognitionSessionIfIdle({
    reason: "screen_unmount",
    scanId: 201,
    runtime: { quietDiagnostics: true }
  });
  assert.equal(realRelease.released, true);
  assert.equal(getFoodRecognitionSessionStats().hasCachedSession, false);

  const real2 = await recognizeFoodFromImageAsset(
    {
      uri: "file:///data/user/0/com.nutriscan.app.dev/cache/Camera/real_2.jpg",
      width: sample.width,
      height: sample.height,
      mimeType: "image/jpeg"
    },
    { ...harness.runtime, scanId: 202 }
  );
  assert.equal(real2.timings.loadedFromCache, false);
  assert.equal(real2.topPrediction.classKey, real1.topPrediction.classKey);

  const diags = getFoodScanDiagnostics();
  assert.ok(diags.some((d) => d.phase === "SESSION_RELEASED" && d.reason === "screen_unmount"));
});

test("Stage 2.49.5: FoodRecognitionScreen & InAppFoodCameraModal source integration contracts", () => {
  const screenSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  const modalSrc = fs.readFileSync(path.join(APP_ROOT, "src", "components", "InAppFoodCameraModal.js"), "utf8");

  // Primary capture uses in-app CameraView modal, while preserving Gallery & System Camera fallback
  assert.match(screenSrc, /useCameraPermissions/);
  assert.match(screenSrc, /InAppFoodCameraModal/);
  assert.match(screenSrc, /onPress=\{handleOpenInAppCamera\}/);
  assert.match(screenSrc, /RECOGNITION_HANDOFF/);
  assert.match(screenSrc, /handlePickGallery/);
  assert.match(screenSrc, /handleSystemCameraFallback/);
  assert.match(screenSrc, /Continue Manually Instead/);

  // Session stays cached across in-app camera scans, and releases cleanly before external activities / unmount
  assert.match(screenSrc, /releaseFoodRecognitionSessionIfIdle\(\{\s*reason:\s*"external_gallery"/);
  assert.match(screenSrc, /releaseFoodRecognitionSessionIfIdle\(\{\s*reason:\s*"external_system_camera"/);
  assert.match(screenSrc, /releaseFoodRecognitionSessionIfIdle\(\{\s*reason:\s*"screen_unmount"/);

  // Modal lifecycle & controls
  assert.match(modalSrc, /CameraView/);
  assert.match(modalSrc, /CAMERA_MOUNT/);
  assert.match(modalSrc, /CAMERA_UNMOUNT/);
  assert.match(modalSrc, /Try System Camera/);
  assert.match(modalSrc, /Choose From Gallery/);
  assert.match(modalSrc, /← Cancel/);
});
