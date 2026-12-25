
import pandas as pd

df = pd.read_csv("dataset/food_data_clean.csv")

ingredients = df["ingredients"].fillna("").astype(str).str.strip()

print("========== INGREDIENT QUALITY REPORT ==========")

print("\nTOTAL PRODUCTS:", len(df))

print("\nEMPTY INGREDIENTS:")
print((ingredients == "").sum())

print("\nVERY SHORT INGREDIENTS (less than 15 characters):")
print((ingredients.str.len() < 15).sum())

print("\nSHORT INGREDIENTS (15 to 30 characters):")
print(((ingredients.str.len() >= 15) &
       (ingredients.str.len() < 30)).sum())

print("\nGOOD LENGTH (30 characters or more):")
print((ingredients.str.len() >= 30).sum())

print("\nSAMPLE INGREDIENTS:")

for group in [1, 2, 3, 4]:
    print(f"\n--- NOVA GROUP {group} ---")

    sample = df[df["nova_group"] == group].head(5)

    for _, row in sample.iterrows():
        print("Product:", row["product_name"])
        print("Ingredients:", row["ingredients"])
        print("-" * 40)

print("\n========== REPORT COMPLETED ==========")
