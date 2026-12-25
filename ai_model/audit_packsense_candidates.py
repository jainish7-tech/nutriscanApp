
import pandas as pd

new_file = "dataset/processed/packsense_nova_candidates_v1.csv"
old_file = "dataset/nova_training_data.csv"

new = pd.read_csv(new_file, dtype={"barcode": str})
old = pd.read_csv(old_file, dtype={"barcode": str})

# Clean barcode values for comparison
new["barcode_clean"] = new["barcode"].fillna("").str.strip()
old["barcode_clean"] = old["barcode"].fillna("").str.strip()

# Find products already present in the old dataset
old_barcodes = set(old["barcode_clean"]) - {""}
new["already_in_old_dataset"] = new["barcode_clean"].isin(old_barcodes)

# Ingredient quality checks
new["ingredients"] = new["ingredients"].fillna("").astype(str).str.strip()
new["ingredient_length"] = new["ingredients"].str.len()

new["quality_status"] = "candidate"

new.loc[
    new["ingredients"].eq(""),
    "quality_status"
] = "no_ingredients"

new.loc[
    (new["ingredients"].ne("")) &
    (new["ingredient_length"] < 30),
    "quality_status"
] = "short_ingredients_review"

new.loc[
    new["ingredient_length"] > 1000,
    "quality_status"
] = "long_ingredients_review"

new.loc[
    new["already_in_old_dataset"],
    "quality_status"
] = "overlap_with_old_dataset"

# Summary
print("\n========== PACKSENSE CANDIDATE AUDIT ==========")
print("Total new products:", len(new))
print("Products overlapping old dataset:", new["already_in_old_dataset"].sum())

print("\nQuality status:")
print(new["quality_status"].value_counts())

print("\nNOVA distribution:")
print(new["nova_group"].value_counts().sort_index())

print("\nIngredient length:")
print(new["ingredient_length"].describe())

# Save review records separately
review = new[
    new["quality_status"] != "candidate"
].copy()

review_file = "dataset/reports/packsense_candidate_audit_review_v1.csv"
review.to_csv(review_file, index=False)

# Save full audit without changing the candidate source
audit_file = "dataset/reports/packsense_candidate_audit_v1.csv"
new.to_csv(audit_file, index=False)

print("\nReview file:", review_file)
print("Full audit:", audit_file)
print("\nOriginal dataset and model were NOT modified.")
