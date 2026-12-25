
import pandas as pd

# Load original collected dataset
df = pd.read_csv("dataset/food_data_new.csv")

# Store products with suspicious values
flags = []

# Check salt values above 100g per 100g
for _, row in df.iterrows():

    if pd.notna(row["salt_100g"]) and row["salt_100g"] > 100:
        flags.append({
            "barcode": row["barcode"],
            "product_name": row["product_name"],
            "problem": "Salt value above 100g",
            "value": row["salt_100g"]
        })

    # Check nutrient values outside 0–100g
    for col in [
        "fat_100g",
        "saturated_fat_100g",
        "sugars_100g",
        "proteins_100g",
        "carbohydrates_100g",
        "fiber_100g"
    ]:
        value = row[col]

        if pd.notna(value) and (value < 0 or value > 100):
            flags.append({
                "barcode": row["barcode"],
                "product_name": row["product_name"],
                "problem": col + " outside 0–100g",
                "value": value
            })

# Save report
result = pd.DataFrame(flags)

result.to_csv(
    "dataset/data_quality_flags.csv",
    index=False
)

print("DATA QUALITY CHECK COMPLETED!")
print("Suspicious values found:", len(result))
print("Report: dataset/data_quality_flags.csv")

print(result.to_string(index=False))
