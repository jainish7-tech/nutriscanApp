
import pandas as pd
from pathlib import Path

folder = Path("dataset/processed")

files = [
    folder / "indian_food_database_100g_v1.csv",
    folder / "indian_food_database_100ml_v1.csv"
]

for file in files:
    df = pd.read_csv(file)

    print("\n" + "=" * 55)
    print("FILE:", file.name)
    print("=" * 55)

    print("\nNOVA label status:")
    print(df["nova_label_status"].value_counts().to_string())

    print("\nNOVA group distribution:")
    print(
        df["nova_group"]
        .value_counts(dropna=False)
        .sort_index()
        .to_string()
    )

    print("\nNOVA labels by source and record type:")
    print(
        pd.crosstab(
            [df["dataset_source"], df["record_type"]],
            df["nova_label_status"]
        ).to_string()
    )

    # Traditional foods and recipes must remain unlabelled.
    traditional = df[
        df["record_type"].isin(
            ["traditional_food", "recipe"]
        )
    ]

    incorrectly_labeled = traditional[
        traditional["nova_group"].notna()
    ]

    print(
        "\nTraditional/recipe records with NOVA labels:",
        len(incorrectly_labeled)
    )

print("\nNOVA LABEL AUDIT COMPLETED")
