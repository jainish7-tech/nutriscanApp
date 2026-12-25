from __future__ import annotations

import html
import json
import math
import re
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
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows


SUPP_V5_DIR = DATASET_DIR / "supplemental_v5"
SUPP_V5_SHEETS_DIR = SUPP_V5_DIR / "contact_sheets"
SUPP_V5_VISUAL_DIR = SUPP_V5_DIR / "visual_review"
SUPP_V5_CKPT_DIR = SUPP_V5_DIR / "_checkpoints"

OUT_V5_MANIFEST_CSV = SUPP_V5_DIR / "supplemental_v5_candidate_manifest_v1.csv"
OUT_V5_AUDIT_CSV = SUPP_V5_DIR / "supplemental_v5_source_license_audit_v1.csv"
OUT_V5_REVIEW_CSV = SUPP_V5_DIR / "human_review_supplemental_v5_v1.csv"
OUT_V5_REPORT_TXT = SUPP_V5_DIR / "supplemental_v5_collection_report_v1.txt"

MIN_BLUR_V5 = 45.0
MAX_ASPECT_V5 = 3.0

V5_TARGETS = [
    {
        "food_label": "dabeli",
        "confirmed_keep": 14,
        "pending_prior": 1,
        "cap": 35,
        "commons_categories": ["Category:Dabeli", "Category:Kutchi dabeli"],
        "commons_searches": ["dabeli", "daabeli", "kutchi dabeli", "kachchi dabeli", "દાબેલી", "दाबेली"],
        "wiki_pages": [("en", "Dabeli"), ("gu", "દાબેલી"), ("mr", "दाबेली"), ("hi", "दाबेली")],
        "openverse_terms": ["dabeli", "kutchi dabeli", "kachchi dabeli", "kacchi dabeli"],
        "openverse_pages": 6,
        "include_re": re.compile(r"(?:dabeli|daabeli|dabheli|kutchi\s*dabeli|દાબેલી|दाबेली)", re.I),
        "exclude_re": re.compile(r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|khallit|al-dabe|khallet|fleurs|arbres|pav\s+bhaji|vada\s+pav|burger|double\s+decker|doubles)\b", re.I),
    },
    {
        "food_label": "vada_pav",
        "confirmed_keep": 28,
        "pending_prior": 12,
        "cap": 40,
        "commons_categories": ["Category:Vada pav"],
        "commons_searches": ["vada pav", "wada pav", "vadapav", "batata vada pav", "mumbai vada pav"],
        "wiki_pages": [("en", "Vada_pav"), ("mr", "वडा_पाव"), ("hi", "वड़ा_पाव"), ("gu", "વડાપાંવ")],
        "openverse_terms": ["vada pav", "wada pav", "vadapav", "batata vada pav"],
        "openverse_pages": 6,
        "include_re": re.compile(r"(?:vada\s*pav|wada\s*pav|vadapav|wadapav|वडा\s*पाव|वड़ा\s*पाव|વડાપાંવ|વડા\s*પાવ)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|pav\s+bhaji|misal|samosa\s+pav|medu\s+vada|dahi\s+vada)\b", re.I),
    },
    {
        "food_label": "kathi_roll",
        "confirmed_keep": 18,
        "pending_prior": 39,
        "cap": 25,
        "commons_categories": ["Category:Kati roll", "Category:Kathi roll"],
        "commons_searches": ["kathi roll", "kati roll", "kaathi roll", "kolkata roll", "egg roll kolkata", "chicken kathi roll"],
        "wiki_pages": [("en", "Kati_roll"), ("bn", "কাঠি_রোল"), ("hi", "काठी_रोल")],
        "openverse_terms": ["egg roll kolkata", "chicken kathi roll", "chicken roll kolkata", "paneer kathi roll", "mutton kathi roll", "kathi roll", "kati roll"],
        "openverse_pages": 6,
        "include_re": re.compile(r"(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kathi_roll|kati_roll|kolkata.*roll|egg\s*roll.*kolkata|কাঠি|काठी)", re.I),
        "exclude_re": re.compile(r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|film\s+roll|burrito|shawarma|city\s+bus|trishaw|rickshaw|sushi\s+roll|vietnamese)\b", re.I),
    },
    {
        "food_label": "kofta",
        "confirmed_keep": 21,
        "pending_prior": 37,
        "cap": 25,
        "commons_categories": ["Category:Malai kofta", "Category:Kofta of India"],
        "commons_searches": ["malai kofta", "lauki kofta", "paneer kofta", "nargisi kofta", "veg kofta", "kofta curry indian"],
        "wiki_pages": [("en", "Malai_kofta"), ("hi", "कोफ्ता"), ("bn", "কোফতা")],
        "openverse_terms": ["malai kofta", "paneer kofta", "lauki kofta", "veg kofta", "vegetable kofta", "palak kofta", "kofta curry"],
        "openverse_pages": 6,
        "include_re": re.compile(r"(?:malai\s*kofta|lauki\s*kofta|paneer\s*kofta|nargisi\s*kofta|veg(?:etable)?\s*kofta|palak\s*kofta|indian\s*kofta|kofta\s*curry|कोफ्ता|কোফতা)", re.I),
        "exclude_re": re.compile(
            r"\b(?:turkish|istanbul|ankara|izmir|lebanese|armenian|iranian|persian|syrian|iraqi|egyptian|"
            r"greek|balkan|bulgarian|kebab|kebap|köfte|çiğ\s*köfte|izgara|adana|koobideh|falafel|tabbouleh|"
            r"lahmacun|baklava|kibbeh|cevap|börek|swedish\s+meatball|ikea)\b",
            re.I,
        ),
    },
    {
        "food_label": "pani_puri",
        "confirmed_keep": 27,
        "pending_prior": 31,
        "cap": 30,
        "commons_categories": ["Category:Panipuri"],
        "commons_searches": ["pani puri", "panipuri", "golgappa", "gol gappa", "puchka", "phuchka"],
        "wiki_pages": [("en", "Panipuri"), ("hi", "पानीपूरी"), ("bn", "ফুচকা"), ("mr", "पाणीपुरी")],
        "openverse_terms": ["pani puri", "panipuri", "golgappa", "gol gappa", "puchka", "phuchka"],
        "openverse_pages": 6,
        "include_re": re.compile(r"(?:pani\s*puri|panipuri|gol\s*gappa|golgappa|puchka|phuchka|ফুচকা|पानीपूरी|पाणीपुरी)", re.I),
        "exclude_re": re.compile(r"\b(?:sev\s+puri|bhel\s+puri|dahi\s+puri|papdi\s+chaat|samosa|kachori)\b", re.I),
    },
    {
        "food_label": "dhokla",
        "confirmed_keep": 37,
        "pending_prior": 21,
        "cap": 20,
        "commons_categories": ["Category:Dhokla", "Category:Khaman"],
        "commons_searches": ["dhokla", "khaman dhokla", "khaman", "rava dhokla", "besan dhokla"],
        "wiki_pages": [("en", "Dhokla"), ("gu", "ઢોકળાં"), ("hi", "ढोकला")],
        "openverse_terms": ["dhokla", "khaman dhokla", "khaman"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:dhokla|khaman|ઢોકળાં|ढोकला)", re.I),
        "exclude_re": re.compile(r"\b(?:idli|dosa|handvo|thepla)\b", re.I),
    },
    {
        "food_label": "dosa",
        "confirmed_keep": 34,
        "pending_prior": 27,
        "cap": 22,
        "commons_categories": ["Category:Dosa", "Category:Masala dosa", "Category:Rava dosa"],
        "commons_searches": ["masala dosa", "plain dosa", "rava dosa", "mysore masala dosa", "set dosa"],
        "wiki_pages": [("en", "Dosa"), ("en", "Masala_dosa"), ("ta", "தோசை")],
        "openverse_terms": ["masala dosa", "rava dosa", "plain dosa", "mysore dosa"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:masala\s+dosa|plain\s+dosa|rava\s+dosa|set\s+dosa|mysore\s+dosa|neer\s+dosa|dosai|\bdosa\b)", re.I),
        "exclude_re": re.compile(r"\b(?:uttapam|idli\s+vada|pesarattu\s+only|crepe\s+french)\b", re.I),
    },
    {
        "food_label": "jalebi",
        "confirmed_keep": 28,
        "pending_prior": 34,
        "cap": 25,
        "commons_categories": ["Category:Jalebi"],
        "commons_searches": ["jalebi", "kesar jalebi", "crispy jalebi", "jilabi", "hot jalebi"],
        "wiki_pages": [("en", "Jalebi"), ("hi", "जलेबी"), ("gu", "જલેબી")],
        "openverse_terms": ["jalebi", "kesar jalebi", "jilabi"],
        "openverse_pages": 6,
        "include_re": re.compile(r"(?:jalebi|jilabi|jilebi|जलेबी|જલેબી)", re.I),
        "exclude_re": re.compile(r"\b(?:gulab\s+jamun|laddu|laddoo|barfi|halwa|rasmalai|zoolbia|bamieh)\b", re.I),
    },
    {
        "food_label": "paneer_dish",
        "confirmed_keep": 28,
        "pending_prior": 37,
        "cap": 25,
        "commons_categories": ["Category:Palak paneer", "Category:Matar paneer", "Category:Shahi paneer", "Category:Paneer tikka"],
        "commons_searches": ["palak paneer", "paneer butter masala", "shahi paneer", "matar paneer", "kadai paneer"],
        "wiki_pages": [("en", "Palak_paneer"), ("en", "Mattar_paneer"), ("en", "Shahi_paneer")],
        "openverse_terms": ["palak paneer", "paneer butter masala", "shahi paneer", "matar paneer", "kadai paneer", "paneer tikka masala"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:palak\s+paneer|paneer\s+butter\s+masala|shahi\s+paneer|matar\s+paneer|mattar\s+paneer|kadai\s+paneer|paneer\s+tikka\s+masala|paneer\s+makhani|saag\s+paneer|paneer\s+curry)", re.I),
        "exclude_re": re.compile(r"\b(?:naan\s+only|kofta|pakora|roll|paratha|biryani|pulao|sandwich)\b", re.I),
    },
    {
        "food_label": "chole_bhature",
        "confirmed_keep": 42,
        "pending_prior": 16,
        "cap": 18,
        "commons_categories": ["Category:Chole bhature"],
        "commons_searches": ["chole bhature", "chana bhatura", "chhole bhature", "amritsari chole bhature"],
        "wiki_pages": [("en", "Chole_bhature"), ("hi", "छोले_भटूरे")],
        "openverse_terms": ["chole bhature", "chana bhatura", "chhole bhature"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:chole\s*bhature|chhole\s*bhature|chana\s*bhatura|छोले\s*भटूरे)", re.I),
        "exclude_re": re.compile(r"\b(?:kulcha|poori\s+bhaji|pav\s+bhaji)\b", re.I),
    },
    {
        "food_label": "pakora",
        "confirmed_keep": 48,
        "pending_prior": 10,
        "cap": 15,
        "commons_categories": ["Category:Pakora", "Category:Onion pakora", "Category:Bread pakora", "Category:Paneer pakora"],
        "commons_searches": ["pakora", "onion pakora", "bread pakora", "paneer pakora", "vegetable pakora"],
        "wiki_pages": [("en", "Pakora"), ("hi", "पकौड़ा")],
        "openverse_terms": ["pakora", "onion pakora", "bread pakora", "paneer pakora", "vegetable pakora"],
        "openverse_pages": 4,
        "include_re": re.compile(r"(?:pakora|pakoda|pakodi|bhajiya|bhajji|पकौड़ा)", re.I),
        "exclude_re": re.compile(r"\b(?:samosa|kachori|vada\s+pav|mirchi\s+only)\b", re.I),
    },
    {
        "food_label": "biryani",
        "confirmed_keep": 44,
        "pending_prior": 26,
        "cap": 14,
        "commons_categories": ["Category:Hyderabadi biryani", "Category:Chicken biryani", "Category:Vegetable biryani"],
        "commons_searches": ["hyderabadi biryani", "chicken biryani", "veg biryani", "mutton biryani", "dum biryani"],
        "wiki_pages": [("en", "Biryani"), ("en", "Hyderabadi_biryani")],
        "openverse_terms": ["hyderabadi biryani", "chicken biryani", "veg biryani", "mutton biryani"],
        "openverse_pages": 4,
        "include_re": re.compile(r"(?:biryani|biriyani|briyani)", re.I),
        "exclude_re": re.compile(r"\b(?:fried\s+rice|nasi\s+goreng|paella|risotto)\b", re.I),
    },
    {
        "food_label": "pav_bhaji",
        "confirmed_keep": 21,
        "pending_prior": 52,
        "cap": 15,
        "commons_categories": ["Category:Pav bhaji"],
        "commons_searches": ["pav bhaji", "mumbai pav bhaji", "cheese pav bhaji", "butter pav bhaji"],
        "wiki_pages": [("en", "Pav_bhaji")],
        "openverse_terms": ["pav bhaji", "mumbai pav bhaji", "cheese pav bhaji"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:pav\s*bhaji|paav\s*bhaji|bhaji\s*pav)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|vada\s*pav|wada\s*pav|misal\s*pav)\b", re.I),
    },
    {
        "food_label": "dal",
        "confirmed_keep": 11,
        "pending_prior": 92,
        "cap": 12,
        "commons_categories": ["Category:Dal makhani", "Category:Dal tadka", "Category:Dal fry"],
        "commons_searches": ["dal tadka", "dal makhani", "dal fry", "moong dal curry", "masoor dal bowl"],
        "wiki_pages": [("en", "Dal_makhani")],
        "openverse_terms": ["dal tadka", "dal makhani", "dal fry"],
        "openverse_pages": 4,
        "include_re": re.compile(r"\b(?:dal\s+tadka|dal\s+makhani|dal\s+fry|toor\s+dal|moong\s+dal|masoor\s+dal|urad\s+dal)\b", re.I),
        "exclude_re": re.compile(r"\b(?:dal\s+lake|kashmir|dalmatian|dallas|salvador|museo|thali|buffet|bati)\b", re.I),
    },
    {
        "food_label": "naan",
        "confirmed_keep": 19,
        "pending_prior": 76,
        "cap": 10,
        "commons_categories": ["Category:Garlic naan", "Category:Butter naan"],
        "commons_searches": ["garlic naan", "butter naan", "tandoori naan", "peshwari naan"],
        "wiki_pages": [("en", "Naan")],
        "openverse_terms": ["garlic naan", "butter naan", "tandoori naan"],
        "openverse_pages": 4,
        "include_re": re.compile(r"\b(?:garlic\s+naan|butter\s+naan|tandoori\s+naan|peshwari\s+naan|cheese\s+naan)\b", re.I),
        "exclude_re": re.compile(r"\b(?:pizza|uzbek|tajik|uyghur|afghan|persian|sangak|barbari|banana\s+bread|storefront)\b", re.I),
    },
]


def polite_get_json(url: str, sleep_s: float = 0.35, timeout_s: float = 12.0, label: str = "") -> dict:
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
                print(f"  [HTTP {e.code}] {label} retrying in {wait:.1f}s (attempt {attempt + 1}/3)", flush=True)
                time.sleep(wait)
                continue
            print(f"  [HTTP {e.code}] {label} skipped", flush=True)
            return {}
        except Exception as exc:
            if attempt < 2:
                print(f"  [REQ-RETRY {type(exc).__name__}] {label} attempt {attempt + 1}/3", flush=True)
                time.sleep(1.0)
                continue
            print(f"  [REQ-FAIL {type(exc).__name__}] {label} skipped", flush=True)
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
                time.sleep(0.8)
                continue
            return False, f"err_{type(exc).__name__}"
    return False, "download_failed"


def list_cat_polite(cat_title: str, limit: int = 80) -> list[str]:
    qs = urllib.parse.urlencode({
        "action": "query", "format": "json", "list": "categorymembers",
        "cmtitle": cat_title, "cmtype": "file", "cmlimit": min(limit, 100),
    })
    d = polite_get_json(f"{COMMONS_API}?{qs}", sleep_s=0.3, timeout_s=12.0, label=cat_title)
    return [m["title"] for m in d.get("query", {}).get("categorymembers", []) if m.get("title")]


def search_commons_polite(query: str, limit: int = 40) -> list[str]:
    qs = urllib.parse.urlencode({
        "action": "query", "format": "json", "list": "search",
        "srsearch": f"filetype:bitmap {query}", "srnamespace": 6, "srlimit": min(limit, 50),
    })
    d = polite_get_json(f"{COMMONS_API}?{qs}", sleep_s=0.3, timeout_s=12.0, label=f"cm:{query}")
    return [h["title"] for h in d.get("query", {}).get("search", []) if h.get("title")]


def query_wiki_polite(lang: str, page_title: str) -> list[str]:
    qs = urllib.parse.urlencode({
        "action": "query", "format": "json", "titles": page_title, "prop": "images", "imlimit": 50,
    })
    d = polite_get_json(f"https://{lang}.wikipedia.org/w/api.php?{qs}", sleep_s=0.25, timeout_s=10.0, label=f"wp:{lang}:{page_title}")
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
        d = polite_get_json(f"{COMMONS_API}?{qs}", sleep_s=0.35, timeout_s=12.0, label=f"{cat_label} meta {bidx}/{total_batches}")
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


def query_openverse_v5(query: str, max_pages: int = 5) -> list[dict]:
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        qs = urllib.parse.urlencode({
            "q": query,
            "license": "cc0,pdm,by,by-sa",
            "page_size": 20,
            "page": page,
        })
        data = polite_get_json(f"{OPENVERSE_API}?{qs}", sleep_s=0.2, timeout_s=12.0, label=f"ov:{query} p{page}")
        results = data.get("results", [])
        if not results:
            break
        for item in results:
            lic_code = (item.get("license") or "").lower()
            if lic_code not in ALLOWED_OPENVERSE_LICENSES:
                continue
            src_name = (item.get("source") or "unknown").lower()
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


def build_v5_contact_sheets(cat: str, rows: list[dict[str, str]], sheets_dir: Path) -> list[Path]:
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
        draw.text((18, 14), f"NutriScan Stage 2.23 Supplemental v5 — {cat} (Page {pidx}/{len(pages)}, {len(rows)} Total New Pending)", fill=(255, 255, 255), font=font)
        draw.text((18, 38), "Commercial-use CC0/PD/CC-BY/CC-BY-SA verified & deduped against all prior stages. Human review required.", fill=(204, 251, 241), font=font)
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
            draw.text((x0 + 10, ty + 18), f"{r['source_dataset'][:22]} | {r['license'][:20]} | Blur:{r['blur_score']}", fill=(55, 65, 81), font=font)
            draw.text((x0 + 10, ty + 36), f"By: {r['creator_or_attribution'][:46]}", fill=(55, 65, 81), font=font)
        if pidx == 1:
            p1 = sheets_dir / f"{cat}_candidates_v5_sheet_v1.jpg"
            canvas.save(p1, format="JPEG", quality=90)
            created.append(p1)
        if len(pages) > 1:
            pp = sheets_dir / f"{cat}_candidates_v5_sheet_p{pidx:02d}.jpg"
            canvas.save(pp, format="JPEG", quality=90)
            created.append(pp)
    return created


SUPP_V5_PAGE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.23 Supplemental v5 — __CAT__</title>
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
  <h1>Stage 2.23 Supplemental v5 — __CAT__ (__COUNT__ New Candidates | Confirmed KEEP: __COMB_KEEP__)</h1>
  <div class="bar">
    <a class="nav-btn" href="00_supplemental_v5_dashboard_v1.html">&larr; v5 Dashboard</a>
    <a class="nav-btn" href="../../human_review_hub_v3/00_master_review_workspace_v3.html">Master Hub v3</a>
    <a class="nav-btn" href="../__SHEET_REL__" target="_blank">Contact Sheet</a>
    <span id="statPill" style="background:rgba(255,255,255,0.16);padding:6px 10px;border-radius:6px;font-weight:700;">Loading...</span>
    <button type="button" class="btn" onclick="exportCatCsv()">Export Category CSV</button>
    <button type="button" class="btn" onclick="exportSafeJson()">Export v5 Safe-Save JSON</button>
  </div>
</header>
<div class="wrap"><div class="grid" id="cardsGrid">__CARDS__</div></div>
<script>
const STORAGE_KEY = 'nutriscan_stage2_23_supp_v5';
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
  const cols = ['food_label','filename','relative_path_from_supp_v5','local_image_path','source_dataset','original_commons_filename','original_source_url','creator_or_attribution','license','license_url','commercial_use_permitted','attribution_requirement','image_width','image_height','blur_score','human_final_decision','human_reason','reviewer_status'];
  const lines = [cols.map(esc).join(',')];
  ROWS.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    const c = { ...r, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
    lines.push(cols.map(k => esc(c[k])).join(','));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = CAT + '_supplemental_v5_review.csv';
  a.click();
}
function exportSafeJson() {
  const s = loadS(); const decisions = {};
  ALL_META.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    decisions[r.filename] = { food_label: r.food_label, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify({ schema_version: 'stage2_23_supp_v5', exported_at: new Date().toISOString(), decisions }, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_23_supplemental_v5_safe_save.json';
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


def main() -> None:
    before_imm = collect_immutable_snapshot()
    SUPP_V5_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_V5_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_V5_VISUAL_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_V5_CKPT_DIR.mkdir(parents=True, exist_ok=True)

    for cat_cfg in V5_TARGETS:
        cat_name = cat_cfg["food_label"]
        ckpt_p = SUPP_V5_CKPT_DIR / f"{cat_name}.json"
        if not ckpt_p.exists():
            cdir = SUPP_V5_DIR / cat_name
            if cdir.exists():
                for p in cdir.iterdir():
                    if p.is_file():
                        p.unlink()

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
                                    known_dhashes.append(compute_dhash(im))
                            except Exception:
                                pass
                            break
                rel = (r.get("reviewed_relative_path") or r.get("relative_image_path") or "").strip()
                if rel and (DATASET_DIR / rel).is_file():
                    lp = DATASET_DIR / rel
                    known_hashes.add(sha256_file(lp))
                    try:
                        with Image.open(lp) as im:
                            known_dhashes.append(compute_dhash(im))
                    except Exception:
                        pass

    for p in (
        MANIFEST_V1_CSV,
        DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
        OUT_SUPP_MANIFEST_CSV,
        OUT_V2_MANIFEST_CSV,
        OUT_V3_MANIFEST_CSV,
        OUT_V4_MANIFEST_CSV,
    ):
        register_prior_csv(p)

    print(f"Loaded priors: urls={len(known_urls)} titles={len(known_titles)} hashes={len(known_hashes)} dhashes={len(known_dhashes)}", flush=True)

    manifest_rows: list[dict[str, str]] = []
    audit_rows: list[dict[str, str]] = []
    review_rows: list[dict[str, str]] = []
    summary_stats: dict[str, dict] = {}

    for cfg in V5_TARGETS:
        cat = cfg["food_label"]
        cap = cfg["cap"]
        cat_dir = SUPP_V5_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        ckpt_p = SUPP_V5_CKPT_DIR / f"{cat}.json"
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
                print(f"[{cat}] Checkpoint invalid ({exc}); re-collecting cleanly", flush=True)

        print(f"[{cat}] Starting collection (cap={cap})...", flush=True)
        cat_rows: list[dict[str, str]] = []
        cat_review_rows: list[dict[str, str]] = []
        cat_audit_rows: list[dict[str, str]] = []
        skip_counts: Counter = Counter()
        evaluated = 0

        candidates: list[dict] = []
        seen_batch: set[str] = set()

        # 1. Wikimedia Commons categories + search + Wikipedia pages
        wp_titles: list[str] = []
        for cc in cfg["commons_categories"]:
            wp_titles.extend(list_cat_polite(cc, limit=90))
        for lang, page in cfg["wiki_pages"]:
            wp_titles.extend(query_wiki_polite(lang, page))
        for q in cfg["commons_searches"]:
            wp_titles.extend(search_commons_polite(q, limit=40))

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

        print(f"[{cat}] Commons candidate titles: {len(unique_cm)} unseen ({skipped_known_cm} already known)", flush=True)
        if unique_cm:
            for m in fetch_commons_meta_polite(unique_cm, cat_label=cat):
                key = str(m.get("source_url") or m.get("title") or "")
                if key and key not in seen_batch:
                    seen_batch.add(key)
                    m["api_source"] = "Wikimedia Commons / Wikipedia"
                    candidates.append(m)

        # 2. Openverse commercial-use licensed candidates (Flickr, Wordpress, Wikimedia unseen, etc.)
        for term in cfg["openverse_terms"]:
            for it in query_openverse_v5(term, max_pages=cfg["openverse_pages"]):
                key = str(it.get("source_url") or it.get("image_url") or "")
                if key and key not in seen_batch:
                    seen_batch.add(key)
                    candidates.append(it)
        print(f"[{cat}] Total unique metadata records to evaluate: {len(candidates)}", flush=True)

        for cand in candidates:
            if len(cat_rows) >= cap:
                break
            evaluated += 1
            if evaluated % 25 == 0:
                print(f"[{cat}] progress eval={evaluated}/{len(candidates)} kept={len(cat_rows)}/{cap}", flush=True)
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
                fname = f"{cat}_v5_{len(cat_rows) + 1:04d}{ext}"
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
                            elif aspect > MAX_ASPECT_V5:
                                tmp_path.unlink(missing_ok=True)
                                reason = "extreme_aspect_ratio"
                            elif blur < MIN_BLUR_V5:
                                tmp_path.unlink(missing_ok=True)
                                reason = "excessive_blur"
                            else:
                                sh = sha256_file(tmp_path)
                                if sh in known_hashes:
                                    tmp_path.unlink(missing_ok=True)
                                    reason = "exact_duplicate_sha256"
                                elif any(hamming_distance(dh, kd) <= 10 for kd in known_dhashes):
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
                                    row = {
                                        "candidate_id": f"{cat}_v5_{len(cat_rows) + 1:04d}",
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path_from_supp_v5": f"{cat}/{fname}",
                                        "local_image_path": str(tmp_path),
                                        "source_dataset": api_src,
                                        "original_commons_filename": title,
                                        "original_source_url": src_url,
                                        "creator_or_attribution": creator,
                                        "license": lic,
                                        "license_url": lic_url,
                                        "commercial_use_permitted": "YES",
                                        "attribution_requirement": attr_req,
                                        "image_width": str(w),
                                        "image_height": str(h),
                                        "sha256": sh,
                                        "dhash": f"{dh:016x}",
                                        "blur_score": str(blur),
                                        "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT10",
                                        "collected_at": now_iso(),
                                    }
                                    cat_rows.append(row)
                                    manifest_rows.append(row)
                                    rev_item = {
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path_from_supp_v5": f"{cat}/{fname}",
                                        "local_image_path": str(tmp_path),
                                        "source_dataset": api_src,
                                        "original_commons_filename": title,
                                        "original_source_url": src_url,
                                        "creator_or_attribution": creator,
                                        "license": lic,
                                        "license_url": lic_url,
                                        "commercial_use_permitted": "YES",
                                        "attribution_requirement": attr_req,
                                        "image_width": str(w),
                                        "image_height": str(h),
                                        "blur_score": str(blur),
                                        "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT10",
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
                "commercial_use_permitted": "YES" if status == "SELECTED_PENDING" else ("NO/UNCLEAR" if "license" in reason else "UNVERIFIED_REJECTED"),
                "audit_status": status,
                "reason": reason,
            }
            cat_audit_rows.append(aud_item)
            audit_rows.append(aud_item)

        build_v5_contact_sheets(cat, cat_rows, SUPP_V5_SHEETS_DIR)
        summary_stats[cat] = {"evaluated": evaluated, "collected": len(cat_rows), "skips": dict(skip_counts)}
        ckpt_p.write_text(json.dumps({
            "food_label": cat,
            "summary": summary_stats[cat],
            "manifest_rows": cat_rows,
            "review_rows": cat_review_rows,
            "audit_rows": cat_audit_rows,
        }, indent=2), encoding="utf-8")
        print(f"[{cat}] DONE evaluated={evaluated} collected_v5={len(cat_rows)} skips={dict(skip_counts)}", flush=True)

    man_cols = [
        "candidate_id", "food_label", "filename", "relative_path_from_supp_v5", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permitted", "attribution_requirement",
        "image_width", "image_height", "sha256", "dhash", "blur_score", "duplicate_check_status", "collected_at",
    ]
    rev_cols = [
        "food_label", "filename", "relative_path_from_supp_v5", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permitted", "attribution_requirement",
        "image_width", "image_height", "blur_score", "duplicate_check_status",
        "human_final_decision", "human_reason", "reviewer_status",
    ]
    aud_cols = ["food_label", "api_source", "title", "original_source_url", "license", "license_url", "creator_or_attribution", "commercial_use_permitted", "audit_status", "reason"]

    write_csv_rows(OUT_V5_MANIFEST_CSV, man_cols, manifest_rows)
    write_csv_rows(OUT_V5_REVIEW_CSV, rev_cols, review_rows)
    write_csv_rows(OUT_V5_AUDIT_CSV, aud_cols, audit_rows)

    all_meta = json.dumps(review_rows)
    dash_rows_html = []
    for cfg in V5_TARGETS:
        cat = cfg["food_label"]
        c_rows = [r for r in review_rows if r["food_label"] == cat]
        cards = []
        for idx, r in enumerate(c_rows, start=1):
            img_rel = f"../{r['relative_path_from_supp_v5']}"
            cards.append(
                f'<article class="card state-pending" data-fn="{html.escape(r["filename"])}">'
                f'<div class="img-box"><a href="{html.escape(img_rel)}" target="_blank"><img src="{html.escape(img_rel)}" loading="lazy" /></a></div>'
                f'<div class="body">'
                f'<div class="head"><strong>#{idx:02d} {html.escape(r["filename"])}</strong><span class="pill">PENDING</span></div>'
                f'<div><strong>Source:</strong> {html.escape(r["source_dataset"])} | <strong>Dims:</strong> {r["image_width"]}x{r["image_height"]} | <strong>Blur:</strong> {r["blur_score"]}</div>'
                f'<div><strong>Creator:</strong> {html.escape(r["creator_or_attribution"])} | <strong>License:</strong> {html.escape(r["license"])} (<a href="{html.escape(r["license_url"])}" target="_blank">URL</a>) | <strong>Comm Use:</strong> {r["commercial_use_permitted"]}</div>'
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
        empty_note = ""
        if not cards:
            empty_note = (
                '<div style="background:#fffbeb;border:1px solid #fcd34d;padding:18px;border-radius:10px;grid-column:1/-1;color:#78350f;">'
                f'<strong>No additional non-duplicate open-license candidates found for {html.escape(cat)}.</strong> All audited hits across Openverse and Wikimedia Commons were already collected in earlier stages or failed license/quality filters.'
                '</div>'
            )
        page_html = (
            SUPP_V5_PAGE_TEMPLATE
            .replace("__CAT__", html.escape(cat))
            .replace("__COUNT__", str(len(c_rows)))
            .replace("__COMB_KEEP__", str(cfg["confirmed_keep"]))
            .replace("__SHEET_REL__", f"contact_sheets/{cat}_candidates_v5_sheet_v1.jpg")
            .replace("__CARDS__", "\n".join(cards) if cards else empty_note)
            .replace("__CAT_JSON__", json.dumps(cat))
            .replace("__ROWS_JSON__", json.dumps(c_rows))
            .replace("__ALL_META_JSON__", all_meta)
        )
        (SUPP_V5_VISUAL_DIR / f"{cat}_v5_review_v1.html").write_text(page_html, encoding="utf-8")
        dash_rows_html.append(
            f"<tr><td><strong>{html.escape(cat)}</strong></td><td>{cfg['confirmed_keep']}</td><td>{cfg['pending_prior']}</td>"
            f"<td>{len(c_rows)}</td><td>{len(c_rows)} pending</td>"
            f"<td><a href=\"{cat}_v5_review_v1.html\">Open Visual Review</a></td>"
            f"<td><a href=\"../contact_sheets/{cat}_candidates_v5_sheet_v1.jpg\" target=\"_blank\">Contact Sheet</a></td></tr>"
        )

    dash_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.23 Supplemental v5 Review Dashboard</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }}
  header {{ background: #0f5257; color: #fff; padding: 18px 24px; }}
  .wrap {{ max-width: 1250px; margin: 20px auto; padding: 0 16px 40px 16px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d5e0d8; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }}
  th {{ background: #e6f4f4; color: #0f5257; }}
  a {{ color: #0f766e; font-weight: 700; }}
</style></head><body>
<header><h1>Stage 2.23 Supplemental v5 Expanded Open-License Review Dashboard ({len(review_rows)} New Pending Candidates)</h1>
<div>Commercial-use CC0/PDM/CC-BY/CC-BY-SA verified &amp; deduped against all prior stages | All remain PENDING</div></header>
<div class="wrap">
<p><a href="../../human_review_hub_v3/00_master_review_workspace_v3.html">&larr; Back to Master Hub v3</a> | Review CSV: <a href="../human_review_supplemental_v5_v1.csv">human_review_supplemental_v5_v1.csv</a> | Source/License Audit: <a href="../supplemental_v5_source_license_audit_v1.csv">supplemental_v5_source_license_audit_v1.csv</a></p>
<table><thead><tr><th>Category</th><th>Confirmed KEEP</th><th>Prior Pending (FLAG+v2+v3+v4)</th><th>Collected v5</th><th>Status</th><th>Visual Review</th><th>Contact Sheet</th></tr></thead>
<tbody>{''.join(dash_rows_html)}</tbody></table>
</div></body></html>"""
    (SUPP_V5_VISUAL_DIR / "00_supplemental_v5_dashboard_v1.html").write_text(dash_html, encoding="utf-8")

    src_c = Counter(r["source_dataset"] for r in manifest_rows)
    lic_c = Counter(r["license"] for r in manifest_rows)
    cat_c = Counter(r["food_label"] for r in manifest_rows)
    rep_lines = [
        "=" * 92,
        "NutriScan Phase 3 - Stage 2.23: Comprehensive Shortage Fill Collection Report (v5)",
        "=" * 92,
        f"- Generated at                  : {now_iso()}",
        f"- Total new candidates (PENDING): {len(manifest_rows)}",
        f"- Total source items audited    : {len(audit_rows)}",
        f"- Source breakdown              : {dict(src_c)}",
        f"- License breakdown             : {dict(lic_c)}",
        "- Commercial use permitted      : 100% YES",
        "",
        "Category      | Confirmed | Prior Pend | Evaluated | Collected v5 | Skip Reasons",
        "--------------+-----------+------------+-----------+--------------+-------------",
    ]
    for cfg in V5_TARGETS:
        c = cfg["food_label"]
        st = summary_stats[c]
        rep_lines.append(f"{c:13s} | {cfg['confirmed_keep']:9d} | {cfg['pending_prior']:10d} | {st['evaluated']:9d} | {st['collected']:12d} | {st['skips']}")
    OUT_V5_REPORT_TXT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    assert before_imm == after_imm, "Protected snapshot changed!"
    print(f"STAGE2_23_COLLECTION_OK total_v5={len(manifest_rows)} by_cat={dict(cat_c)}")


if __name__ == "__main__":
    main()
