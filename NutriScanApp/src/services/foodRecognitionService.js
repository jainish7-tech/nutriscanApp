import {
  INPUT_HEIGHT,
  INPUT_WIDTH,
  MODEL_CLASSES,
  RESIZE_SHORT_EDGE,
  analyzeFoodLogits,
  computeResizeCropPlan,
  decodeBase64ToBytes,
  decodeImageBytesToRgba,
  decodeJpegBytesToRgba,
  detectImageFormat,
  preprocessRgbaToNchwFloat32
} from "../utils/foodImagePreprocess.js";
import {
  FOOD_CLASS_NUTRITION_MAP_VERSION,
  buildUnresolvedFoodResolution,
  getFoodClassResolutionRule,
  isValidClassNutritionCandidate,
  scoreClassNutritionCandidate
} from "../utils/foodClassNutritionMap.v1.js";
import { normalizeIndianFoodItem } from "../utils/indianFoodSearch.js";
import recognitionExtensionRecords from "../data/indianFoodsRecognitionExtension.v1.js";
import calculatedRecipeRecords from "../data/indianFoodsCalculatedRecipes.v1.js";

const UNKNOWN_DIM_DECODE_MAX = 1024;
const DECODE_ROUNDING_SLACK = 4;
const MAX_DIAGNOSTIC_EVENTS = 140;

const MODEL_ASSET_META = {
  modelId: "nutriscan_food_recognition_v2_mobilenetv3",
  version: "2.0.0",
  opsetVersion: 17,
  inputName: "input",
  outputName: "logits",
  numClasses: 15,
  expectedSha256: "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719"
};

let cachedSessionPromise = null;
let sessionTaskChain = Promise.resolve();
let scanSequenceCounter = 0;
let diagnosticEvents = [];
let cachedSessionMeta = {
  loadedAt: null,
  modelLoadTimeMs: null,
  inferenceCount: 0,
  lastInferenceTimeMs: null
};

function isNodeTestEnvironment() {
  return (
    typeof process !== "undefined" &&
    Boolean(
      process.env?.NODE_TEST_CONTEXT ||
        (Array.isArray(process.execArgv) && process.execArgv.some((a) => a.includes("--test")))
    )
  );
}

export function clearFoodScanDiagnosticsForTests() {
  diagnosticEvents = [];
  scanSequenceCounter = 0;
}

export function getFoodScanDiagnostics() {
  return diagnosticEvents.map((e) => ({ ...e }));
}

export function nextFoodScanId() {
  scanSequenceCounter += 1;
  return scanSequenceCounter;
}

/**
 * Records lightweight, non-sensitive telemetry for scan debugging in Metro console
 * and in-memory unit verification. Never logs raw image bytes/base64 or user tokens.
 */
export function recordFoodScanDiagnostic(phase, details = {}, runtime = {}) {
  const entry = {
    ts: new Date().toISOString(),
    scanId: details.scanId ?? scanSequenceCounter,
    phase: String(phase || "UNKNOWN"),
    ...details
  };
  diagnosticEvents.push(entry);
  if (diagnosticEvents.length > MAX_DIAGNOSTIC_EVENTS) {
    diagnosticEvents.shift();
  }
  if (!runtime.quietDiagnostics && !isNodeTestEnvironment() && typeof console?.info === "function") {
    console.info("[NutriScan FoodScan]", JSON.stringify(entry));
  }
  return entry;
}

export function isAppOwnedTempImageUri(uri) {
  if (!uri || typeof uri !== "string") return false;
  const trimmed = uri.trim();
  if (!/^file:\/\//i.test(trimmed)) return false;
  return (
    trimmed.includes("/ImagePicker/") ||
    trimmed.includes("/cache/Camera/") ||
    trimmed.includes("/ImageManipulator/") ||
    trimmed.toLowerCase().includes("/cache/")
  );
}

export function resetFoodRecognitionSessionForTests() {
  cachedSessionPromise = null;
  sessionTaskChain = Promise.resolve();
  cachedSessionMeta = {
    loadedAt: null,
    modelLoadTimeMs: null,
    inferenceCount: 0,
    lastInferenceTimeMs: null
  };
}

export function getFoodRecognitionSessionStats() {
  return { ...cachedSessionMeta, hasCachedSession: Boolean(cachedSessionPromise) };
}

/**
 * Safely releases the cached ONNX InferenceSession when idle (serialized via enqueueSessionTask
 * so active inference is never interrupted). Used before launching external Android activities
 * (Gallery / System Camera fallback) or leaving FoodRecognitionScreen, while keeping the session
 * cached across consecutive in-app CameraView scans.
 */
export async function releaseFoodRecognitionSessionIfIdle({
  reason = "manual",
  scanId = null,
  runtime = {}
} = {}) {
  return enqueueSessionTask(async () => {
    if (!cachedSessionPromise) {
      return { released: false, reason: "no_cached_session", previousInferenceCount: 0 };
    }
    const previousInferenceCount = Number(cachedSessionMeta.inferenceCount || 0);
    let session = null;
    try {
      const cached = await cachedSessionPromise;
      session = cached?.session || null;
    } catch {
      session = null;
    }
    cachedSessionPromise = null;
    cachedSessionMeta = {
      loadedAt: null,
      modelLoadTimeMs: null,
      inferenceCount: 0,
      lastInferenceTimeMs: null
    };
    if (session && typeof session.release === "function") {
      try {
        await session.release();
      } catch {
        // Ignore release errors during defensive teardown so next scan can create a fresh session.
      }
    }
    recordFoodScanDiagnostic(
      "SESSION_RELEASED",
      {
        scanId,
        reason: String(reason || "manual"),
        previousInferenceCount
      },
      runtime
    );
    return {
      released: true,
      reason: String(reason || "manual"),
      previousInferenceCount
    };
  });
}

export function unwrapOnnxRuntimeModule(rawMod) {
  if (!rawMod || typeof rawMod !== "object") return null;
  if (rawMod.InferenceSession && typeof rawMod.InferenceSession.create === "function") {
    return rawMod;
  }
  if (
    rawMod.default &&
    typeof rawMod.default === "object" &&
    rawMod.default.InferenceSession &&
    typeof rawMod.default.InferenceSession.create === "function"
  ) {
    return rawMod.default;
  }
  return rawMod;
}

/**
 * Inspects the active React Native / Expo runtime without crashing in Node test suites.
 * Carefully avoids false Expo Go classification for expo-dev-client builds (`EXDevLauncher`),
 * where `Constants.executionEnvironment` is also reported as `"storeClient"`.
 */
export async function detectFoodRecognitionEnvironment(runtime = {}) {
  let constantsObj = runtime.constants ?? null;
  if (constantsObj === null && !runtime.skipDynamicEnvProbe) {
    try {
      const cMod = await import("expo-constants");
      constantsObj = cMod?.default || cMod || null;
    } catch {
      constantsObj = null;
    }
  }

  let expoIsExpoGo = null;
  if (typeof runtime.isRunningInExpoGoFn === "function") {
    try {
      expoIsExpoGo = Boolean(runtime.isRunningInExpoGoFn());
    } catch {
      expoIsExpoGo = null;
    }
  } else if (!runtime.skipDynamicEnvProbe) {
    try {
      const expoMod = await import("expo");
      if (typeof expoMod?.isRunningInExpoGo === "function") {
        expoIsExpoGo = Boolean(expoMod.isRunningInExpoGo());
      }
    } catch {
      expoIsExpoGo = null;
    }
  }

  let nativeModulesObj = runtime.nativeModules ?? null;
  let nativeModulesChecked = Boolean(runtime.nativeModules);
  if (nativeModulesObj === null && !runtime.skipDynamicEnvProbe && !runtime.ortModule) {
    try {
      const rnMod = await import("react-native");
      nativeModulesObj = rnMod?.NativeModules || rnMod?.default?.NativeModules || null;
      nativeModulesChecked = Boolean(nativeModulesObj);
    } catch {
      nativeModulesObj = null;
    }
  }

  const executionEnvironment =
    constantsObj?.executionEnvironment || (runtime.ortModule ? "node_test" : "unknown");
  const appOwnership = constantsObj?.appOwnership || null;
  const isDevelopmentClient = Boolean(nativeModulesObj?.EXDevLauncher);
  const isExpoGo =
    expoIsExpoGo === true ||
    appOwnership === "expo" ||
    (executionEnvironment === "storeClient" && !isDevelopmentClient && expoIsExpoGo !== false);

  const appPackageId =
    constantsObj?.expoConfig?.android?.package ||
    constantsObj?.manifest2?.extra?.expoClient?.android?.package ||
    constantsObj?.manifest?.android?.package ||
    "";

  const nativeOnnxModule = nativeModulesObj?.Onnxruntime || null;
  return {
    isNodeTest: Boolean(runtime.ortModule),
    isExpoGo,
    isDevelopmentClient,
    executionEnvironment,
    appOwnership,
    appPackageId,
    nativeModulesChecked,
    nativeOnnxModule,
    hasNativeOnnxModule: Boolean(nativeOnnxModule),
    hasGlobalOrtApi: typeof globalThis !== "undefined" && typeof globalThis.OrtApi !== "undefined"
  };
}

function enqueueSessionTask(taskFn) {
  const run = sessionTaskChain.then(taskFn, taskFn);
  sessionTaskChain = run.catch(() => {});
  return run;
}

export function normalizeLocalFilePath(rawUri) {
  const s = String(rawUri || "").trim();
  if (!s) return "";
  if (/^https?:\/\//i.test(s)) {
    throw new Error(`Expected local file URI for ONNX asset, received remote URI: ${s}`);
  }
  const stripped = s.replace(/^file:\/\//i, "");
  try {
    return decodeURIComponent(stripped);
  } catch {
    return stripped;
  }
}

export function validateFoodImageAsset(imageAsset) {
  if (!imageAsset || typeof imageAsset !== "object" || typeof imageAsset.uri !== "string" || !imageAsset.uri.trim()) {
    throw new Error("No valid food image URI was selected.");
  }
  const mime = String(imageAsset.mimeType || "").toLowerCase();
  if (mime.startsWith("video/") || mime.startsWith("audio/")) {
    throw new Error(`Unsupported media type (${mime}). Please select a food photo (JPEG/PNG).`);
  }
  if (imageAsset.fileSize !== undefined && imageAsset.fileSize !== null && Number(imageAsset.fileSize) <= 0) {
    throw new Error("Selected image file is empty (0 bytes).");
  }
  return {
    uri: imageAsset.uri.trim(),
    width: Number.isFinite(Number(imageAsset.width)) && Number(imageAsset.width) > 0 ? Number(imageAsset.width) : null,
    height: Number.isFinite(Number(imageAsset.height)) && Number(imageAsset.height) > 0 ? Number(imageAsset.height) : null
  };
}

async function readBase64FromFileUri(uri, runtime = {}) {
  if (typeof runtime.readBase64Fn === "function") {
    return runtime.readBase64Fn(uri);
  }
  try {
    const fsModern = runtime.FileSystem || (await import("expo-file-system"));
    if (fsModern && typeof fsModern.File === "function") {
      const f = new fsModern.File(uri);
      if (typeof f.base64 === "function") {
        return await f.base64();
      }
    }
  } catch {
    // Fall through to legacy Expo FileSystem module if needed.
  }
  const fsLegacy = runtime.FileSystemLegacy || (await import("expo-file-system/legacy"));
  const enc = fsLegacy?.EncodingType?.Base64 || "base64";
  return fsLegacy.readAsStringAsync(uri, { encoding: enc });
}

/**
 * Resolves the bundled ONNX asset filesystem path inside Expo/React Native
 * or returns an injected test path.
 */
async function defaultResolveOnnxAssetPath() {
  const { Asset } = await import("expo-asset");
  const modelModule = require("../../assets/models/food_recognition_v2_mobilenetv3/food_recognition_v2_mobilenetv3.onnx");
  const asset = Asset.fromModule(modelModule);
  if (!asset.downloaded || !asset.localUri) {
    await asset.downloadAsync();
  }
  const rawUri = asset.localUri || asset.uri;
  if (!rawUri) {
    throw new Error("Could not resolve local URI for bundled ONNX food model.");
  }
  const modelPath = normalizeLocalFilePath(rawUri);
  if (!modelPath || !rawUri.startsWith("file://")) {
    throw new Error(`Bundled ONNX asset did not unpack to a local file path (uri=${rawUri}).`);
  }
  try {
    const fsModern = await import("expo-file-system");
    if (fsModern && typeof fsModern.File === "function") {
      const f = new fsModern.File(rawUri);
      if (f.exists === false) {
        throw new Error(`Unpacked ONNX asset missing at ${modelPath}`);
      }
    }
  } catch (checkErr) {
    if (String(checkErr?.message || "").includes("Unpacked ONNX asset missing")) {
      throw checkErr;
    }
  }
  return modelPath;
}

async function resolveVerifiedOrtModule(runtime = {}, envDiag = null) {
  const diag = envDiag || (await detectFoodRecognitionEnvironment(runtime));
  const envLabel = diag.isDevelopmentClient ? "custom dev client" : diag.executionEnvironment;
  const pkgLabel = diag.appPackageId || "unknown";

  if (!runtime.ortModule && diag.isExpoGo) {
    throw new Error(
      "Expo Go environment detected: Native ONNX Runtime module is unavailable in Expo Go. Open NutriScan Dev (com.nutriscan.app.dev) or an EAS Android build."
    );
  }

  if (!runtime.ortModule && diag.nativeModulesChecked) {
    if (!diag.hasNativeOnnxModule) {
      throw new Error(
        `Native ONNX Runtime module is unavailable (${envLabel}, package=${pkgLabel}): NativeModules.Onnxruntime is not registered.`
      );
    }
    if (!diag.hasGlobalOrtApi && typeof diag.nativeOnnxModule?.install === "function") {
      let installed = false;
      try {
        installed = Boolean(diag.nativeOnnxModule.install());
      } catch (installErr) {
        throw new Error(
          `Native ONNX Runtime module install() threw (${envLabel}, package=${pkgLabel}): ${installErr?.message || "Unknown JSI error"}`
        );
      }
      if (!installed) {
        let nativeDetail = "";
        try {
          if (typeof diag.nativeOnnxModule.getLastInstallError === "function") {
            nativeDetail = String(diag.nativeOnnxModule.getLastInstallError() || "").trim();
          }
        } catch {
          nativeDetail = "";
        }
        throw new Error(
          `Native ONNX Runtime module JSI install() returned false${nativeDetail ? `: ${nativeDetail}` : ""} (${envLabel}, package=${pkgLabel}).`
        );
      }
    }
  }

  let rawOrt = runtime.ortModule;
  if (!rawOrt) {
    try {
      rawOrt = await import("onnxruntime-react-native");
    } catch (importErr) {
      throw new Error(
        `Native ONNX Runtime module import failed (${envLabel}, package=${pkgLabel}): ${importErr?.message || "Unknown import error"}`
      );
    }
  }

  const ortModule = unwrapOnnxRuntimeModule(rawOrt);
  if (!ortModule || !ortModule.InferenceSession || typeof ortModule.InferenceSession.create !== "function") {
    throw new Error(
      `Native ONNX Runtime module is unavailable (${envLabel}, package=${pkgLabel}, nativeReg=${diag.hasNativeOnnxModule}, ortApi=${diag.hasGlobalOrtApi}).`
    );
  }
  return { ortModule, envDiagnostics: diag };
}

/**
 * Loads the ONNX Runtime session once and reuses it across repeated scans.
 */
export async function getOrCreateFoodSession(runtime = {}) {
  if (cachedSessionPromise) {
    const cached = await cachedSessionPromise;
    return {
      session: cached.session,
      ortModule: cached.ortModule,
      envDiagnostics: cached.envDiagnostics,
      modelLoadTimeMs: 0,
      loadedFromCache: true
    };
  }

  const t0 = Date.now();
  cachedSessionPromise = (async () => {
    const envDiag = await detectFoodRecognitionEnvironment(runtime);
    recordFoodScanDiagnostic(
      "ORT_ENV_CHECK",
      {
        scanId: runtime.scanId ?? null,
        isExpoGo: Boolean(envDiag.isExpoGo),
        isDevelopmentClient: Boolean(envDiag.isDevelopmentClient),
        executionEnvironment: envDiag.executionEnvironment || "unknown",
        appPackageId: envDiag.appPackageId || "unknown",
        hasNativeOnnxModule: Boolean(envDiag.hasNativeOnnxModule),
        hasGlobalOrtApi: Boolean(envDiag.hasGlobalOrtApi)
      },
      runtime
    );
    const { ortModule, envDiagnostics } = await resolveVerifiedOrtModule(runtime, envDiag);

    let modelPath;
    try {
      const resolvePath = runtime.resolveModelPath || defaultResolveOnnxAssetPath;
      modelPath = await resolvePath();
    } catch (assetErr) {
      throw new Error(
        `ONNX model asset loading failed: ${assetErr?.message || "Unable to resolve local .onnx model asset"}`
      );
    }

    const sessionOptions = runtime.sessionOptions || {
      executionProviders: ["cpu"],
      enableCpuMemArena: false,
      enableMemPattern: true,
      intraOpNumThreads: 2,
      interOpNumThreads: 1
    };
    try {
      const session = await ortModule.InferenceSession.create(modelPath, sessionOptions);
      return { session, ortModule, envDiagnostics };
    } catch (sessErr) {
      throw new Error(
        `ONNX session initialization failed: ${sessErr?.message || "InferenceSession.create failed"}`
      );
    }
  })();

  try {
    const { session, ortModule, envDiagnostics } = await cachedSessionPromise;
    const loadMs = Math.max(0, Date.now() - t0);
    cachedSessionMeta.loadedAt = new Date().toISOString();
    cachedSessionMeta.modelLoadTimeMs = loadMs;
    return {
      session,
      ortModule,
      envDiagnostics,
      modelLoadTimeMs: loadMs,
      loadedFromCache: false
    };
  } catch (err) {
    cachedSessionPromise = null;
    throw new Error(`Food AI model initialization failed: ${err?.message || "Unknown native ORT error"}`);
  }
}

/**
 * Runs ONNX inference on raw JPEG bytes (used directly in Node verification tests
 * and as the core backend-agnostic inference path after optional native resize/crop).
 */
export async function recognizeFoodFromJpegBytes(jpegBytes, opts = {}) {
  const {
    alreadyCropped224 = false,
    sourceWidth = null,
    sourceHeight = null,
    scanId = null,
    runtime = {}
  } = opts;

  return enqueueSessionTask(async () => {
    const tPre0 = Date.now();
    const { rgba, width, height, format, orientation } = decodeImageBytesToRgba(jpegBytes);
    recordFoodScanDiagnostic(
      "EXIF_ORIENTATION",
      {
        scanId,
        format,
        exifOrientation: orientation,
        transposedInJs: format === "jpeg" && orientation !== 1,
        width,
        height
      },
      runtime
    );

    const prep = preprocessRgbaToNchwFloat32(rgba, width, height, { alreadyCropped224 });
    const preprocessTimeMs = Math.max(0, Date.now() - tPre0);
    recordFoodScanDiagnostic(
      "PREPROCESS_COMPLETE",
      {
        scanId,
        tensorShape: prep.shape,
        width,
        height,
        isBlurry: Boolean(prep.sharpness?.isBlurry),
        laplacianVariance: prep.sharpness?.laplacianVariance ?? null,
        preprocessTimeMs
      },
      runtime
    );

    const { session, ortModule, modelLoadTimeMs, loadedFromCache } = await getOrCreateFoodSession(runtime);
    const inputName = (session.inputNames && session.inputNames[0]) || MODEL_ASSET_META.inputName;
    const outputName = (session.outputNames && session.outputNames[0]) || MODEL_ASSET_META.outputName;

    recordFoodScanDiagnostic(
      "INFERENCE_START",
      { scanId, loadedFromCache, width, height, format, orientation, tensorShape: prep.shape },
      runtime
    );

    const tInf0 = Date.now();
    const inputTensor = new ortModule.Tensor("float32", prep.tensorData, prep.shape);
    const feeds = { [inputName]: inputTensor };
    let outputMap;
    try {
      outputMap = await session.run(feeds);
    } catch (runErr) {
      const msg = String(runErr?.message || "");
      if (/session.*(release|dispos|close|invalid)/i.test(msg)) {
        cachedSessionPromise = null;
      }
      recordFoodScanDiagnostic(
        "INFERENCE_ERROR",
        { scanId, error: msg, stack: String(runErr?.stack || "").slice(0, 300) },
        runtime
      );
      throw runErr;
    }
    const outTensor = outputMap[outputName] || Object.values(outputMap)[0];
    const inferenceTimeMs = Math.max(0, Date.now() - tInf0);

    cachedSessionMeta.inferenceCount += 1;
    cachedSessionMeta.lastInferenceTimeMs = inferenceTimeMs;

    const rawLogits = outTensor?.data;
    const analysis = analyzeFoodLogits(rawLogits, {
      sharpness: prep.sharpness,
      sourceWidth: sourceWidth || width,
      sourceHeight: sourceHeight || height
    });

    recordFoodScanDiagnostic(
      "INFERENCE_COMPLETE",
      {
        scanId,
        inferenceTimeMs,
        modelLoadTimeMs,
        loadedFromCache,
        inferenceCount: cachedSessionMeta.inferenceCount,
        topClass: analysis.topPrediction?.classKey,
        confidencePct: analysis.topPrediction?.confidencePct ?? null,
        confirmed: analysis.isConfirmed,
        margin: analysis.margin
      },
      runtime
    );

    return {
      ...analysis,
      modelMeta: MODEL_ASSET_META,
      logits: Array.from(rawLogits, (v) => Number(v)),
      timings: {
        modelLoadTimeMs,
        loadedFromCache,
        preprocessTimeMs,
        inferenceTimeMs,
        totalTimeMs: modelLoadTimeMs + preprocessTimeMs + inferenceTimeMs,
        sessionInferenceCount: cachedSessionMeta.inferenceCount
      }
    };
  });
}

/**
 * Computes Glide `maxWidth` / `maxHeight` decode bounds and single-axis resize target
 * so Android downsamples large camera photos while decoding instead of allocating
 * full multi-megapixel bitmaps in native RAM.
 */
export function computeDecodeLoadOptions(srcWidth, srcHeight) {
  const hasDims =
    Number.isFinite(srcWidth) &&
    Number.isFinite(srcHeight) &&
    srcWidth > 0 &&
    srcHeight > 0;

  if (!hasDims) {
    return {
      loadOptions: { maxWidth: UNKNOWN_DIM_DECODE_MAX, maxHeight: UNKNOWN_DIM_DECODE_MAX },
      resizeTarget: { width: 320 }
    };
  }

  if (srcWidth === INPUT_WIDTH && srcHeight === INPUT_HEIGHT) {
    return {
      loadOptions: { maxWidth: INPUT_WIDTH, maxHeight: INPUT_HEIGHT },
      resizeTarget: null
    };
  }

  const plan = computeResizeCropPlan(srcWidth, srcHeight);
  const decodeBound =
    Math.max(RESIZE_SHORT_EDGE, plan.resizedWidth, plan.resizedHeight) + DECODE_ROUNDING_SLACK;
  const resizeTarget =
    srcWidth <= srcHeight ? { width: plan.resizedWidth } : { height: plan.resizedHeight };

  return {
    loadOptions: { maxWidth: decodeBound, maxHeight: decodeBound },
    resizeTarget
  };
}

function releaseSharedRefSafely(refObj) {
  try {
    if (refObj && typeof refObj.release === "function") {
      refObj.release();
    }
  } catch {
    // Ignore native SharedObject disposal errors during cleanup
  }
}

function normalizeValidGuideCropRect(cropRect) {
  if (!cropRect || typeof cropRect !== "object") return null;
  const leftFrac = Number(cropRect.leftFrac);
  const topFrac = Number(cropRect.topFrac);
  const widthFrac = Number(cropRect.widthFrac);
  const heightFrac = Number(cropRect.heightFrac);
  if (
    !Number.isFinite(leftFrac) || leftFrac < 0 || leftFrac >= 1 ||
    !Number.isFinite(topFrac) || topFrac < 0 || topFrac >= 1 ||
    !Number.isFinite(widthFrac) || widthFrac <= 0 || widthFrac > 1 ||
    !Number.isFinite(heightFrac) || heightFrac <= 0 || heightFrac > 1
  ) {
    return null;
  }
  return {
    originX: Math.max(0, Math.round(Number(cropRect.originX) || 0)),
    originY: Math.max(0, Math.round(Number(cropRect.originY) || 0)),
    width: Math.max(1, Math.round(Number(cropRect.width) || 0)),
    height: Math.max(1, Math.round(Number(cropRect.height) || 0)),
    leftFrac,
    topFrac,
    widthFrac,
    heightFrac
  };
}

export async function cleanupTempImageFile(uri, runtime = {}) {
  if (!isAppOwnedTempImageUri(uri)) {
    return false;
  }
  if (typeof runtime.deleteTempFileFn === "function") {
    try {
      await runtime.deleteTempFileFn(uri);
      return true;
    } catch {
      return false;
    }
  }
  try {
    const fsModern = runtime.FileSystem || (await import("expo-file-system"));
    if (fsModern && typeof fsModern.File === "function") {
      const f = new fsModern.File(uri);
      if (f.exists !== false && typeof f.delete === "function") {
        f.delete();
        return true;
      }
    }
  } catch {
    // Fall back to legacy deleteAsync if needed
  }
  try {
    const fsLegacy = runtime.FileSystemLegacy || (await import("expo-file-system/legacy"));
    if (typeof fsLegacy?.deleteAsync === "function") {
      await fsLegacy.deleteAsync(uri, { idempotent: true });
      return true;
    }
  } catch {
    // Ignore temporary cache cleanup errors safely
  }
  return false;
}

async function deleteTempCacheUriBestEffort(uri, protectedUri, runtime = {}) {
  if (!uri || uri === protectedUri || !/^file:\/\//i.test(String(uri))) {
    return;
  }
  if (typeof runtime.deleteTempFileFn === "function") {
    try {
      await runtime.deleteTempFileFn(uri);
    } catch {
      // Ignore cleanup errors safely
    }
    return;
  }
  await cleanupTempImageFile(uri, runtime);
}

async function manipulateWithContextApi(
  manipulateSource,
  uri,
  srcW,
  srcH,
  saveFormat,
  compressQuality = 1,
  guideCropRect = null
) {
  const { loadOptions, resizeTarget } = computeDecodeLoadOptions(srcW, srcH);
  const hasKnownDims = Number.isFinite(srcW) && Number.isFinite(srcH) && srcW > 0 && srcH > 0;
  let rootCtx = null;
  let rootImage = null;
  let followCtx = null;
  let followImage = null;

  try {
    if (guideCropRect) {
      const aspectRatio = hasKnownDims ? Math.max(srcW, srcH) / Math.min(srcW, srcH) : 4 / 3;
      const minCropFrac = Math.max(0.2, Math.min(guideCropRect.widthFrac, guideCropRect.heightFrac));
      const guideDecodeMax = Math.min(
        1536,
        Math.max(
          UNKNOWN_DIM_DECODE_MAX,
          Math.ceil(((RESIZE_SHORT_EDGE + 64) / minCropFrac) * aspectRatio)
        )
      );
      rootCtx = manipulateSource(uri, { maxWidth: guideDecodeMax, maxHeight: guideDecodeMax });
      rootImage = await rootCtx.renderAsync();
      const decodedW = rootImage?.width || srcW;
      const decodedH = rootImage?.height || srcH;
      followCtx = manipulateSource(rootImage);

      if (
        Number.isFinite(decodedW) &&
        Number.isFinite(decodedH) &&
        decodedW > 0 &&
        decodedH > 0 &&
        typeof followCtx?.crop === "function"
      ) {
        const cropX = Math.max(0, Math.min(decodedW - 1, Math.round(guideCropRect.leftFrac * decodedW)));
        const cropY = Math.max(0, Math.min(decodedH - 1, Math.round(guideCropRect.topFrac * decodedH)));
        const maxW = decodedW - cropX;
        const maxH = decodedH - cropY;
        const rawW = Math.max(1, Math.min(maxW, Math.round(guideCropRect.widthFrac * decodedW)));
        const rawH = Math.max(1, Math.min(maxH, Math.round(guideCropRect.heightFrac * decodedH)));
        const isSq = Math.abs(guideCropRect.widthFrac - guideCropRect.heightFrac) <= 0.02;
        const sqSide = isSq ? Math.max(1, Math.min(rawW, rawH, maxW, maxH)) : null;
        const finalCropW = sqSide ?? rawW;
        const finalCropH = sqSide ?? rawH;

        followCtx.crop({
          originX: cropX,
          originY: cropY,
          width: finalCropW,
          height: finalCropH
        });
        if (Math.min(finalCropW, finalCropH) > RESIZE_SHORT_EDGE) {
          const followPlan = computeResizeCropPlan(finalCropW, finalCropH);
          followCtx.resize(
            finalCropW <= finalCropH
              ? { width: followPlan.resizedWidth }
              : { height: followPlan.resizedHeight }
          );
        }
        followImage = await followCtx.renderAsync();
        return await followImage.saveAsync({
          compress: compressQuality,
          format: saveFormat,
          base64: true
        });
      }

      if (
        Number.isFinite(decodedW) &&
        Number.isFinite(decodedH) &&
        Math.min(decodedW, decodedH) > 320 &&
        typeof followCtx?.resize === "function"
      ) {
        const fallbackPlan = computeResizeCropPlan(decodedW, decodedH);
        followCtx.resize(
          decodedW <= decodedH
            ? { width: fallbackPlan.resizedWidth }
            : { height: fallbackPlan.resizedHeight }
        );
        followImage = await followCtx.renderAsync();
        return await followImage.saveAsync({
          compress: compressQuality,
          format: saveFormat,
          base64: true
        });
      }

      return await rootImage.saveAsync({
        compress: compressQuality,
        format: saveFormat,
        base64: true
      });
    }

    rootCtx = manipulateSource(uri, loadOptions);
    if (hasKnownDims) {
      if (resizeTarget) {
        rootCtx.resize(resizeTarget);
      }
      rootImage = await rootCtx.renderAsync();
      return await rootImage.saveAsync({
        compress: compressQuality,
        format: saveFormat,
        base64: true
      });
    }

    rootImage = await rootCtx.renderAsync();
    const decodedW = rootImage?.width;
    const decodedH = rootImage?.height;
    if (
      Number.isFinite(decodedW) &&
      Number.isFinite(decodedH) &&
      Math.min(decodedW, decodedH) > 320
    ) {
      const followPlan = computeResizeCropPlan(decodedW, decodedH);
      const followResize =
        decodedW <= decodedH
          ? { width: followPlan.resizedWidth }
          : { height: followPlan.resizedHeight };
      followCtx = manipulateSource(rootImage);
      followCtx.resize(followResize);
      followImage = await followCtx.renderAsync();
      return await followImage.saveAsync({
        compress: compressQuality,
        format: saveFormat,
        base64: true
      });
    }

    return await rootImage.saveAsync({
      compress: compressQuality,
      format: saveFormat,
      base64: true
    });
  } finally {
    releaseSharedRefSafely(followImage);
    releaseSharedRefSafely(followCtx);
    releaseSharedRefSafely(rootImage);
    releaseSharedRefSafely(rootCtx);
  }
}

/**
 * React Native entrypoint: downscales camera/gallery images while decoding via
 * expo-image-manipulator's bounded context API (with legacy fallback for mocks),
 * reads base64 safely (SDK 58 File API + legacy fallback), releases native buffers
 * & temporary cache files, and evaluates the cached MobileNetV3 ONNX model offline.
 */
export async function recognizeFoodFromImageAsset(imageAsset, runtime = {}) {
  const validAsset = validateFoodImageAsset(imageAsset);
  const scanId = runtime.scanId ?? nextFoodScanId();
  const keepPreviewFile = Boolean(runtime.keepPreviewFile);

  recordFoodScanDiagnostic(
    "PREPROCESS_START",
    {
      scanId,
      width: validAsset.width,
      height: validAsset.height,
      fileSize: Number.isFinite(Number(imageAsset?.fileSize)) ? Number(imageAsset.fileSize) : null
    },
    runtime
  );

  let base64Payload = typeof imageAsset.base64 === "string" && imageAsset.base64.trim() ? imageAsset.base64 : null;
  let alreadyCropped224 = false;
  let previewAsset = null;
  let srcW = validAsset.width;
  let srcH = validAsset.height;
  let conversionInfo = {
    usedNativeManipulator: false,
    usedContextApi: false,
    requestedFormat: "inline",
    compress: null,
    outputWidth: srcW,
    outputHeight: srcH
  };

  const validGuideCropRect = normalizeValidGuideCropRect(imageAsset?.guideCropRect);
  let usedGuideCrop = false;

  const needsNativeResize =
    Boolean(validGuideCropRect) ||
    runtime.manipulateAsync ||
    runtime.manipulateFn ||
    typeof runtime.readBase64Fn === "function" ||
    !base64Payload ||
    !srcW ||
    !srcH ||
    Math.min(srcW, srcH) > 320;

  if (needsNativeResize) {
    const ImageManipulator = runtime.ImageManipulator || (await import("expo-image-manipulator"));
    const savePng = ImageManipulator?.SaveFormat?.PNG || null;
    const saveJpeg = ImageManipulator?.SaveFormat?.JPEG || "jpeg";
    const targetSaveFormat = savePng || saveJpeg;
    const targetCompress = 1;
    const contextManipulateFn =
      typeof runtime.manipulateFn === "function"
        ? runtime.manipulateFn
        : typeof ImageManipulator?.ImageManipulator?.manipulate === "function"
        ? (src, opts) => ImageManipulator.ImageManipulator.manipulate(src, opts)
        : typeof ImageManipulator?.manipulate === "function"
        ? (src, opts) => ImageManipulator.manipulate(src, opts)
        : null;

    const tempUrisToClean = [];
    let retainedPreviewUri = null;
    let manipulated = null;

    try {
      if (!runtime.manipulateAsync && contextManipulateFn) {
        manipulated = await manipulateWithContextApi(
          contextManipulateFn,
          validAsset.uri,
          srcW,
          srcH,
          targetSaveFormat,
          targetCompress,
          validGuideCropRect
        );
        usedGuideCrop = Boolean(validGuideCropRect && manipulated);
        if (manipulated?.uri) {
          tempUrisToClean.push(manipulated.uri);
        }
      } else {
        const manipulateFn = runtime.manipulateAsync || ImageManipulator.manipulateAsync;
        const legacyActions = [];
        if (validGuideCropRect && Number.isFinite(srcW) && Number.isFinite(srcH) && srcW > 0 && srcH > 0) {
          legacyActions.push({
            crop: {
              originX: validGuideCropRect.originX,
              originY: validGuideCropRect.originY,
              width: validGuideCropRect.width,
              height: validGuideCropRect.height
            }
          });
          if (Math.min(validGuideCropRect.width, validGuideCropRect.height) > RESIZE_SHORT_EDGE) {
            const cropPlan = computeResizeCropPlan(validGuideCropRect.width, validGuideCropRect.height);
            legacyActions.push({
              resize:
                validGuideCropRect.width <= validGuideCropRect.height
                  ? { width: cropPlan.resizedWidth }
                  : { height: cropPlan.resizedHeight }
            });
          }
          usedGuideCrop = true;
        } else {
          const { resizeTarget } = computeDecodeLoadOptions(srcW, srcH);
          if (resizeTarget) {
            legacyActions.push({ resize: resizeTarget });
          }
        }

        manipulated = await manipulateFn(validAsset.uri, legacyActions, {
          compress: targetCompress,
          format: targetSaveFormat,
          base64: true
        });
        if (manipulated?.uri) {
          tempUrisToClean.push(manipulated.uri);
        }

        if (
          manipulated?.uri &&
          Number.isFinite(manipulated.width) &&
          Number.isFinite(manipulated.height) &&
          Math.min(manipulated.width, manipulated.height) > 320
        ) {
          const followPlan = computeResizeCropPlan(manipulated.width, manipulated.height);
          const followAction =
            manipulated.width <= manipulated.height
              ? [{ resize: { width: followPlan.resizedWidth } }]
              : [{ resize: { height: followPlan.resizedHeight } }];
          manipulated = await manipulateFn(manipulated.uri, followAction, {
            compress: targetCompress,
            format: targetSaveFormat,
            base64: true
          });
          if (manipulated?.uri) {
            tempUrisToClean.push(manipulated.uri);
          }
        }
      }

      if (manipulated?.width && manipulated?.height) {
        alreadyCropped224 = manipulated.width === INPUT_WIDTH && manipulated.height === INPUT_HEIGHT;
      }

      if (manipulated?.base64) {
        base64Payload = manipulated.base64;
      } else if (manipulated?.uri) {
        base64Payload = await readBase64FromFileUri(manipulated.uri, runtime);
      }

      conversionInfo = {
        usedNativeManipulator: true,
        usedContextApi: Boolean(!runtime.manipulateAsync && contextManipulateFn),
        usedGuideCrop,
        requestedFormat: String(targetSaveFormat),
        compress: targetCompress,
        outputWidth: manipulated?.width || null,
        outputHeight: manipulated?.height || null
      };

      if (keepPreviewFile && manipulated?.uri && manipulated.uri !== validAsset.uri) {
        retainedPreviewUri = manipulated.uri;
        previewAsset = {
          uri: manipulated.uri,
          width: manipulated.width || srcW,
          height: manipulated.height || srcH,
          guideCropped: usedGuideCrop,
          cropRect: usedGuideCrop ? validGuideCropRect : null
        };
      }
    } finally {
      let cleanedCount = 0;
      for (const tempUri of tempUrisToClean) {
        if (retainedPreviewUri && tempUri === retainedPreviewUri) {
          continue;
        }
        await deleteTempCacheUriBestEffort(tempUri, validAsset.uri, runtime);
        cleanedCount += 1;
      }
      recordFoodScanDiagnostic(
        "PREPROCESS_CLEANUP",
        { scanId, cleanedTempFiles: cleanedCount, retainedPreview: Boolean(retainedPreviewUri) },
        runtime
      );
    }
  } else if (srcW === INPUT_WIDTH && srcH === INPUT_HEIGHT) {
    alreadyCropped224 = true;
  }

  if (!base64Payload) {
    throw new Error("Selected image could not be converted to image bytes.");
  }

  const jpegBytes = decodeBase64ToBytes(base64Payload);
  base64Payload = null;

  recordFoodScanDiagnostic(
    "IMAGE_CONVERSION",
    {
      scanId,
      ...conversionInfo,
      decodedFormat: detectImageFormat(jpegBytes),
      outputBytes: jpegBytes.length,
      alreadyCropped224
    },
    runtime
  );

  const recognitionResult = await recognizeFoodFromJpegBytes(jpegBytes, {
    alreadyCropped224,
    sourceWidth: usedGuideCrop && previewAsset?.width ? previewAsset.width : srcW,
    sourceHeight: usedGuideCrop && previewAsset?.height ? previewAsset.height : srcH,
    scanId,
    runtime
  });

  const originalAsset = {
    uri: validAsset.uri,
    width: srcW,
    height: srcH
  };

  if (previewAsset) {
    return { ...recognitionResult, previewAsset, originalAsset };
  }
  return { ...recognitionResult, originalAsset };
}

export function resolveRecognitionExtensionForClass(classKey, { verifiedOnly = false } = {}) {
  if (!classKey || !Array.isArray(recognitionExtensionRecords)) return null;
  const match = recognitionExtensionRecords.find(
    (item) =>
      item?.recognitionClass === classKey &&
      (!verifiedOnly || item?.nutritionStatus === "verified")
  );
  return match ? normalizeIndianFoodItem(match) : null;
}

export function resolveCalculatedRecipeForClass(classKey) {
  if (!classKey) return null;
  const fromCalc = Array.isArray(calculatedRecipeRecords)
    ? calculatedRecipeRecords.find((item) => item?.recognitionClass === classKey && item?.kcal !== null && item?.kcal !== undefined)
    : null;
  if (fromCalc) return normalizeIndianFoodItem(fromCalc);
  const fromExt = Array.isArray(recognitionExtensionRecords)
    ? recognitionExtensionRecords.find(
        (item) =>
          item?.recognitionClass === classKey &&
          item?.dataQuality === "calculated_recipe_estimate" &&
          item?.kcal !== null &&
          item?.kcal !== undefined
      )
    : null;
  return fromExt ? normalizeIndianFoodItem(fromExt) : null;
}

/**
 * Resolves the recognized (or manually selected) 15-class dish using strict Stage 2.49.10 priority:
 * 1. Verified existing Core database match
 * 2. Verified Recognition Extension match
 * 3. Existing extended Indian food database match (Core 1,014 + PackSense 7,754)
 * 4. Existing online food search DB match
 * 5. Clearly labelled documented calculated recipe estimate (when no verified dish match exists)
 * 6. Manual/custom food entry fallback (with serving/gap metadata)
 */
export async function resolveNutritionForFoodClass(classKey, searchFn = null, opts = {}) {
  const cls = MODEL_CLASSES.find((c) => c.key === classKey);
  if (!cls) {
    return buildUnresolvedFoodResolution(classKey, classKey || "", "none", null);
  }

  const rule = getFoodClassResolutionRule(classKey);
  const aliases = rule?.searchAliases?.length ? rule.searchAliases : cls.searchQueries;
  const usingInjectedSearch = typeof searchFn === "function";
  const allowExtensionPriority = opts?.useExtension !== undefined ? Boolean(opts.useExtension) : !usingInjectedSearch;
  const includeCalculatedEstimates =
    opts?.includeCalculatedEstimates !== undefined
      ? Boolean(opts.includeCalculatedEstimates)
      : !usingInjectedSearch;
  const effectiveSearchFn = searchFn || (await import("./indianFoodService.js")).searchIndianFoods;
  const extensionAny = resolveRecognitionExtensionForClass(classKey, { verifiedOnly: false });
  const extensionVerified = resolveRecognitionExtensionForClass(classKey, { verifiedOnly: true });
  const calculatedEstimate = resolveCalculatedRecipeForClass(classKey);
  let lastSource = "offline";
  let fallbackSearchResult = null;
  let fallbackPackagedResult = null;

  for (const q of aliases) {
    const res = await effectiveSearchFn({ q, limit: 20 });
    if (res?.source) {
      lastSource = res.source;
    }
    const rawResults = Array.isArray(res?.results) ? res.results : [];
    const safeCandidates = rawResults.filter((item) => isValidClassNutritionCandidate(item, rule));

    if (safeCandidates.length > 0) {
      const ranked = [...safeCandidates].sort(
        (a, b) =>
          scoreClassNutritionCandidate(b, rule, q) - scoreClassNutritionCandidate(a, rule, q) ||
          String(a.name || "").localeCompare(String(b.name || ""))
      );
      const top = ranked[0];
      const topIsVerified = top?.nutritionStatus === "verified";
      const topIsCalculated = Boolean(
        top?.isCalculatedEstimate || top?.dataQuality === "calculated_recipe_estimate"
      );
      const topIsPackagedUnverified =
        top?.recordType === "packaged_product" && !topIsVerified;

      // Priority 1: Verified core/database match (ignore extension/calculated/packaged when in unified priority mode)
      const topIsVerifiedExtension = Boolean(
        allowExtensionPriority && extensionVerified && top?.id === extensionVerified.id
      );
      if (
        !allowExtensionPriority ||
        (topIsVerified && !topIsCalculated && !rule?.isPartialComposite && !topIsVerifiedExtension)
      ) {
        return {
          found: true,
          food: top,
          candidates: ranked,
          extensionRecord: extensionAny,
          resolutionStatus: rule?.isPartialComposite ? "partial_match" : "matched",
          manualRecommended: false,
          isPartialComposite: Boolean(rule?.isPartialComposite),
          isCalculatedEstimate: false,
          searchQuery: q,
          recommendedSearchQuery: rule?.recommendedSearchQuery || q,
          manualEntryDishName: cls.displayName,
          source: lastSource,
          mappingVersion: FOOD_CLASS_NUTRITION_MAP_VERSION,
          message: rule?.partialMatchNote || ""
        };
      }

      if (topIsPackagedUnverified) {
        if (!fallbackPackagedResult) {
          fallbackPackagedResult = { ranked, q, lastSource };
        }
      } else if (!topIsCalculated && !fallbackSearchResult) {
        fallbackSearchResult = { ranked, q, lastSource };
      }
    }
  }

  // Priority 2: Verified recognition extension match (e.g. RECOG_EXT_PAV_BHAJI)
  if (allowExtensionPriority && extensionVerified) {
    return {
      found: true,
      food: extensionVerified,
      candidates: [
        extensionVerified,
        ...(fallbackSearchResult?.ranked || []),
        ...(fallbackPackagedResult?.ranked || [])
      ],
      extensionRecord: extensionVerified,
      resolutionStatus: "matched_extension",
      manualRecommended: false,
      isPartialComposite: Boolean(rule?.isPartialComposite),
      isCalculatedEstimate: false,
      searchQuery: extensionVerified.canonicalName || cls.displayName,
      recommendedSearchQuery: rule?.recommendedSearchQuery || cls.displayName,
      manualEntryDishName: cls.displayName,
      source: "recognition_extension_v1",
      mappingVersion: FOOD_CLASS_NUTRITION_MAP_VERSION,
      message: extensionVerified.servingDescription || ""
    };
  }

  // Priority 3 / 4: Non-calculated extended DB / Core match (skip ahead to composite calculated estimate if whole-dish estimate is preferred for partial composite like Chole Bhature when includeCalculatedEstimates is enabled)
  if (fallbackSearchResult && !(includeCalculatedEstimates && rule?.isPartialComposite && calculatedEstimate)) {
    return {
      found: true,
      food: fallbackSearchResult.ranked[0],
      candidates: fallbackSearchResult.ranked,
      extensionRecord: extensionAny,
      resolutionStatus: rule?.isPartialComposite ? "partial_match" : "matched",
      manualRecommended: false,
      isPartialComposite: Boolean(rule?.isPartialComposite),
      isCalculatedEstimate: false,
      searchQuery: fallbackSearchResult.q,
      recommendedSearchQuery: rule?.recommendedSearchQuery || fallbackSearchResult.q,
      manualEntryDishName: cls.displayName,
      source: fallbackSearchResult.lastSource,
      mappingVersion: FOOD_CLASS_NUTRITION_MAP_VERSION,
      message: rule?.partialMatchNote || ""
    };
  }

  // Priority 5: Clearly labelled documented calculated recipe estimate (when no verified dish match exists)
  if (includeCalculatedEstimates && calculatedEstimate) {
    return {
      found: true,
      food: calculatedEstimate,
      candidates: [
        calculatedEstimate,
        ...(fallbackSearchResult?.ranked || []),
        ...(fallbackPackagedResult?.ranked || [])
      ],
      extensionRecord: extensionAny || calculatedEstimate,
      resolutionStatus: "calculated_recipe_estimate",
      manualRecommended: true,
      isPartialComposite: Boolean(rule?.isPartialComposite),
      isCalculatedEstimate: true,
      searchQuery: calculatedEstimate.canonicalName || cls.displayName,
      recommendedSearchQuery: rule?.recommendedSearchQuery || cls.displayName,
      manualEntryDishName: cls.displayName,
      source: "calculated_recipe_estimate_v1",
      mappingVersion: FOOD_CLASS_NUTRITION_MAP_VERSION,
      message:
        calculatedEstimate.sourceReference ||
        calculatedEstimate.servingDescription ||
        "Calculated recipe estimate from documented ingredient tables; review or customize before saving."
    };
  }

  // Fallback to unverified packaged kit if calculated estimate was disabled
  if (fallbackPackagedResult) {
    return {
      found: true,
      food: fallbackPackagedResult.ranked[0],
      candidates: fallbackPackagedResult.ranked,
      extensionRecord: extensionAny,
      resolutionStatus: "matched",
      manualRecommended: true,
      isPartialComposite: Boolean(rule?.isPartialComposite),
      isCalculatedEstimate: false,
      searchQuery: fallbackPackagedResult.q,
      recommendedSearchQuery: rule?.recommendedSearchQuery || fallbackPackagedResult.q,
      manualEntryDishName: cls.displayName,
      source: fallbackPackagedResult.lastSource,
      mappingVersion: FOOD_CLASS_NUTRITION_MAP_VERSION,
      message: ""
    };
  }

  // Priority 6: Unresolved -> manual/custom Add Diary entry with honest gap metadata
  return buildUnresolvedFoodResolution(classKey, cls.displayName, lastSource, rule, extensionAny);
}
