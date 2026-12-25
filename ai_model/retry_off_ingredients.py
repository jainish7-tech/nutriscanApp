
import pandas as pd
import requests
import time

source = "dataset/processed/packsense_ingredient_sample_100_v1.csv"

old = pd.read_csv(source, dtype={"code": str})

# Retry only failed requests
failed = old[old["lookup_status"] == "error"].copy()

print("Products to retry:", len(failed))

session = requests.Session()
session.headers.update({
    "User-Agent": "NutriScanAcademicProject/1.0 (educational use)"
})

updates = []

for number, (_, row) in enumerate(failed.iterrows(), start=1):

    code = str(row["code"]).strip()
    result = row.to_dict()

    print(f"\nChecking {number}/{len(failed)}: {code}")

    try:
        url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json"

        response = session.get(
            url,
            params={
                "fields": "code,product_name,ingredients_text"
            },
            timeout=20
        )

        # If rate limited, wait and retry only once
        if response.status_code == 429:
            print("Rate limited. Waiting 60 seconds...")
            time.sleep(60)

            response = session.get(
                url,
                params={
                    "fields": "code,product_name,ingredients_text"
                },
                timeout=20
            )

        if response.status_code == 429:
            print("Rate limit continues. Stopping safely.")
            break

        response.raise_for_status()

        data = response.json()

        if data.get("status") == 1:
            product = data.get("product", {})
            ingredients = product.get("ingredients_text", "")

            result["off_product_name"] = product.get(
                "product_name", ""
            )
            result["ingredients_text"] = ingredients

            if ingredients and len(ingredients.strip()) >= 10:
                result["lookup_status"] = "ingredients_found"
            else:
                result["lookup_status"] = "no_usable_ingredients"
        else:
            result["lookup_status"] = "not_found"

    except Exception as error:
        print("Request failed:", error)
        result["lookup_status"] = "error"

    updates.append(result)

    # Safe spacing between requests
    time.sleep(5)

# Combine old results with updated results
if updates:
    updated_df = pd.DataFrame(updates)

    old = old.set_index("code")
    updated_df = updated_df.set_index("code")

    old.update(updated_df)

    old = old.reset_index()

output = "dataset/processed/packsense_ingredient_sample_100_v2.csv"

old.to_csv(output, index=False)

print("\n========== RETRY REPORT ==========")
print(old["lookup_status"].value_counts())
print("\nSaved:", output)
print("Original v1 sample was not modified.")
print("Original dataset and AI model were not modified.")
