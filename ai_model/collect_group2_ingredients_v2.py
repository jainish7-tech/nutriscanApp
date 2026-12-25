
import pandas as pd
import requests
import time
import os

queue_file = "dataset/processed/packsense_group2_lookup_queue_v1.csv"
output_file = "dataset/processed/packsense_group2_ingredients_v2.csv"

queue = pd.read_csv(queue_file, dtype={"code": str})

if os.path.exists(output_file):
    results = pd.read_csv(output_file, dtype={"code": str})
    completed = set(results["code"].fillna("").astype(str))
else:
    results = pd.DataFrame(columns=[
        "code", "product_name", "nova_group",
        "ingredients_text", "off_product_name",
        "lookup_status"
    ])
    completed = set()

session = requests.Session()
session.headers.update({
    "User-Agent": "NutriScanAcademicProject/1.0"
})

print("Queue:", len(queue))
print("Already completed:", len(completed))

for _, row in queue.iterrows():

    code = str(row["code"]).strip()

    if not code or code in completed:
        continue

    record = {
        "code": code,
        "product_name": row["product_name"],
        "nova_group": row["nova_group"],
        "ingredients_text": "",
        "off_product_name": "",
        "lookup_status": "no_usable_ingredients"
    }

    try:
        response = session.get(
            f"https://world.openfoodfacts.org/api/v3/product/{code}",
            params={
                "fields": "code,product_name,ingredients_text"
            },
            timeout=30
        )

        if response.status_code == 429:
            print("Rate limited. Waiting 60 seconds...")
            time.sleep(60)
            response = session.get(
                f"https://world.openfoodfacts.org/api/v3/product/{code}",
                params={
                    "fields": "code,product_name,ingredients_text"
                },
                timeout=30
            )

        response.raise_for_status()
        data = response.json()

        product = data.get("product", {})
        ingredients = str(
            product.get("ingredients_text") or ""
        ).strip()

        record["off_product_name"] = (
            product.get("product_name") or ""
        )

        if ingredients:
            record["ingredients_text"] = ingredients
            record["lookup_status"] = "ingredients_found"

    except Exception as error:
        print("Error for", code, ":", error)
        record["lookup_status"] = "request_error"

    results = pd.concat(
        [results, pd.DataFrame([record])],
        ignore_index=True
    )

    completed.add(code)

    if len(completed) % 10 == 0:
        results.to_csv(output_file, index=False)
        print("Saved progress:", len(completed))

    time.sleep(5)

results.to_csv(output_file, index=False)

print("\n========== GROUP 2 V2 COLLECTION ==========")
print("Total records:", len(results))
print("\nLookup status:")
print(results["lookup_status"].value_counts())

print("\nSaved:", output_file)
print("Original files and model were NOT modified.")
