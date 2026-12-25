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
    NEAR_DUP_MAX_BITS,
    OUT_SUPP_MANIFEST_CSV,
    api_get_retry,
    download_binary,
    fetch_metadata_batch,
    list_category_files_ext,
    normalize_commons_file_key,
    search_commons_files_ext,
)
from consolidate_stage2_9_final_dataset import ACCEPTED_MANIFEST_CSV, MANIFEST_V1_CSV
from consolidate_stage2_12_supplemental import OUT_FINAL_ACC_CSV
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows


OPENVERSE_API = "https://api.openverse.org/v1/images/"
ALLOWED_OPENVERSE_LICENSES = {
    "cc0": ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "pdm": ("Public domain", "https://creativecommons.org/publicdomain/mark/1.0/"),
    "by": ("CC BY", "https://creativecommons.org/licenses/by/"),
    "by-sa": ("CC BY-SA", "https://creativecommons.org/licenses/by-sa/"),
}

SUPP_V2_DIR = DATASET_DIR / "supplemental_v2"
SUPP_V2_SHEETS_DIR = SUPP_V2_DIR / "contact_sheets"
SUPP_V2_VISUAL_DIR = SUPP_V2_DIR / "visual_review"

OUT_V2_MANIFEST_CSV = SUPP_V2_DIR / "supplemental_v2_candidate_manifest_v1.csv"
OUT_V2_AUDIT_CSV = SUPP_V2_DIR / "supplemental_v2_source_license_audit_v1.csv"
OUT_V2_REVIEW_CSV = SUPP_V2_DIR / "human_review_supplemental_v2_v1.csv"
OUT_V2_REPORT_TXT = SUPP_V2_DIR / "supplemental_v2_collection_report_v1.txt"

# Reject thalis, platters, collages, illustrations, signs, and non-photos strictly
STRICT_REJECT_DESC_RE = re.compile(
    r"(?:\bthali\b|\bplatter\b|\bcombo\s*meal\b|\bbuffet\b|\bfeast\b|\bmeal\s+plate\b|\blunch\s+plate\b|"
    r"\bdinner\s+plate\b|\bfish\s+thali\b|\bveg\s+thali\b|\bbanana\s+leaf\b|\bmini\s+meals\b|"
    r"\billustration\b|\bdrawing\b|\bvector\b|\bclipart\b|\bcartoon\b|\bpainting\b|\bsketch\b|"
    r"\blogo\b|\bicon\b|\bdiagram\b|\bmap\b|\bflag\b|\bsignboard\b|\bposter\b|\bmenu\b|"
    r"\bcollage\b|\binfographic\b|\bchart\b|\badvertisement\b|\bstorefront\b|\bshop\s+front\b)",
    re.IGNORECASE,
)

# Priority order: lowest combined KEEP counts first toward provisional target 50
CATEGORY_PLAN = [
    {
        "food_label": "dal",
        "combined_keep": 11,
        "gap_50": 39,
        "cap": 45,
        "commons_categories": ["Category:Dal makhani", "Category:Dal tadka", "Category:Toor dal", "Category:Dal fry", "Category:Chana dal", "Category:Moong dal", "Category:Masoor dal", "Category:Urad dal", "Category:Dal"],
        "search_terms": ["dal makhani bowl", "dal tadka bowl", "tadka dal Indian", "dal fry bowl", "arhar dal", "moong dal curry", "chana dal fry", "masoor dal bowl"],
        "openverse_terms": ["dal tadka", "dal makhani", "Indian lentil dal"],
        "include_re": re.compile(r"\b(?:dal|daal|dhal|makhani|tadka|arhar|toor|moong|masoor|urad|chana\s+dal)\b", re.I),
        "exclude_re": re.compile(r"\b(?:dalmatian|dallas|salvador\s+dali|dal\s+lake|medallion|sandal|pedal|kashmir\s+dal)\b", re.I),
    },
    {
        "food_label": "dabeli",
        "combined_keep": 14,
        "gap_50": 36,
        "cap": 40,
        "commons_categories": ["Category:Dabeli", "Category:Kutchi dabeli"],
        "search_terms": ["dabeli", "kutchi dabeli", "kachchhi dabeli", "double roti dabeli"],
        "openverse_terms": ["dabeli", "kutchi dabeli"],
        "include_re": re.compile(r"\b(?:dabeli|kutchi\s+dabeli|kachchhi\s+dabeli)\b", re.I),
        "exclude_re": re.compile(r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|khallit|al-dabe)\b", re.I),
    },
    {
        "food_label": "kathi_roll",
        "combined_keep": 18,
        "gap_50": 32,
        "cap": 38,
        "commons_categories": ["Category:Kati roll", "Category:Kathi roll"],
        "search_terms": ["kathi roll", "kati roll", "kaathi roll", "kolkata kathi roll", "paneer kathi roll", "egg kati roll"],
        "openverse_terms": ["kathi roll", "kati roll"],
        "include_re": re.compile(r"\b(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kathi_roll|kati_roll)\b", re.I),
        "exclude_re": re.compile(r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|burrito|shawarma)\b", re.I),
    },
    {
        "food_label": "naan",
        "combined_keep": 19,
        "gap_50": 31,
        "cap": 38,
        "commons_categories": ["Category:Garlic naan", "Category:Butter naan", "Category:Cheese naan", "Category:Keema naan", "Category:Peshwari naan", "Category:Naan"],
        "search_terms": ["garlic naan", "butter naan", "tandoori naan", "cheese naan", "plain naan Indian"],
        "openverse_terms": ["garlic naan", "butter naan", "tandoori naan"],
        "include_re": re.compile(r"\b(?:naan)\b", re.I),
        "exclude_re": re.compile(r"\b(?:uzbek|tajik|uyghur|afghan\s+non|persian\s+noon|sangak|barbari|banana\s+bread)\b", re.I),
    },
    {
        "food_label": "kofta",
        "combined_keep": 21,
        "gap_50": 29,
        "cap": 35,
        "commons_categories": ["Category:Malai kofta", "Category:Kofta of India"],
        "search_terms": ["malai kofta", "lauki kofta", "paneer kofta", "nargisi kofta", "kofta curry Indian"],
        "openverse_terms": ["malai kofta", "Indian kofta curry"],
        "include_re": re.compile(r"\b(?:malai\s+kofta|kofta)\b", re.I),
        "exclude_re": re.compile(r"\b(?:turkish|istanbul|ankara|lebanese|armenian|iranian|persian|syrian|iraqi|egyptian|greek|balkan|kebab|kebap|köfte|falafel|tabbouleh)\b", re.I),
    },
    {
        "food_label": "pav_bhaji",
        "combined_keep": 21,
        "gap_50": 29,
        "cap": 35,
        "commons_categories": ["Category:Pav bhaji"],
        "search_terms": ["pav bhaji", "pao bhaji", "mumbai pav bhaji", "butter pav bhaji"],
        "openverse_terms": ["pav bhaji"],
        "include_re": re.compile(r"\b(?:pav\s*bhaji|pao\s*bhaji)\b", re.I),
        "exclude_re": re.compile(r"\b(?:vada\s+pav)\b", re.I),
    },
    {
        "food_label": "pani_puri",
        "combined_keep": 27,
        "gap_50": 23,
        "cap": 28,
        "commons_categories": ["Category:Panipuri"],
        "search_terms": ["pani puri", "panipuri", "golgappa", "puchka", "phuchka"],
        "openverse_terms": ["pani puri", "golgappa"],
        "include_re": re.compile(r"\b(?:pani\s*puri|golgappa|puchka|phuchka)\b", re.I),
        "exclude_re": re.compile(r"\b(?:dahi\s*puri|sev\s*puri)\b", re.I),
    },
    {
        "food_label": "paneer_dish",
        "combined_keep": 28,
        "gap_50": 22,
        "cap": 28,
        "commons_categories": ["Category:Palak paneer", "Category:Shahi paneer", "Category:Paneer tikka", "Category:Matar paneer", "Category:Paneer dishes"],
        "search_terms": ["palak paneer", "paneer butter masala", "kadai paneer", "shahi paneer", "paneer tikka"],
        "openverse_terms": ["palak paneer", "paneer butter masala"],
        "include_re": re.compile(r"\b(?:paneer)\b", re.I),
        "exclude_re": re.compile(r"\b(?:paneer\s+pakora|paneer\s+kathi)\b", re.I),
    },
    {
        "food_label": "jalebi",
        "combined_keep": 28,
        "gap_50": 22,
        "cap": 28,
        "commons_categories": ["Category:Jalebi"],
        "search_terms": ["jalebi sweet", "hot jalebi Indian", "imarti jalebi"],
        "openverse_terms": ["jalebi Indian sweet"],
        "include_re": re.compile(r"\b(?:jalebi|imarti)\b", re.I),
        "exclude_re": re.compile(r"\b(?:gulab\s+jamun|rasgulla)\b", re.I),
    },
    {
        "food_label": "vada_pav",
        "combined_keep": 28,
        "gap_50": 22,
        "cap": 28,
        "commons_categories": ["Category:Vada pav"],
        "search_terms": ["vada pav", "wada pav", "mumbai vada pav", "batata vada pav"],
        "openverse_terms": ["vada pav"],
        "include_re": re.compile(r"\b(?:vada\s*pav|wada\s*pav)\b", re.I),
        "exclude_re": re.compile(r"\b(?:pav\s+bhaji|dabeli|medu\s+vada)\b", re.I),
    },
    {
        "food_label": "dosa",
        "combined_keep": 34,
        "gap_50": 16,
        "cap": 22,
        "commons_categories": ["Category:Masala dosa", "Category:Rava dosa", "Category:Dosa"],
        "search_terms": ["masala dosa", "plain dosa", "mysore masala dosa", "rava dosa"],
        "openverse_terms": ["masala dosa"],
        "include_re": re.compile(r"\b(?:dosa|dosai)\b", re.I),
        "exclude_re": re.compile(r"\b(?:uttapam|idli\s+vada)\b", re.I),
    },
    {
        "food_label": "dhokla",
        "combined_keep": 37,
        "gap_50": 13,
        "cap": 18,
        "commons_categories": ["Category:Dhokla", "Category:Khaman"],
        "search_terms": ["khaman dhokla", "gujarati dhokla", "besan dhokla"],
        "openverse_terms": ["khaman dhokla"],
        "include_re": re.compile(r"\b(?:dhokla|khaman)\b", re.I),
        "exclude_re": re.compile(r"\b(?:thepla|fafda|khandvi)\b", re.I),
    },
    {
        "food_label": "chole_bhature",
        "combined_keep": 42,
        "gap_50": 8,
        "cap": 12,
        "commons_categories": ["Category:Chole bhature"],
        "search_terms": ["chole bhature", "chana bhatura"],
        "openverse_terms": ["chole bhature"],
        "include_re": re.compile(r"\b(?:chole\s*bhature|chana\s*bhatura|chhole\s*bhature)\b", re.I),
        "exclude_re": re.compile(r"\b(?:poori\s+bhaji)\b", re.I),
    },
    {
        "food_label": "biryani",
        "combined_keep": 44,
        "gap_50": 6,
        "cap": 10,
        "commons_categories": ["Category:Lucknowi biryani", "Category:Sindhi biryani", "Category:Thalassery biryani", "Category:Indian biryani"],
        "search_terms": ["Lucknowi biryani", "Thalassery biryani", "Sindhi biryani"],
        "openverse_terms": ["Hyderabadi biryani"],
        "include_re": re.compile(r"\b(?:biryani|biriyani)\b", re.I),
        "exclude_re": re.compile(r"\b(?:pulao|fried\s+rice)\b", re.I),
    },
    {
        "food_label": "pakora",
        "combined_keep": 48,
        "gap_50": 2,
        "cap": 6,
        "commons_categories": ["Category:Bread pakora", "Category:Paneer pakora", "Category:Onion pakora", "Category:Pakora"],
        "search_terms": ["bread pakora", "paneer pakora", "onion pakoda"],
        "openverse_terms": ["onion pakora"],
        "include_re": re.compile(r"\b(?:pakora|pakoda|bhajiya|bhajji)\b", re.I),
        "exclude_re": re.compile(r"\b(?:samosa)\b", re.I),
    },
]


def query_openverse_candidates(query: str, page_size: int = 25) -> list[dict]:
    qs = urllib.parse.urlencode(
        {
            "q": query,
            "license": "cc0,pdm,by,by-sa",
            "page_size": page_size,
        }
    )
    req = urllib.request.Request(f"{OPENVERSE_API}?{qs}", headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except Exception:
            if attempt == 2:
                return []
            time.sleep(1.5)
    else:
        return []

    out: list[dict] = []
    for item in data.get("results", []):
        lic_code = (item.get("license") or "").lower()
        if lic_code not in ALLOWED_OPENVERSE_LICENSES:
            continue
        # Skip wikimedia entries here since we already query Wikimedia directly with cleaner metadata
        if (item.get("source") or "").lower() == "wikimedia":
            continue
        lic_base, lic_base_url = ALLOWED_OPENVERSE_LICENSES[lic_code]
        ver = (item.get("license_version") or "").strip()
        lic_full = f"{lic_base} {ver}".strip() if ver and lic_code in {"by", "by-sa"} else lic_base
        lic_url = (item.get("license_url") or "").strip() or (f"{lic_base_url}{ver}/" if ver and lic_code in {"by", "by-sa"} else lic_base_url)

        tags = " ".join(str(t.get("name", "")) for t in item.get("tags", []) if isinstance(t, dict))
        out.append(
            {
                "api_source": f"Openverse ({item.get('source', 'unknown')})",
                "title": str(item.get("title") or f"openverse_{item.get('id', '')}"),
                "image_url": str(item.get("url") or ""),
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
            }
        )
    return out


def build_v2_contact_sheet(cat: str, rows: list[dict[str, str]], out_path: Path) -> None:
    cols = 4
    cell_w, cell_h = 440, 390
    pad = 16
    banner_h = 68
    grid_rows = max(1, math.ceil(max(1, len(rows)) / cols))
    canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, banner_h + grid_rows * (cell_h + pad) + pad), (245, 248, 246))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    draw.rectangle([(0, 0), (canvas.width, banner_h)], fill=(22, 101, 52))
    draw.text((18, 14), f"NutriScan Stage 2.15 Supplemental v2 — {cat} ({len(rows)} Pending Candidates)", fill=(255, 255, 255), font=font)
    draw.text((18, 38), "All remain PENDING human review (never auto-approved). Inspect clarity & single-dish framing.", fill=(220, 252, 231), font=font)

    for idx, r in enumerate(rows):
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
        draw.text((x0 + 10, ty), f"#{idx + 1:02d} {r['filename']} ({r['image_width']}x{r['image_height']})", fill=(20, 83, 45), font=font)
        draw.text((x0 + 10, ty + 18), f"{r['source_dataset'][:20]} | {r['license'][:22]} | Blur:{r['blur_score']}", fill=(55, 65, 81), font=font)
        draw.text((x0 + 10, ty + 36), f"By: {r['creator_or_attribution'][:46]}", fill=(55, 65, 81), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=90)


SUPP_V2_PAGE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.15 Supplemental v2 — __CAT__</title>
<style>
  body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }
  header { background: #166534; color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 20; }
  header h1 { margin: 0 0 6px 0; font-size: 19px; }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 13px; }
  .btn, .nav-btn { background: #fff; color: #14532d; border: none; border-radius: 6px; padding: 7px 11px; font-weight: 700; cursor: pointer; text-decoration: none; font-size: 12.5px; }
  .wrap { max-width: 1520px; margin: 18px auto; padding: 0 16px 40px 16px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 16px; }
  .card { background: #fff; border: 2px solid #d5e0d8; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }
  .card.state-KEEP { border-color: #16a34a; }
  .card.state-FLAG { border-color: #d97706; }
  .card.state-REJECT { border-color: #dc2626; }
  .img-box { height: 320px; background: #eaeceb; display: flex; align-items: center; justify-content: center; }
  .img-box img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .body { padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; flex: 1; font-size: 12.5px; }
  .head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
  .pill { margin-left: auto; padding: 3px 10px; border-radius: 99px; font-weight: 700; font-size: 11px; background: #e5e7eb; }
  .pill-KEEP { background: #16a34a; color: #fff; }
  .pill-FLAG { background: #d97706; color: #fff; }
  .pill-REJECT { background: #dc2626; color: #fff; }
  .btns { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: auto; padding-top: 8px; }
  .dec-btn { padding: 9px 4px; border: 1.5px solid #cbd5e1; border-radius: 6px; font-weight: 700; cursor: pointer; background: #f8fafc; }
  .dec-btn[data-val="KEEP"].active { background: #16a34a; color: #fff; }
  .dec-btn[data-val="FLAG"].active { background: #d97706; color: #fff; }
  .dec-btn[data-val="REJECT"].active { background: #dc2626; color: #fff; }
  .dec-btn[data-val="pending"].active { background: #475569; color: #fff; }
  .r-in { padding: 7px 9px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12.5px; width: 100%; box-sizing: border-box; }
  @media (max-width: 640px) { .grid { grid-template-columns: 1fr; } }
</style></head>
<body>
<header>
  <h1>Stage 2.15 Supplemental v2 — __CAT__ (__COUNT__ New Candidates | Current Combined KEEP: __COMB_KEEP__)</h1>
  <div class="bar">
    <a class="nav-btn" href="00_supplemental_v2_dashboard_v1.html">← Supplemental v2 Dashboard</a>
    <a class="nav-btn" href="../__SHEET_REL__" target="_blank">Contact Sheet</a>
    <button type="button" class="btn" onclick="exportCatCsv()">Export Category CSV</button>
    <button type="button" class="btn" onclick="exportSafeJson()">Export All Safe-Save JSON</button>
    <span id="statPill">Reviewed: 0 / __COUNT__ | Pending: __COUNT__</span>
  </div>
</header>
<div class="wrap"><div class="grid" id="cardsGrid">__CARDS__</div></div>
<script>
const KEY = 'nutriscan_stage2_15_supp_v2';
const CAT = __CAT_JSON__;
const ROWS = __ROWS_JSON__;
const ALL_META = __ALL_META_JSON__;
function loadS() { try { return JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { return {}; } }
function saveS(s) { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) {} }
function setDec(fn, d) {
  const s = loadS(); const cur = s[fn] || { d: 'pending', r: '' };
  s[fn] = { d, r: cur.r || '', ts: Date.now() }; saveS(s); render();
}
function setNote(fn, r) {
  const s = loadS(); const cur = s[fn] || { d: 'pending', r: '' };
  s[fn] = { d: cur.d || 'pending', r: String(r || ''), ts: Date.now() }; saveS(s);
}
function render() {
  const s = loadS(); let rev = 0, K = 0, F = 0, R = 0;
  ROWS.forEach(row => {
    const st = s[row.filename] || { d: 'pending', r: '' };
    if (st.d !== 'pending') { rev++; if (st.d === 'KEEP') K++; else if (st.d === 'FLAG') F++; else R++; }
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
  const cols = ['food_label','filename','relative_path_from_supp_v2','local_image_path','source_dataset','original_commons_filename','original_source_url','creator_or_attribution','license','license_url','image_width','image_height','blur_score','human_final_decision','human_reason','reviewer_status'];
  const lines = [cols.map(esc).join(',')];
  ROWS.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    const c = { ...r, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
    lines.push(cols.map(k => esc(c[k])).join(','));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = CAT + '_supplemental_v2_review.csv';
  a.click();
}
function exportSafeJson() {
  const s = loadS(); const decisions = {};
  ALL_META.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    decisions[r.filename] = { food_label: r.food_label, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify({ schema_version: 'stage2_15_supp_v2', exported_at: new Date().toISOString(), decisions }, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_15_supplemental_v2_safe_save.json';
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
</body></html>
"""


def main() -> None:
    before_imm = collect_immutable_snapshot()

    # Load ALL existing 783 Stage 2 + 211 Stage 2.11 records to prevent ANY duplicate
    existing_file_keys: set[str] = set()
    existing_urls: set[str] = set()
    existing_sha256: set[str] = set()
    existing_dhashes: list[tuple[str, int]] = []

    for r in read_csv_rows(MANIFEST_V1_CSV):
        existing_file_keys.add(normalize_commons_file_key(r["original_source_url"]))
        existing_urls.add(r["original_source_url"].strip())
        existing_sha256.add(r["sha256"])
        if r["dhash"]:
            existing_dhashes.append((r["image_id"], int(r["dhash"], 16)))

    for r in read_csv_rows(OUT_SUPP_MANIFEST_CSV):
        existing_file_keys.add(normalize_commons_file_key(r["original_source_url"]))
        existing_urls.add(r["original_source_url"].strip())
        existing_sha256.add(r["sha256"])
        if r["dhash"]:
            existing_dhashes.append((r["candidate_id"], int(r["dhash"], 16)))

    SUPP_V2_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_V2_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_V2_VISUAL_DIR.mkdir(parents=True, exist_ok=True)

    manifest_out: list[dict[str, str]] = []
    audit_out: list[dict[str, str]] = []
    review_out: list[dict[str, str]] = []
    per_cat_stats: dict[str, dict[str, object]] = {}

    for cfg in CATEGORY_PLAN:
        cat = str(cfg["food_label"])
        cap = int(cfg["cap"])
        cat_dir = SUPP_V2_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)

        # 1) Wikimedia Commons official API first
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

        commons_metas = fetch_metadata_batch(ordered_titles)
        for m in commons_metas:
            m["api_source"] = "Wikimedia Commons"

        # 2) Openverse official API (commercial open-licensed supplementary)
        ov_metas: list[dict] = []
        seen_ov_urls: set[str] = set()
        for q in cfg["openverse_terms"]:
            for item in query_openverse_candidates(str(q), page_size=25):
                su = item["source_url"]
                if su and su not in seen_ov_urls:
                    seen_ov_urls.add(su)
                    ov_metas.append(item)

        all_candidates = commons_metas + ov_metas
        cat_kept: list[dict[str, str]] = []
        skip_counts: Counter[str] = Counter()

        for m in all_candidates:
            if len(cat_kept) >= cap:
                break

            title = m["title"]
            src_url = m["source_url"]
            file_key = normalize_commons_file_key(src_url or title) if "commons.wikimedia.org" in src_url else src_url.strip()
            combined_txt = f"{title} {m['description']} {m['categories']}"

            skip_reason = ""
            if src_url.strip() in existing_urls or file_key in existing_file_keys:
                skip_reason = "already_in_stage2_or_supplemental_v1_or_v2"
            elif m["size"] > MAX_BYTES or m["size"] < 2048:
                skip_reason = f"file_size_out_of_range({m['size']})"
            elif min(m["width"], m["height"]) < MIN_HEIGHT:
                skip_reason = f"low_resolution({m['width']}x{m['height']})"
            elif NON_PHOTO_TITLE_RE.search(title) or STRICT_REJECT_DESC_RE.search(combined_txt):
                skip_reason = "rejected_thali_platter_collage_or_non_photo"
            elif DISALLOWED_LICENSE_RE.search(m["license"]) or not ALLOWED_LICENSE_RE.match(m["license"].strip()):
                skip_reason = f"disallowed_or_unclear_license({m['license']})"
            elif not m["license_url"]:
                skip_reason = f"missing_license_url({m['license']})"
            elif not m["creator"] or m["creator"].strip().lower() in {"unknown", "anonymous"}:
                skip_reason = "missing_creator_attribution"
            elif cfg["exclude_re"].search(combined_txt):
                skip_reason = "excluded_unrelated_region_or_dish"
            elif not cfg["include_re"].search(combined_txt):
                skip_reason = "missing_target_dish_keyword"

            if skip_reason:
                skip_counts[skip_reason.split("(", 1)[0]] += 1
                audit_out.append(
                    {
                        "food_label": cat,
                        "api_source": m["api_source"],
                        "original_filename": title,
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
            ext = safe_extension(m["mime"]) if "/" in m["mime"] else (".png" if "png" in m["mime"].lower() else ".jpg")
            local_fn = f"{cat}_v2_{idx_num:04d}{ext}"
            local_p = cat_dir / local_fn

            ok, dl_err = download_binary(m["image_url"], local_p)
            if not ok:
                skip_counts["download_error"] += 1
                audit_out.append(
                    {
                        "food_label": cat,
                        "api_source": m["api_source"],
                        "original_filename": title,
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
                        "api_source": m["api_source"],
                        "original_filename": title,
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

            existing_urls.add(src_url.strip())
            existing_file_keys.add(file_key)
            existing_sha256.add(img_sha)
            existing_dhashes.append((local_fn, dhash_int))

            rel_from_v2 = f"{cat}/{local_fn}"
            row_obj = {
                "candidate_id": Path(local_fn).stem,
                "food_label": cat,
                "filename": local_fn,
                "relative_path_from_supp_v2": rel_from_v2,
                "local_image_path": str(local_p),
                "source_dataset": m["api_source"],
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
                "human_final_decision": "pending",
                "human_reason": "",
                "reviewer_status": "pending",
            }
            cat_kept.append(row_obj)
            manifest_out.append(row_obj)
            review_out.append(
                {
                    "food_label": cat,
                    "filename": local_fn,
                    "relative_path_from_supp_v2": rel_from_v2,
                    "local_image_path": str(local_p),
                    "source_dataset": m["api_source"],
                    "original_commons_filename": title,
                    "original_source_url": src_url,
                    "creator_or_attribution": m["creator"],
                    "license": m["license"],
                    "license_url": m["license_url"],
                    "image_width": str(actual_w),
                    "image_height": str(actual_h),
                    "blur_score": str(blur_sc),
                    "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT6",
                    "human_final_decision": "pending",
                    "human_reason": "",
                    "reviewer_status": "pending",
                }
            )
            audit_out.append(
                {
                    "food_label": cat,
                    "api_source": m["api_source"],
                    "original_filename": title,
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
            time.sleep(0.1)

        sheet_p = SUPP_V2_SHEETS_DIR / f"{cat}_candidates_v2_sheet_v1.jpg"
        build_v2_contact_sheet(cat, cat_kept, sheet_p)

        per_cat_stats[cat] = {
            "combined_keep": cfg["combined_keep"],
            "gap_50": cfg["gap_50"],
            "collected": len(cat_kept),
            "skips": dict(skip_counts),
            "sheet": f"contact_sheets/{sheet_p.name}",
            "rows": cat_kept,
        }
        print(f"[{cat}] comb_keep={cfg['combined_keep']} gap={cfg['gap_50']} collected={len(cat_kept)}")

    if manifest_out:
        write_csv_rows(OUT_V2_MANIFEST_CSV, list(manifest_out[0].keys()), manifest_out)
        write_csv_rows(OUT_V2_REVIEW_CSV, list(review_out[0].keys()), review_out)
    else:
        write_csv_rows(OUT_V2_MANIFEST_CSV, ["candidate_id", "food_label", "filename"], [])
        write_csv_rows(OUT_V2_REVIEW_CSV, ["food_label", "filename", "human_final_decision"], [])

    write_csv_rows(OUT_V2_AUDIT_CSV, list(audit_out[0].keys()), audit_out)

    # Render HTML review pages + dashboard
    all_meta_json = json.dumps(review_out, ensure_ascii=False)
    dash_rows_html: list[str] = []
    for cfg in CATEGORY_PLAN:
        cat = str(cfg["food_label"])
        st = per_cat_stats[cat]
        cat_rows = st["rows"]
        cards_html = "".join(
            f"""<article class="card state-pending" data-fn="{html.escape(r['filename'])}">
              <div class="img-box"><a href="../{html.escape(r['relative_path_from_supp_v2'])}" target="_blank"><img src="../{html.escape(r['relative_path_from_supp_v2'])}" loading="lazy" /></a></div>
              <div class="body">
                <div class="head"><strong>#{idx:02d} {html.escape(r['filename'])}</strong><span class="pill">PENDING</span></div>
                <div><strong>Source:</strong> {html.escape(r['source_dataset'])} | <strong>Dims:</strong> {html.escape(r['image_width'])}x{html.escape(r['image_height'])} | <strong>Blur:</strong> {html.escape(r['blur_score'])}</div>
                <div><strong>Creator:</strong> {html.escape(r['creator_or_attribution'])} | <strong>License:</strong> {html.escape(r['license'])} (<a href="{html.escape(r['license_url'])}" target="_blank">URL</a>)</div>
                <div><strong>Source URL:</strong> <a href="{html.escape(r['original_source_url'])}" target="_blank">{html.escape(r['original_source_url'])}</a></div>
                <div class="btns">
                  <button type="button" class="dec-btn" data-fn="{html.escape(r['filename'])}" data-val="KEEP">KEEP</button>
                  <button type="button" class="dec-btn" data-fn="{html.escape(r['filename'])}" data-val="FLAG">FLAG</button>
                  <button type="button" class="dec-btn" data-fn="{html.escape(r['filename'])}" data-val="REJECT">REJECT</button>
                  <button type="button" class="dec-btn active" data-fn="{html.escape(r['filename'])}" data-val="pending">pending</button>
                </div>
                <input type="text" class="r-in" data-fn="{html.escape(r['filename'])}" placeholder="Human reason / note" value="" />
              </div>
            </article>"""
            for idx, r in enumerate(cat_rows, start=1)
        )
        if not cat_rows:
            cards_html = f'<div style="background:#fff;padding:24px;border-radius:8px;border:1px solid #d5e0d8;">0 new clean candidates met strict open-license & non-duplicate rules for <strong>{html.escape(cat)}</strong>.</div>'

        page = (
            SUPP_V2_PAGE_TEMPLATE.replace("__CAT__", html.escape(cat))
            .replace("__COUNT__", str(len(cat_rows)))
            .replace("__COMB_KEEP__", str(cfg["combined_keep"]))
            .replace("__SHEET_REL__", html.escape(str(st["sheet"])))
            .replace("__CARDS__", cards_html)
            .replace("__CAT_JSON__", json.dumps(cat))
            .replace("__ROWS_JSON__", json.dumps(cat_rows, ensure_ascii=False))
            .replace("__ALL_META_JSON__", all_meta_json)
        )
        cat_html = f"{cat}_v2_review_v1.html"
        (SUPP_V2_VISUAL_DIR / cat_html).write_text(page, encoding="utf-8")

        dash_rows_html.append(
            f"<tr><td><strong>{html.escape(cat)}</strong></td><td>{cfg['combined_keep']}</td><td>{cfg['gap_50']}</td>"
            f"<td>{len(cat_rows)}</td><td>{len(cat_rows)} pending</td>"
            f'<td><a href="{html.escape(cat_html)}">Open Visual Review</a></td>'
            f'<td><a href="../{html.escape(str(st["sheet"]))}" target="_blank">Contact Sheet</a></td></tr>'
        )

    dash_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.15 Supplemental v2 Review Dashboard</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }}
  header {{ background: #166534; color: #fff; padding: 18px 24px; }}
  .wrap {{ max-width: 1250px; margin: 20px auto; padding: 0 16px 40px 16px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d5e0d8; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }}
  th {{ background: #e8f4ec; color: #14532d; }}
  a {{ color: #15803d; font-weight: 700; }}
</style></head><body>
<header><h1>Stage 2.15 Supplemental v2 Candidate Review Dashboard ({len(manifest_out)} New Pending Candidates)</h1>
<div>Strict open-license + anti-thali + deduped against all 994 existing Stage 2/2.11 images | All candidates remain PENDING</div></header>
<div class="wrap">
<p>Review CSV: <a href="../human_review_supplemental_v2_v1.csv">human_review_supplemental_v2_v1.csv</a> | Manifest: <a href="../supplemental_v2_candidate_manifest_v1.csv">supplemental_v2_candidate_manifest_v1.csv</a></p>
<table><thead><tr><th>Category</th><th>Current Combined KEEP</th><th>Gap to 50</th><th>Collected v2</th><th>Status</th><th>Visual Review</th><th>Contact Sheet</th></tr></thead>
<tbody>{''.join(dash_rows_html)}</tbody></table>
</div></body></html>"""
    (SUPP_V2_VISUAL_DIR / "00_supplemental_v2_dashboard_v1.html").write_text(dash_html, encoding="utf-8")

    # Write supplemental_v2 collection report
    lic_c = Counter(r["license"] for r in manifest_out)
    src_c = Counter(r["source_dataset"] for r in manifest_out)
    lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.15: Supplemental v2 Image Collection Report (v1)",
        "==========================================================================================",
        f"- Generated at                   : {now_iso()}",
        f"- Total collected candidates     : {len(manifest_out)} (all strictly pending human review)",
        f"- Total candidates audited       : {len(audit_out)}",
        f"- API source breakdown           : {dict(src_c)}",
        f"- License breakdown              : {dict(lic_c)}",
        "",
        "Category         | Combined KEEP | Gap to 50 | Collected v2 | Max Possible If All Kept",
        "-----------------+---------------+-----------+--------------+-------------------------",
    ]
    for cfg in CATEGORY_PLAN:
        c = str(cfg["food_label"])
        col = int(per_cat_stats[c]["collected"])
        lines.append(
            f"{c:16s} | {int(cfg['combined_keep']):13d} | {int(cfg['gap_50']):9d} | {col:12d} | {int(cfg['combined_keep']) + col:24d}"
        )
    lines.append("")
    OUT_V2_REPORT_TXT.write_text("\n".join(lines), encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    print(f"Total Stage 2.15 supplemental_v2 collected: {len(manifest_out)} pending")
    print("STAGE2_15_COLLECTION_OK")


if __name__ == "__main__":
    main()
