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
import {
  FOOD_CLASS_NUTRITION_MAP_V1,
  FOOD_CLASS_NUTRITION_MAP_VERSION,
  getFoodClassResolutionRule,
  getRecommendedSearchQueryForClass,
  isValidClassNutritionCandidate
} from "../src/utils/foodClassNutritionMap.v1.js";
import { resolveNutritionForFoodClass } from "../src/services/foodRecognitionService.js";
import { normalizeIndianFoodItem, searchLocalIndianFoods } from "../src/utils/indianFoodSearch.js";
import { calculateScaledNutrition, inferGramEquivalent } from "../src/utils/nutritionCalculator.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const CORE_DB_PATH = path.join(APP_ROOT, "src", "data", "indianFoodsCore.json");
const BUNDLED_ONNX_PATH = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);

const EXPECTED_CORE_DB_SHA256 = "b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987";
const EXPECTED_ONNX_SHA256 = "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719";

const coreRaw = fs.readFileSync(CORE_DB_PATH, "utf8");
const coreDb = JSON.parse(coreRaw);
const offlineSearch = async (opts) => ({ source: "offline", ...searchLocalIndianFoods(coreDb, opts) });

test("Stage 2.49.1 (1): Original 1,014-record DB, schema, model hashes & thresholds remain unchanged", () => {
  const dbSha = crypto.createHash("sha256").update(coreRaw).digest("hex");
  assert.equal(dbSha, EXPECTED_CORE_DB_SHA256);
  assert.equal(coreDb.length, 1014);
  assert.equal(Object.keys(coreDb[0]).length, 35);

  const onnxSha = crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX_PATH)).digest("hex");
  assert.equal(onnxSha, EXPECTED_ONNX_SHA256);

  assert.equal(LOW_CONFIDENCE_THRESHOLD, 0.6);
  assert.equal(AMBIGUOUS_MARGIN_THRESHOLD, 0.15);
  assert.equal(BLUR_VARIANCE_THRESHOLD, 45.0);
  assert.equal(MODEL_CLASSES.length, 15);
  assert.equal(FOOD_CLASS_NUTRITION_MAP_VERSION, "stage2_49_1.v1");
  assert.deepEqual(Object.keys(FOOD_CLASS_NUTRITION_MAP_V1), MODEL_CLASSES.map((c) => c.key));
});

test("Stage 2.49.1 (2): All 15 recognition classes resolve accurately or return safe manual guidance offline", async () => {
  const expectedMatched = {
    biryani: "INDB_ASC123",
    chole_bhature: "INDB_ASC143",
    samosa: "INDB_BFP431",
    dal: "INDB_ASC155",
    dhokla: "INDB_ASC474",
    dosa: "INDB_ASC146",
    poha: "INDB_BFP044",
    gulab_jamun: "INDB_ASC348",
    naan: "INDB_ASC142",
    pakora: "INDB_ASC354",
    paneer_dish: "INDB_ASC195",
    pav_bhaji: "INDB_OSR112"
  };

  for (const [classKey, expectedId] of Object.entries(expectedMatched)) {
    const res = await resolveNutritionForFoodClass(classKey, offlineSearch);
    assert.equal(res.found, true, `${classKey} must resolve in offline DB`);
    assert.equal(res.food.id, expectedId, `${classKey} matched unexpected record ${res.food?.name}`);
    assert.equal(res.manualRecommended, false);
    assert.equal(res.mappingVersion, "stage2_49_1.v1");
  }

  const choleRes = await resolveNutritionForFoodClass("chole_bhature", offlineSearch);
  assert.equal(choleRes.resolutionStatus, "partial_match");
  assert.equal(choleRes.isPartialComposite, true);

  for (const missingKey of ["jalebi", "pani_puri", "vada_pav"]) {
    const res = await resolveNutritionForFoodClass(missingKey, offlineSearch);
    assert.equal(res.found, false, `${missingKey} must NOT invent an offline match`);
    assert.equal(res.food, null);
    assert.equal(res.resolutionStatus, "unresolved_manual");
    assert.equal(res.manualRecommended, true);
    assert.ok(res.recommendedSearchQuery.length > 0);
    assert.ok(res.message.toLowerCase().includes("manually"));
  }
});

test("Stage 2.49.1 (3): Misleading items (Moong dal halwa, Fish pakora, spice mixes) are rejected even if returned by search", async () => {
  const dalRule = getFoodClassResolutionRule("dal");
  const halwaItem = normalizeIndianFoodItem(coreDb.find((r) => r.id === "INDB_ASC299"));
  const mixedDalItem = normalizeIndianFoodItem(coreDb.find((r) => r.id === "INDB_ASC155"));
  assert.equal(halwaItem.name, "Moong dal halwa");
  assert.equal(isValidClassNutritionCandidate(halwaItem, dalRule), false);
  assert.equal(isValidClassNutritionCandidate(mixedDalItem, dalRule), true);

  const dalAdversarial = await resolveNutritionForFoodClass("dal", async () => ({
    source: "mock",
    results: [halwaItem]
  }));
  assert.equal(dalAdversarial.found, false);
  assert.equal(dalAdversarial.resolutionStatus, "unresolved_manual");

  const pakoraRule = getFoodClassResolutionRule("pakora");
  const fishPakora = normalizeIndianFoodItem(coreDb.find((r) => r.id === "INDB_BFP421"));
  const vegPakora = normalizeIndianFoodItem(coreDb.find((r) => r.id === "INDB_ASC354"));
  assert.equal(fishPakora.name, "Fish pakora/pakoda");
  assert.equal(isValidClassNutritionCandidate(fishPakora, pakoraRule), false);
  assert.equal(isValidClassNutritionCandidate(vegPakora, pakoraRule), true);

  const pakoraAdversarial = await resolveNutritionForFoodClass("pakora", async () => ({
    source: "mock",
    results: [fishPakora]
  }));
  assert.equal(pakoraAdversarial.found, false);
  assert.equal(pakoraAdversarial.resolutionStatus, "unresolved_manual");

  // Online Pani Puri simulation: spice mix masala rows must be ignored in favor of actual dish row
  const onlinePaniPuri = await resolveNutritionForFoodClass("pani_puri", async () => ({
    source: "server",
    results: [
      normalizeIndianFoodItem({
        record_id: "PACK1",
        food_name: "Badshah Pani Puri Masala 50g",
        food_category: "Chutneys, Pickles & Condiments",
        dietary_type: "unverified",
        energy_kcal: 8.0
      }),
      normalizeIndianFoodItem({
        record_id: "PACK2",
        food_name: "pani puri",
        food_category: "Breads & Rotis",
        dietary_type: "vegetarian",
        energy_kcal: 270.0,
        protein_g: 4.0,
        carbohydrates_g: 59.0,
        fat_g: 2.0
      })
    ]
  }));
  assert.equal(onlinePaniPuri.found, true);
  assert.equal(onlinePaniPuri.food.id, "PACK2");
  assert.equal(onlinePaniPuri.food.kcal, 270.0);

  // Unknown class fallback stays clean
  const unknownRes = await resolveNutritionForFoodClass("unknown_dish", offlineSearch);
  assert.equal(unknownRes.found, false);
  assert.equal(unknownRes.food, null);
  assert.equal(unknownRes.resolutionStatus, "unresolved_manual");
});

test("Stage 2.49.1 (4): Serving-size and macro scaling use exact unchanged DB values and preserve manual search", async () => {
  const dalRes = await resolveNutritionForFoodClass("dal", offlineSearch);
  const dal100 = calculateScaledNutrition(dalRes.food, 100, "g");
  assert.equal(dal100.calories_kcal, 61.9);
  assert.equal(dal100.protein_g, 2.5);
  assert.equal(dal100.carbs_g, 5.8);
  assert.equal(dal100.fat_g, 3.1);
  assert.equal(dal100.fiber_g, 1.6);
  assert.equal(dal100.sodium_mg, 141.4);

  const bowlEq = inferGramEquivalent(1, "bowl", dalRes.food);
  assert.equal(bowlEq, 297.9);
  const dalBowl = calculateScaledNutrition(dalRes.food, 1, "bowl");
  assert.equal(dalBowl.calories_kcal, 184.4);

  const pakoraRes = await resolveNutritionForFoodClass("pakora", offlineSearch);
  const pakora100 = calculateScaledNutrition(pakoraRes.food, 100, "g");
  assert.equal(pakora100.calories_kcal, 673.8);
  assert.equal(pakora100.protein_g, 1.9);
  assert.equal(pakora100.carbs_g, 5.1);
  assert.equal(pakora100.fat_g, 71.9);

  const dosaRes = await resolveNutritionForFoodClass("dosa", offlineSearch);
  const dosaServing = calculateScaledNutrition(dosaRes.food, 1, "serving");
  assert.equal(dosaServing.gramsEquivalent, 150);
  assert.equal(dosaServing.calories_kcal, 246.9);

  // Manual database search MUST still allow direct user queries for Moong dal halwa / Fish pakora
  assert.ok(searchLocalIndianFoods(coreDb, { q: "Moong dal halwa" }).results.some((r) => r.id === "INDB_ASC299"));
  assert.ok(searchLocalIndianFoods(coreDb, { q: "Fish pakora" }).results.some((r) => r.id === "INDB_BFP421"));

  // Recommended Search DB query helper & FoodRecognitionScreen wiring
  assert.equal(getRecommendedSearchQueryForClass("dal"), "Mixed dal");
  assert.equal(getRecommendedSearchQueryForClass("pakora"), "Mixed vegetable pakora");
  const screenSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  assert.match(screenSrc, /getRecommendedSearchQueryForClass/);
  assert.match(screenSrc, /match\.recommendedSearchQuery/);
  assert.match(screenSrc, /match\.message/);
});
