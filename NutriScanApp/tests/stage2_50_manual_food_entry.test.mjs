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
  buildCustomFoodDiaryPayload,
  buildCustomFoodLibraryPayload,
  buildSelectedFoodDiaryPayload,
  calculateCustomNutrition,
  calculateScaledNutrition,
  computeLocalDashboardSummary,
  inferGramEquivalent,
  isDuplicateFavorite,
  mapCustomFoodToSearchRecord,
  rescaleDiaryEntryForServing,
  validateManualFoodInput
} from "../src/utils/nutritionCalculator.js";
import {
  getBaseDatabaseRecordCount,
  getUnifiedOfflineFoodsCount,
  searchIndianFoods
} from "../src/services/indianFoodService.js";
import { predictNovaFromIngredients } from "../src/services/foodApi.js";
import {
  addCustomFood,
  addDiaryEntry,
  addFavoriteFood,
  deleteDiaryEntry,
  editCustomFood,
  editDiaryEntry,
  fetchCustomFoods,
  fetchDiaryEntries,
  fetchFavoriteFoods,
  loadLocalFoodImages,
  removeFavoriteFood,
  saveLocalFoodImage
} from "../src/services/userApi.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");
const CORE_DB_PATH = path.join(APP_ROOT, "src", "data", "indianFoodsCore.json");
const BUNDLED_ONNX_PATH = path.join(
  APP_ROOT,
  "assets",
  "models",
  "food_recognition_v2_mobilenetv3",
  "food_recognition_v2_mobilenetv3.onnx"
);

const failingFetch = async () => {
  throw new Error("Network offline");
};

test("Stage 2.50 (1-2): Search all 8,773 unified records with partial/alias queries & select food for scaling", async () => {
  assert.equal(getBaseDatabaseRecordCount(), 8768);
  assert.equal(getUnifiedOfflineFoodsCount(), 8773);

  // Partial & alias search
  const partialRes = await searchIndianFoods({ q: "masala dos" }, failingFetch, "http://127.0.0.1:9");
  assert.equal(partialRes.source, "offline");
  assert.ok(partialRes.results.some((r) => r.id === "INDB_ASC146"));

  const aliasRes = await searchIndianFoods({ q: "golgappa" }, failingFetch, "http://127.0.0.1:9");
  assert.ok(aliasRes.results.some((r) => r.id === "RECOG_CALC_PANI_PURI"));

  const selectedFood = partialRes.results.find((r) => r.id === "INDB_ASC146");
  const diaryPayload = buildSelectedFoodDiaryPayload({
    selectedFood,
    mealType: "breakfast",
    consumedDate: "2026-12-08",
    consumedTime: "08:30",
    quantityValue: 1,
    quantityUnit: "plate",
    customServingGrams: 180
  });
  assert.equal(diaryPayload.entry_source, "indian_db_manual");
  assert.equal(diaryPayload.nutrition_source_type, "verified_database");
  assert.equal(diaryPayload.grams_equivalent, 180);
  assert.equal(diaryPayload.calories_kcal, Math.round(selectedFood.kcal * 1.8 * 10) / 10);
});

test("Stage 2.50 (3-6): Manual & Custom food creation, required/optional validation & searchable custom records", () => {
  // 5. Required validation rejects empty name, blank required macros, non-numeric strings, <=0 weight
  assert.equal(
    validateManualFoodInput({ foodName: "   ", calories: 200, protein: 5, carbs: 20, fat: 8 }).valid,
    false
  );
  assert.equal(
    validateManualFoodInput({ foodName: "Test Dish", calories: "", protein: 5, carbs: 20, fat: 8 }).valid,
    false
  );
  assert.equal(
    validateManualFoodInput({ foodName: "Test Dish", calories: 200, protein: -1, carbs: 20, fat: 8 }).valid,
    false
  );
  assert.equal(
    validateManualFoodInput({ foodName: "Test Dish", calories: 200, protein: 5, carbs: 20, fat: "abc" }).valid,
    false
  );
  assert.equal(
    validateManualFoodInput({ foodName: "Test Dish", calories: 200, protein: 5, carbs: 20, fat: 8, servingWeightGrams: 0 }).valid,
    false
  );

  // 6. Zero is valid and preserved as 0; empty optional nutrients remain null (never 0)
  const validZeroAndOpt = validateManualFoodInput({
    foodName: "Steamed Rice Cake",
    calories: "0",
    protein: "0",
    carbs: "18",
    fat: "0",
    fiber: "",
    sugars: "",
    sodium: "120",
    servingWeightGrams: 100
  });
  assert.equal(validZeroAndOpt.valid, true);
  assert.equal(validZeroAndOpt.parsed.calories_kcal, 0);
  assert.equal(validZeroAndOpt.parsed.protein_g, 0);
  assert.equal(validZeroAndOpt.parsed.fat_g, 0);
  assert.equal(validZeroAndOpt.parsed.fiber_g, null);
  assert.equal(validZeroAndOpt.parsed.sugars_g, null);
  assert.equal(validZeroAndOpt.parsed.sodium_mg, 120);

  // 3. Manual diary payload marked user_entered_estimate (never verified)
  const manualDiary = buildCustomFoodDiaryPayload({
    customKind: "food",
    entryMode: "per_100",
    customName: "Homemade Moong Cheela",
    customCategory: "Breakfast",
    parsedCustomRaw: { calories_kcal: 190, protein_g: 9.5, carbs_g: 24, fat_g: 5.5, fiber_g: 4.2, sugars_g: null },
    mealType: "breakfast",
    consumedDate: "2026-12-08",
    quantityValue: 1,
    quantityUnit: "piece",
    customServingGrams: null
  });
  assert.equal(manualDiary.entry_source, "custom_manual");
  assert.equal(manualDiary.nutrition_source_type, "user_entered_estimate");
  assert.equal(manualDiary.grams_equivalent, 80); // 1 piece default 80g * 0.8
  assert.equal(manualDiary.calories_kcal, 152);
  assert.equal(manualDiary.sugars_g, null);

  // 4. Custom food library record maps into unified search cleanly with source "user_entered"
  const libPayload = buildCustomFoodLibraryPayload({
    customKind: "food",
    entryMode: "per_100",
    customName: "Millet Khichdi",
    customBrand: "Home Kitchen",
    customCategory: "Rice & Khichdi",
    parsedCustomRaw: { calories_kcal: 140, protein_g: 5, carbs_g: 22, fat_g: 3, fiber_g: 3.5 },
    quantityValue: 100,
    quantityUnit: "g"
  });
  const searchable = mapCustomFoodToSearchRecord({ id: 91, ...libPayload });
  assert.equal(searchable.source, "user_entered");
  assert.equal(searchable.nutritionStatus, "user_entered");
  assert.equal(searchable.dataQuality, "user_entered");
  const customSearchHit = searchLocalIndianFoods([searchable], { q: "millet", dedupe: false });
  assert.equal(customSearchHit.results.length, 1);
  assert.equal(customSearchHit.results[0].name, "Millet Khichdi");
});

test("Stage 2.50 (7): Serving-size calculator computes 100g, piece, bowl, plate & custom grams accurately", () => {
  const sampleItem = {
    id: "TEST_ITEM",
    name: "Test Poha",
    kcal: 200,
    protein: 5,
    carbs: 35,
    fat: 4,
    fiber: 3,
    sugars: null,
    satFat: 0.8,
    sodiumMg: 250
  };
  assert.equal(inferGramEquivalent(100, "g", sampleItem), 100);
  assert.equal(inferGramEquivalent(1, "piece", sampleItem), 80);
  assert.equal(inferGramEquivalent(1, "bowl", sampleItem), 200);
  assert.equal(inferGramEquivalent(1, "plate", sampleItem), 300);

  // Override weight per serving (never assume all bowls/plates have identical weights)
  const customBowlScaled = calculateScaledNutrition(sampleItem, 1, "bowl", 240);
  assert.equal(customBowlScaled.gramsEquivalent, 240);
  assert.equal(customBowlScaled.calories_kcal, 480); // 200 * 240 / 100
  assert.equal(customBowlScaled.protein_g, 12);
  assert.equal(customBowlScaled.fiber_g, 7.2);
  assert.equal(customBowlScaled.sugars_g, null);

  const customCalc = calculateCustomNutrition({ calories_kcal: 250, protein_g: 8, carbs_g: 30, fat_g: 10 }, "per_100", 1, "g", 135);
  assert.equal(customCalc.gramsEquivalent, 135);
  assert.equal(customCalc.calories_kcal, 337.5);
});

test("Stage 2.50 (8-14): Full Daily Nutrition persistence, edit/delete lifecycle, totals, Favorites dedupe & local images", async () => {
  const dbState = { diary: [], custom: [], favorites: [], nextId: 1 };
  const mockFetch = async (url, init = {}) => {
    const method = (init.method || "GET").toUpperCase();
    const body = init.body ? JSON.parse(init.body) : null;

    if (url.endsWith("/diary") && method === "POST") {
      const entry = { id: dbState.nextId++, ...body };
      dbState.diary.push(entry);
      return { ok: true, status: 201, text: async () => JSON.stringify({ created: true, entry }) };
    }
    if (url.includes("/diary/") && method === "PUT") {
      const id = Number(url.split("/").pop());
      const idx = dbState.diary.findIndex((e) => e.id === id);
      dbState.diary[idx] = { ...dbState.diary[idx], ...body };
      return { ok: true, status: 200, text: async () => JSON.stringify({ entry: dbState.diary[idx] }) };
    }
    if (url.includes("/diary/") && method === "DELETE") {
      const id = Number(url.split("/").pop());
      dbState.diary = dbState.diary.filter((e) => e.id !== id);
      return { ok: true, status: 200, text: async () => JSON.stringify({ deleted: true }) };
    }
    if (url.startsWith("http://localhost:8000/diary") && method === "GET") {
      return { ok: true, status: 200, text: async () => JSON.stringify({ entries: dbState.diary }) };
    }

    if (url.endsWith("/custom-foods") && method === "POST") {
      const item = { id: dbState.nextId++, ...body };
      dbState.custom.push(item);
      return { ok: true, status: 201, text: async () => JSON.stringify({ item }) };
    }
    if (url.includes("/custom-foods/") && method === "PUT") {
      const id = Number(url.split("/").pop());
      const idx = dbState.custom.findIndex((c) => c.id === id);
      dbState.custom[idx] = { ...dbState.custom[idx], ...body };
      return { ok: true, status: 200, text: async () => JSON.stringify({ item: dbState.custom[idx] }) };
    }
    if (url.endsWith("/custom-foods") && method === "GET") {
      return { ok: true, status: 200, text: async () => JSON.stringify({ items: dbState.custom }) };
    }

    if (url.endsWith("/favorites") && method === "POST") {
      const existing = dbState.favorites.find((f) => f.food_key === body.food_key);
      if (existing) {
        return { ok: true, status: 200, text: async () => JSON.stringify({ item: existing, created: false }) };
      }
      const item = { id: dbState.nextId++, ...body };
      dbState.favorites.push(item);
      return { ok: true, status: 201, text: async () => JSON.stringify({ item, created: true }) };
    }
    if (url.includes("/favorites/") && method === "DELETE") {
      const id = Number(url.split("/").pop());
      dbState.favorites = dbState.favorites.filter((f) => f.id !== id);
      return { ok: true, status: 200, text: async () => JSON.stringify({ deleted: true }) };
    }
    if (url.endsWith("/favorites") && method === "GET") {
      return { ok: true, status: 200, text: async () => JSON.stringify({ items: dbState.favorites }) };
    }

    throw new Error(`Unhandled ${method} ${url}`);
  };

  const opts = { fetchImpl: mockFetch, baseUrl: "http://localhost:8000" };
  const tok = "tok_stage2_50";

  // 4 & 8: Create & edit custom food, then add multiple meals to Daily Nutrition
  const cRes = await addCustomFood(
    tok,
    buildCustomFoodLibraryPayload({
      customName: "Ragi Dosa",
      customCategory: "Breakfast",
      entryMode: "per_100",
      parsedCustomRaw: { calories_kcal: 180, protein_g: 5.5, carbs_g: 32, fat_g: 3.2, fiber_g: 4.0 },
      quantityValue: 100,
      quantityUnit: "g"
    }),
    opts
  );
  await editCustomFood(tok, cRes.item.id, { calories_kcal: 185 }, opts);

  const d1 = await addDiaryEntry(
    tok,
    buildCustomFoodDiaryPayload({
      entryMode: "per_100",
      customName: "Ragi Dosa",
      parsedCustomRaw: { calories_kcal: 185, protein_g: 5.5, carbs_g: 32, fat_g: 3.2, fiber_g: 4.0 },
      mealType: "breakfast",
      consumedDate: "2026-12-08",
      quantityValue: 100,
      quantityUnit: "g"
    }),
    opts
  );
  await addDiaryEntry(
    tok,
    {
      entry_source: "indian_db_manual",
      nutrition_source_type: "verified_database",
      meal_type: "lunch",
      consumed_date: "2026-12-08",
      consumed_time: "13:00",
      food_name: "Mixed dal",
      quantity_value: 1,
      quantity_unit: "bowl",
      grams_equivalent: 297.9,
      calories_kcal: 184.4,
      protein_g: 7.5,
      carbs_g: 17.2,
      fat_g: 9.2,
      fiber_g: 4.8
    },
    opts
  );

  // 9. Edit diary entry serving size -> rescale proportionally
  const rescaled = rescaleDiaryEntryForServing(d1.entry, 1, "bowl"); // 100g -> 200g (2x)
  assert.equal(rescaled.grams_equivalent, 200);
  assert.equal(rescaled.calories_kcal, 370);
  assert.equal(rescaled.fiber_g, 8);
  await editDiaryEntry(tok, d1.entry.id, rescaled, opts);

  // 11. Daily Nutrition totals include Breakfast, Lunch, Dinner, Snacks + Fibre
  const reloadedDiary = await fetchDiaryEntries(tok, {}, opts);
  const summary = computeLocalDashboardSummary(reloadedDiary.entries, { daily_calorie_goal: 2000 }, "2026-12-08");
  assert.equal(summary.meals.breakfast.calories_kcal, 370);
  assert.equal(summary.meals.lunch.calories_kcal, 184.4);
  assert.equal(summary.meals.dinner.entry_count, 0);
  assert.equal(summary.totals.calories_kcal, 554.4);
  assert.equal(summary.totals.fiber_g, 12.8);

  // 10. Deleting a diary entry must NOT delete the custom food from library or database
  await deleteDiaryEntry(tok, d1.entry.id, opts);
  const customAfterDel = await fetchCustomFoods(tok, "", opts);
  assert.equal(customAfterDel.items.length, 1);
  assert.equal(customAfterDel.items[0].calories_kcal, 185);

  // 12 & 13. Favorite creation, duplicate prevention, and removal
  const favCand = {
    food_key: "indian_db:INDB_ASC155",
    source_type: "indian_db",
    database_record_id: "INDB_ASC155",
    food_name: "Mixed dal",
    calories_kcal: 61.9
  };
  await addFavoriteFood(tok, favCand, opts);
  assert.equal(isDuplicateFavorite((await fetchFavoriteFoods(tok, opts)).items, favCand), true);
  await removeFavoriteFood(tok, dbState.favorites[0].id, opts);
  assert.equal((await fetchFavoriteFoods(tok, opts)).items.length, 0);

  // 14. Optional local image persistence works offline via storage adapter
  const memStore = new Map();
  const mockStorage = {
    getItem: async (k) => (memStore.has(k) ? memStore.get(k) : null),
    setItem: async (k, v) => {
      memStore.set(k, v);
    }
  };
  await saveLocalFoodImage("custom_food:ragi dosa|home", "file:///tmp/ragi.jpg", mockStorage);
  const loadedImgs = await loadLocalFoodImages(mockStorage);
  assert.equal(loadedImgs["custom_food:ragi dosa|home"], "file:///tmp/ragi.jpg");
});

test("Stage 2.50 (15-16): Integrity of original 1,014 Core DB, 8,773 index, AI/NOVA & Daily Nutrition nav", async () => {
  const coreRaw = fs.readFileSync(CORE_DB_PATH, "utf8");
  assert.equal(
    crypto.createHash("sha256").update(coreRaw).digest("hex"),
    "b1586ca1d25c83a39bf85399aa61558c0b77b04f689f17b9ccb27b97037bf987"
  );
  assert.equal(JSON.parse(coreRaw).length, 1014);
  assert.equal(
    crypto.createHash("sha256").update(fs.readFileSync(BUNDLED_ONNX_PATH)).digest("hex"),
    "6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719"
  );
  assert.equal(MODEL_CLASSES.length, 15);
  assert.equal(LOW_CONFIDENCE_THRESHOLD, 0.6);
  assert.equal(AMBIGUOUS_MARGIN_THRESHOLD, 0.15);
  assert.equal(BLUR_VARIANCE_THRESHOLD, 45.0);

  const nova = await predictNovaFromIngredients(
    "Whole wheat flour, water, salt",
    async () => ({ ok: true, status: 200, text: async () => JSON.stringify({ nova_group: 1 }) }),
    "http://localhost:8000"
  );
  assert.equal(nova.ok, true);
  assert.equal(nova.novaGroup, 1);

  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const bottomNavBlock = appSrc.slice(appSrc.indexOf("{/* BOTTOM NAVIGATION */}"));
  assert.ok(bottomNavBlock.includes(">Home<"));
  assert.ok(bottomNavBlock.includes(">Scan<"));
  assert.ok(bottomNavBlock.includes(">Daily Nutrition<"));
  assert.ok(bottomNavBlock.includes(">Profile<"));
  assert.equal(bottomNavBlock.includes(">Diary<"), false, "Bottom nav must use 'Daily Nutrition', not 'Diary'");
  assert.match(appSrc, /NutriScanLogo/);

  const manualSrc = fs.readFileSync(path.join(APP_ROOT, "src", "screens", "ManualFoodEntryScreen.js"), "utf8");
  assert.match(manualSrc, /validateManualFoodInput/);
  assert.match(manualSrc, /user_entered/);
});
