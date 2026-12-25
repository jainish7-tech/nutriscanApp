from __future__ import annotations

import json
import os
import re
import signal
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

from audit_and_split_food_images_v1 import compute_blur_score, compute_dhash, hamming_distance
from collect_indian_food_images_v1 import (
    ALLOWED_LICENSE_RE,
    COMMONS_API,
    DISALLOWED_LICENSE_RE,
    NON_PHOTO_TITLE_RE,
    safe_extension,
    strip_html,
)
from collect_stage2_11_supplemental import (
    MIN_HEIGHT,
    OUT_SUPP_MANIFEST_CSV,
    normalize_commons_file_key,
    resolve_license_url,
)
from collect_stage2_15_supplemental_v2 import (
    ALLOWED_OPENVERSE_LICENSES,
    OPENVERSE_API,
    OUT_V2_MANIFEST_CSV,
    STRICT_REJECT_DESC_RE,
)
from collect_stage2_17_supplemental_v3 import OUT_V3_MANIFEST_CSV
from collect_stage2_21_supplemental_v4 import (
    EXTRA_ANTI_CONTAMINATION_RE,
    OUT_V4_MANIFEST_CSV,
    attribution_note,
)
from collect_stage2_23_supplemental_v5 import OUT_V5_MANIFEST_CSV
from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR
from collect_stage2_27_acquisition import OUT_S227_MANIFEST_CSV, S227_CKPT_DIR, S227_DIR
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_34_targeted_collection"
CKPT_DIR = OUT_DIR / "_checkpoints"
SHEETS_DIR = OUT_DIR / "contact_sheets"

OUT_MANIFEST_CSV = OUT_DIR / "stage2_34_collection_manifest.csv"
OUT_LICENSE_AUDIT_CSV = OUT_DIR / "stage2_34_source_license_audit.csv"
OUT_QUALITY_CSV = OUT_DIR / "stage2_34_quality_report.csv"
OUT_DUPLICATE_CSV = OUT_DIR / "stage2_34_duplicate_report.csv"
OUT_REGISTRY_CSV = OUT_DIR / "stage2_34_source_registry.csv"
OUT_DISCOVERY_MD = OUT_DIR / "stage2_34_dataset_discovery_report.md"
OUT_SUMMARY_MD = OUT_DIR / "stage2_34_collection_summary.md"
OUT_REVIEW_CSV = OUT_DIR / "stage2_34_human_review_queue.csv"

S29_INTEGRITY_CSV = DATASET_DIR / "stage2_29_training_readiness" / "stage2_29_image_integrity_report.csv"
API_V1_MANIFEST_CSV = DATASET_DIR / "supplemental_dataset_api_v1" / "candidate_image_manifest_v1.csv"

USER_AGENT = "NutriScan-Stage2_34-Collector/1.0 (https://github.com/nutriscan; nutrition-research)"
HTTP_TIMEOUT_S = 10.0
DOWNLOAD_TIMEOUT_S = 12.0
MAX_RETRIES = 1  # bounded retries; NEVER exponentially retry 429
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MIN_IMAGE_BYTES = 10_000
MIN_RESOLUTION = 224
MIN_BLUR_SCORE = 45.0
MAX_ASPECT_RATIO = 3.0
NEAR_DUP_BITS = 8
SHEET_BATCH_SIZE = 12

AI_OR_SYNTHETIC_RE = re.compile(
    r"\b(?:midjourney|dall-?e|stable\s*diffusion|ai[\s_-]*generated|generated\s+by\s+ai|synthetic\s+image|bing\s+image\s+creator|firefly)\b",
    re.I,
)
SOCIAL_OR_UNVERIFIED_HOST_RE = re.compile(
    r"(?:pinterest\.|pinimg\.com|instagram\.com|facebook\.com|fbcdn\.net|shutterstock\.|gettyimages\.|istockphoto\.|dreamstime\.|123rf\.|alamy\.|vecteezy\.)",
    re.I,
)

# Section 1 targets & Section 4 exact dish-specific search keyword database
TARGET_CONFIGS = [
    {
        "food_label": "dabeli",
        "eligible_keep_2_29": 15,
        "candidate_target": 50,
        "keywords": ["Kutchi dabeli", "Kutch dabeli", "masala dabeli", "dabeli pav", "Gujarati dabeli", "dabeli"],
        "commons_categories": ["Category:Dabeli", "Category:Kutchi dabeli"],
        "include_re": re.compile(r"(?:dabeli|daabeli|dabheli|kutchi\s*dabeli|kacchi\s*dabeli|દાબેલી|दाबेली)", re.I),
        "exclude_re": re.compile(r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|khallit|al-dabe|khallet|fleurs|arbres|pav\s+bhaji|vada\s+pav|wada\s+pav|doubles|caravelle|alitalia|jazz)\b", re.I),
    },
    {
        "food_label": "kathi_roll",
        "eligible_keep_2_29": 33,
        "candidate_target": 25,
        "keywords": ["Kolkata kathi roll", "paneer kathi roll", "egg kathi roll", "chicken kathi roll", "Indian wrap", "kathi roll", "kati roll"],
        "commons_categories": ["Category:Kati roll", "Category:Kathi roll"],
        "include_re": re.compile(r"(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kaati\s*roll|frankie\s*roll|kolkata.*roll|egg\s*roll.*kolkata|chicken\s*roll.*kolkata|paneer.*roll|indian\s+wrap|paratha\s+roll|কাঠি|काठी)", re.I),
        "exclude_re": re.compile(r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|film\s+roll|cotton\s+roll|pork\s+roll|burrito|shawarma|gyro|souvlaki|lettuce\s+wrap|tortilla\s+wrap|mexican|falafel\s+wrap|caesar\s+wrap|city\s+bus|trishaw|rickshaw|tanks|metro\s+line)\b", re.I),
    },
    {
        "food_label": "kofta",
        "eligible_keep_2_29": 40,
        "candidate_target": 20,
        "keywords": ["malai kofta", "lauki kofta", "vegetable kofta curry", "paneer kofta", "Indian kofta"],
        "commons_categories": ["Category:Malai kofta", "Category:Kofta of India"],
        "include_re": re.compile(r"(?:malai\s*kofta|lauki\s*kofta|paneer\s*kofta|nargisi\s*kofta|shahi\s*kofta|gobhi\s*kofta|gobi\s*kofta|veg(?:etable)?\s*kofta|aloo\s*kofta|palak\s*kofta|indian\s*kofta|kofta\s*curry|कोफ्ता|কোফতা)", re.I),
        "exclude_re": re.compile(r"\b(?:turkish|izmir|inegol|cig\s*kofte|köfte|kebab\s+kofta|swedish\s+meatball|lebanese|kufta\s+pita|hummus)\b", re.I),
    },
    {
        "food_label": "vada_pav",
        "eligible_keep_2_29": 42,
        "candidate_target": 20,
        "keywords": ["Mumbai vada pav", "batata vada pav", "potato vada pav", "Indian vada pav", "vada pav", "wada pav"],
        "commons_categories": ["Category:Vada pav", "Category:Wada pav"],
        "include_re": re.compile(r"(?:vada\s*pav|wada\s*pav|vadapav|wadapav|vada\s*paav|batata\s*vada\s*pav|वडा\s*पाव)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|misal\s*pav|pav\s*bhaji|medu\s*vada\s*only|idli\s*vada|sambar\s*vada|dahi\s*vada)\b", re.I),
    },
    {
        "food_label": "dal",
        "eligible_keep_2_29": 49,
        "candidate_target": 15,
        "keywords": ["dal tadka", "dal fry", "Gujarati dal", "dal makhani", "Indian lentil curry"],
        "commons_categories": ["Category:Dal", "Category:Dal makhani", "Category:Dal tadka"],
        "include_re": re.compile(r"(?:dal\s*tadka|dal\s*fry|dal\s*makhani|gujarati\s*dal|toor\s*dal|moong\s*dal|masoor\s*dal|chana\s*dal|urad\s*dal|lentil\s*curry|tarka\s*dal|दाल|ডাল)", re.I),
        "exclude_re": re.compile(r"\b(?:packet|raw\s+lentils|dried\s+lentils|dry\s+dal|uncooked|dal\s+bhat\s+thali|full\s+thali|portrait|person|temple|signboard)\b", re.I),
    },
]


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def extract_flickr_ids(text: str) -> set[str]:
    ids: set[str] = set()
    for m in re.finditer(r"flickr\.com/photos/[^/]+/(\d+)", text or "", re.I):
        ids.add(m.group(1))
    for m in re.finditer(r"live\.staticflickr\.com/\d+/(\d+)_", text or "", re.I):
        ids.add(m.group(1))
    return ids


def slug_title(text: str) -> str:
    t = re.sub(r"\.[a-z0-9]{2,5}$", "", (text or "").strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def build_source_registry_rows(today: str) -> list[dict[str, str]]:
    flickr_key_present = any("FLICKR" in k.upper() for k in os.environ)
    return [
        {
            "source_name": "Openverse",
            "repository_url": "https://openverse.org/",
            "api_endpoint": OPENVERSE_API,
            "authentication_requirement": "Optional OAuth2 (anonymous allowed with rate limit)",
            "search_method": "REST GET keyword query with license filter & pagination (page_size=20)",
            "supported_license_filters": "cc0, pdm, by, by-sa",
            "rate_limits": "Strict anonymous burst limit (~60-100 req/day/hour); ~0.35s spacing, abort on 429",
            "available_metadata": "title, url, foreign_landing_url, creator, license, license_version, license_url, width, height, source, tags",
            "project_suitability": "SUITABLE",
            "restrictions_and_verification_notes": "Individual item license & creator verified per record; share-alike requires matching CC BY-SA attribution.",
            "last_checked_date": today,
        },
        {
            "source_name": "Wikimedia Commons",
            "repository_url": "https://commons.wikimedia.org/",
            "api_endpoint": COMMONS_API,
            "authentication_requirement": "None (descriptive User-Agent required)",
            "search_method": "MediaWiki Action API (list=search filetype:bitmap + list=categorymembers + prop=imageinfo extmetadata)",
            "supported_license_filters": "Free-culture repository (CC0, PD, CC BY, CC BY-SA; NC/ND excluded)",
            "rate_limits": "Polite 0.8s spacing; zero exponential retry on HTTP 429",
            "available_metadata": "title, page/descriptionurl, original url, size, mime, Artist, LicenseShortName, LicenseUrl, ObjectName",
            "project_suitability": "SUITABLE",
            "restrictions_and_verification_notes": "Per-file extmetadata verified individually; reject non-photo titles, thalis, and missing creators.",
            "last_checked_date": today,
        },
        {
            "source_name": "Flickr API",
            "repository_url": "https://www.flickr.com/",
            "api_endpoint": "https://www.flickr.com/services/rest/?method=flickr.photos.search",
            "authentication_requirement": "API key required (optional in NutriScan)",
            "search_method": "flickr.photos.search + CC license IDs (4,5,6,9,10)",
            "supported_license_filters": "CC0 (9), PDM (10), CC BY (4), CC BY-SA (5)",
            "rate_limits": "3600 queries/hour with API key",
            "available_metadata": "owner_name, url_o, license, title, dimensions, photo page URL",
            "project_suitability": "AVAILABLE_IF_KEY_CONFIGURED" if flickr_key_present else "SKIPPED_OPTIONAL_NO_API_KEY",
            "restrictions_and_verification_notes": f"FLICKR_API_KEY configured={flickr_key_present}; Flickr CC photos remain searchable indirectly via Openverse.",
            "last_checked_date": today,
        },
        {
            "source_name": "Massive Indian Foods Dataset (LALIT324rt / Kaggle anshulmehtakaggl)",
            "repository_url": "https://huggingface.co/datasets/LALIT324rt/indian-foods-dataset",
            "api_endpoint": "https://datasets-server.huggingface.co/",
            "authentication_requirement": "None",
            "search_method": "HF Datasets / Kaggle archive (4,770 images, 15 classes)",
            "supported_license_filters": "Dataset card claims cc0-1.0; unverified underlying web images",
            "rate_limits": "N/A",
            "available_metadata": "300x300 RGB image + class_label ONLY (0 source URLs, 0 creators, 0 licenses)",
            "project_suitability": "EXCLUDED",
            "restrictions_and_verification_notes": "Upstream README confirms Google Images scraping without individual image copyright clearance.",
            "last_checked_date": today,
        },
        {
            "source_name": "Enhanced Indian Food Classification (SohlHealth)",
            "repository_url": "https://huggingface.co/datasets/SohlHealth/enhanced-indian-food-classification",
            "api_endpoint": "https://datasets-server.huggingface.co/",
            "authentication_requirement": "None",
            "search_method": "HF Datasets Parquet (15,404 images, 43 classes)",
            "supported_license_filters": "Dataset card tags CC-BY-4.0; schema omits per-image provenance",
            "rate_limits": "N/A",
            "available_metadata": "image + label ONLY (0 source URLs, 0 photographer credits, 0 individual rights)",
            "project_suitability": "EXCLUDED",
            "restrictions_and_verification_notes": "Contains 0 dabeli/kofta/vada_pav; merges unverified Google-scraped Kaggle sets without per-image attribution.",
            "last_checked_date": today,
        },
        {
            "source_name": "Khana Dataset",
            "repository_url": "https://khana.omkarprabhu.in/",
            "api_endpoint": "N/A (research web mirror)",
            "authentication_requirement": "None",
            "search_method": "131,000+ web image links across 80 dishes (arXiv 2509.06006)",
            "supported_license_filters": "Non-commercial research & educational ONLY",
            "rate_limits": "N/A",
            "available_metadata": "Dish URL lists",
            "project_suitability": "EXCLUDED",
            "restrictions_and_verification_notes": "Authors disclaim copyright ownership and restrict usage strictly to non-commercial research/education.",
            "last_checked_date": today,
        },
        {
            "source_name": "RASOI Dataset (FKG India / NCVPRIPG 2025)",
            "repository_url": "https://fkg-india.github.io/library/datasets/",
            "api_endpoint": "Kaggle / static download",
            "authentication_requirement": "Kaggle auth",
            "search_method": "Indian Thali segmentation & standalone recipe dataset",
            "supported_license_filters": "CC BY-NC-SA 4.0",
            "rate_limits": "N/A",
            "available_metadata": "Thali / dish images & annotations",
            "project_suitability": "EXCLUDED",
            "restrictions_and_verification_notes": "CC BY-NC-SA 4.0 NonCommercial license prohibits commercial NutriScan use.",
            "last_checked_date": today,
        },
    ]


def write_dataset_discovery_report(today: str) -> None:
    lines = [
        "# NutriScan Stage 2.34 — Dataset Discovery & Provenance Audit Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        "- **Rule Applied:** Dataset-level license declarations do **not** establish commercial-use permission for scraped or unattributed underlying images. Only individually verifiable `CC0`, `CC BY`, and `CC BY-SA` images are permitted.",
        "",
        "## Evaluated Repositories & Datasets",
        "",
        "| Source | Total / Classes | Five Target Class Counts | Declared License | Provenance & Individual Rights Evidence | Import Decision | Rationale |",
        "|---|---|---|---|---|---|---|",
        "| **Openverse** (`api.openverse.org/v1/images/`) | Live search index | Dynamic per query | Filtered `CC0`, `PDM`, `CC BY`, `CC BY-SA` | Per-item `url`, `foreign_landing_url`, `creator`, `license`, `license_url`, dimensions | **SUITABLE** | Supports API license filters and individual attribution metadata |",
        "| **Wikimedia Commons** (`commons.wikimedia.org/w/api.php`) | Live media repo | Dynamic per query/cat | `CC0`, `PD`, `CC BY`, `CC BY-SA` (no NC/ND) | Per-file `extmetadata` (`Artist`, `LicenseShortName`, `LicenseUrl`, `descriptionurl`) | **SUITABLE** | Verifiable original upload page and license per image |",
        "| **Flickr API** (`flickr.photos.search`) | Optional API | N/A | CC license IDs | No `FLICKR_API_KEY` configured in project/env | **EXCLUDED (OPTIONAL)** | Skipped cleanly per instruction (Flickr CC items still queried via Openverse) |",
        "| **Massive Indian Foods (`LALIT324rt/indian-foods-dataset`)** | 4,770 / 15 classes (`300x300`) | `dabeli=220`, `kathiroll=340`, `kofta=667`, `vadapav=536`, `dal=261` | Card: `cc0-1.0` | Upstream Kaggle `anshulmehtakaggl` README explicitly states scraping from **Google Images**; 0 per-image URLs/credits | **EXCLUDED** | Google-scraped imagery with unverified copyright clearance |",
        "| **Enhanced Indian Food Classification (`SohlHealth/enhanced-indian-food-classification`)** | 15,404 / 43 classes | `dabeli=0`, `kofta=0`, `vada_pav=0`, `kaathi_rolls=293`, `dal_makhani=721` | Card: `CC-BY-4.0` | Schema (`image`, `label`) has **0 per-image creators, URLs, or licenses**; class spellings (`kaathi_rolls`, `paani_puri`, `pakode`) match Google-scraped Kaggle datasets | **EXCLUDED** | Missing individual image rights evidence + `0` samples for 3 of 5 failing classes |",
        "| **Khana Dataset** (`khana.omkarprabhu.in`) | 131,000+ / 80 dishes | Not imported | Non-commercial research/education only | Explicit disclaimer: site does not own image copyrights; non-commercial only | **EXCLUDED** | Commercial-use restriction violates NutriScan eligibility |",
        "| **RASOI Dataset** (`fkg-india.github.io/library/datasets/`) | Indian Thali & recipes | Not imported | `CC BY-NC-SA 4.0` | NonCommercial ShareAlike license (`NC`) | **EXCLUDED** | `CC BY-NC-SA 4.0` non-commercial restriction prohibits import |",
        "",
        "## Class List Observed in `SohlHealth/enhanced-indian-food-classification` (43 Classes)",
        "`aloo_gobi`, `aloo_masala`, `bhindi_masala`, `biryani`, `burger`, `butter_naan`, `chai`, `chapati`, `chicken_curry`, `chole`, `chole_bhature`, `coconut_chutney`, `dal_makhani`, `dhokla`, `dum_aloo`, `fish_curry`, `fried_rice`, `ghevar`, `green_chutney`, `gulab_jamun`, `idli`, `jalebi`, `kaathi_rolls`, `kadai_paneer`, `kebab`, `kheer`, `kulfi`, `lassi`, `masala_dosa`, `modak`, `momos`, `mutton_curry`, `paani_puri`, `pakode`, `palak_paneer`, `pav_bhaji`, `pizza`, `poha`, `rajma_curry`, `ras_malai`, `samosa`, `shahi_paneer`, `white_rice`.",
    ]
    OUT_DISCOVERY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def http_get_json_bounded(
    url: str, source_name: str, food_label: str, error_log: list[dict[str, str]], sleep_s: float = 0.35
) -> tuple[dict | None, str]:
    time.sleep(sleep_s)
    for attempt in range(MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace")), "OK_200"
        except urllib.error.HTTPError as e:
            # Never exponentially retry 400/401/403/404/429
            error_log.append({
                "food_label": food_label, "source": source_name, "url": url[:220],
                "error": f"HTTP_{e.code}", "attempt": str(attempt),
            })
            return None, f"HTTP_{e.code}"
        except Exception as exc:
            if attempt < MAX_RETRIES:
                time.sleep(0.5)
                continue
            error_log.append({
                "food_label": food_label, "source": source_name, "url": url[:220],
                "error": type(exc).__name__, "attempt": str(attempt),
            })
            return None, type(exc).__name__
    return None, "FAILED"


def download_bounded(url: str, dest: Path) -> tuple[bool, str]:
    for attempt in range(MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT_S) as resp:
                data = resp.read(MAX_IMAGE_BYTES + 1)
            if len(data) < MIN_IMAGE_BYTES or len(data) > MAX_IMAGE_BYTES:
                return False, "file_size_out_of_range"
            dest.write_bytes(data)
            return True, "OK"
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404, 429) or attempt >= MAX_RETRIES:
                return False, f"http_{e.code}"
            time.sleep(0.6)
        except Exception as exc:
            if attempt >= MAX_RETRIES:
                return False, f"err_{type(exc).__name__}"
            time.sleep(0.5)
    return False, "download_failed"


def fetch_openverse_for_keywords(
    food_label: str, keywords: list[str], error_log: list[dict[str, str]], rate_state: dict[str, bool]
) -> list[dict]:
    if rate_state.get("openverse_429"):
        return []
    out: list[dict] = []
    for kw in keywords:
        if rate_state.get("openverse_429"):
            break
        for page in range(1, 4):
            qs = urllib.parse.urlencode({
                "q": kw,
                "license": "cc0,pdm,by,by-sa",
                "page_size": 20,
                "page": page,
            })
            data, st = http_get_json_bounded(f"{OPENVERSE_API}?{qs}", "Openverse", food_label, error_log, sleep_s=0.45)
            if st == "HTTP_429":
                rate_state["openverse_429"] = True
                print(f"[{food_label}] Openverse hit HTTP 429 on '{kw}' p{page}; halting further Openverse requests cleanly.", flush=True)
                break
            if not isinstance(data, dict):
                break
            results = data.get("results", [])
            if not results:
                break
            for item in results:
                lic_code = (item.get("license") or "").lower()
                src_name = (item.get("source") or "openverse").lower()
                ver = (item.get("license_version") or "").strip()
                if lic_code in ALLOWED_OPENVERSE_LICENSES:
                    lic_base, lic_base_url = ALLOWED_OPENVERSE_LICENSES[lic_code]
                    lic_full = f"{lic_base} {ver}".strip() if ver and lic_code in {"by", "by-sa"} else lic_base
                    lic_url = (item.get("license_url") or "").strip() or (
                        f"{lic_base_url}{ver}/" if ver and lic_code in {"by", "by-sa"} else lic_base_url
                    )
                else:
                    lic_full = lic_code
                    lic_url = (item.get("license_url") or "").strip()
                tags = " ".join(str(t.get("name", "")) for t in item.get("tags", []) if isinstance(t, dict))
                title_val = str(item.get("title") or f"openverse_{item.get('id', '')}")
                img_u = str(item.get("url") or "")
                if src_name == "wikimedia" and "upload.wikimedia.org" in img_u:
                    bn = urllib.parse.unquote(urllib.parse.urlparse(img_u).path.rsplit("/", 1)[-1])
                    if bn and not title_val.startswith("File:"):
                        title_val = f"File:{bn}"
                out.append({
                    "api_source": f"Openverse ({src_name})",
                    "keyword_used": kw,
                    "title": title_val,
                    "image_url": img_u,
                    "source_url": str(item.get("foreign_landing_url") or ""),
                    "width": int(item.get("width") or 0),
                    "height": int(item.get("height") or 0),
                    "license": lic_full,
                    "license_url": lic_url,
                    "creator": str(item.get("creator") or "").strip(),
                    "description": tags,
                    "categories": str(item.get("title") or ""),
                })
            if page >= int(data.get("page_count") or page):
                break
    return out


def fetch_commons_for_keywords(
    food_label: str,
    keywords: list[str],
    categories: list[str],
    known_titles: set[str],
    error_log: list[dict[str, str]],
    rate_state: dict[str, bool],
) -> list[dict]:
    if rate_state.get("commons_429"):
        return []
    titles_with_kw: list[tuple[str, str]] = []

    for cat_title in categories:
        if rate_state.get("commons_429"):
            break
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "list": "categorymembers",
            "cmtitle": cat_title, "cmtype": "file", "cmlimit": 50,
        })
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", food_label, error_log, sleep_s=0.8)
        if st == "HTTP_429":
            rate_state["commons_429"] = True
            print(f"[{food_label}] Wikimedia Commons hit HTTP 429 on category '{cat_title}'; skipping further Commons queries.", flush=True)
            break
        if isinstance(d, dict):
            for m in d.get("query", {}).get("categorymembers", []):
                if m.get("title"):
                    titles_with_kw.append((m["title"], cat_title))

    for kw in keywords:
        if rate_state.get("commons_429"):
            break
        expr = f'"{kw}"' if " " in kw.strip() else kw
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "list": "search",
            "srsearch": f"filetype:bitmap {expr}", "srnamespace": 6, "srlimit": 50,
        })
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", food_label, error_log, sleep_s=0.8)
        if st == "HTTP_429":
            rate_state["commons_429"] = True
            print(f"[{food_label}] Wikimedia Commons hit HTTP 429 on '{kw}'; skipping further Commons queries.", flush=True)
            break
        if isinstance(d, dict):
            for h in d.get("query", {}).get("search", []):
                if h.get("title"):
                    titles_with_kw.append((h["title"], kw))

    unique_titles: list[tuple[str, str]] = []
    seen_nk: set[str] = set()
    for t, kw in titles_with_kw:
        nk = normalize_commons_file_key(t)
        if nk in seen_nk or nk in known_titles or NON_PHOTO_TITLE_RE.search(t):
            continue
        seen_nk.add(nk)
        unique_titles.append((t, kw))

    kw_by_title = {t: kw for t, kw in unique_titles}
    out: list[dict] = []
    for i in range(0, len(unique_titles), 20):
        if rate_state.get("commons_429"):
            break
        batch = [t for t, _ in unique_titles[i : i + 20]]
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": "|".join(batch),
            "prop": "imageinfo|categories", "iiprop": "url|size|mime|extmetadata", "cllimit": 30,
        })
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", food_label, error_log, sleep_s=0.8)
        if st == "HTTP_429":
            rate_state["commons_429"] = True
            break
        if not isinstance(d, dict):
            continue
        for page in d.get("query", {}).get("pages", {}).values():
            ii = (page.get("imageinfo") or [{}])[0]
            ext = ii.get("extmetadata") or {}
            title = str(page.get("title") or "")
            lic = strip_html((ext.get("LicenseShortName") or {}).get("value", ""))
            raw_lic_url = strip_html((ext.get("LicenseUrl") or {}).get("value", ""))
            lic_url = resolve_license_url(lic, raw_lic_url)
            artist = strip_html((ext.get("Artist") or {}).get("value", ""))
            desc = strip_html((ext.get("ImageDescription") or {}).get("value", ""))
            cats = " | ".join(c.get("title", "").replace("Category:", "") for c in page.get("categories", []))
            out.append({
                "api_source": "Wikimedia Commons",
                "keyword_used": kw_by_title.get(title, food_label),
                "title": title,
                "image_url": str(ii.get("url") or ""),
                "source_url": str(ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"),
                "width": int(ii.get("width") or 0),
                "height": int(ii.get("height") or 0),
                "license": lic,
                "license_url": lic_url,
                "creator": artist,
                "description": desc,
                "categories": cats,
            })
    return out


def render_s234_contact_sheet(food_label: str, batch_idx: int, total_batches: int, items: list[dict], out_path: Path) -> None:
    cols = 4
    tile_w = 430
    tile_h = 390
    margin = 20
    header_h = 68
    canvas_w = margin * 2 + cols * tile_w + (cols - 1) * 14
    actual_rows = max(1, (len(items) + cols - 1) // cols)
    canvas_h = header_h + margin + actual_rows * tile_h + (actual_rows - 1) * 14 + margin

    canvas = Image.new("RGB", (canvas_w, canvas_h), (245, 247, 250))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(22)
    f_sub = load_font(14)
    f_id = load_font(13)
    f_small = load_font(11)

    draw.rectangle([0, 0, canvas_w, header_h], fill=(24, 34, 48))
    draw.text(
        (margin, 12),
        f"NutriScan Stage 2.34 Targeted Collection Review  |  Class: {food_label}  |  Batch {batch_idx}/{total_batches} ({len(items)} images)",
        fill=(255, 255, 255),
        font=f_title,
    )
    draw.text(
        (margin, 42),
        "All candidates strictly PENDING human decision. Fill `human_decision` (KEEP / FLAG / REJECT) & `reviewer_notes` in stage2_34_human_review_queue.csv",
        fill=(185, 205, 225),
        font=f_sub,
    )

    for i, item in enumerate(items):
        r_idx = i // cols
        c_idx = i % cols
        x0 = margin + c_idx * (tile_w + 14)
        y0 = header_h + margin + r_idx * (tile_h + 14)
        x1 = x0 + tile_w
        y1 = y0 + tile_h
        draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255), outline=(148, 163, 184), width=2)
        draw.rectangle([x0, y0, x1, y0 + 28], fill=(37, 99, 235))
        slot_s = item["contact_sheet_slot"].split()[-1]
        draw.text((x0 + 8, y0 + 6), f"{slot_s}  [PENDING]  ID: {item['image_id']}"[:50], fill=(255, 255, 255), font=f_id)

        tb_w, tb_h = tile_w - 16, 232
        tx0, ty0 = x0 + 8, y0 + 34
        draw.rectangle([tx0, ty0, tx0 + tb_w, ty0 + tb_h], fill=(235, 238, 242))
        with Image.open(item["local_image_path"]) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((tb_w, tb_h), Image.Resampling.LANCZOS)
            canvas.paste(rgb, (tx0 + (tb_w - rgb.width) // 2, ty0 + (tb_h - rgb.height) // 2))

        ly = ty0 + tb_h + 8
        draw.text((x0 + 8, ly), f"File: {item['filename']}  |  Kw: {item['keyword_used']}"[:56], fill=(20, 25, 30), font=f_id)
        ly += 19
        draw.text((x0 + 8, ly), f"Dim: {item['image_dimensions']} | Blur: {item['blur_score']} | Lic: {item['license']}"[:60], fill=(55, 65, 81), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Creator: {item['creator_or_attribution']}"[:60], fill=(75, 85, 99), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Src: {item['original_page_url']}"[:60], fill=(75, 85, 99), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Status: {item['license_verification_result']} | {item['quality_result']}"[:60], fill=(22, 128, 61), font=f_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def main() -> None:
    socket.setdefaulttimeout(HTTP_TIMEOUT_S)
    before_imm = collect_immutable_snapshot()
    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        if sha256_file(Path(p_str)).lower() != exp_h.lower():
            raise RuntimeError(f"Protected hash mismatch on {p_str}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    stop_requested = False

    def _on_stop(signum, _frame):
        nonlocal stop_requested
        stop_requested = True
        print(f"\n[SIGNAL {signum}] Saving checkpoint gracefully...", flush=True)

    signal.signal(signal.SIGINT, _on_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _on_stop)

    today = now_iso()[:10]
    registry_rows = build_source_registry_rows(today)
    write_csv_rows(OUT_REGISTRY_CSV, list(registry_rows[0].keys()), registry_rows)
    write_dataset_discovery_report(today)

    # Fast existing deduplication index across ALL prior datasets & stages
    known_urls: set[str] = set()
    known_titles: set[str] = set()
    known_flickr_ids: set[str] = set()
    known_creator_titles: set[tuple[str, str]] = set()
    known_hashes: dict[str, str] = {}
    known_dhashes: list[tuple[int, str]] = []

    def register_meta(r: dict[str, str], ref: str) -> None:
        cr = (r.get("creator_or_attribution") or "").strip().lower()
        for col in ("original_source_url", "source_url", "image_url", "image_download_url", "original_image_page_url"):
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
        for col in ("original_commons_filename", "original_title", "filename"):
            t = (r.get(col) or "").strip()
            if t and col != "filename":
                known_titles.add(normalize_commons_file_key(t if t.startswith("File:") else f"File:{t}"))
                known_flickr_ids.update(extract_flickr_ids(t))
                st = slug_title(t)
                if cr and st:
                    known_creator_titles.add((cr, st))
        if r.get("sha256"):
            known_hashes.setdefault(r["sha256"].strip(), ref)
        if r.get("dhash"):
            try:
                known_dhashes.append((int(r["dhash"].strip(), 16), ref))
            except Exception:
                pass

    for p in [
        MANIFEST_V1_CSV,
        DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
        DATASET_DIR / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
        OUT_SUPP_MANIFEST_CSV,
        OUT_V2_MANIFEST_CSV,
        OUT_V3_MANIFEST_CSV,
        OUT_V4_MANIFEST_CSV,
        OUT_V5_MANIFEST_CSV,
        OUT_S226_MANIFEST_CSV,
        OUT_S227_MANIFEST_CSV,
        S29_INTEGRITY_CSV,
        API_V1_MANIFEST_CSV,
    ]:
        if p.exists():
            for r in read_csv_rows(p):
                register_meta(r, f"{p.name}:{r.get('filename', '')}")

    for ck in sorted(S227_CKPT_DIR.glob("*.json")):
        ckd = json.loads(ck.read_text(encoding="utf-8"))
        for r in ckd.get("manifest_rows", []):
            register_meta(r, f"s227:{r.get('filename', '')}")

    if (S226_DIR / "pakora").is_dir():
        for ep in (S226_DIR / "pakora").iterdir():
            if ep.is_file():
                known_hashes.setdefault(sha256_file(ep), str(ep))
                try:
                    with Image.open(ep) as im:
                        known_dhashes.append((compute_dhash(ImageOps.exif_transpose(im).convert("RGB")), str(ep)))
                except Exception:
                    pass

    print(
        f"Stage 2.34 dedup index loaded: urls={len(known_urls)} titles={len(known_titles)} sha256={len(known_hashes)} dhashes={len(known_dhashes)}",
        flush=True,
    )

    rate_state = {"openverse_429": False, "commons_429": False}
    manifest_rows: list[dict[str, str]] = []
    license_rows: list[dict[str, str]] = []
    quality_rows: list[dict[str, str]] = []
    duplicate_rows: list[dict[str, str]] = []
    api_errors: list[dict[str, str]] = []
    review_rows: list[dict[str, str]] = []
    class_reports: dict[str, dict] = {}

    for cfg in TARGET_CONFIGS:
        cat = cfg["food_label"]
        cap = cfg["candidate_target"]
        cat_dir = OUT_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        ckpt_p = CKPT_DIR / f"{cat}.json"
        partial_p = CKPT_DIR / f"{cat}_partial.json"

        if ckpt_p.exists():
            try:
                ck = json.loads(ckpt_p.read_text(encoding="utf-8"))
                if ck.get("status") == "COMPLETED":
                    cm_rows = ck.get("manifest_rows", [])
                    if all(Path(r["local_image_path"]).is_file() for r in cm_rows):
                        for r in cm_rows:
                            known_hashes.setdefault(r["sha256"], str(r["local_image_path"]))
                            known_dhashes.append((int(r["dhash"], 16), str(r["local_image_path"])))
                            known_urls.add(r["original_source_url"])
                            known_urls.add(r["original_page_url"])
                        manifest_rows.extend(cm_rows)
                        license_rows.extend(ck.get("license_rows", []))
                        quality_rows.extend(ck.get("quality_rows", []))
                        duplicate_rows.extend(ck.get("duplicate_rows", []))
                        api_errors.extend(ck.get("api_errors", []))
                        class_reports[cat] = ck.get("class_stats", {})
                        print(f"[{cat}] RESUMED completed checkpoint ({len(cm_rows)} collected)", flush=True)
                        continue
            except Exception as exc:
                print(f"[{cat}] Checkpoint error ({exc}); rebuilding.", flush=True)

        if stop_requested:
            break

        print(f"[{cat}] Searching Openverse + Wikimedia Commons (target={cap})...", flush=True)
        cat_errors: list[dict[str, str]] = []
        candidates: list[dict] = []
        seen_batch: set[str] = set()

        def add_cand(c: dict) -> None:
            k = str(c.get("image_url") or c.get("source_url") or c.get("title") or "")
            if k and k not in seen_batch:
                seen_batch.add(k)
                candidates.append(c)

        ov_cands = fetch_openverse_for_keywords(cat, cfg["keywords"], cat_errors, rate_state)
        for it in ov_cands:
            add_cand(it)
        print(f"[{cat}] Openverse candidates={len(ov_cands)} (unique so far={len(candidates)})", flush=True)

        cm_cands = fetch_commons_for_keywords(
            cat, cfg["keywords"], cfg["commons_categories"], known_titles, cat_errors, rate_state
        )
        for it in cm_cands:
            add_cand(it)
        print(f"[{cat}] Commons candidates={len(cm_cands)} (total unique discovered={len(candidates)})", flush=True)

        cat_man: list[dict[str, str]] = []
        cat_lic: list[dict[str, str]] = []
        cat_qual: list[dict[str, str]] = []
        cat_dup: list[dict[str, str]] = []
        done_keys: set[str] = set()
        if partial_p.exists():
            try:
                pk = json.loads(partial_p.read_text(encoding="utf-8"))
                cat_man = [r for r in pk.get("manifest_rows", []) if Path(r["local_image_path"]).is_file()]
                cat_lic = pk.get("license_rows", [])
                cat_qual = pk.get("quality_rows", [])
                cat_dup = pk.get("duplicate_rows", [])
                done_keys = {r.get("original_source_url") or r.get("title") or "" for r in cat_lic}
                print(f"[{cat}] Resumed partial ({len(cat_man)} collected, {len(cat_lic)} evaluated)", flush=True)
            except Exception:
                pass

        serial = len(cat_man)
        stats = Counter()
        stats["search_results_discovered"] = len(candidates)

        for cand in candidates:
            if stop_requested or len(cat_man) >= cap:
                break
            c_key = str(cand.get("image_url") or cand.get("source_url") or "")
            if c_key and c_key in done_keys:
                continue

            title = str(cand.get("title") or "")
            src_url = str(cand.get("image_url") or "").strip()
            page_url = str(cand.get("source_url") or "").strip()
            lic = str(cand.get("license") or "").strip()
            lic_url = str(cand.get("license_url") or "").strip()
            creator = str(cand.get("creator") or "").strip()
            desc = str(cand.get("description") or "")
            cat_str = str(cand.get("categories") or "")
            api_src = str(cand.get("api_source") or "")
            kw_used = str(cand.get("keyword_used") or "")
            text_blob = f"{title} {desc} {cat_str} {page_url}"

            cand_fids = extract_flickr_ids(page_url) | extract_flickr_ids(src_url) | extract_flickr_ids(title)
            cand_ct = (creator.lower(), slug_title(title))
            norm_title = normalize_commons_file_key(title if title.startswith("File:") else f"File:{title}")
            url_bn = ""
            if "upload.wikimedia.org" in src_url:
                bn = urllib.parse.unquote(urllib.parse.urlparse(src_url).path.rsplit("/", 1)[-1])
                if bn:
                    url_bn = normalize_commons_file_key(f"File:{bn}")

            lic_status = "REJECTED"
            lic_reason = ""
            if page_url in known_urls or src_url in known_urls:
                lic_status = "DUPLICATE_SKIPPED"
                lic_reason = "duplicate_url"
                stats["exact_duplicates"] += 1
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "original_page_url": page_url, "duplicate_type": "EXACT_URL",
                    "matched_existing_ref": page_url or src_url, "action_taken": "SKIPPED",
                })
            elif norm_title in known_titles or (url_bn and url_bn in known_titles):
                lic_status = "DUPLICATE_SKIPPED"
                lic_reason = "duplicate_commons_title"
                stats["exact_duplicates"] += 1
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "original_page_url": page_url, "duplicate_type": "EXACT_COMMONS_TITLE",
                    "matched_existing_ref": norm_title, "action_taken": "SKIPPED",
                })
            elif cand_fids & known_flickr_ids:
                lic_status = "DUPLICATE_SKIPPED"
                lic_reason = "duplicate_flickr_id"
                stats["exact_duplicates"] += 1
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "original_page_url": page_url, "duplicate_type": "FLICKR_ID",
                    "matched_existing_ref": ",".join(sorted(cand_fids & known_flickr_ids)), "action_taken": "SKIPPED",
                })
            elif creator and cand_ct in known_creator_titles:
                lic_status = "DUPLICATE_SKIPPED"
                lic_reason = "duplicate_creator_title"
                stats["exact_duplicates"] += 1
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "original_page_url": page_url, "duplicate_type": "CREATOR_TITLE",
                    "matched_existing_ref": f"{cand_ct[0]}:{cand_ct[1]}", "action_taken": "SKIPPED",
                })
            elif SOCIAL_OR_UNVERIFIED_HOST_RE.search(src_url) or SOCIAL_OR_UNVERIFIED_HOST_RE.search(page_url):
                lic_status = "EXCLUDED_SOCIAL_OR_UNVERIFIED_HOST"
                lic_reason = "unverified_social_or_stock_host"
                stats["uncertain_licenses"] += 1
            elif AI_OR_SYNTHETIC_RE.search(text_blob):
                lic_status = "EXCLUDED_AI_SYNTHETIC"
                lic_reason = "ai_generated_or_synthetic"
                stats["rejected_images"] += 1
            elif not lic or DISALLOWED_LICENSE_RE.search(lic) or not ALLOWED_LICENSE_RE.search(lic):
                lic_status = "UNCERTAIN_OR_DISALLOWED_LICENSE"
                lic_reason = "license_unclear_or_noncommercial"
                stats["uncertain_licenses"] += 1
            elif not lic_url or not creator or creator.lower() in {"unknown", "anonymous", "n/a", "none"}:
                lic_status = "UNCERTAIN_MISSING_ATTRIBUTION_OR_URL"
                lic_reason = "missing_creator_or_license_url"
                stats["uncertain_licenses"] += 1
            elif not src_url or not page_url or NON_PHOTO_TITLE_RE.search(title):
                lic_status = "REJECTED_NON_PHOTO_OR_MISSING_URL"
                lic_reason = "non_photo_or_missing_url"
                stats["rejected_images"] += 1
            elif STRICT_REJECT_DESC_RE.search(text_blob) or EXTRA_ANTI_CONTAMINATION_RE.search(text_blob):
                lic_status = "REJECTED_THALI_OR_COLLAGE"
                lic_reason = "thali_collage_or_non_single_dish"
                stats["rejected_images"] += 1
            elif cfg["exclude_re"].search(text_blob):
                lic_status = "REJECTED_UNRELATED_OR_EXCLUDED"
                lic_reason = "excluded_unrelated_region_or_dish"
                stats["rejected_images"] += 1
            elif not cfg["include_re"].search(text_blob):
                lic_status = "UNCERTAIN_LABEL"
                lic_reason = "missing_target_dish_keyword"
                stats["uncertain_labels"] += 1
            elif cand.get("width") and cand.get("height") and min(int(cand["width"]), int(cand["height"])) < MIN_RESOLUTION:
                lic_status = "REJECTED_LOW_RES_METADATA"
                lic_reason = "low_resolution_metadata"
                stats["rejected_images"] += 1
            else:
                # Verified license + candidate relevance -> download bounded for quality/dedup verification
                ext = safe_extension(src_url)
                cand_num = serial + 1
                fname = f"{cat}_s234_{cand_num:04d}{ext}"
                dest_path = cat_dir / fname
                ok_dl, dl_msg = download_bounded(src_url, dest_path)
                if not ok_dl:
                    dest_path.unlink(missing_ok=True)
                    lic_status = f"DOWNLOAD_FAILED:{dl_msg}"
                    lic_reason = dl_msg
                    cat_errors.append({
                        "food_label": cat, "source": api_src, "url": src_url[:220],
                        "error": dl_msg, "attempt": "0",
                    })
                else:
                    stats["images_downloaded"] += 1
                    try:
                        with Image.open(dest_path) as im:
                            im.verify()
                        with Image.open(dest_path) as im:
                            rgb = ImageOps.exif_transpose(im).convert("RGB")
                            w, h = rgb.size
                            dh = compute_dhash(rgb)
                            blur = round(compute_blur_score(rgb), 2)
                    except Exception:
                        dest_path.unlink(missing_ok=True)
                        lic_status = "REJECTED_CORRUPT_IMAGE"
                        lic_reason = "unreadable_image"
                        stats["rejected_images"] += 1
                        cat_qual.append({
                            "food_label": cat, "filename": fname, "original_source_url": src_url,
                            "quality_result": "FAIL_CORRUPT", "dimensions": "", "blur_score": "",
                            "duplicate_result": "NOT_REACHED",
                        })
                        w = h = dh = 0
                        blur = 0.0

                    if w > 0:
                        aspect = max(w / max(1, h), h / max(1, w))
                        sh = sha256_file(dest_path)
                        fsize = dest_path.stat().st_size
                        if min(w, h) < MIN_RESOLUTION or aspect > MAX_ASPECT_RATIO or blur < MIN_BLUR_SCORE:
                            dest_path.unlink(missing_ok=True)
                            q_fail = (
                                "FAIL_LOW_RES" if min(w, h) < MIN_RESOLUTION
                                else ("FAIL_EXTREME_ASPECT" if aspect > MAX_ASPECT_RATIO else "FAIL_BLUR")
                            )
                            lic_status = f"REJECTED_{q_fail}"
                            lic_reason = f"{q_fail}:{w}x{h},blur={blur}"
                            stats["rejected_images"] += 1
                            cat_qual.append({
                                "food_label": cat, "filename": fname, "original_source_url": src_url,
                                "quality_result": q_fail, "dimensions": f"{w}x{h}", "blur_score": str(blur),
                                "duplicate_result": "NOT_CHECKED_QUALITY_FAIL",
                            })
                        elif sh in known_hashes:
                            dest_path.unlink(missing_ok=True)
                            lic_status = "DUPLICATE_EXACT_SHA256"
                            lic_reason = "exact_sha256_duplicate"
                            stats["exact_duplicates"] += 1
                            cat_dup.append({
                                "food_label": cat, "title": title[:120], "original_source_url": src_url,
                                "original_page_url": page_url, "duplicate_type": "EXACT_SHA256",
                                "matched_existing_ref": known_hashes[sh], "action_taken": "DELETED_LOCAL_CANDIDATE",
                            })
                            cat_qual.append({
                                "food_label": cat, "filename": fname, "original_source_url": src_url,
                                "quality_result": "PASS_QUALITY_BEFORE_DEDUP", "dimensions": f"{w}x{h}",
                                "blur_score": str(blur), "duplicate_result": "FAIL_EXACT_SHA256",
                            })
                        else:
                            near_ref = next((ref for kd, ref in known_dhashes if hamming_distance(dh, kd) <= NEAR_DUP_BITS), None)
                            if near_ref is not None:
                                dest_path.unlink(missing_ok=True)
                                lic_status = "DUPLICATE_NEAR_DHASH"
                                lic_reason = "near_duplicate_dhash_le8"
                                stats["near_duplicates"] += 1
                                cat_dup.append({
                                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                                    "original_page_url": page_url, "duplicate_type": "NEAR_DUP_DHASH_LE8",
                                    "matched_existing_ref": near_ref, "action_taken": "DELETED_LOCAL_CANDIDATE",
                                })
                                cat_qual.append({
                                    "food_label": cat, "filename": fname, "original_source_url": src_url,
                                    "quality_result": "PASS_QUALITY_BEFORE_DEDUP", "dimensions": f"{w}x{h}",
                                    "blur_score": str(blur), "duplicate_result": f"FAIL_NEAR_DUP({near_ref})",
                                })
                            else:
                                # PASSED license, quality, and global deduplication -> KEEP STRICTLY PENDING
                                serial += 1
                                stats["passed_quality_and_license"] += 1
                                known_hashes[sh] = str(dest_path)
                                known_dhashes.append((dh, str(dest_path)))
                                known_urls.add(src_url)
                                known_urls.add(page_url)
                                known_titles.add(norm_title)
                                if url_bn:
                                    known_titles.add(url_bn)
                                known_flickr_ids.update(cand_fids)
                                if creator:
                                    known_creator_titles.add(cand_ct)

                                attr_text = attribution_note(lic, creator, page_url)
                                rec_id = f"{cat}_s234_{cand_num:04d}"
                                lic_status = "VERIFIED_LICENSE_PENDING_REVIEW"
                                lic_reason = "ok"

                                cat_man.append({
                                    "image_id": rec_id,
                                    "food_label": cat,
                                    "filename": fname,
                                    "relative_path": f"{cat}/{fname}",
                                    "local_image_path": str(dest_path),
                                    "source_name": api_src,
                                    "keyword_used": kw_used,
                                    "original_title": title,
                                    "original_source_url": src_url,
                                    "original_page_url": page_url,
                                    "creator_or_attribution": creator,
                                    "license_name": lic,
                                    "license_url": lic_url,
                                    "attribution_text": attr_text,
                                    "download_date": today,
                                    "image_dimensions": f"{w}x{h}",
                                    "image_width": str(w),
                                    "image_height": str(h),
                                    "file_size_bytes": str(fsize),
                                    "sha256": sh,
                                    "dhash": f"{dh:016x}",
                                    "blur_score": str(blur),
                                    "quality_result": "PASS",
                                    "duplicate_check_result": "PASS_UNIQUE_GLOBAL",
                                    "license_verification_result": "VERIFIED_COMMERCIAL_OPEN_LICENSE",
                                    "collection_status": "PENDING_HUMAN_REVIEW",
                                })
                                cat_qual.append({
                                    "food_label": cat, "filename": fname, "original_source_url": src_url,
                                    "quality_result": "PASS", "dimensions": f"{w}x{h}", "blur_score": str(blur),
                                    "duplicate_result": "PASS_UNIQUE_GLOBAL",
                                })

            cat_lic.append({
                "food_label": cat,
                "api_source": api_src,
                "keyword_used": kw_used,
                "title": title[:160],
                "original_source_url": src_url,
                "original_page_url": page_url,
                "creator_or_attribution": creator,
                "license_name": lic,
                "license_url": lic_url,
                "verification_result": lic_status,
                "reason": lic_reason,
            })

            if len(cat_lic) % 25 == 0:
                partial_p.write_text(json.dumps({
                    "manifest_rows": cat_man, "license_rows": cat_lic,
                    "quality_rows": cat_qual, "duplicate_rows": cat_dup,
                }, indent=2), encoding="utf-8")
                print(f"[{cat}] eval={len(cat_lic)}/{len(candidates)} collected_pending={len(cat_man)}/{cap}", flush=True)

        stats["final_pending_collected"] = len(cat_man)
        class_stat_dict = {k: int(stats[k]) for k in [
            "search_results_discovered", "images_downloaded", "passed_quality_and_license",
            "exact_duplicates", "near_duplicates", "rejected_images",
            "uncertain_labels", "uncertain_licenses", "final_pending_collected",
        ]}
        class_stat_dict["candidate_target"] = cap
        class_stat_dict["target_reached"] = len(cat_man) >= cap
        class_reports[cat] = class_stat_dict

        manifest_rows.extend(cat_man)
        license_rows.extend(cat_lic)
        quality_rows.extend(cat_qual)
        duplicate_rows.extend(cat_dup)
        api_errors.extend(cat_errors)

        if not stop_requested:
            ckpt_p.write_text(json.dumps({
                "status": "COMPLETED",
                "class_stats": class_stat_dict,
                "manifest_rows": cat_man,
                "license_rows": cat_lic,
                "quality_rows": cat_qual,
                "duplicate_rows": cat_dup,
                "api_errors": cat_errors,
                "recorded_at": now_iso(),
            }, indent=2), encoding="utf-8")
            if partial_p.exists():
                partial_p.unlink()
        print(f"[{cat}] DONE: {class_stat_dict}", flush=True)

    # Write Reports 1-4
    man_cols = [
        "image_id", "food_label", "filename", "relative_path", "local_image_path",
        "source_name", "keyword_used", "original_title", "original_source_url", "original_page_url",
        "creator_or_attribution", "license_name", "license_url", "attribution_text",
        "download_date", "image_dimensions", "image_width", "image_height",
        "file_size_bytes", "sha256", "dhash", "blur_score",
        "quality_result", "duplicate_check_result", "license_verification_result", "collection_status",
    ]
    write_csv_rows(OUT_MANIFEST_CSV, man_cols, manifest_rows)
    write_csv_rows(
        OUT_LICENSE_AUDIT_CSV,
        [
            "food_label", "api_source", "keyword_used", "title", "original_source_url",
            "original_page_url", "creator_or_attribution", "license_name", "license_url",
            "verification_result", "reason",
        ],
        license_rows,
    )
    write_csv_rows(
        OUT_QUALITY_CSV,
        ["food_label", "filename", "original_source_url", "quality_result", "dimensions", "blur_score", "duplicate_result"],
        quality_rows,
    )
    write_csv_rows(
        OUT_DUPLICATE_CSV,
        ["food_label", "title", "original_source_url", "original_page_url", "duplicate_type", "matched_existing_ref", "action_taken"],
        duplicate_rows,
    )

    # Section 9 Human Review Prep: Review CSV + Per-Class Contact Sheets
    by_cat_new: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in manifest_rows:
        by_cat_new[r["food_label"]].append(r)

    sheet_meta: list[tuple[str, str, int]] = []
    for cfg in TARGET_CONFIGS:
        cat = cfg["food_label"]
        items = by_cat_new.get(cat, [])
        if not items:
            continue
        n_batches = (len(items) + SHEET_BATCH_SIZE - 1) // SHEET_BATCH_SIZE
        for b_idx in range(n_batches):
            batch = items[b_idx * SHEET_BATCH_SIZE : (b_idx + 1) * SHEET_BATCH_SIZE]
            sh_name = f"{cat}_s234_batch_{b_idx + 1:02d}.png"
            rel_sh = f"contact_sheets/{cat}/{sh_name}"
            for sl, it in enumerate(batch, 1):
                slot_str = f"{cat}_s234_batch_{b_idx + 1:02d} #{sl:02d}"
                it_copy = dict(it)
                it_copy["contact_sheet_slot"] = slot_str
                it_copy["license"] = it["license_name"]
                batch[sl - 1] = it_copy
                review_rows.append({
                    "image_id": it["image_id"],
                    "food_label": cat,
                    "filename": it["filename"],
                    "collection_status": it["collection_status"],
                    "source_name": it["source_name"],
                    "keyword_used": it["keyword_used"],
                    "original_source_url": it["original_source_url"],
                    "original_page_url": it["original_page_url"],
                    "creator_or_attribution": it["creator_or_attribution"],
                    "license_name": it["license_name"],
                    "license_url": it["license_url"],
                    "attribution_text": it["attribution_text"],
                    "image_dimensions": it["image_dimensions"],
                    "blur_score": it["blur_score"],
                    "human_decision": "",
                    "reviewer_notes": "",
                    "local_image_path": it["local_image_path"],
                    "contact_sheet_file": rel_sh,
                    "contact_sheet_slot": slot_str,
                })
            render_s234_contact_sheet(cat, b_idx + 1, n_batches, batch, SHEETS_DIR / cat / sh_name)
            sheet_meta.append((cat, rel_sh, len(batch)))

    rev_cols = [
        "image_id", "food_label", "filename", "collection_status", "source_name", "keyword_used",
        "original_source_url", "original_page_url", "creator_or_attribution", "license_name",
        "license_url", "attribution_text", "image_dimensions", "blur_score",
        "human_decision", "reviewer_notes", "local_image_path", "contact_sheet_file", "contact_sheet_slot",
    ]
    write_csv_rows(OUT_REVIEW_CSV, rev_cols, review_rows)

    after_imm = collect_immutable_snapshot()
    imm_ok = (before_imm == after_imm)

    # Summary report markdown (Section 11 exact metrics)
    err_counts = Counter(e["error"] for e in api_errors)
    src_dl_counts = Counter(r["source_name"] for r in manifest_rows)
    lines = [
        "# NutriScan Stage 2.34 — Targeted Indian Food Image Collection Summary",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Output Directory:** `{OUT_DIR}`",
        f"- **All New Candidates Status:** `PENDING_HUMAN_REVIEW` (`0` auto-`KEEP`, `human_decision` & `reviewer_notes` blank)",
        f"- **Total Verified New `PENDING` Candidates Collected:** `{len(manifest_rows)}`",
        f"- **Sources Successfully Used:** `{dict(src_dl_counts)}`",
        f"- **API Errors / Rate Limits Logged:** `{len(api_errors)}` (`{dict(err_counts)}`; `openverse_429={rate_state['openverse_429']}`, `commons_429={rate_state['commons_429']}`)",
        f"- **Protected Assets & Historical Decisions Preserved:** `{imm_ok}`",
        "",
        "## 1. Per-Class Collection Breakdown (Strict Accounting)",
        "",
        "| Class | Candidate Target | Search Results Discovered | Images Downloaded | Passing Quality & License | Exact Dups | Near Dups | Rejected | Uncertain Labels | Uncertain Licenses | Final PENDING Count | Target Reached |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for cfg in TARGET_CONFIGS:
        cat = cfg["food_label"]
        st = class_reports[cat]
        lines.append(
            f"| `{cat}` | {st['candidate_target']} | {st['search_results_discovered']} | {st['images_downloaded']} | "
            f"{st['passed_quality_and_license']} | {st['exact_duplicates']} | {st['near_duplicates']} | "
            f"{st['rejected_images']} | {st['uncertain_labels']} | {st['uncertain_licenses']} | "
            f"**{st['final_pending_collected']}** | {'YES' if st['target_reached'] else 'NO (EXHAUSTED_IN_OPEN_SOURCES)'} |"
        )
    lines.extend([
        "",
        "## 2. Human Review Workspace",
        f"- **Review Queue CSV:** `{OUT_REVIEW_CSV}` (`{len(review_rows)}` rows)",
        f"- **Contact Sheets (`{len(sheet_meta)}` sheets):** `{SHEETS_DIR}`",
    ])
    OUT_SUMMARY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSTAGE2_34_DONE collected={len(manifest_rows)} errors={len(api_errors)} imm_ok={imm_ok}", flush=True)


if __name__ == "__main__":
    main()
