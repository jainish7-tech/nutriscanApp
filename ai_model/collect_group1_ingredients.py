
import pandas as pd
import requests
import time
from pathlib import Path

SOURCE = Path("dataset/processed/packsense_group1_lookup_queue_v1.csv")
OUTPUT = Path("dataset/processed/packsense_group1_ingredients_v1.csv")

BATCH_SIZE = 100
DELAY_SECONDS = 5
MAX_RETRIES = 3

session = requests.Session()
session.headers.update({
    "User-Agent": "NutriScanResearch/1.0 (educational food database project)"
})

# Load queue
queue = pd.read_csv(SOURCE, dtype={"code": str})
queue["code"] = queue["code"].str.strip()

# Load previous progress if the script was run before
if OUTPUT.exists():
    results = pd.read_csv(OUTPUT, dtype={"code": str})
    completed = set(
        results.loc[
            results["lookup_status"].isin(
                ["ingredients_found", "no_usable_ingredients"]
            ),
            "code"
        ].dropna().str.strip()
    )
else:
    results = pd.DataFrame()
    completed = set()

pending = queue[~queue["code"].isin(completed)].copy()
batch = pending.head(BATCH_SIZE)

print("\n========== GROUP 1 INGREDIENT COLLECTION ==========")
print("Total products in queue:", len(queue))
print("Already completed:", len(completed))
print("Remaining products:", len(pending))
print("This batch:", len(batch))

for number, (_, row) in enumerate(batch.iterrows(), start=1):
    barcode = str(row["code"]).strip()

    result = row.to_dict()
    result["ingredients_text"] = ""
    result["off_product_name"] = ""
    result["lookup_status"] = "http_error"

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            url = (
                "https://world.openfoodfacts.org/api/v3/product/"
                + barcode
            )

            response = session.get(
                url,
                params={
                    "fields": "code,product_name,ingredients_text"
                },
                timeout=30
            )

            if response.status_code == 429:
                print("Rate limit reached. Waiting 60 seconds...")
                time.sleep(60)
                continue

            if response.status_code != 200:
                result["lookup_status"] = (
                    f"http_{response.status_code}"
                )
                break

            data = response.json()
            product = data.get("product") or {}

            ingredients = product.get("ingredients_text") or ""
            product_name = product.get("product_name") or ""

            result["ingredients_text"] = ingredients
            result["off_product_name"] = product_name

            if str(ingredients).strip():
                result["lookup_status"] = "ingredients_found"
            else:
                result["lookup_status"] = "no_usable_ingredients"

            break

        except requests.RequestException as error:
            result["lookup_status"] = "http_error"
            print(f"Request error for {barcode}: {error}")

            if attempt < MAX_RETRIES:
                time.sleep(10)

        except ValueError:
            result["lookup_status"] = "invalid_json"
            break

    # Add result and save progress immediately
    results = pd.concat(
        [results, pd.DataFrame([result])],
        ignore_index=True
    )

    results.to_csv(OUTPUT, index=False)

    print(
        f"{number}/{len(batch)} | {barcode} | "
        f"{result['lookup_status']}"
    )

    time.sleep(DELAY_SECONDS)

# Final batch summary
print("\n========== BATCH SUMMARY ==========")
print("Processed in this batch:", len(batch))
print("Total saved records:", len(results))

print("\nLookup status:")
print(results["lookup_status"].value_counts())

print("\nSaved:", OUTPUT)
print("Original dataset and model were NOT modified.")

