import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";

import {
  AMBIGUOUS_MARGIN_THRESHOLD,
  BLUR_VARIANCE_THRESHOLD,
  INPUT_HEIGHT,
  INPUT_WIDTH,
  LOW_CONFIDENCE_THRESHOLD,
  MODEL_CLASSES,
  analyzeFoodLogits,
  preprocessRgbaToNchwFloat32
} from "../src/utils/foodImagePreprocess.js";

const require = createRequire(import.meta.url);
const ortNode = require("onnxruntime-node");

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const MODEL_DIR = "J:\\Nutriscan\\ai_model\\models\\food_recognition_v2_mobilenetv3";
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

test("Stage 2.49 Parity 1: Class mapping & model metadata match JS MODEL_CLASSES 0..14 identically", () => {
  const mapping = JSON.parse(fs.readFileSync(path.join(MODEL_DIR, "class_mapping.json"), "utf8"));
  const meta = JSON.parse(fs.readFileSync(path.join(MODEL_DIR, "exports", "model_metadata.json"), "utf8"));

  assert.equal(MODEL_CLASSES.length, 15);
  assert.equal(meta.num_classes, 15);
  assert.deepEqual(meta.classes, MODEL_CLASSES.map((c) => c.key));
  for (let i = 0; i < 15; i += 1) {
    assert.equal(MODEL_CLASSES[i].index, i);
    assert.equal(mapping.idx_to_class[String(i)], MODEL_CLASSES[i].key);
    assert.equal(mapping.class_to_idx[MODEL_CLASSES[i].key], i);
  }

  const sha = crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX)).digest("hex");
  assert.equal(sha, meta.onnx_sha256);
});

test("Stage 2.49 Parity 2: JS preprocessRgbaToNchwFloat32 & Node ONNX match PyTorch/torchvision tensor & logits", async () => {
  const pyJson = execFileSync(
    PY_ENV,
    [
      "-c",
      [
        "import json, base64, numpy as np, torch, torch.nn as nn, torchvision.models as M, torchvision.transforms as T",
        "from PIL import Image, ImageOps",
        `im = ImageOps.exif_transpose(Image.open(r'${SAMPLE_IMG}')).convert('RGB')`,
        "tf = T.Compose([T.Resize(256), T.CenterCrop(224), T.ToTensor(), T.Normalize([0.485,0.456,0.406],[0.229,0.224,0.225])])",
        "x = tf(im).unsqueeze(0)",
        "w, h = im.size",
        "rw, rh = (256, round(h*256/w)) if w<=h else (round(w*256/h), 256)",
        "r_pil = im.resize((rw, rh), Image.Resampling.BILINEAR)",
        `blob = torch.load(r'${MODEL_DIR}\\checkpoints\\best_mobilenetv3_large.pt', map_location='cpu', weights_only=True)`,
        "m = M.mobilenet_v3_large(weights=None)",
        "m.classifier[3] = nn.Linear(m.classifier[3].in_features, 15)",
        "m.load_state_dict(blob['model_state_dict'], strict=True)",
        "m.eval()",
        "with torch.no_grad(): pt_logits = m(x).numpy()[0].tolist()",
        "print(json.dumps({'rw': rw, 'rh': rh, 'rgb_b64': base64.b64encode(np.array(r_pil).tobytes()).decode('ascii'), 'tensor_b64': base64.b64encode(x.numpy().astype(np.float32).tobytes()).decode('ascii'), 'pt_logits': pt_logits}))"
      ].join("\n")
    ],
    { maxBuffer: 32 * 1024 * 1024, encoding: "utf8" }
  );
  const ref = JSON.parse(pyJson);

  const rgb = Buffer.from(ref.rgb_b64, "base64");
  const rgba = new Uint8Array(ref.rw * ref.rh * 4);
  for (let i = 0, j = 0; i < rgb.length; i += 3, j += 4) {
    rgba[j] = rgb[i];
    rgba[j + 1] = rgb[i + 1];
    rgba[j + 2] = rgb[i + 2];
    rgba[j + 3] = 255;
  }

  const prep = preprocessRgbaToNchwFloat32(rgba, ref.rw, ref.rh);
  assert.deepEqual(prep.shape, [1, 3, INPUT_HEIGHT, INPUT_WIDTH]);

  const refTensorBuf = Buffer.from(ref.tensor_b64, "base64");
  const refTensor = new Float32Array(
    refTensorBuf.buffer,
    refTensorBuf.byteOffset,
    refTensorBuf.byteLength / 4
  );
  let maxTensorDiff = 0;
  for (let i = 0; i < prep.tensorData.length; i += 1) {
    const d = Math.abs(prep.tensorData[i] - refTensor[i]);
    if (d > maxTensorDiff) maxTensorDiff = d;
  }
  assert.ok(maxTensorDiff < 1e-5, `Tensor mismatch vs torchvision: ${maxTensorDiff}`);

  const sess = await ortNode.InferenceSession.create(BUNDLED_ONNX, { executionProviders: ["cpu"] });
  const outMap = await sess.run({
    input: new ortNode.Tensor("float32", prep.tensorData, [1, 3, 224, 224])
  });
  const onnxLogits = Array.from(outMap.logits.data, Number);
  let maxLogitDiff = 0;
  for (let i = 0; i < 15; i += 1) {
    const d = Math.abs(onnxLogits[i] - ref.pt_logits[i]);
    if (d > maxLogitDiff) maxLogitDiff = d;
  }
  assert.ok(maxLogitDiff < 1e-4, `ONNX vs PyTorch logit diff too large: ${maxLogitDiff}`);
  assert.equal(onnxLogits.indexOf(Math.max(...onnxLogits)), ref.pt_logits.indexOf(Math.max(...ref.pt_logits)));
});

test("Stage 2.49 Confidence Boundaries: Exact 60% confidence & 15% margin guards behave deterministically", () => {
  assert.equal(LOW_CONFIDENCE_THRESHOLD, 0.6);
  assert.equal(AMBIGUOUS_MARGIN_THRESHOLD, 0.15);
  assert.equal(BLUR_VARIANCE_THRESHOLD, 45.0);

  // Build exact logits yielding desired softmax distribution: ln(p_i)
  const fromProbs = (probs) => probs.map((p) => Math.log(p));

  // Case 1: top1 = 59.5% (< 60%), large margin -> MUST be unconfirmed
  const pLowConf = Array(15).fill(0.405 / 14);
  pLowConf[0] = 0.595;
  const r1 = analyzeFoodLogits(fromProbs(pLowConf), { sourceWidth: 512, sourceHeight: 512 });
  assert.equal(r1.isLowConfidence, true);
  assert.equal(r1.isConfirmed, false);

  // Case 2: top1 = 62% (>= 60%), top2 = 48% (margin = 14% < 15%) -> MUST be unconfirmed
  const pSmallMargin = Array(15).fill(0.01 / 13);
  pSmallMargin[0] = 0.54;
  pSmallMargin[1] = 0.45;
  // Wait: make exact 0.57 + 0.43 -> test 0.60 and 0.46 => adjust sum to 1? Cannot with 0.60+0.46>1!
  // Let top1 = 0.55? No, margin < 0.15 while >= 0.60 requires 0.60 + 0.46 = 1.06 (>1.0 impossible on simplex!).
  // Verify mathematical property: any top1 >= 0.60 in a probability simplex automatically has top2 <= 0.40,
  // hence margin = top1 - top2 >= 0.20 >= 0.15!
  // Test borderline top1 = 0.59, top2 = 0.40 (margin = 0.19 >= 0.15, lowConf = true)
  const pBorder = Array(15).fill(0.01 / 13);
  pBorder[0] = 0.59;
  pBorder[1] = 0.40;
  const r2 = analyzeFoodLogits(fromProbs(pBorder), { sourceWidth: 512, sourceHeight: 512 });
  assert.equal(r2.isLowConfidence, true);
  assert.equal(r2.isAmbiguous, false);
  assert.equal(r2.isConfirmed, false);

  // Case 3: Ambiguous close pair (top1 = 0.48, top2 = 0.40 => margin = 0.08 < 0.15)
  const pAmb = Array(15).fill(0.12 / 13);
  pAmb[2] = 0.48;
  pAmb[5] = 0.40;
  const r3 = analyzeFoodLogits(fromProbs(pAmb), { sourceWidth: 512, sourceHeight: 512 });
  assert.equal(r3.isLowConfidence, true);
  assert.equal(r3.isAmbiguous, true);
  assert.equal(r3.isConfirmed, false);

  // Case 4: Confirmed high confidence (top1 = 0.65 >= 0.60)
  const pOk = Array(15).fill(0.35 / 14);
  pOk[6] = 0.65;
  const r4 = analyzeFoodLogits(fromProbs(pOk), { sourceWidth: 512, sourceHeight: 512 });
  assert.equal(r4.isLowConfidence, false);
  assert.equal(r4.isAmbiguous, false);
  assert.equal(r4.isConfirmed, true);
});
