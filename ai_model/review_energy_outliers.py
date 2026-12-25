
import pandas as pd
from pathlib import Path

folder = Path("dataset/processed")
reports = Path("dataset/reports")
reports.mkdir(parents=True, exist_ok=True)

files = [
    folder / "indian_food_database_100g_v1.csv",
    folder / "indian_food_database_100ml_v1.csv"
]

reviews = []

for file in files:
    df = pd.read_csv(file)

    df["energy_kcal"] = pd.to_numeric(
        df["energy_kcal"], errors="coerce"
    )

    flagged = df[df["energy_kcal"] > 900].copy()

    for _, row in flagged.iterrows():

        name = str(row["food_name"]).lower()

        if "ghee" in name or "oil" in name:
            decision = "plausible_high_energy_keep"
        else:
            decision = "manual_source_verification"

        reviews.append({
            "food_name": row["food_name"],
            "source_record_id": row["source_record_id"],
            "dataset_source": row["dataset_source"],
            "nutrition_basis": row["nutrition_basis"],
            "energy_kcal": row["energy_kcal"],
            "fat_g": row["fat_g"],
            "review_decision": decision,
            "review_status": "pending"
        })

result = pd.DataFrame(reviews)

output = reports / "energy_outlier_review_v1.csv"
result.to_csv(output, index=False)

print("ENERGY OUTLIER REVIEW CREATED")
print("--------------------------------")
print("Records:", len(result))
print("\nReview decisions:")
print(result["review_decision"].value_counts().to_string())
print("\nSaved:", output)
print("Original database files were NOT modified.")
