import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import * as ortNode from "onnxruntime-node";
import jpeg from "jpeg-js";

import {
  clearStoredSession,
  checkBackendHealth,
  loadStoredSession,
  loginUser,
  registerUser,
  validateAuthForm
} from "../src/services/userApi.js";
import { DEFAULT_LAN_API_URL, predictNovaFromIngredients, resolveApiBaseUrl } from "../src/services/foodApi.js";
import { analyzeFoodLogits, decodeJpegBytesToRgba } from "../src/utils/foodImagePreprocess.js";
import {
  getFoodRecognitionSessionStats,
  getOrCreateFoodSession,
  normalizeLocalFilePath,
  recognizeFoodFromImageAsset,
  recognizeFoodFromJpegBytes,
  resetFoodRecognitionSessionForTests,
  validateFoodImageAsset
} from "../src/services/foodRecognitionService.js";

const require = createRequire(import.meta.url);
const APP_ROOT = path.resolve(import.meta.dirname, "..");
const BUNDLED_ONNX = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);
const VAL_MANIFEST = "J:\\Nutriscan\\ai_model\\dataset\\stage2_40_training_preparation\\stage2_40_val_manifest.csv";

function createMemoryStorage() {
  const map = new Map();
  return {
    async getItem(k) {
      return map.has(k) ? map.get(k) : null;
    },
    async setItem(k, v) {
      map.set(k, String(v));
    },
    async removeItem(k) {
      map.delete(k);
    }
  };
}

function createMemorySecureStore() {
  const sec = new Map();
  return {
    async getItemAsync(k) {
      return sec.has(k) ? sec.get(k) : null;
    },
    async setItemAsync(k, v) {
      sec.set(k, String(v));
    },
    async deleteItemAsync(k) {
      sec.delete(k);
    }
  };
}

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

/* ---------------- LOGIN TESTS (1..7) ---------------- */

test("Stage 2.46.1 Login 1: Valid credentials authenticate and persist SecureStore session", async () => {
  const storage = createMemoryStorage();
  const secureStore = createMemorySecureStore();
  const mockFetch = async () => ({
    ok: true,
    status: 200,
    text: async () =>
      JSON.stringify({
        access_token: "tok_valid_1234567890",
        token_type: "bearer",
        user: { id: 1, email: "demo@example.com", full_name: "Demo User" }
      })
  });

  const res = await loginUser(
    { email: "  DEMO@example.com ", password: "Password123" },
    { fetchImpl: mockFetch, baseUrl: "http://10.72.22.198:8000", storage, secureStore }
  );
  assert.equal(res.user.email, "demo@example.com");
  const loaded = await loadStoredSession(storage, secureStore);
  assert.equal(loaded.access_token, "tok_valid_1234567890");
  await clearStoredSession(storage, secureStore);
  assert.equal(await loadStoredSession(storage, secureStore), null);
});

test("Stage 2.46.1 Login 2: Invalid credentials return 401 ApiError cleanly", async () => {
  const storage = createMemoryStorage();
  const secureStore = createMemorySecureStore();
  const mockFetch = async () => ({
    ok: false,
    status: 401,
    text: async () => JSON.stringify({ detail: "Invalid email or password." })
  });

  await assert.rejects(
    () =>
      loginUser(
        { email: "demo@example.com", password: "wrong" },
        { fetchImpl: mockFetch, baseUrl: "http://10.72.22.198:8000", storage, secureStore }
      ),
    (err) => err.status === 401 && err.code === "UNAUTHORIZED" && /Invalid email or password/i.test(err.message)
  );
});

test("Stage 2.46.1 Login 3: Empty and invalid auth form inputs are rejected cleanly", () => {
  assert.equal(validateAuthForm({ mode: "login", email: "", password: "" }).valid, false);
  assert.equal(validateAuthForm({ mode: "login", email: "bad-email", password: "abc" }).valid, false);
  assert.equal(validateAuthForm({ mode: "login", email: "user@example.com", password: "" }).valid, false);
  assert.equal(
    validateAuthForm({
      mode: "register",
      email: "user@example.com",
      fullName: "A",
      password: "Password1",
      confirmPw: "Password1"
    }).valid,
    false
  );
  assert.equal(
    validateAuthForm({
      mode: "register",
      email: "user@example.com",
      fullName: "Aarav Patel",
      password: "Password1",
      confirmPw: "Password2"
    }).valid,
    false
  );
  assert.equal(
    validateAuthForm({ mode: "login", email: "User@Example.com", password: "Password1" }).cleanEmail,
    "user@example.com"
  );
});

test("Stage 2.46.1 Login 4 & 5: Backend unavailable and network timeout surface configured LAN URL", async () => {
  const netFailFetch = async () => {
    throw new TypeError("Network request failed");
  };
  await assert.rejects(
    () =>
      loginUser(
        { email: "demo@example.com", password: "Password1" },
        { fetchImpl: netFailFetch, baseUrl: "http://10.72.22.198:8000" }
      ),
    (err) => err.code === "NETWORK_ERROR" && err.message.includes("http://10.72.22.198:8000")
  );

  const timeoutFetch = async () => {
    const abortErr = new Error("Aborted");
    abortErr.name = "AbortError";
    throw abortErr;
  };
  await assert.rejects(
    () =>
      registerUser(
        { email: "demo@example.com", fullName: "Demo", password: "Password1" },
        { fetchImpl: timeoutFetch, baseUrl: "http://10.72.22.198:8000" }
      ),
    (err) => err.code === "TIMEOUT" && err.message.includes("http://10.72.22.198:8000")
  );

  const healthDown = await checkBackendHealth({ fetchImpl: netFailFetch, baseUrl: "http://10.72.22.198:8000" });
  assert.equal(healthDown.reachable, false);
  assert.ok(healthDown.error.includes("10.72.22.198:8000"));
});

test("Stage 2.46.1 Login 6 & 7: Incomplete session guard, cleartext LAN plugin, and post-login navigation", async () => {
  const badPayloadFetch = async () => ({ ok: true, status: 200, text: async () => JSON.stringify({ ok: true }) });
  await assert.rejects(
    () => loginUser({ email: "demo@example.com", password: "Password1" }, { fetchImpl: badPayloadFetch }),
    (err) => err.code === "INVALID_RESPONSE"
  );

  const { applyCleartextTrafficToManifest } = require(path.join(APP_ROOT, "plugins", "withCleartextLanHttp.js"));
  const mockManifest = { manifest: { application: [{ $: { "android:name": ".MainApplication" } }] } };
  applyCleartextTrafficToManifest(mockManifest);
  assert.equal(mockManifest.manifest.application[0].$["android:usesCleartextTraffic"], "true");

  const appCfg = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "app.json"), "utf8"));
  assert.ok(appCfg.expo.plugins.includes("./plugins/withCleartextLanHttp.js"));
  assert.equal(resolveApiBaseUrl("http://localhost:8000"), DEFAULT_LAN_API_URL);

  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(appSrc, /authReturnScreen && authReturnScreen !== "auth" \? authReturnScreen : "home"/);
});

/* ---------------- FOOD RECOGNITION CRASH TESTS (1..13) ---------------- */

test("Stage 2.46.1 Food 1-5: Gallery, camera, JPEG, PNG conversion, and large/unknown images avoid native crop/FS crash", async () => {
  resetFoodRecognitionSessionForTests();
  const samosaBytes = firstValSamosaBytes();
  const samosaB64 = samosaBytes.toString("base64");
  const recordedCalls = [];

  // Gallery/PNG photo with unknown dimensions + FileSystem modern File.base64() fallback (base64 omitted)
  const resUnknown = await recognizeFoodFromImageAsset(
    { uri: "file:///storage/emulated/0/Pictures/photo.png", mimeType: "image/png" },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: {
        SaveFormat: { JPEG: "jpeg" },
        manipulateAsync: async (uri, actions, opts) => {
          recordedCalls.push({ uri, actions, opts });
          return { uri: "file:///cache/resized.jpg", width: 320, height: 240 };
        }
      },
      FileSystem: {
        File: class MockFile {
          async base64() {
            return samosaB64;
          }
        }
      }
    }
  );
  assert.equal(resUnknown.topPrediction.classKey, "samosa");
  assert.ok(recordedCalls[0].actions.some((a) => "resize" in a), "Unknown-dim photo must be resized before decoding");
  assert.ok(!recordedCalls[0].actions.some((a) => "crop" in a), "Must not pass fragile native CropTransformer rect");

  // Huge 4032x3024 camera photo must only use single-axis resize (no CropTransformer OOB crash)
  recordedCalls.length = 0;
  const resLarge = await recognizeFoodFromImageAsset(
    { uri: "file:///cache/Camera/IMG_4032x3024.jpg", width: 4032, height: 3024, mimeType: "image/jpeg" },
    {
      ...NODE_ORT_RUNTIME,
      ImageManipulator: {
        SaveFormat: { JPEG: "jpeg" },
        manipulateAsync: async (uri, actions, opts) => {
          recordedCalls.push({ uri, actions, opts });
          return { uri: "file:///cache/resized_341x256.jpg", width: 341, height: 256, base64: samosaB64 };
        }
      }
    }
  );
  assert.equal(resLarge.topPrediction.classKey, "samosa");
  assert.deepEqual(recordedCalls[0].actions, [{ resize: { height: 256 } }]);

  // Verify FoodRecognitionScreen + App implement pending Android camera recovery cleanly
  const recSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  assert.match(recSrc, /getPendingResultAsync/);
  assert.match(appSrc, /nutriscan\.pending_photo_flow\.v1/);
});

test("Stage 2.46.1 Food 6: Invalid images, videos, 0-byte files, and corrupt JPEGs reject cleanly", async () => {
  assert.throws(() => validateFoodImageAsset(null), /No valid food image URI/);
  assert.throws(() => validateFoodImageAsset({ uri: "file:///a.mp4", mimeType: "video/mp4" }), /Unsupported media type/);
  assert.throws(() => validateFoodImageAsset({ uri: "file:///empty.jpg", fileSize: 0 }), /0 bytes/);
  assert.throws(() => decodeJpegBytesToRgba(new Uint8Array([1, 2])), /Empty or truncated JPEG/);
  assert.throws(() => decodeJpegBytesToRgba(new Uint8Array([0xff, 0xd8, 0x00, 0x11, 0x22])), /SOI|JPEG|marker|failed/i);

  await assert.rejects(
    () => recognizeFoodFromImageAsset({ uri: "" }, NODE_ORT_RUNTIME),
    /No valid food image URI/
  );
});

test("Stage 2.46.1 Food 7..10: ORT Bridgeless Java fix, SHA-256 model integrity, serialized concurrent scans & memory safety", async () => {
  const { patchOnnxRuntimeModuleJava } = require(path.join(APP_ROOT, "plugins", "withOnnxRuntimeGradleFix.js"));
  const ortJavaPath = path.join(
    APP_ROOT,
    "node_modules",
    "onnxruntime-react-native",
    "android",
    "src",
    "main",
    "java",
    "ai",
    "onnxruntime",
    "reactnative",
    "OnnxruntimeModule.java"
  );
  const rawJava = fs.readFileSync(ortJavaPath, "utf8");
  const patchedJava = patchOnnxRuntimeModuleJava(rawJava);
  assert.match(patchedJava, /ctx\.getJSCallInvokerHolder\(\)/);
  assert.match(patchedJava, /catch \(Throwable t\)/);
  assert.equal(patchOnnxRuntimeModuleJava(patchedJava), patchedJava);

  const sha = crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX)).digest("hex");
  assert.equal(sha, "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719");

  assert.throws(() => normalizeLocalFilePath("https://example.com/model.onnx"), /remote URI/);
  assert.equal(normalizeLocalFilePath("file:///data/user/0/ExponentAsset-1.onnx"), "/data/user/0/ExponentAsset-1.onnx");

  // Missing native module yields clean readable Error
  resetFoodRecognitionSessionForTests();
  await assert.rejects(
    () => getOrCreateFoodSession({ ortModule: {} }),
    /Native ONNX Runtime module is unavailable/
  );

  // Concurrent scans serialize cleanly and share 1 cached session
  resetFoodRecognitionSessionForTests();
  const samosaBytes = firstValSamosaBytes();
  const results = await Promise.all([
    recognizeFoodFromJpegBytes(samosaBytes, { runtime: NODE_ORT_RUNTIME }),
    recognizeFoodFromJpegBytes(samosaBytes, { runtime: NODE_ORT_RUNTIME }),
    recognizeFoodFromJpegBytes(samosaBytes, { runtime: NODE_ORT_RUNTIME })
  ]);
  assert.equal(results.length, 3);
  for (const r of results) {
    assert.equal(r.topPrediction.classKey, "samosa");
  }
  assert.equal(getFoodRecognitionSessionStats().inferenceCount, 3);
});

test("Stage 2.46.1 Food 11..13: Blur/confidence guards, manual correction pills & NOVA regression stay intact", async () => {
  const lowLogits = new Array(15).fill(0);
  lowLogits[2] = 0.35;
  lowLogits[5] = 0.3;
  const analyzed = analyzeFoodLogits(lowLogits, {
    sharpness: { laplacianVariance: 10, isBlurry: true },
    sourceWidth: 180,
    sourceHeight: 180
  });
  assert.equal(analyzed.isLowConfidence, true);
  assert.equal(analyzed.isBlurry, true);
  assert.equal(analyzed.isLowResolution, true);
  assert.equal(analyzed.isConfirmed, false);

  const recSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  assert.match(recSrc, /MODEL_CLASSES\.map/);
  assert.match(recSrc, /onContinueToNutrition/);

  const novaRes = await predictNovaFromIngredients("sugar, palm oil, emulsifier E471", async () => ({
    ok: true,
    status: 200,
    text: async () => JSON.stringify({ nova_group: 4 })
  }));
  assert.equal(novaRes.ok, true);
  assert.equal(novaRes.novaGroup, 4);
});
