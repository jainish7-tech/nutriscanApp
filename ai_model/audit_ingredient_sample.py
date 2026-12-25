
import pandas as pd
import re
from difflib import SequenceMatcher

file = "dataset/processed/packsense_ingredient_sample_100_v2.csv"

df = pd.read_csv(file, dtype={"code": str})

def clean_name(value):
    value = str(value).lower()
    value = re.sub(r"[^a-z0-9 ]", " ", value)
    return " ".join(value.split())

def compare_names(row):
    original = clean_name(row["product_name"])
    off_name = clean_name(row["off_product_name"])

    if not original or not off_name or original == "nan":
        return None

    return round(
        SequenceMatcher(None, original, off_name).ratio(),
        2
    )

df["ingredient_length"] = (
    df["ingredients_text"].fillna("").astype(str).str.len()
)

df["name_similarity"] = df.apply(compare_names, axis=1)

df["quality_status"] = "review"

df.loc[
    (df["lookup_status"] == "ingredients_found")
    & (df["ingredient_length"] >= 30)
    & (df["name_similarity"] >= 0.50),
    "quality_status"
] = "candidate"

df.loc[
    df["lookup_status"] != "ingredients_found",
    "quality_status"
] = "no_ingredients"

output = "dataset/reports/ingredient_sample_quality_audit_v1.csv"

df.to_csv(output, index=False)

print("\n========== INGREDIENT QUALITY AUDIT ==========")
print("Total products:", len(df))

print("\nQuality status:")
print(df["quality_status"].value_counts())

print("\nIngredient length:")
print(df["ingredient_length"].describe())

print("\nName similarity:")
print(df["name_similarity"].describe())

print("\nSaved:", output)
print("Original datasets and model were not modified.")
