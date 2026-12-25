
import pandas as pd
from pathlib import Path

source = Path(
    "dataset/reports/packsense_manual_scope_decisions_v1.csv"
)

output = Path(
    "dataset/reports/packsense_scope_final_review_v1.csv"
)

df = pd.read_csv(source)

# Keep every record until verification is complete.
df["final_scope_status"] = "pending_verification"

# Decisions supported by the available product names.
df.loc[
    df["manual_decision"] == "exclude_non_food",
    "final_scope_status"
] = "exclude_non_human_food"

df.loc[
    df["manual_decision"] == "exclude_alcoholic",
    "final_scope_status"
] = "exclude_alcoholic"

df.loc[
    df["manual_decision"] == "keep_category_error_suspected",
    "final_scope_status"
] = "keep_pending_category_check"

df["ingredients_available"] = False
df["verification_note"] = (
    "PackSense source does not contain ingredient information"
)

df.to_csv(output, index=False)

print("FINAL SCOPE REVIEW CREATED")
print("---------------------------")
print("Total records:", len(df))
print("\nScope status:")
print(df["final_scope_status"].value_counts().to_string())
print("\nSaved:", output)
print("Original PackSense data was NOT modified.")
