
import pandas as pd

source = "dataset/reports/group2_ingredient_review_v1.csv"

df = pd.read_csv(source, dtype={"code": str})

short = df[
    df["quality_status"] == "short_ingredients_review"
].copy()

# Default: provisionally accept valid short ingredient descriptions
short["manual_review_status"] = "short_ingredient_provisionally_accepted"

# Products requiring additional verification
review_names = [
    "Nutrela Soya Chunks",
    "Honey and Spice Himalayan Wild Honey",
    "Honey From The Honey ‹user› Squeezy",
    "butter"
]

short.loc[
    short["product_name"].isin(review_names),
    "manual_review_status"
] = "needs_manual_verification"

# Save all 108 records with their decisions
output = "dataset/processed/group2_short_ingredients_reviewed_v1.csv"

short.to_csv(output, index=False)

print("\n========== GROUP 2 MANUAL REVIEW ==========")
print("Total short records:", len(short))

print("\nReview decisions:")
print(short["manual_review_status"].value_counts())

print("\nNOVA distribution:")
print(short["nova_group"].value_counts().sort_index())

print("\nSaved:", output)
print("Original dataset and model were NOT modified.")
