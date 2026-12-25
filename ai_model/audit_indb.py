
import pandas as pd
from pathlib import Path

SOURCE = Path("dataset/raw_sources/Anuvaad_INDB_2024.11.xlsx")
REPORTS = Path("dataset/reports")

REPORTS.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(SOURCE)

# Main nutrient columns
nutrients = [
    "energy_kj", "energy_kcal",
    "carb_g", "protein_g", "fat_g",
    "freesugar_g", "fibre_g",
    "sfa_mg", "mufa_mg", "pufa_mg",
    "cholesterol_mg", "calcium_mg",
    "phosphorus_mg", "magnesium_mg",
    "sodium_mg", "potassium_mg",
    "iron_mg", "zinc_mg", "vitc_mg"
]

for col in nutrients:
    df[col] = pd.to_numeric(df[col], errors="coerce")

print("\n========== INDB DATA QUALITY AUDIT ==========")
print("Total records:", len(df))
print("Total columns:", len(df.columns))

print("\n1. MISSING IMPORTANT FIELDS")
for col in ["food_code", "food_name", "primarysource",
            "energy_kcal", "carb_g", "protein_g", "fat_g"]:
    print(f"{col}: {df[col].isna().sum()}")

print("\n2. DUPLICATES")
print("Duplicate food codes:", df["food_code"].duplicated().sum())
print("Duplicate food names:", df["food_name"].duplicated().sum())

print("\n3. SOURCE DISTRIBUTION")
print(df["primarysource"].value_counts(dropna=False).to_string())

print("\n4. NEGATIVE NUTRIENT VALUES")
negative_count = 0

for col in nutrients:
    count = (df[col] < 0).sum()
    if count:
        print(f"{col}: {count}")
        negative_count += count

if negative_count == 0:
    print("No negative values found.")

print("\n5. UNUSUAL VALUES TO REVIEW")

review = pd.Series(False, index=df.index)

# Energy above 950 kcal is unusual for a per-100g food record.
review |= df["energy_kcal"] > 950

# Macronutrients are in grams. Flag unusually high individual values.
for col in ["carb_g", "protein_g", "fat_g",
            "freesugar_g", "fibre_g"]:
    review |= df[col] > 100

# Negative values
for col in nutrients:
    review |= df[col] < 0

flagged = df[review].copy()

print("Records flagged:", len(flagged))

print("\n6. NUTRITION SUMMARY")
print(df[
    ["energy_kcal", "carb_g", "protein_g",
     "fat_g", "freesugar_g", "fibre_g"]
].describe().round(2).to_string())

print("\n7. FIRST 15 FOOD RECORDS")
print(
    df[["food_code", "food_name", "primarysource",
        "energy_kcal", "carb_g", "protein_g", "fat_g"]]
    .head(15).to_string(index=False)
)

# Save review records separately
flagged.to_csv(
    REPORTS / "indb_flagged_rows.csv",
    index=False
)

# Save text report
with open(REPORTS / "indb_audit_summary.txt", "w", encoding="utf-8") as f:
    f.write("INDB DATA QUALITY AUDIT\n")
    f.write("=======================\n")
    f.write(f"Total records: {len(df)}\n")
    f.write(f"Flagged records: {len(flagged)}\n")
    f.write(f"Duplicate food codes: {df['food_code'].duplicated().sum()}\n")
    f.write(f"Duplicate food names: {df['food_name'].duplicated().sum()}\n\n")
    f.write("SOURCE DISTRIBUTION\n")
    f.write(df["primarysource"].value_counts(dropna=False).to_string())
    f.write("\n\nNUTRITION SUMMARY\n")
    f.write(
        df[["energy_kcal", "carb_g", "protein_g",
            "fat_g", "freesugar_g", "fibre_g"]]
        .describe().round(2).to_string()
    )

print("\nAUDIT COMPLETED")
print("Original Excel file was NOT modified.")
print("Reports saved in:", REPORTS)
