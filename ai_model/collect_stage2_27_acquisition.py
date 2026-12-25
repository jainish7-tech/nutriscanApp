from __future__ import annotations

import json
import re
import signal
import socket
import sys
import urllib.parse
from collections import Counter
from pathlib import Path
from PIL import Image, ImageOps

from audit_and_split_food_images_v1 import compute_blur_score, compute_dhash, hamming_distance
from collect_indian_food_images_v1 import (
    ALLOWED_LICENSE_RE,
    DISALLOWED_LICENSE_RE,
    NON_PHOTO_TITLE_RE,
    safe_extension,
)
from collect_stage2_11_supplemental import (
    MAX_BYTES,
    MIN_HEIGHT,
    OUT_SUPP_MANIFEST_CSV,
    normalize_commons_file_key,
)
from collect_stage2_15_supplemental_v2 import OUT_V2_MANIFEST_CSV, STRICT_REJECT_DESC_RE
from collect_stage2_17_supplemental_v3 import OUT_V3_MANIFEST_CSV
from collect_stage2_21_supplemental_v4 import EXTRA_ANTI_CONTAMINATION_RE, OUT_V4_MANIFEST_CSV, attribution_note
from collect_stage2_23_supplemental_v5 import OUT_V5_MANIFEST_CSV
from collect_stage2_26_expanded import (
    MAX_ASPECT_226,
    MIN_BLUR_226,
    NEAR_DUP_BITS_226,
    OUT_S226_MANIFEST_CSV,
    S226_DIR,
    download_binary_fast,
    fetch_commons_meta_polite,
    list_cat_paginated,
    query_archive_cc,
    query_openverse_by_source,
    query_wiki_polite,
    query_wp_photos,
    search_commons_paginated,
)
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows


S227_DIR = DATASET_DIR / "supplemental_stage2_27_v1"
S227_CKPT_DIR = S227_DIR / "_checkpoints"

OUT_S227_MANIFEST_CSV = S227_DIR / "supplemental_stage2_27_candidate_manifest_v1.csv"
OUT_S227_AUDIT_CSV = S227_DIR / "supplemental_stage2_27_source_license_audit_v1.csv"
OUT_S227_REVIEW_CSV = S227_DIR / "human_review_supplemental_stage2_27_v1.csv"
OUT_S227_REPORT_TXT = S227_DIR / "supplemental_stage2_27_collection_report_v1.txt"


# Stage 2.27 priorities follow Stage 2.25 confirmed KEEP baseline:
# For 5 classes completed in Stage 2.26 (dabeli, kathi_roll, kofta, vada_pav, dal),
# ONLY query genuinely new / unexplored sub-categories & deep Openverse pages (7..10) so we do not repeat Stage 2.26.
# For the 10 remaining classes (pakora..pani_puri), run full multi-source queries capped cleanly.
S227_TARGETS = [
    {
        "food_label": "dabeli",
        "confirmed_keep": 15,
        "cap": 80,
        "commons_categories": ["Category:Gujarati snacks", "Category:Indian snacks"],
        "commons_searches": ["kutchi dabeli bhuj", "kacchi dabheli", "dabeli chaat"],
        "wiki_pages": [],
        "openverse_terms": ["kutchi dabeli", "dabeli"],
        "openverse_sources": ["rawpixel", "stocksnap", "nappy"],
        "openverse_pages": (1, 4),
        "wp_terms": [],
        "archive_terms": [],
        "include_re": re.compile(r"(?:dabeli|daabeli|dabheli|kutchi\s*dabeli|kacchi\s*dabeli|દાબેલી|दाबेली)", re.I),
        "exclude_re": re.compile(r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|khallit|al-dabe|khallet|fleurs|arbres|pav\s+bhaji|vada\s+pav|burger|double\s+decker|doubles|caravelle|alitalia|jazz)\b", re.I),
    },
    {
        "food_label": "kathi_roll",
        "confirmed_keep": 33,
        "cap": 70,
        "commons_categories": ["Category:Street food in Kolkata", "Category:Street food in West Bengal"],
        "commons_searches": ["nizam kathi roll", "kolkata chicken roll", "veg kathi roll", "mutton kathi roll", "double egg roll kolkata"],
        "wiki_pages": [],
        "openverse_terms": ["kathi roll", "kati roll", "egg roll kolkata", "chicken roll kolkata", "paneer kathi roll"],
        "openverse_sources": ["flickr", "wikimedia"],
        "openverse_pages": (7, 10),
        "wp_terms": [],
        "archive_terms": [],
        "include_re": re.compile(r"(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kaati\s*roll|kathi_roll|kati_roll|kolkata.*roll|egg\s*roll.*kolkata|chicken\s*roll.*kolkata|nizam.*roll|কাঠি|काठी)", re.I),
        "exclude_re": re.compile(r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|film\s+roll|cotton\s+roll|pork\s+roll|burrito|shawarma|city\s+bus|trishaw|rickshaw|vietnamese|metro\s+line|tanks)\b", re.I),
    },
    {
        "food_label": "kofta",
        "confirmed_keep": 40,
        "cap": 60,
        "commons_categories": ["Category:Meatballs of India", "Category:Indian curries"],
        "commons_searches": ["shahi kofta", "gobhi kofta", "gobi kofta", "kaju kofta", "banana kofta", "veg kofta curry"],
        "wiki_pages": [],
        "openverse_terms": ["malai kofta", "kofta curry", "paneer kofta", "vegetable kofta"],
        "openverse_sources": ["flickr", "wikimedia"],
        "openverse_pages": (7, 10),
        "wp_terms": [],
        "archive_terms": [],
        "include_re": re.compile(r"(?:malai\s*kofta|lauki\s*kofta|paneer\s*kofta|nargisi\s*kofta|punjabi\s*kofta|shahi\s*kofta|gobhi\s*kofta|veg(?:etable)?\s*kofta|palak\s*kofta|aloo\s*koftas?|indian\s*kofta|kofta\s*curry|\bkoftas?\b|कोफ्ता|কোফতা)", re.I),
        "exclude_re": re.compile(r"\b(?:turkish|istanbul|ankara|izmir|lebanese|armenian|iranian|persian|syrian|iraqi|egyptian|greek|balkan|bulgarian|kebab|kebap|köfte|çiğ\s*köfte|izgara|adana|koobideh|falafel|tabbouleh|lahmacun|baklava|kibbeh|cevap|börek|swedish\s+meatball|ikea|arabic\s*mixed|kofta\s+biryani|kofta\s+nihari)\b", re.I),
    },
    {
        "food_label": "vada_pav",
        "confirmed_keep": 43,
        "cap": 60,
        "commons_categories": ["Category:Maharashtrian snacks", "Category:Snacks of India"],
        "commons_searches": ["mumbai vadapav", "cheese vada pav", "jumbo vada pav", "vada pao"],
        "wiki_pages": [],
        "openverse_terms": ["vada pav", "wada pav", "vadapav"],
        "openverse_sources": ["flickr", "wikimedia"],
        "openverse_pages": (7, 10),
        "wp_terms": [],
        "archive_terms": [],
        "include_re": re.compile(r"(?:vada\s*pav|wada\s*pav|vad\s*pav|vada\s*pao|vadapav|vadapao|wadapav|वडा\s*पाव|वड़ा\s*पाव|વડાપાંવ)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|pav\s+bhaji|misal|samosa\s+pav|medu\s+vada|dahi\s+vada|idli\s+vada|sabudana\s+vada)\b", re.I),
    },
    {
        "food_label": "dal",
        "confirmed_keep": 49,
        "cap": 60,
        "commons_categories": ["Category:Lentil dishes"],
        "commons_searches": ["black dal makhani", "yellow dal tadka", "chana dal fry"],
        "wiki_pages": [],
        "openverse_terms": ["dal tadka", "dal makhani", "dal fry"],
        "openverse_sources": ["flickr", "wikimedia"],
        "openverse_pages": (7, 10),
        "wp_terms": [],
        "archive_terms": [],
        "include_re": re.compile(r"\b(?:dal\s+tadka|tadka\s+dal|dal\s+makhani|dal\s+fry|toor\s+dal|arhar\s+dal|moong\s+dal|masoor\s+dal|urad\s+dal|chana\s+dal|yellow\s+dal|black\s+dal|indian\s+dal|daal|dhal)\b", re.I),
        "exclude_re": re.compile(r"\b(?:dal\s+lake|kashmir|dalmatian|dallas|salvador|museo|thali|buffet|bati|baati|khichdi|khichuri)\b", re.I),
    },
    {
        "food_label": "pakora",
        "confirmed_keep": 57,
        "cap": 60,
        "commons_categories": ["Category:Pakora", "Category:Onion pakora", "Category:Bread pakora", "Category:Paneer pakora", "Category:Bhajji (pakoda)", "Category:Brinjal pakora"],
        "commons_searches": ["pakora", "onion pakora", "bread pakora", "paneer pakora", "palak pakora", "veg pakora", "bhajji", "pakoda"],
        "wiki_pages": [("en", "Pakora"), ("hi", "पकौड़ा")],
        "openverse_terms": ["pakora", "onion pakora", "bread pakora", "paneer pakora", "vegetable pakora", "pakoda"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 5),
        "wp_terms": ["pakora", "pakoda"],
        "archive_terms": ["pakora"],
        "include_re": re.compile(r"(?:pakora|pakoda|pakodi|bhajiya|bhajji|पकौड़ा)", re.I),
        "exclude_re": re.compile(r"\b(?:samosa|kachori|vada\s+pav|kadhi)\b", re.I),
    },
    {
        "food_label": "paneer_dish",
        "confirmed_keep": 60,
        "cap": 60,
        "commons_categories": ["Category:Palak paneer", "Category:Matar paneer", "Category:Shahi paneer", "Category:Paneer tikka", "Category:Kadai paneer"],
        "commons_searches": ["palak paneer", "paneer butter masala", "shahi paneer", "matar paneer", "kadai paneer", "paneer tikka masala", "saag paneer", "paneer makhani"],
        "wiki_pages": [("en", "Palak_paneer"), ("en", "Mattar_paneer"), ("en", "Shahi_paneer")],
        "openverse_terms": ["palak paneer", "paneer butter masala", "shahi paneer", "matar paneer", "kadai paneer", "paneer tikka masala", "saag paneer"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 4),
        "wp_terms": ["paneer", "palak paneer"],
        "archive_terms": ["palak paneer"],
        "include_re": re.compile(r"(?:palak\s+paneer|paneer\s+butter\s+masala|shahi\s+paneer|matar\s+paneer|mattar\s+paneer|kadai\s+paneer|karahi\s+paneer|paneer\s+tikka\s+masala|paneer\s+makhani|saag\s+paneer|paneer\s+curry|chilli\s+paneer|malai\s+paneer)", re.I),
        "exclude_re": re.compile(r"\b(?:naan\s+only|kofta|pakora|roll|paratha|biryani|pulao|sandwich|dosa)\b", re.I),
    },
    {
        "food_label": "pav_bhaji",
        "confirmed_keep": 62,
        "cap": 60,
        "commons_categories": ["Category:Pav bhaji"],
        "commons_searches": ["pav bhaji", "pao bhaji", "mumbai pav bhaji", "cheese pav bhaji", "butter pav bhaji"],
        "wiki_pages": [("en", "Pav_bhaji"), ("mr", "पावभाजी"), ("hi", "पाव_भाजी")],
        "openverse_terms": ["pav bhaji", "pao bhaji", "mumbai pav bhaji", "cheese pav bhaji", "bhaji pav"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 4),
        "wp_terms": ["pav bhaji"],
        "archive_terms": ["pav bhaji"],
        "include_re": re.compile(r"(?:pav\s*bhaji|paav\s*bhaji|pao\s*bhaji|bhaji\s*pav|पाव\s*भाजी|पावभाजी)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|vada\s*pav|wada\s*pav|misal\s*pav)\b", re.I),
    },
    {
        "food_label": "naan",
        "confirmed_keep": 66,
        "cap": 60,
        "commons_categories": ["Category:Naan", "Category:Garlic naan", "Category:Butter naan", "Category:Cheese naan", "Category:Peshwari naan"],
        "commons_searches": ["garlic naan", "butter naan", "tandoori naan", "peshwari naan", "cheese naan", "naan bread"],
        "wiki_pages": [("en", "Naan"), ("hi", "नान")],
        "openverse_terms": ["garlic naan", "butter naan", "tandoori naan", "peshwari naan", "cheese naan", "plain naan"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress", "rawpixel"],
        "openverse_pages": (1, 4),
        "wp_terms": ["naan"],
        "archive_terms": ["garlic naan"],
        "include_re": re.compile(r"\b(?:garlic\s+naan|butter\s+naan|tandoori\s+naan|peshwari\s+naan|cheese\s+naan|plain\s+naan|naan\s+bread|\bnaan\b)\b", re.I),
        "exclude_re": re.compile(r"\b(?:pizza|uzbek|tajik|uyghur|afghan|persian|sangak|barbari|banana\s+bread|storefront|restaurant\s+exterior|curries|curry\s+bowl)\b", re.I),
    },
    {
        "food_label": "chole_bhature",
        "confirmed_keep": 67,
        "cap": 60,
        "commons_categories": ["Category:Chole bhature"],
        "commons_searches": ["chole bhature", "chana bhatura", "chhole bhature", "amritsari chole bhature"],
        "wiki_pages": [("en", "Chole_bhature"), ("hi", "छोले_भटूरे")],
        "openverse_terms": ["chole bhature", "chana bhatura", "chhole bhature", "bhatura"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 4),
        "wp_terms": ["chole bhature", "bhatura"],
        "archive_terms": ["chole bhature"],
        "include_re": re.compile(r"(?:chole\s*bhature|chhole\s*bhature|chana\s*bhatura|choley\s*bhature|छोले\s*भटूरे)", re.I),
        "exclude_re": re.compile(r"\b(?:kulcha|poori\s+bhaji|pav\s+bhaji)\b", re.I),
    },
    {
        "food_label": "dhokla",
        "confirmed_keep": 69,
        "cap": 60,
        "commons_categories": ["Category:Dhokla", "Category:Khaman"],
        "commons_searches": ["dhokla", "khaman dhokla", "khaman", "rava dhokla", "besan dhokla"],
        "wiki_pages": [("en", "Dhokla"), ("gu", "ઢોકળાં"), ("hi", "ढोकला")],
        "openverse_terms": ["dhokla", "khaman dhokla", "khaman", "rava dhokla"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 4),
        "wp_terms": ["dhokla"],
        "archive_terms": ["dhokla"],
        "include_re": re.compile(r"(?:dhokla|khaman|ઢોકળાં|ढोकला)", re.I),
        "exclude_re": re.compile(r"\b(?:idli|dosa|handvo|thepla)\b", re.I),
    },
    {
        "food_label": "biryani",
        "confirmed_keep": 70,
        "cap": 60,
        "commons_categories": ["Category:Biryani", "Category:Hyderabadi biryani", "Category:Chicken biryani", "Category:Vegetable biryani", "Category:Mutton biryani"],
        "commons_searches": ["hyderabadi biryani", "chicken biryani", "veg biryani", "mutton biryani", "dum biryani", "donne biryani"],
        "wiki_pages": [("en", "Biryani"), ("en", "Hyderabadi_biryani")],
        "openverse_terms": ["hyderabadi biryani", "chicken biryani", "veg biryani", "mutton biryani", "dum biryani"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress", "rawpixel"],
        "openverse_pages": (1, 4),
        "wp_terms": ["biryani"],
        "archive_terms": ["biryani"],
        "include_re": re.compile(r"(?:biryani|biriyani|briyani)", re.I),
        "exclude_re": re.compile(r"\b(?:fried\s+rice|nasi\s+goreng|paella|risotto|kofta\s+biryani)\b", re.I),
    },
    {
        "food_label": "dosa",
        "confirmed_keep": 70,
        "cap": 60,
        "commons_categories": ["Category:Dosa", "Category:Masala dosa", "Category:Rava dosa", "Category:Benne dosa", "Category:Set dosa", "Category:Cheese dosa"],
        "commons_searches": ["masala dosa", "plain dosa", "rava dosa", "mysore masala dosa", "set dosa", "benne dosa"],
        "wiki_pages": [("en", "Dosa"), ("en", "Masala_dosa"), ("ta", "தோசை")],
        "openverse_terms": ["masala dosa", "rava dosa", "plain dosa", "mysore masala dosa", "ghee roast dosa"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 4),
        "wp_terms": ["dosa", "masala dosa"],
        "archive_terms": ["masala dosa"],
        "include_re": re.compile(r"(?:masala\s+dosa|plain\s+dosa|rava\s+dosa|set\s+dosa|mysore\s+dosa|benne\s+dosa|neer\s+dosa|ghee\s+roast|dosai|\bdosa\b)", re.I),
        "exclude_re": re.compile(r"\b(?:uttapam|idli\s+vada|crepe\s+french|dough\s+donut)\b", re.I),
    },
    {
        "food_label": "jalebi",
        "confirmed_keep": 73,
        "cap": 60,
        "commons_categories": ["Category:Jalebi"],
        "commons_searches": ["jalebi", "kesar jalebi", "crispy jalebi", "jilabi", "jalebi rabri"],
        "wiki_pages": [("en", "Jalebi"), ("hi", "जलेबी"), ("gu", "જલેબી")],
        "openverse_terms": ["jalebi", "kesar jalebi", "jilabi"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 4),
        "wp_terms": ["jalebi"],
        "archive_terms": ["jalebi"],
        "include_re": re.compile(r"(?:jalebi|jilabi|jilebi|जलेबी|જલેબી)", re.I),
        "exclude_re": re.compile(r"\b(?:gulab\s+jamun|laddu|laddoo|barfi|halwa|rasmalai|zoolbia|bamieh)\b", re.I),
    },
    {
        "food_label": "pani_puri",
        "confirmed_keep": 75,
        "cap": 60,
        "commons_categories": ["Category:Panipuri", "Category:Chaat"],
        "commons_searches": ["pani puri", "panipuri", "golgappa", "gol gappa", "puchka", "phuchka"],
        "wiki_pages": [("en", "Panipuri"), ("hi", "पानीपूरी"), ("bn", "ফুচকা"), ("mr", "पाणीपुरी")],
        "openverse_terms": ["pani puri", "panipuri", "golgappa", "gol gappa", "puchka", "phuchka"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": (1, 4),
        "wp_terms": ["pani puri", "golgappa"],
        "archive_terms": ["pani puri"],
        "include_re": re.compile(r"(?:pani\s*puri|panipuri|gol\s*gappa|golgappa|puchka|phuchka|ফুচকা|पानीपूरी|पाणीपुरी)", re.I),
        "exclude_re": re.compile(r"\b(?:sev\s+puri|bhel\s+puri|dahi\s+puri|papdi\s+chaat|samosa|kachori)\b", re.I),
    },
]


def query_openverse_page_range(query: str, source_filter: str, start_page: int, end_page: int) -> list[dict]:
    out: list[dict] = []
    for page in range(start_page, end_page + 1):
        items = query_openverse_by_source(query, source_filter, max_pages=1) if start_page == 1 and end_page == 1 else []
        if not (start_page == 1 and end_page == 1):
            from collect_stage2_26_expanded import polite_get_json, ALLOWED_OPENVERSE_LICENSES, OPENVERSE_API
            qs = urllib.parse.urlencode({
                "q": query, "source": source_filter, "license": "cc0,pdm,by,by-sa", "page_size": 20, "page": page,
            })
            data = polite_get_json(f"{OPENVERSE_API}?{qs}", sleep_s=0.2, label=f"ov:{source_filter}:{query} p{page}")
            if not isinstance(data, dict):
                break
            results = data.get("results", [])
            if not results:
                break
            for item in results:
                lic_code = (item.get("license") or "").lower()
                if lic_code not in ALLOWED_OPENVERSE_LICENSES:
                    continue
                src_name = (item.get("source") or source_filter).lower()
                lic_base, lic_base_url = ALLOWED_OPENVERSE_LICENSES[lic_code]
                ver = (item.get("license_version") or "").strip()
                lic_full = f"{lic_base} {ver}".strip() if ver and lic_code in {"by", "by-sa"} else lic_base
                lic_url = (item.get("license_url") or "").strip() or (f"{lic_base_url}{ver}/" if ver and lic_code in {"by", "by-sa"} else lic_base_url)
                tags = " ".join(str(t.get("name", "")) for t in item.get("tags", []) if isinstance(t, dict))
                title_val = str(item.get("title") or f"openverse_{item.get('id', '')}")
                img_u = str(item.get("url") or "")
                if src_name == "wikimedia" and "upload.wikimedia.org" in img_u:
                    bn = urllib.parse.unquote(urllib.parse.urlparse(img_u).path.rsplit("/", 1)[-1])
                    if bn and not title_val.startswith("File:"):
                        title_val = f"File:{bn}"
                out.append({
                    "api_source": f"Openverse ({src_name})",
                    "title": title_val,
                    "image_url": img_u,
                    "source_url": str(item.get("foreign_landing_url") or ""),
                    "mime": str(item.get("filetype") or "jpg"),
                    "width": int(item.get("width") or 0),
                    "height": int(item.get("height") or 0),
                    "size": 100_000,
                    "license": lic_full,
                    "license_url": lic_url,
                    "creator": str(item.get("creator") or "").strip(),
                    "description": tags,
                    "categories": str(item.get("title") or ""),
                })
        else:
            out.extend(items)
    return out


def main() -> None:
    socket.setdefaulttimeout(15.0)
    before_imm = collect_immutable_snapshot()
    S227_DIR.mkdir(parents=True, exist_ok=True)
    S227_CKPT_DIR.mkdir(parents=True, exist_ok=True)

    stop_requested = False

    def _handle_stop(signum, _frame):
        nonlocal stop_requested
        stop_requested = True
        print(f"\n[SIGNAL {signum}] Graceful stop requested; flushing checkpoint...", flush=True)

    signal.signal(signal.SIGINT, _handle_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_stop)

    known_urls: set[str] = set()
    known_titles: set[str] = set()
    known_flickr_ids: set[str] = set()
    known_creator_titles: set[tuple[str, str]] = set()
    known_hashes: set[str] = set()
    known_dhashes: list[int] = []

    def extract_flickr_ids(text: str) -> set[str]:
        return set(re.findall(r"(?<!\d)(\d{8,12})(?!\d)", text or ""))

    def slug_title(text: str) -> str:
        t = re.sub(r"^File:", "", text or "", flags=re.I)
        t = re.sub(r"\.[a-z0-9]{2,5}$", "", t, flags=re.I)
        return re.sub(r"[^a-z0-9]+", "", t.lower())

    def register_prior_csv(csv_p: Path) -> None:
        if not csv_p.exists():
            return
        for r in read_csv_rows(csv_p):
            cr = (r.get("creator_or_attribution") or "").strip().lower()
            for col in ("original_source_url", "image_url", "source_url"):
                u = (r.get(col) or "").strip()
                if u:
                    known_urls.add(u)
                    if "File:" in u:
                        known_titles.add(normalize_commons_file_key(u))
                        st = slug_title(u.split("File:", 1)[1])
                        if cr and st:
                            known_creator_titles.add((cr, st))
                    if "upload.wikimedia.org" in u:
                        bn = urllib.parse.unquote(urllib.parse.urlparse(u).path.rsplit("/", 1)[-1])
                        if bn:
                            known_titles.add(normalize_commons_file_key(f"File:{bn}"))
                    known_flickr_ids.update(extract_flickr_ids(u))
            t = (r.get("original_commons_filename") or "").strip()
            if t:
                known_titles.add(normalize_commons_file_key(t if t.startswith("File:") else f"File:{t}"))
                known_flickr_ids.update(extract_flickr_ids(t))
                st = slug_title(t)
                if cr and st:
                    known_creator_titles.add((cr, st))
            if r.get("sha256"):
                known_hashes.add(r["sha256"].strip())
            if r.get("dhash"):
                try:
                    known_dhashes.append(int(r["dhash"].strip(), 16))
                except Exception:
                    pass
            else:
                for col in ("final_image_path", "original_image_path", "local_image_path"):
                    lp_str = (r.get(col) or "").strip()
                    if lp_str:
                        lp = Path(lp_str)
                        if lp.is_file():
                            known_hashes.add(sha256_file(lp))
                            try:
                                with Image.open(lp) as im:
                                    known_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
                            except Exception:
                                pass
                            break
                rel = (r.get("reviewed_relative_path") or r.get("relative_image_path") or "").strip()
                if rel and (DATASET_DIR / rel).is_file():
                    lp = DATASET_DIR / rel
                    known_hashes.add(sha256_file(lp))
                    try:
                        with Image.open(lp) as im:
                            known_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
                    except Exception:
                        pass

    for p in (
        MANIFEST_V1_CSV,
        DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
        OUT_SUPP_MANIFEST_CSV,
        OUT_V2_MANIFEST_CSV,
        OUT_V3_MANIFEST_CSV,
        OUT_V4_MANIFEST_CSV,
        OUT_V5_MANIFEST_CSV,
        OUT_S226_MANIFEST_CSV,
    ):
        register_prior_csv(p)

    # Also register the 19 preserved Stage 2.26 partial pakora images without touching them
    s226_pakora_dir = S226_DIR / "pakora"
    if s226_pakora_dir.is_dir():
        for ep in s226_pakora_dir.iterdir():
            if ep.is_file():
                try:
                    known_hashes.add(sha256_file(ep))
                    with Image.open(ep) as im:
                        known_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
                except Exception:
                    pass

    print(f"Stage 2.27 loaded priors (incl. Stage 2.26): urls={len(known_urls)} titles={len(known_titles)} hashes={len(known_hashes)} dhashes={len(known_dhashes)}", flush=True)

    manifest_rows: list[dict[str, str]] = []
    audit_rows: list[dict[str, str]] = []
    review_rows: list[dict[str, str]] = []
    summary_stats: dict[str, dict] = {}

    for cfg in S227_TARGETS:
        cat = cfg["food_label"]
        cap = cfg["cap"]
        cat_dir = S227_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        ckpt_p = S227_CKPT_DIR / f"{cat}.json"
        if ckpt_p.exists():
            try:
                ck = json.loads(ckpt_p.read_text(encoding="utf-8"))
                c_man = ck.get("manifest_rows", [])
                c_rev = ck.get("review_rows", [])
                c_aud = ck.get("audit_rows", [])
                if len(c_man) == len(c_rev) and all(Path(r["local_image_path"]).is_file() for r in c_man):
                    for r in c_man:
                        known_hashes.add(r["sha256"])
                        known_dhashes.append(int(r["dhash"], 16))
                        known_urls.add(r["original_source_url"])
                        t = r.get("original_commons_filename", "")
                        if t:
                            known_titles.add(normalize_commons_file_key(t if t.startswith("File:") else f"File:{t}"))
                        known_flickr_ids.update(extract_flickr_ids(r["original_source_url"]) | extract_flickr_ids(t))
                    manifest_rows.extend(c_man)
                    review_rows.extend(c_rev)
                    audit_rows.extend(c_aud)
                    summary_stats[cat] = ck["summary"]
                    print(f"[{cat}] RESUMED from checkpoint ({len(c_man)} items)", flush=True)
                    continue
            except Exception as exc:
                print(f"[{cat}] Checkpoint invalid ({exc}); re-running", flush=True)

        existing_cat_files = sorted(p for p in cat_dir.iterdir() if p.is_file())
        max_serial = 0
        for ep in existing_cat_files:
            m_ser = re.search(r"_s227_(\d+)\.", ep.name)
            if m_ser:
                max_serial = max(max_serial, int(m_ser.group(1)))
            try:
                known_hashes.add(sha256_file(ep))
                with Image.open(ep) as im:
                    known_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
            except Exception:
                pass

        if stop_requested:
            summary_stats[cat] = {"found": 0, "evaluated": 0, "collected": 0, "skips": {}, "status": "STOPPED"}
            continue

        print(f"[{cat}] Starting Stage 2.27 acquisition (cap={cap}, 2.25_keep={cfg['confirmed_keep']})...", flush=True)
        cat_rows: list[dict[str, str]] = []
        cat_review_rows: list[dict[str, str]] = []
        cat_audit_rows: list[dict[str, str]] = []
        partial_ckpt_p = S227_CKPT_DIR / f"{cat}_partial.json"
        done_keys_partial: set[str] = set()
        if partial_ckpt_p.exists():
            try:
                pck = json.loads(partial_ckpt_p.read_text(encoding="utf-8"))
                cat_rows = [r for r in pck.get("manifest_rows", []) if Path(r["local_image_path"]).is_file()]
                cat_review_rows = [r for r in pck.get("review_rows", []) if Path(r["local_image_path"]).is_file()]
                cat_audit_rows = pck.get("audit_rows", [])
                done_keys_partial = {str(a.get("original_source_url") or a.get("title") or "") for a in cat_audit_rows}
                for r in cat_rows:
                    known_urls.add(r["original_source_url"])
                print(f"[{cat}] Loaded partial checkpoint: {len(cat_rows)} items", flush=True)
            except Exception:
                pass
        next_serial = max(max_serial, len(cat_rows))
        skip_counts: Counter = Counter()
        evaluated = len(cat_audit_rows)
        candidates: list[dict] = []
        seen_batch: set[str] = set()

        def add_cand(cand: dict) -> None:
            k = str(cand.get("source_url") or cand.get("image_url") or cand.get("title") or "")
            if k and k not in seen_batch:
                seen_batch.add(k)
                candidates.append(cand)

        for wt in cfg["wp_terms"]:
            for it in query_wp_photos(wt, max_pages=3):
                add_cand(it)
        print(f"[{cat}] After WordPress: {len(candidates)} candidates", flush=True)

        wp_titles: list[str] = []
        for cc in cfg["commons_categories"]:
            wp_titles.extend(list_cat_paginated(cc, max_pages=3))
        for lang, page in cfg["wiki_pages"]:
            wp_titles.extend(query_wiki_polite(lang, page))
        for q in cfg["commons_searches"]:
            wp_titles.extend(search_commons_paginated(q, max_pages=2))

        unique_cm: list[str] = []
        cm_seen: set[str] = set()
        skipped_known_cm = 0
        for t in wp_titles:
            nk = normalize_commons_file_key(t)
            if nk in cm_seen or NON_PHOTO_TITLE_RE.search(t):
                continue
            cm_seen.add(nk)
            if nk in known_titles:
                skipped_known_cm += 1
                continue
            unique_cm.append(t)

        print(f"[{cat}] Commons unseen={len(unique_cm)} ({skipped_known_cm} known)", flush=True)
        if unique_cm:
            for m in fetch_commons_meta_polite(unique_cm, cat_label=cat):
                m["api_source"] = "Wikimedia Commons / Wikipedia"
                add_cand(m)
        print(f"[{cat}] After Commons meta: {len(candidates)} candidates", flush=True)

        p_start, p_end = cfg["openverse_pages"]
        for src_f in cfg["openverse_sources"]:
            for term in cfg["openverse_terms"]:
                for it in query_openverse_page_range(term, src_f, p_start, p_end):
                    add_cand(it)
            print(f"[{cat}] After Openverse ({src_f}): {len(candidates)} candidates", flush=True)

        for at in cfg["archive_terms"]:
            for it in query_archive_cc(at):
                add_cand(it)
        print(f"[{cat}] After Archive: {len(candidates)} candidates", flush=True)

        print(f"[{cat}] Total candidates gathered: {len(candidates)}", flush=True)

        for cand in candidates:
            if stop_requested or len(cat_rows) >= cap:
                break
            c_key = str(cand.get("source_url") or cand.get("image_url") or cand.get("title") or "")
            if c_key and c_key in done_keys_partial:
                continue
            evaluated += 1
            if evaluated % 25 == 0:
                partial_ckpt_p.write_text(json.dumps({
                    "food_label": cat, "manifest_rows": cat_rows, "review_rows": cat_review_rows, "audit_rows": cat_audit_rows,
                }, indent=2), encoding="utf-8")
            if evaluated % 50 == 0:
                print(f"[{cat}] progress eval={evaluated}/{len(candidates)} collected={len(cat_rows)}/{cap}", flush=True)

            title = str(cand.get("title") or "")
            src_url = str(cand.get("source_url") or "").strip()
            lic = str(cand.get("license") or "").strip()
            lic_url = str(cand.get("license_url") or "").strip()
            creator = str(cand.get("creator") or "").strip()
            desc = str(cand.get("description") or "")
            cat_str = str(cand.get("categories") or "")
            img_url = str(cand.get("image_url") or "").strip()
            api_src = str(cand.get("api_source") or "Openverse")

            status = "REJECTED"
            reason = ""
            cand_fids = extract_flickr_ids(src_url) | extract_flickr_ids(title)
            cand_ct = (creator.lower(), slug_title(title))
            norm_title = normalize_commons_file_key(title if title.startswith("File:") else f"File:{title}")
            url_bn = ""
            if "upload.wikimedia.org" in img_url:
                bn = urllib.parse.unquote(urllib.parse.urlparse(img_url).path.rsplit("/", 1)[-1])
                if bn:
                    url_bn = normalize_commons_file_key(f"File:{bn}")

            if (
                src_url in known_urls
                or img_url in known_urls
                or norm_title in known_titles
                or (url_bn and url_bn in known_titles)
                or (cand_fids & known_flickr_ids)
                or (creator and cand_ct in known_creator_titles)
            ):
                reason = "already_in_existing_datasets"
            elif not lic or DISALLOWED_LICENSE_RE.search(lic) or not ALLOWED_LICENSE_RE.search(lic):
                reason = "license_unclear_or_noncommercial"
            elif not lic_url:
                reason = "missing_license_url"
            elif not creator or creator.lower() in {"unknown", "anonymous", "n/a", "none"}:
                reason = "missing_creator"
            elif not img_url or NON_PHOTO_TITLE_RE.search(title):
                reason = "non_photo_or_missing_url"
            elif STRICT_REJECT_DESC_RE.search(f"{title} {desc} {cat_str}") or EXTRA_ANTI_CONTAMINATION_RE.search(f"{title} {desc}"):
                reason = "rejected_thali_collage_or_non_single_dish"
            elif cfg["exclude_re"].search(f"{title} {desc} {cat_str}"):
                reason = "excluded_unrelated_region_or_dish"
            elif not cfg["include_re"].search(f"{title} {desc} {cat_str}"):
                reason = "missing_target_dish_keyword"
            elif cand.get("width") and cand.get("height") and min(int(cand["width"]), int(cand["height"])) < MIN_HEIGHT:
                reason = "low_resolution_metadata"
            else:
                ext = safe_extension(img_url)
                cand_num = next_serial + 1
                fname = f"{cat}_s227_{cand_num:04d}{ext}"
                tmp_path = cat_dir / fname
                ok_dl, err_dl = download_binary_fast(img_url, tmp_path, timeout_s=12.0)
                if not ok_dl:
                    tmp_path.unlink(missing_ok=True)
                    reason = f"download_error:{err_dl}"
                else:
                    fsize = tmp_path.stat().st_size
                    if not (10_000 <= fsize <= MAX_BYTES):
                        tmp_path.unlink(missing_ok=True)
                        reason = "file_size_out_of_range"
                    else:
                        try:
                            with Image.open(tmp_path) as im:
                                im.load()
                                rgb = ImageOps.exif_transpose(im).convert("RGB")
                                w, h = rgb.size
                                dh = compute_dhash(rgb)
                                blur = round(compute_blur_score(rgb), 2)
                        except Exception:
                            tmp_path.unlink(missing_ok=True)
                            reason = "unreadable_image"
                            w = h = dh = 0
                            blur = 0.0
                        if not reason:
                            aspect = max(w / max(1, h), h / max(1, w))
                            if min(w, h) < MIN_HEIGHT:
                                tmp_path.unlink(missing_ok=True)
                                reason = "low_resolution"
                            elif aspect > MAX_ASPECT_226:
                                tmp_path.unlink(missing_ok=True)
                                reason = "extreme_aspect_ratio"
                            elif blur < MIN_BLUR_226:
                                tmp_path.unlink(missing_ok=True)
                                reason = "excessive_blur"
                            else:
                                sh = sha256_file(tmp_path)
                                if sh in known_hashes:
                                    tmp_path.unlink(missing_ok=True)
                                    reason = "exact_duplicate_sha256"
                                elif any(hamming_distance(dh, kd) <= NEAR_DUP_BITS_226 for kd in known_dhashes):
                                    tmp_path.unlink(missing_ok=True)
                                    reason = "near_duplicate_dhash"
                                else:
                                    known_hashes.add(sh)
                                    known_dhashes.append(dh)
                                    known_urls.add(src_url)
                                    known_urls.add(img_url)
                                    known_flickr_ids.update(cand_fids)
                                    if creator:
                                        known_creator_titles.add((creator.lower(), slug_title(title)))
                                    known_titles.add(norm_title)
                                    if url_bn:
                                        known_titles.add(url_bn)
                                    status = "SELECTED_PENDING"
                                    reason = "verified_commercial_cc_unique_single_dish"
                                    next_serial = cand_num
                                    attr_req = attribution_note(lic, creator, src_url)
                                    dims_str = f"{w}x{h}"
                                    row = {
                                        "candidate_id": f"{cat}_s227_{cand_num:04d}",
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path_from_s227": f"{cat}/{fname}",
                                        "local_image_path": str(tmp_path),
                                        "source_dataset": api_src,
                                        "original_commons_filename": title,
                                        "original_source_url": src_url,
                                        "creator_or_attribution": creator,
                                        "license": lic,
                                        "license_url": lic_url,
                                        "commercial_use_permission": "YES",
                                        "attribution_requirement": attr_req,
                                        "image_width": str(w),
                                        "image_height": str(h),
                                        "image_dimensions": dims_str,
                                        "sha256": sh,
                                        "dhash": f"{dh:016x}",
                                        "blur_score": str(blur),
                                        "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT8",
                                        "collected_at": now_iso(),
                                        "human_final_decision": "pending",
                                        "reviewer_status": "pending",
                                    }
                                    cat_rows.append(row)
                                    manifest_rows.append(row)
                                    rev_item = {
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path_from_s227": f"{cat}/{fname}",
                                        "local_image_path": str(tmp_path),
                                        "source_dataset": api_src,
                                        "original_commons_filename": title,
                                        "original_source_url": src_url,
                                        "creator_or_attribution": creator,
                                        "license": lic,
                                        "license_url": lic_url,
                                        "commercial_use_permission": "YES",
                                        "attribution_requirement": attr_req,
                                        "image_width": str(w),
                                        "image_height": str(h),
                                        "image_dimensions": dims_str,
                                        "sha256": sh,
                                        "blur_score": str(blur),
                                        "collected_at": row["collected_at"],
                                        "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT8",
                                        "human_final_decision": "pending",
                                        "human_reason": "",
                                        "reviewer_status": "pending",
                                    }
                                    cat_review_rows.append(rev_item)
                                    review_rows.append(rev_item)
            if status != "SELECTED_PENDING":
                skip_counts[reason] += 1
            aud_item = {
                "food_label": cat,
                "api_source": api_src,
                "title": title[:140],
                "original_source_url": src_url,
                "license": lic,
                "license_url": lic_url,
                "creator_or_attribution": creator,
                "commercial_use_permission": "YES" if status == "SELECTED_PENDING" else ("NO/UNCLEAR" if "license" in reason else "UNVERIFIED_REJECTED"),
                "audit_status": status,
                "reason": reason,
            }
            cat_audit_rows.append(aud_item)
            audit_rows.append(aud_item)

        if stop_requested:
            partial_ckpt_p.write_text(json.dumps({
                "food_label": cat, "manifest_rows": cat_rows, "review_rows": cat_review_rows, "audit_rows": cat_audit_rows,
            }, indent=2), encoding="utf-8")
            manifest_rows.extend(cat_rows)
            review_rows.extend(cat_review_rows)
            audit_rows.extend(cat_audit_rows)
            summary_stats[cat] = {"found": len(candidates), "evaluated": evaluated, "collected": len(cat_rows), "skips": dict(skip_counts), "status": "PAUSED"}
            break

        summary_stats[cat] = {"found": len(candidates), "evaluated": evaluated, "collected": len(cat_rows), "skips": dict(skip_counts), "status": "COMPLETED"}
        ckpt_p.write_text(json.dumps({
            "food_label": cat,
            "summary": summary_stats[cat],
            "manifest_rows": cat_rows,
            "review_rows": cat_review_rows,
            "audit_rows": cat_audit_rows,
        }, indent=2), encoding="utf-8")
        if partial_ckpt_p.exists():
            partial_ckpt_p.unlink()
        print(f"[{cat}] DONE found={len(candidates)} eval={evaluated} collected={len(cat_rows)} skips={dict(skip_counts)}", flush=True)

    man_cols = [
        "candidate_id", "food_label", "filename", "relative_path_from_s227", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permission", "attribution_requirement",
        "image_width", "image_height", "image_dimensions", "sha256", "dhash", "blur_score",
        "duplicate_check_status", "collected_at", "human_final_decision", "reviewer_status",
    ]
    rev_cols = [
        "food_label", "filename", "relative_path_from_s227", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permission", "attribution_requirement",
        "image_width", "image_height", "image_dimensions", "sha256", "blur_score", "collected_at",
        "duplicate_check_status", "human_final_decision", "human_reason", "reviewer_status",
    ]
    aud_cols = ["food_label", "api_source", "title", "original_source_url", "license", "license_url", "creator_or_attribution", "commercial_use_permission", "audit_status", "reason"]

    write_csv_rows(OUT_S227_MANIFEST_CSV, man_cols, manifest_rows)
    write_csv_rows(OUT_S227_REVIEW_CSV, rev_cols, review_rows)
    write_csv_rows(OUT_S227_AUDIT_CSV, aud_cols, audit_rows)

    src_c = Counter(r["source_dataset"] for r in manifest_rows)
    lic_c = Counter(r["license"] for r in manifest_rows)
    cat_c = Counter(r["food_label"] for r in manifest_rows)
    rep_lines = [
        "=" * 94,
        "NutriScan Phase 3 - Stage 2.27: Expanded Acquisition Summary",
        "=" * 94,
        f"- Generated at                  : {now_iso()}",
        f"- Total new candidates (PENDING): {len(manifest_rows)}",
        f"- Total source items audited    : {len(audit_rows)}",
        f"- Source breakdown              : {dict(src_c)}",
        f"- License breakdown             : {dict(lic_c)}",
        "- Commercial use permitted      : 100% YES",
        "",
        "Category      | KEEP(2.25) | Found | Evaluated | Collected(2.27) | Status | Skip Reasons",
        "--------------+------------+-------+-----------+-----------------+--------+-------------",
    ]
    for cfg in S227_TARGETS:
        c = cfg["food_label"]
        st = summary_stats.get(c, {"found": 0, "evaluated": 0, "collected": 0, "skips": {}, "status": "PENDING"})
        rep_lines.append(f"{c:13s} | {cfg['confirmed_keep']:10d} | {st['found']:5d} | {st['evaluated']:9d} | {st['collected']:15d} | {st.get('status','DONE')} | {st['skips']}")
    OUT_S227_REPORT_TXT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    assert before_imm == after_imm, "Protected snapshot changed!"
    print(f"STAGE2_27_COLLECTION_OK total={len(manifest_rows)} by_cat={dict(cat_c)}")


if __name__ == "__main__":
    main()
