import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  formatDietaryLabel,
  formatNutritionStatusLabel,
  formatRecordTypeLabel,
  hasEnergyMacroWarning,
  hasSaltSodiumWarning,
  normalizeIndianFoodItem,
  searchLocalIndianFoods
} from "../src/utils/indianFoodSearch.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const CORE_PATH = path.resolve(__dirname, "../src/data/indianFoodsCore.json");
const coreData = JSON.parse(fs.readFileSync(CORE_PATH, "utf-8"));

test("indianFoodsCore.json contains all 1,014 INDB records including 148 recipes", () => {
  assert.equal(coreData.length, 1014);
  const recipes = coreData.filter((r) => r.isRecipe === true);
  assert.equal(recipes.length, 148);
});

test("Bug 1 fix: Biryani search returns only actual biryani dishes, not Boiled rice", () => {
  const biryani = searchLocalIndianFoods(coreData, { q: "Biryani" });
  assert.equal(biryani.total, 2);
  for (const item of biryani.results) {
    assert.match(item.name.toLowerCase(), /biryani|biriyani/);
  }
});

test("Gujarati, Punjabi, South Indian, and spelling-variant searches remain accurate", () => {
  const gujarati = searchLocalIndianFoods(coreData, { q: "Dhokla", region: "Gujarati" });
  assert.ok(gujarati.total >= 5);
  assert.equal(gujarati.results[0].region, "Gujarati");

  const rajma = searchLocalIndianFoods(coreData, { q: "Rajma" });
  assert.ok(rajma.total >= 2);
  assert.ok(rajma.results.some((r) => r.name.toLowerCase().includes("rajmah")));

  const khichdi = searchLocalIndianFoods(coreData, { q: "Khichdi" });
  assert.ok(khichdi.total >= 5);

  const paneer = searchLocalIndianFoods(coreData, { q: "Paneer" });
  assert.ok(paneer.total >= 10);
});

test("Bug 4 fix: 7 ambiguous INDB stock/consomme/kebab records are unverified; Vegetarian egg kofta curry stays vegetarian", () => {
  for (const id of [
    "INDB_ASC068",
    "INDB_BFP059",
    "INDB_BFP062",
    "INDB_BFP066",
    "INDB_BFP067",
    "INDB_ASC237",
    "INDB_BFP198"
  ]) {
    const found = coreData.find((r) => r.id === id);
    assert.ok(found, `Missing ${id}`);
    assert.equal(found.dietaryType, "unverified", `${id} should be unverified`);
  }

  const vegCheck = searchLocalIndianFoods(coreData, { q: "Vegetarian egg kofta curry" });
  assert.equal(vegCheck.total, 1);
  assert.equal(vegCheck.results[0].dietaryType, "vegetarian");
});

test("Bug 5 fix: Nutrition verification statuses and inline sodium/energy warning helpers", () => {
  assert.equal(formatNutritionStatusLabel("verified"), "Verified");
  assert.equal(formatNutritionStatusLabel("unverified"), "Unverified");
  assert.equal(formatNutritionStatusLabel("needs_review"), "Needs Review");

  const lentilSoup = coreData.find((r) => r.id === "INDB_ASC080");
  assert.equal(lentilSoup.nutritionStatus, "needs_review");
  assert.equal(hasSaltSodiumWarning(lentilSoup.qualityFlags), true);
  assert.equal(hasEnergyMacroWarning("energy_macro_mismatch_gt_150"), true);

  const serverPack = normalizeIndianFoodItem({
    record_id: "PACK100G_8901774002509",
    source_record_id: "8901774002509",
    barcode: "8901774002509",
    dataset_source: "PackSense India",
    food_name: "Badshah Chicken Biryani Masala 100g",
    regional_cuisine: "North Indian",
    food_category: "Chutneys, Pickles & Condiments",
    dietary_type: "unverified",
    record_type: "packaged_product",
    nutrition_basis: "per_100g",
    nutrition_verification_status: "unverified",
    energy_kcal: 60,
    needs_review: false
  });

  assert.equal(serverPack.nutritionStatus, "unverified");
  assert.equal(formatDietaryLabel(serverPack.dietaryType), "Unverified");
  assert.equal(formatRecordTypeLabel(serverPack.recordType), "Packaged");
});
