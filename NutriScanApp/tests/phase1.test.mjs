import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  createUnknownProduct,
  extractProductNutrition,
  formatNutritionValue,
  getNovaClassificationInfo,
  getUniqueProductImageUrls,
  parseNutritionNumber
} from "../src/utils/productHelpers.js";
import {
  fetchProductByBarcode,
  predictNovaFromIngredients
} from "../src/services/foodApi.js";

test("getUniqueProductImageUrls deduplicates identical and protocol-equivalent URLs", () => {
  const urls = getUniqueProductImageUrls({
    image_front_url: "https://images.openfoodfacts.org/images/1.jpg",
    image_url: "http://images.openfoodfacts.org/images/1.jpg",
    image_front_small_url: "https://images.openfoodfacts.org/images/1_small.jpg",
    selected_images: {
      front: {
        display: {
          en: "https://images.openfoodfacts.org/images/1.jpg",
          hi: "https://images.openfoodfacts.org/images/1_hi.jpg"
        }
      }
    }
  });

  assert.deepEqual(urls, [
    "https://images.openfoodfacts.org/images/1.jpg",
    "https://images.openfoodfacts.org/images/1_small.jpg",
    "https://images.openfoodfacts.org/images/1_hi.jpg"
  ]);
});

test("getUniqueProductImageUrls rejects invalid, empty, and missing image fields", () => {
  assert.deepEqual(getUniqueProductImageUrls(null), []);
  assert.deepEqual(
    getUniqueProductImageUrls({
      image_front_url: "   ",
      image_url: "not-a-url",
      image_front_small_url: null
    }),
    []
  );
});

test("parseNutritionNumber and formatNutritionValue handle zero, strings, and missing values", () => {
  assert.equal(parseNutritionNumber(0), 0);
  assert.equal(parseNutritionNumber("0"), 0);
  assert.equal(parseNutritionNumber("12.34"), 12.34);
  assert.equal(parseNutritionNumber(""), null);
  assert.equal(parseNutritionNumber(null), null);
  assert.equal(parseNutritionNumber(undefined), null);
  assert.equal(parseNutritionNumber(NaN), null);
  assert.equal(parseNutritionNumber(-5), null);

  assert.equal(formatNutritionValue(0, 1), "0");
  assert.equal(formatNutritionValue(12.345, 1), "12.3");
  assert.equal(formatNutritionValue(null, 1), "Not reported");
});

test("extractProductNutrition maps standard macros, salt from sodium, and kJ->kcal fallback", () => {
  const nutrition = extractProductNutrition({
    nutrition_data_per: "100g",
    serving_size: "30 g",
    nutriments: {
      "energy-kj_100g": 418.4,
      fat_100g: 0,
      "saturated-fat_100g": "1.2",
      carbohydrates_100g: 65.5,
      sugars_100g: 12.4,
      fiber_100g: 4.0,
      proteins_100g: 8.5,
      sodium_100g: 0.4
    }
  });

  assert.equal(nutrition.basisLabel, "100g");
  assert.equal(nutrition.servingSize, "30 g");
  assert.equal(Math.round(nutrition.energyKcal), 100);
  assert.equal(nutrition.fat, 0);
  assert.equal(nutrition.salt, 1);
  assert.equal(nutrition.hasAnyNutrition, true);
  assert.equal(nutrition.reportedCount, 8);

  const fatCard = nutrition.cards.find((c) => c.key === "fat");
  assert.equal(fatCard.displayValue, "0");
  assert.equal(fatCard.isMissing, false);
  assert.equal(fatCard.basisText, "g / 100g");
});

test("extractProductNutrition handles missing nutrition and 100ml basis cleanly", () => {
  const nutrition = extractProductNutrition({
    nutrition_data_per: "100ml",
    nutriments: {}
  });

  assert.equal(nutrition.basisLabel, "100ml");
  assert.equal(nutrition.hasAnyNutrition, false);
  assert.equal(nutrition.reportedCount, 0);
  for (const card of nutrition.cards) {
    assert.equal(card.isMissing, true);
    assert.equal(card.displayValue, "Not reported");
    assert.equal(card.basisText, "Unavailable");
  }
});

test("fetchProductByBarcode handles found, 404 not_found, and HTTP errors", async () => {
  const foundMock = async () => ({
    ok: true,
    status: 200,
    text: async () => JSON.stringify({
      status: "success",
      product: {
        code: "8901719134845",
        product_name: "Parle-G",
        nutriments: { "energy-kcal_100g": 448 }
      }
    })
  });

  const found = await fetchProductByBarcode("8901719134845", foundMock);
  assert.equal(found.status, "found");
  assert.equal(found.product.product_name, "Parle-G");

  const notFoundMock = async () => ({
    ok: false,
    status: 404,
    text: async () => JSON.stringify({ status: "failure" })
  });

  const missing = await fetchProductByBarcode("0000000000000", notFoundMock);
  assert.equal(missing.status, "not_found");
  assert.deepEqual(missing.product, createUnknownProduct("0000000000000"));

  const serverErrMock = async () => ({
    ok: false,
    status: 503,
    text: async () => "Service Unavailable"
  });

  await assert.rejects(
    () => fetchProductByBarcode("8901719134845", serverErrMock),
    /HTTP 503/
  );
});

test("predictNovaFromIngredients handles success, missing ingredients, and API failure", async () => {
  const emptyRes = await predictNovaFromIngredients("   ");
  assert.equal(emptyRes.ok, false);
  assert.equal(emptyRes.canRetry, false);

  const okRes = await predictNovaFromIngredients("Sugar, Palm oil", async () => ({
    ok: true,
    status: 200,
    text: async () => JSON.stringify({ nova_group: 4 })
  }));
  assert.equal(okRes.ok, true);
  assert.equal(okRes.novaGroup, 4);

  const failRes = await predictNovaFromIngredients("Wheat flour", async () => {
    throw new Error("Network request failed");
  });
  assert.equal(failRes.ok, false);
  assert.equal(failRes.canRetry, true);
  assert.match(failRes.error, /Network request failed/);
});

test("getNovaClassificationInfo maps NOVA 1..4 to human-readable labels and handles missing/invalid values", () => {
  assert.deepEqual(getNovaClassificationInfo(1), {
    available: true,
    group: 1,
    shortCode: "NOVA 1",
    label: "Minimally Processed",
    tone: "success"
  });
  assert.deepEqual(getNovaClassificationInfo(2), {
    available: true,
    group: 2,
    shortCode: "NOVA 2",
    label: "Culinary Ingredients",
    tone: "info"
  });
  assert.deepEqual(getNovaClassificationInfo(3), {
    available: true,
    group: 3,
    shortCode: "NOVA 3",
    label: "Processed Foods",
    tone: "warning"
  });
  assert.deepEqual(getNovaClassificationInfo(4), {
    available: true,
    group: 4,
    shortCode: "NOVA 4",
    label: "Ultra-Processed",
    tone: "danger"
  });

  // String digits coerce cleanly; invalid/missing values safely resolve to NOVA Unavailable
  assert.equal(getNovaClassificationInfo("4").label, "Ultra-Processed");
  for (const invalidVal of [null, undefined, "", "  ", 0, 5, -1, 2.5, true, false, "unknown"]) {
    const res = getNovaClassificationInfo(invalidVal);
    assert.equal(res.available, false);
    assert.equal(res.group, null);
    assert.equal(res.shortCode, null);
    assert.equal(res.label, "NOVA Unavailable");
    assert.equal(res.tone, "neutral");
  }
});

test("Barcode product details & scan history use human-readable NOVA labels without stale or number-only display", () => {
  const appRoot = path.resolve(import.meta.dirname, "..");
  const foodDetailsSrc = fs.readFileSync(path.join(appRoot, "src/screens/FoodDetailsScreen.js"), "utf8");
  const historySrc = fs.readFileSync(path.join(appRoot, "src/screens/HistoryAndDiaryScreen.js"), "utf8");

  assert.match(foodDetailsSrc, /getNovaClassificationInfo/);
  assert.match(foodDetailsSrc, /PROCESSING LEVEL/);
  assert.match(foodDetailsSrc, /Classification Unavailable/);
  assert.doesNotMatch(foodDetailsSrc, /label=\{novaGroup \? `NOVA \$\{novaGroup\}` : "NOVA Unavailable"\}/);

  assert.match(historySrc, /getNovaClassificationInfo/);
  assert.doesNotMatch(historySrc, /`  •  NOVA \$\{s\.nova_group\}`/);

  // Simulate scanning consecutive different products (NOVA 4 -> NOVA 1 -> missing NOVA)
  const scan1 = { aiNovaGroup: 4, product: { nova_group: 4 } };
  const scan2 = { aiNovaGroup: null, product: { nova_group: 1 } };
  const scan3 = { aiNovaGroup: null, product: { nova_group: null } };
  assert.equal(getNovaClassificationInfo(scan1.aiNovaGroup ?? scan1.product.nova_group).label, "Ultra-Processed");
  assert.equal(getNovaClassificationInfo(scan2.aiNovaGroup ?? scan2.product.nova_group).label, "Minimally Processed");
  assert.equal(getNovaClassificationInfo(scan3.aiNovaGroup ?? scan3.product.nova_group).available, false);
});
