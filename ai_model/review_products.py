
import pandas as pd

# Read the collected dataset
df = pd.read_csv("dataset/food_data_new.csv")

# Find repeated product names
duplicate_names = df[
    df.duplicated(subset=["product_name"], keep=False)
]

# Find short or incomplete ingredient lists
short_ingredients = df[
    df["ingredients"].fillna("").str.len() < 30
]

# Combine products that need review
review = pd.concat(
    [duplicate_names, short_ingredients]
).drop_duplicates(subset=["barcode"])

# Save review file
review.to_csv(
    "dataset/products_to_review.csv",
    index=False
)

print("REVIEW FILE CREATED!")
print("Products needing review:", len(review))
print("Saved at: dataset/products_to_review.csv")
