
import pandas as pd

source = "dataset/processed/packsense_as_sold_100g_v2.csv"
checked_file = "dataset/processed/packsense_ingredient_samples_combined_v1.csv"

df = pd.read_csv(source, dtype={"code": str})
checked = pd.read_csv(checked_file, dtype={"code": str})

# Select NOVA Group 2 products
df["nova_group"] = pd.to_numeric(
    df["nova_group"], errors="coerce"
)

group2 = df[df["nova_group"] == 2].copy()

# Exclude products whose ingredients were already checked
checked_codes = set(
    checked["code"].fillna("").astype(str).str.strip()
)

group2["code"] = group2["code"].fillna("").astype(str).str.strip()

queue = group2[
    (~group2["code"].isin(checked_codes))
    & (group2["code"] != "")
].copy()

queue = queue.drop_duplicates(subset=["code"])

output = "dataset/processed/packsense_group2_lookup_queue_v1.csv"

queue[["code", "product_name", "brands", "nova_group"]].to_csv(
    output, index=False
)

print("\n========== GROUP 2 LOOKUP QUEUE ==========")
print("Group 2 products in source:", len(group2))
print("Already checked:", group2["code"].isin(checked_codes).sum())
print("New products to check:", len(queue))
print("Saved:", output)
print("\nOriginal dataset and model were NOT modified.")
