from __future__ import annotations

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
from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, S226_DIR, WP_PHOTOS_API
from collect_stage2_27_acquisition import OUT_S227_MANIFEST_CSV, S227_CKPT_DIR
from collect_stage2_34_targeted import (
    AI_OR_SYNTHETIC_RE,
    SOCIAL_OR_UNVERIFIED_HOST_RE,
    extract_flickr_ids,
    slug_title,
)
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


V1_ROOT = DATASET_DIR
V2_ROOT = DATASET_DIR.parent / "image_recognition_v2_15class_samosa"
SAMOSA_IMG_DIR = V2_ROOT / "images" / "samosa"
CKPT_DIR = V2_ROOT / "_checkpoints"
SHEETS_DIR = V2_ROOT / "contact_sheets" / "samosa"

OUT_MAPPING_CSV = V2_ROOT / "v2_15class_mapping.csv"
OUT_SPEC_MD = V2_ROOT / "v2_15class_specification.md"
OUT_SOURCE_REG_CSV = V2_ROOT / "samosa_source_registry.csv"
OUT_MANIFEST_CSV = V2_ROOT / "samosa_collection_manifest.csv"
OUT_LICENSE_CSV = V2_ROOT / "samosa_source_license_audit.csv"
OUT_QUALITY_DUP_CSV = V2_ROOT / "samosa_quality_and_duplicate_report.csv"
OUT_REVIEW_CSV = V2_ROOT / "samosa_human_review_queue.csv"
OUT_REPORT_MD = V2_ROOT / "stage2_35_samosa_replacement_report.md"

USER_AGENT = "NutriScan-Stage2_35-SamosaV2/1.0 (https://github.com/nutriscan; nutrition-research)"
HTTP_TIMEOUT_S = 10.0
DOWNLOAD_TIMEOUT_S = 12.0
MAX_RETRIES = 1
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MIN_IMAGE_BYTES = 10_000
MIN_RESOLUTION = 224
MIN_BLUR_SCORE = 45.0
MAX_ASPECT_RATIO = 3.0
NEAR_DUP_BITS = 8
CANDIDATE_CAP = 100  # target >= 70 new candidates (aim 100 buffer for review toward >= 50 KEEP)
SHEET_BATCH_SIZE = 12

SAMOSA_KEYWORDS = [
    "Indian samosa",
    "Aloo samosa",
    "Punjabi samosa",
    "Vegetable samosa",
    "Homemade samosa",
    "Samosa with chutney",
    "samosa",
]
COMMONS_CATEGORIES = [
    "Category:Samosas_of_India",
    "Category:Samosas",
    "Category:Aloo_samosa",
    "Category:Samosas_with_chutney",
]

SAMOSA_INCLUDE_RE = re.compile(r"(?:samosa|singhara|singara|shingara|somosa)", re.I)
SAMOSA_EXCLUDE_RE = re.compile(
    r"\b(?:somali|sambusa|sambousa|samboosa|brik|empanada|pastel|samosa\s+chaat|dahi\s+samosa|chole\s+samosa|"
    r"thali|buffet|banquet|signboard|restaurant\s+exterior|menu\s+card|map|flag|chart|diagram|vector|cartoon|clipart|screenshot)\b",
    re.I,
)

V2_15_CLASSES = [
    ("01", "biryani", "Biryani"),
    ("02", "chole_bhature", "Chole Bhature"),
    ("03", "samosa", "Samosa"),
    ("04", "dal", "Dal"),
    ("05", "dhokla", "Dhokla"),
    ("06", "dosa", "Dosa"),
    ("07", "jalebi", "Jalebi"),
    ("08", "kathi_roll", "Kathi Roll"),
    ("09", "kofta", "Kofta"),
    ("10", "naan", "Naan"),
    ("11", "pakora", "Pakora"),
    ("12", "paneer_dish", "Paneer Dish"),
    ("13", "pani_puri", "Pani Puri"),
    ("14", "pav_bhaji", "Pav Bhaji"),
    ("15", "vada_pav", "Vada Pav"),
]


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def snapshot_v1_tree() -> tuple[int, int]:
    """Read-only file count & cumulative size under image_recognition_v1 to verify 0 edits."""
    files = [p for p in V1_ROOT.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def http_get_json_bounded(url: str, source_name: str, errs: list[dict[str, str]], sleep_s: float = 0.4) -> tuple[dict | list | None, str]:
    time.sleep(sleep_s)
    for attempt in range(MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace")), "OK_200"
        except urllib.error.HTTPError as e:
            errs.append({"source": source_name, "url": url[:220], "error": f"HTTP_{e.code}"})
            return None, f"HTTP_{e.code}"
        except Exception as exc:
            if attempt < MAX_RETRIES:
                time.sleep(0.5)
                continue
            errs.append({"source": source_name, "url": url[:220], "error": type(exc).__name__})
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


def query_commons_samosa(known_titles: set[str], errs: list[dict[str, str]]) -> list[dict]:
    titles_kw: list[tuple[str, str]] = []
    rate_429 = False

    for cat_t in COMMONS_CATEGORIES:
        if rate_429:
            break
        cmcontinue = None
        for _pg in range(3):
            params = {
                "action": "query", "format": "json", "list": "categorymembers",
                "cmtitle": cat_t, "cmtype": "file", "cmlimit": 50,
            }
            if cmcontinue:
                params["cmcontinue"] = cmcontinue
            d, st = http_get_json_bounded(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", "Wikimedia Commons", errs, sleep_s=0.75)
            if st == "HTTP_429":
                rate_429 = True
                break
            if not isinstance(d, dict):
                break
            for m in d.get("query", {}).get("categorymembers", []):
                if m.get("title"):
                    titles_kw.append((m["title"], cat_t))
            cmcontinue = (d.get("continue") or {}).get("cmcontinue")
            if not cmcontinue:
                break

    for kw in SAMOSA_KEYWORDS:
        if rate_429:
            break
        expr = f'"{kw}"' if " " in kw.strip() else kw
        params = {
            "action": "query", "format": "json", "list": "search",
            "srsearch": f"filetype:bitmap {expr}", "srnamespace": 6, "srlimit": 50,
        }
        d, st = http_get_json_bounded(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", "Wikimedia Commons", errs, sleep_s=0.75)
        if st == "HTTP_429":
            rate_429 = True
            break
        if isinstance(d, dict):
            for h in d.get("query", {}).get("search", []):
                if h.get("title"):
                    titles_kw.append((h["title"], kw))

    uniq: list[tuple[str, str]] = []
    seen: set[str] = set()
    for t, kw in titles_kw:
        nk = normalize_commons_file_key(t)
        if nk in seen or nk in known_titles or NON_PHOTO_TITLE_RE.search(t):
            continue
        seen.add(nk)
        uniq.append((t, kw))

    kw_map = dict(uniq)
    out: list[dict] = []
    for i in range(0, len(uniq), 20):
        if rate_429:
            break
        batch = [t for t, _ in uniq[i : i + 20]]
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": "|".join(batch),
            "prop": "imageinfo|categories", "iiprop": "url|size|mime|extmetadata", "cllimit": 30,
        })
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", errs, sleep_s=0.75)
        if st == "HTTP_429":
            break
        if not isinstance(d, dict):
            continue
        for page in d.get("query", {}).get("pages", {}).values():
            ii = (page.get("imageinfo") or [{}])[0]
            ext = ii.get("extmetadata") or {}
            title = str(page.get("title") or "")
            lic = strip_html((ext.get("LicenseShortName") or {}).get("value", ""))
            raw_lu = strip_html((ext.get("LicenseUrl") or {}).get("value", ""))
            lic_url = resolve_license_url(lic, raw_lu)
            artist = strip_html((ext.get("Artist") or {}).get("value", ""))
            desc = strip_html((ext.get("ImageDescription") or {}).get("value", ""))
            cats = " | ".join(c.get("title", "").replace("Category:", "") for c in page.get("categories", []))
            out.append({
                "api_source": "Wikimedia Commons",
                "keyword_used": kw_map.get(title, "samosa"),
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


def query_openverse_samosa(errs: list[dict[str, str]]) -> list[dict]:
    out: list[dict] = []
    rate_429 = False
    for kw in SAMOSA_KEYWORDS:
        if rate_429:
            break
        for page in range(1, 4):
            qs = urllib.parse.urlencode({
                "q": kw, "license": "cc0,pdm,by,by-sa", "page_size": 20, "page": page,
            })
            data, st = http_get_json_bounded(f"{OPENVERSE_API}?{qs}", "Openverse", errs, sleep_s=0.45)
            if st == "HTTP_429":
                rate_429 = True
                print(f"[samosa] Openverse HTTP 429 on '{kw}' p{page}; halting Openverse queries.", flush=True)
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


def query_wp_samosa(errs: list[dict[str, str]]) -> list[dict]:
    out: list[dict] = []
    for kw in ["samosa"]:
        for page in range(1, 3):
            qs = urllib.parse.urlencode({"search": kw, "per_page": 20, "page": page, "_embed": 1})
            data, st = http_get_json_bounded(f"{WP_PHOTOS_API}?{qs}", "WordPress Photo Directory", errs, sleep_s=0.4)
            if not isinstance(data, list) or not data:
                break
            for it in data:
                emb = it.get("_embedded", {})
                authors = emb.get("author", [{}])
                creator = str((authors[0] or {}).get("name") or "").strip() if authors else ""
                media = emb.get("wp:featuredmedia", [{}])
                m0 = media[0] if media else {}
                src_u = str(m0.get("source_url") or "")
                md = m0.get("media_details") or {}
                out.append({
                    "api_source": "WordPress Photo Directory",
                    "keyword_used": kw,
                    "title": strip_html((it.get("title") or {}).get("rendered", "")) or f"wp_samosa_{it.get('id','')}",
                    "image_url": src_u,
                    "source_url": str(it.get("link") or ""),
                    "width": int(md.get("width") or 0),
                    "height": int(md.get("height") or 0),
                    "license": "CC0",
                    "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                    "creator": creator,
                    "description": strip_html((it.get("excerpt") or {}).get("rendered", "")),
                    "categories": "WordPress CC0 Photos",
                })
    return out


def render_samosa_sheet(batch_idx: int, total_batches: int, items: list[dict], out_path: Path) -> None:
    cols = 4
    tile_w, tile_h, margin, header_h = 430, 390, 20, 68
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
        f"NutriScan v2 (Stage 2.35) Human Review  |  Class: samosa  |  Batch {batch_idx}/{total_batches} ({len(items)} images)",
        fill=(255, 255, 255),
        font=f_title,
    )
    draw.text(
        (margin, 42),
        "All candidates strictly PENDING human review. Fill `human_decision` (KEEP / FLAG / REJECT) & `reviewer_notes` in samosa_human_review_queue.csv",
        fill=(185, 205, 225),
        font=f_sub,
    )

    for i, item in enumerate(items):
        r_idx, c_idx = i // cols, i % cols
        x0 = margin + c_idx * (tile_w + 14)
        y0 = header_h + margin + r_idx * (tile_h + 14)
        x1, y1 = x0 + tile_w, y0 + tile_h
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
        draw.text((x0 + 8, ly), f"Dim: {item['image_dimensions']} | Blur: {item['blur_score']} | Lic: {item['license_name']}"[:60], fill=(55, 65, 81), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Creator: {item['creator_or_attribution']}"[:60], fill=(75, 85, 99), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Page: {item['original_page_url']}"[:60], fill=(75, 85, 99), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Checks: {item['license_verification_result']} | {item['quality_result']}"[:60], fill=(22, 128, 61), font=f_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def main() -> None:
    socket.setdefaulttimeout(HTTP_TIMEOUT_S)
    before_imm = collect_immutable_snapshot()
    v1_snap_before = snapshot_v1_tree()
    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        if sha256_file(Path(p_str)).lower() != exp_h.lower():
            raise RuntimeError(f"Protected hash mismatch on {p_str}")

    V2_ROOT.mkdir(parents=True, exist_ok=True)
    SAMOSA_IMG_DIR.mkdir(parents=True, exist_ok=True)
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    today = now_iso()[:10]

    # Samosa source registry
    reg_rows = [
        {
            "source_name": "Wikimedia Commons (Category:Samosas_of_India & keyword search)",
            "repository_url": "https://commons.wikimedia.org/wiki/Category:Samosas_of_India",
            "api_endpoint": COMMONS_API,
            "authentication_requirement": "None",
            "search_method": "categorymembers + MediaWiki search + extmetadata",
            "supported_license_filters": "CC0, PD, CC BY, CC BY-SA (NC/ND excluded)",
            "project_suitability": "SUITABLE",
            "last_checked_date": today,
        },
        {
            "source_name": "Openverse",
            "repository_url": "https://openverse.org/",
            "api_endpoint": OPENVERSE_API,
            "authentication_requirement": "Optional OAuth2 (anonymous allowed with rate limit)",
            "search_method": "REST GET keyword queries filtered to cc0,pdm,by,by-sa",
            "supported_license_filters": "cc0, pdm, by, by-sa",
            "project_suitability": "SUITABLE",
            "last_checked_date": today,
        },
        {
            "source_name": "WordPress Photo Directory",
            "repository_url": "https://wordpress.org/photos/",
            "api_endpoint": WP_PHOTOS_API,
            "authentication_requirement": "None",
            "search_method": "WP REST JSON API (per-photo CC0)",
            "supported_license_filters": "CC0",
            "project_suitability": "SUITABLE",
            "last_checked_date": today,
        },
    ]
    write_csv_rows(OUT_SOURCE_REG_CSV, list(reg_rows[0].keys()), reg_rows)

    # Global dedup index across all of v1 (including Stage 2.34)
    known_urls: set[str] = set()
    known_titles: set[str] = set()
    known_flickr_ids: set[str] = set()
    known_creator_titles: set[tuple[str, str]] = set()
    known_hashes: dict[str, str] = {}
    known_dhashes: list[tuple[int, str]] = []

    def reg_row(r: dict[str, str], ref: str) -> None:
        cr = (r.get("creator_or_attribution") or "").strip().lower()
        for col in ("original_source_url", "source_url", "image_url", "image_download_url", "original_page_url"):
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
        for col in ("original_commons_filename", "original_title"):
            t = (r.get(col) or "").strip()
            if t:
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
        V1_ROOT / "finalized_v1" / "master_human_review_final_v1.csv",
        V1_ROOT / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
        OUT_SUPP_MANIFEST_CSV, OUT_V2_MANIFEST_CSV, OUT_V3_MANIFEST_CSV,
        OUT_V4_MANIFEST_CSV, OUT_V5_MANIFEST_CSV, OUT_S226_MANIFEST_CSV, OUT_S227_MANIFEST_CSV,
        V1_ROOT / "stage2_29_training_readiness" / "stage2_29_image_integrity_report.csv",
        V1_ROOT / "supplemental_dataset_api_v1" / "candidate_image_manifest_v1.csv",
        V1_ROOT / "stage2_34_targeted_collection" / "stage2_34_collection_manifest.csv",
    ]:
        if p.exists():
            for r in read_csv_rows(p):
                reg_row(r, f"{p.name}:{r.get('filename', '')}")

    print(f"Loaded v1 global dedup index: urls={len(known_urls)} titles={len(known_titles)} sha256={len(known_hashes)} dhashes={len(known_dhashes)}", flush=True)

    # Check Samosa checkpoint or collect
    ckpt_p = CKPT_DIR / "samosa.json"
    manifest_rows: list[dict[str, str]] = []
    license_rows: list[dict[str, str]] = []
    qual_dup_rows: list[dict[str, str]] = []
    api_errors: list[dict[str, str]] = []
    stats = Counter()

    if ckpt_p.exists():
        ck = json.loads(ckpt_p.read_text(encoding="utf-8"))
        manifest_rows = ck.get("manifest_rows", [])
        license_rows = ck.get("license_rows", [])
        qual_dup_rows = ck.get("qual_dup_rows", [])
        api_errors = ck.get("api_errors", [])
        stats.update(ck.get("stats", {}))
        print(f"[samosa] RESUMED completed checkpoint ({len(manifest_rows)} collected)", flush=True)
    else:
        candidates: list[dict] = []
        seen_c: set[str] = set()

        def add_cand(c: dict) -> None:
            k = str(c.get("image_url") or c.get("source_url") or "")
            if k and k not in seen_c:
                seen_c.add(k)
                candidates.append(c)

        cm_list = query_commons_samosa(known_titles, api_errors)
        for it in cm_list:
            add_cand(it)
        print(f"[samosa] Wikimedia Commons candidates={len(cm_list)} (unique={len(candidates)})", flush=True)

        ov_list = query_openverse_samosa(api_errors)
        for it in ov_list:
            add_cand(it)
        print(f"[samosa] Openverse candidates={len(ov_list)} (unique={len(candidates)})", flush=True)

        wp_list = query_wp_samosa(api_errors)
        for it in wp_list:
            add_cand(it)
        print(f"[samosa] WordPress candidates={len(wp_list)} (total discovered={len(candidates)})", flush=True)

        stats["discovered"] = len(candidates)
        serial = 0
        for idx, cand in enumerate(candidates, 1):
            if len(manifest_rows) >= CANDIDATE_CAP:
                break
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
            blob = f"{title} {desc} {cat_str} {page_url}"

            cand_fids = extract_flickr_ids(page_url) | extract_flickr_ids(src_url) | extract_flickr_ids(title)
            cand_ct = (creator.lower(), slug_title(title))
            norm_t = normalize_commons_file_key(title if title.startswith("File:") else f"File:{title}")
            url_bn = ""
            if "upload.wikimedia.org" in src_url:
                bn = urllib.parse.unquote(urllib.parse.urlparse(src_url).path.rsplit("/", 1)[-1])
                if bn:
                    url_bn = normalize_commons_file_key(f"File:{bn}")

            ver_status = "REJECTED"
            reason = ""
            if page_url in known_urls or src_url in known_urls:
                ver_status, reason = "DUPLICATE_URL", "duplicate_url"
                stats["exact_dups"] += 1
            elif norm_t in known_titles or (url_bn and url_bn in known_titles):
                ver_status, reason = "DUPLICATE_COMMONS_TITLE", "duplicate_title"
                stats["exact_dups"] += 1
            elif cand_fids & known_flickr_ids:
                ver_status, reason = "DUPLICATE_FLICKR_ID", "duplicate_flickr_id"
                stats["exact_dups"] += 1
            elif creator and cand_ct in known_creator_titles:
                ver_status, reason = "DUPLICATE_CREATOR_TITLE", "duplicate_creator_title"
                stats["exact_dups"] += 1
            elif SOCIAL_OR_UNVERIFIED_HOST_RE.search(src_url) or SOCIAL_OR_UNVERIFIED_HOST_RE.search(page_url):
                ver_status, reason = "EXCLUDED_UNVERIFIED_HOST", "social_or_stock_host"
                stats["uncertain_lic"] += 1
            elif AI_OR_SYNTHETIC_RE.search(blob):
                ver_status, reason = "EXCLUDED_AI_SYNTHETIC", "ai_or_synthetic"
                stats["rejected"] += 1
            elif not lic or DISALLOWED_LICENSE_RE.search(lic) or not ALLOWED_LICENSE_RE.search(lic):
                ver_status, reason = "UNCERTAIN_OR_DISALLOWED_LICENSE", "license_unclear_or_nc"
                stats["uncertain_lic"] += 1
            elif not lic_url or not creator or creator.lower() in {"unknown", "anonymous", "n/a", "none"}:
                ver_status, reason = "UNCERTAIN_MISSING_ATTRIBUTION", "missing_creator_or_url"
                stats["uncertain_lic"] += 1
            elif not src_url or not page_url or NON_PHOTO_TITLE_RE.search(title):
                ver_status, reason = "REJECTED_NON_PHOTO", "non_photo_or_missing_url"
                stats["rejected"] += 1
            elif STRICT_REJECT_DESC_RE.search(blob) or EXTRA_ANTI_CONTAMINATION_RE.search(blob) or SAMOSA_EXCLUDE_RE.search(blob):
                ver_status, reason = "REJECTED_NON_INDIAN_OR_MIXED", "excluded_dish_or_collage"
                stats["rejected"] += 1
            elif not SAMOSA_INCLUDE_RE.search(blob):
                ver_status, reason = "UNCERTAIN_LABEL", "missing_samosa_keyword"
                stats["uncertain_label"] += 1
            elif cand.get("width") and cand.get("height") and min(int(cand["width"]), int(cand["height"])) < MIN_RESOLUTION:
                ver_status, reason = "REJECTED_LOW_RES_META", "low_resolution_metadata"
                stats["rejected"] += 1
            else:
                ext = safe_extension(src_url)
                fname = f"samosa_v2_{serial + 1:04d}{ext}"
                dest = SAMOSA_IMG_DIR / fname
                ok_dl, dl_msg = download_bounded(src_url, dest)
                if not ok_dl:
                    dest.unlink(missing_ok=True)
                    ver_status, reason = f"DOWNLOAD_FAILED:{dl_msg}", dl_msg
                    api_errors.append({"source": api_src, "url": src_url[:220], "error": dl_msg})
                else:
                    stats["downloaded"] += 1
                    try:
                        with Image.open(dest) as im:
                            im.verify()
                        with Image.open(dest) as im:
                            rgb = ImageOps.exif_transpose(im).convert("RGB")
                            w, h = rgb.size
                            dh = compute_dhash(rgb)
                            blur = round(compute_blur_score(rgb), 2)
                    except Exception:
                        dest.unlink(missing_ok=True)
                        ver_status, reason = "REJECTED_CORRUPT", "unreadable_image"
                        stats["rejected"] += 1
                        qual_dup_rows.append({"filename": fname, "url": src_url, "quality": "FAIL_CORRUPT", "duplicate": "N/A", "dimensions": "", "blur_score": ""})
                        w = 0

                    if w > 0:
                        aspect = max(w / max(1, h), h / max(1, w))
                        sh = sha256_file(dest)
                        fsize = dest.stat().st_size
                        if min(w, h) < MIN_RESOLUTION or aspect > MAX_ASPECT_RATIO or blur < MIN_BLUR_SCORE:
                            dest.unlink(missing_ok=True)
                            qf = "FAIL_LOW_RES" if min(w, h) < MIN_RESOLUTION else ("FAIL_ASPECT" if aspect > MAX_ASPECT_RATIO else "FAIL_BLUR")
                            ver_status, reason = f"REJECTED_{qf}", f"{w}x{h},blur={blur}"
                            stats["rejected"] += 1
                            qual_dup_rows.append({"filename": fname, "url": src_url, "quality": qf, "duplicate": "N/A", "dimensions": f"{w}x{h}", "blur_score": str(blur)})
                        elif sh in known_hashes:
                            dest.unlink(missing_ok=True)
                            ver_status, reason = "DUPLICATE_SHA256", known_hashes[sh]
                            stats["exact_dups"] += 1
                            qual_dup_rows.append({"filename": fname, "url": src_url, "quality": "PASS", "duplicate": f"EXACT_SHA256({known_hashes[sh]})", "dimensions": f"{w}x{h}", "blur_score": str(blur)})
                        else:
                            near_ref = next((ref for kd, ref in known_dhashes if hamming_distance(dh, kd) <= NEAR_DUP_BITS), None)
                            if near_ref is not None:
                                dest.unlink(missing_ok=True)
                                ver_status, reason = "DUPLICATE_NEAR_DHASH", near_ref
                                stats["near_dups"] += 1
                                qual_dup_rows.append({"filename": fname, "url": src_url, "quality": "PASS", "duplicate": f"NEAR_DUP_LE8({near_ref})", "dimensions": f"{w}x{h}", "blur_score": str(blur)})
                            else:
                                serial += 1
                                stats["quality_and_license_passed"] += 1
                                known_hashes[sh] = str(dest)
                                known_dhashes.append((dh, str(dest)))
                                known_urls.add(src_url)
                                known_urls.add(page_url)
                                known_titles.add(norm_t)
                                if url_bn:
                                    known_titles.add(url_bn)
                                known_flickr_ids.update(cand_fids)
                                if creator:
                                    known_creator_titles.add(cand_ct)

                                rec_id = f"samosa_v2_{serial:04d}"
                                ver_status, reason = "VERIFIED_COMMERCIAL_OPEN_LICENSE", "ok"
                                qual_dup_rows.append({"filename": fname, "url": src_url, "quality": "PASS", "duplicate": "PASS_UNIQUE", "dimensions": f"{w}x{h}", "blur_score": str(blur)})
                                manifest_rows.append({
                                    "image_id": rec_id,
                                    "food_label": "samosa",
                                    "filename": fname,
                                    "relative_path": f"images/samosa/{fname}",
                                    "local_image_path": str(dest),
                                    "source_name": api_src,
                                    "keyword_used": kw_used,
                                    "original_title": title,
                                    "original_source_url": src_url,
                                    "original_page_url": page_url,
                                    "creator_or_attribution": creator,
                                    "license_name": lic,
                                    "license_url": lic_url,
                                    "attribution_text": attribution_note(lic, creator, page_url),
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

            license_rows.append({
                "food_label": "samosa", "api_source": api_src, "keyword_used": kw_used,
                "title": title[:160], "original_source_url": src_url, "original_page_url": page_url,
                "creator_or_attribution": creator, "license_name": lic, "license_url": lic_url,
                "verification_result": ver_status, "reason": reason,
            })
            if idx % 25 == 0:
                print(f"[samosa] eval={idx}/{len(candidates)} pending_collected={len(manifest_rows)}/{CANDIDATE_CAP}", flush=True)

        ckpt_p.write_text(json.dumps({
            "status": "COMPLETED",
            "stats": dict(stats),
            "manifest_rows": manifest_rows,
            "license_rows": license_rows,
            "qual_dup_rows": qual_dup_rows,
            "api_errors": api_errors,
            "recorded_at": now_iso(),
        }, indent=2), encoding="utf-8")

    # Write collection manifests & reports
    write_csv_rows(OUT_MANIFEST_CSV, list(manifest_rows[0].keys()), manifest_rows)
    write_csv_rows(OUT_LICENSE_CSV, list(license_rows[0].keys()), license_rows)
    write_csv_rows(OUT_QUALITY_DUP_CSV, list(qual_dup_rows[0].keys()), qual_dup_rows)

    # Generate Samosa human-review queue + contact sheets
    review_rows: list[dict[str, str]] = []
    n_batches = max(1, (len(manifest_rows) + SHEET_BATCH_SIZE - 1) // SHEET_BATCH_SIZE)
    for b_idx in range(n_batches):
        batch = manifest_rows[b_idx * SHEET_BATCH_SIZE : (b_idx + 1) * SHEET_BATCH_SIZE]
        sh_name = f"samosa_v2_batch_{b_idx + 1:02d}.png"
        rel_sh = f"contact_sheets/samosa/{sh_name}"
        for sl, it in enumerate(batch, 1):
            slot_s = f"samosa_v2_batch_{b_idx + 1:02d} #{sl:02d}"
            it["contact_sheet_slot"] = slot_s
            review_rows.append({
                "image_id": it["image_id"],
                "food_label": "samosa",
                "filename": it["filename"],
                "collection_status": "PENDING_HUMAN_REVIEW",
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
                "contact_sheet_slot": slot_s,
            })
        render_samosa_sheet(b_idx + 1, n_batches, batch, SHEETS_DIR / sh_name)

    write_csv_rows(OUT_REVIEW_CSV, list(review_rows[0].keys()), review_rows)

    # Read Stage 2.29 + Stage 2.34 counts (strictly read-only) to build v2 15-class mapping & spec
    s29_rows = {r["food_label"]: r for r in read_csv_rows(V1_ROOT / "stage2_29_training_readiness" / "stage2_29_per_class_readiness.csv")}
    s34_rows = Counter(r["food_label"] for r in read_csv_rows(V1_ROOT / "stage2_34_targeted_collection" / "stage2_34_collection_manifest.csv"))

    mapping_rows: list[dict[str, str]] = []
    for idx_s, slug, disp in V2_15_CLASSES:
        if slug == "samosa":
            mapping_rows.append({
                "class_id": idx_s,
                "class_slug": "samosa",
                "display_name": "Samosa",
                "v2_status": "NEW_REPLACEMENT_CLASS (replaces dabeli)",
                "source_location": str(SAMOSA_IMG_DIR),
                "verified_eligible_keep": "0",
                "pending_human_review": str(len(manifest_rows)),
                "shortage_to_50_keep": "50",
            })
        else:
            r29 = s29_rows[slug]
            elig = int(r29["final_eligible_keep_count"])
            pend = int(r29["pending_count"]) + int(s34_rows[slug])
            mapping_rows.append({
                "class_id": idx_s,
                "class_slug": slug,
                "display_name": disp,
                "v2_status": "RETAINED_FROM_V1_READ_ONLY",
                "source_location": str(V1_ROOT),
                "verified_eligible_keep": str(elig),
                "pending_human_review": str(pend),
                "shortage_to_50_keep": str(max(0, 50 - elig)),
            })
    # Archived historical class row
    dabeli_29 = s29_rows["dabeli"]
    mapping_rows.append({
        "class_id": "ARCHIVED",
        "class_slug": "dabeli",
        "display_name": "Dabeli",
        "v2_status": "ARCHIVED_EXCLUDED_FROM_V2 (preserved intact in v1)",
        "source_location": str(V1_ROOT),
        "verified_eligible_keep": dabeli_29["final_eligible_keep_count"],
        "pending_human_review": dabeli_29["pending_count"],
        "shortage_to_50_keep": dabeli_29["shortage_to_50_keep"],
    })
    write_csv_rows(OUT_MAPPING_CSV, list(mapping_rows[0].keys()), mapping_rows)

    spec_lines = [
        "# NutriScan `image_recognition_v2_15class_samosa` — Updated 15-Class Specification",
        "",
        f"- **Created at:** `{now_iso()}`",
        f"- **Version Workspace:** `{V2_ROOT}`",
        f"- **V1 Preservation:** `image_recognition_v1` preserved completely untouched (`dabeli` kept archived in v1 as excluded historical class; zero files deleted or altered).",
        "- **Training / Splitting Status:** `NOT_STARTED` (awaiting human review of new `samosa` candidates and remaining v1 pending queues).",
        "",
        "## Updated 15-Class Lineup",
        "",
        "| ID | Class Slug | Display Name | V2 Status | Verified Eligible KEEP | Pending Review | Short to 50 KEEP |",
        "|---|---|---|---|---:|---:|---:|",
    ]
    for mr in mapping_rows:
        spec_lines.append(
            f"| `{mr['class_id']}` | `{mr['class_slug']}` | {mr['display_name']} | `{mr['v2_status']}` | {mr['verified_eligible_keep']} | {mr['pending_human_review']} | {mr['shortage_to_50_keep']} |"
        )
    OUT_SPEC_MD.write_text("\n".join(spec_lines) + "\n", encoding="utf-8")

    # Verify v1 immutability + protected hashes
    after_imm = collect_immutable_snapshot()
    v1_snap_after = snapshot_v1_tree()
    v1_untouched = (before_imm == after_imm) and (v1_snap_before == v1_snap_after)

    src_counts = Counter(r["source_name"] for r in manifest_rows)
    rep_lines = [
        "# NutriScan Stage 2.35 — Replace Dabeli with Samosa Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **V2 Workspace:** `{V2_ROOT}`",
        f"- **V1 Workspace (`image_recognition_v1` + Dabeli) Untouched:** `{v1_untouched}` (`v1_files_before={v1_snap_before[0]}`, `v1_files_after={v1_snap_after[0]}`)",
        "- **Protected Baseline SHA-256 Hashes:** `ALL 5 PASS`",
        "",
        "## Samosa Data Collection Metrics",
        f"- **Samosa Search Results Discovered (unique URLs across Commons + Openverse + WordPress):** `{stats['discovered']}`",
        f"- **Unique Samosa Images Downloaded:** `{stats['downloaded']}`",
        f"- **Quality-Passing Samosa Images (`>=224px`, blur `>=45`, readable):** `{stats['quality_and_license_passed']}`",
        f"- **Individually License-Verified Images (`CC0` / `CC BY` / `CC BY-SA`):** `{stats['quality_and_license_passed']}`",
        f"- **Duplicates Skipped:** `exact={stats['exact_dups']}`, `near_dhash_le8={stats['near_dups']}`",
        f"- **Rejected / Uncertain:** `rejected={stats['rejected']}`, `uncertain_label={stats['uncertain_label']}`, `uncertain_license={stats['uncertain_lic']}`",
        f"- **API / Download Errors Logged:** `{len(api_errors)}`",
        f"- **Sources Breakdown (Pending Samosa):** `{dict(src_counts)}`",
        f"- **Pending Human-Review Count (`samosa`):** **`{len(manifest_rows)}`** (Target `>= 70` reached: `{len(manifest_rows) >= 70}`)",
        f"- **Verified Human `KEEP` Count (`samosa`):** **`0`** (strictly `PENDING`; remaining shortage against `50` `KEEP` gate = **`50`** until human review)",
        f"- **Contact Sheets Generated:** `{n_batches}` sheets in `{SHEETS_DIR}`",
    ]
    OUT_REPORT_MD.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")
    print(f"\nSTAGE2_35_SAMOSA_OK pending={len(manifest_rows)} discovered={stats['discovered']} downloaded={stats['downloaded']} sheets={n_batches} v1_untouched={v1_untouched}", flush=True)


if __name__ == "__main__":
    main()
