
import pandas as pd

file = "dataset/reports/group2_ingredient_review_v1.csv"

df = pd.read_csv(file, dtype={"code": str})

short = df[
    df["quality_status"] == "short_ingredients_review"
].copy()

print("\n========== GROUP 2 SHORT INGREDIENT REVIEW ==========")
print("Total short records:", len(short))

for _, row in short.iterrows():
    print("\n--------------------------------")
    print("Product:", row["product_name"])
    print("Barcode:", row["code"])
    print("NOVA Group:", row["nova_group"])
    print("Ingredient length:", row["ingredient_length"])
    print("Ingredients:", row["ingredients_text"])

print("\n========== END OF REVIEW ==========")
