
import pandas as pd

source = "dataset/processed/packsense_group2_ingredients_v2.csv"

df = pd.read_csv(source, dtype={"code": str})

df["ingredients_text"] = (
    df["ingredients_text"].fillna("").astype(str).str.strip()
)

df["ingredient_length"] = df["ingredients_text"].str.len()

df["quality_status"] = "candidate"

df.loc[
    df["lookup_status"] != "ingredients_found",
    "quality_status"
] = "no_ingredients"

df.loc[
    (df["lookup_status"] == "ingredients_found") &
    (df["ingredient_length"] < 30),
    "quality_status"
] = "short_ingredients_review"

df.loc[
    df["ingredient_length"] > 1000,
    "quality_status"
] = "long_ingredients_review"

print("\n========== GROUP 2 INGREDIENT AUDIT ==========")
print("Total products:", len(df))

print("\nLookup status:")
print(df["lookup_status"].value_counts())

print("\nQuality status:")
print(df["quality_status"].value_counts())

print("\nIngredient length:")
print(df["ingredient_length"].describe())

review = df[
    df["quality_status"] != "candidate"
].copy()

review_file = "dataset/reports/group2_ingredient_review_v1.csv"
review.to_csv(review_file, index=False)

candidate = df[
    df["quality_status"] == "candidate"
].copy()

candidate_file = "dataset/processed/group2_ingredient_candidates_v1.csv"
candidate.to_csv(candidate_file, index=False)

print("\nCandidate file:", candidate_file)
print("Review file:", review_file)
print("\nOriginal dataset and model were NOT modified.")
