
import pandas as pd

# Load the new dataset
df = pd.read_csv("dataset/food_data_new.csv")

print("\n========== NUTRISCAN DATASET REPORT ==========")

print("\n1. TOTAL PRODUCTS")
print(len(df))

print("\n2. NOVA GROUP DISTRIBUTION")
print(df["nova_group"].value_counts().sort_index())

print("\n3. NOVA GROUP PERCENTAGE")
print(
    (df["nova_group"].value_counts(normalize=True)
     .sort_index() * 100).round(2)
)

print("\n4. MISSING VALUES")
print(df.isnull().sum())

print("\n5. DUPLICATE BARCODES")
print(df["barcode"].duplicated().sum())

print("\n6. DUPLICATE PRODUCT NAMES")
print(df["product_name"].duplicated().sum())

print("\n7. PRODUCTS FROM EACH NOVA GROUP")

for group in [1, 2, 3, 4]:
    print(f"\n--- NOVA GROUP {group} ---")

    products = df[df["nova_group"] == group]

    print(
        products[["product_name", "ingredients"]]
        .head(3)
        .to_string(index=False)
    )

print("\n========== REPORT COMPLETED ==========")
