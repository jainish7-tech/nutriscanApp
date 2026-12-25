
import pandas as pd
from pathlib import Path

source = Path("dataset/processed/group2_combined_review_v1.csv")

output_folder = Path("dataset/processed")
report_folder = Path("dataset/reports")

output_folder.mkdir(parents=True, exist_ok=True)
report_folder.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(source, dtype={"code": str})

# Keep provisionally accepted records only
accepted = df[
    df["manual_review_status"].isin([
        "short_ingredient_provisionally_accepted",
        "long_ingredient_provisionally_accepted"
    ])
].copy()

# Remove products already present in the original training dataset
new_candidates = accepted[
    accepted["already_in_original_dataset"] == False
].copy()

# Keep records awaiting verification separate
verification = df[
    df["manual_review_status"] == "needs_manual_verification"
].copy()

# Final safety checks
print("\n========== FINAL GROUP 2 CANDIDATES ==========")
print("All reviewed records:", len(df))
print("Provisionally accepted:", len(accepted))
print("Already in original dataset:", int(
    accepted["already_in_original_dataset"].sum()
))
print("New Group 2 candidates:", len(new_candidates))
print("Awaiting manual verification:", len(verification))
print("Missing barcodes:", int(new_candidates["code"].isna().sum()))
print("Duplicate barcodes:", int(
    new_candidates["code"].duplicated().sum()
))

print("\nNOVA distribution:")
print(new_candidates["nova_group"].value_counts(dropna=False))

# Save versioned outputs
new_candidates.to_csv(
    output_folder / "packsense_group2_new_candidates_v1.csv",
    index=False
)

verification.to_csv(
    report_folder / "packsense_group2_manual_verification_v1.csv",
    index=False
)

print("\nSaved:")
print("dataset/processed/packsense_group2_new_candidates_v1.csv")
print("dataset/reports/packsense_group2_manual_verification_v1.csv")

print("\nOriginal dataset and model were NOT modified.")
