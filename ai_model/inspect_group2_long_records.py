
import pandas as pd
from pathlib import Path

source = Path("dataset/processed/group2_ingredient_candidates_v1.csv")
report_folder = Path("dataset/reports")
report_folder.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(source)

print("\n========== GROUP 2 LONG INGREDIENT REVIEW ==========")
print("Total records:", len(df))
print("\nAvailable columns:")
print(df.columns.tolist())

# Show useful fields, depending on the column names in the file
preferred = [
    "code",
    "product_name",
    "brands",
    "ingredients_text",
    "ingredients",
    "nova_group",
    "quality_status"
]

columns = [col for col in preferred if col in df.columns]

print("\n========== RECORD DETAILS ==========")
print(df[columns].to_string(index=False))

output = report_folder / "group2_long_records_inspection_v1.csv"
df[columns].to_csv(output, index=False)

print("\nInspection report saved:", output)
print("Original dataset and model were NOT modified.")
