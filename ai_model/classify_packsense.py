
import pandas as pd
from pathlib import Path

SOURCE = Path("dataset/raw_sources/packsense_india_raw.csv")
OUT = Path("dataset/processed")

OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(SOURCE, encoding="utf-8-sig")

nutrients = [
    "energy_kcal", "fat", "saturated_fat",
    "carbohydrates", "sugars", "fiber",
    "proteins", "salt", "sodium"
]

for col in nutrients:
    df[col] = pd.to_numeric(df[col], errors="coerce")

def classify(row):
    reasons = []

    name = row["product_name"]
    basis = str(row["nutrition_per"]).strip().lower()

    has_name = pd.notna(name) and str(name).strip() != ""
    valid_basis = basis in ["100g", "100ml"]

    # Check impossible nutrient quantities
    for col in [
        "fat", "saturated_fat", "carbohydrates",
        "sugars", "fiber", "proteins", "salt", "sodium"
    ]:
        value = row[col]

        if pd.notna(value) and (value < 0 or value > 100):
            reasons.append(f"Check {col}: {value}")

    # Check energy
    energy = row["energy_kcal"]
    if pd.notna(energy) and (energy < 0 or energy > 950):
        reasons.append(f"Check energy: {energy}")

    # Check nutrient relationships
    fat = row["fat"]
    saturated = row["saturated_fat"]

    if pd.notna(fat) and pd.notna(saturated):
        if saturated > fat + 0.5:
            reasons.append("Saturated fat exceeds total fat")

    carbs = row["carbohydrates"]
    sugars = row["sugars"]

    if pd.notna(carbs) and pd.notna(sugars):
        if sugars > carbs + 1:
            reasons.append("Sugars exceed carbohydrates")

    has_nutrition = row[nutrients].notna().any()

    if reasons:
        return "needs_review", " | ".join(reasons)

    if has_name and valid_basis and has_nutrition:
        return "nutrition_ready", ""

    if has_name:
        return "catalogue_only", "Incomplete nutrition or unknown basis"

    return "missing_name", "Product name missing"

results = df.apply(classify, axis=1)

df["data_status"] = [x[0] for x in results]
df["review_reason"] = [x[1] for x in results]

# Save separate datasets
df[df["data_status"] == "nutrition_ready"].to_csv(
    OUT / "packsense_nutrition_ready.csv", index=False
)

df[df["data_status"] == "catalogue_only"].to_csv(
    OUT / "packsense_catalogue_only.csv", index=False
)

df[df["data_status"] == "needs_review"].to_csv(
    OUT / "packsense_needs_review.csv", index=False
)

df[df["data_status"] == "missing_name"].to_csv(
    OUT / "packsense_missing_name.csv", index=False
)

print("\nPACKSENSE CLASSIFICATION COMPLETED")
print("-----------------------------------")
print(df["data_status"].value_counts().to_string())
print("\nTotal records:", len(df))
print("Original CSV was NOT modified.")
print("Output folder:", OUT)
