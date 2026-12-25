
import pandas as pd
import requests
import time

source = "dataset/processed/packsense_as_sold_100g_v2.csv"

df = pd.read_csv(source, dtype={"code": str})

# Keep products with barcode and NOVA label
df = df[
    df["code"].notna()
    & df["nova_group"].isin([1, 2, 3, 4])
].copy()

df = df.drop_duplicates(subset=["code"])

# Random sample of up to 100 products
sample = df.sample(
    n=min(100, len(df)),
    random_state=42
)

results = []

session = requests.Session()
session.headers.update({
    "User-Agent": "NutriScanAcademicProject/1.0"
})

print("Testing:", len(sample), "products")

for number, (_, row) in enumerate(sample.iterrows(), start=1):

    code = str(row["code"]).strip()

    result = {
        "code": code,
        "product_name": row["product_name"],
        "nova_group": row["nova_group"],
        "ingredients_text": "",
        "off_product_name": "",
        "lookup_status": "not_found"
    }

    try:
        url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json"

        response = session.get(
            url,
            params={
                "fields": "code,product_name,ingredients_text"
            },
            timeout=20
        )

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

    except Exception as error:
        result["lookup_status"] = "error"
        print("Error:", code, error)

    results.append(result)

    if number % 10 == 0:
        print("Checked:", number, "/", len(sample))

    time.sleep(1)

output = "dataset/processed/packsense_ingredient_sample_100_v1.csv"

result_df = pd.DataFrame(results)
result_df.to_csv(output, index=False)

print("\n========== SAMPLE REPORT ==========")
print(result_df["lookup_status"].value_counts())
print("\nSaved:", output)
print("Original datasets and model were not modified.")
