
import pandas as pd
import requests
import time
import os

source = "dataset/processed/packsense_as_sold_100g_v2.csv"
previous = "dataset/processed/packsense_ingredient_sample_100_v2.csv"

df = pd.read_csv(source, dtype={"code": str})
old = pd.read_csv(previous, dtype={"code": str})

df = df[
    df["code"].notna()
    & df["nova_group"].isin([1, 2, 3, 4])
].drop_duplicates(subset=["code"])

# Exclude the previous 100 products
tested_codes = set(old["code"].astype(str))
df = df[~df["code"].astype(str).isin(tested_codes)]

sample = df.sample(n=min(200, len(df)), random_state=123)

results = []

session = requests.Session()
session.headers.update({
    "User-Agent": "NutriScanAcademicProject/1.0"
})

output = "dataset/processed/packsense_ingredient_sample_200_v1.csv"

for number, (_, row) in enumerate(sample.iterrows(), start=1):

    code = str(row["code"]).strip()

    result = {
        "code": code,
        "product_name": row["product_name"],
        "nova_group": row["nova_group"],
        "ingredients_text": "",
        "off_product_name": "",
        "lookup_status": "not_checked"
    }

    try:
        url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json"

        response = session.get(
            url,
            params={"fields": "code,product_name,ingredients_text"},
            timeout=20
        )

        if response.status_code == 429:
            print("Rate limited. Waiting 60 seconds...")
            time.sleep(60)

            response = session.get(
                url,
                params={"fields": "code,product_name,ingredients_text"},
                timeout=20
            )

        if response.status_code == 429:
            print("Rate limit continues. Stopping.")
            result["lookup_status"] = "error"
            results.append(result)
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
        print("Error:", code, error)
        result["lookup_status"] = "error"

    results.append(result)

    if number % 10 == 0:
        pd.DataFrame(results).to_csv(output, index=False)
        print("Progress:", number, "/", len(sample))

    time.sleep(5)

pd.DataFrame(results).to_csv(output, index=False)

print("\n========== 200 PRODUCT TEST ==========")
print(pd.DataFrame(results)["lookup_status"].value_counts())
print("\nSaved:", output)
print("Original datasets and model were not modified.")
