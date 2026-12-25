
import pandas as pd

file = "dataset/reports/packsense_candidate_audit_review_v1.csv"
df = pd.read_csv(file, dtype={"barcode": str})

# Only inspect short and long ingredient records
review = df[
    df["quality_status"].isin([
        "short_ingredients_review",
        "long_ingredients_review"
    ])
].copy()

print("\n========== INGREDIENT REVIEW ==========")
print("Total records to inspect:", len(review))

for _, row in review.iterrows():
    print("\n----------------------------------------")
    print("Product:", row["product_name"])
    print("Barcode:", row["barcode"])
    print("NOVA Group:", row["nova_group"])
    print("Ingredient length:", row["ingredient_length"])
    print("Review reason:", row["quality_status"])
    print("Ingredients:")
    print(str(row["ingredients"])[:500])

# Show overlapping products separately
overlap = df[
    df["quality_status"] == "overlap_with_old_dataset"
]

print("\n========== OLD DATASET OVERLAP ==========")
print("Overlapping products:", len(overlap))

print(
    overlap[
        ["barcode", "product_name", "nova_group"]
    ].to_string(index=False)
)
