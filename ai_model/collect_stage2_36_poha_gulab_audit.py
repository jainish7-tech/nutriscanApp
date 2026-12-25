from __future__ import annotations

import json
import re
import socket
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
from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, WP_PHOTOS_API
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
S36_ROOT = DATASET_DIR.parent / "stage2_36_poha_gulab_jamun_audit"
IMG_DIR = S36_ROOT / "images"
CKPT_DIR = S36_ROOT / "_checkpoints"
SHEETS_DIR = S36_ROOT / "contact_sheets"

OUT_SOURCE_REG_CSV = S36_ROOT / "stage2_36_source_registry.csv"
OUT_MANIFEST_CSV = S36_ROOT / "stage2_36_candidate_manifest.csv"
OUT_LICENSE_CSV = S36_ROOT / "stage2_36_license_audit.csv"
OUT_QUALITY_CSV = S36_ROOT / "stage2_36_quality_report.csv"
OUT_DUPLICATE_CSV = S36_ROOT / "stage2_36_duplicate_report.csv"
OUT_COMPARISON_CSV = S36_ROOT / "stage2_36_class_comparison.csv"
OUT_REVIEW_CSV = S36_ROOT / "stage2_36_human_review_queue.csv"
OUT_REPORT_MD = S36_ROOT / "stage2_36_readiness_report.md"

USER_AGENT = "NutriScan-Stage2_36-AvailabilityAudit/1.0 (https://github.com/nutriscan; nutrition-research)"
HTTP_TIMEOUT_S = 10.0
DOWNLOAD_TIMEOUT_S = 12.0
MAX_RETRIES = 1
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MIN_IMAGE_BYTES = 10_000
MIN_RESOLUTION = 224
MIN_BLUR_SCORE = 45.0
MAX_ASPECT_RATIO = 3.0
NEAR_DUP_BITS = 8
SHEET_BATCH_SIZE = 12

PROPOSED_CONFIGS = [
    {
        "food_label": "poha",
        "display_name": "Poha",
        "replaces_existing": "kathi_roll",
        "candidate_cap": 90,
        "commons_categories": ["Category:Poha", "Category:Kanda_poha", "Category:Pohe", "Category:Flattened_rice"],
        "keywords": ["kanda poha", "batata poha", "aloo poha", "indori poha", "kande pohe", "poha indian", "avalakki", "poha"],
        "high_conf_re": re.compile(r"\b(?:kanda\s*poha|batata\s*poha|aloo\s*poha|indori\s*poha|kande\s*pohe|dadpe\s*poha|chura\s*matar|avalakki|flatt?ened\s+rice.*indian|poha.*breakfast|poha.*dish|poha.*snack)\b", re.I),
        "include_re": re.compile(r"(?:\bpoha\b|\bpohe\b|avalakki|chirer\s*polao|पोहा|पोहे|अवलक्की)", re.I),
        "exclude_re": re.compile(
            r"\b(?:poland|polish|silesia|czech|coat\s+of\s+arms|village|district|river|station|train|temple|church|portrait|politician|"
            r"jalebi\s+with\s+poha\s+poster|chivda\s+packet|raw\s+flakes|rice\s+mill|packaging|advertisement|newspaper|menu\s+card|thali)\b",
            re.I,
        ),
    },
    {
        "food_label": "gulab_jamun",
        "display_name": "Gulab Jamun",
        "replaces_existing": "kofta",
        "candidate_cap": 90,
        "commons_categories": ["Category:Gulab_jamun", "Category:Gulab_Jamun"],
        "keywords": ["gulab jamun", "kala jamun", "gulab jaamun", "gulab jamun indian sweet", "gulab jamun dessert"],
        "high_conf_re": re.compile(r"(?:gulab\s*jamun|gulab\s*jaamun|kala\s*jamun|pantua)", re.I),
        "include_re": re.compile(r"(?:gulab\s*jamun|gulab\s*jaamun|kala\s*jamun|pantua|गुलाब\s*जामुन)", re.I),
        "exclude_re": re.compile(
            r"\b(?:rasgulla\s+only|jalebi\s+only|ice\s+cream\s+cone|cake\s+only|thali|buffet|sweet\s+shop\s+exterior|"
            r"packaging|box\s+label|poster|menu\s+card|cartoon|clipart|illustration|diagram)\b",
            re.I,
        ),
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


def snapshot_tree(root: Path) -> tuple[int, int]:
    if not root.exists():
        return 0, 0
    files = [p for p in root.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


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


def http_get_json_bounded(url: str, source_name: str, errs: list[dict[str, str]], sleep_s: float = 0.45) -> tuple[dict | list | None, str]:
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


def query_commons_dish(cfg: dict, known_titles: set[str], errs: list[dict[str, str]], rate_state: dict[str, bool]) -> list[dict]:
    if rate_state.get("commons_429"):
        return []
    titles_kw: list[tuple[str, str]] = []
    for cat_t in cfg["commons_categories"]:
        if rate_state.get("commons_429"):
            break
        cmcontinue = None
        for _ in range(3):
            params = {"action": "query", "format": "json", "list": "categorymembers", "cmtitle": cat_t, "cmtype": "file", "cmlimit": 50}
            if cmcontinue:
                params["cmcontinue"] = cmcontinue
            d, st = http_get_json_bounded(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", "Wikimedia Commons", errs, sleep_s=0.75)
            if st == "HTTP_429":
                rate_state["commons_429"] = True
                break
            if not isinstance(d, dict):
                break
            for m in d.get("query", {}).get("categorymembers", []):
                if m.get("title"):
                    titles_kw.append((m["title"], cat_t))
            cmcontinue = (d.get("continue") or {}).get("cmcontinue")
            if not cmcontinue:
                break

    for kw in cfg["keywords"]:
        if rate_state.get("commons_429"):
            break
        expr = f'"{kw}"' if " " in kw.strip() else kw
        params = {"action": "query", "format": "json", "list": "search", "srsearch": f"filetype:bitmap {expr}", "srnamespace": 6, "srlimit": 50}
        d, st = http_get_json_bounded(f"{COMMONS_API}?{urllib.parse.urlencode(params)}", "Wikimedia Commons", errs, sleep_s=0.75)
        if st == "HTTP_429":
            rate_state["commons_429"] = True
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
        if rate_state.get("commons_429"):
            break
        batch = [t for t, _ in uniq[i : i + 20]]
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": "|".join(batch),
            "prop": "imageinfo|categories", "iiprop": "url|size|mime|extmetadata", "cllimit": 30,
        })
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", errs, sleep_s=0.75)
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
            raw_lu = strip_html((ext.get("LicenseUrl") or {}).get("value", ""))
            lic_url = resolve_license_url(lic, raw_lu)
            artist = strip_html((ext.get("Artist") or {}).get("value", ""))
            desc = strip_html((ext.get("ImageDescription") or {}).get("value", ""))
            cats = " | ".join(c.get("title", "").replace("Category:", "") for c in page.get("categories", []))
            out.append({
                "api_source": "Wikimedia Commons",
                "keyword_used": kw_map.get(title, cfg["food_label"]),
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


def query_openverse_dish(cfg: dict, errs: list[dict[str, str]], rate_state: dict[str, bool]) -> list[dict]:
    if rate_state.get("openverse_429"):
        return []
    out: list[dict] = []
    for kw in cfg["keywords"]:
        if rate_state.get("openverse_429"):
            break
        for page in range(1, 4):
            qs = urllib.parse.urlencode({"q": kw, "license": "cc0,pdm,by,by-sa", "page_size": 20, "page": page})
            data, st = http_get_json_bounded(f"{OPENVERSE_API}?{qs}", "Openverse", errs, sleep_s=0.45)
            if st == "HTTP_429":
                rate_state["openverse_429"] = True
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


def query_wp_dish(cfg: dict, errs: list[dict[str, str]]) -> list[dict]:
    out: list[dict] = []
    for kw in cfg["keywords"][:3]:
        qs = urllib.parse.urlencode({"search": kw, "per_page": 20, "page": 1, "_embed": 1})
        data, _st = http_get_json_bounded(f"{WP_PHOTOS_API}?{qs}", "WordPress Photo Directory", errs, sleep_s=0.4)
        if not isinstance(data, list) or not data:
            continue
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
                "title": strip_html((it.get("title") or {}).get("rendered", "")) or f"wp_{cfg['food_label']}_{it.get('id','')}",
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


def render_sheet(food_label: str, batch_idx: int, total_batches: int, items: list[dict], out_path: Path) -> None:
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
        f"NutriScan Stage 2.36 Audit  |  Proposed Class: {food_label}  |  Batch {batch_idx}/{total_batches} ({len(items)} images)",
        fill=(255, 255, 255),
        font=f_title,
    )
    draw.text(
        (margin, 42),
        "Audit Only — Strictly PENDING_HUMAN_REVIEW. Fill human_decision & reviewer_notes in stage2_36_human_review_queue.csv",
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
        draw.text((x0 + 8, y0 + 6), f"{slot_s}  [PENDING | {item['label_confidence']}]  {item['image_id']}"[:52], fill=(255, 255, 255), font=f_id)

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
        draw.text((x0 + 8, ly), f"Src: {item['original_page_url']}"[:60], fill=(75, 85, 99), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Verified: {item['license_verification_status']} | {item['quality_status']}"[:60], fill=(22, 128, 61), font=f_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def main() -> None:
    socket.setdefaulttimeout(HTTP_TIMEOUT_S)
    before_imm = collect_immutable_snapshot()
    v1_before = snapshot_tree(V1_ROOT)
    v2_before = snapshot_tree(V2_ROOT)
    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        if sha256_file(Path(p_str)).lower() != exp_h.lower():
            raise RuntimeError(f"Protected hash mismatch on {p_str}")

    S36_ROOT.mkdir(parents=True, exist_ok=True)
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    today = now_iso()[:10]

    reg_rows = [
        {
            "source_name": "Wikimedia Commons",
            "repository_url": "https://commons.wikimedia.org/",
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

    # Global dedup index across v1 AND v2 Samosa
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
        V2_ROOT / "samosa_collection_manifest.csv",
    ]:
        if p.exists():
            for r in read_csv_rows(p):
                reg_row(r, f"{p.name}:{r.get('filename', '')}")

    print(f"Stage 2.36 global dedup index (v1+v2): urls={len(known_urls)} titles={len(known_titles)} sha256={len(known_hashes)} dhashes={len(known_dhashes)}", flush=True)

    rate_state = {"commons_429": False, "openverse_429": False}
    manifest_rows: list[dict[str, str]] = []
    license_rows: list[dict[str, str]] = []
    quality_rows: list[dict[str, str]] = []
    duplicate_rows: list[dict[str, str]] = []
    api_errors: list[dict[str, str]] = []
    stats_by_cls: dict[str, dict] = {}

    for cfg in PROPOSED_CONFIGS:
        cat = cfg["food_label"]
        cap = cfg["candidate_cap"]
        cat_img_dir = IMG_DIR / cat
        cat_img_dir.mkdir(parents=True, exist_ok=True)
        ckpt_p = CKPT_DIR / f"{cat}.json"

        if ckpt_p.exists():
            ck = json.loads(ckpt_p.read_text(encoding="utf-8"))
            cm_rows = ck.get("manifest_rows", [])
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
            stats_by_cls[cat] = ck.get("stats", {})
            print(f"[{cat}] RESUMED completed checkpoint ({len(cm_rows)} eligible candidates)", flush=True)
            continue

        candidates: list[dict] = []
        seen_c: set[str] = set()

        def add_cand(c: dict) -> None:
            k = str(c.get("image_url") or c.get("source_url") or "")
            if k and k not in seen_c:
                seen_c.add(k)
                candidates.append(c)

        cat_errs: list[dict[str, str]] = []
        cm = query_commons_dish(cfg, known_titles, cat_errs, rate_state)
        for it in cm:
            add_cand(it)
        print(f"[{cat}] Wikimedia Commons candidates={len(cm)} (unique={len(candidates)})", flush=True)

        ov = query_openverse_dish(cfg, cat_errs, rate_state)
        for it in ov:
            add_cand(it)
        print(f"[{cat}] Openverse candidates={len(ov)} (unique={len(candidates)})", flush=True)

        wp = query_wp_dish(cfg, cat_errs)
        for it in wp:
            add_cand(it)
        print(f"[{cat}] WordPress candidates={len(wp)} (total unique discovered={len(candidates)})", flush=True)

        st_c = Counter()
        st_c["unique_urls_discovered"] = len(candidates)
        c_man: list[dict[str, str]] = []
        c_lic: list[dict[str, str]] = []
        c_qual: list[dict[str, str]] = []
        c_dup: list[dict[str, str]] = []
        serial = 0

        for idx, cand in enumerate(candidates, 1):
            if len(c_man) >= cap:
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
            dl_status = "NOT_DOWNLOADED"
            lbl_conf = "HIGH" if cfg["high_conf_re"].search(blob) else ("MEDIUM" if cfg["include_re"].search(blob) else "LOW")

            if page_url in known_urls or src_url in known_urls:
                ver_status, reason = "DUPLICATE_URL", "duplicate_url"
                st_c["exact_dups"] += 1
                c_dup.append({"food_label": cat, "title": title[:120], "url": src_url, "dup_type": "EXACT_URL", "matched_ref": page_url or src_url})
            elif norm_t in known_titles or (url_bn and url_bn in known_titles):
                ver_status, reason = "DUPLICATE_COMMONS_TITLE", "duplicate_title"
                st_c["exact_dups"] += 1
                c_dup.append({"food_label": cat, "title": title[:120], "url": src_url, "dup_type": "EXACT_COMMONS_TITLE", "matched_ref": norm_t})
            elif cand_fids & known_flickr_ids:
                ver_status, reason = "DUPLICATE_FLICKR_ID", "duplicate_flickr_id"
                st_c["exact_dups"] += 1
                c_dup.append({"food_label": cat, "title": title[:120], "url": src_url, "dup_type": "FLICKR_ID", "matched_ref": ",".join(sorted(cand_fids & known_flickr_ids))})
            elif creator and cand_ct in known_creator_titles:
                ver_status, reason = "DUPLICATE_CREATOR_TITLE", "duplicate_creator_title"
                st_c["exact_dups"] += 1
                c_dup.append({"food_label": cat, "title": title[:120], "url": src_url, "dup_type": "CREATOR_TITLE", "matched_ref": f"{cand_ct[0]}:{cand_ct[1]}"})
            elif SOCIAL_OR_UNVERIFIED_HOST_RE.search(src_url) or SOCIAL_OR_UNVERIFIED_HOST_RE.search(page_url):
                ver_status, reason = "EXCLUDED_UNVERIFIED_HOST", "social_or_stock_host"
                st_c["uncertain_lic"] += 1
            elif AI_OR_SYNTHETIC_RE.search(blob):
                ver_status, reason = "EXCLUDED_AI_SYNTHETIC", "ai_or_synthetic"
                st_c["rejected"] += 1
            elif not lic or DISALLOWED_LICENSE_RE.search(lic) or not ALLOWED_LICENSE_RE.search(lic):
                ver_status, reason = "UNCERTAIN_OR_DISALLOWED_LICENSE", "license_unclear_or_nc"
                st_c["uncertain_lic"] += 1
            elif not lic_url or not creator or creator.lower() in {"unknown", "anonymous", "n/a", "none"}:
                ver_status, reason = "UNCERTAIN_MISSING_ATTRIBUTION", "missing_creator_or_url"
                st_c["uncertain_lic"] += 1
            elif not src_url or not page_url or NON_PHOTO_TITLE_RE.search(title):
                ver_status, reason = "REJECTED_NON_PHOTO", "non_photo_or_missing_url"
                st_c["rejected"] += 1
            elif STRICT_REJECT_DESC_RE.search(blob) or EXTRA_ANTI_CONTAMINATION_RE.search(blob) or cfg["exclude_re"].search(blob):
                ver_status, reason = "REJECTED_IRRELEVANT_OR_MIXED", "excluded_dish_or_collage"
                st_c["rejected"] += 1
            elif not cfg["include_re"].search(blob):
                ver_status, reason = "UNCERTAIN_LABEL", "missing_target_dish_keyword"
                st_c["uncertain_label"] += 1
            elif cand.get("width") and cand.get("height") and min(int(cand["width"]), int(cand["height"])) < MIN_RESOLUTION:
                ver_status, reason = "REJECTED_LOW_RES_META", "low_resolution_metadata"
                st_c["rejected"] += 1
            else:
                ext = safe_extension(src_url)
                fname = f"{cat}_s236_{serial + 1:04d}{ext}"
                dest = cat_img_dir / fname
                ok_dl, dl_msg = download_bounded(src_url, dest)
                if not ok_dl:
                    dest.unlink(missing_ok=True)
                    dl_status = f"FAILED:{dl_msg}"
                    ver_status, reason = f"DOWNLOAD_FAILED:{dl_msg}", dl_msg
                    cat_errs.append({"source": api_src, "url": src_url[:220], "error": dl_msg})
                else:
                    dl_status = "DOWNLOADED"
                    st_c["downloaded"] += 1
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
                        st_c["rejected"] += 1
                        c_qual.append({"food_label": cat, "filename": fname, "url": src_url, "quality_status": "FAIL_CORRUPT", "dimensions": "", "blur_score": "", "duplicate_status": "N/A"})
                        w = 0

                    if w > 0:
                        aspect = max(w / max(1, h), h / max(1, w))
                        sh = sha256_file(dest)
                        fsize = dest.stat().st_size
                        if min(w, h) < MIN_RESOLUTION or aspect > MAX_ASPECT_RATIO or blur < MIN_BLUR_SCORE:
                            dest.unlink(missing_ok=True)
                            qf = "FAIL_LOW_RES" if min(w, h) < MIN_RESOLUTION else ("FAIL_ASPECT" if aspect > MAX_ASPECT_RATIO else "FAIL_BLUR")
                            ver_status, reason = f"REJECTED_{qf}", f"{w}x{h},blur={blur}"
                            st_c["rejected"] += 1
                            c_qual.append({"food_label": cat, "filename": fname, "url": src_url, "quality_status": qf, "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": "NOT_CHECKED_QUALITY_FAIL"})
                        elif sh in known_hashes:
                            dest.unlink(missing_ok=True)
                            ver_status, reason = "DUPLICATE_SHA256", known_hashes[sh]
                            st_c["exact_dups"] += 1
                            c_dup.append({"food_label": cat, "title": title[:120], "url": src_url, "dup_type": "EXACT_SHA256", "matched_ref": known_hashes[sh]})
                            c_qual.append({"food_label": cat, "filename": fname, "url": src_url, "quality_status": "PASS", "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": "FAIL_EXACT_SHA256"})
                        else:
                            near_ref = next((ref for kd, ref in known_dhashes if hamming_distance(dh, kd) <= NEAR_DUP_BITS), None)
                            if near_ref is not None:
                                dest.unlink(missing_ok=True)
                                ver_status, reason = "DUPLICATE_NEAR_DHASH", near_ref
                                st_c["near_dups"] += 1
                                c_dup.append({"food_label": cat, "title": title[:120], "url": src_url, "dup_type": "NEAR_DUP_LE8", "matched_ref": near_ref})
                                c_qual.append({"food_label": cat, "filename": fname, "url": src_url, "quality_status": "PASS", "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": f"FAIL_NEAR_DUP({near_ref})"})
                            else:
                                serial += 1
                                st_c["passed_quality"] += 1
                                st_c["passed_license"] += 1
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

                                rec_id = f"{cat}_s236_{serial:04d}"
                                ver_status, reason = "VERIFIED_COMMERCIAL_OPEN_LICENSE", "ok"
                                c_qual.append({"food_label": cat, "filename": fname, "url": src_url, "quality_status": "PASS", "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": "PASS_UNIQUE_GLOBAL"})
                                c_man.append({
                                    "image_id": rec_id,
                                    "food_label": cat,
                                    "label_confidence": lbl_conf,
                                    "filename": fname,
                                    "relative_path": f"images/{cat}/{fname}",
                                    "local_image_path": str(dest),
                                    "source_name": api_src,
                                    "keyword_used": kw_used,
                                    "original_title": title,
                                    "original_source_url": src_url,
                                    "original_page_url": page_url,
                                    "creator_or_attribution": creator,
                                    "license_name": lic,
                                    "license_url": lic_url,
                                    "attribution_requirements": attribution_note(lic, creator, page_url),
                                    "download_status": dl_status,
                                    "image_dimensions": f"{w}x{h}",
                                    "image_width": str(w),
                                    "image_height": str(h),
                                    "file_size_bytes": str(fsize),
                                    "sha256": sh,
                                    "dhash": f"{dh:016x}",
                                    "blur_score": str(blur),
                                    "quality_status": "PASS",
                                    "duplicate_status": "PASS_UNIQUE_GLOBAL",
                                    "license_verification_status": "VERIFIED_COMMERCIAL_OPEN_LICENSE",
                                    "collection_status": "PENDING_HUMAN_REVIEW",
                                })

            c_lic.append({
                "food_label": cat, "label_confidence": lbl_conf, "api_source": api_src,
                "keyword_used": kw_used, "title": title[:160], "original_source_url": src_url,
                "original_page_url": page_url, "creator_or_attribution": creator,
                "license_name": lic, "license_url": lic_url,
                "verification_result": ver_status, "reason": reason,
            })
            if idx % 25 == 0:
                print(f"[{cat}] eval={idx}/{len(candidates)} eligible_pending={len(c_man)}/{cap}", flush=True)

        st_c["eligible_candidates_for_review"] = len(c_man)
        stats_by_cls[cat] = dict(st_c)
        manifest_rows.extend(c_man)
        license_rows.extend(c_lic)
        quality_rows.extend(c_qual)
        duplicate_rows.extend(c_dup)
        api_errors.extend(cat_errs)

        ckpt_p.write_text(json.dumps({
            "stats": dict(st_c), "manifest_rows": c_man, "license_rows": c_lic,
            "quality_rows": c_qual, "duplicate_rows": c_dup, "api_errors": cat_errs,
            "recorded_at": now_iso(),
        }, indent=2), encoding="utf-8")
        print(f"[{cat}] DONE: {dict(st_c)}", flush=True)

    # Write Reports 1-5
    if manifest_rows:
        write_csv_rows(OUT_MANIFEST_CSV, list(manifest_rows[0].keys()), manifest_rows)
    write_csv_rows(
        OUT_LICENSE_CSV,
        ["food_label", "label_confidence", "api_source", "keyword_used", "title", "original_source_url", "original_page_url", "creator_or_attribution", "license_name", "license_url", "verification_result", "reason"],
        license_rows,
    )
    write_csv_rows(
        OUT_QUALITY_CSV,
        ["food_label", "filename", "url", "quality_status", "dimensions", "blur_score", "duplicate_status"],
        quality_rows,
    )
    write_csv_rows(
        OUT_DUPLICATE_CSV,
        ["food_label", "title", "url", "dup_type", "matched_ref"],
        duplicate_rows,
    )

    # Generate contact sheets & review queue CSV
    by_cat: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in manifest_rows:
        by_cat[r["food_label"]].append(r)

    review_rows: list[dict[str, str]] = []
    sheet_info: list[tuple[str, str, int]] = []
    for cfg in PROPOSED_CONFIGS:
        cat = cfg["food_label"]
        items = by_cat.get(cat, [])
        n_batches = max(1, (len(items) + SHEET_BATCH_SIZE - 1) // SHEET_BATCH_SIZE) if items else 0
        for b_idx in range(n_batches):
            batch = items[b_idx * SHEET_BATCH_SIZE : (b_idx + 1) * SHEET_BATCH_SIZE]
            sh_name = f"{cat}_s236_batch_{b_idx + 1:02d}.png"
            rel_sh = f"contact_sheets/{cat}/{sh_name}"
            for sl, it in enumerate(batch, 1):
                slot_s = f"{cat}_s236_batch_{b_idx + 1:02d} #{sl:02d}"
                it["contact_sheet_slot"] = slot_s
                review_rows.append({
                    "image_id": it["image_id"], "food_label": cat, "label_confidence": it["label_confidence"],
                    "filename": it["filename"], "collection_status": "PENDING_HUMAN_REVIEW",
                    "source_name": it["source_name"], "original_source_url": it["original_source_url"],
                    "original_page_url": it["original_page_url"], "creator_or_attribution": it["creator_or_attribution"],
                    "license_name": it["license_name"], "license_url": it["license_url"],
                    "attribution_requirements": it["attribution_requirements"], "image_dimensions": it["image_dimensions"],
                    "blur_score": it["blur_score"], "human_decision": "", "reviewer_notes": "",
                    "local_image_path": it["local_image_path"], "contact_sheet_file": rel_sh, "contact_sheet_slot": slot_s,
                })
            render_sheet(cat, b_idx + 1, n_batches, batch, SHEETS_DIR / cat / sh_name)
            sheet_info.append((cat, rel_sh, len(batch)))

    if review_rows:
        write_csv_rows(OUT_REVIEW_CSV, list(review_rows[0].keys()), review_rows)

    # Read current Kathi Roll & Kofta baseline + Stage 2.34 pending totals cleanly (read-only)
    s29 = {r["food_label"]: r for r in read_csv_rows(V1_ROOT / "stage2_29_training_readiness" / "stage2_29_per_class_readiness.csv")}
    s34 = Counter(r["food_label"] for r in read_csv_rows(V1_ROOT / "stage2_34_targeted_collection" / "stage2_34_collection_manifest.csv"))

    comp_rows: list[dict[str, str]] = []
    for cfg in PROPOSED_CONFIGS:
        prop = cfg["food_label"]
        ex = cfg["replaces_existing"]
        ex_keep = int(s29[ex]["final_eligible_keep_count"])
        ex_pend = int(s29[ex]["pending_count"]) + int(s34[ex])
        ex_max = ex_keep + ex_pend
        prop_st = stats_by_cls[prop]
        prop_elig = int(prop_st.get("eligible_candidates_for_review", 0))
        achievable_50 = prop_elig >= 55  # >=50 target + review safety margin
        improves = prop_elig > ex_max
        if prop_elig >= 70:
            rec = "RECOMMENDED"
        elif prop_elig >= 45:
            rec = "MORE_DATA_REQUIRED"
        else:
            rec = "NOT_RECOMMENDED"
        comp_rows.append({
            "proposed_class": prop,
            "proposed_display": cfg["display_name"],
            "compared_existing_class": ex,
            "existing_eligible_keep": str(ex_keep),
            "existing_pending_total": str(ex_pend),
            "existing_max_if_all_pending_kept": str(ex_max),
            "proposed_unique_urls_discovered": str(prop_st.get("unique_urls_discovered", 0)),
            "proposed_downloaded": str(prop_st.get("downloaded", 0)),
            "proposed_quality_passed": str(prop_st.get("passed_quality", 0)),
            "proposed_license_verified": str(prop_st.get("passed_license", 0)),
            "proposed_eligible_for_review_pending": str(prop_elig),
            "fifty_image_target_achievable": str(achievable_50),
            "improves_over_existing_total_pool": str(improves),
            "recommendation": rec,
        })

    write_csv_rows(OUT_COMPARISON_CSV, list(comp_rows[0].keys()), comp_rows)

    after_imm = collect_immutable_snapshot()
    v1_after = snapshot_tree(V1_ROOT)
    v2_after = snapshot_tree(V2_ROOT)
    preserved_ok = (before_imm == after_imm) and (v1_before == v1_after) and (v2_before == v2_after)

    md = [
        "# NutriScan Stage 2.36 — Poha & Gulab Jamun Availability Audit Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Audit Folder:** `{S36_ROOT}`",
        f"- **Existing v1 (`{v1_before[0]}` files) & v2 Samosa (`{v2_before[0]}` files) Untouched:** `{preserved_ok}`",
        "- **Protected Baseline SHA-256 Hashes:** `ALL 5 PASS`",
        "- **Auto-Approved Images:** `0` (all collected candidates remain `PENDING_HUMAN_REVIEW`; Kathi Roll and Kofta NOT replaced)",
        "",
        "## 1. Proposed Replacement Audit Summary",
        "",
        "| Proposed Dish | Replaces | Existing KEEP + Pending (Max) | Unique URLs Discovered | Downloaded | Quality Pass | License Verified | Eligible Candidates (PENDING) | Uncertain Labels | Uncertain Licenses | Exact / Near Dups | Rejected | >=50 Achievable | Recommendation |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for c_row in comp_rows:
        prop = c_row["proposed_class"]
        st = stats_by_cls[prop]
        md.append(
            f"| `{prop}` | `{c_row['compared_existing_class']}` | {c_row['existing_eligible_keep']}+{c_row['existing_pending_total']} ({c_row['existing_max_if_all_pending_kept']}) | "
            f"{st.get('unique_urls_discovered',0)} | {st.get('downloaded',0)} | {st.get('passed_quality',0)} | {st.get('passed_license',0)} | "
            f"**{c_row['proposed_eligible_for_review_pending']}** | {st.get('uncertain_label',0)} | {st.get('uncertain_lic',0)} | "
            f"{st.get('exact_dups',0)} / {st.get('near_dups',0)} | {st.get('rejected',0)} | {c_row['fifty_image_target_achievable']} | **{c_row['recommendation']}** |"
        )

    md.extend([
        "",
        "## 2. Contact Sheets Generated",
    ])
    for cat, sh_rel, cnt in sheet_info:
        md.append(f"- `{cat}`: `{sh_rel}` ({cnt} tiles)")

    OUT_REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nSTAGE2_36_AUDIT_OK total_pending={len(manifest_rows)} errors={len(api_errors)} preserved={preserved_ok}", flush=True)


if __name__ == "__main__":
    main()
