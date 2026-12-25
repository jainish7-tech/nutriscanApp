
import pandas as pd

source = "dataset/reports/packsense_ingredient_manual_review_v1.csv"

df = pd.read_csv(source, dtype={"code": str})

# Products that need closer inspection
review_names = [
    "Double Toned Milk",
    "Toned Milk",
    "Aashirvaad Whole Wheat Atta",
    "Cashews Roasted & Salted",
    "Sompapdi",
    "Godrej Jersey Doodh Peda"
]

df["manual_review_status"] = "candidate_after_manual_review"

df.loc[
    df["product_name"].isin(review_names),
    "manual_review_status"
] = "needs_further_verification"

# Save reviewed records separately
output = "dataset/processed/packsense_ingredient_reviewed_v1.csv"

df.to_csv(output, index=False)

print("\n========== MANUAL REVIEW RESULT ==========")
print(df["manual_review_status"].value_counts())

print("\nNOVA distribution of provisional candidates:")
print(
    df[df["manual_review_status"] == "candidate_after_manual_review"]
    ["nova_group"].value_counts().sort_index()
)

print("\nSaved:", output)
print("Original review file and AI model were NOT modified.")
