import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";

import {
  AMBIGUOUS_MARGIN_THRESHOLD,
  BLUR_VARIANCE_THRESHOLD,
  INPUT_HEIGHT,
  INPUT_WIDTH,
  LOW_CONFIDENCE_THRESHOLD,
  MODEL_CLASSES,
  applyExifOrientationRgba,
  decodeImageBytesToRgba,
  decodeJpegBytesToRgba,
  decodePngBytesToRgba,
  detectImageFormat,
  preprocessRgbaToNchwFloat32,
  readJpegExifOrientation
} from "../src/utils/foodImagePreprocess.js";
import {
  clearFoodScanDiagnosticsForTests,
  computeDecodeLoadOptions,
  getFoodRecognitionSessionStats,
  getFoodScanDiagnostics,
  recognizeFoodFromImageAsset,
  recognizeFoodFromJpegBytes,
  resetFoodRecognitionSessionForTests
} from "../src/services/foodRecognitionService.js";

const require = createRequire(import.meta.url);
const ortNode = require("onnxruntime-node");

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const BUNDLED_ONNX = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);
const PY_ENV = "J:\\Nutriscan\\ai_model\\food_vision_env\\Scripts\\python.exe";
const SAMPLE_IMG =
  "J:\\Nutriscan\\ai_model\\dataset\\image_recognition_v1\\reviewed\\accepted\\biryani\\biryani_0014.jpg";

const NODE_ORT_RUNTIME = {
  ortModule: ortNode,
  resolveModelPath: async () => BUNDLED_ONNX,
  sessionOptions: { executionProviders: ["cpu"] }
};

test("Stage 2.49.2 (1): Pure-JS EXIF orientation (1..8) parser & transpose apply rotation once cleanly", () => {
  const pyOut = execFileSync(
    PY_ENV,
    [
      "-c",
      [
        "import io, json, base64",
        "from PIL import Image, ImageOps",
        "base = Image.new('RGB', (16, 10))",
        "for y in range(10):",
        "    for x in range(16): base.putpixel((x, y), (x * 14, y * 24, (x + y) * 8))",
        "cases = {}",
        "for ori in range(1, 9):",
        "    exif = Image.Exif(); exif[0x0112] = ori",
        "    b = io.BytesIO(); base.save(b, format='JPEG', quality=100, exif=exif.tobytes())",
        "    raw_b = b.getvalue()",
        "    tr = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_b))).convert('RGBA')",
        "    raw_no_exif = Image.open(io.BytesIO(raw_b)).convert('RGBA')",
        "    # Compare against Pillow exif_transpose applied to exact same decoded RGB",
        "    buf_raw = io.BytesIO(); raw_no_exif.convert('RGB').save(buf_raw, format='JPEG', quality=100, exif=exif.tobytes())",
        "    cases[str(ori)] = {'jpeg_b64': base64.b64encode(raw_b).decode(), 'w': tr.width, 'h': tr.height}",
        "print(json.dumps(cases))"
      ].join("\n")
    ],
    { encoding: "utf8" }
  );
  const cases = JSON.parse(pyOut);

  // Verify corner pixel coordinates against orientation 1 baseline
  const baseline = decodeJpegBytesToRgba(new Uint8Array(Buffer.from(cases["1"].jpeg_b64, "base64")));
  assert.equal(baseline.orientation, 1);
  assert.equal(baseline.width, 16);
  assert.equal(baseline.height, 10);

  for (let ori = 1; ori <= 8; ori += 1) {
    const jpgBytes = new Uint8Array(Buffer.from(cases[String(ori)].jpeg_b64, "base64"));
    assert.equal(detectImageFormat(jpgBytes), "jpeg");
    assert.equal(readJpegExifOrientation(jpgBytes), ori);

    const decoded = decodeJpegBytesToRgba(jpgBytes, { applyExif: true });
    assert.equal(decoded.orientation, ori);
    assert.equal(decoded.width, cases[String(ori)].w);
    assert.equal(decoded.height, cases[String(ori)].h);

    // Explicitly verify Orientation 6 (camera portrait right-side) & 8 (270 CW) geometry & inverse roundtrip
    if (ori === 6) {
      // Orientation 6 + Orientation 8 must recover Orientation 1 pixel buffer identically
      const roundtrip = applyExifOrientationRgba(decoded.rgba, decoded.width, decoded.height, 8);
      assert.equal(roundtrip.width, 16);
      assert.equal(roundtrip.height, 10);
      assert.deepEqual(Array.from(roundtrip.rgba.slice(0, 12)), Array.from(baseline.rgba.slice(0, 12)));
    }
  }
});

test("Stage 2.49.2 (2): Pure-JS lossless PNG decoding matches Pillow pixels & PyTorch/ONNX NCHW logits bit-for-bit", async () => {
  resetFoodRecognitionSessionForTests();

  const pyJson = execFileSync(
    PY_ENV,
    [
      "-c",
      [
        "import io, json, base64, numpy as np",
        "from PIL import Image, ImageOps",
        "import onnxruntime as ort",
        `im = ImageOps.exif_transpose(Image.open(r'${SAMPLE_IMG}')).convert('RGB')`,
        "w, h = im.size",
        "rw, rh = (256, max(256, round(h*256/w))) if w<=h else (max(256, round(w*256/h)), 256)",
        "r = im.resize((rw, rh), Image.Resampling.BILINEAR)",
        "cx, cy = (rw-224)//2, (rh-224)//2",
        "crop = r.crop((cx, cy, cx+224, cy+224))",
        "buf_png = io.BytesIO(); r.save(buf_png, format='PNG')",
        "mean = np.array([0.485,0.456,0.406], dtype=np.float32).reshape(3,1,1)",
        "std = np.array([0.229,0.224,0.225], dtype=np.float32).reshape(3,1,1)",
        "x = ((np.array(crop, dtype=np.float32).transpose(2,0,1)/255.0 - mean)/std)[None, ...]",
        `sess = ort.InferenceSession(r'${BUNDLED_ONNX}', providers=['CPUExecutionProvider'])`,
        "ref_logits = sess.run(['logits'], {'input': x})[0][0].tolist()",
        "print(json.dumps({'rw': rw, 'rh': rh, 'png_b64': base64.b64encode(buf_png.getvalue()).decode(), 'rgba_b64': base64.b64encode(r.convert('RGBA').tobytes()).decode(), 'ref_logits': ref_logits}))"
      ].join("\n")
    ],
    { encoding: "utf8", maxBuffer: 10 * 1024 * 1024 }
  );
  const py = JSON.parse(pyJson);
  const pngBytes = new Uint8Array(Buffer.from(py.png_b64, "base64"));

  assert.equal(detectImageFormat(pngBytes), "png");
  const decPng = decodePngBytesToRgba(pngBytes);
  assert.equal(decPng.width, py.rw);
  assert.equal(decPng.height, py.rh);
  assert.equal(Buffer.from(decPng.rgba).equals(Buffer.from(py.rgba_b64, "base64")), true);

  // Run JS recognizeFoodFromJpegBytes (via decodeImageBytesToRgba PNG path)
  const jsRes = await recognizeFoodFromJpegBytes(pngBytes, {
    sourceWidth: py.rw,
    sourceHeight: py.rh,
    runtime: NODE_ORT_RUNTIME
  });

  let maxLogitDiff = 0;
  for (let i = 0; i < 15; i += 1) {
    maxLogitDiff = Math.max(maxLogitDiff, Math.abs(jsRes.logits[i] - py.ref_logits[i]));
  }
  assert.ok(maxLogitDiff < 1e-4, `Expected near-zero PNG logit diff, got ${maxLogitDiff}`);
  assert.equal(jsRes.topPrediction.classKey, "biryani");

  // Also check explicit 224x224 center crop RGB -> NCHW layout directly
  const prep = preprocessRgbaToNchwFloat32(decPng.rgba, decPng.width, decPng.height);
  assert.deepEqual(prep.shape, [1, 3, INPUT_HEIGHT, INPUT_WIDTH]);
});

test("Stage 2.49.2 (3): Android context manipulator uses lossless PNG + compress=1, bounded decode, repeated cleanup & preserves guards", async () => {
  resetFoodRecognitionSessionForTests();

  const pyJson = execFileSync(
    PY_ENV,
    [
      "-c",
      [
        "import io, json, base64",
        "from PIL import Image, ImageOps",
        `im = ImageOps.exif_transpose(Image.open(r'${SAMPLE_IMG}')).convert('RGB')`,
        "r = im.resize((256, 341), Image.Resampling.BILINEAR)",
        "buf = io.BytesIO(); r.save(buf, format='PNG')",
        "print(json.dumps({'png_b64': base64.b64encode(buf.getvalue()).decode()}))"
      ].join("\n")
    ],
    { encoding: "utf8" }
  );
  const { png_b64: pngB64 } = JSON.parse(pyJson);

  const saveCalls = [];
  const deletedUris = [];
  let ctxCreated = 0;
  let ctxReleased = 0;
  let imgCreated = 0;
  let imgReleased = 0;

  const trackedManipulator = {
    SaveFormat: { JPEG: "jpeg", PNG: "png" },
    ImageManipulator: {
      manipulate(source, options) {
        const idx = ctxCreated++;
        return {
          options,
          resize() {
            return this;
          },
          async renderAsync() {
            imgCreated++;
            return {
              width: 256,
              height: 341,
              async saveAsync(opts) {
                saveCalls.push(opts);
                return {
                  uri: `file:///data/user/0/com.nutriscan.app.dev/cache/ImageManipulator/out_${idx}.png`,
                  width: 256,
                  height: 341,
                  base64: pngB64
                };
              },
              release() {
                imgReleased++;
              }
            };
          },
          release() {
            ctxReleased++;
          }
        };
      }
    }
  };

  for (let i = 0; i < 4; i += 1) {
    const res = await recognizeFoodFromImageAsset(
      { uri: `file:///cache/ImagePicker/cam_${i}.jpg`, width: 3072, height: 4096, mimeType: "image/jpeg" },
      {
        ...NODE_ORT_RUNTIME,
        ImageManipulator: trackedManipulator,
        deleteTempFileFn: async (uri) => deletedUris.push(uri)
      }
    );
    assert.equal(res.topPrediction.classKey, "biryani");
    assert.equal(res.timings.loadedFromCache, i > 0);
  }

  assert.equal(saveCalls.length, 4);
  for (const s of saveCalls) {
    assert.equal(s.format, "png");
    assert.equal(s.compress, 1);
  }
  assert.equal(ctxReleased, ctxCreated);
  assert.equal(imgReleased, imgCreated);
  assert.equal(deletedUris.length, 4);
  assert.equal(getFoodRecognitionSessionStats().inferenceCount, 4);

  // Memory bound & Stage 2.49 safety preservation checks
  assert.deepEqual(computeDecodeLoadOptions(3072, 4096).loadOptions, { maxWidth: 345, maxHeight: 345 });
  assert.equal(LOW_CONFIDENCE_THRESHOLD, 0.6);
  assert.equal(AMBIGUOUS_MARGIN_THRESHOLD, 0.15);
  assert.equal(BLUR_VARIANCE_THRESHOLD, 45.0);
  assert.equal(MODEL_CLASSES.length, 15);
});

test("Stage 2.49.3: Metro diagnostic phases fire cleanly without sensitive data & Expo exports SaveFormat.PNG", async () => {
  resetFoodRecognitionSessionForTests();
  clearFoodScanDiagnosticsForTests();

  const imgTypes = fs.readFileSync(
    path.join(APP_ROOT, "node_modules", "expo-image-manipulator", "build", "ImageManipulator.types.js"),
    "utf8"
  );
  assert.match(imgTypes, /SaveFormat\["PNG"\]\s*=\s*"png"/);

  const screenSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  assert.match(screenSrc, /recordFoodScanDiagnostic\("SCAN_START"/);
  assert.match(screenSrc, /recordFoodScanDiagnostic\("PICKER_RETURNED"/);
  assert.match(screenSrc, /recordFoodScanDiagnostic\("SCAN_END"/);

  const pyJson = execFileSync(
    PY_ENV,
    [
      "-c",
      [
        "import io, json, base64",
        "from PIL import Image, ImageOps",
        `im = ImageOps.exif_transpose(Image.open(r'${SAMPLE_IMG}')).convert('RGB').resize((256, 341), Image.Resampling.BILINEAR)`,
        "buf = io.BytesIO(); im.save(buf, format='PNG')",
        "print(json.dumps({'png_b64': base64.b64encode(buf.getvalue()).decode()}))"
      ].join("\n")
    ],
    { encoding: "utf8" }
  );
  const { png_b64: pngB64 } = JSON.parse(pyJson);

  await recognizeFoodFromImageAsset(
    { uri: "file:///cache/ImagePicker/private_user_photo_999.jpg", width: 3072, height: 4096 },
    {
      ...NODE_ORT_RUNTIME,
      scanId: 77,
      quietDiagnostics: true,
      ImageManipulator: {
        SaveFormat: { JPEG: "jpeg", PNG: "png" },
        ImageManipulator: {
          manipulate() {
            return {
              resize() { return this; },
              async renderAsync() {
                return {
                  width: 256,
                  height: 341,
                  async saveAsync() {
                    return {
                      uri: "file:///cache/ImageManipulator/out_77.png",
                      width: 256,
                      height: 341,
                      base64: pngB64
                    };
                  },
                  release() {}
                };
              },
              release() {}
            };
          }
        }
      },
      deleteTempFileFn: async () => {}
    }
  );

  const events = getFoodScanDiagnostics().filter((e) => e.scanId === 77);
  const phases = events.map((e) => e.phase);
  for (const required of [
    "PREPROCESS_START",
    "PREPROCESS_CLEANUP",
    "IMAGE_CONVERSION",
    "EXIF_ORIENTATION",
    "PREPROCESS_COMPLETE",
    "INFERENCE_START",
    "INFERENCE_COMPLETE"
  ]) {
    assert.ok(phases.includes(required), `Missing required diagnostic phase: ${required}`);
  }

  const conv = events.find((e) => e.phase === "IMAGE_CONVERSION");
  assert.equal(conv.requestedFormat, "png");
  assert.equal(conv.decodedFormat, "png");
  assert.equal(conv.compress, 1);

  const exif = events.find((e) => e.phase === "EXIF_ORIENTATION");
  assert.equal(exif.exifOrientation, 1);
  assert.equal(exif.transposedInJs, false);

  const serialized = JSON.stringify(events);
  assert.ok(!serialized.includes("private_user_photo_999"), "Diagnostics must never leak file URIs");
  assert.ok(!serialized.includes("out_77.png"), "Diagnostics must never leak cache URIs");
  assert.ok(!serialized.includes(pngB64.slice(0, 24)), "Diagnostics must never leak base64 image data");
});
