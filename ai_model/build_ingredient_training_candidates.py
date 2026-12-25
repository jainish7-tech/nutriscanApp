
import pandas as pd

# Load first sample candidates
first = pd.read_csv(
    "dataset/processed/packsense_ingredient_candidates_v1.csv",
    dtype={"code": str}
)

# Load second sample candidates
second = pd.read_csv(
    "dataset/processed/packsense_ingredient_sample_200_v1.csv",
    dtype={"code": str}
)

# Keep only records with usable ingredient text
second = second[
    (second["lookup_status"] == "ingredients_found")
    & (second["ingredients_text"].fillna("").str.len() >= 30)
].copy()

# Load manually reviewed short ingredients
reviewed = pd.read_csv(
    "dataset/processed/packsense_ingredient_reviewed_v1.csv",
    dtype={"code": str}
)

reviewed = reviewed[
    reviewed["manual_review_status"] == "candidate_after_manual_review"
].copy()

# Standardize columns
def prepare(df):
    return pd.DataFrame({
        "barcode": df["code"].astype(str),
        "product_name": df["product_name"],
        "ingredients": df["ingredients_text"],
        "nova_group": pd.to_numeric(df["nova_group"], errors="coerce"),
        "ingredient_source": "Open Food Facts",
    })

combined = pd.concat(
    [prepare(first), prepare(second), prepare(reviewed)],
    ignore_index=True
)

# Keep valid NOVA labels and non-empty ingredients
combined = combined[
    combined["nova_group"].isin([1, 2, 3, 4])
    & combined["ingredients"].fillna("").str.strip().ne("")
].copy()

# Avoid duplicate barcodes
combined = combined.drop_duplicates(
    subset=["barcode"],
    keep="first"
)

output = "dataset/processed/packsense_nova_candidates_v1.csv"

combined.to_csv(output, index=False)

print("\n========== CANDIDATE DATASET ==========")
print("Total unique products:", len(combined))

print("\nNOVA distribution:")
print(combined["nova_group"].value_counts().sort_index())

print("\nIngredient length:")
print(combined["ingredients"].str.len().describe())

print("\nSaved:", output)
print("Original training dataset and model were NOT modified.")
