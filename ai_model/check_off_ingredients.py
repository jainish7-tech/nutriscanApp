
import pandas as pd
import requests
import time

# Load the new packaged food dataset
df = pd.read_csv(
    "dataset/processed/packsense_as_sold_100g_v2.csv"
)

# Select products with barcodes and NOVA labels
df = df[
    df["code"].notna()
    & df["nova_group"].notna()
].drop_duplicates(subset=["code"]).head(10)

print("Testing products:", len(df))
print("-" * 50)

found = 0

for _, row in df.iterrows():
    code = str(row["code"]).strip()

    try:
        url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json"

        response = requests.get(
            url,
            params={"fields": "code,product_name,ingredients_text"},
            timeout=20,
            headers={"User-Agent": "NutriScanAcademicProject/1.0"}
        )

        data = response.json()
        product = data.get("product", {})
        ingredients = product.get("ingredients_text", "")

        if data.get("status") == 1 and ingredients:
            found += 1
            print("FOUND:", product.get("product_name", code))
            print("Ingredients:", ingredients[:200])
        else:
            print("NOT FOUND:", code)

    except Exception as error:
        print("ERROR:", code, error)

    time.sleep(1)

print("-" * 50)
print("Products with ingredients:", found, "out of", len(df))
