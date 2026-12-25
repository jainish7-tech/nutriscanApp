"""
Phase 2 Comprehensive Data Quality Audit for NutriScan Indian Food Datasets.

Inspects all existing processed datasets and the NOVA training dataset without
modifying or deleting any records. Outputs:
- dataset/reports/phase2_data_quality_audit_v1.txt
- dataset/reports/phase2_flagged_records_v1.csv
"""

from pathlib import Path
import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
PROCESSED_DIR = DATASET_DIR / "processed"
REPORTS_DIR = DATASET_DIR / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

LIQUID_NAME_RE = (
    r"\b(?:juice|sharbat|milk|lassi|chaas|buttermilk|tea|chai|coffee|soup|"
    r"cola|soda|drink|beverage|squash|syrup|water|shake|smoothie|thandai|"
    r"jaljeera|kanji|rasam)\b"
)
SOLID_NAME_RE = (
    r"\b(?:biscuit|cookie|chips|namkeen|bhujia|sev|khakhra|chocolate|"
    r"bar|brownie|cake|bread|bun|noodles|pasta|flour|atta|rice|dal|lentil|"
    r"paneer|cheese|butter|salt|masala|spice|powder|cereal|oats)\b"
)
SALT_EXEMPT_RE = r"\b(?:salt|namak|seasoning|masala|spice|hing|oregano|chataka|mix)\b"


def normalize_text(series: pd.Series) -> pd.Series:
    return (
        series.fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
        .str.replace(r"\s+", " ", regex=True)
    )


def audit_dataset(path: Path, dataset_label: str) -> tuple[dict, pd.DataFrame]:
    df = pd.read_csv(path, low_memory=False)
    is_indb_schema = "carb_g" in df.columns
    is_nova = "barcode" in df.columns and "ingredients" in df.columns

    name_col = "food_name" if "food_name" in df.columns else "product_name"
    id_col = (
        "source_record_id"
        if "source_record_id" in df.columns
        else ("food_code" if "food_code" in df.columns else "barcode")
    )

    names = df[name_col].fillna("").astype(str).str.strip()
    norm_names = normalize_text(df[name_col])
    brands = (
        normalize_text(df["brand"])
        if "brand" in df.columns
        else (normalize_text(df["brand"]) if "brand" in df.columns else pd.Series("", index=df.index))
    )

    # Map nutrient column names uniformly for quality checks without altering files
    col_map = {
        "energy_kcal": "energy_kcal",
        "protein_g": "protein_g" if not is_nova else "proteins_100g",
        "carbohydrates_g": (
            "carb_g"
            if is_indb_schema
            else ("carbohydrates_100g" if is_nova else "carbohydrates_g")
        ),
        "fat_g": "fat_g" if not is_nova else "fat_100g",
        "saturated_fat_g": (
            "sfa_mg"
            if is_indb_schema
            else ("saturated_fat_100g" if is_nova else "saturated_fat_g")
        ),
        "sugars_g": (
            "freesugar_g"
            if is_indb_schema
            else ("sugars_100g" if is_nova else "sugars_g")
        ),
        "fiber_g": (
            "fibre_g"
            if is_indb_schema
            else ("fiber_100g" if is_nova else "fiber_g")
        ),
        "salt_g": "salt_100g" if is_nova else ("salt_g" if "salt_g" in df.columns else None),
        "sodium_g": "sodium_g" if "sodium_g" in df.columns else None,
        "sodium_mg": "sodium_mg" if "sodium_mg" in df.columns else None,
    }

    nums = {}
    invalid_numeric_counts = {}
    for std_col, src_col in col_map.items():
        if src_col and src_col in df.columns:
            raw = df[src_col]
            parsed = pd.to_numeric(raw, errors="coerce")
            if std_col == "saturated_fat_g" and src_col == "sfa_mg":
                parsed = parsed / 1000.0
            invalid_non_empty = raw.notna() & (raw.astype(str).str.strip() != "") & parsed.isna()
            invalid_numeric_counts[std_col] = int(invalid_non_empty.sum())
            nums[std_col] = parsed
        else:
            invalid_numeric_counts[std_col] = 0
            nums[std_col] = pd.Series(np.nan, index=df.index)

    flags_per_row = [[] for _ in range(len(df))]

    def add_flag(mask: pd.Series, flag_name: str) -> int:
        idxs = np.where(mask.fillna(False).to_numpy())[0]
        for idx in idxs:
            flags_per_row[idx].append(flag_name)
        return int(len(idxs))

    missing_name_cnt = add_flag(names == "", "missing_food_name")
    missing_kcal_cnt = add_flag(nums["energy_kcal"].isna(), "missing_energy_kcal")
    missing_macro_cnt = add_flag(
        nums["protein_g"].isna() | nums["carbohydrates_g"].isna() | nums["fat_g"].isna(),
        "missing_core_macros",
    )

    neg_cnt = 0
    for std_col, s in nums.items():
        c = add_flag(s < 0, f"negative_{std_col}")
        neg_cnt += c

    gt_950_kcal_cnt = add_flag(nums["energy_kcal"] > 950, "energy_kcal_gt_950")
    macro_sum = (
        nums["carbohydrates_g"].fillna(0)
        + nums["protein_g"].fillna(0)
        + nums["fat_g"].fillna(0)
    )
    macro_sum_gt_105_cnt = add_flag(macro_sum > 105, "macro_sum_gt_105")
    sugars_gt_carbs_cnt = add_flag(
        nums["sugars_g"] > (nums["carbohydrates_g"] + 0.5),
        "sugars_gt_carbohydrates",
    )
    sat_gt_fat_cnt = add_flag(
        nums["saturated_fat_g"] > (nums["fat_g"] + 0.5),
        "saturated_fat_gt_fat",
    )

    # Energy kJ vs kcal ratio check (when energy_kj exists)
    kj_mismatch_cnt = 0
    if "energy_kj" in df.columns:
        ekj = pd.to_numeric(df["energy_kj"], errors="coerce")
        ekcal = nums["energy_kcal"].replace(0, np.nan)
        ratio = ekj / ekcal
        kj_mismatch_cnt = add_flag((ratio < 3.8) | (ratio > 4.5), "energy_kj_kcal_ratio_mismatch")

    # Energy vs Atwater 4C+4P+9F check
    atwater_calc = (
        nums["carbohydrates_g"] * 4.0
        + nums["protein_g"] * 4.0
        + nums["fat_g"] * 9.0
    )
    energy_macro_mismatch_cnt = add_flag(
        (nums["energy_kcal"] - atwater_calc).abs() > 150,
        "energy_macro_mismatch_gt_150",
    )

    # Salt vs Sodium consistency
    salt_sodium_mismatch_cnt = 0
    suspected_mg_salt_cnt = 0
    if col_map["salt_g"] and col_map["sodium_g"]:
        salt_s = nums["salt_g"]
        sod_s = nums["sodium_g"]
        salt_sodium_mismatch_cnt = add_flag(
            salt_s.notna() & sod_s.notna() & ((salt_s - sod_s * 2.5).abs() > 0.5),
            "salt_sodium_unit_mismatch",
        )
        not_exempt = ~norm_names.str.contains(SALT_EXEMPT_RE, regex=True, na=False)
        suspected_mg_salt_cnt = add_flag(
            not_exempt & ((salt_s > 20) | (sod_s > 8)),
            "suspected_mg_entered_as_g_salt",
        )

    # Duplicate checks
    exact_dup_names = int(names[names != ""].duplicated(keep=False).sum())
    norm_dup_mask = (norm_names != "") & norm_names.duplicated(keep=False)
    norm_dup_cnt = int(norm_dup_mask.sum())

    if "brand" in df.columns:
        dup_name_brand_mask = (norm_names != "") & pd.DataFrame(
            {"n": norm_names, "b": brands}
        ).duplicated(keep=False)
        dup_name_brand_cnt = add_flag(dup_name_brand_mask, "duplicate_name_and_brand")
    else:
        dup_name_brand_cnt = 0

    # Cross-source duplicates when combined
    cross_source_cnt = 0
    if "dataset_source" in df.columns and df["dataset_source"].nunique() > 1:
        source_counts = df.groupby(norm_names)["dataset_source"].transform("nunique")
        cross_source_cnt = add_flag(
            (norm_names != "") & (source_counts > 1),
            "cross_source_name_overlap",
        )

    # Basis consistency checks (100g vs 100ml)
    liquid_in_100g_cnt = 0
    solid_in_100ml_cnt = 0
    if "nutrition_basis" in df.columns:
        basis_s = df["nutrition_basis"].astype(str).str.lower()
        liquid_in_100g_cnt = add_flag(
            (basis_s == "per_100g") & norm_names.str.contains(LIQUID_NAME_RE, regex=True, na=False),
            "liquid_name_in_per_100g",
        )
        solid_in_100ml_cnt = add_flag(
            (basis_s == "per_100ml") & norm_names.str.contains(SOLID_NAME_RE, regex=True, na=False),
            "solid_name_in_per_100ml",
        )

    # Recipe / serving completeness
    missing_serving_unit_cnt = 0
    missing_unit_serving_kcal_cnt = 0
    if "servings_unit" in df.columns:
        missing_serving_unit_cnt = add_flag(
            df["servings_unit"].isna() | (df["servings_unit"].astype(str).str.strip() == ""),
            "missing_servings_unit",
        )
    if "unit_serving_energy_kcal" in df.columns:
        missing_unit_serving_kcal_cnt = add_flag(
            pd.to_numeric(df["unit_serving_energy_kcal"], errors="coerce").isna(),
            "missing_unit_serving_energy_kcal",
        )

    joined_flags = [";".join(f) for f in flags_per_row]
    flagged_mask = pd.Series([len(f) > 0 for f in flags_per_row], index=df.index)

    flagged_df = pd.DataFrame(
        {
            "dataset_file": dataset_label,
            "source_record_id": df[id_col].astype(str),
            "food_name": names,
            "dataset_source": df["dataset_source"] if "dataset_source" in df.columns else dataset_label,
            "nutrition_basis": df["nutrition_basis"] if "nutrition_basis" in df.columns else "unknown",
            "energy_kcal": nums["energy_kcal"],
            "protein_g": nums["protein_g"],
            "carbohydrates_g": nums["carbohydrates_g"],
            "fat_g": nums["fat_g"],
            "quality_flags": joined_flags,
        }
    )[flagged_mask].copy()

    summary = {
        "file": dataset_label,
        "rows": len(df),
        "columns": len(df.columns),
        "sources": df["dataset_source"].value_counts(dropna=False).to_dict()
        if "dataset_source" in df.columns
        else {},
        "record_types": df["record_type"].value_counts(dropna=False).to_dict()
        if "record_type" in df.columns
        else {},
        "nutrition_basis": df["nutrition_basis"].value_counts(dropna=False).to_dict()
        if "nutrition_basis" in df.columns
        else {},
        "missing_food_names": missing_name_cnt,
        "exact_duplicate_name_rows": exact_dup_names,
        "normalized_duplicate_name_rows": norm_dup_cnt,
        "duplicate_name_and_brand_rows": dup_name_brand_cnt,
        "cross_source_overlap_rows": cross_source_cnt,
        "missing_energy_kcal": missing_kcal_cnt,
        "missing_protein_g": int(nums["protein_g"].isna().sum()),
        "missing_carbohydrates_g": int(nums["carbohydrates_g"].isna().sum()),
        "missing_fat_g": int(nums["fat_g"].isna().sum()),
        "missing_any_core_macro": missing_macro_cnt,
        "invalid_numeric_cells": sum(invalid_numeric_counts.values()),
        "negative_values": neg_cnt,
        "energy_kcal_gt_950": gt_950_kcal_cnt,
        "macro_sum_gt_105": macro_sum_gt_105_cnt,
        "sugars_gt_carbs": sugars_gt_carbs_cnt,
        "sat_fat_gt_fat": sat_gt_fat_cnt,
        "energy_kj_kcal_mismatch": kj_mismatch_cnt,
        "energy_macro_mismatch_gt_150": energy_macro_mismatch_cnt,
        "salt_sodium_mismatch": salt_sodium_mismatch_cnt,
        "suspected_mg_as_g_salt": suspected_mg_salt_cnt,
        "liquid_name_in_per_100g": liquid_in_100g_cnt,
        "solid_name_in_per_100ml": solid_in_100ml_cnt,
        "missing_servings_unit": missing_serving_unit_cnt,
        "missing_unit_serving_energy_kcal": missing_unit_serving_kcal_cnt,
        "total_flagged_rows": int(flagged_mask.sum()),
    }
    return summary, flagged_df


def main():
    targets = [
        (PROCESSED_DIR / "indian_food_nutrition_v2.csv", "indian_food_nutrition_v2.csv"),
        (PROCESSED_DIR / "indian_recipes_nutrition.csv", "indian_recipes_nutrition.csv"),
        (PROCESSED_DIR / "indian_blog_recipes_v2.csv", "indian_blog_recipes_v2.csv"),
        (PROCESSED_DIR / "indian_food_database_100g_v1.csv", "indian_food_database_100g_v1.csv"),
        (PROCESSED_DIR / "indian_food_database_100ml_v1.csv", "indian_food_database_100ml_v1.csv"),
        (DATASET_DIR / "nova_training_data.csv", "nova_training_data.csv"),
    ]

    summaries = []
    flagged_frames = []
    for path, label in targets:
        summary, flagged_df = audit_dataset(path, label)
        summaries.append(summary)
        flagged_frames.append(flagged_df)

    all_flagged = pd.concat(flagged_frames, ignore_index=True)
    flagged_out = REPORTS_DIR / "phase2_flagged_records_v1.csv"
    all_flagged.to_csv(flagged_out, index=False, encoding="utf-8-sig")

    lines = [
        "NUTRISCAN PHASE 2 DATA QUALITY AUDIT REPORT (v1)",
        "=" * 60,
        "All original datasets and nova_model.joblib were read-only and untouched.",
        "No questionable records were deleted; all anomalies were flagged for review.",
        "",
    ]

    for s in summaries:
        lines.append(f"DATASET: {s['file']}")
        lines.append("-" * 60)
        lines.append(f"Rows: {s['rows']} | Columns: {s['columns']}")
        if s["sources"]:
            lines.append(f"Sources: {s['sources']}")
        if s["record_types"]:
            lines.append(f"Record types: {s['record_types']}")
        if s["nutrition_basis"]:
            lines.append(f"Nutrition basis: {s['nutrition_basis']}")
        lines.extend([
            f"Missing food names: {s['missing_food_names']}",
            f"Duplicate food name rows (exact / normalized): {s['exact_duplicate_name_rows']} / {s['normalized_duplicate_name_rows']}",
            f"Duplicate (name, brand) rows: {s['duplicate_name_and_brand_rows']}",
            f"Cross-source name overlaps: {s['cross_source_overlap_rows']}",
            f"Missing energy_kcal: {s['missing_energy_kcal']}",
            f"Missing protein / carbs / fat: {s['missing_protein_g']} / {s['missing_carbohydrates_g']} / {s['missing_fat_g']} (any core missing: {s['missing_any_core_macro']})",
            f"Invalid non-numeric cells: {s['invalid_numeric_cells']} | Negative values: {s['negative_values']}",
            f"Outliers -> energy > 950 kcal: {s['energy_kcal_gt_950']}, macro_sum > 105g: {s['macro_sum_gt_105']}",
            f"Consistency -> sugars > carbs: {s['sugars_gt_carbs']}, sat_fat > fat: {s['sat_fat_gt_fat']}, kJ/kcal mismatch: {s['energy_kj_kcal_mismatch']}, Atwater diff > 150: {s['energy_macro_mismatch_gt_150']}",
            f"Salt/Sodium -> salt vs sodium*2.5 mismatch: {s['salt_sodium_mismatch']}, suspected mg entered as g: {s['suspected_mg_as_g_salt']}",
            f"Basis flags -> liquid names in per_100g: {s['liquid_name_in_per_100g']}, solid names in per_100ml: {s['solid_name_in_per_100ml']}",
            f"Serving info -> missing servings_unit: {s['missing_servings_unit']}, missing unit_serving_energy_kcal: {s['missing_unit_serving_energy_kcal']}",
            f"Total rows flagged for review: {s['total_flagged_rows']}",
            "",
        ])

    lines.append("SAMPLE FLAGGED RECORDS BY ISSUE TYPE")
    lines.append("-" * 60)
    for flag in [
        "energy_kj_kcal_ratio_mismatch",
        "macro_sum_gt_105",
        "sugars_gt_carbohydrates",
        "salt_sodium_unit_mismatch",
        "suspected_mg_entered_as_g_salt",
        "solid_name_in_per_100ml",
        "missing_energy_kcal",
        "cross_source_name_overlap",
    ]:
        subset = all_flagged[all_flagged["quality_flags"].str.contains(flag, na=False)].head(5)
        lines.append(f"[{flag}] (total flagged rows matching: {len(all_flagged[all_flagged['quality_flags'].str.contains(flag, na=False)])})")
        for _, row in subset.iterrows():
            lines.append(
                f"  - {row['dataset_file']} | id={row['source_record_id']} | {row['food_name']} | "
                f"kcal={row['energy_kcal']} | P={row['protein_g']} C={row['carbohydrates_g']} F={row['fat_g']}"
            )
        lines.append("")

    report_out = REPORTS_DIR / "phase2_data_quality_audit_v1.txt"
    report_out.write_text("\n".join(lines), encoding="utf-8")

    print("Audit report saved:", report_out)
    print("Flagged rows saved:", flagged_out, f"({len(all_flagged)} rows)")


if __name__ == "__main__":
    main()
