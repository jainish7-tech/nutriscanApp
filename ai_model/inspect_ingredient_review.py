
import pandas as pd

file = "dataset/reports/packsense_ingredient_manual_review_v1.csv"

df = pd.read_csv(file, dtype={"code": str})

print("\n========== MANUAL INGREDIENT REVIEW ==========")
print("Total products:", len(df))

columns = [
    "code",
    "product_name",
    "nova_group",
    "ingredients_text",
    "ingredient_length",
    "name_similarity"
]

available = [c for c in columns if c in df.columns]

print(df[available].to_string(index=False))

print("\nNOVA GROUP DISTRIBUTION:")
print(df["nova_group"].value_counts(dropna=False).sort_index())

print("\nSaved review file remains unchanged.")
