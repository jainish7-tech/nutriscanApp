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
import { auditAllActiveModelClasses } from "../src/utils/foodClassNutritionMap.v1.js";
import { normalizeIndianFoodItem, searchLocalIndianFoods } from "../src/utils/indianFoodSearch.js";
import {
  calculateCustomNutrition,
  calculateScaledNutrition,
  inferGramEquivalent
} from "../src/utils/nutritionCalculator.js";
import {
  resolveNutritionForFoodClass,
  resolveRecognitionExtensionForClass
} from "../src/services/foodRecognitionService.js";
import extensionJsRecords from "../src/data/indianFoodsRecognitionExtension.v1.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const CORE_DB_PATH = path.join(APP_ROOT, "src", "data", "indianFoodsCore.json");
const EXT_JSON_PATH = path.join(APP_ROOT, "src", "data", "indianFoodsRecognitionExtension.v1.json");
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
const extJson = JSON.parse(fs.readFileSync(EXT_JSON_PATH, "utf8"));
const activeClassMapping = JSON.parse(fs.readFileSync(CLASS_MAP_PATH, "utf8"));

const offlineSearch = async (opts) => ({ source: "offline", ...searchLocalIndianFoods(coreDb, opts) });

test("Stage 2.49.9 (1): Extension JSON & JS mirror match, IDs are unique, and Core DB / AI / NOVA artifacts remain unmodified", () => {
  assert.deepEqual(extensionJsRecords, extJson);

  const ids = extJson.map((r) => r.id);
  assert.equal(new Set(ids).size, ids.length, "Extension food IDs must be unique");
  const coreIds = new Set(coreDb.map((r) => r.id));
  for (const id of ids) {
    assert.equal(coreIds.has(id), false, `Extension ID ${id} collides with core DB`);
  }

  // Original 1,014-record database & ONNX model / active 15-class mapping must remain unchanged
  assert.equal(
    crypto.createHash("sha256").update(coreRaw).digest("hex"),
    "b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987"
  );
  assert.equal(coreDb.length, 1014);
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

test("Stage 2.49.9 (2): Complete audit covers all 15 active model classes cleanly without false nutrition-complete claims", () => {
  const audit = auditAllActiveModelClasses({
    modelClasses: MODEL_CLASSES,
    coreRecords: coreDb,
    extensionRecords: extJson
  });

  assert.equal(audit.totalClasses, 15);
  assert.equal(audit.entries.length, 15);
  // 9 verified_core + 1 verified_extension (pav_bhaji) = 10 verified; 5 require verification (chole_bhature partial/calculated, poha[INDB_BFP044 flagged], jalebi, pani_puri, vada_pav)
  assert.equal(audit.verifiedCount, 10);
  assert.equal(audit.needsVerificationCount, 5);
  assert.equal(audit.allClassesNutritionVerified, false);

  const byKey = Object.fromEntries(audit.entries.map((e) => [e.classKey, e]));
  for (const key of ["vada_pav", "jalebi", "pani_puri"]) {
    assert.equal(byKey[key].primaryCoreMatch, null);
    assert.equal(byKey[key].hasVerifiedNutrition, false);
    assert.equal(byKey[key].extensionMatch.nutritionStatus, "needs_verification");
    assert.equal(byKey[key].extensionMatch.kcal, null, `${key} must not invent kcal`);
  }

  assert.equal(byKey.chole_bhature.auditStatus, "partial_core");
  assert.equal(byKey.chole_bhature.extensionMatch.dataQuality, "calculated_recipe_estimate");
  assert.equal(byKey.chole_bhature.extensionMatch.nutritionStatus, "needs_verification");

  assert.equal(byKey.pav_bhaji.auditStatus, "verified_extension");
  assert.equal(byKey.pav_bhaji.extensionMatch.id, "RECOG_EXT_PAV_BHAJI");
  assert.equal(byKey.pav_bhaji.extensionMatch.kcal, 96.5);
});

test("Stage 2.49.9 (3): Priority lookup order resolves verified Core -> verified Extension -> Search DB -> Manual Entry", async () => {
  // Priority 1: Verified core match (biryani -> INDB_ASC123)
  const biryani = await resolveNutritionForFoodClass("biryani", offlineSearch, { useExtension: true });
  assert.equal(biryani.found, true);
  assert.equal(biryani.food.id, "INDB_ASC123");
  assert.equal(biryani.resolutionStatus, "matched");

  // Priority 2: Verified extension match when Core entry is flagged needs_review (pav_bhaji -> RECOG_EXT_PAV_BHAJI)
  const pavBhaji = await resolveNutritionForFoodClass("pav_bhaji", offlineSearch, { useExtension: true });
  assert.equal(pavBhaji.found, true);
  assert.equal(pavBhaji.food.id, "RECOG_EXT_PAV_BHAJI");
  assert.equal(pavBhaji.resolutionStatus, "matched_extension");
  assert.equal(pavBhaji.source, "recognition_extension_v1");
  assert.equal(pavBhaji.food.kcal, 96.5);

  // Priority 4: Missing / needs_verification classes do NOT fake nutrition and supply manual entry + serving metadata
  for (const gapKey of ["vada_pav", "jalebi", "pani_puri"]) {
    const res = await resolveNutritionForFoodClass(gapKey, offlineSearch, { useExtension: true });
    assert.equal(res.found, false);
    assert.equal(res.food, null);
    assert.equal(res.manualRecommended, true);
    assert.equal(res.resolutionStatus, "unresolved_manual");
    assert.ok(res.extensionRecord);
    assert.equal(res.extensionRecord.nutritionStatus, "needs_verification");
    assert.equal(res.extensionRecord.kcal, null);
    assert.ok(Array.isArray(res.extensionRecord.servingOptions) && res.extensionRecord.servingOptions.length >= 2);
  }
});

test("Stage 2.49.9 (4): Serving-size math (nutrient per 100g * servingGrams / 100), missing-nutrition guard & Add Diary integration", () => {
  const pavExt = resolveRecognitionExtensionForClass("pav_bhaji", { verifiedOnly: true });
  assert.ok(pavExt);

  // 1 plate (581.3g) derived proportionally: nutrient per 100g * 581.3 / 100
  const plateGrams = inferGramEquivalent(1, "plate", pavExt);
  assert.equal(plateGrams, 581.3);
  const plateScaled = calculateScaledNutrition(pavExt, 1, "plate");
  assert.equal(plateScaled.gramsEquivalent, 581.3);
  assert.equal(plateScaled.calories_kcal, 561.0);
  assert.equal(plateScaled.protein_g, Math.round((2.66 * 581.3) / 100 * 10) / 10);
  assert.equal(plateScaled.carbs_g, Math.round((11.99 * 581.3) / 100 * 10) / 10);
  assert.equal(plateScaled.fat_g, Math.round((4.32 * 581.3) / 100 * 10) / 10);
  assert.equal(plateScaled.sugars_g, Math.round((2.06 * 581.3) / 100 * 10) / 10);

  // 1 serving (250g) from servingOptions
  const servingGrams = inferGramEquivalent(1, "serving", pavExt);
  assert.equal(servingGrams, 250);
  const servingScaled = calculateScaledNutrition(pavExt, 1, "serving");
  assert.equal(servingScaled.calories_kcal, 241.3);

  // Missing nutrition extension record (Vada Pav) must keep null values when scaled (never fabricate)
  const vadaExt = resolveRecognitionExtensionForClass("vada_pav", { verifiedOnly: false });
  assert.ok(vadaExt);
  assert.equal(inferGramEquivalent(1, "piece", vadaExt), 120);
  const vadaScaled = calculateScaledNutrition(vadaExt, 1, "piece");
  assert.equal(vadaScaled.gramsEquivalent, 120);
  assert.equal(vadaScaled.calories_kcal, null);
  assert.equal(vadaScaled.protein_g, null);

  // User manual nutrition entry via Add Diary custom helper (e.g., 1 piece Vada Pav user-entered per_100)
  const manualScaled = calculateCustomNutrition(
    { calories_kcal: 250, protein_g: 5, carbs_g: 35, fat_g: 10 },
    "per_100",
    120,
    "g"
  );
  assert.equal(manualScaled.calories_kcal, 300);
  assert.equal(manualScaled.protein_g, 6);

  // Verify FoodDetailsScreen & FoodRecognitionScreen Add Diary + editable food name contracts
  const detailsSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodDetailsScreen.js"), "utf8");
  const recSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "FoodRecognitionScreen.js"), "utf8");
  assert.match(detailsSrc, /customFoodName/);
  assert.match(detailsSrc, /food_name:\s*displayName/);
  assert.match(detailsSrc, /indianFood\?\.servingOptions/);
  assert.match(recSrc, /match\.extensionRecord\?\.servingDescription/);
  assert.match(recSrc, /onOpenManualEntry\(activeClassObj\.displayName\)/);
});
