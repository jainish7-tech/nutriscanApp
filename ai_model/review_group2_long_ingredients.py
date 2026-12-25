
import pandas as pd
from pathlib import Path

source = Path("dataset/processed/group2_ingredient_candidates_v1.csv")
output = Path("dataset/processed/group2_long_ingredients_reviewed_v1.csv")

df = pd.read_csv(source)

# Hold these records for closer inspection.
review_codes = {
    "811307030344",   # Taali Roasted Makhna
    "8901595852321",  # Chilli Vinegar
    "8904083300595",  # Butter Cup
    "8904422700376",  # Desi Khand
    "8906007280280",  # Fortune Sunflower Oil - OCR noise
    "8906078183206",  # Sabudana Papad
    "8906080348082",  # Appu Sabudana
    "8908005469155",  # Cinnamon Infused Honey
    "8908005469162",  # Vanilla Infused Honey
    "8908884700202",  # Honey gulkand
    "8929182736298",  # Interesterified Vegetable Fat
    "9556023331597"   # Super ring
}

df["code"] = df["code"].astype(str)

df["manual_review_status"] = df["code"].apply(
    lambda code: (
        "needs_manual_verification"
        if code in review_codes
        else "long_ingredient_provisionally_accepted"
    )
)

output.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(output, index=False)

print("\n========== GROUP 2 LONG INGREDIENT REVIEW ==========")
print("Total records:", len(df))
print("\nReview decisions:")
print(df["manual_review_status"].value_counts())

print("\nNOVA distribution:")
print(df["nova_group"].value_counts(dropna=False))

print("\nRecords held for verification:")
print(
    df.loc[
        df["manual_review_status"] == "needs_manual_verification",
        ["code", "product_name", "ingredients_text"]
    ].to_string(index=False)
)

print("\nSaved:", output)
print("Original dataset and model were NOT modified.")
