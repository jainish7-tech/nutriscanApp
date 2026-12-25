
import pandas as pd
import requests
import time
import os

queue_file = "dataset/processed/packsense_group2_lookup_queue_v1.csv"
output_file = "dataset/processed/packsense_group2_ingredients_v1.csv"

queue = pd.read_csv(queue_file, dtype={"code": str})

# Resume safely if an output file already exists
if os.path.exists(output_file):
    results = pd.read_csv(output_file, dtype={"code": str})
    completed = set(results["code"].fillna("").astype(str))
else:
    results = pd.DataFrame(columns=[
        "code", "product_name", "nova_group",
        "ingredients_text", "off_product_name", "lookup_status"
    ])
    completed = set()

session = requests.Session()
session.headers.update({
    "User-Agent": "NutriScanAcademicProject/1.0"
})

print("Total products in queue:", len(queue))
print("Already completed:", len(completed))

processed = 0

for _, row in queue.iterrows():

    code = str(row["code"]).strip()

    if not code or code in completed:
        continue

    url = f"https://world.openfoodfacts.org/api/v3/product/{code}"

    params = {
        "fields": "code,product_name,ingredients_text"
    }

    record = {
        "code": code,
        "product_name": row["product_name"],
        "nova_group": row["nova_group"],
        "ingredients_text": "",
        "off_product_name": "",
        "lookup_status": "no_usable_ingredients"
    }

    success = False

    for attempt in range(3):
        try:
            response = session.get(
                url,
                params=params,
                timeout=30
            )

            if response.status_code == 429:
                print("Rate limited. Waiting 60 seconds...")
                time.sleep(60)
                continue

            response.raise_for_status()
            data = response.json()

            if data.get("status") == 1:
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

            success = True
            break

        except requests.RequestException as error:
            print("Request error:", code, error)
            record["lookup_status"] = "request_error"
            time.sleep(10)

        except ValueError:
            print("Invalid API response:", code)
            record["lookup_status"] = "invalid_response"
            success = True
            break

    if not success:
        print("Could not complete lookup:", code)
        record["lookup_status"] = "request_error"

    results = pd.concat(
        [results, pd.DataFrame([record])],
        ignore_index=True
    )

    completed.add(code)
    processed += 1

    if processed % 10 == 0:
        results.to_csv(output_file, index=False)
        print(
            f"Progress: {len(completed)} records saved"
        )

    # Be gentle with the public API
    time.sleep(5)

    if record["lookup_status"] == "request_error":
        print("Stopping after request error. Progress saved.")
        break

results.to_csv(output_file, index=False)

print("\n========== GROUP 2 COLLECTION ==========")
print("Total saved:", len(results))
print("\nLookup status:")
print(results["lookup_status"].value_counts())
print("\nSaved:", output_file)
print("Original dataset and model were NOT modified.")
