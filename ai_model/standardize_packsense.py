
import pandas as pd
from pathlib import Path

SOURCE = Path("dataset/processed/packsense_nutrition_ready.csv")
OUTPUT = Path("dataset/processed")
REPORTS = Path("dataset/reports")

OUTPUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

if not SOURCE.exists():
    raise FileNotFoundError(
        "packsense_nutrition_ready.csv not found. "
        "Run classify_packsense.py first."
    )

df = pd.read_csv(SOURCE, encoding="utf-8-sig")

# Standardize text fields without changing nutrient values
for column in ["nutrition_per", "nutrition_preparation"]:
    df[column] = (
        df[column]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
    )

# Separate nutrition basis
data_100g = df[df["nutrition_per"] == "100g"].copy()
data_100ml = df[df["nutrition_per"] == "100ml"].copy()


# Flag possible alcohol and animal feed for manual review

alcohol_name_pattern = (
    r"\b(brandy|vodka|whisky|whiskey|rum|gin|"
    r"tequila|wine|liqueur)\b"
)

non_alcoholic_pattern = (
    r"non[- ]?alcoholic"
)

def add_review_flags(part):
    name = part["product_name"].fillna("").astype(str)
    categories = part["categories_tags"].fillna("").astype(str)

    # Match the exact alcoholic-beverages category tag.
    category_tags = categories.str.lower().str.split("|")

    alcoholic_category = category_tags.apply(
        lambda tags: "en:alcoholic-beverages" in tags
    )

    # Detect explicit alcoholic drink names.
    name_has_alcohol = name.str.contains(
        alcohol_name_pattern,
        case=False,
        regex=True
    )

    # Beer is ambiguous, so flag it only for review.
    beer_name = name.str.contains(
        r"\bbeer\b",
        case=False,
        regex=True
    )

    is_non_alcoholic = name.str.contains(
        non_alcoholic_pattern,
        case=False,
        regex=True
    )

    is_ginger_beer = name.str.contains(
        r"\bginger beer\b",
        case=False,
        regex=True
    )

    possible_beer = (
        beer_name
        & ~is_non_alcoholic
        & ~is_ginger_beer
    )

    part["possible_alcohol"] = (
        alcoholic_category
        | name_has_alcohol
        | possible_beer
    )

    non_food_pattern = (
        r"animal feed|goat feed|cattle feed|dog food|cat food|pet food"
    )

    part["possible_non_human_food"] = (
        name.str.contains(
            non_food_pattern,
            case=False,
            regex=True
        )
        | categories.str.contains(
            r"animal-feed|pet-food",
            case=False,
            regex=True
        )
    )

    return part


data_100g = add_review_flags(data_100g)
data_100ml = add_review_flags(data_100ml)

# Split by preparation status
def split_preparation(part):
    as_sold = part[
        part["nutrition_preparation"] == "as_sold"
    ].copy()

    prepared = part[
        part["nutrition_preparation"] == "prepared"
    ].copy()

    unknown = part[
        ~part["nutrition_preparation"].isin(["as_sold", "prepared"])
    ].copy()

    return as_sold, prepared, unknown

g_as_sold, g_prepared, g_unknown = split_preparation(data_100g)
ml_as_sold, ml_prepared, ml_unknown = split_preparation(data_100ml)

# Add standardized basis
groups = {
    "packsense_as_sold_100g_v2.csv": (g_as_sold, "per_100g"),
    "packsense_as_sold_100ml_v2.csv": (ml_as_sold, "per_100ml"),
    "packsense_prepared_100g_review_v2.csv": (g_prepared, "per_100g"),
    "packsense_prepared_100ml_review_v2.csv": (ml_prepared, "per_100ml"),
    "packsense_unknown_preparation_100g_review_v2.csv": (g_unknown, "per_100g"),
    "packsense_unknown_preparation_100ml_review_v2.csv": (ml_unknown, "per_100ml"),
}

for filename, (part, basis) in groups.items():
    part["standardized_basis"] = basis
    part.to_csv(
        OUTPUT / filename,
        index=False,
        encoding="utf-8-sig"
    )

# Combined review file for possible alcohol and non-human food
all_records = pd.concat(
    [data_100g, data_100ml],
    ignore_index=True
)

review_rows = all_records[
    all_records["possible_alcohol"]
    | all_records["possible_non_human_food"]
].copy()

review_file = REPORTS / "packsense_food_scope_review_v2.csv"
review_rows.to_csv(
    review_file,
    index=False,
    encoding="utf-8-sig"
)

# Summary report
summary = [
    "PACKSENSE STANDARDIZATION V2 REPORT",
    "===================================",
    f"Source records: {len(df)}",
    "",
    f"100g total: {len(data_100g)}",
    f"  As sold: {len(g_as_sold)}",
    f"  Prepared: {len(g_prepared)}",
    f"  Unknown preparation: {len(g_unknown)}",
    "",
    f"100ml total: {len(data_100ml)}",
    f"  As sold: {len(ml_as_sold)}",
    f"  Prepared: {len(ml_prepared)}",
    f"  Unknown preparation: {len(ml_unknown)}",
    "",
    f"Possible alcohol/non-human-food review records: {len(review_rows)}",
    "",
    "Missing nutrient values were preserved.",
    "NOVA labels were preserved without modification.",
    "100g and 100ml values remain separate.",
    "Original raw and previous v1 files were NOT modified."
]

report_file = REPORTS / "packsense_standardization_v2_summary.txt"
report_file.write_text("\n".join(summary), encoding="utf-8")

print("\nPACKSENSE STANDARDIZATION V2 COMPLETED")
print("-------------------------------------")
print("Source records:", len(df))
print("100g as sold:", len(g_as_sold))
print("100g prepared:", len(g_prepared))
print("100g unknown:", len(g_unknown))
print("100ml as sold:", len(ml_as_sold))
print("100ml prepared:", len(ml_prepared))
print("100ml unknown:", len(ml_unknown))
print("Scope review records:", len(review_rows))

print("\nOriginal raw CSV and v1 files were NOT modified.")
print("Report:", report_file)
