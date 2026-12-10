import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

import {
  AMBIGUOUS_MARGIN_THRESHOLD,
  BLUR_VARIANCE_THRESHOLD,
  LOW_CONFIDENCE_THRESHOLD,
  MODEL_CLASSES
} from "../src/utils/foodImagePreprocess.js";
import { searchLocalIndianFoods } from "../src/utils/indianFoodSearch.js";
import {
  calculateCustomNutrition,
  calculateScaledNutrition,
  inferGramEquivalent
} from "../src/utils/nutritionCalculator.js";
import {
  getBaseDatabaseRecordCount,
  getOfflineIndianFoodsCount,
  getUnifiedOfflineFoods,
  getUnifiedOfflineFoodsCount,
  searchIndianFoods
} from "../src/services/indianFoodService.js";
import {
  resolveCalculatedRecipeForClass,
  resolveNutritionForFoodClass
} from "../src/services/foodRecognitionService.js";
import { predictNovaFromIngredients } from "../src/services/foodApi.js";
import { getPackSenseIndianFoods } from "../src/data/indianFoodsPackSense.v1.js";
import coreJsRecords from "../src/data/indianFoodsCore.v1.js";
import calcJsonMirror from "../src/data/indianFoodsCalculatedRecipes.v1.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const CORE_DB_PATH = path.join(APP_ROOT, "src", "data", "indianFoodsCore.json");
const PS_JSON_PATH = path.join(APP_ROOT, "src", "data", "indianFoodsPackSense.v1.json");
const CALC_JSON_PATH = path.join(APP_ROOT, "src", "data", "indianFoodsCalculatedRecipes.v1.json");
const CLASS_MAP_PATH = "J:\\Nutriscan\\ai_model\\models\\food_recognition_v2_mobilenetv3\\class_mapping.json";
const BUNDLED_ONNX_PATH = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);

const coreRaw = fs.readFileSync(CORE_DB_PATH, "utf8");
const coreDb = JSON.parse(coreRaw);
const activeClassMapping = JSON.parse(fs.readFileSync(CLASS_MAP_PATH, "utf8"));

test("Stage 2.49.10 (1): Original 1,014-record Core DB, ONNX model, thresholds & active 15 classes remain untouched", () => {
  assert.equal(
    crypto.createHash("sha256").update(coreRaw).digest("hex"),
    "b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987"
  );
  assert.equal(coreDb.length, 1014);
  assert.deepEqual(coreJsRecords, coreDb);

  assert.equal(
    crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX_PATH)).digest("hex"),
    "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719"
  );
  assert.equal(activeClassMapping.num_classes, 15);
  assert.deepEqual(
    MODEL_CLASSES.map((c) => c.key),
    activeClassMapping.per_class_details.map((c) => c.class_name)
  );
  assert.equal(LOW_CONFIDENCE_THRESHOLD, 0.6);
  assert.equal(AMBIGUOUS_MARGIN_THRESHOLD, 0.15);
  assert.equal(BLUR_VARIANCE_THRESHOLD, 45.0);
});

test("Stage 2.49.10 (2): Complete 8,768+ unified Indian food DB (1,014 INDB + 7,754 PackSense + extensions) is integrated offline", () => {
  const psJson = JSON.parse(fs.readFileSync(PS_JSON_PATH, "utf8"));
  const psRecords = getPackSenseIndianFoods();
  assert.equal(psJson.count, 7754);
  assert.equal(psRecords.length, 7754);
  assert.equal(getBaseDatabaseRecordCount(), 8768);

  const unified = getUnifiedOfflineFoods();
  assert.equal(unified.length, 8773);
  assert.equal(getUnifiedOfflineFoodsCount(), 8773);
  assert.equal(getOfflineIndianFoodsCount(), 8773);

  // Verify unique IDs across all 8,773 records and incomplete-row missing nulls preserved (never converted to 0)
  const idSet = new Set(unified.map((r) => r.id));
  assert.equal(idSet.size, 8773);
  const nullKcalPackSense = psRecords.filter((r) => r.kcal === null);
  assert.equal(nullKcalPackSense.length, 15, "All 15 incomplete PackSense rows with missing kcal must stay null");

  // Verify calculated recipe JS & JSON mirror match and keep uncited nutrients null
  const calcDisk = JSON.parse(fs.readFileSync(CALC_JSON_PATH, "utf8"));
  assert.deepEqual(calcJsonMirror, calcDisk);
  for (const calc of calcDisk) {
    assert.equal(calc.dataQuality, "calculated_recipe_estimate");
    assert.equal(calc.nutritionStatus, "needs_verification");
    assert.equal(calc.satFat, null);
    assert.equal(calc.calciumMg, null);
    assert.equal(calc.vitCMg, null);
  }
});

test("Stage 2.49.10 (3): All 15 active recognition classes resolve cleanly in unified offline mode with strict priority", async () => {
  // Simulate unreachable backend so searchIndianFoods executes offline unified lookup across all 8,773 records
  const expectedVerifiedCore = {
    biryani: "INDB_ASC123",
    samosa: "INDB_BFP431",
    dal: "INDB_ASC155",
    dhokla: "INDB_ASC474",
    dosa: "INDB_ASC146",
    gulab_jamun: "INDB_ASC348",
    naan: "INDB_ASC142",
    pakora: "INDB_ASC354",
    paneer_dish: "INDB_ASC195"
  };

  for (const cls of MODEL_CLASSES) {
    const res = await resolveNutritionForFoodClass(cls.key);
    assert.equal(res.found, true, `Class ${cls.key} must resolve a nutrition record`);
    assert.ok(res.food && typeof res.food.kcal === "number", `Class ${cls.key} must expose numeric kcal baseline`);

    if (expectedVerifiedCore[cls.key]) {
      assert.equal(res.food.id, expectedVerifiedCore[cls.key]);
      assert.equal(res.food.nutritionStatus, "verified");
      assert.equal(res.isCalculatedEstimate, false);
    } else if (cls.key === "pav_bhaji") {
      assert.equal(res.food.id, "RECOG_EXT_PAV_BHAJI");
      assert.equal(res.resolutionStatus, "matched_extension");
      assert.equal(res.food.nutritionStatus, "verified");
    } else if (cls.key === "poha") {
      assert.equal(res.food.id, "INDB_BFP045");
      assert.equal(res.food.nutritionStatus, "verified");
    } else if (cls.key === "chole_bhature") {
      assert.equal(res.food.id, "RECOG_EXT_CHOLE_BHATURE");
      assert.equal(res.resolutionStatus, "calculated_recipe_estimate");
      assert.equal(res.isCalculatedEstimate, true);
      assert.equal(res.food.nutritionStatus, "needs_verification");
    } else if (["vada_pav", "jalebi", "pani_puri"].includes(cls.key)) {
      assert.equal(res.resolutionStatus, "calculated_recipe_estimate");
      assert.equal(res.isCalculatedEstimate, true);
      assert.equal(res.food.dataQuality, "calculated_recipe_estimate");
      assert.equal(res.food.nutritionStatus, "needs_verification");
      assert.equal(res.manualRecommended, true);
    }
  }
});

test("Stage 2.49.10 (4): Unified search finds Core, PackSense, Extension & Aliases with duplicate collapsing and filters", async () => {
  const failingFetch = async () => {
    throw new Error("Network offline");
  };

  // Search full offline database via searchIndianFoods (server offline fallback -> unified 8,773 DB)
  const aachi = await searchIndianFoods({ q: "8904209318190" }, failingFetch, "http://127.0.0.1:9");
  assert.equal(aachi.source, "offline");
  assert.ok(aachi.results.some((r) => r.id === "PACK100G_8904209318190"));

  // Alias & synonym searches work seamlessly offline (golgappa -> Pani Puri, wada pav -> Vada Pav, jilebi -> Jalebi)
  for (const [alias, expectedId] of [
    ["golgappa", "RECOG_CALC_PANI_PURI"],
    ["wada pav", "RECOG_CALC_VADA_PAV"],
    ["jilebi", "RECOG_CALC_JALEBI"],
    ["bhatura", "INDB_ASC143"]
  ]) {
    const r = await searchIndianFoods({ q: alias }, failingFetch, "http://127.0.0.1:9");
    assert.ok(r.results.some((x) => x.id === expectedId), `Alias "${alias}" must surface ${expectedId}`);
  }

  // Deduplication collapses exact duplicate candidates and ranks verified INDB dishes ahead of repeated packaged items
  const unified = getUnifiedOfflineFoods();
  const paneerDeduped = searchLocalIndianFoods(unified, { q: "Paneer", dedupe: true, limit: 20 });
  const paneerRaw = searchLocalIndianFoods(unified, { q: "Paneer", dedupe: false, limit: 20 });
  assert.ok(paneerRaw.total > paneerDeduped.total);
  assert.equal(paneerDeduped.results[0].source, "Anuvaad INDB 2024.11");
  const paneerCurry = searchLocalIndianFoods(unified, { q: "Paneer curry", dedupe: true, limit: 5 });
  assert.equal(paneerCurry.results[0].id, "INDB_ASC195");

  // Online server augmentation merges verified extension even when backend CSV omits it
  const mockServerFetch = async () => ({
    ok: true,
    status: 200,
    json: async () => ({
      total: 1,
      results: [
        {
          record_id: "INDB_OSR112",
          dataset_source: "Anuvaad INDB 2024.11",
          food_name: "Pav bhaji",
          nutrition_verification_status: "needs_review",
          needs_review: true,
          energy_kcal: 96.5
        }
      ]
    })
  });
  const srvPav = await searchIndianFoods({ q: "Pav bhaji" }, mockServerFetch, "http://localhost:8000");
  assert.equal(srvPav.source, "server");
  assert.equal(srvPav.results[0].id, "RECOG_EXT_PAV_BHAJI");
});

test("Stage 2.49.10 (5): Serving scaling, missing-null safety, Add Diary / Favorites UI & NOVA/Camera compatibility preserved", async () => {
  const vadaCalc = resolveCalculatedRecipeForClass("vada_pav");
  assert.ok(vadaCalc);
  assert.equal(inferGramEquivalent(1, "piece", vadaCalc), 120);
  const vadaScaled = calculateScaledNutrition(vadaCalc, 1, "piece");
  assert.equal(vadaScaled.gramsEquivalent, 120);
  assert.equal(vadaScaled.calories_kcal, 329.4);
  assert.equal(vadaScaled.sat_fat_g, null, "Null satFat must remain null after scaling");

  const paniCalc = resolveCalculatedRecipeForClass("pani_puri");
  assert.ok(paniCalc);
  assert.equal(inferGramEquivalent(1, "plate", paniCalc), 180);
  const paniScaled = calculateScaledNutrition(paniCalc, 1, "plate");
  assert.equal(paniScaled.calories_kcal, 232.4);

  const manualZero = calculateCustomNutrition({ calories_kcal: 0, protein_g: "" }, "per_100", 150, "g");
  assert.equal(manualZero.calories_kcal, 0);
  assert.equal(manualZero.protein_g, null);

  // Verify NOVA prediction helper still functions independently
  const nova = await predictNovaFromIngredients(
    "Sugar, Palm Oil, Emulsifier E322",
    async () => ({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ nova_group: 4 })
    }),
    "http://localhost:8000"
  );
  assert.equal(nova.ok, true);
  assert.equal(nova.novaGroup, 4);

  // Verify UI integrations & preservation across FoodRecognitionScreen, FoodDetailsScreen, HistoryAndDiaryScreen, App.js
  const recSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  const detSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodDetailsScreen.js"), "utf8");
  const histSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "HistoryAndDiaryScreen.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");

  assert.match(recSrc, /AUTO NUTRITION LOOKUP/);
  assert.match(recSrc, /InAppFoodCameraModal/);
  assert.match(detSrc, /Calculated Recipe Estimate \(Needs Verification\)/);
  assert.match(detSrc, /onOpenManualFood/);
  assert.match(histSrc, /Calculated Estimate \(Needs Review\)/);
  assert.match(histSrc, /editDiaryEntry|onUpdateDiaryEntry/);
  assert.match(appSrc, /getUnifiedOfflineFoodsCount/);
  assert.match(appSrc, /NutriScanLogo/);
  for (const navLabel of ["Home", "Scan", "Daily Nutrition", "Profile"]) {
    assert.ok(appSrc.includes(`>${navLabel}<`), `Bottom nav must keep ${navLabel}`);
  }
});
