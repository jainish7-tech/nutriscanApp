
import pandas as pd
from pathlib import Path

PROCESSED = Path("dataset/processed")
REPORTS = Path("dataset/reports")

REPORTS.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------
# 1. LOAD SOURCE FILES
# --------------------------------------------------

indb = pd.read_csv(
    PROCESSED / "indian_food_nutrition_v2.csv"
)

pack_100g = pd.read_csv(
    PROCESSED / "packsense_as_sold_100g_v2.csv"
)

pack_100ml = pd.read_csv(
    PROCESSED / "packsense_as_sold_100ml_v2.csv"
)

scope = pd.read_csv(
    REPORTS / "packsense_scope_final_review_v1.csv",
    dtype={"code": str}
)

# Normalize barcode/code values for matching.
scope["code"] = scope["code"].fillna("").str.strip()

# Keep all 14 flagged products out of the clean database
# until their scope decisions are verified.
review_codes = set(scope["code"]) - {""}

pack_100g["code"] = pack_100g["code"].astype(str).str.strip()
pack_100ml["code"] = pack_100ml["code"].astype(str).str.strip()

holdout_100g = pack_100g[
    pack_100g["code"].isin(review_codes)
].copy()

holdout_100ml = pack_100ml[
    pack_100ml["code"].isin(review_codes)
].copy()

pack_100g = pack_100g[
    ~pack_100g["code"].isin(review_codes)
].copy()

pack_100ml = pack_100ml[
    ~pack_100ml["code"].isin(review_codes)
].copy()

# --------------------------------------------------
# 2. STANDARD DATABASE COLUMNS
# --------------------------------------------------

columns = [
    "dataset_source",
    "source_record_id",
    "food_name",
    "brand",
    "record_type",
    "nutrition_basis",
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
    "sodium_mg",
    "nova_group",
    "nova_label_status",
    "data_status",
]

# --------------------------------------------------
# 3. CONVERT INDB RECORDS
# --------------------------------------------------

indb_out = pd.DataFrame(index=indb.index)

indb_out["dataset_source"] = "Anuvaad INDB 2024.11"
indb_out["source_record_id"] = indb["food_code"]
indb_out["food_name"] = indb["food_name"]
indb_out["brand"] = ""
indb_out["record_type"] = indb["primarysource"].map(
    lambda x: "recipe" if x == "open_source_recipes" else "traditional_food"
)
indb_out["nutrition_basis"] = "per_100g"

indb_out["energy_kcal"] = indb["energy_kcal"]
indb_out["fat_g"] = indb["fat_g"]

# Convert saturated fat from mg to g.
indb_out["saturated_fat_g"] = indb["sfa_mg"] / 1000

indb_out["carbohydrates_g"] = indb["carb_g"]

# Free sugars are NOT the same as total sugars.
indb_out["sugars_g"] = pd.NA
indb_out["free_sugars_g"] = indb["freesugar_g"]

indb_out["fiber_g"] = indb["fibre_g"]
indb_out["protein_g"] = indb["protein_g"]

indb_out["salt_g"] = pd.NA
indb_out["sodium_g"] = pd.NA
indb_out["sodium_mg"] = indb["sodium_mg"]

indb_out["nova_group"] = pd.NA
indb_out["nova_label_status"] = "not_labeled"
indb_out["data_status"] = "nutrition_ready"

indb_out = indb_out[columns]

# --------------------------------------------------
# 4. CONVERT PACKSENSE RECORDS
# --------------------------------------------------

def convert_packsense(df, basis):
    result = pd.DataFrame(index=df.index)

    result["dataset_source"] = "PackSense India"
    result["source_record_id"] = df["code"]
    result["food_name"] = df["product_name"]
    result["brand"] = df["brands"]
    result["record_type"] = "packaged_product"
    result["nutrition_basis"] = basis

    result["energy_kcal"] = df["energy_kcal"]
    result["fat_g"] = df["fat"]
    result["saturated_fat_g"] = df["saturated_fat"]
    result["carbohydrates_g"] = df["carbohydrates"]
    result["sugars_g"] = df["sugars"]
    result["free_sugars_g"] = pd.NA
    result["fiber_g"] = df["fiber"]
    result["protein_g"] = df["proteins"]
    result["salt_g"] = df["salt"]
    result["sodium_g"] = df["sodium"]
    result["sodium_mg"] = pd.NA

    result["nova_group"] = df["nova_group"]
    result["nova_label_status"] = (
        df["nova_group"].notna()
        .map({True: "labeled", False: "not_labeled"})
    )
    result["data_status"] = "nutrition_ready"

    return result[columns]


pack_100g_out = convert_packsense(
    pack_100g, "per_100g"
)

pack_100ml_out = convert_packsense(
    pack_100ml, "per_100ml"
)

# --------------------------------------------------
# 5. COMBINE WITHOUT MIXING NUTRITION BASES
# --------------------------------------------------

database_100g = pd.concat(
    [indb_out, pack_100g_out],
    ignore_index=True
)

database_100ml = pack_100ml_out.copy()

# --------------------------------------------------
# 6. SAVE VERSIONED OUTPUTS
# --------------------------------------------------

file_100g = PROCESSED / "indian_food_database_100g_v1.csv"
file_100ml = PROCESSED / "indian_food_database_100ml_v1.csv"
file_holdout = REPORTS / "packsense_scope_holdout_v1.csv"
file_report = REPORTS / "indian_food_database_build_report_v1.txt"

database_100g.to_csv(file_100g, index=False)
database_100ml.to_csv(file_100ml, index=False)

holdout = pd.concat(
    [holdout_100g, holdout_100ml],
    ignore_index=True
)

holdout.to_csv(file_holdout, index=False)

# --------------------------------------------------
# 7. CREATE BUILD REPORT
# --------------------------------------------------

report = [
    "NUTRISCAN INDIAN FOOD DATABASE BUILD REPORT",
    "=" * 48,
    "",
    f"INDB source records: {len(indb)}",
    f"PackSense 100g source records: {len(pack_100g) + len(holdout_100g)}",
    f"PackSense 100ml source records: {len(pack_100ml) + len(holdout_100ml)}",
    "",
    f"Combined 100g database: {len(database_100g)}",
    f"Combined 100ml database: {len(database_100ml)}",
    f"PackSense records held for scope review: {len(holdout)}",
    "",
    "NOVA labels were preserved only where supplied.",
    "INDB records were not assigned invented NOVA labels.",
    "100g and 100ml nutrition records remain separate.",
    "Original source files were not modified.",
    "",
    f"100g output: {file_100g}",
    f"100ml output: {file_100ml}",
    f"Scope holdout: {file_holdout}",
]

file_report.write_text("\n".join(report), encoding="utf-8")

print("\nINDIAN FOOD DATABASE BUILD COMPLETED")
print("------------------------------------")
print("INDB records:", len(indb))
print("Combined 100g records:", len(database_100g))
print("Combined 100ml records:", len(database_100ml))
print("Records held for review:", len(holdout))
print("\nFiles saved:")
print(file_100g)
print(file_100ml)
print(file_holdout)
print(file_report)
print("\nOriginal datasets and AI model were NOT modified.")
