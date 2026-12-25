
import pandas as pd
from pathlib import Path

folder = Path("dataset/processed")

for basis, filename in [
    ("100g", "indian_food_database_100g_v1.csv"),
    ("100ml", "indian_food_database_100ml_v1.csv")
]:
    df = pd.read_csv(folder / filename)

    df["energy_kcal"] = pd.to_numeric(
        df["energy_kcal"], errors="coerce"
    )

    flagged = df[df["energy_kcal"] > 900]

    print("\n" + "=" * 55)
    print("ENERGY OUTLIERS:", basis.upper())
    print("=" * 55)

    if flagged.empty:
        print("No outliers found.")
    else:
        columns = [
            "dataset_source",
            "source_record_id",
            "food_name",
            "nutrition_basis",
            "energy_kcal",
            "fat_g",
            "carbohydrates_g",
            "protein_g"
        ]

        print(flagged[columns].to_string(index=False))

print("\nINSPECTION COMPLETED")
print("No original files were modified.")
