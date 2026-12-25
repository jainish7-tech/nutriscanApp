
import pandas as pd
from pathlib import Path

source_file = Path("dataset/processed/packsense_as_sold_100g_v2.csv")
checked_file = Path("dataset/processed/packsense_ingredient_samples_combined_v1.csv")

output_file = Path("dataset/processed/packsense_group1_lookup_queue_v1.csv")

# Load source files
source = pd.read_csv(source_file, dtype={"code": str})
checked = pd.read_csv(checked_file, dtype={"code": str})

# Clean barcode values
source["code"] = source["code"].str.strip()
checked["code"] = checked["code"].str.strip()

# Keep only Group 1 products
group1 = source[source["nova_group"] == 1].copy()

# Find previously checked products
checked_codes = set(checked["code"].dropna())

already_checked = group1[group1["code"].isin(checked_codes)]
new_queue = group1[~group1["code"].isin(checked_codes)].copy()

# Remove missing barcodes
new_queue = new_queue[
    new_queue["code"].notna() &
    (new_queue["code"] != "")
]

# Save lookup queue
output_file.parent.mkdir(parents=True, exist_ok=True)
new_queue.to_csv(output_file, index=False)

print("\n========== GROUP 1 LOOKUP QUEUE ==========")
print("Group 1 products in source:", len(group1))
print("Already checked:", len(already_checked))
print("New products to check:", len(new_queue))
print("Missing barcodes in new queue:", new_queue["code"].isna().sum())
print("Duplicate barcodes in new queue:", new_queue["code"].duplicated().sum())

print("\nSaved:", output_file)
print("Original dataset and model were NOT modified.")
