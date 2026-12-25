
import pandas as pd

overlap_file = "dataset/reports/group2_original_dataset_overlaps_v1.csv"
original_file = "dataset/nova_training_data.csv"

overlap = pd.read_csv(overlap_file, dtype={"code": str})
original = pd.read_csv(original_file, dtype={"barcode": str})

original["barcode"] = original["barcode"].str.strip()
overlap["code"] = overlap["code"].str.strip()

# Match overlapping products with their original records
details = overlap.merge(
    original,
    left_on="code",
    right_on="barcode",
    how="left",
    suffixes=("_new", "_original")
)

columns = [
    col for col in [
        "code",
        "product_name_new",
        "product_name_original",
        "ingredients_text",
        "ingredients",
        "nova_group_new",
        "nova_group_original",
        "manual_review_status"
    ]
    if col in details.columns
]

print("\n========== GROUP 2 OVERLAP INSPECTION ==========")
print("Overlapping products:", len(details))
print(details[columns].to_string(index=False))

print("\nSaved report:")
details.to_csv(
    "dataset/reports/group2_overlap_details_v1.csv",
    index=False
)
print("dataset/reports/group2_overlap_details_v1.csv")
