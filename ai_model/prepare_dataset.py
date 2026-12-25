
import requests
import pandas as pd
import json
import time
import random
from pathlib import Path

API_URL = "https://world.openfoodfacts.org/api/v2/search"

TOTAL_PAGES = 20
PAGE_SIZE = 100

DATASET = Path("dataset")
DATASET.mkdir(exist_ok=True)

RAW_FILE = DATASET / "raw_products.json"
PAGE_FILE = DATASET / "last_page.txt"
OUTPUT_FILE = DATASET / "food_data_new.csv"

FIELDS = [
    "code", "product_name", "brands", "countries",
    "ingredients_text", "nova_group", "nutriments"
]

headers = {
    "User-Agent": "NutriScanAI/1.0 (student project)"
}

# Load previously saved products
if RAW_FILE.exists():
    with open(RAW_FILE, encoding="utf-8") as file:
        all_products = json.load(file)
else:
    all_products = []

# Resume from the last successful page
if PAGE_FILE.exists():
    last_page = int(PAGE_FILE.read_text().strip())
else:
    last_page = 0

print("Previously saved products:", len(all_products))
print("Last successful page:", last_page)

for page in range(last_page + 1, TOTAL_PAGES + 1):

    print(f"\nCollecting page {page} of {TOTAL_PAGES}")

    params = {
        "countries_tags_en": "india",
        "page": page,
        "page_size": PAGE_SIZE,
        "fields": ",".join(FIELDS)
    }

    data = None

    for attempt in range(4):
        try:
            response = requests.get(
                API_URL,
                params=params,
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()
            break

        except requests.RequestException as error:
            print("Request failed:", error)

            if attempt == 3:
                print("Could not collect this page.")
                break

            wait = 30 * (2 ** attempt) + random.randint(1, 10)
            print(f"Waiting {wait} seconds...")
            time.sleep(wait)

    if data is None:
        print("Stopping safely. Run again later to resume.")
        break

    products = data.get("products", [])

    if not products:
        print("No more products found.")
        break

    all_products.extend(products)

    # Save products immediately
    with open(RAW_FILE, "w", encoding="utf-8") as file:
        json.dump(all_products, file, ensure_ascii=False)

    # Save successful page number
    PAGE_FILE.write_text(str(page))

    print("Received:", len(products))
    print("Total saved:", len(all_products))

    # Be gentle with the API
    time.sleep(15)

# Prepare clean CSV from saved raw data
clean_products = []
seen_codes = set()

for product in all_products:

    code = product.get("code")
    name = product.get("product_name")
    ingredients = product.get("ingredients_text")

    try:
        nova = int(product.get("nova_group"))
    except (TypeError, ValueError):
        continue

    if not code or not name or not ingredients:
        continue

    if nova not in [1, 2, 3, 4] or code in seen_codes:
        continue

    seen_codes.add(code)
    nutrition = product.get("nutriments") or {}

    def number(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    clean_products.append({
        "barcode": code,
        "product_name": name,
        "brand": product.get("brands"),
        "countries": product.get("countries"),
        "ingredients": ingredients,
        "energy_kcal_100g": number(
            nutrition.get("energy-kcal_100g")),
        "fat_100g": number(nutrition.get("fat_100g")),
        "saturated_fat_100g": number(
            nutrition.get("saturated-fat_100g")),
        "sugars_100g": number(
            nutrition.get("sugars_100g")),
        "salt_100g": number(
            nutrition.get("salt_100g")),
        "proteins_100g": number(
            nutrition.get("proteins_100g")),
        "carbohydrates_100g": number(
            nutrition.get("carbohydrates_100g")),
        "fiber_100g": number(
            nutrition.get("fiber_100g")),
        "nova_group": nova
    })

if clean_products:
    df = pd.DataFrame(clean_products)
    df.to_csv(OUTPUT_FILE, index=False)

    print("\nNEW DATASET SAVED!")
    print("Clean products:", len(df))
    print("File:", OUTPUT_FILE)

    print("\nNOVA distribution:")
    print(df["nova_group"].value_counts().sort_index())
else:
    print("\nNo clean products available yet.")
