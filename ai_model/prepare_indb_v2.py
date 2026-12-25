
import pandas as pd
from pathlib import Path

SOURCE = Path("dataset/raw_sources/Anuvaad_INDB_2024.11.xlsx")
OUTPUT = Path("dataset/processed")

OUTPUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(SOURCE)

# Add documented source information
df["dataset_source"] = "Anuvaad Indian Nutrient Databank 2024.11"
df["nutrition_basis"] = "per_100g"
df["serving_values_available"] = df["servings_unit"].notna()
df["nova_group"] = pd.NA
df["nova_label_status"] = "not_labeled"
df["data_status"] = "nutrition_ready"

# Preserve the original 1,014 records
df.to_csv(
    OUTPUT / "indian_food_nutrition_v2.csv",
    index=False,
    encoding="utf-8-sig"
)

# Keep the 148 blog-sourced recipes separately
blog_recipes = df[
    df["primarysource"].astype(str).str.lower()
    == "open_source_recipes"
].copy()

blog_recipes.to_csv(
    OUTPUT / "indian_blog_recipes_v2.csv",
    index=False,
    encoding="utf-8-sig"
)

print("\nINDB VERSION 2 CREATED")
print("----------------------")
print("Total records:", len(df))
print("Blog recipe records:", len(blog_recipes))
print("Nutrition basis: per 100g")
print("Original Excel file: unchanged")
print("Previous CSV files: unchanged")
print("\nCreated:")
print("dataset/processed/indian_food_nutrition_v2.csv")
print("dataset/processed/indian_blog_recipes_v2.csv")
