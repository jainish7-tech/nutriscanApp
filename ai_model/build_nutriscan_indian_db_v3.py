"""
Build NutriScan Indian Food Database v3 (`dataset/processed/nutriscan_indian_food_database_v3.csv`).

Phase 2 Bug Fixes & Safety Improvements:
- Preserves ALL 8,768 records (1,014 INDB + 7,754 PackSense) and ALL original INDB nutrient columns.
- Never modifies original datasets, v1/v2 datasets, `nova_training_data.csv`, or `nova_model.joblib`.
- Bug 1: Removes `food_category` from `search_text` so category names do not pollute dish searches.
- Bug 2: Adds `barcode`, `dedupe_signature`, `is_duplicate_candidate`, and `duplicate_group_id`.
- Bug 3: Classifies PackSense packaged items strictly using `ingredients_text` when available;
  otherwise marks `unverified` (never guesses vegetarian/non-veg from product name alone).
- Bug 4: Corrects the 7 ambiguous INDB stock/consomme/kebab records (`ASC068`, `BFP059`, `BFP062`,
  `BFP066`, `BFP067`, `ASC237`, `BFP198`) to `unverified` due to absent recipe ingredient text.
- Bug 5: Distinguishes `nutrition_verification_status` (`verified`, `unverified`, `needs_review`).
- Bug 6: Categorizes spice mixes (e.g., `PACK100G_8901774002509` Badshah Chicken Biryani Masala)
  under condiments/spices and uses ingredient evidence (or `unverified` if missing).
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

# Spice/condiment rules are checked BEFORE meat/rice so "Chicken Biryani Masala"
# is categorized as Condiments/Spices, never Eggs/Meat or Rice/Biryani.
SPICE_MIX_RE = re.compile(
    r"\b(?:masala|spice\s*mix|spice\s*blend|seasoning|curry\s*powder|"
    r"biryani\s*mix|garam\s*masala|gravy\s*mix|recipe\s*mix)\b",
    re.IGNORECASE,
)

CATEGORY_RULES = [
    ("Chutneys, Pickles & Condiments", [
        "chutney", "pickle", "achaar", "achar", "sauce", "ketchup",
        "dressing", "dip", "mayonnaise", "masala", "spice", "baghar",
        "tadka", "seasoning", "vinegar", "spread", "butter", "ghee", "oil",
        "gravy mix", "recipe mix", "biryani mix",
    ]),
    ("Eggs, Meat & Seafood", [
        "chicken", "mutton", "lamb", "goat", "fish", "prawn", "jhinga",
        "shrimp", "crab", "meat", "keema", "beef", "pork", "omelette",
        "omlet", "boiled egg", "fried egg", "poached egg", "baked egg",
        "scrambled egg", "egg drop", "egg curry", "egg bhurji", "anda",
        "ande", "tandoori chicken", "seekh kebab", "boti kebab", "shammi kebab",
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
    ("Salads & Raita", [
        "raita", "salad", "kachumber", "koshimbir", "curd", "yogurt", "dahi",
    ]),
    ("Soups", ["soup", "consomme", "broth", "stock", "shorba"]),
    ("Curries & Sabzi", [
        "curry", "sabzi", "sabji", "paneer", "saag", "bharta", "bhartha",
        "bhaji", "kofta", "korma", "do pyaza", "avial", "poriyal",
        "fried", "stir fry", "stew", "gravy",
    ]),
]

NON_VEG_RE = re.compile(
    r"\b(?:chicken|mutton|lamb|goat|beef|pork|fish|prawn|prawns|jhinga|"
    r"shrimp|crab|meat|keema|bacon|ham|salami|sausage|turkey|duck|tuna|"
    r"salmon|rohu|pomfret|hilsa|anchovy|gelatin|rennet|carmine|lard|tallow|bone)\b",
    re.IGNORECASE,
)
EGG_RE = re.compile(
    r"\b(?:egg|eggs|omelette|omlet|omelet|anda|ande|bhurji|albumen|ovalbumin)\b",
    re.IGNORECASE,
)
EGG_FREE_RE = re.compile(
    r"\b(?:eggless|egg-free|egg\s*free|without\s+egg)\b",
    re.IGNORECASE,
)
VEG_OVERRIDE_RE = re.compile(
    r"\b(?:vegetarian|vegan|eggless|mock\s+meat|soya\s+keema|veg\s+keema)\b",
    re.IGNORECASE,
)
AMBIGUOUS_INGREDIENT_RE = re.compile(
    r"\b(?:e471|e472|emulsifier|animal|enzyme|rennet|gelatin|flavouring|flavoring)\b",
    re.IGNORECASE,
)

# Bug 4: INDB codes lacking recipe ingredient details whose names are dietary-ambiguous
INDB_UNVERIFIED_CODES = {
    "ASC068",  # Brown stock
    "BFP059",  # Mixed stock
    "BFP062",  # White stock
    "BFP066",  # Consomme au julienne
    "BFP067",  # Consomme au vermicelli
    "ASC237",  # Shammi kebab
    "BFP198",  # Boti kebab
}


def clean_space(val: object) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    return re.sub(r"\s+", " ", str(val).strip())


def parse_indian_and_english_names(food_name: str) -> tuple[str, str, str]:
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
        indian_candidate = clean_space(paren_groups[-1].split("/")[0])
        english_candidate = base_part
    else:
        indian_candidate = clean_space(base_part.split("/")[0])
        english_candidate = base_part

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
    for region, keywords in REGIONAL_RULES:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                return region
    if "Anuvaad" in dataset_source:
        return "Pan-Indian"
    return "Packaged (India)"


def infer_food_category(text: str, record_type: str, categories_tags: str = "") -> str:
    lower = text.lower()
    cat_lower = (categories_tags or "").lower()

    # Bug 6: Prioritize spice/condiment classification when product is a spice/masala mix
    if SPICE_MIX_RE.search(lower) or "en:spices" in cat_lower or "en:spice-blends" in cat_lower:
        return "Chutneys, Pickles & Condiments"

    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                return category
    if record_type == "packaged_product":
        return "Packaged Foods & Snacks"
    return "Other Foods"


def load_packsense_ingredients_map() -> dict[str, str]:
    """
    Loads verified ingredient text from existing PackSense ingredient files (read-only).
    """
    ing_map: dict[str, str] = {}
    sources = [
        PROCESSED_DIR / "packsense_group1_ingredients_v1.csv",
        PROCESSED_DIR / "packsense_group2_ingredients_v2.csv",
        PROCESSED_DIR / "packsense_ingredient_samples_combined_v1.csv",
    ]
    for path in sources:
        if not path.exists():
            continue
        df = pd.read_csv(path, dtype={"code": str}, low_memory=False)
        if "code" not in df.columns or "ingredients_text" not in df.columns:
            continue
        for _, row in df.iterrows():
            code = clean_space(row.get("code"))
            ing = clean_space(row.get("ingredients_text"))
            if code and ing and ing.lower() != "nan":
                if code not in ing_map or len(ing) > len(ing_map[code]):
                    ing_map[code] = ing
    return ing_map


def classify_indb_dietary(food_code: str, food_name: str, alt_text: str) -> tuple[str, str]:
    if food_code in INDB_UNVERIFIED_CODES:
        return "unverified", "insufficient_no_ingredients"
    combined = f"{food_name} {alt_text}"
    if VEG_OVERRIDE_RE.search(combined):
        return "vegetarian", "indb_name_explicit"
    if NON_VEG_RE.search(combined):
        return "non_vegetarian", "indb_name_explicit"
    if EGG_RE.search(combined) and not EGG_FREE_RE.search(combined):
        return "eggetarian", "indb_name_explicit"
    return "vegetarian", "indb_traditional_dish"


def classify_packsense_dietary(ingredients_text: str) -> tuple[str, str]:
    """
    Bug 3 & Bug 6:
    Never mark packaged products vegetarian or non-vegetarian based only on their names.
    Require actual ingredients_text; otherwise return 'unverified'.
    """
    ing = clean_space(ingredients_text)
    if not ing or len(ing) < 8:
        return "unverified", "insufficient_no_ingredients"

    ing_no_egg_free = EGG_FREE_RE.sub("", ing)

    if NON_VEG_RE.search(ing_no_egg_free):
        return "non_vegetarian", "ingredients_text"
    if EGG_RE.search(ing_no_egg_free):
        return "eggetarian", "ingredients_text"
    if AMBIGUOUS_INGREDIENT_RE.search(ing_no_egg_free):
        return "unverified", "ambiguous_ingredients"
    return "vegetarian", "ingredients_text"


def build_database() -> None:
    indb = pd.read_csv(PROCESSED_DIR / "indian_food_nutrition_v2.csv", low_memory=False)
    recipes = pd.read_csv(PROCESSED_DIR / "indian_recipes_nutrition.csv", low_memory=False)
    pack_100g = pd.read_csv(PROCESSED_DIR / "indian_food_database_100g_v1.csv", low_memory=False)
    pack_100ml = pd.read_csv(PROCESSED_DIR / "indian_food_database_100ml_v1.csv", low_memory=False)

    # Read categories_tags from packsense_as_sold_100g_v2 / 100ml_v2 (read-only) for spice classification
    ps_meta_100g = pd.read_csv(
        PROCESSED_DIR / "packsense_as_sold_100g_v2.csv",
        dtype={"code": str},
        usecols=["code", "categories_tags"],
        low_memory=False,
    )
    ps_meta_100ml = pd.read_csv(
        PROCESSED_DIR / "packsense_as_sold_100ml_v2.csv",
        dtype={"code": str},
        usecols=["code", "categories_tags"],
        low_memory=False,
    )
    categories_by_code = {}
    for meta_df in (ps_meta_100g, ps_meta_100ml):
        for _, r in meta_df.iterrows():
            c = clean_space(r["code"])
            ct = clean_space(r["categories_tags"])
            if c and ct:
                categories_by_code[c] = ct

    ingredients_by_code = load_packsense_ingredients_map()
    recipe_codes = set(recipes["food_code"].astype(str).str.strip())

    pack_100g_only = pack_100g[pack_100g["dataset_source"] == "PackSense India"].copy()
    pack_100ml_only = pack_100ml[pack_100ml["dataset_source"] == "PackSense India"].copy()

    original_indb_cols = list(indb.columns)

    # 1) INDB portion preserving all original columns
    indb_df = indb.copy()
    indb_df["record_id"] = "INDB_" + indb_df["food_code"].astype(str).str.strip()
    indb_df["dataset_source"] = "Anuvaad INDB 2024.11"
    indb_df["source_record_id"] = indb_df["food_code"].astype(str).str.strip()
    indb_df["barcode"] = ""
    indb_df["is_recipe_record"] = (
        indb_df["food_code"].astype(str).str.strip().isin(recipe_codes)
        | (indb_df["primarysource"].astype(str).str.lower() == "open_source_recipes")
    )
    indb_df["record_type"] = np.where(indb_df["is_recipe_record"], "recipe", "traditional_food")
    indb_df["nutrition_basis"] = "per_100g"
    indb_df["food_name"] = indb_df["food_name"].map(clean_space)
    indb_df["brand"] = ""
    indb_df["ingredients_text"] = ""
    indb_df["categories_tags"] = ""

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

    # 2) PackSense portion
    def format_packsense(df_pack: pd.DataFrame, prefix: str) -> pd.DataFrame:
        out = pd.DataFrame(index=df_pack.index)
        codes = df_pack["source_record_id"].astype(str).str.strip()
        out["record_id"] = prefix + codes
        out["dataset_source"] = "PackSense India"
        out["source_record_id"] = codes
        out["barcode"] = codes
        out["is_recipe_record"] = False
        out["record_type"] = "packaged_product"
        out["nutrition_basis"] = df_pack["nutrition_basis"].astype(str)
        out["food_name"] = df_pack["food_name"].map(clean_space)
        out["brand"] = df_pack["brand"].map(clean_space)
        out["ingredients_text"] = codes.map(lambda c: ingredients_by_code.get(c, ""))
        out["categories_tags"] = codes.map(lambda c: categories_by_code.get(c, ""))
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

        sod_g = pd.to_numeric(out["sodium_g"], errors="coerce")
        out["sodium_mg"] = sod_g * 1000.0
        return out

    pack_100g_df = format_packsense(pack_100g_only, "PACK100G_")
    pack_100ml_df = format_packsense(pack_100ml_only, "PACK100ML_")

    combined = pd.concat([indb_df, pack_100g_df, pack_100ml_df], ignore_index=True)

    # 3) Names, regional cuisine, category, and evidence-based dietary classification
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
        infer_food_category(txt, rtype, ctags)
        for txt, rtype, ctags in zip(
            combined_text, combined["record_type"], combined["categories_tags"]
        )
    ]

    diet_results = []
    for _, r in combined.iterrows():
        if r["dataset_source"] == "Anuvaad INDB 2024.11":
            diet_results.append(
                classify_indb_dietary(
                    r["source_record_id"], r["food_name"], r["alternative_names"]
                )
            )
        else:
            diet_results.append(classify_packsense_dietary(r["ingredients_text"]))

    combined["dietary_type"] = [d[0] for d in diet_results]
    combined["dietary_evidence"] = [d[1] for d in diet_results]

    # 4) Duplicate & quality flags (no deletion!)
    norm_name = combined["food_name"].str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    norm_brand = combined["brand"].fillna("").astype(str).str.lower().str.strip()
    combined["dedupe_signature"] = norm_name + "||" + norm_brand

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

    # Bug 5: Distinguish Verified (clean curated INDB), Unverified (unflagged crowdsourced PackSense),
    # and Needs Review (flagged records).
    combined["nutrition_verification_status"] = np.where(
        combined["needs_review"],
        "needs_review",
        np.where(
            combined["dataset_source"] == "Anuvaad INDB 2024.11",
            "verified",
            "unverified",
        ),
    )

    # Bug 1: Exclude food_category from search_text so category labels do not create false positives!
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
        + combined["brand"].fillna("")
        + " | "
        + combined["barcode"].fillna("")
    ).str.lower()

    core_cols = [
        "record_id",
        "dataset_source",
        "source_record_id",
        "barcode",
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
        "dietary_evidence",
        "brand",
        "ingredients_text",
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
        "nutrition_verification_status",
        "quality_status",
        "quality_flags",
        "needs_review",
        "is_duplicate_candidate",
        "duplicate_group_id",
        "dedupe_signature",
        "search_text",
    ]
    preserved_extra_cols = [c for c in original_indb_cols if c not in core_cols]
    final_cols = core_cols + preserved_extra_cols
    combined = combined[final_cols]

    out_csv = PROCESSED_DIR / "nutriscan_indian_food_database_v3.csv"
    combined.to_csv(out_csv, index=False, encoding="utf-8-sig")

    # Export offline mobile JSON (1,014 INDB records)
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
            "barcode": "",
            "name": r["food_name"],
            "indianName": r["indian_name"],
            "englishName": r["english_name"],
            "altNames": r["alternative_names"],
            "region": r["regional_cuisine"],
            "category": r["food_category"],
            "dietaryType": r["dietary_type"],
            "dietaryEvidence": r["dietary_evidence"],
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
            "nutritionStatus": r["nutrition_verification_status"],
            "qualityStatus": r["quality_status"],
            "qualityFlags": r["quality_flags"],
            "needsReview": bool(r["needs_review"]),
            "isDuplicateCandidate": bool(r["is_duplicate_candidate"]),
            "duplicateGroupId": r["duplicate_group_id"],
            "source": r["dataset_source"],
        })

    mobile_json = APP_DATA_DIR / "indianFoodsCore.json"
    mobile_json.write_text(
        json.dumps(mobile_records, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    report_lines = [
        "NUTRISCAN INDIAN FOOD DATABASE v3 BUILD REPORT (BUGFIX & SAFETY)",
        "=" * 62,
        f"Output CSV: {out_csv}",
        f"Mobile Offline JSON: {mobile_json} ({len(mobile_records)} records)",
        f"Total combined records: {len(combined)}",
        f"Total columns: {len(combined.columns)}",
        "",
        "Dietary types:",
        combined["dietary_type"].value_counts().to_string(),
        "",
        "Dietary evidence:",
        combined["dietary_evidence"].value_counts().to_string(),
        "",
        "Nutrition verification status:",
        combined["nutrition_verification_status"].value_counts().to_string(),
        "",
        "Food categories:",
        combined["food_category"].value_counts().to_string(),
        "",
        f"PackSense records with ingredients_text attached: {int((combined['ingredients_text'] != '').sum())}",
        "Original v1/v2 datasets, nova_training_data.csv, and nova_model.joblib were NOT modified.",
    ]
    report_path = REPORTS_DIR / "nutriscan_indian_food_database_v3_build_report.txt"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")

    print("Built v3:", out_csv, f"({len(combined)} rows, {len(combined.columns)} cols)")
    print("Report:", report_path)


if __name__ == "__main__":
    build_database()
