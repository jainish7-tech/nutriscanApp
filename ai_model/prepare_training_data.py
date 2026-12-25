
import pandas as pd

# Load cleaned dataset
df = pd.read_csv("dataset/food_data_clean.csv")

# Make ingredient text consistent
df["ingredients"] = (
    df["ingredients"]
    .fillna("")
    .astype(str)
    .str.strip()
)

# Remove records with empty ingredient text
df = df[df["ingredients"] != ""].copy()

# Remove clearly insufficient descriptions
bad_ingredients = [
    "biscuit",
    "potato",
    "flavoured"
]

df["ingredient_check"] = (
    df["ingredients"]
    .str.lower()
    .str.strip(" .,:;")
)

df = df[
    ~df["ingredient_check"].isin(bad_ingredients)
].copy()

# Remove records with missing NOVA labels
df = df[df["nova_group"].isin([1, 2, 3, 4])].copy()

# Save separate training dataset
df = df.drop(columns=["ingredient_check"])

df.to_csv(
    "dataset/nova_training_data.csv",
    index=False
)

print("========== TRAINING DATA REPORT ==========")
print("Products available:", len(df))

print("\nNOVA GROUP DISTRIBUTION:")
print(df["nova_group"].value_counts().sort_index())

print("\nINGREDIENT LENGTH:")
print(df["ingredients"].str.len().describe())

print("\nSAVED: dataset/nova_training_data.csv")
print("==========================================")
