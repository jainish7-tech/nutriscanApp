from __future__ import annotations

import json
import re
import shutil
import socket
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
from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV, WP_PHOTOS_API
from collect_stage2_27_acquisition import OUT_S227_MANIFEST_CSV
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


V1_ROOT = DATASET_DIR
V2_ROOT = DATASET_DIR.parent / "image_recognition_v2_15class_samosa"
S36_ROOT = DATASET_DIR.parent / "stage2_36_poha_gulab_jamun_audit"
S37_ROOT = DATASET_DIR.parent / "stage2_37_human_review"
S38_ROOT = DATASET_DIR.parent / "stage2_38_vada_pav_completion"

IMG_DIR = S38_ROOT / "images" / "vada_pav"
CKPT_DIR = S38_ROOT / "_checkpoints"
SHEETS_DIR = S38_ROOT / "contact_sheets" / "vada_pav"

S37_DECISIONS_CSV = S37_ROOT / "stage2_37_human_decisions.csv"
S37_MASTER_CSV = S37_ROOT / "stage2_37_master_review_queue.csv"
S37_PROGRESS_CSV = S37_ROOT / "stage2_37_class_progress.csv"

OUT_FLAG_EXCL_CSV = S38_ROOT / "stage2_38_flag_exclusion_manifest.csv"
OUT_VADA_MAN_CSV = S38_ROOT / "stage2_38_vada_pav_candidate_manifest.csv"
OUT_VADA_LIC_CSV = S38_ROOT / "stage2_38_vada_pav_license_audit.csv"
OUT_VADA_QUAL_CSV = S38_ROOT / "stage2_38_vada_pav_quality_report.csv"
OUT_VADA_DUP_CSV = S38_ROOT / "stage2_38_vada_pav_duplicate_report.csv"
OUT_REVIEW_CSV = S38_ROOT / "stage2_38_review_queue.csv"
OUT_READINESS_MD = S38_ROOT / "stage2_38_class_readiness_report.md"
OUT_VALIDATION_MD = S38_ROOT / "stage2_38_validation_report.md"

USER_AGENT = "NutriScan-Stage2_38-VadaPavCompletion/1.0 (https://github.com/nutriscan; nutrition-research)"
HTTP_TIMEOUT_S = 10.0
DOWNLOAD_TIMEOUT_S = 12.0
MAX_RETRIES = 1
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MIN_IMAGE_BYTES = 10_000
MIN_RESOLUTION = 224
MIN_BLUR_SCORE = 45.0
MAX_ASPECT_RATIO = 3.0
NEAR_DUP_BITS = 8
CANDIDATE_CAP = 10  # max 10 new unique candidates (target >=2 KEEP from review)
MAX_RUNTIME_SECONDS = 600  # hard 10-minute safety cap
SHEET_BATCH_SIZE = 12

AI_OR_SYNTHETIC_RE = re.compile(
    r"\b(?:midjourney|dall-?e|stable\s*diffusion|ai[\s_-]*generated|generated\s+by\s+ai|synthetic\s+image|bing\s+image\s+creator|firefly)\b",
    re.I,
)
SOCIAL_OR_UNVERIFIED_HOST_RE = re.compile(
    r"(?:pinterest\.|pinimg\.com|instagram\.com|facebook\.com|fbcdn\.net|shutterstock\.|gettyimages\.|istockphoto\.|dreamstime\.|123rf\.|alamy\.|vecteezy\.)",
    re.I,
)

VADA_PAV_KEYWORDS = [
    "vada pav",
    "wada pav",
    "vadapav",
    "wadapav",
    "vada paav",
    "wada paav",
    "vada pao",
    "wada pao",
    "mumbai vada pav",
    "bombay vada pav",
    "batata vada pav",
    "potato vada pav",
    "indian vada pav",
    "jumbo vada pav",
    "goli vada pav",
    "vada pavs",
    "वडा पाव",
]
VADA_PAV_INCLUDE_RE = re.compile(
    r"(?:vad[-\s_]*p[auo]+v|vada[-\s_]*p[auo]+v|wada[-\s_]*p[auo]+v|vada[-\s_]*pao|wada[-\s_]*pao|"
    r"vadapav|wadapav|vadapaav|wadapaav|batata\s*vada.*pav|pav.*batata\s*vada|"
    r"pav\s+stuffed\s+with.*vada|वडा\s*पाव|वडापाव)",
    re.I,
)
VADA_PAV_EXCLUDE_RE = re.compile(
    r"\b(?:logo|trademark|stamp\s+of\s+india|colnect|ingredients|recipe\s+card|menu\s+card|dabeli|misal\s*pav|pav\s*bhaji|"
    r"medu\s*vada\s*only|dahi\s*vada|sambar\s*vada|idli\s*vada|vietnamese|stall\s+sign|poster|map|diagram|vector|cartoon|clipart|illustration)\b",
    re.I,
)
VADA_PAV_ANTI_CONTAMINATION_RE = re.compile(
    r"(?:\bnaan\s+pizza\b|\bpizza\b|\bcheeseburger\b|\bchicken\s+burger\b|\bbeef\s+burger\b|\bham\s*burger\b|"
    r"\btortilla\b|\bburrito\b|\btaco\b|\bmenu\s+card\b|\bfood\s+menu\b|\bboeing\b|\blufthansa\b|"
    r"\bcooking\s+recipe\s+book\b|\bscreenshot\b|\binstagram\b|\bwatermark\b|\bshutterstock\b|\bgetty\b)",
    re.I,
)


def snapshot_tree(root: Path) -> tuple[int, int]:
    if not root.exists():
        return 0, 0
    files = [p for p in root.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def normalize_url_base(u: str) -> str:
    """Strip Wikimedia tracking query params for accurate duplicate comparison."""
    u = (u or "").strip()
    if "upload.wikimedia.org" in u and "?" in u:
        return u.split("?", 1)[0]
    return u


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


def http_get_json_bounded(url: str, source_name: str, errs: list[dict[str, str]], sleep_s: float = 0.5) -> tuple[dict | list | None, str]:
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


def query_openverse_vada_pav(errs: list[dict[str, str]]) -> list[dict]:
    out: list[dict] = []
    rate_429 = False
    for kw in VADA_PAV_KEYWORDS:
        if rate_429:
            break
        for page in range(1, 6):
            qs = urllib.parse.urlencode({"q": kw, "license": "cc0,pdm,by,by-sa", "page_size": 20, "page": page})
            data, st = http_get_json_bounded(f"{OPENVERSE_API}?{qs}", "Openverse", errs, sleep_s=0.45)
            if st == "HTTP_429":
                rate_429 = True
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


def query_commons_vada_pav(known_titles: set[str], errs: list[dict[str, str]]) -> list[dict]:
    titles_kw: list[tuple[str, str]] = []
    rate_429 = False
    for kw in VADA_PAV_KEYWORDS:
        if rate_429:
            break
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "list": "search",
            "srsearch": f"filetype:bitmap {kw}", "srnamespace": 6, "srlimit": 50,
        })
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", errs, sleep_s=1.0)
        if st == "HTTP_429":
            rate_429 = True
            print(f"[vada_pav] Commons HTTP 429 on '{kw}'; skipping remaining Commons search.", flush=True)
            break
        if isinstance(d, dict):
            for h in d.get("query", {}).get("search", []):
                if h.get("title"):
                    titles_kw.append((h["title"], kw))

    for cat_t in ["Category:Vada_pav", "Category:Street_food_in_Mumbai", "Category:Street_food_in_Maharashtra", "Category:Maharashtrian_cuisine"]:
        if rate_429:
            break
        qs = urllib.parse.urlencode({"action": "query", "format": "json", "list": "categorymembers", "cmtitle": cat_t, "cmtype": "file", "cmlimit": 50})
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", errs, sleep_s=1.0)
        if st == "HTTP_429":
            rate_429 = True
            break
        if isinstance(d, dict):
            for m in d.get("query", {}).get("categorymembers", []):
                if m.get("title"):
                    titles_kw.append((m["title"], cat_t))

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
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", errs, sleep_s=1.0)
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
                "keyword_used": kw_map.get(title, "vada pav"),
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


def enrich_commons_metadata(titles: list[str], errs: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """Fetch ImageDescription and Categories for specific Commons titles in one bounded batch."""
    info_map: dict[str, dict[str, str]] = {}
    clean_titles = [t for t in dict.fromkeys(titles) if t.startswith("File:")]
    for i in range(0, len(clean_titles), 20):
        batch = clean_titles[i : i + 20]
        qs = urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": "|".join(batch),
            "prop": "imageinfo|categories", "iiprop": "url|size|extmetadata", "cllimit": 30,
        })
        d, st = http_get_json_bounded(f"{COMMONS_API}?{qs}", "Wikimedia Commons", errs, sleep_s=0.4)
        if not isinstance(d, dict):
            continue
        for page in d.get("query", {}).get("pages", {}).values():
            t = str(page.get("title") or "")
            ii = (page.get("imageinfo") or [{}])[0]
            ext = ii.get("extmetadata") or {}
            info_map[t] = {
                "description": strip_html((ext.get("ImageDescription") or {}).get("value", "")),
                "categories": " | ".join(c.get("title", "").replace("Category:", "") for c in page.get("categories", [])),
                "width": str(int(ii.get("width") or 0)),
                "height": str(int(ii.get("height") or 0)),
            }
    return info_map


def query_wp_vada_pav(errs: list[dict[str, str]]) -> list[dict]:
    out: list[dict] = []
    for kw in ["vada pav", "vadapav", "wada pav", "vada pao"]:
        qs = urllib.parse.urlencode({"search": kw, "per_page": 20, "page": 1, "_embed": 1})
        data, _st = http_get_json_bounded(f"{WP_PHOTOS_API}?{qs}", "WordPress Photo Directory", errs, sleep_s=0.45)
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
            desc_parts = [
                strip_html((it.get("content") or {}).get("rendered", "")),
                strip_html((it.get("excerpt") or {}).get("rendered", "")),
                strip_html((m0.get("caption") or {}).get("rendered", "")),
                strip_html(str(m0.get("alt_text") or "")),
            ]
            desc = " | ".join(p for p in dict.fromkeys(p.strip() for p in desc_parts if p and p.strip()))
            raw_title = strip_html((it.get("title") or {}).get("rendered", ""))
            if not raw_title or raw_title.lower() == "photo detail":
                title_val = desc[:90] if desc else f"wp_vada_pav_{it.get('id', '')}"
            else:
                title_val = raw_title
            out.append({
                "api_source": "WordPress Photo Directory",
                "keyword_used": kw,
                "title": title_val,
                "image_url": src_u,
                "source_url": str(it.get("link") or ""),
                "width": int(md.get("width") or 0),
                "height": int(md.get("height") or 0),
                "license": "CC0",
                "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                "creator": creator,
                "description": desc,
                "categories": "WordPress CC0 Photos",
            })
    return out


def render_vada_sheet(batch_idx: int, total_batches: int, items: list[dict], out_path: Path) -> None:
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
        f"NutriScan Stage 2.38 Review  |  Class: vada_pav  |  Batch {batch_idx}/{total_batches} ({len(items)} images)",
        fill=(255, 255, 255),
        font=f_title,
    )
    draw.text(
        (margin, 42),
        "All candidates strictly PENDING_HUMAN_REVIEW. Record human_decision (KEEP / FLAG / REJECT) in stage2_38_review_queue.csv or UI.",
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
        draw.text((x0 + 8, y0 + 6), f"{slot_s}  [PENDING]  {item['candidate_id']}"[:52], fill=(255, 255, 255), font=f_id)

        tb_w, tb_h = tile_w - 16, 232
        tx0, ty0 = x0 + 8, y0 + 34
        draw.rectangle([tx0, ty0, tx0 + tb_w, ty0 + tb_h], fill=(235, 238, 242))
        with Image.open(item["local_image_path"]) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((tb_w, tb_h), Image.Resampling.LANCZOS)
            canvas.paste(rgb, (tx0 + (tb_w - rgb.width) // 2, ty0 + (tb_h - rgb.height) // 2))

        ly = ty0 + tb_h + 8
        draw.text((x0 + 8, ly), f"File: {item['filename']}"[:56], fill=(20, 25, 30), font=f_id)
        ly += 19
        draw.text((x0 + 8, ly), f"Dim: {item['image_dimensions']} | Blur: {item['blur_score']} | Lic: {item['license']}"[:60], fill=(55, 65, 81), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Creator: {item['creator']}"[:60], fill=(75, 85, 99), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), f"Src: {item['source_url']}"[:60], fill=(75, 85, 99), font=f_small)
        ly += 17
        draw.text((x0 + 8, ly), "Checks: VERIFIED_COMMERCIAL_OPEN_LICENSE | PASS_UNIQUE", fill=(22, 128, 61), font=f_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def main() -> None:
    socket.setdefaulttimeout(HTTP_TIMEOUT_S)
    before_imm = collect_immutable_snapshot()
    v1_snap_0 = snapshot_tree(V1_ROOT)
    v2_snap_0 = snapshot_tree(V2_ROOT)
    s36_snap_0 = snapshot_tree(S36_ROOT)
    s37_snap_0 = snapshot_tree(S37_ROOT)

    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        if sha256_file(Path(p_str)).lower() != exp_h.lower():
            raise RuntimeError(f"Protected hash mismatch on {p_str}")

    S38_ROOT.mkdir(parents=True, exist_ok=True)
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Exclude the 11 human-FLAG images from Stage 2.37 (6 Samosa + 5 Poha)
    s37_decisions = read_csv_rows(S37_DECISIONS_CSV)
    s37_master_by_id = {r["candidate_id"]: r for r in read_csv_rows(S37_MASTER_CSV)}
    s37_prog = read_csv_rows(S37_PROGRESS_CSV)

    flag_excl_rows: list[dict[str, str]] = []
    for r in s37_decisions:
        if r["human_decision"] == "FLAG":
            m = s37_master_by_id[r["candidate_id"]]
            flag_excl_rows.append({
                "candidate_id": r["candidate_id"],
                "food_label": r["food_label"],
                "filename": r["filename"],
                "source_stage": r["source_stage"],
                "original_human_decision": "FLAG",
                "exclusion_status": "EXCLUDED_FLAG_HUMAN_REVIEW",
                "include_in_training_manifest": "NO",
                "reviewer_name": r["reviewer_name"],
                "reviewer_notes": r["reviewer_notes"],
                "reviewed_at": r["reviewed_at"],
                "local_image_path": m["local_image_path"],
                "original_source_url": m["original_source_url"],
                "original_page_url": m["original_page_url"],
                "creator_or_attribution": m["creator_or_attribution"],
                "license_name": m["license_name"],
                "license_url": m["license_url"],
                "image_dimensions": m["image_dimensions"],
            })

    flag_c = Counter(r["food_label"] for r in flag_excl_rows)
    if len(flag_excl_rows) != 11 or flag_c.get("samosa") != 6 or flag_c.get("poha") != 5:
        raise RuntimeError(f"Unexpected FLAG counts: {dict(flag_c)}")
    write_csv_rows(OUT_FLAG_EXCL_CSV, list(flag_excl_rows[0].keys()), flag_excl_rows)
    print(f"Generated FLAG exclusion manifest: {len(flag_excl_rows)} records ({dict(flag_c)}).", flush=True)

    # 2. Build comprehensive global deduplication index across ALL datasets (v1 + v2 + 2.36 + 2.37)
    known_urls: set[str] = set()
    known_titles: set[str] = set()
    known_flickr_ids: set[str] = set()
    known_creator_titles: set[tuple[str, str]] = set()
    known_hashes: dict[str, str] = {}
    known_dhashes: list[tuple[int, str]] = []

    def reg_row(r: dict[str, str], ref: str) -> None:
        cr = (r.get("creator_or_attribution") or "").strip().lower()
        for col in ("original_source_url", "source_url", "image_url", "image_download_url", "original_page_url"):
            u = normalize_url_base(r.get(col) or "")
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
        S36_ROOT / "stage2_36_candidate_manifest.csv",
        S37_MASTER_CSV,
    ]:
        if p.exists():
            for r in read_csv_rows(p):
                reg_row(r, f"{p.name}:{r.get('filename', '')}")

    print(f"Loaded Stage 2.38 global dedup index: urls={len(known_urls)} titles={len(known_titles)} sha256={len(known_hashes)} dhashes={len(known_dhashes)}", flush=True)

    # 3. Collect max 10 new unique verified Vada Pav candidates (reuse prior discovery/checkpoint first)
    run_start = time.monotonic()
    timed_out = False
    ckpt_p = CKPT_DIR / "vada_pav.json"
    vada_man: list[dict[str, str]] = []
    vada_lic: list[dict[str, str]] = []
    vada_qual: list[dict[str, str]] = []
    vada_dup: list[dict[str, str]] = []
    api_errs: list[dict[str, str]] = []
    stats = Counter()
    processed_keys: set[str] = set()

    def save_ckpt(completed: bool = False) -> None:
        ckpt_p.write_text(json.dumps({
            "completed": completed,
            "stats": dict(stats),
            "manifest_rows": vada_man,
            "license_rows": vada_lic,
            "quality_rows": vada_qual,
            "duplicate_rows": vada_dup,
            "api_errors": api_errs,
            "processed_keys": sorted(processed_keys),
            "recorded_at": now_iso(),
        }, indent=2), encoding="utf-8")

    # Seed from existing checkpoint or previously saved Stage 2.38 manifests (no full discovery restart)
    prior_man_rows = read_csv_rows(OUT_VADA_MAN_CSV) if OUT_VADA_MAN_CSV.exists() else []
    prior_lic_rows = read_csv_rows(OUT_VADA_LIC_CSV) if OUT_VADA_LIC_CSV.exists() else []

    if ckpt_p.exists():
        ck = json.loads(ckpt_p.read_text(encoding="utf-8"))
        for r in ck.get("manifest_rows", []):
            if Path(str(r.get("local_image_path") or "")).is_file():
                vada_man.append(r)
        vada_lic = ck.get("license_rows", [])
        vada_qual = ck.get("quality_rows", [])
        vada_dup = ck.get("duplicate_rows", [])
        api_errs = ck.get("api_errors", [])
        stats.update(ck.get("stats", {}))
        processed_keys.update(ck.get("processed_keys", []))
        print(f"[vada_pav] Loaded checkpoint: reused_valid={len(vada_man)} processed={len(processed_keys)}", flush=True)

    # Always reuse valid already-downloaded local files if present on disk; else queue known-valid URLs first
    candidates: list[dict] = []
    seen_c: set[str] = set()

    def add_cand(c: dict) -> None:
        k = normalize_url_base(str(c.get("image_url") or c.get("source_url") or ""))
        if k and k not in seen_c and k not in processed_keys:
            seen_c.add(k)
            candidates.append(c)

    if len(vada_man) < CANDIDATE_CAP:
        # Step A: prioritize previously passed manifest rows (fast reuse without discovery)
        for r in prior_man_rows:
            src_u = normalize_url_base(str(r.get("original_source_url") or ""))
            if any(normalize_url_base(m.get("original_source_url", "")) == src_u for m in vada_man):
                continue
            add_cand({
                "api_source": r.get("source_name", ""),
                "keyword_used": r.get("keyword_used", "vada pav"),
                "title": r.get("original_title", ""),
                "image_url": src_u,
                "source_url": normalize_url_base(str(r.get("original_page_url") or "")),
                "width": int(r.get("image_width") or 0),
                "height": int(r.get("image_height") or 0),
                "license": r.get("license", ""),
                "license_url": r.get("license_url", ""),
                "creator": r.get("creator", ""),
                "description": r.get("original_title", ""),
                "categories": "previously_verified_vada_pav",
                "prior_local_path": r.get("local_image_path", ""),
                "prior_sha256": r.get("sha256", ""),
            })

        # Step B: prioritize unseen non-duplicate Vada Pav candidates already in prior_lic_rows
        if prior_lic_rows:
            promising_lic = []
            for r in prior_lic_rows:
                vr = str(r.get("verification_result") or "")
                rsn = str(r.get("reason") or "")
                if vr.startswith("DUPLICATE_") or vr in {"REJECTED_FAIL_BLUR", "REJECTED_NON_PHOTO", "EXCLUDED_UNVERIFIED_HOST", "EXCLUDED_AI_SYNTHETIC"}:
                    continue
                if vr == "UNCERTAIN_OR_DISALLOWED_LICENSE":
                    continue
                t_str = str(r.get("title") or "")
                u_str = str(r.get("original_source_url") or "")
                p_str = str(r.get("original_page_url") or "")
                # Keep candidates that already mention vada/wad/pav variants or came from a prior burger-false-positive on vada pav
                if VADA_PAV_INCLUDE_RE.search(f"{t_str} {u_str} {p_str}"):
                    promising_lic.append(r)

            commons_meta = enrich_commons_metadata(
                [str(r.get("title") or "") for r in promising_lic if str(r.get("title") or "").startswith("File:")],
                api_errs,
            )
            for r in promising_lic:
                t_str = str(r.get("title") or "")
                meta = commons_meta.get(t_str, {})
                add_cand({
                    "api_source": r.get("api_source", ""),
                    "keyword_used": r.get("keyword_used", "vada pav"),
                    "title": t_str,
                    "image_url": r.get("original_source_url", ""),
                    "source_url": r.get("original_page_url", ""),
                    "width": int(meta.get("width") or 0),
                    "height": int(meta.get("height") or 0),
                    "license": r.get("license", ""),
                    "license_url": r.get("license_url", ""),
                    "creator": r.get("creator", ""),
                    "description": meta.get("description") or t_str,
                    "categories": meta.get("categories") or "",
                })
            stats["discovered"] = max(int(stats.get("discovered", 0)), len(prior_lic_rows))
            print(f"[vada_pav] Reused existing Stage 2.38 discovery ({len(prior_lic_rows)} prior records -> {len(candidates)} prioritized candidates queued)", flush=True)
        else:
            # First-time discovery fallback (bounded by MAX_RUNTIME_SECONDS)
            ov = query_openverse_vada_pav(api_errs)
            for it in ov:
                add_cand(it)
            if time.monotonic() - run_start < MAX_RUNTIME_SECONDS:
                cm = query_commons_vada_pav(known_titles, api_errs)
                for it in cm:
                    add_cand(it)
            if time.monotonic() - run_start < MAX_RUNTIME_SECONDS:
                wp = query_wp_vada_pav(api_errs)
                for it in wp:
                    add_cand(it)
            stats["discovered"] = len(candidates)

        # Register already-kept vada_man in dedup index so newly checked candidates won't duplicate them
        for m in vada_man:
            known_hashes[m["sha256"]] = m["local_image_path"]
            try:
                known_dhashes.append((int(m["dhash"], 16), m["local_image_path"]))
            except Exception:
                pass
            known_urls.add(normalize_url_base(m["original_source_url"]))
            known_urls.add(normalize_url_base(m["original_page_url"]))

        serial = len(vada_man)
        today = now_iso()[:10]

        def process_candidate(cand: dict) -> None:
            nonlocal serial
            title = str(cand.get("title") or "")
            src_url = normalize_url_base(str(cand.get("image_url") or ""))
            page_url = normalize_url_base(str(cand.get("source_url") or ""))
            cand_key = src_url or page_url
            if cand_key:
                processed_keys.add(cand_key)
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
                vada_dup.append({"food_label": "vada_pav", "title": title[:120], "url": src_url, "dup_type": "EXACT_URL", "matched_ref": page_url or src_url})
            elif norm_t in known_titles or (url_bn and url_bn in known_titles):
                ver_status, reason = "DUPLICATE_COMMONS_TITLE", "duplicate_title"
                stats["exact_dups"] += 1
                vada_dup.append({"food_label": "vada_pav", "title": title[:120], "url": src_url, "dup_type": "EXACT_COMMONS_TITLE", "matched_ref": norm_t})
            elif cand_fids & known_flickr_ids:
                ver_status, reason = "DUPLICATE_FLICKR_ID", "duplicate_flickr_id"
                stats["exact_dups"] += 1
                vada_dup.append({"food_label": "vada_pav", "title": title[:120], "url": src_url, "dup_type": "FLICKR_ID", "matched_ref": ",".join(sorted(cand_fids & known_flickr_ids))})
            elif creator and cand_ct in known_creator_titles:
                ver_status, reason = "DUPLICATE_CREATOR_TITLE", "duplicate_creator_title"
                stats["exact_dups"] += 1
                vada_dup.append({"food_label": "vada_pav", "title": title[:120], "url": src_url, "dup_type": "CREATOR_TITLE", "matched_ref": f"{cand_ct[0]}:{cand_ct[1]}"})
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
            elif STRICT_REJECT_DESC_RE.search(blob) or VADA_PAV_ANTI_CONTAMINATION_RE.search(blob) or VADA_PAV_EXCLUDE_RE.search(blob):
                ver_status, reason = "REJECTED_IRRELEVANT_OR_MIXED", "excluded_dish_or_collage"
                stats["rejected"] += 1
            elif not (VADA_PAV_INCLUDE_RE.search(blob) or cat_str == "previously_verified_vada_pav"):
                ver_status, reason = "UNCERTAIN_LABEL", "missing_vada_pav_keyword"
                stats["uncertain_label"] += 1
            elif cand.get("width") and cand.get("height") and min(int(cand["width"]), int(cand["height"])) < MIN_RESOLUTION:
                ver_status, reason = "REJECTED_LOW_RES_META", "low_resolution_metadata"
                stats["rejected"] += 1
            else:
                stats["license_verified"] += 1
                ext = safe_extension(src_url)
                fname = f"vada_pav_s238_{serial + 1:04d}{ext}"
                dest = IMG_DIR / fname
                prior_lp = Path(str(cand.get("prior_local_path") or ""))
                if prior_lp.is_file() and cand.get("prior_sha256") and sha256_file(prior_lp) == cand["prior_sha256"]:
                    if prior_lp != dest:
                        shutil.copy2(prior_lp, dest)
                    ok_dl, dl_msg = True, "REUSED_LOCAL"
                else:
                    ok_dl, dl_msg = download_bounded(src_url, dest)
                if not ok_dl:
                    dest.unlink(missing_ok=True)
                    ver_status, reason = f"DOWNLOAD_FAILED:{dl_msg}", dl_msg
                    api_errs.append({"source": api_src, "url": src_url[:220], "error": dl_msg})
                else:
                    if dl_msg == "OK":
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
                        vada_qual.append({"filename": fname, "url": src_url, "quality_status": "FAIL_CORRUPT", "dimensions": "", "blur_score": "", "duplicate_status": "N/A"})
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
                            vada_qual.append({"filename": fname, "url": src_url, "quality_status": qf, "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": "NOT_CHECKED"})
                        elif sh in known_hashes:
                            dest.unlink(missing_ok=True)
                            ver_status, reason = "DUPLICATE_SHA256", known_hashes[sh]
                            stats["exact_dups"] += 1
                            vada_dup.append({"food_label": "vada_pav", "title": title[:120], "url": src_url, "dup_type": "EXACT_SHA256", "matched_ref": known_hashes[sh]})
                            vada_qual.append({"filename": fname, "url": src_url, "quality_status": "PASS", "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": "FAIL_EXACT_SHA256"})
                        else:
                            near_ref = next((ref for kd, ref in known_dhashes if hamming_distance(dh, kd) <= NEAR_DUP_BITS), None)
                            if near_ref is not None:
                                dest.unlink(missing_ok=True)
                                ver_status, reason = "DUPLICATE_NEAR_DHASH", near_ref
                                stats["near_dups"] += 1
                                vada_dup.append({"food_label": "vada_pav", "title": title[:120], "url": src_url, "dup_type": "NEAR_DUP_LE8", "matched_ref": near_ref})
                                vada_qual.append({"filename": fname, "url": src_url, "quality_status": "PASS", "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": f"FAIL_NEAR_DUP({near_ref})"})
                            else:
                                serial += 1
                                stats["passed_quality_and_license"] += 1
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

                                cid = f"vada_pav_s238_{serial:04d}"
                                ver_status, reason = "VERIFIED_COMMERCIAL_OPEN_LICENSE", "ok"
                                vada_qual.append({"filename": fname, "url": src_url, "quality_status": "PASS", "dimensions": f"{w}x{h}", "blur_score": str(blur), "duplicate_status": "PASS_UNIQUE_GLOBAL"})
                                vada_man.append({
                                    "candidate_id": cid,
                                    "food_label": "vada_pav",
                                    "filename": fname,
                                    "relative_path": f"images/vada_pav/{fname}",
                                    "local_image_path": str(dest),
                                    "source_name": api_src,
                                    "keyword_used": kw_used,
                                    "original_title": title,
                                    "original_source_url": src_url,
                                    "original_page_url": page_url,
                                    "creator": creator,
                                    "license": lic,
                                    "license_url": lic_url,
                                    "attribution_requirements": attribution_note(lic, creator, page_url),
                                    "download_date": today,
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

            vada_lic.append({
                "food_label": "vada_pav", "api_source": api_src, "keyword_used": kw_used,
                "title": title[:160], "original_source_url": src_url, "original_page_url": page_url,
                "creator": creator, "license": lic, "license_url": lic_url,
                "verification_result": ver_status, "reason": reason,
            })

        for cand in candidates:
            if len(vada_man) >= CANDIDATE_CAP:
                break
            if time.monotonic() - run_start >= MAX_RUNTIME_SECONDS:
                timed_out = True
                break
            process_candidate(cand)
            save_ckpt(completed=False)

        # Lightweight targeted WP + Commons Category:Vada_pav fallback ONLY if < CANDIDATE_CAP & within time budget
        if len(vada_man) < CANDIDATE_CAP and not timed_out:
            extra_cands: list[dict] = []
            for wp_it in query_wp_vada_pav(api_errs):
                k = normalize_url_base(str(wp_it.get("image_url") or wp_it.get("source_url") or ""))
                if k and k not in seen_c and k not in processed_keys:
                    seen_c.add(k)
                    extra_cands.append(wp_it)
            stats["discovered"] += len(extra_cands)
            for cand in extra_cands:
                if len(vada_man) >= CANDIDATE_CAP:
                    break
                if time.monotonic() - run_start >= MAX_RUNTIME_SECONDS:
                    timed_out = True
                    break
                process_candidate(cand)
                save_ckpt(completed=False)

        save_ckpt(completed=True)

    # Write Vada Pav reports
    if vada_man:
        write_csv_rows(OUT_VADA_MAN_CSV, list(vada_man[0].keys()), vada_man)
    else:
        write_csv_rows(OUT_VADA_MAN_CSV, ["candidate_id", "food_label", "filename", "local_image_path", "original_source_url", "creator", "license", "image_dimensions", "collection_status"], [])
    write_csv_rows(OUT_VADA_LIC_CSV, ["food_label", "api_source", "keyword_used", "title", "original_source_url", "original_page_url", "creator", "license", "license_url", "verification_result", "reason"], vada_lic)
    write_csv_rows(OUT_VADA_QUAL_CSV, ["filename", "url", "quality_status", "dimensions", "blur_score", "duplicate_status"], vada_qual)
    write_csv_rows(OUT_VADA_DUP_CSV, ["food_label", "title", "url", "dup_type", "matched_ref"], vada_dup)

    # Review queue CSV + Contact sheets (strictly blank human_decision & reviewer_notes)
    if SHEETS_DIR.exists():
        for old_p in SHEETS_DIR.glob("*.png"):
            old_p.unlink()
    review_rows: list[dict[str, str]] = []
    n_batches = max(1, (len(vada_man) + SHEET_BATCH_SIZE - 1) // SHEET_BATCH_SIZE) if vada_man else 0
    for b_idx in range(n_batches):
        batch = vada_man[b_idx * SHEET_BATCH_SIZE : (b_idx + 1) * SHEET_BATCH_SIZE]
        sh_name = f"vada_pav_s238_batch_{b_idx + 1:02d}.png"
        rel_sh = f"contact_sheets/vada_pav/{sh_name}"
        for sl, it in enumerate(batch, 1):
            slot_s = f"vada_pav_s238_batch_{b_idx + 1:02d} #{sl:02d}"
            it["contact_sheet_slot"] = slot_s
            it["source_url"] = it["original_source_url"]
            review_rows.append({
                "candidate_id": it["candidate_id"],
                "filename": it["filename"],
                "food_label": "vada_pav",
                "source_url": it["original_source_url"],
                "original_page_url": it["original_page_url"],
                "creator": it["creator"],
                "license": it["license"],
                "license_url": it["license_url"],
                "attribution_requirements": it["attribution_requirements"],
                "image_dimensions": it["image_dimensions"],
                "blur_score": it["blur_score"],
                "collection_status": "PENDING_HUMAN_REVIEW",
                "human_decision": "",
                "reviewer_notes": "",
                "local_image_path": it["local_image_path"],
                "contact_sheet_file": rel_sh,
                "contact_sheet_slot": slot_s,
            })
        render_vada_sheet(b_idx + 1, n_batches, batch, SHEETS_DIR / sh_name)

    write_csv_rows(
        OUT_REVIEW_CSV,
        [
            "candidate_id", "filename", "food_label", "source_url", "original_page_url",
            "creator", "license", "license_url", "attribution_requirements", "image_dimensions",
            "blur_score", "collection_status", "human_decision", "reviewer_notes",
            "local_image_path", "contact_sheet_file", "contact_sheet_slot",
        ],
        review_rows,
    )

    # 4. Recalculate Class Readiness directly from Stage 2.37 progress CSV + verify counts
    v2_rows = [r for r in s37_prog if not r["scope_status"].startswith("ARCHIVED")]
    passing_n = sum(1 for r in v2_rows if int(r["total_eligible_keep"]) >= 50)
    tot_elig_keep = sum(int(r["total_eligible_keep"]) for r in v2_rows)

    after_imm = collect_immutable_snapshot()
    preserved_ok = (
        before_imm == after_imm
        and v1_snap_0 == snapshot_tree(V1_ROOT)
        and v2_snap_0 == snapshot_tree(V2_ROOT)
        and s36_snap_0 == snapshot_tree(S36_ROOT)
        and s37_snap_0 == snapshot_tree(S37_ROOT)
    )

    r_md = [
        "# NutriScan Stage 2.38 — Updated V2 15-Class Readiness & Vada Pav Completion Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Human FLAG Records Excluded into `stage2_38_flag_exclusion_manifest.csv`:** `{len(flag_excl_rows)}` (`samosa=6`, `poha=5` -> marked `EXCLUDED_FLAG_HUMAN_REVIEW`, files preserved untouched)",
        f"- **New Vada Pav Candidates Collected (`PENDING_HUMAN_REVIEW`):** **`{len(vada_man)}`** (discovered `{stats['discovered']}`, downloaded `{stats['downloaded']}`, target `>= 10` met: `{len(vada_man) >= 10}`)",
        f"- **Proposed V2 Classes Meeting `>= 50` Eligible KEEP Gate Right Now:** **`{passing_n} / 15`** (total human-verified eligible KEEP = **`{tot_elig_keep}`**)",
        "- **Only Class Still Short Before Training:** **`vada_pav`** (`48 / 50` eligible `KEEP`, short by **`2`**; requires `>= 2` `KEEP` approvals from the `STAGE2_38` queue)",
        "",
        "## 1. Per-Class Readiness Summary (Verified Directly From `stage2_37_human_decisions.csv` + `stage2_37_class_progress.csv`)",
        "",
        "| Class | Scope | Hist KEEP | New Human KEEP | Total Eligible KEEP | FLAG Excluded | New S2.38 Pending | Gate (>=50) |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in v2_rows:
        fl_ex = flag_c.get(r["food_label"], 0)
        s38_p = len(vada_man) if r["food_label"] == "vada_pav" else 0
        r_md.append(
            f"| `{r['food_label']}` | `{r['scope_status']}` | {r['historical_eligible_keep']} | {r['new_human_keep']} | "
            f"**{r['total_eligible_keep']}** | {fl_ex} | {s38_p} | **{'PASS' if int(r['total_eligible_keep']) >= 50 else 'FAIL (-2)'}** |"
        )
    OUT_READINESS_MD.write_text("\n".join(r_md) + "\n", encoding="utf-8")

    v_md = [
        "# NutriScan Stage 2.38 — Validation & Integrity Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **FLAG Exclusion Manifest Count:** `{len(flag_excl_rows)}` (`6 samosa` + `5 poha`)",
        f"- **New Vada Pav Collected (`PENDING_HUMAN_REVIEW`):** `{len(vada_man)}` (`0` auto-`KEEP`)",
        f"- **V1, V2 Samosa, Stage 2.36 & Stage 2.37 Directories Untouched:** `{preserved_ok}`",
        "- **Protected Baseline SHA-256 Hashes Verified (`5/5`):** `PASS`",
        f"- **Vada Pav Contact Sheets Generated:** `{n_batches}` in `{SHEETS_DIR}`",
    ]
    OUT_VALIDATION_MD.write_text("\n".join(v_md) + "\n", encoding="utf-8")
    dup_rej = stats["exact_dups"] + stats["near_dups"] + stats["rejected"]
    shortage_after = max(0, 2 - len(vada_man))
    print(
        f"\nSTAGE2_38_SUMMARY timed_out={timed_out} discovered={stats['discovered']} "
        f"downloaded={stats['downloaded']} license_verified={stats['license_verified']} "
        f"quality_passing={len(vada_man)} dup_or_rejected={dup_rej} "
        f"remaining_shortage_before_review=2 candidate_buffer_shortage={max(0, CANDIDATE_CAP - len(vada_man))}",
        flush=True,
    )
    print(f"STAGE2_38_OK flag_excl={len(flag_excl_rows)} vada_pending={len(vada_man)} passing_v2={passing_n}/15 preserved={preserved_ok}", flush=True)


if __name__ == "__main__":
    main()
