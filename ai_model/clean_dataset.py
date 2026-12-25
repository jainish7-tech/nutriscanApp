
import pandas as pd

# Load original dataset
df = pd.read_csv("dataset/food_data_new.csv")

# Keep original data unchanged
clean = df.copy()

# Nutrient columns that must be between 0 and 100 g
nutrient_columns = [
    "fat_100g",
    "saturated_fat_100g",
    "sugars_100g",
    "salt_100g",
    "proteins_100g",
    "carbohydrates_100g",
    "fiber_100g"
]

# Replace impossible values with missing values
for col in nutrient_columns:
    clean.loc[
        (clean[col] < 0) | (clean[col] > 100),
        col
    ] = float("nan")

# Save as a separate file
clean.to_csv("dataset/food_data_clean.csv", index=False)

print("CLEAN DATASET CREATED!")
print("Original products:", len(df))
print("Cleaned products:", len(clean))
print("Suspicious nutrient values corrected:",
      df[nutrient_columns].ne(clean[nutrient_columns]).sum().sum())

print("\nRemaining missing values:")
print(clean[nutrient_columns].isnull().sum())

print("\nSaved: dataset/food_data_clean.csv")
