from __future__ import annotations

import html
import json
import math
import re
import signal
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

from audit_and_split_food_images_v1 import compute_blur_score, compute_dhash, hamming_distance
from collect_indian_food_images_v1 import (
    ALLOWED_LICENSE_RE,
    COMMONS_API,
    DISALLOWED_LICENSE_RE,
    NON_PHOTO_TITLE_RE,
    USER_AGENT,
    safe_extension,
    strip_html,
)
from collect_stage2_11_supplemental import (
    MAX_BYTES,
    MIN_HEIGHT,
    OUT_SUPP_MANIFEST_CSV,
    normalize_commons_file_key,
    resolve_license_url,
)
from collect_stage2_15_supplemental_v2 import ALLOWED_OPENVERSE_LICENSES, OPENVERSE_API, OUT_V2_MANIFEST_CSV, STRICT_REJECT_DESC_RE
from collect_stage2_17_supplemental_v3 import OUT_V3_MANIFEST_CSV
from collect_stage2_21_supplemental_v4 import EXTRA_ANTI_CONTAMINATION_RE, OUT_V4_MANIFEST_CSV, attribution_note
from collect_stage2_23_supplemental_v5 import OUT_V5_MANIFEST_CSV
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows


S226_DIR = DATASET_DIR / "supplemental_stage2_26_v1"
S226_SHEETS_DIR = S226_DIR / "contact_sheets"
S226_VISUAL_DIR = S226_DIR / "visual_review"
S226_CKPT_DIR = S226_DIR / "_checkpoints"

OUT_S226_MANIFEST_CSV = S226_DIR / "supplemental_stage2_26_candidate_manifest_v1.csv"
OUT_S226_AUDIT_CSV = S226_DIR / "supplemental_stage2_26_source_license_audit_v1.csv"
OUT_S226_REVIEW_CSV = S226_DIR / "human_review_supplemental_stage2_26_v1.csv"
OUT_S226_REPORT_TXT = S226_DIR / "supplemental_stage2_26_collection_report_v1.txt"

WP_PHOTOS_API = "https://wordpress.org/photos/wp-json/wp/v2/photos"
ARCHIVE_SEARCH_API = "https://archive.org/advancedsearch.php"

MIN_BLUR_226 = 45.0
MAX_ASPECT_226 = 3.0
NEAR_DUP_BITS_226 = 8

S226_TARGETS = [
    {
        "food_label": "dabeli",
        "confirmed_keep": 15,
        "cap": 120,
        "commons_categories": ["Category:Dabeli", "Category:Kutchi dabeli", "Category:Street food in Gujarat"],
        "commons_searches": ["dabeli", "daabeli", "kutchi dabeli", "kacchi dabeli", "kachchi dabeli", "દાબેલી", "दाबेली"],
        "wiki_pages": [("en", "Dabeli"), ("gu", "દાબેલી"), ("mr", "दाबेली"), ("hi", "दाबेली")],
        "openverse_terms": ["dabeli", "kutchi dabeli", "kachchi dabeli"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["dabeli"],
        "archive_terms": ["dabeli"],
        "include_re": re.compile(r"(?:dabeli|daabeli|dabheli|kutchi\s*dabeli|kacchi\s*dabeli|દાબેલી|दाबेली)", re.I),
        "exclude_re": re.compile(r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|khallit|al-dabe|khallet|fleurs|arbres|pav\s+bhaji|vada\s+pav|burger|double\s+decker|doubles|caravelle|alitalia|jazz)\b", re.I),
    },
    {
        "food_label": "kathi_roll",
        "confirmed_keep": 33,
        "cap": 100,
        "commons_categories": ["Category:Kati roll", "Category:Kathi roll"],
        "commons_searches": ["kathi roll", "kati roll", "kaathi roll", "kaati roll", "kolkata roll", "egg roll kolkata", "chicken roll howrah", "paneer kathi roll", "chicken kathi roll"],
        "wiki_pages": [("en", "Kati_roll"), ("bn", "কাঠি_রোল"), ("hi", "काठी_रोल")],
        "openverse_terms": ["kathi roll", "kati roll", "kaati roll", "egg roll kolkata", "chicken kathi roll", "paneer kathi roll", "kolkata roll"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["kathi roll", "kati roll"],
        "archive_terms": ["kathi roll", "kati roll"],
        "include_re": re.compile(r"(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kaati\s*roll|kathi_roll|kati_roll|kaati_roll|kolkata.*roll|egg\s*roll.*kolkata|chicken\s*roll.*howrah|nizam.*roll|কাঠি|काठी)", re.I),
        "exclude_re": re.compile(r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|film\s+roll|cotton\s+roll|pork\s+roll|burrito|shawarma|city\s+bus|trishaw|rickshaw|vietnamese|metro\s+line|tanks|view\s+of\s+india|view\s+of\s+earth)\b", re.I),
    },
    {
        "food_label": "kofta",
        "confirmed_keep": 40,
        "cap": 90,
        "commons_categories": ["Category:Malai kofta", "Category:Kofta of India", "Category:Kofta"],
        "commons_searches": ["malai kofta", "lauki kofta", "paneer kofta", "nargisi kofta", "veg kofta", "punjabi kofta", "aloo kofta", "kofta curry"],
        "wiki_pages": [("en", "Malai_kofta"), ("en", "Kofta"), ("hi", "कोफ्ता"), ("bn", "কোফতা")],
        "openverse_terms": ["malai kofta", "paneer kofta", "lauki kofta", "veg kofta", "vegetable kofta", "aloo kofta", "palak kofta", "kofta curry", "indian kofta"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["kofta", "malai kofta"],
        "archive_terms": ["malai kofta", "indian kofta"],
        "include_re": re.compile(r"(?:malai\s*kofta|lauki\s*kofta|paneer\s*kofta|nargisi\s*kofta|punjabi\s*kofta|veg(?:etable)?\s*kofta|palak\s*kofta|aloo\s*koftas?|fish\s*kofta|indian\s*kofta|kofta\s*curry|\bkoftas?\b|कोफ्ता|কোফতা)", re.I),
        "exclude_re": re.compile(
            r"\b(?:turkish|istanbul|ankara|izmir|lebanese|armenian|iranian|persian|syrian|iraqi|egyptian|"
            r"greek|balkan|bulgarian|kebab|kebap|köfte|çiğ\s*köfte|izgara|adana|koobideh|falafel|tabbouleh|"
            r"lahmacun|baklava|kibbeh|cevap|börek|swedish\s+meatball|ikea|arabic\s*mixed|kofta\s+biryani|kofta\s+nihari)\b",
            re.I,
        ),
    },
    {
        "food_label": "vada_pav",
        "confirmed_keep": 43,
        "cap": 90,
        "commons_categories": ["Category:Vada pav", "Category:Street food in Mumbai", "Category:Street food in Maharashtra"],
        "commons_searches": ["vada pav", "wada pav", "vad pav", "vadapav", "vadapao", "batata vada pav", "mumbai vada pav"],
        "wiki_pages": [("en", "Vada_pav"), ("mr", "वडा_पाव"), ("hi", "वड़ा_पाव"), ("gu", "વડાપાંવ")],
        "openverse_terms": ["vada pav", "wada pav", "vadapav", "vadapao", "batata vada pav"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["vada pav", "vada"],
        "archive_terms": ["vada pav"],
        "include_re": re.compile(r"(?:vada\s*pav|wada\s*pav|vad\s*pav|vadapav|vadapao|wadapav|वडा\s*पाव|वड़ा\s*पाव|વડાપાંવ|વડા\s*પાવ)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|pav\s+bhaji|misal|samosa\s+pav|medu\s+vada|dahi\s+vada|idli\s+vada|sabudana\s+vada)\b", re.I),
    },
    {
        "food_label": "dal",
        "confirmed_keep": 49,
        "cap": 90,
        "commons_categories": ["Category:Dal", "Category:Dal makhani", "Category:Dal tadka", "Category:Dal fry", "Category:Toor dal", "Category:Moong dal", "Category:Chana dal"],
        "commons_searches": ["dal tadka", "dal makhani", "dal fry", "toor dal", "chana dal", "moong dal", "masoor dal", "yellow dal"],
        "wiki_pages": [("en", "Dal_makhani"), ("en", "Dal"), ("hi", "दाल")],
        "openverse_terms": ["dal tadka", "dal makhani", "dal fry", "toor dal", "moong dal", "chana dal", "masoor dal", "yellow dal", "indian lentils dal"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress", "rawpixel"],
        "openverse_pages": 6,
        "wp_terms": ["dal", "dal makhani", "dal tadka"],
        "archive_terms": ["dal tadka", "dal makhani"],
        "include_re": re.compile(r"\b(?:dal\s+tadka|tadka\s+dal|dal\s+makhani|dal\s+fry|toor\s+dal|arhar\s+dal|moong\s+dal|masoor\s+dal|urad\s+dal|chana\s+dal|yellow\s+dal|black\s+dal|indian\s+dal|daal|dhal)\b", re.I),
        "exclude_re": re.compile(r"\b(?:dal\s+lake|kashmir|dalmatian|dallas|salvador|museo|thali|buffet|bati|baati|khichdi|khichuri)\b", re.I),
    },
    {
        "food_label": "pakora",
        "confirmed_keep": 57,
        "cap": 80,
        "commons_categories": ["Category:Pakora", "Category:Onion pakora", "Category:Bread pakora", "Category:Paneer pakora", "Category:Bhajji (pakoda)", "Category:Brinjal pakora"],
        "commons_searches": ["pakora", "onion pakora", "bread pakora", "paneer pakora", "palak pakora", "veg pakora", "bhajji", "pakoda"],
        "wiki_pages": [("en", "Pakora"), ("hi", "पकौड़ा")],
        "openverse_terms": ["pakora", "onion pakora", "bread pakora", "paneer pakora", "vegetable pakora", "pakoda"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["pakora", "pakoda"],
        "archive_terms": ["pakora"],
        "include_re": re.compile(r"(?:pakora|pakoda|pakodi|bhajiya|bhajji|पकौड़ा)", re.I),
        "exclude_re": re.compile(r"\b(?:samosa|kachori|vada\s+pav|kadhi)\b", re.I),
    },
    {
        "food_label": "paneer_dish",
        "confirmed_keep": 60,
        "cap": 80,
        "commons_categories": ["Category:Palak paneer", "Category:Matar paneer", "Category:Shahi paneer", "Category:Paneer tikka", "Category:Kadai paneer"],
        "commons_searches": ["palak paneer", "paneer butter masala", "shahi paneer", "matar paneer", "kadai paneer", "paneer tikka masala", "saag paneer", "paneer makhani"],
        "wiki_pages": [("en", "Palak_paneer"), ("en", "Mattar_paneer"), ("en", "Shahi_paneer")],
        "openverse_terms": ["palak paneer", "paneer butter masala", "shahi paneer", "matar paneer", "kadai paneer", "paneer tikka masala", "saag paneer", "paneer curry"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["paneer", "palak paneer"],
        "archive_terms": ["palak paneer", "paneer curry"],
        "include_re": re.compile(r"(?:palak\s+paneer|paneer\s+butter\s+masala|shahi\s+paneer|matar\s+paneer|mattar\s+paneer|kadai\s+paneer|karahi\s+paneer|paneer\s+tikka\s+masala|paneer\s+makhani|saag\s+paneer|paneer\s+curry|chilli\s+paneer|malai\s+paneer)", re.I),
        "exclude_re": re.compile(r"\b(?:naan\s+only|kofta|pakora|roll|paratha|biryani|pulao|sandwich|dosa)\b", re.I),
    },
    {
        "food_label": "pav_bhaji",
        "confirmed_keep": 62,
        "cap": 75,
        "commons_categories": ["Category:Pav bhaji"],
        "commons_searches": ["pav bhaji", "pao bhaji", "mumbai pav bhaji", "cheese pav bhaji", "butter pav bhaji"],
        "wiki_pages": [("en", "Pav_bhaji"), ("mr", "पावभाजी"), ("hi", "पाव_भाजी")],
        "openverse_terms": ["pav bhaji", "pao bhaji", "mumbai pav bhaji", "cheese pav bhaji", "bhaji pav"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["pav bhaji"],
        "archive_terms": ["pav bhaji"],
        "include_re": re.compile(r"(?:pav\s*bhaji|paav\s*bhaji|pao\s*bhaji|bhaji\s*pav|पाव\s*भाजी|पावभाजी)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|vada\s*pav|wada\s*pav|misal\s*pav)\b", re.I),
    },
    {
        "food_label": "naan",
        "confirmed_keep": 66,
        "cap": 75,
        "commons_categories": ["Category:Naan", "Category:Garlic naan", "Category:Butter naan", "Category:Cheese naan", "Category:Peshwari naan"],
        "commons_searches": ["garlic naan", "butter naan", "tandoori naan", "peshwari naan", "cheese naan", "naan bread"],
        "wiki_pages": [("en", "Naan"), ("hi", "नान")],
        "openverse_terms": ["garlic naan", "butter naan", "tandoori naan", "peshwari naan", "cheese naan", "plain naan"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress", "rawpixel"],
        "openverse_pages": 6,
        "wp_terms": ["naan"],
        "archive_terms": ["garlic naan", "naan bread"],
        "include_re": re.compile(r"\b(?:garlic\s+naan|butter\s+naan|tandoori\s+naan|peshwari\s+naan|cheese\s+naan|plain\s+naan|naan\s+bread|\bnaan\b)\b", re.I),
        "exclude_re": re.compile(r"\b(?:pizza|uzbek|tajik|uyghur|afghan|persian|sangak|barbari|banana\s+bread|storefront|restaurant\s+exterior|curries|curry\s+bowl)\b", re.I),
    },
    {
        "food_label": "chole_bhature",
        "confirmed_keep": 67,
        "cap": 75,
        "commons_categories": ["Category:Chole bhature"],
        "commons_searches": ["chole bhature", "chana bhatura", "chhole bhature", "amritsari chole bhature"],
        "wiki_pages": [("en", "Chole_bhature"), ("hi", "छोले_भटूरे")],
        "openverse_terms": ["chole bhature", "chana bhatura", "chhole bhature", "bhatura"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["chole bhature", "bhatura"],
        "archive_terms": ["chole bhature"],
        "include_re": re.compile(r"(?:chole\s*bhature|chhole\s*bhature|chana\s*bhatura|choley\s*bhature|छोले\s*भटूरे)", re.I),
        "exclude_re": re.compile(r"\b(?:kulcha|poori\s+bhaji|pav\s+bhaji)\b", re.I),
    },
    {
        "food_label": "dhokla",
        "confirmed_keep": 69,
        "cap": 70,
        "commons_categories": ["Category:Dhokla", "Category:Khaman"],
        "commons_searches": ["dhokla", "khaman dhokla", "khaman", "rava dhokla", "besan dhokla"],
        "wiki_pages": [("en", "Dhokla"), ("gu", "ઢોકળાં"), ("hi", "ढोकला")],
        "openverse_terms": ["dhokla", "khaman dhokla", "khaman", "rava dhokla"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["dhokla"],
        "archive_terms": ["dhokla"],
        "include_re": re.compile(r"(?:dhokla|khaman|ઢોકળાં|ढोकला)", re.I),
        "exclude_re": re.compile(r"\b(?:idli|dosa|handvo|thepla)\b", re.I),
    },
    {
        "food_label": "biryani",
        "confirmed_keep": 70,
        "cap": 70,
        "commons_categories": ["Category:Biryani", "Category:Hyderabadi biryani", "Category:Chicken biryani", "Category:Vegetable biryani", "Category:Mutton biryani"],
        "commons_searches": ["hyderabadi biryani", "chicken biryani", "veg biryani", "mutton biryani", "dum biryani", "donne biryani"],
        "wiki_pages": [("en", "Biryani"), ("en", "Hyderabadi_biryani")],
        "openverse_terms": ["hyderabadi biryani", "chicken biryani", "veg biryani", "mutton biryani", "dum biryani"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress", "rawpixel"],
        "openverse_pages": 6,
        "wp_terms": ["biryani"],
        "archive_terms": ["biryani"],
        "include_re": re.compile(r"(?:biryani|biriyani|briyani)", re.I),
        "exclude_re": re.compile(r"\b(?:fried\s+rice|nasi\s+goreng|paella|risotto|kofta\s+biryani)\b", re.I),
    },
    {
        "food_label": "dosa",
        "confirmed_keep": 70,
        "cap": 70,
        "commons_categories": ["Category:Dosa", "Category:Masala dosa", "Category:Rava dosa", "Category:Benne dosa", "Category:Set dosa", "Category:Cheese dosa"],
        "commons_searches": ["masala dosa", "plain dosa", "rava dosa", "mysore masala dosa", "set dosa", "benne dosa"],
        "wiki_pages": [("en", "Dosa"), ("en", "Masala_dosa"), ("ta", "தோசை")],
        "openverse_terms": ["masala dosa", "rava dosa", "plain dosa", "mysore masala dosa", "ghee roast dosa"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["dosa", "masala dosa"],
        "archive_terms": ["masala dosa", "dosa"],
        "include_re": re.compile(r"(?:masala\s+dosa|plain\s+dosa|rava\s+dosa|set\s+dosa|mysore\s+dosa|benne\s+dosa|neer\s+dosa|ghee\s+roast|dosai|\bdosa\b)", re.I),
        "exclude_re": re.compile(r"\b(?:uttapam|idli\s+vada|crepe\s+french|dough\s+donut)\b", re.I),
    },
    {
        "food_label": "jalebi",
        "confirmed_keep": 73,
        "cap": 70,
        "commons_categories": ["Category:Jalebi"],
        "commons_searches": ["jalebi", "kesar jalebi", "crispy jalebi", "jilabi", "jalebi rabri"],
        "wiki_pages": [("en", "Jalebi"), ("hi", "जलेबी"), ("gu", "જલેબી")],
        "openverse_terms": ["jalebi", "kesar jalebi", "jilabi"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["jalebi"],
        "archive_terms": ["jalebi"],
        "include_re": re.compile(r"(?:jalebi|jilabi|jilebi|जलेबी|જલેબી)", re.I),
        "exclude_re": re.compile(r"\b(?:gulab\s+jamun|laddu|laddoo|barfi|halwa|rasmalai|zoolbia|bamieh)\b", re.I),
    },
    {
        "food_label": "pani_puri",
        "confirmed_keep": 75,
        "cap": 70,
        "commons_categories": ["Category:Panipuri", "Category:Chaat"],
        "commons_searches": ["pani puri", "panipuri", "golgappa", "gol gappa", "puchka", "phuchka"],
        "wiki_pages": [("en", "Panipuri"), ("hi", "पानीपूरी"), ("bn", "ফুচকা"), ("mr", "पाणीपुरी")],
        "openverse_terms": ["pani puri", "panipuri", "golgappa", "gol gappa", "puchka", "phuchka"],
        "openverse_sources": ["flickr", "wikimedia", "wordpress"],
        "openverse_pages": 6,
        "wp_terms": ["pani puri", "golgappa"],
        "archive_terms": ["pani puri", "golgappa"],
        "include_re": re.compile(r"(?:pani\s*puri|panipuri|gol\s*gappa|golgappa|puchka|phuchka|ফুচকা|पानीपूरी|पाणीपुरी)", re.I),
        "exclude_re": re.compile(r"\b(?:sev\s+puri|bhel\s+puri|dahi\s+puri|papdi\s+chaat|samosa|kachori)\b", re.I),
    },
]


def polite_get_json(url: str, sleep_s: float = 0.25, timeout_s: float = 12.0, label: str = "") -> dict | list:
    for attempt in range(3):
        if sleep_s > 0:
            time.sleep(sleep_s)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 2:
                ra = e.headers.get("Retry-After")
                wait = min(10.0, float(ra)) if (ra and ra.isdigit()) else min(8.0, 2.0 * (attempt + 1))
                print(f"  [HTTP {e.code}] {label} retrying in {wait:.1f}s", flush=True)
                time.sleep(wait)
                continue
            return {}
        except Exception:
            if attempt < 2:
                time.sleep(1.0)
                continue
            return {}
    return {}


def download_binary_fast(url: str, dest: Path, timeout_s: float = 12.0) -> tuple[bool, str]:
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = resp.read(MAX_BYTES + 1)
            if len(data) < 4096:
                return False, "file_too_small"
            if len(data) > MAX_BYTES:
                return False, "file_size_out_of_range"
            dest.write_bytes(data)
            return True, ""
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt == 0:
                time.sleep(2.0)
                continue
            return False, f"http_{e.code}"
        except Exception as exc:
            if attempt == 0:
                time.sleep(0.7)
                continue
            return False, f"err_{type(exc).__name__}"
    return False, "download_failed"


def list_cat_paginated(cat_title: str, max_pages: int = 3) -> list[str]:
    titles: list[str] = []
    cmcontinue = ""
    for _ in range(max_pages):
        params = {
            "action": "query", "format": "json", "list": "categorymembers",
            "cmtitle": cat_title, "cmtype": "file", "cmlimit": 100,
        }
        if cmcontinue:
            params["cmcontinue"] = cmcontinue
        d = polite_get_json(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", sleep_s=0.3, label=cat_title)
        if not isinstance(d, dict):
            break
        for m in d.get("query", {}).get("categorymembers", []):
            if m.get("title"):
                titles.append(m["title"])
        cmcontinue = (d.get("continue") or {}).get("cmcontinue", "")
        if not cmcontinue:
            break
    return titles


def search_commons_paginated(query: str, max_pages: int = 2) -> list[str]:
    titles: list[str] = []
    sroffset = 0
    for _ in range(max_pages):
        params = {
            "action": "query", "format": "json", "list": "search",
            "srsearch": f"filetype:bitmap {query}", "srnamespace": 6, "srlimit": 50, "sroffset": sroffset,
        }
        d = polite_get_json(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", sleep_s=0.3, label=f"cm:{query}")
        if not isinstance(d, dict):
            break
        hits = d.get("query", {}).get("search", [])
        for h in hits:
            if h.get("title"):
                titles.append(h["title"])
        if "continue" in d and "sroffset" in d["continue"]:
            sroffset = int(d["continue"]["sroffset"])
        else:
            break
    return titles


def query_wiki_polite(lang: str, page_title: str) -> list[str]:
    qs = urllib.parse.urlencode({
        "action": "query", "format": "json", "titles": page_title, "prop": "images", "imlimit": 50,
    })
    d = polite_get_json(f"https://{lang}.wikipedia.org/w/api.php?{qs}", sleep_s=0.25, label=f"wp:{lang}:{page_title}")
    if not isinstance(d, dict):
        return []
    out = []
    for p in d.get("query", {}).get("pages", {}).values():
        for im in p.get("images", []):
            t = im.get("title", "")
            if t and not NON_PHOTO_TITLE_RE.search(t):
                if ":" in t:
                    t = "File:" + t.split(":", 1)[1]
                out.append(t)
    return out


def fetch_commons_meta_polite(titles: list[str], cat_label: str = "") -> list[dict]:
    out = []
    total_batches = max(1, (len(titles) + 19) // 20)
    for bidx, i in enumerate(range(0, len(titles), 20), start=1):
        batch = titles[i : i + 20]
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": "|".join(batch),
            "prop": "imageinfo|categories", "iiprop": "url|size|mime|extmetadata",
            "cllimit": 50,
        })
        d = polite_get_json(f"{COMMONS_API}?{qs}", sleep_s=0.32, label=f"{cat_label} cm_meta {bidx}/{total_batches}")
        if not isinstance(d, dict):
            continue
        for p in d.get("query", {}).get("pages", {}).values():
            iis = p.get("imageinfo") or []
            if not iis:
                continue
            ii = iis[0]
            ext = ii.get("extmetadata") or {}
            cats = " ".join(c.get("title", "") for c in (p.get("categories") or []))
            lic = strip_html((ext.get("LicenseShortName") or {}).get("value", ""))
            raw_lic_url = strip_html((ext.get("LicenseUrl") or {}).get("value", ""))
            artist = strip_html((ext.get("Artist") or {}).get("value", ""))
            attrib = strip_html((ext.get("Attribution") or {}).get("value", ""))
            out.append({
                "title": p.get("title", ""),
                "source_url": ii.get("descriptionurl", ""),
                "image_url": ii.get("url", ""),
                "mime": ii.get("mime", ""),
                "width": int(ii.get("width") or 0),
                "height": int(ii.get("height") or 0),
                "size": int(ii.get("size") or 0),
                "license": lic,
                "license_url": resolve_license_url(lic, raw_lic_url),
                "creator": artist or attrib,
                "description": strip_html((ext.get("ImageDescription") or {}).get("value", "")),
                "categories": cats,
            })
    return out


def query_openverse_by_source(query: str, source_filter: str, max_pages: int = 6) -> list[dict]:
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        qs = urllib.parse.urlencode({
            "q": query,
            "source": source_filter,
            "license": "cc0,pdm,by,by-sa",
            "page_size": 20,
            "page": page,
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
    return out


def query_wp_photos(term: str, max_pages: int = 3) -> list[dict]:
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        qs = urllib.parse.urlencode({"search": term, "per_page": 20, "page": page, "_embed": 1})
        data = polite_get_json(f"{WP_PHOTOS_API}?{qs}", sleep_s=0.25, label=f"wp_photos:{term} p{page}")
        if not isinstance(data, list) or not data:
            break
        for it in data:
            emb = it.get("_embedded", {})
            author = ((emb.get("author") or [{}])[0]).get("name") or ""
            media = (emb.get("wp:featuredmedia") or [{}])[0]
            img_u = str(media.get("source_url") or "")
            m_det = media.get("media_details") or {}
            w = int(m_det.get("width") or 0)
            h = int(m_det.get("height") or 0)
            desc = strip_html((it.get("content") or {}).get("rendered", ""))
            title_val = desc[:90].strip() or f"wp_photo_{it.get('id', '')}"
            out.append({
                "api_source": "WordPress Photo Directory (CC0)",
                "title": title_val,
                "image_url": img_u,
                "source_url": str(it.get("link") or ""),
                "mime": str(media.get("mime_type") or "image/jpeg"),
                "width": w,
                "height": h,
                "size": 100_000,
                "license": "CC0",
                "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                "creator": str(author).strip(),
                "description": desc,
                "categories": desc,
            })
    return out


def query_archive_cc(term: str) -> list[dict]:
    qs = urllib.parse.urlencode({
        "q": f'("{term}") AND mediatype:(image) AND licenseurl:(*creativecommons.org*)',
        "fl[]": "identifier,title,licenseurl,creator",
        "rows": 20, "page": 1, "output": "json",
    })
    d = polite_get_json(f"{ARCHIVE_SEARCH_API}?{qs}", sleep_s=0.3, label=f"archive:{term}")
    if not isinstance(d, dict):
        return []
    out: list[dict] = []
    for doc in d.get("response", {}).get("docs", []):
        ident = doc.get("identifier")
        lic_url = str(doc.get("licenseurl") or "").strip()
        if not ident or not lic_url:
            continue
        low_lu = lic_url.lower()
        if "/by-nc" in low_lu or "/by-nd" in low_lu:
            continue
        lic = "CC0" if "/zero/" in low_lu else ("Public domain" if "/publicdomain/" in low_lu else ("CC BY-SA" if "/by-sa/" in low_lu else ("CC BY" if "/by/" in low_lu else "")))
        if not lic:
            continue
        creator = doc.get("creator")
        if isinstance(creator, list):
            creator = ", ".join(str(x) for x in creator)
        meta = polite_get_json(f"https://archive.org/metadata/{urllib.parse.quote(str(ident))}", sleep_s=0.25, label=f"archive_meta:{ident}")
        if not isinstance(meta, dict):
            continue
        files = meta.get("files", [])
        img_file = next((f["name"] for f in files if str(f.get("source", "")).lower() == "original" and str(f.get("name", "")).lower().endswith((".jpg", ".jpeg", ".png"))), "")
        if not img_file:
            continue
        out.append({
            "api_source": "Internet Archive",
            "title": str(doc.get("title") or ident),
            "image_url": f"https://archive.org/download/{ident}/{urllib.parse.quote(img_file)}",
            "source_url": f"https://archive.org/details/{ident}",
            "mime": "image/jpeg",
            "width": 0,
            "height": 0,
            "size": 100_000,
            "license": lic,
            "license_url": lic_url,
            "creator": str(creator or "").strip(),
            "description": str(doc.get("title") or ""),
            "categories": str(doc.get("title") or ""),
        })
    return out


def build_s226_contact_sheets(cat: str, rows: list[dict[str, str]], sheets_dir: Path) -> list[Path]:
    sheets_dir.mkdir(parents=True, exist_ok=True)
    per_page = 24
    pages = [rows[i : i + per_page] for i in range(0, len(rows), per_page)] if rows else [[]]
    created: list[Path] = []
    for pidx, chunk in enumerate(pages, start=1):
        cols = 4
        cell_w, cell_h = 440, 390
        pad = 16
        banner_h = 70
        grid_rows = max(1, math.ceil(max(1, len(chunk)) / cols))
        canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, banner_h + grid_rows * (cell_h + pad) + pad), (245, 248, 246))
        draw = ImageDraw.Draw(canvas)
        font = ImageFont.load_default()
        draw.rectangle([(0, 0), (canvas.width, banner_h)], fill=(15, 82, 87))
        draw.text((18, 14), f"NutriScan Stage 2.26 Expanded Collection — {cat} (Page {pidx}/{len(pages)}, {len(rows)} Pending)", fill=(255, 255, 255), font=font)
        draw.text((18, 38), "Multi-source commercial-use CC0/PD/CC-BY/CC-BY-SA verified & deduped vs entire dataset. All PENDING.", fill=(204, 251, 241), font=font)
        if not chunk:
            draw.text((24, banner_h + 24), f"No additional non-duplicate open-license candidates found for '{cat}'.", fill=(120, 53, 15), font=font)
        for idx, r in enumerate(chunk):
            gc = idx % cols
            gr = idx // cols
            x0 = pad + gc * (cell_w + pad)
            y0 = banner_h + pad + gr * (cell_h + pad)
            draw.rectangle([(x0, y0), (x0 + cell_w, y0 + cell_h)], fill=(255, 255, 255), outline=(200, 215, 205), width=2)
            with Image.open(Path(r["local_image_path"])) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
                rgb.thumbnail((cell_w - 16, 270), Image.Resampling.LANCZOS)
                canvas.paste(rgb, (x0 + (cell_w - rgb.width) // 2, y0 + 8 + (270 - rgb.height) // 2))
            ty = y0 + 286
            global_num = (pidx - 1) * per_page + idx + 1
            draw.text((x0 + 10, ty), f"#{global_num:02d} {r['filename']} ({r['image_width']}x{r['image_height']})", fill=(15, 82, 87), font=font)
            draw.text((x0 + 10, ty + 18), f"{r['source_dataset'][:24]} | {r['license'][:18]} | Blur:{r['blur_score']}", fill=(55, 65, 81), font=font)
            draw.text((x0 + 10, ty + 36), f"By: {r['creator_or_attribution'][:46]}", fill=(55, 65, 81), font=font)
        if pidx == 1:
            p1 = sheets_dir / f"{cat}_candidates_s226_sheet_v1.jpg"
            canvas.save(p1, format="JPEG", quality=90)
            created.append(p1)
        if len(pages) > 1:
            pp = sheets_dir / f"{cat}_candidates_s226_sheet_p{pidx:02d}.jpg"
            canvas.save(pp, format="JPEG", quality=90)
            created.append(pp)
    return created


S226_PAGE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.26 Expanded Collection — __CAT__</title>
<style>
  body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }
  header { background: #0f5257; color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 20; }
  header h1 { margin: 0 0 6px 0; font-size: 19px; }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 13px; }
  .btn, .nav-btn { background: #fff; color: #0f5257; border: none; border-radius: 6px; padding: 7px 11px; font-weight: 700; cursor: pointer; text-decoration: none; font-size: 12.5px; }
  .wrap { max-width: 1520px; margin: 18px auto; padding: 0 16px 40px 16px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 16px; }
  .card { background: #fff; border: 2px solid #d5e0d8; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }
  .card.state-KEEP { border-color: #16a34a; }
  .card.state-FLAG { border-color: #d97706; }
  .card.state-REJECT { border-color: #dc2626; }
  .img-box { height: 320px; background: #eaeceb; display: flex; align-items: center; justify-content: center; }
  .img-box img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .body { padding: 12px 14px; font-size: 12.5px; line-height: 1.45; display: flex; flex-direction: column; gap: 6px; }
  .head { display: flex; justify-content: space-between; align-items: center; }
  .pill { padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; background: #e2e8f0; color: #334155; }
  .pill-KEEP { background: #dcfce7; color: #166534; }
  .pill-FLAG { background: #fef3c7; color: #92400e; }
  .pill-REJECT { background: #fee2e2; color: #991b1b; }
  .btns { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: 4px; }
  .dec-btn { padding: 7px 0; border: 1px solid #cbd5e1; border-radius: 6px; background: #f8fafc; font-weight: 700; cursor: pointer; }
  .dec-btn.active[data-val="KEEP"] { background: #16a34a; color: #fff; border-color: #16a34a; }
  .dec-btn.active[data-val="FLAG"] { background: #d97706; color: #fff; border-color: #d97706; }
  .dec-btn.active[data-val="REJECT"] { background: #dc2626; color: #fff; border-color: #dc2626; }
  .dec-btn.active[data-val="pending"] { background: #475569; color: #fff; border-color: #475569; }
  .r-in { padding: 7px 9px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12px; width: 100%; box-sizing: border-box; }
</style></head><body>
<header>
  <h1>Stage 2.26 Expanded Collection — __CAT__ (__COUNT__ New Pending Candidates | Current KEEP: __COMB_KEEP__)</h1>
  <div class="bar">
    <a class="nav-btn" href="00_stage2_26_dashboard_v1.html">&larr; Stage 2.26 Dashboard</a>
    <a class="nav-btn" href="../../human_review_hub_v5/00_master_review_workspace_v5.html">Master Hub v5</a>
    <a class="nav-btn" href="../__SHEET_REL__" target="_blank">Contact Sheet</a>
    <span id="statPill" style="background:rgba(255,255,255,0.16);padding:6px 10px;border-radius:6px;font-weight:700;">Loading...</span>
    <button type="button" class="btn" onclick="exportCatCsv()">Export Category CSV</button>
    <button type="button" class="btn" onclick="exportSafeJson()">Export Stage 2.26 Safe-Save JSON</button>
  </div>
</header>
<div class="wrap"><div class="grid" id="cardsGrid">__CARDS__</div></div>
<script>
const STORAGE_KEY = 'nutriscan_stage2_26_supp_v1';
const CAT = __CAT_JSON__;
const ROWS = __ROWS_JSON__;
const ALL_META = __ALL_META_JSON__;
function loadS() { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') || {}; } catch { return {}; } }
function saveS(s) { localStorage.setItem(STORAGE_KEY, JSON.stringify(s)); }
function setDec(fn, d) { const s = loadS(); const p = s[fn] || { d: 'pending', r: '' }; s[fn] = { d, r: p.r || '', ts: Date.now() }; saveS(s); render(); }
function setNote(fn, r) { const s = loadS(); const p = s[fn] || { d: 'pending', r: '' }; s[fn] = { d: p.d || 'pending', r, ts: Date.now() }; saveS(s); }
function render() {
  const s = loadS();
  let rev = 0, K = 0, F = 0, R = 0;
  ROWS.forEach(row => {
    const st = s[row.filename] || { d: 'pending', r: '' };
    if (st.d === 'KEEP') { K++; rev++; } else if (st.d === 'FLAG') { F++; rev++; } else if (st.d === 'REJECT') { R++; rev++; }
    let card = null;
    document.querySelectorAll('article.card').forEach(c => { if (c.dataset.fn === row.filename) card = c; });
    if (card) {
      card.className = 'card state-' + st.d;
      const p = card.querySelector('.pill');
      if (p) { p.className = 'pill pill-' + st.d; p.textContent = st.d.toUpperCase(); }
      card.querySelectorAll('.dec-btn').forEach(b => b.classList.toggle('active', b.dataset.val === st.d));
      const inp = card.querySelector('.r-in');
      if (inp && inp.value !== st.r) inp.value = st.r;
    }
  });
  document.getElementById('statPill').textContent = `Reviewed: ${rev} / ${ROWS.length} | Pending: ${ROWS.length - rev} | KEEP:${K} FLAG:${F} REJECT:${R}`;
}
function esc(v) { const s = String(v ?? ''); return (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) ? '"' + s.replace(/"/g, '""') + '"' : s; }
function exportCatCsv() {
  const s = loadS();
  const cols = ['food_label','filename','relative_path_from_s226','local_image_path','source_dataset','original_commons_filename','original_source_url','creator_or_attribution','license','license_url','commercial_use_permission','attribution_requirement','image_width','image_height','image_dimensions','blur_score','human_final_decision','human_reason','reviewer_status'];
  const lines = [cols.map(esc).join(',')];
  ROWS.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    const c = { ...r, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
    lines.push(cols.map(k => esc(c[k])).join(','));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = CAT + '_stage2_26_review.csv';
  a.click();
}
function exportSafeJson() {
  const s = loadS(); const decisions = {};
  ALL_META.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    decisions[r.filename] = { food_label: r.food_label, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify({ schema_version: 'stage2_26_supp_v1', exported_at: new Date().toISOString(), decisions }, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_26_supplemental_safe_save.json';
  a.click();
}
document.getElementById('cardsGrid').addEventListener('click', (e) => {
  const btn = e.target.closest ? e.target.closest('.dec-btn') : null;
  if (btn && btn.dataset.fn && btn.dataset.val) setDec(btn.dataset.fn, btn.dataset.val);
});
document.getElementById('cardsGrid').addEventListener('input', (e) => {
  const inp = e.target && e.target.classList && e.target.classList.contains('r-in') ? e.target : null;
  if (inp && inp.dataset.fn) setNote(inp.dataset.fn, inp.value);
});
render();
</script>
</body></html>"""


def main(save_progress_only: bool = False) -> None:
    before_imm = collect_immutable_snapshot()
    S226_DIR.mkdir(parents=True, exist_ok=True)
    S226_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    S226_VISUAL_DIR.mkdir(parents=True, exist_ok=True)
    S226_CKPT_DIR.mkdir(parents=True, exist_ok=True)

    stop_requested = False

    def _handle_stop(signum, _frame):
        nonlocal stop_requested
        stop_requested = True
        print(f"\n[SIGNAL {signum}] Graceful stop requested; finishing current item and saving partial checkpoint...", flush=True)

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
    ):
        register_prior_csv(p)

    print(f"Loaded complete priors: urls={len(known_urls)} titles={len(known_titles)} hashes={len(known_hashes)} dhashes={len(known_dhashes)}", flush=True)

    manifest_rows: list[dict[str, str]] = []
    audit_rows: list[dict[str, str]] = []
    review_rows: list[dict[str, str]] = []
    summary_stats: dict[str, dict] = {}

    for cfg in S226_TARGETS:
        cat = cfg["food_label"]
        cap = cfg["cap"]
        cat_dir = S226_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        ckpt_p = S226_CKPT_DIR / f"{cat}.json"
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
                    summary_stats[cat] = {**ck["summary"], "status": "COMPLETED"}
                    print(f"[{cat}] RESUMED from checkpoint ({len(c_man)} items)", flush=True)
                    continue
            except Exception as exc:
                print(f"[{cat}] Checkpoint invalid ({exc}); re-collecting cleanly", flush=True)

        # Inspect any preserved partial files on disk so we NEVER overwrite or re-download duplicates
        existing_cat_files = sorted(p for p in cat_dir.iterdir() if p.is_file())
        max_serial = 0
        for ep in existing_cat_files:
            m_ser = re.search(r"_s226_(\d+)\.", ep.name)
            if m_ser:
                max_serial = max(max_serial, int(m_ser.group(1)))
            try:
                known_hashes.add(sha256_file(ep))
                with Image.open(ep) as im:
                    known_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
            except Exception:
                pass

        if save_progress_only:
            summary_stats[cat] = {
                "found": 0,
                "evaluated": 0,
                "collected": len(existing_cat_files),
                "skips": {},
                "status": f"PARTIAL_IN_FLIGHT ({len(existing_cat_files)} preserved files on disk)" if existing_cat_files else "PENDING_NOT_STARTED",
            }
            continue

        if stop_requested:
            summary_stats[cat] = {"found": 0, "evaluated": 0, "collected": len(existing_cat_files), "skips": {}, "status": "STOPPED_BEFORE_START"}
            continue

        print(f"[{cat}] Starting Stage 2.26 collection (cap={cap}, current_keep={cfg['confirmed_keep']}, existing_files={len(existing_cat_files)}, next_serial={max_serial + 1})...", flush=True)
        cat_rows: list[dict[str, str]] = []
        cat_review_rows: list[dict[str, str]] = []
        cat_audit_rows: list[dict[str, str]] = []
        partial_ckpt_p = S226_CKPT_DIR / f"{cat}_partial.json"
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
                print(f"[{cat}] Loaded partial checkpoint: {len(cat_rows)} items, {len(done_keys_partial)} previously audited", flush=True)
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

        # 1. WordPress Photo Directory (CC0)
        for wt in cfg["wp_terms"]:
            for it in query_wp_photos(wt, max_pages=3):
                add_cand(it)

        # 2. Wikimedia Commons (paginated categories + searches + Wikipedia pages)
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

        print(f"[{cat}] Commons unseen titles={len(unique_cm)} ({skipped_known_cm} known)", flush=True)
        if unique_cm:
            for m in fetch_commons_meta_polite(unique_cm, cat_label=cat):
                m["api_source"] = "Wikimedia Commons / Wikipedia"
                add_cand(m)

        # 3. Openverse split by source (flickr, wikimedia, wordpress, rawpixel)
        for src_f in cfg["openverse_sources"]:
            for term in cfg["openverse_terms"]:
                for it in query_openverse_by_source(term, src_f, max_pages=cfg["openverse_pages"]):
                    add_cand(it)

        # 4. Internet Archive Creative Commons images
        for at in cfg["archive_terms"]:
            for it in query_archive_cc(at):
                add_cand(it)

        print(f"[{cat}] Total candidate metadata records gathered: {len(candidates)}", flush=True)

        for cand in candidates:
            if stop_requested or len(cat_rows) >= cap:
                break
            c_key = str(cand.get("source_url") or cand.get("image_url") or cand.get("title") or "")
            if c_key and c_key in done_keys_partial:
                continue
            evaluated += 1
            if evaluated % 25 == 0:
                partial_ckpt_p.write_text(json.dumps({
                    "food_label": cat,
                    "manifest_rows": cat_rows,
                    "review_rows": cat_review_rows,
                    "audit_rows": cat_audit_rows,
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
                fname = f"{cat}_s226_{cand_num:04d}{ext}"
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
                                    attr_req = attribution_note(lic, creator, src_url)
                                    dims_str = f"{w}x{h}"
                                    next_serial = cand_num
                                    row = {
                                        "candidate_id": f"{cat}_s226_{cand_num:04d}",
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path_from_s226": f"{cat}/{fname}",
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
                                        "relative_path_from_s226": f"{cat}/{fname}",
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
                "food_label": cat,
                "manifest_rows": cat_rows,
                "review_rows": cat_review_rows,
                "audit_rows": cat_audit_rows,
            }, indent=2), encoding="utf-8")
            summary_stats[cat] = {"found": len(candidates), "evaluated": evaluated, "collected": len(cat_rows), "skips": dict(skip_counts), "status": "PAUSED_PARTIAL"}
            manifest_rows.extend(cat_rows)
            review_rows.extend(cat_review_rows)
            audit_rows.extend(cat_audit_rows)
            print(f"[{cat}] PAUSED cleanly with {len(cat_rows)} saved items in partial checkpoint.", flush=True)
            break

        build_s226_contact_sheets(cat, cat_rows, S226_SHEETS_DIR)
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
        "candidate_id", "food_label", "filename", "relative_path_from_s226", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permission", "attribution_requirement",
        "image_width", "image_height", "image_dimensions", "sha256", "dhash", "blur_score",
        "duplicate_check_status", "collected_at", "human_final_decision", "reviewer_status",
    ]
    rev_cols = [
        "food_label", "filename", "relative_path_from_s226", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permission", "attribution_requirement",
        "image_width", "image_height", "image_dimensions", "sha256", "blur_score", "collected_at",
        "duplicate_check_status", "human_final_decision", "human_reason", "reviewer_status",
    ]
    aud_cols = ["food_label", "api_source", "title", "original_source_url", "license", "license_url", "creator_or_attribution", "commercial_use_permission", "audit_status", "reason"]

    write_csv_rows(OUT_S226_MANIFEST_CSV, man_cols, manifest_rows)
    write_csv_rows(OUT_S226_REVIEW_CSV, rev_cols, review_rows)
    write_csv_rows(OUT_S226_AUDIT_CSV, aud_cols, audit_rows)

    all_meta = json.dumps(review_rows)
    dash_rows_html = []
    for cfg in S226_TARGETS:
        cat = cfg["food_label"]
        c_rows = [r for r in review_rows if r["food_label"] == cat]
        cards = []
        for idx, r in enumerate(c_rows, start=1):
            img_rel = f"../{r['relative_path_from_s226']}"
            cards.append(
                f'<article class="card state-pending" data-fn="{html.escape(r["filename"])}">'
                f'<div class="img-box"><a href="{html.escape(img_rel)}" target="_blank"><img src="{html.escape(img_rel)}" loading="lazy" /></a></div>'
                f'<div class="body">'
                f'<div class="head"><strong>#{idx:02d} {html.escape(r["filename"])}</strong><span class="pill">PENDING</span></div>'
                f'<div><strong>Source:</strong> {html.escape(r["source_dataset"])} | <strong>Dims:</strong> {r["image_dimensions"]} | <strong>Blur:</strong> {r["blur_score"]}</div>'
                f'<div><strong>Creator:</strong> {html.escape(r["creator_or_attribution"])} | <strong>License:</strong> {html.escape(r["license"])} (<a href="{html.escape(r["license_url"])}" target="_blank">URL</a>) | <strong>Comm Use:</strong> {r["commercial_use_permission"]}</div>'
                f'<div><strong>Attribution:</strong> {html.escape(r["attribution_requirement"])}</div>'
                f'<div><strong>Source URL:</strong> <a href="{html.escape(r["original_source_url"])}" target="_blank">{html.escape(r["original_source_url"])}</a></div>'
                f'<div class="btns">'
                f'<button type="button" class="dec-btn" data-fn="{html.escape(r["filename"])}" data-val="KEEP">KEEP</button>'
                f'<button type="button" class="dec-btn" data-fn="{html.escape(r["filename"])}" data-val="FLAG">FLAG</button>'
                f'<button type="button" class="dec-btn" data-fn="{html.escape(r["filename"])}" data-val="REJECT">REJECT</button>'
                f'<button type="button" class="dec-btn active" data-fn="{html.escape(r["filename"])}" data-val="pending">pending</button>'
                f'</div>'
                f'<input type="text" class="r-in" data-fn="{html.escape(r["filename"])}" placeholder="Human reason / note" value="" />'
                f'</div></article>'
            )
        empty_note = (
            '<div style="background:#fffbeb;border:1px solid #fcd34d;padding:18px;border-radius:10px;grid-column:1/-1;color:#78350f;">'
            f'<strong>No additional non-duplicate open-license candidates found for {html.escape(cat)}.</strong>'
            '</div>'
        )
        page_html = (
            S226_PAGE_TEMPLATE
            .replace("__CAT__", html.escape(cat))
            .replace("__COUNT__", str(len(c_rows)))
            .replace("__COMB_KEEP__", str(cfg["confirmed_keep"]))
            .replace("__SHEET_REL__", f"contact_sheets/{cat}_candidates_s226_sheet_v1.jpg")
            .replace("__CARDS__", "\n".join(cards) if cards else empty_note)
            .replace("__CAT_JSON__", json.dumps(cat))
            .replace("__ROWS_JSON__", json.dumps(c_rows))
            .replace("__ALL_META_JSON__", all_meta)
        )
        (S226_VISUAL_DIR / f"{cat}_s226_review_v1.html").write_text(page_html, encoding="utf-8")
        dash_rows_html.append(
            f"<tr><td><strong>{html.escape(cat)}</strong></td><td>{cfg['confirmed_keep']}</td>"
            f"<td>{len(c_rows)}</td><td>{len(c_rows)} pending</td>"
            f"<td><a href=\"{cat}_s226_review_v1.html\">Open Visual Review</a></td>"
            f"<td><a href=\"../contact_sheets/{cat}_candidates_s226_sheet_v1.jpg\" target=\"_blank\">Contact Sheet</a></td></tr>"
        )

    dash_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.26 Expanded Collection Dashboard</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }}
  header {{ background: #0f5257; color: #fff; padding: 18px 24px; }}
  .wrap {{ max-width: 1250px; margin: 20px auto; padding: 0 16px 40px 16px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d5e0d8; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }}
  th {{ background: #e6f4f4; color: #0f5257; }}
  a {{ color: #0f766e; font-weight: 700; }}
</style></head><body>
<header><h1>Stage 2.26 Expanded Multi-Source Review Dashboard ({len(review_rows)} New Pending Candidates)</h1>
<div>Commercial-use CC0/PDM/CC-BY/CC-BY-SA verified &amp; deduped against complete dataset | All remain PENDING</div></header>
<div class="wrap">
<p><a href="../../human_review_hub_v5/00_master_review_workspace_v5.html">&larr; Back to Master Hub v5</a> | Review CSV: <a href="../human_review_supplemental_stage2_26_v1.csv">human_review_supplemental_stage2_26_v1.csv</a> | Audit CSV: <a href="../supplemental_stage2_26_source_license_audit_v1.csv">supplemental_stage2_26_source_license_audit_v1.csv</a></p>
<table><thead><tr><th>Category</th><th>Reconciled KEEP (Stage 2.25)</th><th>Collected Stage 2.26</th><th>Status</th><th>Visual Review</th><th>Contact Sheet</th></tr></thead>
<tbody>{''.join(dash_rows_html)}</tbody></table>
</div></body></html>"""
    (S226_VISUAL_DIR / "00_stage2_26_dashboard_v1.html").write_text(dash_html, encoding="utf-8")

    src_c = Counter(r["source_dataset"] for r in manifest_rows)
    lic_c = Counter(r["license"] for r in manifest_rows)
    cat_c = Counter(r["food_label"] for r in manifest_rows)
    rep_lines = [
        "=" * 94,
        "NutriScan Phase 3 - Stage 2.26: Expanded Multi-Source Image Collection Report",
        "=" * 94,
        f"- Generated at                  : {now_iso()}",
        f"- Total new candidates (PENDING): {len(manifest_rows)}",
        f"- Total source items audited    : {len(audit_rows)}",
        f"- Source breakdown              : {dict(src_c)}",
        f"- License breakdown             : {dict(lic_c)}",
        "- Commercial use permitted      : 100% YES",
        "",
        "Category      | KEEP(2.25) | Found | Evaluated | Collected(2.26) | Skip Reasons",
        "--------------+------------+-------+-----------+-----------------+-------------",
    ]
    for cfg in S226_TARGETS:
        c = cfg["food_label"]
        st = summary_stats.get(c, {"found": 0, "evaluated": 0, "collected": 0, "skips": {}, "status": "PENDING_NOT_STARTED"})
        rep_lines.append(f"{c:13s} | {cfg['confirmed_keep']:10d} | {st['found']:5d} | {st['evaluated']:9d} | {st['collected']:15d} | {st.get('status', 'DONE')} | {st['skips']}")
    OUT_S226_REPORT_TXT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    resume_state = {
        "updated_at": now_iso(),
        "save_progress_only": save_progress_only,
        "completed_categories": [c["food_label"] for c in S226_TARGETS if (S226_CKPT_DIR / f"{c['food_label']}.json").exists()],
        "partial_categories_on_disk": [
            {
                "food_label": c["food_label"],
                "preserved_file_count": len(list((S226_DIR / c["food_label"]).glob("*"))) if (S226_DIR / c["food_label"]).exists() else 0,
                "has_partial_checkpoint_json": (S226_CKPT_DIR / f"{c['food_label']}_partial.json").exists(),
            }
            for c in S226_TARGETS
            if not (S226_CKPT_DIR / f"{c['food_label']}.json").exists()
            and ((S226_DIR / c["food_label"]).exists() and any((S226_DIR / c["food_label"]).iterdir()))
        ],
        "pending_categories": [
            c["food_label"]
            for c in S226_TARGETS
            if not (S226_CKPT_DIR / f"{c['food_label']}.json").exists()
            and not ((S226_DIR / c["food_label"]).exists() and any((S226_DIR / c["food_label"]).iterdir()))
        ],
        "sources_configured": [
            "WordPress Photo Directory (CC0 REST API)",
            "Wikimedia Commons (paginated categories & searches + regional Wikipedia)",
            "Openverse (per-source flickr, wikimedia, wordpress, rawpixel)",
            "Internet Archive (CC-licensed image search)",
        ],
        "resume_command": r'Set-Location "J:\Nutriscan\ai_model"; J:\Nutriscan\ai_model\food_vision_env\Scripts\python.exe collect_stage2_26_expanded.py',
    }
    (S226_CKPT_DIR / "stage2_26_resume_state_v1.json").write_text(json.dumps(resume_state, indent=2), encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    assert before_imm == after_imm, "Protected snapshot changed!"
    print(f"STAGE2_26_COLLECTION_OK save_progress_only={save_progress_only} total_checkpointed={len(manifest_rows)} by_cat={dict(cat_c)}")


if __name__ == "__main__":
    main(save_progress_only=("--save-progress-only" in sys.argv))
