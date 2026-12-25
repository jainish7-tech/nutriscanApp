"""
Build NutriScan Indian Food Database v2 (`dataset/processed/nutriscan_indian_food_database_v2.csv`).

Rules enforced:
- Read-only on all original source, processed v1, and NOVA datasets.
- Never modifies `dataset/nova_training_data.csv` or `models/nova_model.joblib`.
- Reuses all 1,014 INDB records (including 148 recipe records) and all PackSense
  100g (7,315) and 100ml (439) records without deleting questionable rows.
- Preserves ALL original INDB nutrient & serving columns.
- Adds Indian/English/alternative names, regional cuisines, food categories,
  vegetarian/eggetarian/non-vegetarian classification, and quality review flags.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
PROCESSED_DIR = BASE_DIR / "dataset" / "processed"
REPORTS_DIR = BASE_DIR / "dataset" / "reports"
APP_DATA_DIR = BASE_DIR.parent / "NutriScanApp" / "src" / "data"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

LIQUID_NAME_RE = re.compile(
    r"\b(?:juice|sharbat|milk|lassi|chaas|buttermilk|tea|chai|coffee|soup|"
    r"cola|soda|drink|beverage|squash|syrup|water|shake|smoothie|thandai|"
    r"jaljeera|kanji|rasam)\b",
    re.IGNORECASE,
)
SOLID_NAME_RE = re.compile(
    r"\b(?:biscuit|cookie|chips|namkeen|bhujia|sev|khakhra|chocolate|"
    r"bar|brownie|cake|bread|bun|noodles|pasta|flour|atta|rice|dal|lentil|"
    r"paneer|cheese|butter|salt|masala|spice|powder|cereal|oats)\b",
    re.IGNORECASE,
)
SALT_EXEMPT_RE = re.compile(
    r"\b(?:salt|namak|seasoning|masala|spice|hing|oregano|chataka|mix)\b",
    re.IGNORECASE,
)

# Common Indian transliteration & spelling variants
SPELLING_VARIANTS = {
    "khitchdi": ["khichdi", "khichri"],
    "khichri": ["khichdi", "khitchdi"],
    "khichdi": ["khichri", "khitchdi"],
    "parantha": ["paratha", "parotta"],
    "paratha": ["parantha", "parotta"],
    "rajmah": ["rajma", "rajma curry"],
    "rajma": ["rajmah"],
    "biriyani": ["biryani"],
    "biryani": ["biriyani"],
    "poori": ["puri"],
    "puri": ["poori"],
    "dal": ["daal", "dhal"],
    "daal": ["dal", "dhal"],
    "sabzi": ["sabji", "subzi", "bhaji"],
    "sabji": ["sabzi", "subzi"],
    "panir": ["paneer"],
    "paneer": ["panir", "cottage cheese"],
    "chole": ["chhole", "chana masala"],
    "chhole": ["chole"],
    "sambar": ["sambhar"],
    "sambhar": ["sambar"],
    "vada": ["wada", "bada"],
    "ladoo": ["laddu"],
    "laddu": ["ladoo"],
    "puranpoli": ["puran poli", "puran-poli"],
    "chai": ["tea", "masala chai"],
    "chaas": ["chhaas", "buttermilk", "mattha"],
    "dosa": ["dosai", "dose"],
    "idli": ["idly"],
    "uttapam": ["uthappam", "utappam"],
    "dhokla": ["khaman", "khaman dhokla"],
    "khaman": ["khaman dhokla", "dhokla"],
    "thepla": ["methi thepla", "dhebra"],
    "khakhra": ["khakra"],
    "handvo": ["gujarati handvo"],
    "poha": ["pauva", "pohe", "flattened rice"],
    "halwa": ["halva", "sheera"],
    "kheer": ["payasam"],
    "gulab jamun": ["gulabjamun"],
    "bhature": ["bhatura"],
    "chutney": ["chatni"],
    "raita": ["rayta"],
    "chapati": ["roti", "phulka", "chapatti"],
    "roti": ["chapati", "phulka"],
    "omlet": ["omelette", "omelet"],
    "omelette": ["omlet", "omelet"],
    "upma": ["uppuma", "suji upma"],
    "pakodies": ["pakoda", "pakora", "bhajji"],
    "pakora": ["pakoda", "bhajiya"],
}

REGIONAL_RULES = [
    ("Gujarati", [
        "dhokla", "khaman", "thepla", "khakhra", "handvo", "dal dhokli",
        "gujarati", "khandvi", "fafda", "gathiya", "undhiyu", "muthiya",
        "dhebra", "shrikhand", "patra", "sev tameta", "kadhi", "papdi",
    ]),
    ("Punjabi", [
        "punjabi", "sarson ka saag", "makki ki roti", "dal makhani",
        "butter chicken", "shahi paneer", "palak paneer", "matar paneer",
        "kadai paneer", "paneer butter", "rajma", "rajmah", "chole",
        "chhole", "bhature", "amritsari", "tandoori", "lassi", "aloo paratha",
        "paneer parantha", "paneer paratha", "pinni", "panjiri",
    ]),
    ("South Indian", [
        "dosa", "idli", "sambar", "sambhar", "rasam", "uttapam", "uthappam",
        "vada", "medu", "avial", "pongal", "upma", "appam", "puttu",
        "pesarattu", "coconut chutney", "nariyal ki chutney", "bisi bele",
        "tamarind rice", "lemon rice", "curd rice", "payasam", "chettinad",
        "malabar", "kerala", "karnataka", "andhra", "tamil",
    ]),
    ("Maharashtrian", [
        "puranpoli", "puran poli", "pav bhaji", "vada pav", "misal",
        "sabudana", "thalipeeth", "modak", "poha", "kanda poha", "bhel puri",
        "sev puri", "ragda", "batata vada", "koshimbir", "solkadhi",
    ]),
    ("Bengali", [
        "bengali", "rasgulla", "rosogolla", "sandesh", "luchi", "aloo posto",
        "cholar dal", "macher", "mishti doi", "khichuri", "shukto", "bhapa",
        "rasmalai",
    ]),
    ("Rajasthani", [
        "rajasthani", "dal baati", "churma", "gatte", "ker sangri",
        "mirchi vada", "pyaaz kachori", "ghevar", "moong dal halwa",
    ]),
    ("North Indian", [
        "chapati", "roti", "phulka", "parantha", "paratha", "poori", "puri",
        "naan", "kulcha", "khichdi", "khitchdi", "pulao", "pulav", "biryani",
        "biriyani", "dal", "tadka", "baghar", "kadhi", "kofta", "sabzi",
        "bhindi", "baingan", "aloo", "gobi", "matar", "paneer", "halwa",
        "kheer", "jalebi", "gulab jamun", "samosa", "kachori", "chaat",
        "raita", "chai", "sharbat", "daliya",
    ]),
]

CATEGORY_RULES = [
    ("Eggs, Meat & Seafood", [
        "chicken", "mutton", "lamb", "goat", "fish", "prawn", "jhinga",
        "shrimp", "crab", "meat", "keema", "beef", "pork", "omelette",
        "omlet", "boiled egg", "fried egg", "poached egg", "baked egg",
        "scrambled egg", "egg drop", "egg curry", "egg bhurji", "anda",
        "ande", "tandoori chicken", "seekh kebab",
    ]),
    ("Breads & Rotis", [
        "roti", "chapati", "parantha", "paratha", "poori", "puri", "naan",
        "kulcha", "thepla", "khakhra", "bhature", "bhatura", "luchi",
        "puranpoli", "puran poli", "bread", "toast", "bun", "sandwich",
        "pav", "bagel", "croissant", "roti/chapatti",
    ]),
    ("Rice & Biryani", [
        "rice", "biryani", "biriyani", "pulao", "pulav", "khichdi",
        "khitchdi", "khichri", "khichuri", "pongal", "tehri", "jeera rice",
        "lemon rice", "curd rice", "tamarind rice", "fried rice",
    ]),
    ("Dal & Lentils", [
        "dal", "daal", "dhal", "sambar", "sambhar", "rasam", "rajmah",
        "rajma", "chole", "chhole", "chana", "channa", "moong", "masoor",
        "urad", "toor", "arhar", "lentil", "kadhi", "dal dhokli",
    ]),
    ("Breakfast & Tiffin", [
        "idli", "dosa", "uttapam", "upma", "poha", "dhokla", "khaman",
        "handvo", "vada", "daliya", "oats", "porridge", "pancake",
        "cereal", "flakes", "muesli", "appam", "puttu",
    ]),
    ("Snacks & Street Food", [
        "samosa", "kachori", "pakora", "pakoda", "pakodies", "chaat",
        "bhel", "sev", "namkeen", "bhujia", "chips", "mathri", "papdi",
        "chakli", "murukku", "cutlet", "patty", "patties", "roll",
        "tikki", "noodles", "pasta", "macaroni", "pizza", "burger",
        "biscuit", "cookie", "cracker", "rusk", "khari",
    ]),
    ("Sweets & Desserts", [
        "halwa", "kheer", "payasam", "ladoo", "laddu", "barfi", "burfi",
        "gulab jamun", "jalebi", "rasgulla", "rasmalai", "kulfi",
        "ice cream", "cake", "pastry", "pudding", "custard", "mousse",
        "chocolate", "candy", "toffee", "shrikhand", "kalakand", "peda",
        "rasbhari", "shahi tukre", "jelly", "brownie", "muffin", "tart",
        "cheesecake", "jam", "marmalade",
    ]),
    ("Beverages", [
        "tea", "chai", "coffee", "lassi", "chaas", "buttermilk", "juice",
        "sharbat", "shake", "milkshake", "smoothie", "squash", "soda",
        "cola", "drink", "beverage", "water", "thandai", "jaljeera",
        "lemonade", "cocoa", "nimbu pani",
    ]),
    ("Chutneys, Pickles & Condiments", [
        "chutney", "pickle", "achaar", "achar", "sauce", "ketchup",
        "dressing", "dip", "mayonnaise", "masala", "spice", "baghar",
        "tadka", "seasoning", "vinegar", "spread", "butter", "ghee", "oil",
    ]),
    ("Salads & Raita", [
        "raita", "salad", "kachumber", "koshimbir", "curd", "yogurt",
        "dahi",
    ]),
    ("Soups", ["soup", "consomme", "broth", "stock", "shorba"]),
    ("Curries & Sabzi", [
        "curry", "sabzi", "sabji", "paneer", "saag", "bharta", "bhartha",
        "bhaji", "kofta", "korma", "do pyaza", "masala", "avial", "poriyal",
        "fried", "stir fry", "stew", "gravy",
    ]),
]

NON_VEG_RE = re.compile(
    r"\b(?:chicken|mutton|lamb|goat|beef|pork|fish|prawn|prawns|jhinga|"
    r"shrimp|crab|meat|keema|bacon|ham|salami|sausage|turkey|duck|tuna|"
    r"salmon|rohu|pomfret|hilsa|anchovy|gelatin)\b",
    re.IGNORECASE,
)
EGG_RE = re.compile(
    r"\b(?:egg|eggs|omelette|omlet|omelet|anda|ande|bhurji)\b",
    re.IGNORECASE,
)
VEG_OVERRIDE_RE = re.compile(
    r"\b(?:vegetarian|vegan|eggless|mock\s+meat|soya\s+keema|veg\s+keema)\b",
    re.IGNORECASE,
)
VEG_POSITIVE_RE = re.compile(
    r"\b(?:paneer|dal|daal|roti|chapati|parantha|paratha|poori|puri|idli|"
    r"dosa|uttapam|sambar|rasam|dhokla|khaman|thepla|khakhra|handvo|"
    r"upma|poha|khichdi|khitchdi|pulao|sabzi|sabji|saag|raita|chutney|"
    r"lassi|chaas|chai|tea|coffee|halwa|kheer|ladoo|barfi|jalebi|"
    r"gulab jamun|samosa|pakora|aloo|gobi|matar|bhindi|baingan|palak|"
    r"rajma|rajmah|chole|vegetable|fruit|milk|curd|dahi|ghee|atta|flour)\b",
    re.IGNORECASE,
)


def clean_space(val: object) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    return re.sub(r"\s+", " ", str(val).strip())


def parse_indian_and_english_names(food_name: str) -> tuple[str, str, str]:
    """
    Extracts (indian_name, english_name, alternative_names) from INDB / PackSense food names.
    Handles formats like:
    - 'Hot tea (Garam Chai)'
    - 'Prawn curry (with coconut) (Jhinga curry)'
    - 'Sweet split chickpea roti (Sweet channa dal roti/Puranpoli)'
    - 'Mutton biryani/biriyani'
    """
    cleaned = clean_space(food_name)
    if not cleaned:
        return "", "", ""

    paren_groups = re.findall(r"\(([^()]+)\)", cleaned)
    base_part = clean_space(re.sub(r"\([^()]*\)", "", cleaned))

    alt_tokens: list[str] = []

    def add_variants(text: str):
        for piece in re.split(r"[/|;]", text):
            p = clean_space(piece)
            if p and p not in alt_tokens:
                alt_tokens.append(p)
            lower_p = p.lower()
            for token, variants in SPELLING_VARIANTS.items():
                if re.search(rf"\b{re.escape(token)}\b", lower_p):
                    for v in variants:
                        replaced = re.sub(rf"\b{re.escape(token)}\b", v, lower_p).strip()
                        if replaced and replaced.lower() not in [x.lower() for x in alt_tokens]:
                            alt_tokens.append(replaced.title())

    add_variants(base_part)
    for grp in paren_groups:
        add_variants(grp)

    if paren_groups:
        # Usually the last parenthetical holds the Indian/Hindi name in INDB
        indian_candidate = clean_space(paren_groups[-1].split("/")[0])
        english_candidate = base_part
    else:
        indian_candidate = clean_space(base_part.split("/")[0])
        english_candidate = base_part

    # Remove the primary name itself from alternative_names
    seen_lower = {cleaned.lower()}
    filtered_alts = []
    for tok in alt_tokens:
        tl = tok.lower()
        if tl not in seen_lower:
            seen_lower.add(tl)
            filtered_alts.append(tok)

    return indian_candidate, english_candidate, "; ".join(filtered_alts)


def infer_regional_cuisine(text: str, dataset_source: str) -> str:
    lower = text.lower()
    matched = []
    for region, keywords in REGIONAL_RULES:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                matched.append(region)
                break
    if matched:
        return matched[0]
    if "Anuvaad" in dataset_source:
        return "Pan-Indian"
    return "Packaged (India)"


def infer_food_category(text: str, record_type: str) -> str:
    lower = text.lower()
    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                return category
    if record_type == "packaged_product":
        return "Packaged Foods & Snacks"
    return "Other Foods"


def infer_dietary_type(text: str, record_type: str) -> str:
    if VEG_OVERRIDE_RE.search(text):
        return "vegetarian"
    if NON_VEG_RE.search(text):
        return "non_vegetarian"
    if EGG_RE.search(text):
        return "eggetarian"
    if record_type in ("traditional_food", "recipe"):
        return "vegetarian"
    if VEG_POSITIVE_RE.search(text):
        return "vegetarian"
    return "unverified"


def build_database() -> None:
    indb = pd.read_csv(PROCESSED_DIR / "indian_food_nutrition_v2.csv", low_memory=False)
    recipes = pd.read_csv(PROCESSED_DIR / "indian_recipes_nutrition.csv", low_memory=False)
    pack_100g = pd.read_csv(PROCESSED_DIR / "indian_food_database_100g_v1.csv", low_memory=False)
    pack_100ml = pd.read_csv(PROCESSED_DIR / "indian_food_database_100ml_v1.csv", low_memory=False)

    recipe_codes = set(recipes["food_code"].astype(str).str.strip())

    # Extract only PackSense records from the v1 combined 100g/100ml files
    pack_100g_only = pack_100g[pack_100g["dataset_source"] == "PackSense India"].copy()
    pack_100ml_only = pack_100ml[pack_100ml["dataset_source"] == "PackSense India"].copy()

    # Preserve ALL original INDB columns except those we standardize explicitly
    original_indb_cols = list(indb.columns)

    # 1) Build INDB portion preserving all 88 original columns
    indb_df = indb.copy()
    indb_df["record_id"] = "INDB_" + indb_df["food_code"].astype(str).str.strip()
    indb_df["dataset_source"] = "Anuvaad INDB 2024.11"
    indb_df["source_record_id"] = indb_df["food_code"].astype(str).str.strip()
    indb_df["is_recipe_record"] = (
        indb_df["food_code"].astype(str).str.strip().isin(recipe_codes)
        | (indb_df["primarysource"].astype(str).str.lower() == "open_source_recipes")
    )
    indb_df["record_type"] = np.where(indb_df["is_recipe_record"], "recipe", "traditional_food")
    indb_df["nutrition_basis"] = "per_100g"
    indb_df["food_name"] = indb_df["food_name"].map(clean_space)
    indb_df["brand"] = ""

    # Standard macro aliases (keeping original carb_g, freesugar_g, fibre_g, sfa_mg, sodium_mg intact!)
    indb_df["fat_g"] = pd.to_numeric(indb_df["fat_g"], errors="coerce")
    indb_df["saturated_fat_g"] = pd.to_numeric(indb_df["sfa_mg"], errors="coerce") / 1000.0
    indb_df["carbohydrates_g"] = pd.to_numeric(indb_df["carb_g"], errors="coerce")
    indb_df["sugars_g"] = pd.NA
    indb_df["free_sugars_g"] = pd.to_numeric(indb_df["freesugar_g"], errors="coerce")
    indb_df["fiber_g"] = pd.to_numeric(indb_df["fibre_g"], errors="coerce")
    indb_df["protein_g"] = pd.to_numeric(indb_df["protein_g"], errors="coerce")
    indb_df["sodium_mg"] = pd.to_numeric(indb_df["sodium_mg"], errors="coerce")
    indb_df["sodium_g"] = indb_df["sodium_mg"] / 1000.0
    indb_df["salt_g"] = indb_df["sodium_g"] * 2.5

    # 2) Build PackSense portion (100g + 100ml) aligned with the same schema
    def format_packsense(df_pack: pd.DataFrame, prefix: str) -> pd.DataFrame:
        out = pd.DataFrame(index=df_pack.index)
        out["record_id"] = prefix + df_pack["source_record_id"].astype(str).str.strip()
        out["dataset_source"] = "PackSense India"
        out["source_record_id"] = df_pack["source_record_id"].astype(str).str.strip()
        out["is_recipe_record"] = False
        out["record_type"] = "packaged_product"
        out["nutrition_basis"] = df_pack["nutrition_basis"].astype(str)
        out["food_name"] = df_pack["food_name"].map(clean_space)
        out["brand"] = df_pack["brand"].map(clean_space)
        out["servings_unit"] = pd.NA
        out["serving_values_available"] = False

        for col in [
            "energy_kcal",
            "fat_g",
            "saturated_fat_g",
            "carbohydrates_g",
            "sugars_g",
            "free_sugars_g",
            "fiber_g",
            "protein_g",
            "salt_g",
            "sodium_g",
            "sodium_mg",
            "nova_group",
            "nova_label_status",
            "data_status",
        ]:
            out[col] = df_pack[col]

        # Populate sodium_mg from sodium_g where missing so sodium_mg is comparable
        sod_g = pd.to_numeric(out["sodium_g"], errors="coerce")
        out["sodium_mg"] = sod_g * 1000.0
        return out

    pack_100g_df = format_packsense(pack_100g_only, "PACK100G_")
    pack_100ml_df = format_packsense(pack_100ml_only, "PACK100ML_")

    combined = pd.concat([indb_df, pack_100g_df, pack_100ml_df], ignore_index=True)

    # 3) Enrich names, regional cuisine, food category, dietary type
    parsed = combined["food_name"].map(parse_indian_and_english_names)
    combined["indian_name"] = [p[0] for p in parsed]
    combined["english_name"] = [p[1] for p in parsed]
    combined["alternative_names"] = [p[2] for p in parsed]

    combined_text = (
        combined["food_name"]
        + " "
        + combined["indian_name"]
        + " "
        + combined["alternative_names"]
    )
    combined["regional_cuisine"] = [
        infer_regional_cuisine(txt, src)
        for txt, src in zip(combined_text, combined["dataset_source"])
    ]
    combined["food_category"] = [
        infer_food_category(txt, rtype)
        for txt, rtype in zip(combined_text, combined["record_type"])
    ]
    combined["dietary_type"] = [
        infer_dietary_type(txt, rtype)
        for txt, rtype in zip(combined_text, combined["record_type"])
    ]

    # 4) Quality & duplicate validation (mark for review; NEVER delete!)
    norm_name = combined["food_name"].str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    norm_brand = combined["brand"].fillna("").astype(str).str.lower().str.strip()

    # Duplicate groups across (norm_name, norm_brand) and cross-source norm_name
    nb_counts = pd.DataFrame({"n": norm_name, "b": norm_brand}).groupby(["n", "b"])["n"].transform("count")
    name_source_counts = combined.groupby(norm_name)["dataset_source"].transform("nunique")

    dup_group_codes = pd.factorize(norm_name)[0] + 1
    is_dup_name_brand = (norm_name != "") & (nb_counts > 1)
    is_cross_source = (norm_name != "") & (name_source_counts > 1)

    combined["is_duplicate_candidate"] = is_dup_name_brand | is_cross_source
    combined["duplicate_group_id"] = np.where(
        combined["is_duplicate_candidate"],
        pd.Series(dup_group_codes).map(lambda x: f"DUP_{x:04d}"),
        "",
    )

    ekcal = pd.to_numeric(combined["energy_kcal"], errors="coerce")
    ekj = pd.to_numeric(combined.get("energy_kj", pd.Series(np.nan, index=combined.index)), errors="coerce")
    prot = pd.to_numeric(combined["protein_g"], errors="coerce")
    carb = pd.to_numeric(combined["carbohydrates_g"], errors="coerce")
    fat = pd.to_numeric(combined["fat_g"], errors="coerce")
    sat = pd.to_numeric(combined["saturated_fat_g"], errors="coerce")
    sug = pd.to_numeric(combined["sugars_g"], errors="coerce")
    salt = pd.to_numeric(combined["salt_g"], errors="coerce")
    sod = pd.to_numeric(combined["sodium_g"], errors="coerce")

    macro_sum = carb.fillna(0) + prot.fillna(0) + fat.fillna(0)
    atwater = carb * 4.0 + prot * 4.0 + fat * 9.0
    kj_ratio = ekj / ekcal.replace(0, np.nan)

    flags_list = [[] for _ in range(len(combined))]

    def flag_rows(mask: pd.Series, label: str):
        for idx in np.where(mask.fillna(False).to_numpy())[0]:
            flags_list[idx].append(label)

    flag_rows(combined["food_name"] == "", "missing_food_name")
    flag_rows(ekcal.isna(), "missing_energy_kcal")
    flag_rows(prot.isna() | carb.isna() | fat.isna(), "missing_core_macros")
    flag_rows((ekcal < 0) | (prot < 0) | (carb < 0) | (fat < 0), "negative_nutrient_value")
    flag_rows(ekcal > 950, "energy_kcal_gt_950")
    flag_rows(macro_sum > 105, "macro_sum_gt_105")
    flag_rows(sug > (carb + 0.5), "sugars_gt_carbohydrates")
    flag_rows(sat > (fat + 0.5), "saturated_fat_gt_fat")
    flag_rows(ekj.notna() & ((kj_ratio < 3.8) | (kj_ratio > 4.5)), "energy_kj_kcal_ratio_mismatch")
    flag_rows((ekcal - atwater).abs() > 150, "energy_macro_mismatch_gt_150")
    flag_rows(salt.notna() & sod.notna() & ((salt - sod * 2.5).abs() > 0.5), "salt_sodium_unit_mismatch")
    flag_rows(
        ~norm_name.str.contains(SALT_EXEMPT_RE) & ((salt > 20) | (sod > 8)),
        "suspected_mg_entered_as_g_salt",
    )
    flag_rows(
        (combined["nutrition_basis"] == "per_100g") & norm_name.str.contains(LIQUID_NAME_RE),
        "liquid_name_in_per_100g",
    )
    flag_rows(
        (combined["nutrition_basis"] == "per_100ml") & norm_name.str.contains(SOLID_NAME_RE),
        "solid_name_in_per_100ml",
    )
    flag_rows(
        (combined["dataset_source"] == "Anuvaad INDB 2024.11")
        & (combined["servings_unit"].isna() | (combined["servings_unit"].astype(str).str.strip() == "")),
        "missing_servings_unit",
    )
    flag_rows(is_dup_name_brand, "duplicate_name_and_brand")
    flag_rows(is_cross_source, "cross_source_name_overlap")

    combined["quality_flags"] = [";".join(f) for f in flags_list]
    combined["needs_review"] = combined["quality_flags"] != ""
    combined["quality_status"] = np.where(
        combined["needs_review"],
        "needs_review",
        "verified_clean",
    )

    combined["search_text"] = (
        combined["food_name"].fillna("")
        + " | "
        + combined["indian_name"].fillna("")
        + " | "
        + combined["english_name"].fillna("")
        + " | "
        + combined["alternative_names"].fillna("")
        + " | "
        + combined["regional_cuisine"].fillna("")
        + " | "
        + combined["food_category"].fillna("")
        + " | "
        + combined["brand"].fillna("")
    ).str.lower()

    # Order columns cleanly: core standardized columns first, followed by all preserved original INDB columns
    core_cols = [
        "record_id",
        "dataset_source",
        "source_record_id",
        "record_type",
        "is_recipe_record",
        "nutrition_basis",
        "food_name",
        "indian_name",
        "english_name",
        "alternative_names",
        "regional_cuisine",
        "food_category",
        "dietary_type",
        "brand",
        "servings_unit",
        "serving_values_available",
        "energy_kcal",
        "fat_g",
        "saturated_fat_g",
        "carbohydrates_g",
        "sugars_g",
        "free_sugars_g",
        "fiber_g",
        "protein_g",
        "salt_g",
        "sodium_g",
        "sodium_mg",
        "nova_group",
        "nova_label_status",
        "quality_status",
        "quality_flags",
        "needs_review",
        "is_duplicate_candidate",
        "duplicate_group_id",
        "search_text",
    ]
    preserved_extra_cols = [c for c in original_indb_cols if c not in core_cols]
    final_cols = core_cols + preserved_extra_cols
    combined = combined[final_cols]

    out_csv = PROCESSED_DIR / "nutriscan_indian_food_database_v2.csv"
    combined.to_csv(out_csv, index=False, encoding="utf-8-sig")

    # Export compact offline bundle of all 1,014 INDB Indian foods & recipes for the mobile app
    indb_export = combined[combined["dataset_source"] == "Anuvaad INDB 2024.11"].copy()

    def clean_num(val, decimals=2):
        if pd.isna(val):
            return None
        return round(float(val), decimals)

    mobile_records = []
    for _, r in indb_export.iterrows():
        mobile_records.append({
            "id": r["record_id"],
            "code": r["source_record_id"],
            "name": r["food_name"],
            "indianName": r["indian_name"],
            "englishName": r["english_name"],
            "altNames": r["alternative_names"],
            "region": r["regional_cuisine"],
            "category": r["food_category"],
            "dietaryType": r["dietary_type"],
            "recordType": r["record_type"],
            "isRecipe": bool(r["is_recipe_record"]),
            "basis": r["nutrition_basis"],
            "servingUnit": "" if pd.isna(r["servings_unit"]) else str(r["servings_unit"]).strip(),
            "servingKcal": clean_num(r.get("unit_serving_energy_kcal"), 1),
            "kcal": clean_num(r["energy_kcal"], 1),
            "protein": clean_num(r["protein_g"], 2),
            "carbs": clean_num(r["carbohydrates_g"], 2),
            "fat": clean_num(r["fat_g"], 2),
            "satFat": clean_num(r["saturated_fat_g"], 2),
            "freeSugar": clean_num(r["free_sugars_g"], 2),
            "fiber": clean_num(r["fiber_g"], 2),
            "sodiumMg": clean_num(r["sodium_mg"], 1),
            "calciumMg": clean_num(r.get("calcium_mg"), 1),
            "ironMg": clean_num(r.get("iron_mg"), 2),
            "potassiumMg": clean_num(r.get("potassium_mg"), 1),
            "vitCMg": clean_num(r.get("vitc_mg"), 2),
            "qualityStatus": r["quality_status"],
            "qualityFlags": r["quality_flags"],
            "needsReview": bool(r["needs_review"]),
            "source": r["dataset_source"],
        })

    mobile_json = APP_DATA_DIR / "indianFoodsCore.json"
    mobile_json.write_text(
        json.dumps(mobile_records, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # Write build report
    report_lines = [
        "NUTRISCAN INDIAN FOOD DATABASE v2 BUILD REPORT",
        "=" * 55,
        f"Output CSV: {out_csv}",
        f"Mobile Offline JSON: {mobile_json} ({len(mobile_records)} Indian/recipe records)",
        f"Total combined records: {len(combined)}",
        f"Total columns (core + all preserved INDB nutrient columns): {len(combined.columns)}",
        "",
        "Dataset sources:",
        combined["dataset_source"].value_counts().to_string(),
        "",
        "Record types:",
        combined["record_type"].value_counts().to_string(),
        "",
        "Nutrition basis:",
        combined["nutrition_basis"].value_counts().to_string(),
        "",
        "Regional cuisines:",
        combined["regional_cuisine"].value_counts().to_string(),
        "",
        "Food categories:",
        combined["food_category"].value_counts().to_string(),
        "",
        "Dietary types:",
        combined["dietary_type"].value_counts().to_string(),
        "",
        "Quality status:",
        combined["quality_status"].value_counts().to_string(),
        "",
        f"Duplicate candidate rows flagged: {int(combined['is_duplicate_candidate'].sum())}",
        "Original NOVA dataset and nova_model.joblib were NOT modified.",
    ]
    report_path = REPORTS_DIR / "nutriscan_indian_food_database_v2_build_report.txt"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")

    print("Built:", out_csv, f"({len(combined)} rows, {len(combined.columns)} cols)")
    print("Mobile JSON:", mobile_json, f"({len(mobile_records)} rows)")
    print("Report:", report_path)


if __name__ == "__main__":
    build_database()
