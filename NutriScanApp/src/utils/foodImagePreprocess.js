import jpeg from "jpeg-js";
import {
  applyExifOrientationRgba,
  decodePngBytesToRgba,
  detectImageFormat,
  readJpegExifOrientation
} from "./pngAndExifDecoder.js";

export const INPUT_WIDTH = 224;
export const INPUT_HEIGHT = 224;
export const RESIZE_SHORT_EDGE = 256;
export const IMAGENET_MEAN = [0.485, 0.456, 0.406];
export const IMAGENET_STD = [0.229, 0.224, 0.225];

export const LOW_CONFIDENCE_THRESHOLD = 0.6;
export const AMBIGUOUS_MARGIN_THRESHOLD = 0.15;
export const BLUR_VARIANCE_THRESHOLD = 45.0;

/**
 * Exact 15-class index mapping preserved from Stage 2.42 class_mapping.json
 * and Stage 2.44 model_metadata.json (indices 0..14).
 */
export const MODEL_CLASSES = [
  { index: 0, key: "biryani", displayName: "Biryani", searchQueries: ["Vegetable biryani", "biryani"] },
  { index: 1, key: "chole_bhature", displayName: "Chole Bhature", searchQueries: ["Chole bhature", "Bhatura"] },
  { index: 2, key: "samosa", displayName: "Samosa", searchQueries: ["Samosa"] },
  { index: 3, key: "dal", displayName: "Dal", searchQueries: ["Moong dal", "dal"] },
  { index: 4, key: "dhokla", displayName: "Dhokla", searchQueries: ["Dhokla", "Khaman"] },
  { index: 5, key: "dosa", displayName: "Dosa", searchQueries: ["Masala dosa", "Dosa"] },
  { index: 6, key: "jalebi", displayName: "Jalebi", searchQueries: ["Jalebi"] },
  { index: 7, key: "poha", displayName: "Poha", searchQueries: ["Poha"] },
  { index: 8, key: "gulab_jamun", displayName: "Gulab Jamun", searchQueries: ["Gulab Jamun"] },
  { index: 9, key: "naan", displayName: "Naan", searchQueries: ["Naan"] },
  { index: 10, key: "pakora", displayName: "Pakora", searchQueries: ["Pakora"] },
  { index: 11, key: "paneer_dish", displayName: "Paneer Dish", searchQueries: ["Paneer curry", "Paneer"] },
  { index: 12, key: "pani_puri", displayName: "Pani Puri", searchQueries: ["Pani puri", "Golgappa"] },
  { index: 13, key: "pav_bhaji", displayName: "Pav Bhaji", searchQueries: ["Pav bhaji"] },
  { index: 14, key: "vada_pav", displayName: "Vada Pav", searchQueries: ["Vada pav", "Wada pav"] }
];

const BASE64_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

export function decodeBase64ToBytes(base64Str) {
  const clean = String(base64Str || "")
    .replace(/^data:image\/[a-zA-Z0-9+.-]+;base64,/, "")
    .replace(/\s+/g, "");
  if (!clean) {
    throw new Error("Empty image base64 payload.");
  }
  const len = clean.length;
  const pad = clean.endsWith("==") ? 2 : clean.endsWith("=") ? 1 : 0;
  const outLen = (len * 3) / 4 - pad;
  const out = new Uint8Array(outLen);

  let p = 0;
  for (let i = 0; i < len; i += 4) {
    const a = BASE64_CHARS.indexOf(clean[i]);
    const b = BASE64_CHARS.indexOf(clean[i + 1]);
    const c = clean[i + 2] === "=" ? 0 : BASE64_CHARS.indexOf(clean[i + 2]);
    const d = clean[i + 3] === "=" ? 0 : BASE64_CHARS.indexOf(clean[i + 3]);
    if (a < 0 || b < 0 || c < 0 || d < 0) {
      throw new Error("Invalid base64 image encoding.");
    }
    const triple = (a << 18) | (b << 12) | (c << 6) | d;
    out[p++] = (triple >> 16) & 0xff;
    if (p < outLen) out[p++] = (triple >> 8) & 0xff;
    if (p < outLen) out[p++] = triple & 0xff;
  }
  return out;
}

export const MAX_DECODE_PIXELS = 8192 * 8192;

export {
  applyExifOrientationRgba,
  decodePngBytesToRgba,
  detectImageFormat,
  readJpegExifOrientation
};

export function decodeJpegBytesToRgba(bytes, opts = {}) {
  const { applyExif = true } = opts;
  if (!bytes || bytes.length < 4) {
    throw new Error("Empty or truncated JPEG buffer.");
  }
  const orientation = applyExif ? readJpegExifOrientation(bytes) : 1;
  const decoded = jpeg.decode(bytes, {
    useTArray: true,
    formatAsRGBA: true,
    maxMemoryUsageInMB: 512,
    maxResolutionInMP: 64
  });
  if (!decoded || !decoded.data || decoded.width <= 0 || decoded.height <= 0) {
    throw new Error("Failed to decode JPEG pixels.");
  }
  if (decoded.width * decoded.height > MAX_DECODE_PIXELS) {
    throw new Error(`Image dimensions (${decoded.width}x${decoded.height}) exceed safe memory limit.`);
  }
  if (orientation !== 1) {
    const oriented = applyExifOrientationRgba(decoded.data, decoded.width, decoded.height, orientation);
    return {
      rgba: oriented.rgba,
      width: oriented.width,
      height: oriented.height,
      orientation
    };
  }
  return {
    rgba: decoded.data,
    width: decoded.width,
    height: decoded.height,
    orientation: 1
  };
}

/**
 * Auto-detects PNG (lossless) vs JPEG (EXIF-aware) image bytes and decodes to upright RGBA.
 */
export function decodeImageBytesToRgba(bytes) {
  if (!bytes || bytes.length < 4) {
    throw new Error("Empty or truncated image buffer.");
  }
  const fmt = detectImageFormat(bytes);
  if (fmt === "png") {
    const res = decodePngBytesToRgba(bytes);
    return { ...res, format: "png", orientation: 1 };
  }
  const res = decodeJpegBytesToRgba(bytes, { applyExif: true });
  return { ...res, format: fmt === "jpeg" ? "jpeg" : "unknown" };
}

/**
 * Matches torchvision.transforms.Resize(256) + CenterCrop(224):
 * Shorter edge scaled to 256, longer edge scaled proportionally.
 */
export function computeResizeCropPlan(width, height) {
  if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) {
    throw new Error(`Invalid image dimensions: ${width}x${height}`);
  }
  const minSide = Math.min(width, height);
  let resizedWidth;
  let resizedHeight;
  if (width <= height) {
    resizedWidth = RESIZE_SHORT_EDGE;
    resizedHeight = Math.max(RESIZE_SHORT_EDGE, Math.round((height * RESIZE_SHORT_EDGE) / width));
  } else {
    resizedHeight = RESIZE_SHORT_EDGE;
    resizedWidth = Math.max(RESIZE_SHORT_EDGE, Math.round((width * RESIZE_SHORT_EDGE) / height));
  }
  const cropX = Math.max(0, Math.floor((resizedWidth - INPUT_WIDTH) / 2));
  const cropY = Math.max(0, Math.floor((resizedHeight - INPUT_HEIGHT) / 2));
  return {
    sourceWidth: width,
    sourceHeight: height,
    minSide,
    resizedWidth,
    resizedHeight,
    cropX,
    cropY,
    cropWidth: INPUT_WIDTH,
    cropHeight: INPUT_HEIGHT
  };
}

/**
 * Computes Laplacian variance sharpness on luminance values over 224x224 or resized RGBA.
 */
export function assessRgbaSharpness(rgba, width, height) {
  if (!rgba || width < 8 || height < 8) {
    return { laplacianVariance: 0, isBlurry: true };
  }
  const gray = new Float32Array(width * height);
  for (let i = 0; i < width * height; i += 1) {
    const o = i * 4;
    gray[i] = 0.299 * rgba[o] + 0.587 * rgba[o + 1] + 0.114 * rgba[o + 2];
  }

  let count = 0;
  let sum = 0;
  let sumSq = 0;
  for (let y = 1; y < height - 1; y += 1) {
    for (let x = 1; x < width - 1; x += 1) {
      const idx = y * width + x;
      const lap =
        gray[idx - width] +
        gray[idx + width] +
        gray[idx - 1] +
        gray[idx + 1] -
        4 * gray[idx];
      sum += lap;
      sumSq += lap * lap;
      count += 1;
    }
  }
  const mean = sum / Math.max(1, count);
  const variance = Math.max(0, sumSq / Math.max(1, count) - mean * mean);
  return {
    laplacianVariance: Math.round(variance * 100) / 100,
    isBlurry: variance < BLUR_VARIANCE_THRESHOLD
  };
}

/**
 * Converts RGBA pixels into normalized NCHW Float32Array [1, 3, 224, 224].
 * If `alreadyCropped224` is true and width === 224 && height === 224, skips resizing.
 */
export function preprocessRgbaToNchwFloat32(rgba, srcWidth, srcHeight, opts = {}) {
  const { alreadyCropped224 = false } = opts;
  const planeSize = INPUT_WIDTH * INPUT_HEIGHT;
  const out = new Float32Array(3 * planeSize);
  const rMean = IMAGENET_MEAN[0];
  const gMean = IMAGENET_MEAN[1];
  const bMean = IMAGENET_MEAN[2];
  const rInvStd = 1 / IMAGENET_STD[0];
  const gInvStd = 1 / IMAGENET_STD[1];
  const bInvStd = 1 / IMAGENET_STD[2];

  if (alreadyCropped224 && srcWidth === INPUT_WIDTH && srcHeight === INPUT_HEIGHT) {
    for (let i = 0; i < planeSize; i += 1) {
      const o = i * 4;
      out[i] = (rgba[o] / 255 - rMean) * rInvStd;
      out[planeSize + i] = (rgba[o + 1] / 255 - gMean) * gInvStd;
      out[2 * planeSize + i] = (rgba[o + 2] / 255 - bMean) * bInvStd;
    }
    return {
      tensorData: out,
      shape: [1, 3, INPUT_HEIGHT, INPUT_WIDTH],
      sharpness: assessRgbaSharpness(rgba, srcWidth, srcHeight)
    };
  }

  const plan = computeResizeCropPlan(srcWidth, srcHeight);
  const scaleX = srcWidth / plan.resizedWidth;
  const scaleY = srcHeight / plan.resizedHeight;
  const croppedRgba = new Uint8ClampedArray(planeSize * 4);

  for (let cy = 0; cy < INPUT_HEIGHT; cy += 1) {
    const syFloat = (plan.cropY + cy + 0.5) * scaleY - 0.5;
    const sy0 = Math.max(0, Math.min(srcHeight - 1, Math.floor(syFloat)));
    const sy1 = Math.max(0, Math.min(srcHeight - 1, sy0 + 1));
    const fy = Math.max(0, syFloat - sy0);
    const fy0 = 1 - fy;

    for (let cx = 0; cx < INPUT_WIDTH; cx += 1) {
      const sxFloat = (plan.cropX + cx + 0.5) * scaleX - 0.5;
      const sx0 = Math.max(0, Math.min(srcWidth - 1, Math.floor(sxFloat)));
      const sx1 = Math.max(0, Math.min(srcWidth - 1, sx0 + 1));
      const fx = Math.max(0, sxFloat - sx0);
      const fx0 = 1 - fx;

      const i00 = (sy0 * srcWidth + sx0) * 4;
      const i01 = (sy0 * srcWidth + sx1) * 4;
      const i10 = (sy1 * srcWidth + sx0) * 4;
      const i11 = (sy1 * srcWidth + sx1) * 4;

      const w00 = fy0 * fx0;
      const w01 = fy0 * fx;
      const w10 = fy * fx0;
      const w11 = fy * fx;

      const r = rgba[i00] * w00 + rgba[i01] * w01 + rgba[i10] * w10 + rgba[i11] * w11;
      const g = rgba[i00 + 1] * w00 + rgba[i01 + 1] * w01 + rgba[i10 + 1] * w10 + rgba[i11 + 1] * w11;
      const b = rgba[i00 + 2] * w00 + rgba[i01 + 2] * w01 + rgba[i10 + 2] * w10 + rgba[i11 + 2] * w11;

      const outIdx = cy * INPUT_WIDTH + cx;
      const cOff = outIdx * 4;
      croppedRgba[cOff] = r;
      croppedRgba[cOff + 1] = g;
      croppedRgba[cOff + 2] = b;
      croppedRgba[cOff + 3] = 255;

      out[outIdx] = (r / 255 - rMean) * rInvStd;
      out[planeSize + outIdx] = (g / 255 - gMean) * gInvStd;
      out[2 * planeSize + outIdx] = (b / 255 - bMean) * bInvStd;
    }
  }

  return {
    tensorData: out,
    shape: [1, 3, INPUT_HEIGHT, INPUT_WIDTH],
    sharpness: assessRgbaSharpness(croppedRgba, INPUT_WIDTH, INPUT_HEIGHT)
  };
}

export function softmaxLogits(logits) {
  if (!logits || logits.length !== MODEL_CLASSES.length) {
    throw new Error(`Expected ${MODEL_CLASSES.length} logits, received ${logits?.length ?? 0}`);
  }
  let maxVal = -Infinity;
  for (let i = 0; i < logits.length; i += 1) {
    const v = Number(logits[i]);
    if (!Number.isFinite(v)) {
      throw new Error(`Non-finite logit detected at index ${i}: ${v}`);
    }
    if (v > maxVal) maxVal = v;
  }

  const probs = new Float32Array(logits.length);
  let sum = 0;
  for (let i = 0; i < logits.length; i += 1) {
    const e = Math.exp(Number(logits[i]) - maxVal);
    probs[i] = e;
    sum += e;
  }
  if (!(sum > 0) || !Number.isFinite(sum)) {
    throw new Error("Invalid softmax denominator.");
  }
  for (let i = 0; i < probs.length; i += 1) {
    probs[i] /= sum;
  }
  return probs;
}

export function analyzeFoodLogits(logits, opts = {}) {
  const {
    confidenceThreshold = LOW_CONFIDENCE_THRESHOLD,
    marginThreshold = AMBIGUOUS_MARGIN_THRESHOLD,
    sharpness = null,
    sourceWidth = null,
    sourceHeight = null
  } = opts;

  const probs = softmaxLogits(logits);
  const ranked = MODEL_CLASSES.map((cls, idx) => ({
    index: idx,
    classKey: cls.key,
    displayName: cls.displayName,
    searchQueries: cls.searchQueries,
    probability: probs[idx],
    confidencePct: Math.round(probs[idx] * 1000) / 10
  })).sort((a, b) => b.probability - a.probability);

  const top1 = ranked[0];
  const top2 = ranked[1];
  const margin = top1.probability - top2.probability;
  const isLowConfidence = top1.probability < confidenceThreshold;
  const isAmbiguous = margin < marginThreshold;
  const isBlurry = Boolean(sharpness && sharpness.isBlurry);
  const isLowResolution =
    Number.isFinite(sourceWidth) &&
    Number.isFinite(sourceHeight) &&
    Math.min(sourceWidth, sourceHeight) < 224;

  const isConfirmed = !isLowConfidence && !isAmbiguous;
  const warnings = [];
  if (isLowConfidence) {
    warnings.push(
      `Low confidence (${top1.confidencePct}% < ${Math.round(confidenceThreshold * 100)}%). Do not treat as confirmed — select the dish manually below.`
    );
  } else if (isAmbiguous) {
    warnings.push(
      `Close prediction between ${top1.displayName} (${top1.confidencePct}%) and ${top2.displayName} (${top2.confidencePct}%). Please verify before continuing.`
    );
  }
  if (isBlurry) {
    warnings.push("Image appears blurry. Retaking a sharper close-up photo improves accuracy.");
  }
  if (isLowResolution) {
    warnings.push(`Low source resolution (${sourceWidth}x${sourceHeight}); photos >= 224x224 work best.`);
  }

  return {
    modelClassCount: MODEL_CLASSES.length,
    topPrediction: top1,
    top3: ranked.slice(0, 3),
    allPredictions: ranked,
    margin: Math.round(margin * 10000) / 10000,
    isLowConfidence,
    isAmbiguous,
    isBlurry,
    isLowResolution,
    isConfirmed,
    sharpness,
    warnings,
    warningMessage: warnings[0] || ""
  };
}
