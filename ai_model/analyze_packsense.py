
import pandas as pd
from pathlib import Path

SOURCE = Path("dataset/raw_sources/packsense_india_raw.csv")
REPORT = Path("dataset/reports/packsense_audit.txt")

df = pd.read_csv(SOURCE, encoding="utf-8-sig")

REPORT.parent.mkdir(parents=True, exist_ok=True)

lines = []

def show(title, value):
    lines.append("\n" + "=" * 60)
    lines.append(title)
    lines.append("=" * 60)
    lines.append(str(value))

show("PACKSENSE INDIA DATA QUALITY REPORT",
     f"Total rows: {len(df)}\nTotal columns: {len(df.columns)}")

# 1. Nutrition basis
for col in ["nutrition_per", "nutrition_preparation"]:
    show(f"{col} DISTRIBUTION",
         df[col].fillna("MISSING").value_counts().to_string())

# 2. NOVA distribution
show("NOVA GROUP DISTRIBUTION",
     df["nova_group"].fillna("MISSING").value_counts().to_string())

# 3. Product status
show("PRODUCT STATUS",
     df["existence_status"].fillna("MISSING").value_counts().to_string())

# 4. Missing important fields
important = [
    "code", "product_name", "brands",
    "energy_kcal", "fat", "saturated_fat",
    "carbohydrates", "sugars", "proteins",
    "salt", "sodium", "nova_group"
]

missing = df[important].isna().sum()
show("MISSING IMPORTANT VALUES", missing.to_string())

# 5. Duplicate barcodes
show("DUPLICATE PRODUCT CODES",
     df["code"].duplicated().sum())

# 6. Invalid product names
show("MISSING OR EMPTY PRODUCT NAMES",
     df["product_name"].isna().sum() +
     (df["product_name"].fillna("").str.strip() == "").sum())

# 7. Nutrition value ranges
nutrition = [
    "energy_kcal", "fat", "saturated_fat",
    "carbohydrates", "sugars", "fiber",
    "proteins", "salt", "sodium"
]

show("NUTRITION VALUE SUMMARY",
     df[nutrition].describe().round(2).to_string())

# 8. Suspicious nutrient values
for col in nutrition:
    numeric = pd.to_numeric(df[col], errors="coerce")
    show(
        f"SUSPICIOUS {col} VALUES",
        df.loc[numeric < 0, ["code", "product_name", col]]
        .head(15).to_string(index=False)
    )

# 9. Save report
REPORT.write_text("\n".join(lines), encoding="utf-8")

print("PACKSENSE ANALYSIS COMPLETED!")
print("Total products:", len(df))
print("Report saved to:", REPORT)
print("\nNo original dataset was modified.")
