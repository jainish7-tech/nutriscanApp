
import pandas as pd
from pathlib import Path

SOURCE = Path("dataset/raw_sources/Anuvaad_INDB_2024.11.xlsx")
OUTPUT = Path("dataset/processed")

OUTPUT.mkdir(parents=True, exist_ok=True)

# Read the original Excel file
df = pd.read_excel(SOURCE)

# Make a safe copy; never modify the original
clean = df.copy()

# Convert nutrient columns to numeric values
nutrient_columns = [
    col for col in clean.columns
    if col in [
        "energy_kj", "energy_kcal",
        "carb_g", "protein_g", "fat_g",
        "freesugar_g", "fibre_g",
        "sfa_mg", "mufa_mg", "pufa_mg",
        "cholesterol_mg", "calcium_mg",
        "phosphorus_mg", "magnesium_mg",
        "sodium_mg", "potassium_mg",
        "iron_mg", "copper_mg", "selenium_ug",
        "chromium_mg", "manganese_mg",
        "molybdenum_mg", "zinc_mg",
        "vita_ug", "vite_mg", "vitd2_ug",
        "vitd3_ug", "vitk1_ug", "vitk2_ug",
        "folate_ug", "vitb1_mg", "vitb2_mg",
        "vitb3_mg", "vitb5_mg", "vitb6_mg",
        "vitb7_ug", "vitb9_ug", "vitc_mg",
        "carotenoids_ug"
    ]
]

for col in nutrient_columns:
    clean[col] = pd.to_numeric(clean[col], errors="coerce")

# Add dataset information
clean["dataset_source"] = "Anuvaad INDB 2024.11"
clean["data_status"] = "nutrition_ready"

# Do not invent NOVA labels
clean["nova_label_status"] = "not_labeled"

# Preserve the source-reported nutrition basis.
# We have not independently confirmed its exact basis yet.
clean["nutrition_basis_status"] = "source_basis_not_yet_verified"

# Save the complete cleaned dataset
master_file = OUTPUT / "indian_food_nutrition.csv"
clean.to_csv(master_file, index=False, encoding="utf-8-sig")

# Save recipe-source records separately for easier access
recipes = clean[
    clean["primarysource"].astype(str).str.lower()
    == "open_source_recipes"
].copy()

recipes_file = OUTPUT / "indian_recipes_nutrition.csv"
recipes.to_csv(recipes_file, index=False, encoding="utf-8-sig")

print("\nINDIAN FOOD DATABASE CREATED")
print("--------------------------------")
print("Total records:", len(clean))
print("Recipe-source records:", len(recipes))
print("Other source records:", len(clean) - len(recipes))
print("Nutrient columns preserved:", len(nutrient_columns))
print("\nFiles created:")
print(master_file)
print(recipes_file)
print("\nOriginal Excel file was NOT modified.")
print("No NOVA labels were invented.")
