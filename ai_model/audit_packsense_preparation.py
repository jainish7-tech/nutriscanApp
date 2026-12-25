
import pandas as pd
from pathlib import Path

files = {
    "100g": Path("dataset/processed/packsense_nutrition_100g_v1.csv"),
    "100ml": Path("dataset/processed/packsense_nutrition_100ml_v1.csv")
}

for basis, path in files.items():
    df = pd.read_csv(path, encoding="utf-8-sig")

    print("\n" + "=" * 45)
    print("PACKSENSE", basis, "AUDIT")
    print("=" * 45)

    print("Total records:", len(df))

    print("\nPreparation status:")
    print(
        df["nutrition_preparation"]
        .fillna("missing")
        .value_counts()
        .to_string()
    )

    print("\nNOVA group distribution:")
    nova_counts = (
        df["nova_group"]
        .fillna("not_labeled")
        .astype(str)
        .value_counts()
    )

    print(nova_counts.to_string())

    important = [
        "energy_kcal", "fat", "saturated_fat",
        "carbohydrates", "sugars", "fiber",
        "proteins", "salt", "sodium"
    ]

    print("\nMissing nutrition values:")
    for col in important:
        print(f"{col}: {df[col].isna().sum()}")

    print("\nProduct examples:")
    print(
        df[["product_name", "nutrition_preparation",
            "nutrition_per", "nova_group"]]
        .head(5)
        .to_string(index=False)
    )

print("\nPREPARATION AUDIT COMPLETED")
print("Original datasets were NOT modified.")
