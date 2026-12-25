
import pandas as pd
import requests
import time

file = "dataset/processed/packsense_group2_lookup_queue_v1.csv"
df = pd.read_csv(file, dtype={"code": str}).head(10)

session = requests.Session()
session.headers.update({
    "User-Agent": "NutriScanAcademicProject/1.0"
})

print("\n========== GROUP 2 API DIAGNOSTIC ==========")

for _, row in df.iterrows():

    code = str(row["code"]).strip()
    url = f"https://world.openfoodfacts.org/api/v3/product/{code}"

    try:
        response = session.get(
            url,
            params={
                "fields": "code,product_name,ingredients_text"
            },
            timeout=30
        )

        print("\n--------------------------------")
        print("Barcode:", code)
        print("PackSense name:", row["product_name"])
        print("HTTP status:", response.status_code)

        if response.status_code == 200:
            data = response.json()

            print("API product status:", data.get("status"))

            product = data.get("product", {})

            print("OFF product name:", product.get("product_name"))
            ingredients = product.get("ingredients_text") or ""

            print("Ingredient length:", len(ingredients))
            print("Ingredients:", str(ingredients)[:250])

        else:
            print("Response:", response.text[:200])

    except Exception as error:
        print("Error:", error)

    time.sleep(5)

print("\n========== DIAGNOSTIC COMPLETE ==========")
