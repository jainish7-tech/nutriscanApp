"""
NutriScan Phase 3 (Stage 2) – Open-License Pilot Image Collector (v1)

Collects original, verified open-license Indian food photographs from Wikimedia Commons
via the official MediaWiki API (`commons.wikimedia.org/w/api.php`), preserving exact
source URLs, creator attribution, and license metadata.

Protection rules:
- Never downloads from Google Images or unlicensed websites.
- Accepts ONLY verified permissive open licenses (CC0, Public domain, CC BY, CC BY-SA).
- Rejects NC, ND, Fair Use, All Rights Reserved, or unknown licenses.
- Leaves original downloaded image bytes completely untouched in `raw/<food_label>/`.
"""

from __future__ import annotations

import csv
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
V1_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
RAW_DIR = V1_DIR / "raw"
MANIFESTS_DIR = V1_DIR / "manifests"
REPORTS_DIR = V1_DIR / "reports"

RAW_DIR.mkdir(parents=True, exist_ok=True)
MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = "NutriScan-DataBuilder/1.0 (https://github.com/nutriscan; educational nutrition research)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

TARGET_PER_CATEGORY = 55
MAX_CANDIDATES_PER_CATEGORY = 120
PREFERRED_MAX_BYTES = 2_000_000
HARD_MAX_BYTES = 6_000_000

ALLOWED_LICENSE_RE = re.compile(
    r"^(?:cc0(?:\s+1\.0)?|cc-zero|public\s+domain|pd(?:-.+)?|"
    r"cc[\s-]+by(?:[\s-]+sa)?[\s-]+\d+\.\d+(?:\s+[a-z]+)?)$",
    re.IGNORECASE,
)
DISALLOWED_LICENSE_RE = re.compile(
    r"(?:nc|nd|non-?commercial|no-?deriv|fair\s*use|copyrighted|all\s*rights\s*reserved)",
    re.IGNORECASE,
)

NON_PHOTO_TITLE_RE = re.compile(
    r"(?:\.svg$|\.pdf$|\.tif$|\.tiff$|\.gif$|logo|diagram|map|flag|icon|poster|menu|signboard|sign_|wiki)",
    re.IGNORECASE,
)

CATEGORY_CONFIG = [
    {
        "food_label": "biryani",
        "display_name": "Biryani",
        "commons_categories": [
            "Category:Biryani",
            "Category:Indian biryani",
            "Category:Hyderabadi biryani",
            "Category:Chicken biryani",
            "Category:Mutton biryani",
            "Category:Vegetable biryani",
        ],
        "search_terms": ["Indian biryani"],
    },
    {
        "food_label": "chole_bhature",
        "display_name": "Chole Bhature",
        "commons_categories": ["Category:Chole bhature"],
        "search_terms": ["chole bhature", "chana bhatura"],
    },
    {
        "food_label": "dabeli",
        "display_name": "Dabeli",
        "commons_categories": ["Category:Dabeli", "Category:Kutchi dabeli"],
        "search_terms": ["dabeli", "kutchi dabeli"],
    },
    {
        "food_label": "dal",
        "display_name": "Dal",
        "commons_categories": [
            "Category:Dal",
            "Category:Dal makhani",
            "Category:Dal tadka",
            "Category:Toor dal",
        ],
        "search_terms": ["Indian dal curry"],
    },
    {
        "food_label": "dhokla",
        "display_name": "Dhokla",
        "commons_categories": ["Category:Dhokla", "Category:Khaman"],
        "search_terms": ["dhokla", "khaman dhokla"],
    },
    {
        "food_label": "dosa",
        "display_name": "Dosa",
        "commons_categories": ["Category:Dosa", "Category:Masala dosa", "Category:Rava dosa"],
        "search_terms": ["masala dosa", "plain dosa"],
    },
    {
        "food_label": "jalebi",
        "display_name": "Jalebi",
        "commons_categories": ["Category:Jalebi"],
        "search_terms": ["jalebi Indian sweet"],
    },
    {
        "food_label": "kathi_roll",
        "display_name": "Kathi Roll",
        "commons_categories": ["Category:Kati roll"],
        "search_terms": ["kathi roll", "kati roll"],
    },
    {
        "food_label": "kofta",
        "display_name": "Kofta",
        "commons_categories": ["Category:Kofta", "Category:Malai kofta", "Category:Kofta of India"],
        "search_terms": ["malai kofta", "Indian kofta curry"],
    },
    {
        "food_label": "naan",
        "display_name": "Naan",
        "commons_categories": ["Category:Naan", "Category:Garlic naan", "Category:Butter naan"],
        "search_terms": ["Indian naan bread"],
    },
    {
        "food_label": "pakora",
        "display_name": "Pakora",
        "commons_categories": ["Category:Pakora", "Category:Onion pakora"],
        "search_terms": ["pakora", "bhajji pakoda"],
    },
    {
        "food_label": "paneer_dish",
        "display_name": "Paneer Dish",
        "commons_categories": [
            "Category:Paneer dishes",
            "Category:Palak paneer",
            "Category:Shahi paneer",
            "Category:Paneer tikka",
            "Category:Matar paneer",
        ],
        "search_terms": ["paneer curry Indian"],
    },
    {
        "food_label": "pani_puri",
        "display_name": "Pani Puri",
        "commons_categories": ["Category:Panipuri"],
        "search_terms": ["pani puri", "panipuri", "golgappa"],
    },
    {
        "food_label": "pav_bhaji",
        "display_name": "Pav Bhaji",
        "commons_categories": ["Category:Pav bhaji"],
        "search_terms": ["pav bhaji"],
    },
    {
        "food_label": "vada_pav",
        "display_name": "Vada Pav",
        "commons_categories": ["Category:Vada pav"],
        "search_terms": ["vada pav"],
    },
]


def strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def api_get(params: dict) -> dict:
    qs = urllib.parse.urlencode({**params, "format": "json"})
    url = f"{COMMONS_API}?{qs}"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 3:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except Exception:
            if attempt < 3:
                time.sleep(1.0 * (attempt + 1))
                continue
            raise
    return {}


def list_category_files(cat_title: str, limit: int = 120) -> list[str]:
    titles = []
    cmcontinue = None
    while len(titles) < limit:
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": cat_title,
            "cmtype": "file",
            "cmlimit": min(100, limit - len(titles)),
        }
        if cmcontinue:
            params["cmcontinue"] = cmcontinue
        res = api_get(params)
        members = res.get("query", {}).get("categorymembers", [])
        for m in members:
            t = m.get("title", "")
            if t and not NON_PHOTO_TITLE_RE.search(t):
                titles.append(t)
        cmcontinue = res.get("continue", {}).get("cmcontinue")
        if not cmcontinue:
            break
    return titles


def search_commons_files(query: str, limit: int = 40) -> list[str]:
    res = api_get({
        "action": "query",
        "list": "search",
        "srnamespace": 6,
        "srsearch": f"{query} filetype:bitmap",
        "srlimit": min(50, limit),
    })
    titles = []
    for item in res.get("query", {}).get("search", []):
        t = item.get("title", "")
        if t and not NON_PHOTO_TITLE_RE.search(t):
            titles.append(t)
    return titles


def fetch_file_metadata(titles: list[str]) -> list[dict]:
    records = []
    for i in range(0, len(titles), 25):
        batch = titles[i : i + 25]
        res = api_get({
            "action": "query",
            "titles": "|".join(batch),
            "prop": "imageinfo|categories",
            "iiprop": "url|size|mime|extmetadata",
            "cllimit": 20,
        })
        pages = res.get("query", {}).get("pages", {})
        for page in pages.values():
            if page.get("missing") is not None:
                continue
            iis = page.get("imageinfo", [])
            if not iis:
                continue
            ii = iis[0]
            mime = (ii.get("mime") or "").lower()
            if mime not in {"image/jpeg", "image/png", "image/webp"}:
                continue
            ext = ii.get("extmetadata", {})
            lic = strip_html((ext.get("LicenseShortName") or {}).get("value", ""))
            artist = strip_html((ext.get("Artist") or {}).get("value", ""))
            desc = strip_html((ext.get("ImageDescription") or {}).get("value", ""))
            cats = [c.get("title", "") for c in page.get("categories", [])]

            records.append({
                "title": page.get("title", ""),
                "url": ii.get("url", ""),
                "descriptionurl": ii.get("descriptionurl", ""),
                "mime": mime,
                "width": int(ii.get("width", 0) or 0),
                "height": int(ii.get("height", 0) or 0),
                "size": int(ii.get("size", 0) or 0),
                "license": lic,
                "artist": artist,
                "description": desc,
                "categories": "|".join(cats),
            })
        time.sleep(0.05)
    return records


def is_license_allowed(lic: str) -> bool:
    if not lic or DISALLOWED_LICENSE_RE.search(lic):
        return False
    return bool(ALLOWED_LICENSE_RE.match(lic.strip()))


def safe_extension(mime: str) -> str:
    if mime == "image/png":
        return ".png"
    if mime == "image/webp":
        return ".webp"
    return ".jpg"


def download_file(url: str, dest: Path) -> tuple[bool, str]:
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            if len(data) < 2048:
                return False, "file_too_small_bytes"
            dest.write_bytes(data)
            return True, ""
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 3:
                retry_after = e.headers.get("Retry-After") if e.headers else None
                wait_s = float(retry_after) if (retry_after and retry_after.isdigit()) else (2.5 * (attempt + 1))
                time.sleep(min(wait_s, 15.0))
                continue
            return False, f"http_{e.code}"
        except Exception as exc:
            if attempt < 3:
                time.sleep(1.0 * (attempt + 1))
                continue
            return False, f"error_{type(exc).__name__}"
    return False, "download_failed"


def write_manifests(manifest_rows: list[dict], skipped_rows: list[dict]) -> None:
    raw_manifest_path = MANIFESTS_DIR / "raw_download_metadata_v1.csv"
    with raw_manifest_path.open("w", encoding="utf-8-sig", newline="") as fh:
        fields = [
            "image_id",
            "relative_image_path",
            "food_label",
            "source_dataset",
            "original_source_url",
            "creator_or_attribution",
            "license",
            "download_date",
            "source_title",
            "source_description",
            "commons_categories",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(manifest_rows)

    skipped_path = REPORTS_DIR / "skipped_license_or_download_v1.csv"
    with skipped_path.open("w", encoding="utf-8-sig", newline="") as fh:
        fields = ["food_label", "title", "license", "original_source_url", "reason"]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(skipped_rows)


def main():
    download_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    manifest_rows = []
    skipped_rows = []

    for cfg in CATEGORY_CONFIG:
        label = cfg["food_label"]
        cat_raw_dir = RAW_DIR / label
        cat_raw_dir.mkdir(parents=True, exist_ok=True)

        seen_titles = set()
        ordered_titles = []

        for cat_title in cfg["commons_categories"]:
            for t in list_category_files(cat_title, limit=MAX_CANDIDATES_PER_CATEGORY):
                if t not in seen_titles:
                    seen_titles.add(t)
                    ordered_titles.append(t)

        if len(ordered_titles) < TARGET_PER_CATEGORY:
            for term in cfg["search_terms"]:
                for t in search_commons_files(term, limit=45):
                    if t not in seen_titles:
                        seen_titles.add(t)
                        ordered_titles.append(t)

        meta_list = fetch_file_metadata(ordered_titles[:MAX_CANDIDATES_PER_CATEGORY])

        # Prefer <= 3.5 MB originals first, then allow up to 8 MB if category needs more
        eligible = []
        oversized = []
        for meta in meta_list:
            lic = meta["license"]
            if not is_license_allowed(lic):
                skipped_rows.append({
                    "food_label": label,
                    "title": meta["title"],
                    "license": lic or "unknown",
                    "original_source_url": meta["descriptionurl"],
                    "reason": "disallowed_or_unverified_license",
                })
                continue
            if min(meta["width"], meta["height"]) < 100:
                skipped_rows.append({
                    "food_label": label,
                    "title": meta["title"],
                    "license": lic,
                    "original_source_url": meta["descriptionurl"],
                    "reason": f"source_too_small_{meta['width']}x{meta['height']}",
                })
                continue
            if meta["size"] > HARD_MAX_BYTES:
                skipped_rows.append({
                    "food_label": label,
                    "title": meta["title"],
                    "license": lic,
                    "original_source_url": meta["descriptionurl"],
                    "reason": f"source_too_large_{meta['size']}_bytes",
                })
                continue
            if meta["size"] <= PREFERRED_MAX_BYTES:
                eligible.append(meta)
            else:
                oversized.append(meta)

        to_download = (eligible + oversized)[:TARGET_PER_CATEGORY]

        downloaded_cnt = 0
        seq = 0
        for meta in to_download:
            seq += 1
            ext = safe_extension(meta["mime"])
            image_id = f"{label}_{seq:04d}"
            dest_path = cat_raw_dir / f"{image_id}{ext}"

            if dest_path.exists():
                ok, err_reason = True, ""
            else:
                ok, err_reason = download_file(meta["url"], dest_path)
                time.sleep(0.25)

            if not ok:
                skipped_rows.append({
                    "food_label": label,
                    "title": meta["title"],
                    "license": meta["license"],
                    "original_source_url": meta["descriptionurl"],
                    "reason": err_reason or "download_failed",
                })
                continue

            downloaded_cnt += 1
            manifest_rows.append({
                "image_id": image_id,
                "relative_image_path": dest_path.relative_to(V1_DIR).as_posix(),
                "food_label": label,
                "source_dataset": "Wikimedia Commons",
                "original_source_url": meta["descriptionurl"],
                "creator_or_attribution": meta["artist"] or "unknown",
                "license": meta["license"],
                "download_date": download_date,
                "source_title": meta["title"],
                "source_description": meta["description"][:300],
                "commons_categories": meta["categories"],
            })

        manifest_rows.sort(key=lambda r: r["image_id"])
        write_manifests(manifest_rows, skipped_rows)
        print(f"[{label}] candidates={len(meta_list)} eligible={len(to_download)} downloaded={downloaded_cnt}", flush=True)

    print(f"\nTotal downloaded: {len(manifest_rows)}", flush=True)
    print(f"Total skipped: {len(skipped_rows)}", flush=True)


if __name__ == "__main__":
    main()
