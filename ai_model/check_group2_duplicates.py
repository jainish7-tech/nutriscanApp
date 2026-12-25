
import pandas as pd
from pathlib import Path

short_file = Path(
    "dataset/processed/group2_short_ingredients_reviewed_v1.csv"
)
long_file = Path(
    "dataset/processed/group2_long_ingredients_reviewed_v1.csv"
)
original_file = Path("dataset/nova_training_data.csv")

output_folder = Path("dataset/processed")
report_folder = Path("dataset/reports")

output_folder.mkdir(parents=True, exist_ok=True)
report_folder.mkdir(parents=True, exist_ok=True)

# Load files as strings to preserve barcode values
short_df = pd.read_csv(short_file, dtype={"code": str})
long_df = pd.read_csv(long_file, dtype={"code": str})
original_df = pd.read_csv(original_file, dtype={"barcode": str})

# Combine the two reviewed Group 2 files
combined = pd.concat([short_df, long_df], ignore_index=True)

# Clean barcode values
combined["code"] = combined["code"].str.strip()
original_df["barcode"] = original_df["barcode"].str.strip()

# Check missing and duplicate barcodes
missing_codes = combined["code"].isna() | (combined["code"] == "")
duplicate_codes = combined["code"].duplicated(keep=False)

# Compare with original training data
original_barcodes = set(original_df["barcode"].dropna())
combined["already_in_original_dataset"] = (
    combined["code"].isin(original_barcodes)
)

overlap = combined[combined["already_in_original_dataset"]].copy()
new_records = combined[~combined["already_in_original_dataset"]].copy()

# Save reports
combined.to_csv(
    output_folder / "group2_combined_review_v1.csv",
    index=False
)

overlap.to_csv(
    report_folder / "group2_original_dataset_overlaps_v1.csv",
    index=False
)

new_records.to_csv(
    output_folder / "group2_new_records_after_overlap_check_v1.csv",
    index=False
)

# Summary
print("\n========== GROUP 2 DUPLICATE AUDIT ==========")
print("Short records:", len(short_df))
print("Long records:", len(long_df))
print("Combined records:", len(combined))
print("Missing barcodes:", int(missing_codes.sum()))
print("Duplicate barcode rows:", int(duplicate_codes.sum()))
print("Original training records:", len(original_df))
print("Overlaps with original dataset:", len(overlap))
print("Records not found in original dataset:", len(new_records))

print("\nReview status:")
print(combined["manual_review_status"].value_counts())

print("\nNOVA distribution:")
print(combined["nova_group"].value_counts(dropna=False))

print("\nSaved files:")
print("dataset/processed/group2_combined_review_v1.csv")
print("dataset/processed/group2_new_records_after_overlap_check_v1.csv")
print("dataset/reports/group2_original_dataset_overlaps_v1.csv")

print("\nOriginal dataset and model were NOT modified.")
