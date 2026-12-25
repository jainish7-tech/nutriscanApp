
import pandas as pd
from pathlib import Path

SOURCE = Path(
    "dataset/reports/packsense_food_scope_review_v2.csv"
)

OUTPUT = Path(
    "dataset/reports/packsense_manual_scope_decisions_v1.csv"
)

df = pd.read_csv(SOURCE, encoding="utf-8-sig")

# Decisions based on the currently inspected product names/categories.
decisions = {
    "Organic Goat Feed - Mash": "exclude_non_food",
    "Banana Rum Jam": "manual_ingredient_check",
    "apple beer": "manual_category_check",
    "Bbq Whisky chips": "manual_ingredient_check",
    "Cadbury Temptations Rum & Raisin Chocolate Bar": "manual_ingredient_check",
    "Cadbury Temptations Rum & Raisins": "manual_ingredient_check",
    "Temptations rum & raisins": "manual_ingredient_check",
    "Rum and Raising": "manual_name_check",
    "Cadbury Dairy Milk Silk Roast Almond": "keep_category_error_suspected",
    "Cloud9 Classic Energy Drink": "manual_category_check",
    "Biere abbaye St Erwann 7°": "exclude_alcoholic",
    "London dry gin": "exclude_alcoholic",
    "Caulier Tripel 33 CL Fles": "exclude_alcoholic",
}

df["manual_decision"] = (
    df["product_name"]
    .map(decisions)
    .fillna("not_reviewed")
)

df["decision_status"] = "pending_verification"

df.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

print("MANUAL SCOPE REVIEW FILE CREATED")
print("--------------------------------")
print("Records:", len(df))
print("\nDecisions:")
print(df["manual_decision"].value_counts().to_string())
print("\nSaved:", OUTPUT)
print("Original PackSense data was NOT modified.")
