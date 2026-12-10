import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import * as ortNode from "onnxruntime-node";

import {
  detectFoodRecognitionEnvironment,
  getOrCreateFoodSession,
  recognizeFoodFromJpegBytes,
  resetFoodRecognitionSessionForTests,
  unwrapOnnxRuntimeModule
} from "../src/services/foodRecognitionService.js";
import {
  buildCustomFoodDiaryPayload,
  buildCustomFoodLibraryPayload,
  buildSelectedFoodDiaryPayload,
  getCustomFoodDefaultCategory,
  resolveFoodCategory
} from "../src/utils/nutritionCalculator.js";
import { normalizeIndianFoodItem } from "../src/utils/indianFoodSearch.js";
import { addDiaryEntry, fetchDiaryEntries } from "../src/services/userApi.js";

const require = createRequire(import.meta.url);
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

test("Stage 2.46.3 ONNX 1: react-native.config.js autolinks OnnxruntimePackage and Java patch exposes JSI diagnostics", () => {
  const rnConfigPath = path.join(APP_ROOT, "react-native.config.js");
  assert.equal(fs.existsSync(rnConfigPath), true, "react-native.config.js must exist");
  const rnConfig = require(rnConfigPath);
  const ortAndroid = rnConfig?.dependencies?.["onnxruntime-react-native"]?.platforms?.android;
  assert.ok(ortAndroid, "Android autolinking config for onnxruntime-react-native missing");
  assert.equal(
    ortAndroid.packageImportPath,
    "import ai.onnxruntime.reactnative.OnnxruntimePackage;"
  );
  assert.equal(ortAndroid.packageInstance, "new OnnxruntimePackage()");

  const { patchOnnxRuntimeModuleJava } = require(
    path.join(APP_ROOT, "plugins", "withOnnxRuntimeGradleFix.js")
  );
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
  const patchedJava = patchOnnxRuntimeModuleJava(fs.readFileSync(ortJavaPath, "utf8"));
  assert.match(patchedJava, /public String getLastInstallError\(\)/);
  assert.match(patchedJava, /synchronized \(jsContext\)/);
  assert.match(patchedJava, /ctx\.getJSCallInvokerHolder\(\)/);
});

test("Stage 2.46.3 ONNX 2: Environment diagnostics distinguish Expo Go, Dev Client, missing NativeModules.Onnxruntime, and JSI/asset/session failures", async () => {
  // Custom Dev Client reports executionEnvironment="storeClient" but has EXDevLauncher & isRunningInExpoGo=false
  const devEnv = await detectFoodRecognitionEnvironment({
    skipDynamicEnvProbe: true,
    constants: {
      executionEnvironment: "storeClient",
      expoConfig: { android: { package: "com.nutriscan.app.dev" } }
    },
    nativeModules: {
      EXDevLauncher: {},
      Onnxruntime: { install: () => true }
    },
    isRunningInExpoGoFn: () => false
  });
  assert.equal(devEnv.isExpoGo, false);
  assert.equal(devEnv.isDevelopmentClient, true);
  assert.equal(devEnv.appPackageId, "com.nutriscan.app.dev");
  assert.equal(devEnv.hasNativeOnnxModule, true);

  // Expo Go MUST be detected and never pretend native inference is supported
  resetFoodRecognitionSessionForTests();
  await assert.rejects(
    () =>
      getOrCreateFoodSession({
        skipDynamicEnvProbe: true,
        constants: { executionEnvironment: "storeClient", appOwnership: "expo" },
        nativeModules: {},
        isRunningInExpoGoFn: () => true
      }),
    /Expo Go environment detected/
  );

  // Dev Client missing NativeModules.Onnxruntime gives exact registration diagnostic
  resetFoodRecognitionSessionForTests();
  await assert.rejects(
    () =>
      getOrCreateFoodSession({
        skipDynamicEnvProbe: true,
        constants: {
          executionEnvironment: "storeClient",
          expoConfig: { android: { package: "com.nutriscan.app.dev" } }
        },
        nativeModules: { EXDevLauncher: {} },
        isRunningInExpoGoFn: () => false
      }),
    /NativeModules\.Onnxruntime is not registered/
  );

  // NativeModules.Onnxruntime.install() returning false surfaces native getLastInstallError()
  resetFoodRecognitionSessionForTests();
  await assert.rejects(
    () =>
      getOrCreateFoodSession({
        skipDynamicEnvProbe: true,
        constants: {
          executionEnvironment: "storeClient",
          expoConfig: { android: { package: "com.nutriscan.app.dev" } }
        },
        nativeModules: {
          EXDevLauncher: {},
          Onnxruntime: {
            install: () => false,
            getLastInstallError: () => "JSCallInvokerHolder unavailable in ReactContext."
          }
        },
        isRunningInExpoGoFn: () => false
      }),
    /JSI install\(\) returned false: JSCallInvokerHolder unavailable in ReactContext\./
  );

  // ONNX asset resolution error vs session initialization error are distinct
  resetFoodRecognitionSessionForTests();
  await assert.rejects(
    () =>
      getOrCreateFoodSession({
        ortModule: ortNode,
        resolveModelPath: async () => {
          throw new Error("asset download failed");
        }
      }),
    /ONNX model asset loading failed: asset download failed/
  );

  resetFoodRecognitionSessionForTests();
  await assert.rejects(
    () =>
      getOrCreateFoodSession({
        ortModule: {
          Tensor: ortNode.Tensor,
          InferenceSession: {
            create: async () => {
              throw new Error("bad protobuf");
            }
          }
        },
        resolveModelPath: async () => BUNDLED_ONNX
      }),
    /ONNX session initialization failed: bad protobuf/
  );
});

test("Stage 2.46.3 ONNX 3: Unwrap interop exports, initialize real ONNX session, preserve SHA-256, and produce [1,15] inference output", async () => {
  const sha = crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX)).digest("hex");
  assert.equal(sha, "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719");

  const wrapped = { default: ortNode };
  assert.equal(unwrapOnnxRuntimeModule(wrapped), ortNode);

  resetFoodRecognitionSessionForTests();
  const samosaBytes = firstValSamosaBytes();
  const res = await recognizeFoodFromJpegBytes(samosaBytes, {
    runtime: {
      ortModule: wrapped,
      resolveModelPath: async () => BUNDLED_ONNX,
      sessionOptions: { executionProviders: ["cpu"] }
    }
  });
  assert.equal(res.modelMeta.numClasses, 15);
  assert.equal(res.logits.length, 15);
  assert.ok(res.logits.every((x) => Number.isFinite(x)));
  assert.equal(res.topPrediction.classKey, "samosa");
});

test("Stage 2.46.3 Food Diary 1: ManualFoodEntryScreen handleSaveSelected does not reference undeclared defaultCategory or call onSaveCustomFood", () => {
  const screenSrc = fs.readFileSync(
    path.join(APP_ROOT, "src", "screens", "ManualFoodEntryScreen.js"),
    "utf8"
  );
  const start = screenSrc.indexOf("const handleSaveSelected");
  const end = screenSrc.indexOf("const handleSaveCustom");
  assert.ok(start > 0 && end > start);
  const selectedFnBody = screenSrc.slice(start, end);
  assert.equal(selectedFnBody.includes("defaultCategory"), false);
  assert.equal(selectedFnBody.includes("onSaveCustomFood"), false);
  assert.match(selectedFnBody, /buildSelectedFoodDiaryPayload/);
});

test("Stage 2.46.3 Food Diary 2: Database food selection, missing/valid category preservation, serving quantity & nutrition scaling", () => {
  const dbFoodWithCategory = normalizeIndianFoodItem({
    record_id: "indb-101",
    food_name: "Khaman Dhokla",
    regional_cuisine: "Gujarati",
    food_category: "Breakfast & Tiffin",
    nutrition_basis: "per_100g",
    energy_kcal: 160,
    protein_g: 5.5,
    carbohydrates_g: 27.0,
    fat_g: 3.2,
    fiber_g: 2.1,
    sodium_mg: 420
  });
  assert.equal(dbFoodWithCategory.category, "Breakfast & Tiffin");

  const selectedPayload = buildSelectedFoodDiaryPayload({
    selectedFood: dbFoodWithCategory,
    mealType: "breakfast",
    consumedDate: "2026-12-07",
    consumedTime: "09:15",
    quantityValue: 150,
    quantityUnit: "g",
    notes: "Steamed with mustard tempering",
    clientRequestId: "req-db-1"
  });
  assert.equal(selectedPayload.entry_source, "indian_db_manual");
  assert.equal(selectedPayload.nutrition_source_type, "verified_database");
  assert.equal(selectedPayload.food_category, "Breakfast & Tiffin");
  assert.equal(selectedPayload.database_record_id, "indb-101");
  assert.equal(selectedPayload.grams_equivalent, 150);
  assert.equal(selectedPayload.calories_kcal, 240);
  assert.equal(selectedPayload.protein_g, 8.3);

  // Missing optional category on a raw DB item resolves safely to "" (never invents an incorrect category)
  const dbFoodMissingCat = {
    id: "indb-missing-cat",
    name: "Plain Steamed Rice",
    region: "Pan-Indian",
    nutritionStatus: "verified",
    kcal: 130,
    protein: 2.7,
    carbs: 28,
    fat: 0.3
  };
  const missingCatPayload = buildSelectedFoodDiaryPayload({
    selectedFood: dbFoodMissingCat,
    quantityValue: 1,
    quantityUnit: "bowl",
    clientRequestId: "req-db-2"
  });
  assert.equal(resolveFoodCategory(dbFoodMissingCat, ""), "");
  assert.equal(missingCatPayload.food_category, "");
  assert.equal(missingCatPayload.grams_equivalent, 200);
  assert.equal(missingCatPayload.calories_kcal, 260);

  // Custom foods explicitly use Custom Food / Packaged Food fallback only when category is empty
  assert.equal(getCustomFoodDefaultCategory("food"), "Custom Food");
  assert.equal(getCustomFoodDefaultCategory("packaged_product"), "Packaged Food");

  const customFoodDefault = buildCustomFoodDiaryPayload({
    customKind: "food",
    entryMode: "per_portion",
    customName: "Homemade Poha",
    customCategory: "",
    parsedCustomRaw: { calories_kcal: 220, protein_g: 5, carbs_g: 38, fat_g: 5 },
    quantityValue: 1,
    quantityUnit: "plate",
    clientRequestId: "req-custom-1"
  });
  assert.equal(customFoodDefault.food_category, "Custom Food");

  const packagedCustomLib = buildCustomFoodLibraryPayload({
    customKind: "packaged_product",
    entryMode: "per_100",
    customName: "Roasted Makhana",
    customCategory: "   ",
    parsedCustomRaw: { calories_kcal: 350 },
    quantityValue: 30,
    quantityUnit: "g",
    clientRequestId: "req-custom-lib"
  });
  assert.equal(packagedCustomLib.food_category, "Packaged Food");
});

test("Stage 2.46.3 Food Diary 3: Saving selected food diary entry and reloading persisted entries via userApi", async () => {
  const savedRows = [];
  let nextId = 1;
  const mockFetch = async (url, init = {}) => {
    if (url.endsWith("/diary") && init.method === "POST") {
      const body = JSON.parse(init.body);
      const entry = { id: nextId++, ...body };
      savedRows.push(entry);
      return {
        ok: true,
        status: 201,
        text: async () => JSON.stringify({ created: true, entry })
      };
    }
    if (url.includes("/diary?") && init.method === "GET") {
      return {
        ok: true,
        status: 200,
        text: async () => JSON.stringify({ total: savedRows.length, entries: savedRows })
      };
    }
    throw new Error(`Unexpected fetch ${init.method} ${url}`);
  };

  const payload = buildSelectedFoodDiaryPayload({
    selectedFood: {
      id: "indb-dal-1",
      name: "Dal Tadka",
      region: "North Indian",
      category: "Dal & Lentils",
      nutritionStatus: "verified",
      kcal: 120,
      protein: 6.5,
      carbs: 15,
      fat: 3.5
    },
    mealType: "dinner",
    consumedDate: "2026-12-07",
    consumedTime: "20:00",
    quantityValue: 1,
    quantityUnit: "bowl",
    clientRequestId: "req-save-reload"
  });

  const opts = { fetchImpl: mockFetch, baseUrl: "http://10.72.22.198:8000" };
  const created = await addDiaryEntry("token-123", payload, opts);
  assert.equal(created.created, true);
  assert.equal(created.entry.food_name, "Dal Tadka");
  assert.equal(created.entry.food_category, "Dal & Lentils");
  assert.equal(created.entry.calories_kcal, 240);

  const reloaded = await fetchDiaryEntries("token-123", { date: "2026-12-07" }, opts);
  assert.equal(reloaded.total, 1);
  assert.equal(reloaded.entries[0].food_name, "Dal Tadka");
  assert.equal(reloaded.entries[0].food_category, "Dal & Lentils");
  assert.equal(reloaded.entries[0].calories_kcal, 240);
});
