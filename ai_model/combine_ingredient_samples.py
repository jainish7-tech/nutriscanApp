
import pandas as pd

file_100 = "dataset/processed/packsense_ingredient_sample_100_v2.csv"
file_200 = "dataset/processed/packsense_ingredient_sample_200_v1.csv"

df1 = pd.read_csv(file_100, dtype={"code": str})
df2 = pd.read_csv(file_200, dtype={"code": str})

df = pd.concat([df1, df2], ignore_index=True)

# Remove duplicate barcodes, if any
df = df.drop_duplicates(subset=["code"], keep="first").copy()

df["ingredients_text"] = (
    df["ingredients_text"].fillna("").astype(str).str.strip()
)

df["ingredient_length"] = df["ingredients_text"].str.len()

df["quality_status"] = "review"

df.loc[
    (df["lookup_status"] == "ingredients_found")
    & (df["ingredient_length"] >= 30),
    "quality_status"
] = "candidate"

df.loc[
    df["lookup_status"] != "ingredients_found",
    "quality_status"
] = "no_ingredients"

# Save all 300 sample records
all_file = "dataset/processed/packsense_ingredient_samples_combined_v1.csv"
df.to_csv(all_file, index=False)

# Save provisional candidates separately
candidate_file = "dataset/processed/packsense_ingredient_candidates_v1.csv"
df[df["quality_status"] == "candidate"].to_csv(
    candidate_file, index=False
)

# Save records requiring manual inspection
review_file = "dataset/reports/packsense_ingredient_manual_review_v1.csv"
df[df["quality_status"] == "review"].to_csv(
    review_file, index=False
)

print("\n========== COMBINED INGREDIENT REPORT ==========")
print("Total unique products:", len(df))

print("\nQuality status:")
print(df["quality_status"].value_counts())

print("\nNOVA distribution among candidates:")
print(
    df[df["quality_status"] == "candidate"]
    ["nova_group"].value_counts().sort_index()
)

print("\nFiles created:")
print(all_file)
print(candidate_file)
print(review_file)

print("\nOriginal datasets and AI model were NOT modified.")
