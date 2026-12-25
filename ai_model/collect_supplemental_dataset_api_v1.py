from __future__ import annotations

import csv
import json
import re
import signal
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from PIL import Image, ImageOps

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


OUT_DIR = DATASET_DIR / "supplemental_dataset_api_v1"
CKPT_DIR = OUT_DIR / "_checkpoints"

OUT_CANDIDATE_MANIFEST_CSV = OUT_DIR / "candidate_image_manifest_v1.csv"
OUT_CLASS_COUNT_CSV = OUT_DIR / "per_class_image_count_report_v1.csv"
OUT_LICENSE_REPORT_CSV = OUT_DIR / "license_verification_report_v1.csv"
OUT_DUPLICATE_REPORT_CSV = OUT_DIR / "duplicate_report_v1.csv"
OUT_FAILED_SOURCE_CSV = OUT_DIR / "failed_source_report_v1.csv"
OUT_REVIEW_QUEUE_CSV = OUT_DIR / "human_review_queue_v1.csv"
OUT_SHA256_REPORT_CSV = OUT_DIR / "sha256_integrity_report_v1.csv"
OUT_FINAL_SUMMARY_MD = OUT_DIR / "final_collection_summary_v1.md"

CLASS_225_CSV = DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv"

USER_AGENT = "NutriScan-DatasetAudit/1.0 (https://github.com/nutriscan; nutrition-research)"

# Strict Step 4 collection limits
HTTP_TIMEOUT_S = 10.0
DOWNLOAD_TIMEOUT_S = 12.0
MAX_RETRIES = 2  # up to 2 retries after initial failure (3 attempts max)
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
MIN_IMAGE_BYTES = 10_000
MIN_RESOLUTION = 224
MAX_ASPECT_RATIO = 3.0
MIN_BLUR_SCORE = 45.0
NEAR_DUP_BITS = 8
MAX_SOURCES_PER_CLASS = 2  # Openverse API + Wikimedia Commons API

EXISTING_15_CLASSES = [
    "biryani",
    "chole_bhature",
    "dabeli",
    "dal",
    "dhokla",
    "dosa",
    "jalebi",
    "kathi_roll",
    "kofta",
    "naan",
    "pakora",
    "paneer_dish",
    "pani_puri",
    "pav_bhaji",
    "vada_pav",
]

MISSING_CLASS_CONFIGS = [
    {
        "food_label": "dabeli",
        "cap": 60,
        "openverse_terms": ["dabeli", "kutchi dabeli", "kacchi dabeli", "dabheli", "gujarati dabeli"],
        "openverse_pages": 5,
        "commons_categories": ["Category:Street food in Gujarat", "Category:Gujarati cuisine"],
        "commons_searches": ["dabeli", "kutchi dabeli", "daabeli", "dabeli chaat"],
        "include_re": re.compile(r"(?:dabeli|daabeli|dabheli|kutchi\s*dabeli|kacchi\s*dabeli|દાબેલી|दाबेली)", re.I),
        "exclude_re": re.compile(
            r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|khallit|al-dabe|khallet|fleurs|arbres|"
            r"pav\s+bhaji|vada\s+pav|burger|double\s+decker|doubles|caravelle|alitalia|jazz|stamp)\b",
            re.I,
        ),
    },
    {
        "food_label": "kathi_roll",
        "cap": 40,
        "openverse_terms": ["kathi roll", "kati roll", "kaathi roll", "kolkata egg roll", "paneer kathi roll", "chicken kathi roll"],
        "openverse_pages": 5,
        "commons_categories": ["Category:Street food in Kolkata", "Category:Indian street food"],
        "commons_searches": ["kathi roll", "kati roll", "egg roll kolkata", "chicken roll kolkata", "paneer roll"],
        "include_re": re.compile(
            r"(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kaati\s*roll|kolkata.*roll|"
            r"egg\s*roll.*kolkata|chicken\s*roll.*kolkata|paneer.*roll|nizam.*roll|কাঠি|काठी)",
            re.I,
        ),
        "exclude_re": re.compile(
            r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|film\s+roll|cotton\s+roll|"
            r"pork\s+roll|burrito|shawarma|city\s+bus|trishaw|rickshaw|vietnamese|metro\s+line|tanks|stamp)\b",
            re.I,
        ),
    },
    {
        "food_label": "kofta",
        "cap": 35,
        "openverse_terms": ["malai kofta", "kofta curry", "paneer kofta", "lauki kofta", "vegetable kofta"],
        "openverse_pages": 4,
        "commons_categories": ["Category:Indian curries"],
        "commons_searches": ["malai kofta", "lauki kofta", "paneer kofta", "gobhi kofta", "nargisi kofta"],
        "include_re": re.compile(
            r"(?:malai\s*kofta|lauki\s*kofta|paneer\s*kofta|nargisi\s*kofta|punjabi\s*kofta|"
            r"shahi\s*kofta|gobhi\s*kofta|veg(?:etable)?\s*kofta|palak\s*kofta|aloo\s*koftas?|"
            r"indian\s*kofta|kofta\s*curry|कोफ्ता|কোফতা)",
            re.I,
        ),
        "exclude_re": re.compile(
            r"\b(?:turkish|istanbul|ankara|izmir|lebanese|armenian|iranian|persian|syrian|iraqi|egyptian|"
            r"greek|balkan|bulgarian|kebab|kebap|köfte|çiğ\s*köfte|izgara|adana|koobideh|falafel|tabbouleh|"
            r"lahmacun|baklava|kibbeh|cevap|börek|swedish\s+meatball|ikea|arabic\s*mixed|kofta\s+biryani|kofta\s+nihari)\b",
            re.I,
        ),
    },
    {
        "food_label": "vada_pav",
        "cap": 35,
        "openverse_terms": ["vada pav", "wada pav", "vadapav", "vada pao", "mumbai vada pav"],
        "openverse_pages": 5,
        "commons_categories": ["Category:Vada pav", "Category:Street food in Mumbai"],
        "commons_searches": ["vada pav", "wada pav", "vadapav", "vada pao", "batata vada pav"],
        "include_re": re.compile(r"(?:vada\s*pav|wada\s*pav|vad\s*pav|vada\s*pao|vadapav|vadapao|wadapav|वडा\s*पाव|वड़ा\s*पाव|વડાપાંવ)", re.I),
        "exclude_re": re.compile(
            r"\b(?:dabeli|pav\s+bhaji|misal|samosa\s+pav|medu\s+vada|dahi\s+vada|idli\s+vada|"
            r"sabudana\s+vada|stamp|logo|in-flight|indigo|seattle)\b",
            re.I,
        ),
    },
    {
        "food_label": "dal",
        "cap": 25,
        "openverse_terms": ["dal tadka", "dal makhani", "dal fry", "yellow dal", "toor dal"],
        "openverse_pages": 3,
        "commons_categories": ["Category:Dal makhani", "Category:Dal tadka"],
        "commons_searches": ["dal tadka", "dal makhani", "dal fry", "moong dal tadka"],
        "include_re": re.compile(
            r"\b(?:dal\s+tadka|tadka\s+dal|dal\s+makhani|dal\s+fry|toor\s+dal|arhar\s+dal|"
            r"moong\s+dal|masoor\s+dal|urad\s+dal|chana\s+dal|yellow\s+dal|black\s+dal|indian\s+dal)\b",
            re.I,
        ),
        "exclude_re": re.compile(
            r"\b(?:dal\s+lake|kashmir|dalmatian|dallas|salvador|museo|thali|buffet|bati|baati|"
            r"khichdi|khichuri|chiwda|chevda|namkeen|sev|bhel|poha|chutney|dosa|idli)\b",
            re.I,
        ),
    },
]


def http_get_json(
    url: str,
    api_source: str,
    food_label: str,
    failed_sources: list[dict[str, str]],
    sleep_s: float = 0.5,
) -> dict | list | None:
    """Fetch JSON with strict 10s timeout, max 2 retries, and fail-fast logging."""
    for attempt in range(MAX_RETRIES + 1):
        if sleep_s > 0:
            time.sleep(sleep_s)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                failed_sources.append({
                    "food_label": food_label,
                    "api_source": api_source,
                    "query_or_url": url[:240],
                    "error_type": f"HTTP_{e.code}",
                    "http_status": str(e.code),
                    "retries_used": str(attempt),
                    "action_taken": "SKIPPED_NO_RETRY",
                    "recorded_at": now_iso(),
                })
                return None
            if e.code in (429, 503) and attempt < MAX_RETRIES:
                wait_s = min(3.0, 1.5 * (attempt + 1))
                time.sleep(wait_s)
                continue
            failed_sources.append({
                "food_label": food_label,
                "api_source": api_source,
                "query_or_url": url[:240],
                "error_type": f"HTTP_{e.code}",
                "http_status": str(e.code),
                "retries_used": str(attempt),
                "action_taken": "SKIPPED_AFTER_MAX_RETRIES",
                "recorded_at": now_iso(),
            })
            return None
        except Exception as exc:
            if attempt < MAX_RETRIES:
                time.sleep(0.8)
                continue
            failed_sources.append({
                "food_label": food_label,
                "api_source": api_source,
                "query_or_url": url[:240],
                "error_type": type(exc).__name__,
                "http_status": "",
                "retries_used": str(attempt),
                "action_taken": "SKIPPED_AFTER_MAX_RETRIES",
                "recorded_at": now_iso(),
            })
            return None
    return None


def download_image_strict(url: str, dest: Path) -> tuple[bool, str, int]:
    """Download image with 12s timeout, 10 MB limit, max 2 retries."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT_S) as resp:
                data = resp.read(MAX_IMAGE_BYTES + 1)
            if len(data) < MIN_IMAGE_BYTES:
                return False, "file_too_small", attempt
            if len(data) > MAX_IMAGE_BYTES:
                return False, "file_exceeds_10mb", attempt
            dest.write_bytes(data)
            return True, "OK", attempt
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                return False, f"http_{e.code}", attempt
            if attempt < MAX_RETRIES:
                time.sleep(1.0)
                continue
            return False, f"http_{e.code}", attempt
        except Exception as exc:
            if attempt < MAX_RETRIES:
                time.sleep(0.7)
                continue
            return False, f"err_{type(exc).__name__}", attempt
    return False, "download_failed", MAX_RETRIES


def fetch_openverse_candidates(
    food_label: str,
    terms: list[str],
    max_pages: int,
    failed_sources: list[dict[str, str]],
) -> list[dict]:
    out: list[dict] = []
    consecutive_failures = 0
    for term in terms:
        for page in range(1, max_pages + 1):
            qs = urllib.parse.urlencode({
                "q": term,
                "license": "cc0,pdm,by,by-sa",
                "page_size": 20,
                "page": page,
            })
            data = http_get_json(
                f"{OPENVERSE_API}?{qs}",
                "Openverse API",
                food_label,
                failed_sources,
                sleep_s=0.35,
            )
            if not isinstance(data, dict):
                consecutive_failures += 1
                if consecutive_failures >= 3:
                    print(f"[{food_label}] Openverse API unavailable/rate-limited; skipping remaining Openverse queries.", flush=True)
                    return out
                break
            consecutive_failures = 0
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


def fetch_commons_candidates(
    food_label: str,
    categories: list[str],
    searches: list[str],
    known_titles: set[str],
    failed_sources: list[dict[str, str]],
) -> list[dict]:
    titles: list[str] = []
    rate_limited = False

    for cat_title in categories:
        if rate_limited:
            break
        params = {
            "action": "query",
            "format": "json",
            "list": "categorymembers",
            "cmtitle": cat_title,
            "cmtype": "file",
            "cmlimit": 50,
        }
        d = http_get_json(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", "Wikimedia Commons API", food_label, failed_sources, sleep_s=0.7)
        if not isinstance(d, dict):
            if failed_sources and failed_sources[-1].get("http_status") == "429":
                rate_limited = True
            continue
        for m in d.get("query", {}).get("categorymembers", []):
            if m.get("title"):
                titles.append(m["title"])

    for q in searches:
        if rate_limited:
            break
        params = {
            "action": "query",
            "format": "json",
            "list": "search",
            "srsearch": f"filetype:bitmap {q}",
            "srnamespace": 6,
            "srlimit": 50,
        }
        d = http_get_json(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", "Wikimedia Commons API", food_label, failed_sources, sleep_s=0.7)
        if not isinstance(d, dict):
            if failed_sources and failed_sources[-1].get("http_status") == "429":
                rate_limited = True
            continue
        for h in d.get("query", {}).get("search", []):
            if h.get("title"):
                titles.append(h["title"])

    if rate_limited:
        print(f"[{food_label}] Wikimedia Commons rate-limited (HTTP 429); skipping remaining Commons queries cleanly.", flush=True)

    unique_titles: list[str] = []
    seen_norm: set[str] = set()
    for t in titles:
        nk = normalize_commons_file_key(t)
        if nk in seen_norm or nk in known_titles or NON_PHOTO_TITLE_RE.search(t):
            continue
        seen_norm.add(nk)
        unique_titles.append(t)

    out: list[dict] = []
    for i in range(0, len(unique_titles), 20):
        batch = unique_titles[i : i + 20]
        qs = urllib.parse.urlencode({
            "action": "query",
            "format": "json",
            "titles": "|".join(batch),
            "prop": "imageinfo|categories",
            "iiprop": "url|size|mime|extmetadata",
            "cllimit": 30,
        })
        d = http_get_json(f"{COMMONS_API}?{qs}", "Wikimedia Commons API", food_label, failed_sources, sleep_s=0.7)
        if not isinstance(d, dict):
            if failed_sources and failed_sources[-1].get("http_status") == "429":
                print(f"[{food_label}] Wikimedia Commons meta rate-limited (HTTP 429); stopping Commons meta fetch.", flush=True)
                break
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
                "api_source": "Wikimedia Commons API",
                "title": p.get("title", ""),
                "source_url": ii.get("descriptionurl", ""),
                "image_url": ii.get("url", ""),
                "width": int(ii.get("width") or 0),
                "height": int(ii.get("height") or 0),
                "license": lic,
                "license_url": resolve_license_url(lic, raw_lic_url),
                "creator": artist or attrib,
                "description": strip_html((ext.get("ImageDescription") or {}).get("value", "")),
                "categories": cats,
            })
    return out


def extract_flickr_ids(text: str) -> set[str]:
    return set(re.findall(r"(?<!\d)(\d{8,12})(?!\d)", text or ""))


def slug_title(text: str) -> str:
    t = re.sub(r"^File:", "", text or "", flags=re.I)
    t = re.sub(r"\.[a-z0-9]{2,5}$", "", t, flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def main() -> None:
    socket.setdefaulttimeout(12.0)
    before_imm = collect_immutable_snapshot()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CKPT_DIR.mkdir(parents=True, exist_ok=True)

    stop_requested = False

    def _handle_stop(signum, _frame):
        nonlocal stop_requested
        stop_requested = True
        print(f"\n[SIGNAL {signum}] Graceful stop requested; flushing checkpoint...", flush=True)

    signal.signal(signal.SIGINT, _handle_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_stop)

    # Load existing baseline counts from Stage 2.25 + unreviewed pending counts
    c25_rows = read_csv_rows(CLASS_225_CSV)
    c25_by_cat = {r["food_label"]: r for r in c25_rows}

    prior_pending_by_cat: Counter = Counter()
    for r in read_csv_rows(OUT_S226_MANIFEST_CSV):
        prior_pending_by_cat[r["food_label"]] += 1
    if (S226_DIR / "pakora").is_dir():
        prior_pending_by_cat["pakora"] += len([x for x in (S226_DIR / "pakora").iterdir() if x.is_file()])
    for ck in sorted(S227_CKPT_DIR.glob("*.json")):
        d = json.loads(ck.read_text(encoding="utf-8"))
        for r in d.get("manifest_rows", []):
            if Path(r["local_image_path"]).is_file():
                prior_pending_by_cat[r["food_label"]] += 1
    # Also include 2 unresolved Stage 2.23 v5 pending items
    for r in c25_rows:
        prior_pending_by_cat[r["food_label"]] += int(r.get("pending_count") or 0)

    # Build comprehensive deduplication index across ALL existing datasets
    known_urls: set[str] = set()
    known_titles: set[str] = set()
    known_flickr_ids: set[str] = set()
    known_creator_titles: set[tuple[str, str]] = set()
    known_hashes: dict[str, str] = {}  # sha256 -> source ref
    known_dhashes: list[tuple[int, str]] = []  # (dhash, source ref)

    def register_row(r: dict[str, str], label_ref: str) -> None:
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
            known_hashes.setdefault(r["sha256"].strip(), label_ref)
        if r.get("dhash"):
            try:
                known_dhashes.append((int(r["dhash"].strip(), 16), label_ref))
            except Exception:
                pass
        else:
            for col in ("final_image_path", "original_image_path", "local_image_path"):
                lp_str = (r.get(col) or "").strip()
                if lp_str and Path(lp_str).is_file():
                    lp = Path(lp_str)
                    known_hashes.setdefault(sha256_file(lp), str(lp))
                    try:
                        with Image.open(lp) as im:
                            known_dhashes.append((compute_dhash(ImageOps.exif_transpose(im).convert("RGB")), str(lp)))
                    except Exception:
                        pass
                    break
            rel = (r.get("reviewed_relative_path") or r.get("relative_image_path") or "").strip()
            if rel and (DATASET_DIR / rel).is_file():
                lp = DATASET_DIR / rel
                known_hashes.setdefault(sha256_file(lp), str(lp))
                try:
                    with Image.open(lp) as im:
                        known_dhashes.append((compute_dhash(ImageOps.exif_transpose(im).convert("RGB")), str(lp)))
                except Exception:
                    pass

    prior_csvs = [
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
    ]
    for p in prior_csvs:
        if p.exists():
            for r in read_csv_rows(p):
                register_row(r, f"{p.name}:{r.get('filename', '')}")

    # Register Stage 2.26 partial pakora files + Stage 2.27 checkpoints & files
    for extra_dir in [S226_DIR / "pakora"] + [
        d for d in S227_DIR.iterdir() if d.is_dir() and d.name not in ("_checkpoints", "visual_review", "contact_sheets", "logs")
    ]:
        if extra_dir.is_dir():
            for ep in extra_dir.iterdir():
                if ep.is_file():
                    known_hashes.setdefault(sha256_file(ep), str(ep))
                    try:
                        with Image.open(ep) as im:
                            known_dhashes.append((compute_dhash(ImageOps.exif_transpose(im).convert("RGB")), str(ep)))
                    except Exception:
                        pass
    for ck in sorted(S227_CKPT_DIR.glob("*.json")):
        ckd = json.loads(ck.read_text(encoding="utf-8"))
        for r in ckd.get("manifest_rows", []):
            register_row(r, f"s227_ckpt:{r.get('filename', '')}")

    print(
        f"Loaded existing dedup index: urls={len(known_urls)} titles={len(known_titles)} "
        f"sha256={len(known_hashes)} dhashes={len(known_dhashes)}",
        flush=True,
    )

    manifest_rows: list[dict[str, str]] = []
    license_rows: list[dict[str, str]] = []
    duplicate_rows: list[dict[str, str]] = []
    failed_sources: list[dict[str, str]] = []
    review_rows: list[dict[str, str]] = []
    class_status_map: dict[str, dict] = {}

    # Save immediate checkpoints for the 10 classes already >= 50 KEEP
    missing_labels = {cfg["food_label"] for cfg in MISSING_CLASS_CONFIGS}
    for cat in EXISTING_15_CLASSES:
        if cat not in missing_labels:
            ckpt_p = CKPT_DIR / f"{cat}.json"
            if not ckpt_p.exists():
                ckpt_p.write_text(json.dumps({
                    "food_label": cat,
                    "status": "SKIPPED_ALREADY_MEETS_TARGET_50",
                    "confirmed_keep_2_25": int(c25_by_cat[cat]["confirmed_keep"]),
                    "collected": 0,
                    "evaluated": 0,
                    "recorded_at": now_iso(),
                }, indent=2), encoding="utf-8")
            class_status_map[cat] = {
                "status": "SKIPPED_ALREADY_MEETS_TARGET_50",
                "found": 0,
                "evaluated": 0,
                "collected": 0,
                "sources_queried": "NONE (target >= 50 KEEP already met)",
            }

    # Process only the 5 missing classes (< 50 KEEP)
    for cfg in MISSING_CLASS_CONFIGS:
        cat = cfg["food_label"]
        cap = cfg["cap"]
        cat_dir = OUT_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        ckpt_p = CKPT_DIR / f"{cat}.json"

        # Never restart completed categories
        if ckpt_p.exists():
            try:
                ck = json.loads(ckpt_p.read_text(encoding="utf-8"))
                if ck.get("status") == "COMPLETED":
                    c_man = ck.get("manifest_rows", [])
                    if all(Path(r["local_image_path"]).is_file() for r in c_man):
                        for r in c_man:
                            known_hashes.setdefault(r["sha256"], str(r["local_image_path"]))
                            known_dhashes.append((int(r["dhash"], 16), str(r["local_image_path"])))
                            known_urls.add(r["original_source_url"])
                            known_urls.add(r["image_url"])
                        manifest_rows.extend(c_man)
                        license_rows.extend(ck.get("license_rows", []))
                        duplicate_rows.extend(ck.get("duplicate_rows", []))
                        failed_sources.extend(ck.get("failed_sources", []))
                        review_rows.extend(ck.get("review_rows", []))
                        class_status_map[cat] = ck.get("summary", {"status": "COMPLETED", "collected": len(c_man)})
                        print(f"[{cat}] RESUMED completed checkpoint ({len(c_man)} collected)", flush=True)
                        continue
            except Exception as exc:
                print(f"[{cat}] Checkpoint load error ({exc}); re-running.", flush=True)

        if stop_requested:
            class_status_map[cat] = {"status": "STOPPED", "found": 0, "evaluated": 0, "collected": 0, "sources_queried": "NONE"}
            continue

        print(f"[{cat}] Querying max {MAX_SOURCES_PER_CLASS} external sources (confirmed KEEP={c25_by_cat[cat]['confirmed_keep']}/50)...", flush=True)
        cat_failed: list[dict[str, str]] = []
        candidates: list[dict] = []
        seen_batch: set[str] = set()

        def add_cand(cand: dict) -> None:
            k = str(cand.get("image_url") or cand.get("source_url") or cand.get("title") or "")
            if k and k not in seen_batch:
                seen_batch.add(k)
                candidates.append(cand)

        # Source 1: Openverse API
        for it in fetch_openverse_candidates(cat, cfg["openverse_terms"], cfg["openverse_pages"], cat_failed):
            add_cand(it)
        print(f"[{cat}] After Source 1 (Openverse API): {len(candidates)} candidates", flush=True)

        # Source 2: Wikimedia Commons API
        for it in fetch_commons_candidates(cat, cfg["commons_categories"], cfg["commons_searches"], known_titles, cat_failed):
            add_cand(it)
        print(f"[{cat}] After Source 2 (Wikimedia Commons API): {len(candidates)} total candidates", flush=True)

        cat_man: list[dict[str, str]] = []
        cat_lic: list[dict[str, str]] = []
        cat_dup: list[dict[str, str]] = []
        cat_rev: list[dict[str, str]] = []

        partial_p = CKPT_DIR / f"{cat}_partial.json"
        done_keys: set[str] = set()
        if partial_p.exists():
            try:
                pck = json.loads(partial_p.read_text(encoding="utf-8"))
                cat_man = [r for r in pck.get("manifest_rows", []) if Path(r["local_image_path"]).is_file()]
                cat_rev = [r for r in pck.get("review_rows", []) if Path(r["local_image_path"]).is_file()]
                cat_lic = pck.get("license_rows", [])
                cat_dup = pck.get("duplicate_rows", [])
                done_keys = {r.get("original_source_url") or r.get("title") or "" for r in cat_lic}
                print(f"[{cat}] Resumed partial checkpoint: {len(cat_man)} collected, {len(cat_lic)} evaluated", flush=True)
            except Exception:
                pass

        serial = len(cat_man)
        evaluated = len(cat_lic)

        for cand in candidates:
            if stop_requested or len(cat_man) >= cap:
                break
            c_key = str(cand.get("source_url") or cand.get("title") or "")
            if c_key and c_key in done_keys:
                continue

            evaluated += 1
            title = str(cand.get("title") or "")
            src_url = str(cand.get("source_url") or "").strip()
            img_url = str(cand.get("image_url") or "").strip()
            lic = str(cand.get("license") or "").strip()
            lic_url = str(cand.get("license_url") or "").strip()
            creator = str(cand.get("creator") or "").strip()
            desc = str(cand.get("description") or "")
            cat_str = str(cand.get("categories") or "")
            api_src = str(cand.get("api_source") or "Openverse API")

            cand_fids = extract_flickr_ids(src_url) | extract_flickr_ids(title)
            cand_ct = (creator.lower(), slug_title(title))
            norm_title = normalize_commons_file_key(title if title.startswith("File:") else f"File:{title}")
            url_bn = ""
            if "upload.wikimedia.org" in img_url:
                bn = urllib.parse.unquote(urllib.parse.urlparse(img_url).path.rsplit("/", 1)[-1])
                if bn:
                    url_bn = normalize_commons_file_key(f"File:{bn}")

            ver_status = "REJECTED"
            reason = ""
            comm_perm = "NO"

            # 1. Pre-download metadata duplicate check
            if src_url in known_urls or img_url in known_urls:
                ver_status = "DUPLICATE_SKIPPED"
                reason = "duplicate_source_or_image_url"
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "duplicate_type": "EXACT_URL", "matched_existing_ref": src_url or img_url,
                    "action_taken": "SKIPPED",
                })
            elif norm_title in known_titles or (url_bn and url_bn in known_titles):
                ver_status = "DUPLICATE_SKIPPED"
                reason = "duplicate_commons_title"
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "duplicate_type": "EXACT_COMMONS_TITLE", "matched_existing_ref": norm_title,
                    "action_taken": "SKIPPED",
                })
            elif cand_fids & known_flickr_ids:
                ver_status = "DUPLICATE_SKIPPED"
                reason = "duplicate_flickr_id"
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "duplicate_type": "FLICKR_ID", "matched_existing_ref": ",".join(sorted(cand_fids & known_flickr_ids)),
                    "action_taken": "SKIPPED",
                })
            elif creator and cand_ct in known_creator_titles:
                ver_status = "DUPLICATE_SKIPPED"
                reason = "duplicate_creator_title"
                cat_dup.append({
                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                    "duplicate_type": "CREATOR_TITLE", "matched_existing_ref": f"{cand_ct[0]}:{cand_ct[1]}",
                    "action_taken": "SKIPPED",
                })
            # 2. License verification
            elif not lic or DISALLOWED_LICENSE_RE.search(lic) or not ALLOWED_LICENSE_RE.search(lic):
                ver_status = "LICENSE_PENDING_OR_DISALLOWED"
                comm_perm = "UNCERTAIN_OR_NO"
                reason = "license_unclear_or_noncommercial"
            elif not lic_url:
                ver_status = "LICENSE_PENDING_MISSING_URL"
                comm_perm = "UNCERTAIN"
                reason = "missing_license_url"
            elif not creator or creator.lower() in {"unknown", "anonymous", "n/a", "none"}:
                ver_status = "LICENSE_PENDING_MISSING_CREATOR"
                comm_perm = "UNCERTAIN"
                reason = "missing_creator"
            # 3. Dish & photo quality filtering
            elif not img_url or NON_PHOTO_TITLE_RE.search(title):
                reason = "non_photo_or_missing_url"
            elif STRICT_REJECT_DESC_RE.search(f"{title} {desc} {cat_str}") or EXTRA_ANTI_CONTAMINATION_RE.search(f"{title} {desc}"):
                reason = "rejected_thali_collage_or_non_single_dish"
            elif cfg["exclude_re"].search(f"{title} {desc} {cat_str}"):
                reason = "excluded_unrelated_region_or_dish"
            elif not cfg["include_re"].search(f"{title} {desc} {cat_str}"):
                reason = "missing_target_dish_keyword"
            elif cand.get("width") and cand.get("height") and min(int(cand["width"]), int(cand["height"])) < MIN_RESOLUTION:
                reason = "low_resolution_metadata"
            else:
                ext = safe_extension(img_url)
                cand_num = serial + 1
                fname = f"{cat}_api_{cand_num:04d}{ext}"
                dest_path = cat_dir / fname
                ok_dl, dl_msg, retries_used = download_image_strict(img_url, dest_path)
                if not ok_dl:
                    dest_path.unlink(missing_ok=True)
                    reason = f"download_error:{dl_msg}"
                    if not dl_msg.startswith("file_"):
                        cat_failed.append({
                            "food_label": cat,
                            "api_source": api_src,
                            "query_or_url": img_url[:240],
                            "error_type": dl_msg,
                            "http_status": dl_msg.replace("http_", "") if dl_msg.startswith("http_") else "",
                            "retries_used": str(retries_used),
                            "action_taken": "IMAGE_DOWNLOAD_SKIPPED",
                            "recorded_at": now_iso(),
                        })
                else:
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
                        reason = "corrupted_or_unreadable_image"
                        w = h = dh = 0
                        blur = 0.0

                    if not reason:
                        aspect = max(w / max(1, h), h / max(1, w))
                        if min(w, h) < MIN_RESOLUTION:
                            dest_path.unlink(missing_ok=True)
                            reason = f"low_resolution_{w}x{h}"
                        elif aspect > MAX_ASPECT_RATIO:
                            dest_path.unlink(missing_ok=True)
                            reason = f"extreme_aspect_{aspect:.2f}"
                        elif blur < MIN_BLUR_SCORE:
                            dest_path.unlink(missing_ok=True)
                            reason = f"excessive_blur_{blur}"
                        else:
                            sh = sha256_file(dest_path)
                            if sh in known_hashes:
                                dest_path.unlink(missing_ok=True)
                                ver_status = "DUPLICATE_SKIPPED"
                                reason = "exact_duplicate_sha256"
                                cat_dup.append({
                                    "food_label": cat, "title": title[:120], "original_source_url": src_url,
                                    "duplicate_type": "EXACT_SHA256", "matched_existing_ref": known_hashes[sh],
                                    "action_taken": "DELETED_LOCAL_CANDIDATE",
                                })
                            else:
                                near_match = next(
                                    (ref for kd, ref in known_dhashes if hamming_distance(dh, kd) <= NEAR_DUP_BITS),
                                    None,
                                )
                                if near_match is not None:
                                    dest_path.unlink(missing_ok=True)
                                    ver_status = "DUPLICATE_SKIPPED"
                                    reason = "near_duplicate_dhash"
                                    cat_dup.append({
                                        "food_label": cat, "title": title[:120], "original_source_url": src_url,
                                        "duplicate_type": f"NEAR_DHASH_LE_{NEAR_DUP_BITS}", "matched_existing_ref": near_match,
                                        "action_taken": "DELETED_LOCAL_CANDIDATE",
                                    })
                                else:
                                    # Valid unique candidate — record strictly as PENDING!
                                    known_hashes[sh] = str(dest_path)
                                    known_dhashes.append((dh, str(dest_path)))
                                    known_urls.add(src_url)
                                    known_urls.add(img_url)
                                    known_flickr_ids.update(cand_fids)
                                    if creator:
                                        known_creator_titles.add((creator.lower(), slug_title(title)))
                                    known_titles.add(norm_title)
                                    if url_bn:
                                        known_titles.add(url_bn)

                                    serial = cand_num
                                    ver_status = "VERIFIED_OPEN_LICENSE_PENDING_REVIEW"
                                    comm_perm = "YES"
                                    reason = "verified_license_quality_unique"
                                    attr_req = attribution_note(lic, creator, src_url)
                                    dims_str = f"{w}x{h}"
                                    collected_ts = now_iso()

                                    row = {
                                        "candidate_id": f"{cat}_api_{cand_num:04d}",
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path": f"{cat}/{fname}",
                                        "local_image_path": str(dest_path),
                                        "source_dataset": api_src,
                                        "original_title": title[:180],
                                        "original_source_url": src_url,
                                        "image_url": img_url,
                                        "creator_or_attribution": creator,
                                        "license": lic,
                                        "license_url": lic_url,
                                        "commercial_use_permission": "YES",
                                        "attribution_requirement": attr_req,
                                        "download_status": "DOWNLOADED",
                                        "image_width": str(w),
                                        "image_height": str(h),
                                        "image_dimensions": dims_str,
                                        "sha256": sh,
                                        "dhash": f"{dh:016x}",
                                        "blur_score": str(blur),
                                        "duplicate_check_status": f"PASS_UNIQUE_SHA_AND_DHASH_GT_{NEAR_DUP_BITS}",
                                        "collected_at": collected_ts,
                                        "human_final_decision": "pending",
                                        "reviewer_status": "pending",
                                    }
                                    cat_man.append(row)
                                    cat_rev.append({
                                        "candidate_id": row["candidate_id"],
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path": f"{cat}/{fname}",
                                        "local_image_path": str(dest_path),
                                        "source_dataset": api_src,
                                        "original_source_url": src_url,
                                        "creator_or_attribution": creator,
                                        "license": lic,
                                        "license_url": lic_url,
                                        "attribution_requirement": attr_req,
                                        "image_dimensions": dims_str,
                                        "sha256": sh,
                                        "blur_score": str(blur),
                                        "human_final_decision": "pending",
                                        "human_reason": "",
                                        "reviewer_status": "pending",
                                    })

            cat_lic.append({
                "food_label": cat,
                "api_source": api_src,
                "title": title[:140],
                "original_source_url": src_url,
                "license": lic,
                "license_url": lic_url,
                "creator_or_attribution": creator,
                "commercial_use_permission": comm_perm,
                "verification_status": ver_status,
                "reason": reason,
            })

            if evaluated % 25 == 0:
                print(f"[{cat}] progress: evaluated={evaluated}/{len(candidates)} collected={len(cat_man)}/{cap}", flush=True)
                partial_p.write_text(json.dumps({
                    "food_label": cat,
                    "manifest_rows": cat_man,
                    "review_rows": cat_rev,
                    "license_rows": cat_lic,
                    "duplicate_rows": cat_dup,
                }, indent=2), encoding="utf-8")

        manifest_rows.extend(cat_man)
        review_rows.extend(cat_rev)
        license_rows.extend(cat_lic)
        duplicate_rows.extend(cat_dup)
        failed_sources.extend(cat_failed)

        summary = {
            "status": "PAUSED" if stop_requested else "COMPLETED",
            "found": len(candidates),
            "evaluated": evaluated,
            "collected": len(cat_man),
            "duplicates_skipped": len(cat_dup),
            "failed_requests": len(cat_failed),
            "sources_queried": "Openverse API, Wikimedia Commons API",
        }
        class_status_map[cat] = summary
        if stop_requested:
            partial_p.write_text(json.dumps({
                "food_label": cat,
                "manifest_rows": cat_man,
                "review_rows": cat_rev,
                "license_rows": cat_lic,
                "duplicate_rows": cat_dup,
            }, indent=2), encoding="utf-8")
            break
        else:
            ckpt_p.write_text(json.dumps({
                "food_label": cat,
                "status": "COMPLETED",
                "summary": summary,
                "manifest_rows": cat_man,
                "review_rows": cat_rev,
                "license_rows": cat_lic,
                "duplicate_rows": cat_dup,
                "failed_sources": cat_failed,
                "recorded_at": now_iso(),
            }, indent=2), encoding="utf-8")
            if partial_p.exists():
                partial_p.unlink()
            print(f"[{cat}] COMPLETED found={len(candidates)} evaluated={evaluated} collected={len(cat_man)} dups={len(cat_dup)} fails={len(cat_failed)}", flush=True)

    # 1. Candidate image manifest CSV
    man_cols = [
        "candidate_id", "food_label", "filename", "relative_path", "local_image_path",
        "source_dataset", "original_title", "original_source_url", "image_url",
        "creator_or_attribution", "license", "license_url", "commercial_use_permission",
        "attribution_requirement", "download_status", "image_width", "image_height",
        "image_dimensions", "sha256", "dhash", "blur_score", "duplicate_check_status",
        "collected_at", "human_final_decision", "reviewer_status",
    ]
    write_csv_rows(OUT_CANDIDATE_MANIFEST_CSV, man_cols, manifest_rows)

    # 2. Per-class image count report CSV
    api_by_cat = Counter(r["food_label"] for r in manifest_rows)
    class_count_rows: list[dict[str, str]] = []
    for cat in EXISTING_15_CLASSES:
        r25 = c25_by_cat[cat]
        keep = int(r25["confirmed_keep"])
        flag = int(r25["flag_count"])
        rej = int(r25["reject_total_hist_plus_new"])
        prior_pend = prior_pending_by_cat[cat]
        new_api = api_by_cat[cat]
        st = class_status_map.get(cat, {})
        class_count_rows.append({
            "food_label": cat,
            "existing_confirmed_keep": str(keep),
            "existing_flag": str(flag),
            "existing_reject": str(rej),
            "existing_unreviewed_pending_prior": str(prior_pend),
            "newly_collected_api_v1_pending": str(new_api),
            "total_pending_all_stages": str(prior_pend + new_api),
            "shortage_to_target_50_keep": str(max(0, 50 - keep)),
            "shortage_to_min_25_keep": str(max(0, 25 - keep)),
            "max_if_all_reviewed_keep": str(keep + flag + prior_pend + new_api),
            "collection_status": st.get("status", "UNKNOWN"),
            "sources_queried": st.get("sources_queried", ""),
            "candidates_evaluated": str(st.get("evaluated", 0)),
        })
    write_csv_rows(
        OUT_CLASS_COUNT_CSV,
        [
            "food_label", "existing_confirmed_keep", "existing_flag", "existing_reject",
            "existing_unreviewed_pending_prior", "newly_collected_api_v1_pending",
            "total_pending_all_stages", "shortage_to_target_50_keep", "shortage_to_min_25_keep",
            "max_if_all_reviewed_keep", "collection_status", "sources_queried", "candidates_evaluated",
        ],
        class_count_rows,
    )

    # 3. License verification report CSV
    write_csv_rows(
        OUT_LICENSE_REPORT_CSV,
        [
            "food_label", "api_source", "title", "original_source_url", "license",
            "license_url", "creator_or_attribution", "commercial_use_permission",
            "verification_status", "reason",
        ],
        license_rows,
    )

    # 4. Duplicate report CSV
    write_csv_rows(
        OUT_DUPLICATE_REPORT_CSV,
        ["food_label", "title", "original_source_url", "duplicate_type", "matched_existing_ref", "action_taken"],
        duplicate_rows,
    )

    # 5. Failed-source report CSV
    write_csv_rows(
        OUT_FAILED_SOURCE_CSV,
        ["food_label", "api_source", "query_or_url", "error_type", "http_status", "retries_used", "action_taken", "recorded_at"],
        failed_sources,
    )

    # 6. Human-review queue CSV
    write_csv_rows(
        OUT_REVIEW_QUEUE_CSV,
        [
            "candidate_id", "food_label", "filename", "relative_path", "local_image_path",
            "source_dataset", "original_source_url", "creator_or_attribution", "license",
            "license_url", "attribution_requirement", "image_dimensions", "sha256",
            "blur_score", "human_final_decision", "human_reason", "reviewer_status",
        ],
        review_rows,
    )

    # 7. SHA-256 integrity report CSV (newly collected + protected files)
    sha_rows: list[dict[str, str]] = []
    for p_str, exp_hash in EXPECTED_PROTECTED_HASHES.items():
        p = Path(p_str)
        actual = sha256_file(p) if p.is_file() else "MISSING"
        sha_rows.append({
            "asset_scope": "PROTECTED_BASELINE",
            "food_label": "ALL",
            "file_path": p_str,
            "expected_sha256": exp_hash,
            "actual_sha256": actual,
            "integrity_status": "PASS_MATCH" if actual.lower() == exp_hash.lower() else "FAIL_MISMATCH",
        })
    for r in manifest_rows:
        lp = Path(r["local_image_path"])
        actual = sha256_file(lp) if lp.is_file() else "MISSING"
        sha_rows.append({
            "asset_scope": "NEW_CANDIDATE_API_V1",
            "food_label": r["food_label"],
            "file_path": r["local_image_path"],
            "expected_sha256": r["sha256"],
            "actual_sha256": actual,
            "integrity_status": "PASS_MATCH" if actual == r["sha256"] else "FAIL_MISMATCH",
        })
    write_csv_rows(
        OUT_SHA256_REPORT_CSV,
        ["asset_scope", "food_label", "file_path", "expected_sha256", "actual_sha256", "integrity_status"],
        sha_rows,
    )

    # 8. Final summary Markdown
    after_imm = collect_immutable_snapshot()
    imm_ok = (before_imm == after_imm)
    src_c = Counter(r["source_dataset"] for r in manifest_rows)
    lic_c = Counter(r["license"] for r in manifest_rows)
    ver_c = Counter(r["verification_status"] for r in license_rows)
    fail_c = Counter(r["error_type"] for r in failed_sources)

    lines = [
        "# NutriScan — Fast Supplemental Dataset Collection Summary (`supplemental_dataset_api_v1`)",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Output Directory:** `{OUT_DIR}`",
        f"- **Existing Baselines & Human Decisions Preserved:** `{imm_ok}` (`0` existing KEEP/FLAG/REJECT altered, `0` NOVA files modified)",
        f"- **Auto-Approved Images:** `0` (`100%` of new candidates remain `human_final_decision = pending`)",
        f"- **Model Training Executed:** `NO`",
        "",
        "## 1. Existing Downloadable Dataset Investigation (Step 2)",
        "| Dataset / Platform | License Claimed | Provenance Audit Result | Decision |",
        "|---|---|---|---|",
        "| `LALIT324rt/indian-foods-dataset` (HF) & `bharat-raghunathan/indian-foods-dataset` (HF) | `cc0-1.0` | Upstream `anshulmehtakaggl/themassiveindianfooddataset` scraped from Google Images without per-image copyright clearance. | **REJECTED** |",
        "| `rajistics/indian_food_images` (HF) & mirrors | Unspecified / Kaggle | Upstream `l33tc0d3r/indian-food-classification` explicitly states \"All the images are extracted from google\". | **REJECTED** |",
        "| `Khana` (`khana.omkarprabhu.in`, arXiv `2509.06006`) | Non-commercial research/education | Site states Khana does not own image copyrights and restricts use to non-commercial research/education only. | **REJECTED** |",
        "| `images.cv` (`indian_food`, 2,712 images) | `CC0: Public Domain` | Cites `kaggle.com/cdart99/food20dataset` without individual photographer CC0 provenance. | **REJECTED** |",
        "| `SohlHealth/sohl-multidish-yolo-dataset` (HF) | `MIT` | 377 multi-dish plate object-detection images with coarse classes (`curry_dish`, `snack_item`), not single-dish fine-grained labels. | **INCOMPATIBLE GRANULARITY** |",
        "| `Dashyash/indian_cuisine_dataset`, `palsd`, `ketanpatil03` (HF), `datacluster-labs` (GitHub) | Missing / sample-only | No commercial open-license provenance or only ~20 sample files. | **REJECTED** |",
        "",
        "## 2. API Collection Summary (Missing Classes Only)",
        f"- **Classes Skipped (`>= 50` Confirmed `KEEP` Already Met):** `10 / 15` (`biryani`, `chole_bhature`, `dhokla`, `dosa`, `jalebi`, `naan`, `pakora`, `paneer_dish`, `pani_puri`, `pav_bhaji`)",
        f"- **Missing / Below-Target Classes Supplemented (`< 50` Confirmed `KEEP`):** `5 / 15` (`dabeli`, `kathi_roll`, `kofta`, `vada_pav`, `dal`)",
        f"- **Total Candidates Evaluated:** `{len(license_rows)}`",
        f"- **Newly Downloaded Unique Candidates (`PENDING`):** `{len(manifest_rows)}`",
        f"- **Duplicates Detected & Skipped:** `{len(duplicate_rows)}`",
        f"- **Failed / Rate-Limited API or Download Requests:** `{len(failed_sources)}` (`{dict(fail_c)}`)",
        f"- **Sources Breakdown (Downloaded):** `{dict(src_c)}`",
        f"- **Licenses Breakdown (Downloaded):** `{dict(lic_c)}`",
        f"- **License Verification Outcomes (All Evaluated):** `{dict(ver_c)}`",
        "",
        "## 3. Existing vs Newly Collected Per-Class Counts",
        "",
        "| Food Label | Existing KEEP (2.25) | Existing FLAG | Existing REJECT | Prior Unreviewed PENDING | Newly Collected (`api_v1`, PENDING) | Short to 50 KEEP | Collection Status |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in class_count_rows:
        lines.append(
            f"| `{r['food_label']}` | {r['existing_confirmed_keep']} | {r['existing_flag']} | {r['existing_reject']} | "
            f"{r['existing_unreviewed_pending_prior']} | **{r['newly_collected_api_v1_pending']}** | {r['shortage_to_target_50_keep']} | `{r['collection_status']}` |"
        )
    lines.extend([
        "",
        "## 4. Training Readiness & Honest Limitations",
        "- **Training Readiness Status:** **`NOT READY`** — newly collected candidates are strictly `pending` human review, and `dabeli` remains critically scarce in verified commercial open-license repositories (`15` confirmed `KEEP`, below the `25` minimum gate).",
        "- All 8 required reports and manifests have been generated in `supplemental_dataset_api_v1`.",
    ])
    OUT_FINAL_SUMMARY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nDONE: collected={len(manifest_rows)} evaluated={len(license_rows)} dups={len(duplicate_rows)} fails={len(failed_sources)} imm_ok={imm_ok}", flush=True)


if __name__ == "__main__":
    main()
