import fs from "node:fs";
import path from "node:path";
import * as ortNode from "onnxruntime-node";
import { MODEL_CLASSES } from "../src/utils/foodImagePreprocess.js";
import {
  recognizeFoodFromJpegBytes,
  resetFoodRecognitionSessionForTests
} from "../src/services/foodRecognitionService.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const ONNX_PATH = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);
const VAL_MANIFEST = "J:\\Nutriscan\\ai_model\\dataset\\stage2_40_training_preparation\\stage2_40_val_manifest.csv";
const OUT_JSON = "J:\\Nutriscan\\ai_model\\models\\food_recognition_v2_mobilenetv3\\reports\\stage2_45_js_bench.json";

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

const lines = fs.readFileSync(VAL_MANIFEST, "utf8").trim().split(/\r?\n/);
const hdr = parseCsvLine(lines[0]);
const ci = hdr.indexOf("food_label");
const pi = hdr.indexOf("local_image_path");
const wi = hdr.indexOf("image_width");
const hi = hdr.indexOf("image_height");
const samples = new Map();
for (let i = 1; i < lines.length; i += 1) {
  const r = parseCsvLine(lines[i]);
  if (!samples.has(r[ci]) && /\.jpe?g$/i.test(r[pi])) {
    samples.set(r[ci], { path: r[pi], w: Number(r[wi]), h: Number(r[hi]) });
  }
}

const rt = {
  ortModule: ortNode,
  resolveModelPath: async () => ONNX_PATH,
  sessionOptions: { executionProviders: ["cpu"] }
};

resetFoodRecognitionSessionForTests();
const rssStart = Math.round((process.memoryUsage().rss / (1024 * 1024)) * 10) / 10;

const rows15 = [];
let firstInf = 0;
let loadMs = 0;
const subInf = [];
const prepList = [];

for (let i = 0; i < MODEL_CLASSES.length; i += 1) {
  const cls = MODEL_CLASSES[i];
  const s = samples.get(cls.key);
  const bytes = fs.readFileSync(s.path);
  const r = await recognizeFoodFromJpegBytes(bytes, {
    sourceWidth: s.w,
    sourceHeight: s.h,
    runtime: rt
  });
  if (i === 0) {
    loadMs = r.timings.modelLoadTimeMs;
    firstInf = r.timings.inferenceTimeMs;
  } else {
    subInf.push(r.timings.inferenceTimeMs);
  }
  prepList.push(r.timings.preprocessTimeMs);
  rows15.push({
    classKey: cls.key,
    path: s.path,
    dims: `${s.w}x${s.h}`,
    jsPred: r.topPrediction.classKey,
    jsConf: r.topPrediction.confidencePct,
    confirmed: r.isConfirmed,
    blurry: r.isBlurry,
    prepMs: r.timings.preprocessTimeMs,
    inferMs: r.timings.inferenceTimeMs
  });
}

const rssAfter15 = Math.round((process.memoryUsage().rss / (1024 * 1024)) * 10) / 10;
const repBytes = fs.readFileSync(samples.get("biryani").path);
const repInf = [];
for (let k = 0; k < 20; k += 1) {
  const r = await recognizeFoodFromJpegBytes(repBytes, { runtime: rt });
  repInf.push(r.timings.inferenceTimeMs);
}
const rssEnd = Math.round((process.memoryUsage().rss / (1024 * 1024)) * 10) / 10;

const payload = {
  rssStartMb: rssStart,
  rssAfter15Mb: rssAfter15,
  rssEndMb: rssEnd,
  modelLoadMs: loadMs,
  firstInferMs: firstInf,
  subsequentAvgInferMs: Math.round((subInf.reduce((a, b) => a + b, 0) / subInf.length) * 100) / 100,
  repeated20AvgInferMs: Math.round((repInf.reduce((a, b) => a + b, 0) / repInf.length) * 100) / 100,
  avgPreprocessMs: Math.round((prepList.reduce((a, b) => a + b, 0) / prepList.length) * 100) / 100,
  correct15: rows15.filter((r) => r.jsPred === r.classKey).length,
  rows15
};
fs.writeFileSync(OUT_JSON, JSON.stringify(payload, null, 2), "utf8");
console.log(
  `BENCH_OK loadMs=${loadMs} firstInfMs=${firstInf} subAvgMs=${payload.subsequentAvgInferMs} rep20AvgMs=${payload.repeated20AvgInferMs} prepAvgMs=${payload.avgPreprocessMs} rss=${rssStart}->${rssAfter15}->${rssEnd}MB correct=${payload.correct15}/15`
);
