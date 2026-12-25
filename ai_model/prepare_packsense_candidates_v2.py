
import pandas as pd

source = "dataset/reports/packsense_candidate_audit_v1.csv"

df = pd.read_csv(source, dtype={"barcode": str})

# Remove products already present in the original training dataset
df = df[
    df["already_in_old_dataset"] == False
].copy()

# Keep review status visible
df["ingredient_quality_status"] = df["quality_status"]

df.loc[
    df["quality_status"] == "candidate",
    "ingredient_quality_status"
] = "candidate_basic_checks_passed"

df.loc[
    df["quality_status"] == "short_ingredients_review",
    "ingredient_quality_status"
] = "short_ingredients_provisionally_kept"

df.loc[
    df["quality_status"] == "long_ingredients_review",
    "ingredient_quality_status"
] = "long_ingredients_provisionally_kept"

# Record where the information came from
df["ingredient_source"] = "Open Food Facts"
df["nova_label_source"] = "PackSense dataset"

# Keep only useful columns
final = df[[
    "barcode",
    "product_name",
    "ingredients",
    "nova_group",
    "ingredient_length",
    "ingredient_quality_status",
    "ingredient_source",
    "nova_label_source"
]].copy()

output = "dataset/processed/packsense_nova_candidates_v2.csv"

final.to_csv(output, index=False)

print("\n========== CLEAN CANDIDATE DATASET V2 ==========")
print("Total products:", len(final))

print("\nIngredient quality:")
print(final["ingredient_quality_status"].value_counts())

print("\nNOVA distribution:")
print(final["nova_group"].value_counts().sort_index())

print("\nMissing ingredients:", final["ingredients"].isna().sum())
print("Duplicate barcodes:", final["barcode"].duplicated().sum())

print("\nSaved:", output)
print("Original training dataset and model were NOT modified.")
