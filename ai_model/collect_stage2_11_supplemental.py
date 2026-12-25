from __future__ import annotations

import csv
import hashlib
import html
import json
import math
import re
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
    USER_AGENT,
    safe_extension,
    strip_html,
)
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, PROTECTED_BASELINE_HASHES, REPORTS_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows


FINALIZED_DIR = DATASET_DIR / "finalized_v1"
ACCEPTED_MANIFEST_CSV = FINALIZED_DIR / "accepted_training_manifest_v1.csv"
MANIFEST_V1_CSV = DATASET_DIR / "manifests" / "dataset_manifest_v1.csv"

SUPP_DIR = DATASET_DIR / "supplemental_v1"
SUPP_SHEETS_DIR = SUPP_DIR / "contact_sheets"
SUPP_VISUAL_DIR = SUPP_DIR / "visual_review"

OUT_SUPP_MANIFEST_CSV = SUPP_DIR / "supplemental_candidate_manifest_v1.csv"
OUT_SUPP_AUDIT_CSV = SUPP_DIR / "supplemental_source_audit_v1.csv"
OUT_SUPP_REVIEW_CSV = SUPP_DIR / "human_review_supplemental_v1.csv"
OUT_SUPP_REPORT_TXT = SUPP_DIR / "supplemental_collection_report_v1.txt"

PROVISIONAL_TARGET_KEEP = 50
MIN_WIDTH = 224
MIN_HEIGHT = 224
MAX_BYTES = 8_000_000
NEAR_DUP_MAX_BITS = 6

NON_PHOTO_DESC_RE = re.compile(
    r"(?:\blogo\b|\bicon\b|\bdiagram\b|\bmap\b|\bflag\b|\bsignboard\b|\bposter\b|\bmenu\b|"
    r"\bcollage\b|\binfographic\b|\bchart\b|\badvertisement\b|\badvert\b|\bstorefront\b|\bshop\s+front\b)",
    re.IGNORECASE,
)

UNDERREP_TARGETS = [
    {
        "food_label": "dal",
        "display_name": "Dal",
        "current_keep": 4,
        "needed_for_50": 46,
        "download_cap": 55,
        "commons_categories": [
            "Category:Dal",
            "Category:Dal makhani",
            "Category:Dal tadka",
            "Category:Toor dal",
            "Category:Dal fry",
            "Category:Chana dal",
            "Category:Moong dal",
            "Category:Masoor dal",
            "Category:Urad dal",
        ],
        "search_terms": [
            "dal tadka Indian",
            "dal makhani",
            "dal fry Indian",
            "toor dal",
            "moong dal curry",
            "masoor dal Indian",
            "chana dal Indian",
            "yellow dal Indian",
        ],
        "include_re": re.compile(r"\b(?:dal|daal|dhal|lentil|makhani|tadka|toor|moong|masoor|chana|urad)\b", re.I),
        "exclude_re": re.compile(r"\b(?:dalmatian|dallas|salvador\s+dali|kashmir\s+dal\s+lake|dal\s+lake|medallion|sandal|pedal)\b", re.I),
    },
    {
        "food_label": "naan",
        "display_name": "Naan",
        "current_keep": 10,
        "needed_for_50": 40,
        "download_cap": 50,
        "commons_categories": [
            "Category:Naan",
            "Category:Garlic naan",
            "Category:Butter naan",
            "Category:Cheese naan",
            "Category:Keema naan",
            "Category:Peshwari naan",
        ],
        "search_terms": [
            "garlic naan Indian",
            "butter naan Indian",
            "tandoori naan",
            "naan bread Indian",
            "plain naan Indian",
            "cheese naan Indian",
        ],
        "include_re": re.compile(r"\b(?:naan|nan\s+bread)\b", re.I),
        "exclude_re": re.compile(r"\b(?:uzbek|tajik|uyghur|afghan\s+non|persian\s+noon|sangak|barbari|banana\s+bread)\b", re.I),
    },
    {
        "food_label": "dabeli",
        "display_name": "Dabeli",
        "current_keep": 14,
        "needed_for_50": 36,
        "download_cap": 45,
        "commons_categories": [
            "Category:Dabeli",
            "Category:Kutchi dabeli",
        ],
        "search_terms": [
            "dabeli",
            "kutchi dabeli",
            "kachchhi dabeli",
            "double roti Indian snack",
        ],
        "include_re": re.compile(r"\b(?:dabeli|double\s+roti)\b", re.I),
        "exclude_re": re.compile(r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|signboard|storefront|kiosk\s+exterior|shop\s+exterior)\b", re.I),
    },
    {
        "food_label": "kofta",
        "display_name": "Kofta",
        "current_keep": 16,
        "needed_for_50": 34,
        "download_cap": 45,
        "commons_categories": [
            "Category:Malai kofta",
            "Category:Kofta of India",
            "Category:Kofta",
        ],
        "search_terms": [
            "malai kofta",
            "Indian kofta curry",
            "lauki kofta",
            "paneer kofta",
            "vegetable kofta Indian",
            "nargisi kofta",
        ],
        "include_re": re.compile(r"\b(?:kofta|kofte|malai\s+kofta)\b", re.I),
        "exclude_re": re.compile(
            r"\b(?:turkish|istanbul|ankara|lebanese|armenian|iranian|persian|syrian|iraqi|egyptian|"
            r"greek|balkan|bulgarian|kebab|kebap|köfte|çiğ\s*köfte|izgara|adana|koobideh|falafel|tabbouleh)\b",
            re.I,
        ),
    },
    {
        "food_label": "pakora",
        "display_name": "Pakora",
        "current_keep": 17,
        "needed_for_50": 33,
        "download_cap": 45,
        "commons_categories": [
            "Category:Pakora",
            "Category:Onion pakora",
            "Category:Bread pakora",
            "Category:Paneer pakora",
            "Category:Mirchi bada",
        ],
        "search_terms": [
            "pakora Indian",
            "pakoda Indian",
            "onion pakora",
            "bread pakora",
            "paneer pakora",
            "palak pakora",
            "bhajiya Indian",
        ],
        "include_re": re.compile(r"\b(?:pakora|pakoda|pakoras|pakodas|bhajiya|bhajji|bhajia)\b", re.I),
        "exclude_re": re.compile(r"\b(?:pakoray\s+sign|menu\s+board|restaurant\s+sign)\b", re.I),
    },
    {
        "food_label": "kathi_roll",
        "display_name": "Kathi Roll",
        "current_keep": 18,
        "needed_for_50": 32,
        "download_cap": 45,
        "commons_categories": [
            "Category:Kati roll",
            "Category:Kathi roll",
        ],
        "search_terms": [
            "kathi roll",
            "kati roll",
            "kaathi roll",
            "paneer kathi roll",
            "chicken kathi roll",
            "egg kathi roll",
        ],
        "include_re": re.compile(r"\b(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kati_roll|kathi_roll)\b", re.I),
        "exclude_re": re.compile(r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|film\s+roll|burrito|shawarma)\b", re.I),
    },
    {
        "food_label": "biryani",
        "display_name": "Biryani",
        "current_keep": 19,
        "needed_for_50": 31,
        "download_cap": 45,
        "commons_categories": [
            "Category:Indian biryani",
            "Category:Hyderabadi biryani",
            "Category:Kolkata biryani",
            "Category:Lucknowi biryani",
            "Category:Chicken biryani",
            "Category:Mutton biryani",
            "Category:Vegetable biryani",
            "Category:Biryani",
        ],
        "search_terms": [
            "Hyderabadi biryani",
            "Kolkata biryani",
            "Lucknowi biryani",
            "Thalassery biryani",
            "vegetable biryani Indian",
            "chicken dum biryani",
        ],
        "include_re": re.compile(r"\b(?:biryani|biriyani|biriani)\b", re.I),
        "exclude_re": re.compile(r"\b(?:menu\s+card|banner|logo|shop\s+board)\b", re.I),
    },
]


def api_get_retry(params: dict) -> dict:
    qs = urllib.parse.urlencode({**params, "format": "json"})
    url = f"{COMMONS_API}?{qs}"
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 4:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise
        except Exception:
            if attempt < 4:
                time.sleep(1.2 * (attempt + 1))
                continue
            raise
    return {}


def list_category_files_ext(cat_title: str, limit: int = 160) -> list[str]:
    titles: list[str] = []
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
        res = api_get_retry(params)
        for m in res.get("query", {}).get("categorymembers", []):
            t = m.get("title", "")
            if t and not NON_PHOTO_TITLE_RE.search(t):
                titles.append(t)
        cmcontinue = res.get("continue", {}).get("cmcontinue")
        if not cmcontinue:
            break
        time.sleep(0.05)
    return titles


def search_commons_files_ext(query: str, limit: int = 50) -> list[str]:
    res = api_get_retry(
        {
            "action": "query",
            "list": "search",
            "srnamespace": 6,
            "srsearch": f"{query} filetype:bitmap",
            "srlimit": min(50, limit),
        }
    )
    titles: list[str] = []
    for item in res.get("query", {}).get("search", []):
        t = item.get("title", "")
        if t and not NON_PHOTO_TITLE_RE.search(t):
            titles.append(t)
    return titles


def normalize_commons_file_key(url_or_title: str) -> str:
    s = urllib.parse.unquote(url_or_title.strip())
    if "File:" in s:
        s = "File:" + s.split("File:", 1)[1]
    return s.replace(" ", "_").lower()


def resolve_license_url(lic_short: str, ext_lic_url: str) -> str:
    u = ext_lic_url.strip()
    if u:
        return u
    low = lic_short.strip().lower()
    if low in {"cc0", "cc0 1.0", "cc-zero"}:
        return "https://creativecommons.org/publicdomain/zero/1.0/"
    if low.startswith("public domain") or low.startswith("pd"):
        return "https://commons.wikimedia.org/wiki/Commons:Copyright_tags#Public_domain"
    return ""


def fetch_metadata_batch(titles: list[str]) -> list[dict]:
    records: list[dict] = []
    for i in range(0, len(titles), 25):
        batch = titles[i : i + 25]
        res = api_get_retry(
            {
                "action": "query",
                "titles": "|".join(batch),
                "prop": "imageinfo|categories",
                "iiprop": "url|size|mime|extmetadata",
                "cllimit": 20,
            }
        )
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
            lic_url = strip_html((ext.get("LicenseUrl") or {}).get("value", ""))
            artist = strip_html((ext.get("Artist") or {}).get("value", ""))
            attrib = strip_html((ext.get("Attribution") or {}).get("value", ""))
            creator = artist or attrib
            desc = strip_html((ext.get("ImageDescription") or {}).get("value", ""))
            cats = [c.get("title", "") for c in page.get("categories", [])]

            records.append(
                {
                    "title": page.get("title", ""),
                    "image_url": ii.get("url", ""),
                    "source_url": ii.get("descriptionurl", ""),
                    "mime": mime,
                    "width": int(ii.get("width", 0) or 0),
                    "height": int(ii.get("height", 0) or 0),
                    "size": int(ii.get("size", 0) or 0),
                    "license": lic,
                    "license_url": resolve_license_url(lic, lic_url),
                    "creator": creator,
                    "description": desc,
                    "categories": "|".join(cats),
                }
            )
        time.sleep(0.08)
    return records


def download_binary(url: str, dest: Path) -> tuple[bool, str]:
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = resp.read()
            if len(data) < 4096:
                return False, "file_too_small"
            dest.write_bytes(data)
            return True, ""
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 4:
                time.sleep(2.5 * (attempt + 1))
                continue
            return False, f"http_{e.code}"
        except Exception as exc:
            if attempt < 3:
                time.sleep(1.5 * (attempt + 1))
                continue
            return False, f"err_{type(exc).__name__}"
    return False, "download_failed"


def build_contact_sheet(cat: str, rows: list[dict[str, str]], out_path: Path) -> None:
    cols = 4
    cell_w, cell_h = 440, 390
    pad = 16
    banner_h = 68
    n = max(1, len(rows))
    grid_rows = math.ceil(n / cols)
    canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, banner_h + grid_rows * (cell_h + pad) + pad), (245, 248, 246))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    draw.rectangle([(0, 0), (canvas.width, banner_h)], fill=(22, 101, 52))
    draw.text((18, 14), f"NutriScan Stage 2.11 Supplemental Candidates — {cat} ({len(rows)} Pending Review)", fill=(255, 255, 255), font=font)
    draw.text((18, 38), "All images remain PENDING human decision (no auto-KEEP). Inspect single-dish clarity before approving.", fill=(220, 252, 231), font=font)

    for idx, r in enumerate(rows):
        gc = idx % cols
        gr = idx // cols
        x0 = pad + gc * (cell_w + pad)
        y0 = banner_h + pad + gr * (cell_h + pad)
        draw.rectangle([(x0, y0), (x0 + cell_w, y0 + cell_h)], fill=(255, 255, 255), outline=(200, 215, 205), width=2)

        img_p = Path(r["local_image_path"])
        with Image.open(img_p) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((cell_w - 16, 270), Image.Resampling.LANCZOS)
            ix = x0 + (cell_w - rgb.width) // 2
            iy = y0 + 8 + (270 - rgb.height) // 2
            canvas.paste(rgb, (ix, iy))

        ty = y0 + 286
        draw.text((x0 + 10, ty), f"#{idx + 1:02d} {r['filename']} ({r['image_width']}x{r['image_height']})", fill=(20, 83, 45), font=font)
        draw.text((x0 + 10, ty + 18), f"Lic: {r['license'][:38]} | Blur: {r['blur_score']}", fill=(55, 65, 81), font=font)
        draw.text((x0 + 10, ty + 36), f"By: {r['creator_or_attribution'][:46]}", fill=(55, 65, 81), font=font)
        draw.text((x0 + 10, ty + 54), f"Note: {r['suggested_review_reason'][:50]}", fill=(146, 64, 14), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=90)


def render_supplemental_review_html(cat: str, info: dict, rows: list[dict[str, str]], sheet_rel: str) -> str:
    cards: list[str] = []
    for idx, r in enumerate(rows, start=1):
        img_rel = "../" + r["relative_path_from_supp"].replace("\\", "/")
        fn = r["filename"]
        cards.append(
            f"""
        <article class="card state-pending" data-fn="{html.escape(fn)}">
          <div class="img-box">
            <a href="{html.escape(img_rel)}" target="_blank">
              <img src="{html.escape(img_rel)}" alt="{html.escape(fn)}" loading="lazy" />
            </a>
          </div>
          <div class="card-body">
            <div class="head">
              <strong>#{idx:02d} {html.escape(fn)}</strong>
              <span class="cat">{html.escape(cat)}</span>
              <span class="pill" data-pill="{html.escape(fn)}">PENDING</span>
            </div>
            <div class="meta"><strong>Original File:</strong> {html.escape(r['original_commons_filename'])}</div>
            <div class="meta"><strong>Dimensions / Blur:</strong> {html.escape(r['image_width'])}x{html.escape(r['image_height'])} | Blur={html.escape(r['blur_score'])} | <strong>Dup Check:</strong> {html.escape(r['duplicate_check_status'])}</div>
            <div class="meta"><strong>Creator:</strong> {html.escape(r['creator_or_attribution'])}</div>
            <div class="meta"><strong>License:</strong> {html.escape(r['license'])} (<a href="{html.escape(r['license_url'])}" target="_blank">License URL</a>)</div>
            <div class="meta"><strong>Source:</strong> <a href="{html.escape(r['original_source_url'])}" target="_blank">{html.escape(r['original_source_url'])}</a></div>
            <div class="reason"><strong>Suggested Review Reason:</strong> {html.escape(r['suggested_review_reason'])}</div>
            <div class="btns">
              <button type="button" class="b-keep" onclick="setDec('{html.escape(fn)}','KEEP')">KEEP</button>
              <button type="button" class="b-flag" onclick="setDec('{html.escape(fn)}','FLAG')">FLAG</button>
              <button type="button" class="b-reject" onclick="setDec('{html.escape(fn)}','REJECT')">REJECT</button>
              <button type="button" class="b-pend" onclick="setDec('{html.escape(fn)}','pending')">pending</button>
            </div>
            <input type="text" class="r-in" data-fn="{html.escape(fn)}" placeholder="Human reason / note" oninput="setNote('{html.escape(fn)}', this.value)" />
          </div>
        </article>"""
        )

    rows_json = json.dumps(rows, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.11 Supplemental Review — {html.escape(cat)}</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }}
  header {{ background: #166534; color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 10; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 20px; }}
  .bar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-size: 13px; }}
  .bar a, .btn {{ background: #fff; color: #14532d; text-decoration: none; border: none; border-radius: 6px; padding: 6px 11px; font-weight: 700; cursor: pointer; }}
  .wrap {{ max-width: 1520px; margin: 18px auto; padding: 0 16px 40px 16px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 16px; }}
  .card {{ background: #fff; border: 2px solid #d5e0d8; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
  .card.state-KEEP {{ border-color: #16a34a; }}
  .card.state-FLAG {{ border-color: #d97706; }}
  .card.state-REJECT {{ border-color: #dc2626; }}
  .img-box {{ height: 320px; background: #eaeceb; display: flex; align-items: center; justify-content: center; }}
  .img-box img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
  .card-body {{ padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; flex: 1; font-size: 12.5px; }}
  .head {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }}
  .cat {{ background: #e8f4ec; color: #14532d; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; text-transform: uppercase; }}
  .pill {{ margin-left: auto; background: #e5e7eb; padding: 2px 9px; border-radius: 99px; font-weight: 700; font-size: 11px; }}
  .meta {{ word-break: break-word; color: #374151; }}
  .reason {{ background: #fffbeb; padding: 6px 8px; border-radius: 6px; color: #78350f; }}
  .btns {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: auto; padding-top: 6px; }}
  .btns button {{ padding: 8px 4px; border: 1px solid #cbd5e1; border-radius: 6px; font-weight: 700; cursor: pointer; background: #f8fafc; }}
  .r-in {{ padding: 7px 9px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12.5px; width: 100%; box-sizing: border-box; }}
  @media (max-width: 640px) {{ .grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>Stage 2.11 Supplemental Review — {html.escape(cat)} ({len(rows)} New Candidates | Current KEEP: {info['current_keep']} | Needed for 50: {info['needed_for_50']})</h1>
  <div class="bar">
    <a href="00_supplemental_dashboard_v1.html">← Supplemental Dashboard</a>
    <a href="../{html.escape(sheet_rel)}" target="_blank">Contact Sheet</a>
    <button type="button" class="btn" onclick="exportCatCsv()">Export Category CSV</button>
    <span id="stat">Reviewed: 0 / {len(rows)} | Pending: {len(rows)}</span>
  </div>
</header>
<div class="wrap">
  <div class="grid">{''.join(cards)}</div>
</div>
<script>
const KEY = 'nutriscan_stage2_11_supp_v1';
const ROWS = {rows_json};
function loadS() {{ try {{ return JSON.parse(localStorage.getItem(KEY) || '{{}}'); }} catch(e) {{ return {{}}; }} }}
function saveS(s) {{ try {{ localStorage.setItem(KEY, JSON.stringify(s)); }} catch(e) {{}} }}
function setDec(fn, d) {{ const s = loadS(); s[fn] = {{ d, r: (s[fn]&&s[fn].r)||'' }}; saveS(s); syncUI(); }}
function setNote(fn, r) {{ const s = loadS(); s[fn] = {{ d: (s[fn]&&s[fn].d)||'pending', r }}; saveS(s); }}
function syncUI() {{
  const s = loadS(); let rev = 0;
  ROWS.forEach(row => {{
    const st = s[row.filename] || {{ d: 'pending', r: '' }};
    if (st.d !== 'pending') rev++;
    const card = document.querySelector(`article.card[data-fn="${{CSS.escape(row.filename)}}"]`);
    if (card) {{
      card.className = 'card state-' + st.d;
      card.querySelector('.pill').textContent = st.d.toUpperCase();
      const inp = card.querySelector('.r-in');
      if (inp && inp.value !== st.r) inp.value = st.r;
    }}
  }});
  document.getElementById('stat').textContent = `Reviewed: ${{rev}} / ${{ROWS.length}} | Pending: ${{ROWS.length - rev}}`;
}}
function esc(v) {{ const s = String(v ?? ''); return /[,"\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }}
function exportCatCsv() {{
  const s = loadS();
  const cols = Object.keys(ROWS[0]);
  const lines = [cols.map(esc).join(',')];
  ROWS.forEach(r => {{
    const st = s[r.filename] || {{ d: 'pending', r: '' }};
    const c = {{ ...r, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' }};
    lines.push(cols.map(k => esc(c[k])).join(','));
  }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\\ufeff' + lines.join('\\r\\n')], {{ type: 'text/csv;charset=utf-8;' }}));
  a.download = '{html.escape(cat)}_supplemental_review_v1.csv';
  a.click();
}}
syncUI();
</script>
</body>
</html>
"""


def main() -> None:
    before_imm = collect_immutable_snapshot()
    man_rows = read_csv_rows(MANIFEST_V1_CSV)
    accepted_rows = read_csv_rows(ACCEPTED_MANIFEST_CSV)

    # Build strict exclusion sets from ALL 783 existing Stage 2 records
    existing_file_keys: set[str] = set()
    existing_sha256: set[str] = set()
    existing_dhashes: list[tuple[str, int]] = []
    for r in man_rows:
        existing_file_keys.add(normalize_commons_file_key(r["original_source_url"]))
        existing_sha256.add(r["sha256"])
        if r["dhash"]:
            existing_dhashes.append((r["image_id"], int(r["dhash"], 16)))

    SUPP_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_VISUAL_DIR.mkdir(parents=True, exist_ok=True)

    manifest_out: list[dict[str, str]] = []
    audit_out: list[dict[str, str]] = []
    review_out: list[dict[str, str]] = []
    per_cat_stats: dict[str, dict[str, object]] = {}

    for cfg in UNDERREP_TARGETS:
        cat = str(cfg["food_label"])
        cap = int(cfg["download_cap"])
        cat_dir = SUPP_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)

        # Gather candidate titles from categories + targeted searches
        seen_titles: set[str] = set()
        ordered_titles: list[str] = []
        for c_cat in cfg["commons_categories"]:
            for t in list_category_files_ext(str(c_cat), limit=160):
                if t not in seen_titles:
                    seen_titles.add(t)
                    ordered_titles.append(t)
        for q in cfg["search_terms"]:
            for t in search_commons_files_ext(str(q), limit=50):
                if t not in seen_titles:
                    seen_titles.add(t)
                    ordered_titles.append(t)

        metas = fetch_metadata_batch(ordered_titles)
        cat_kept: list[dict[str, str]] = []
        skip_counts: Counter[str] = Counter()

        for m in metas:
            if len(cat_kept) >= cap:
                break

            title = m["title"]
            src_url = m["source_url"]
            file_key = normalize_commons_file_key(src_url or title)
            combined_txt = f"{title} {m['description']} {m['categories']}"

            skip_reason = ""
            if file_key in existing_file_keys:
                skip_reason = "already_in_existing_dataset_or_supplemental"
            elif m["size"] > MAX_BYTES or m["size"] < 4096:
                skip_reason = f"file_size_out_of_range({m['size']})"
            elif min(m["width"], m["height"]) < MIN_HEIGHT:
                skip_reason = f"low_resolution({m['width']}x{m['height']})"
            elif NON_PHOTO_TITLE_RE.search(title) or NON_PHOTO_DESC_RE.search(combined_txt):
                skip_reason = "non_photo_collage_logo_or_sign"
            elif DISALLOWED_LICENSE_RE.search(m["license"]) or not ALLOWED_LICENSE_RE.match(m["license"].strip()):
                skip_reason = f"disallowed_or_unclear_license({m['license']})"
            elif not m["license_url"]:
                skip_reason = f"missing_license_url({m['license']})"
            elif not m["creator"] or m["creator"].strip().lower() in {"unknown", "anonymous"}:
                skip_reason = "missing_creator_attribution"
            elif cfg["exclude_re"].search(combined_txt):
                skip_reason = "excluded_region_or_non_dish_keyword"
            elif not cfg["include_re"].search(combined_txt):
                skip_reason = "missing_target_dish_keyword"

            if skip_reason:
                skip_counts[skip_reason.split("(", 1)[0]] += 1
                audit_out.append(
                    {
                        "food_label": cat,
                        "original_commons_filename": title,
                        "original_source_url": src_url,
                        "creator_or_attribution": m["creator"],
                        "license": m["license"],
                        "license_url": m["license_url"],
                        "image_width": str(m["width"]),
                        "image_height": str(m["height"]),
                        "audit_status": "SKIPPED",
                        "skip_reason": skip_reason,
                    }
                )
                continue

            idx_num = len(cat_kept) + 1
            ext = safe_extension(m["mime"])
            local_fn = f"{cat}_supp_{idx_num:04d}{ext}"
            local_p = cat_dir / local_fn

            ok, dl_err = download_binary(m["image_url"], local_p)
            if not ok:
                skip_counts["download_error"] += 1
                audit_out.append(
                    {
                        "food_label": cat,
                        "original_commons_filename": title,
                        "original_source_url": src_url,
                        "creator_or_attribution": m["creator"],
                        "license": m["license"],
                        "license_url": m["license_url"],
                        "image_width": str(m["width"]),
                        "image_height": str(m["height"]),
                        "audit_status": "SKIPPED",
                        "skip_reason": f"download_failed:{dl_err}",
                    }
                )
                continue

            # Validate readability, SHA-256 exact dup, dHash near-dup, blur score
            img_sha = sha256_file(local_p)
            verify_err = ""
            dhash_int = 0
            blur_sc = 0.0
            actual_w, actual_h = m["width"], m["height"]

            if img_sha in existing_sha256:
                verify_err = "exact_sha256_duplicate"
            else:
                try:
                    with Image.open(local_p) as im:
                        im.verify()
                    with Image.open(local_p) as im:
                        im.load()
                        actual_w, actual_h = im.size
                        dhash_int = compute_dhash(im)
                        blur_sc = round(compute_blur_score(im), 2)
                except Exception as exc:
                    verify_err = f"corrupt_image:{type(exc).__name__}"

            if not verify_err:
                if min(actual_w, actual_h) < MIN_HEIGHT:
                    verify_err = f"actual_low_res({actual_w}x{actual_h})"
                else:
                    min_dist = 64
                    nearest_id = ""
                    for ref_id, ref_dh in existing_dhashes:
                        d = hamming_distance(dhash_int, ref_dh)
                        if d < min_dist:
                            min_dist = d
                            nearest_id = ref_id
                    if min_dist <= NEAR_DUP_MAX_BITS:
                        verify_err = f"near_duplicate_dhash(dist={min_dist}_with_{nearest_id})"

            if verify_err:
                local_p.unlink(missing_ok=True)
                skip_counts[verify_err.split("(", 1)[0]] += 1
                audit_out.append(
                    {
                        "food_label": cat,
                        "original_commons_filename": title,
                        "original_source_url": src_url,
                        "creator_or_attribution": m["creator"],
                        "license": m["license"],
                        "license_url": m["license_url"],
                        "image_width": str(actual_w),
                        "image_height": str(actual_h),
                        "audit_status": "SKIPPED",
                        "skip_reason": verify_err,
                    }
                )
                continue

            # Accepted clean candidate! Register into dedup sets immediately
            existing_file_keys.add(file_key)
            existing_sha256.add(img_sha)
            existing_dhashes.append((local_fn, dhash_int))

            # Build neutral review prompt reason (never auto-approving)
            cues: list[str] = ["Single-dish Wikimedia candidate"]
            if re.search(r"\b(?:thali|platter|combo|feast|assorted)\b", combined_txt, re.I):
                cues.append("check_if_mixed_platter_or_thali")
            if blur_sc < 100.0:
                cues.append(f"soft_blur_score={blur_sc}_inspect_sharpness")
            if len(cues) == 1:
                cues.append("verify_dish_identity_and_framing")
            suggested_reason = "; ".join(cues)

            rel_from_supp = f"{cat}/{local_fn}"
            cand_row = {
                "candidate_id": Path(local_fn).stem,
                "food_label": cat,
                "filename": local_fn,
                "relative_path_from_supp": rel_from_supp,
                "local_image_path": str(local_p),
                "source_dataset": "Wikimedia Commons",
                "original_commons_filename": title,
                "original_source_url": src_url,
                "image_download_url": m["image_url"],
                "creator_or_attribution": m["creator"],
                "license": m["license"],
                "license_url": m["license_url"],
                "download_date": now_iso()[:10],
                "image_width": str(actual_w),
                "image_height": str(actual_h),
                "sha256": img_sha,
                "dhash": f"{dhash_int:016x}",
                "blur_score": str(blur_sc),
                "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT6",
                "suggested_review_reason": suggested_reason,
                "human_final_decision": "pending",
                "human_reason": "",
                "reviewer_status": "pending",
            }
            cat_kept.append(cand_row)
            manifest_out.append(cand_row)
            review_out.append(
                {
                    "food_label": cat,
                    "filename": local_fn,
                    "relative_path_from_supp": rel_from_supp,
                    "local_image_path": str(local_p),
                    "original_commons_filename": title,
                    "original_source_url": src_url,
                    "creator_or_attribution": m["creator"],
                    "license": m["license"],
                    "license_url": m["license_url"],
                    "image_width": str(actual_w),
                    "image_height": str(actual_h),
                    "blur_score": str(blur_sc),
                    "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT6",
                    "suggested_review_reason": suggested_reason,
                    "human_final_decision": "pending",
                    "human_reason": "",
                    "reviewer_status": "pending",
                }
            )
            audit_out.append(
                {
                    "food_label": cat,
                    "original_commons_filename": title,
                    "original_source_url": src_url,
                    "creator_or_attribution": m["creator"],
                    "license": m["license"],
                    "license_url": m["license_url"],
                    "image_width": str(actual_w),
                    "image_height": str(actual_h),
                    "audit_status": "COLLECTED_PENDING_REVIEW",
                    "skip_reason": "",
                }
            )
            time.sleep(0.12)

        sheet_path = SUPP_SHEETS_DIR / f"{cat}_candidates_sheet_v1.jpg"
        build_contact_sheet(cat, cat_kept, sheet_path)

        cat_html_path = SUPP_VISUAL_DIR / f"{cat}_review_v1.html"
        cat_html_path.write_text(
            render_supplemental_review_html(cat, cfg, cat_kept, f"contact_sheets/{sheet_path.name}"),
            encoding="utf-8",
        )

        per_cat_stats[cat] = {
            "current_keep": cfg["current_keep"],
            "needed_for_50": cfg["needed_for_50"],
            "collected": len(cat_kept),
            "candidates_evaluated": len(metas),
            "skips": dict(skip_counts),
            "sheet": f"contact_sheets/{sheet_path.name}",
            "html": f"visual_review/{cat_html_path.name}",
        }
        print(f"[{cat}] current_keep={cfg['current_keep']} needed={cfg['needed_for_50']} collected={len(cat_kept)} evaluated={len(metas)}")

    # Write combined CSV manifests
    write_csv_rows(OUT_SUPP_MANIFEST_CSV, list(manifest_out[0].keys()), manifest_out)
    write_csv_rows(OUT_SUPP_AUDIT_CSV, list(audit_out[0].keys()), audit_out)
    write_csv_rows(OUT_SUPP_REVIEW_CSV, list(review_out[0].keys()), review_out)

    # Render supplemental dashboard HTML
    dash_rows_html = []
    for cfg in UNDERREP_TARGETS:
        cat = str(cfg["food_label"])
        st = per_cat_stats[cat]
        dash_rows_html.append(
            f"<tr><td><strong>{html.escape(cat)}</strong></td><td>{st['current_keep']}</td>"
            f"<td>{st['needed_for_50']}</td><td>{st['collected']}</td>"
            f"<td>{st['collected']} pending</td>"
            f'<td><a href="{html.escape(str(st["html"]).replace("visual_review/", ""))}">Open Visual Review</a></td>'
            f'<td><a href="../{html.escape(str(st["sheet"]))}" target="_blank">Contact Sheet</a></td></tr>'
        )
    dash_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.11 Supplemental Human Review Dashboard (v1)</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }}
  header {{ background: #166534; color: #fff; padding: 18px 24px; }}
  .wrap {{ max-width: 1200px; margin: 20px auto; padding: 0 16px 40px 16px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d5e0d8; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }}
  th {{ background: #e8f4ec; color: #14532d; }}
  a {{ color: #15803d; font-weight: 700; }}
</style>
</head>
<body>
<header>
  <h1>Stage 2.11 Supplemental Candidate Review Dashboard ({len(manifest_out)} New Pending Images)</h1>
  <div>7 underrepresented categories (target 50 KEEP each) | All candidates initialized PENDING | finalized_v1 remains untouched</div>
</header>
<div class="wrap">
  <p>Master review CSV: <a href="../human_review_supplemental_v1.csv">human_review_supplemental_v1.csv</a> | Candidate Manifest: <a href="../supplemental_candidate_manifest_v1.csv">supplemental_candidate_manifest_v1.csv</a></p>
  <table>
    <thead><tr><th>Category</th><th>Current KEEP</th><th>Needed for 50</th><th>Collected Candidates</th><th>Review Status</th><th>Visual Review</th><th>Contact Sheet</th></tr></thead>
    <tbody>{''.join(dash_rows_html)}</tbody>
  </table>
</div>
</body>
</html>
"""
    (SUPP_VISUAL_DIR / "00_supplemental_dashboard_v1.html").write_text(dash_html, encoding="utf-8")

    # Write supplemental collection report TXT
    lic_counts = Counter(r["license"] for r in manifest_out)
    low_blur_supp = [r["filename"] for r in manifest_out if float(r["blur_score"]) < 100.0]
    supp_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.11: Supplemental Image Collection Report (v1)",
        "==========================================================================================",
        "",
        f"- Generated at                   : {now_iso()}",
        f"- Target categories              : 7 underrepresented (<20 KEEP in finalized_v1; provisional target = 50 KEEP each)",
        f"- Total candidates collected     : {len(manifest_out)} (all initialized pending human review)",
        f"- Total Wikimedia candidates audited: {len(audit_out)}",
        f"- License distribution           : {dict(lic_counts)}",
        f"- Low blur (<100) soft flags     : {len(low_blur_supp)} candidates",
        "",
        "Category         | Current KEEP | Needed for 50 | Collected | Evaluated | Gap After Max Approval",
        "-----------------+--------------+---------------+-----------+-----------+-----------------------",
    ]
    for cfg in UNDERREP_TARGETS:
        cat = str(cfg["food_label"])
        st = per_cat_stats[cat]
        gap = max(0, int(st["needed_for_50"]) - int(st["collected"]))
        supp_lines.append(
            f"{cat:16s} | {int(st['current_keep']):12d} | {int(st['needed_for_50']):13d} | "
            f"{int(st['collected']):9d} | {int(st['candidates_evaluated']):9d} | {gap:22d}"
        )
    supp_lines.append("")
    OUT_SUPP_REPORT_TXT.write_text("\n".join(supp_lines), encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable baseline modified: {p}")

    print(f"Total supplemental collected: {len(manifest_out)} pending")
    print(f"Wrote {OUT_SUPP_REPORT_TXT}")
    print("STAGE2_11_COLLECTION_OK")


if __name__ == "__main__":
    main()
