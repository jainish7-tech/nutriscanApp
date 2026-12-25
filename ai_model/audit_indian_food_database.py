
import pandas as pd
from pathlib import Path

folder = Path("dataset/processed")

files = {
    "100g": folder / "indian_food_database_100g_v1.csv",
    "100ml": folder / "indian_food_database_100ml_v1.csv"
}

nutrients = [
    "energy_kcal",
    "fat_g",
    "saturated_fat_g",
    "carbohydrates_g",
    "sugars_g",
    "free_sugars_g",
    "fiber_g",
    "protein_g",
    "salt_g",
    "sodium_g",
    "sodium_mg"
]

for basis, file in files.items():

    df = pd.read_csv(file)

    print("\n" + "=" * 50)
    print("DATABASE:", basis.upper())
    print("=" * 50)

    print("Total records:", len(df))
    print("Duplicate complete rows:", df.duplicated().sum())
    print("Missing food names:", df["food_name"].isna().sum())

    print("\nSource distribution:")
    print(df["dataset_source"].value_counts().to_string())

    print("\nRecord type distribution:")
    print(df["record_type"].value_counts().to_string())

    print("\nNOVA label distribution:")
    print(df["nova_label_status"].value_counts().to_string())

    print("\nMissing nutrient values:")
    print(df[nutrients].isna().sum().to_string())

    print("\nNegative nutrient values:")
    for col in nutrients:
        values = pd.to_numeric(df[col], errors="coerce")
        count = (values < 0).sum()
        if count:
            print(col, ":", count)

    print("\nSuspicious energy values above 900 kcal:")
    energy = pd.to_numeric(
        df["energy_kcal"], errors="coerce"
    )
    print((energy > 900).sum())

    print("\nNutrition basis distribution:")
    print(df["nutrition_basis"].value_counts().to_string())

print("\nDATABASE AUDIT COMPLETED")
