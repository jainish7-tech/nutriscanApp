
import pandas as pd
from pathlib import Path

SOURCE = Path("dataset/raw_sources/packsense_india_raw.csv")
OUTPUT = Path("dataset/reports/packsense_flagged_rows.csv")
SUMMARY = Path("dataset/reports/packsense_review_summary.txt")

df = pd.read_csv(SOURCE, encoding="utf-8-sig")

# Convert nutrition columns to numbers
nutrients = [
    "energy_kcal", "fat", "saturated_fat",
    "carbohydrates", "sugars", "fiber",
    "proteins", "salt", "sodium"
]

for col in nutrients:
    df[col] = pd.to_numeric(df[col], errors="coerce")

flags = []

for index, row in df.iterrows():
    reasons = []

    basis = str(row["nutrition_per"]).strip().lower()

    # Missing nutrition basis
    if basis not in ["100g", "100ml"]:
        reasons.append("Unknown nutrition basis")

    # Impossible or suspicious nutrient quantities
    for col in [
        "fat", "saturated_fat", "carbohydrates",
        "sugars", "fiber", "proteins", "salt", "sodium"
    ]:
        value = row[col]

        if pd.notna(value) and value < 0:
            reasons.append(f"Negative {col}")

        if pd.notna(value) and value > 100:
            reasons.append(f"Suspicious {col}: {value}")

    # Energy check
    energy = row["energy_kcal"]
    if pd.notna(energy) and energy > 900:
        reasons.append(f"Suspicious energy_kcal: {energy}")

    # Saturated fat should not exceed total fat
    fat = row["fat"]
    saturated = row["saturated_fat"]

    if pd.notna(fat) and pd.notna(saturated):
        if saturated > fat + 0.5:
            reasons.append("Saturated fat exceeds total fat")

    # Sugars should not exceed carbohydrates substantially
    carbs = row["carbohydrates"]
    sugars = row["sugars"]

    if pd.notna(carbs) and pd.notna(sugars):
        if sugars > carbs + 1:
            reasons.append("Sugars exceed carbohydrates")

    # Missing product name (count only once)
    name = row["product_name"]
    if pd.isna(name) or str(name).strip() == "":
        reasons.append("Missing product name")

    # Invalid NOVA label
    nova = row["nova_group"]
    if pd.notna(nova) and nova not in [1, 2, 3, 4]:
        reasons.append("Invalid NOVA label")

    if reasons:
        record = row.to_dict()
        record["review_reasons"] = " | ".join(reasons)
        flags.append(record)

flagged = pd.DataFrame(flags)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
flagged.to_csv(OUTPUT, index=False)

summary = [
    "PACKSENSE REVIEW SUMMARY",
    "=" * 45,
    f"Total source records: {len(df)}",
    f"Flagged records: {len(flagged)}",
    f"Records without flags: {len(df) - len(flagged)}",
    "",
    "CORRECT PRODUCT NAME COUNTS",
    f"Missing names: {df['product_name'].isna().sum()}",
    f"Empty names: {(df['product_name'].fillna('').str.strip() == '').sum() - df['product_name'].isna().sum()}",
    "",
    "FLAG REASONS"
]

if not flagged.empty:
    reasons = flagged["review_reasons"].str.split(" | ").explode()
    summary.extend(reasons.value_counts().to_string().splitlines())

SUMMARY.write_text("\n".join(summary), encoding="utf-8")

print("\nPACKSENSE REVIEW COMPLETED!")
print("Total products:", len(df))
print("Flagged products:", len(flagged))
print("Clean candidates:", len(df) - len(flagged))
print("Flagged records:", OUTPUT)
print("Summary report:", SUMMARY)
print("\nOriginal dataset was NOT modified.")
