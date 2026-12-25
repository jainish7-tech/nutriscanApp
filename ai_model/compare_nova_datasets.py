
import pandas as pd
from pathlib import Path

old_file = Path("dataset/nova_training_data.csv")
new_file = Path(
    "dataset/processed/indian_food_database_100g_v1.csv"
)

old = pd.read_csv(old_file)
new = pd.read_csv(new_file)

# Only packaged products with an existing NOVA label.
new_labeled = new[
    (new["record_type"] == "packaged_product")
    & (new["nova_group"].notna())
].copy()

print("\nOLD NOVA TRAINING DATA")
print("----------------------")
print("Records:", len(old))
print("Columns:")
print(old.columns.tolist())

print("\nNEW LABELLED PACKAGED FOOD DATA")
print("--------------------------------")
print("Records:", len(new_labeled))
print("Columns:")
print(new_labeled.columns.tolist())

print("\nOLD NOVA GROUP DISTRIBUTION")
print(old["nova_group"].value_counts(dropna=False).sort_index())

print("\nNEW NOVA GROUP DISTRIBUTION")
print(new_labeled["nova_group"].value_counts().sort_index())

print("\nNEW DATA SAMPLE")
print(
    new_labeled[
        ["food_name", "source_record_id", "nova_group"]
    ].head(10).to_string(index=False)
)

print("\nCOMPARISON COMPLETED")
print("No datasets or models were modified.")
