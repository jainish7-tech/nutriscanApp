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
    DISALLOWED_LICENSE_RE,
    NON_PHOTO_TITLE_RE,
    USER_AGENT,
    safe_extension,
)
from collect_stage2_11_supplemental import (
    MAX_BYTES,
    MIN_HEIGHT,
    NEAR_DUP_MAX_BITS,
    OUT_SUPP_MANIFEST_CSV,
    download_binary,
    fetch_metadata_batch,
    normalize_commons_file_key,
    search_commons_files_ext,
)
from collect_stage2_15_supplemental_v2 import ALLOWED_OPENVERSE_LICENSES, OPENVERSE_API, OUT_V2_MANIFEST_CSV, STRICT_REJECT_DESC_RE
from collect_stage2_17_supplemental_v3 import OUT_V3_MANIFEST_CSV, query_openverse_pages, query_wikipedia_images
from consolidate_stage2_9_final_dataset import MANIFEST_V1_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows


SUPP_V4_DIR = DATASET_DIR / "supplemental_v4"
SUPP_V4_SHEETS_DIR = SUPP_V4_DIR / "contact_sheets"
SUPP_V4_VISUAL_DIR = SUPP_V4_DIR / "visual_review"

OUT_V4_MANIFEST_CSV = SUPP_V4_DIR / "supplemental_v4_candidate_manifest_v1.csv"
OUT_V4_AUDIT_CSV = SUPP_V4_DIR / "supplemental_v4_source_license_audit_v1.csv"
OUT_V4_REVIEW_CSV = SUPP_V4_DIR / "human_review_supplemental_v4_v1.csv"
OUT_V4_REPORT_TXT = SUPP_V4_DIR / "supplemental_v4_collection_report_v1.txt"

EXTRA_ANTI_CONTAMINATION_RE = re.compile(
    r"(?:\bnaan\s+pizza\b|\bpizza\b|\bburger\b|\bsandwich\b|\btortilla\b|\bburrito\b|\btaco\b|"
    r"\bmenu\s+card\b|\bfood\s+menu\b|\byellow\s+dal\s+museo\b|\bboeing\b|\blufthansa\b|"
    r"\bcooking\s+recipe\s+book\b|\bscreenshot\b|\binstagram\b|\bwatermark\b|\bshutterstock\b|\bgetty\b)",
    re.I,
)

V4_TARGETS = [
    {
        "food_label": "dabeli",
        "combined_keep": 14,
        "pending_prior": 1,
        "cap": 30,
        "commons_searches": ["dabeli pav", "kutchi snack dabeli", "kacchi dabeli", "dabheli"],
        "wiki_pages": [("gu", "દાબેલી"), ("mr", "दाबेली"), ("hi", "दाबेली")],
        "openverse_terms": ["kutchi dabeli", "kachchi dabeli", "dabeli pav", "dabeli"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:dabeli|dabheli|kutchi\s*dabeli|દાબેલી|दाबेली)", re.I),
        "exclude_re": re.compile(r"\b(?:yopougon|rue\s+dabeli|ivory\s+coast|abidjan|khallit|al-dabe|fleurs|pav\s+bhaji|vada\s+pav|burger|d-abe)\b", re.I),
    },
    {
        "food_label": "kathi_roll",
        "combined_keep": 18,
        "pending_prior": 32,
        "cap": 20,
        "commons_searches": ["kolkata kati roll", "paneer kati roll", "egg kathi roll"],
        "wiki_pages": [("bn", "কাঠি_রোল"), ("en", "Kati_roll")],
        "openverse_terms": ["kolkata kati roll", "paneer kathi roll", "egg kati roll", "kathi roll", "kati roll"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:kathi\s*roll|kati\s*roll|kaathi\s*roll|kathi_roll|kati_roll|কাঠি|काठी)", re.I),
        "exclude_re": re.compile(r"\b(?:sushi|spring\s+roll|cinnamon\s+roll|toilet\s+roll|film\s+roll|burrito|shawarma|city\s+bus|trishaw|rickshaw)\b", re.I),
    },
    {
        "food_label": "kofta",
        "combined_keep": 21,
        "pending_prior": 30,
        "cap": 20,
        "commons_searches": ["lauki kofta", "paneer kofta curry", "malai kofta curry"],
        "wiki_pages": [("en", "Malai_kofta"), ("hi", "कोफ्ता")],
        "openverse_terms": ["paneer kofta", "lauki kofta", "malai kofta", "kofta curry"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:malai\s+kofta|lauki\s+kofta|paneer\s+kofta|nargisi\s+kofta|kofta\s+curry|कोफ्ता|কোফতা)", re.I),
        "exclude_re": re.compile(
            r"\b(?:turkish|istanbul|ankara|izmir|lebanese|armenian|iranian|persian|syrian|iraqi|egyptian|"
            r"greek|balkan|bulgarian|kebab|kebap|köfte|çiğ\s*köfte|izgara|adana|koobideh|falafel|tabbouleh|"
            r"lahmacun|baklava|kibbeh|cevap|börek|swedish\s+meatball)\b",
            re.I,
        ),
    },
    {
        "food_label": "dal",
        "combined_keep": 11,
        "pending_prior": 45,
        "cap": 40,
        "commons_searches": ["dal tadka bowl", "dal makhani bowl", "toor dal curry"],
        "wiki_pages": [("en", "Dal_makhani"), ("en", "Dal"), ("hi", "दाल")],
        "openverse_terms": ["dal tadka", "dal makhani", "dal fry", "toor dal", "chana dal", "moong dal"],
        "openverse_pages": 4,
        "include_re": re.compile(r"\b(?:dal\s+tadka|dal\s+makhani|dal\s+fry|toor\s+dal|chana\s+dal|moong\s+dal|masoor\s+dal|urad\s+dal|yellow\s+dal|indian\s+dal)\b", re.I),
        "exclude_re": re.compile(r"\b(?:dal\s+lake|kashmir|dalmatian|dallas|salvador|museo|alfa\s+romeo|petal|pedal|medal|thali|buffet|bati)\b", re.I),
    },
    {
        "food_label": "naan",
        "combined_keep": 19,
        "pending_prior": 38,
        "cap": 40,
        "commons_searches": ["butter naan flatbread", "garlic butter naan", "tandoori naan india"],
        "wiki_pages": [("en", "Naan"), ("hi", "नान")],
        "openverse_terms": ["garlic naan", "butter naan", "tandoori naan", "plain naan", "cheese naan"],
        "openverse_pages": 4,
        "include_re": re.compile(r"\b(?:garlic\s+naan|butter\s+naan|tandoori\s+naan|plain\s+naan|cheese\s+naan|peshwari\s+naan|naan\s+bread)\b", re.I),
        "exclude_re": re.compile(r"\b(?:pizza|uzbek|tajik|uyghur|afghan|persian|sangak|barbari|banana\s+bread|street\s+sign|restaurant\s+exterior|storefront)\b", re.I),
    },
    {
        "food_label": "pav_bhaji",
        "combined_keep": 21,
        "pending_prior": 35,
        "cap": 40,
        "commons_searches": ["mumbai pav bhaji", "bhaji pav india"],
        "wiki_pages": [("en", "Pav_bhaji"), ("mr", "पावभाजी"), ("hi", "पाव_भाजी")],
        "openverse_terms": ["pav bhaji", "mumbai pav bhaji", "paav bhaji", "bhaji pav"],
        "openverse_pages": 5,
        "include_re": re.compile(r"(?:pav\s*bhaji|paav\s*bhaji|bhaji\s*pav|पाव\s*भाजी|पावभाजी)", re.I),
        "exclude_re": re.compile(r"\b(?:dabeli|vada\s*pav|wada\s*pav|misal\s*pav|ragda)\b", re.I),
    },
]


def attribution_note(lic: str, creator: str, src_url: str) -> str:
    low = lic.lower()
    if "cc0" in low or "public domain" in low or "pdm" in low:
        return f"No legal attribution required ({lic}); credit retained: {creator} ({src_url}). Commercial use permitted."
    if "by-sa" in low:
        return f"Credit '{creator}', link license ({lic}) & source ({src_url}); distribute derivatives under matching ShareAlike terms. Commercial use permitted."
    if "by" in low:
        return f"Credit '{creator}', link license ({lic}) & source ({src_url}), indicate if changes made. Commercial use permitted."
    return "Verify license terms manually"


def build_v4_contact_sheet(cat: str, rows: list[dict[str, str]], out_path: Path) -> None:
    cols = 4
    cell_w, cell_h = 440, 390
    pad = 16
    banner_h = 70
    grid_rows = max(1, math.ceil(max(1, len(rows)) / cols))
    canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, banner_h + grid_rows * (cell_h + pad) + pad), (245, 248, 246))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    draw.rectangle([(0, 0), (canvas.width, banner_h)], fill=(15, 82, 87))
    draw.text((18, 14), f"NutriScan Stage 2.21 Supplemental v4 — {cat} ({len(rows)} New Pending Candidates)", fill=(255, 255, 255), font=font)
    draw.text((18, 38), "Commercial-use CC/PD verified & deduped against all 1,339 existing records. Human review required.", fill=(204, 251, 241), font=font)

    if not rows:
        draw.text((24, banner_h + 24), f"No additional non-duplicate open-license candidates available for '{cat}' without lowering standards.", fill=(120, 53, 15), font=font)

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
        draw.text((x0 + 10, ty), f"#{idx + 1:02d} {r['filename']} ({r['image_width']}x{r['image_height']})", fill=(15, 82, 87), font=font)
        draw.text((x0 + 10, ty + 18), f"{r['source_dataset'][:22]} | {r['license'][:20]} | Comm:{r['commercial_use_permitted']}", fill=(55, 65, 81), font=font)
        draw.text((x0 + 10, ty + 36), f"By: {r['creator_or_attribution'][:46]}", fill=(55, 65, 81), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=90)


SUPP_V4_PAGE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.21 Supplemental v4 — __CAT__</title>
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
  <h1>Stage 2.21 Supplemental v4 — __CAT__ (__COUNT__ New Candidates | Confirmed KEEP: __COMB_KEEP__)</h1>
  <div class="bar">
    <a class="nav-btn" href="00_supplemental_v4_dashboard_v1.html">← Supplemental v4 Dashboard</a>
    <a class="nav-btn" href="../../human_review_hub_v2/00_master_review_workspace_v2.html">Master Hub v2</a>
    <a class="nav-btn" href="../__SHEET_REL__" target="_blank">Contact Sheet</a>
    <button type="button" class="btn" onclick="exportCatCsv()">Export Category CSV</button>
    <button type="button" class="btn" onclick="exportSafeJson()">Export All Safe-Save JSON</button>
    <span id="statPill">Reviewed: 0 / __COUNT__ | Pending: __COUNT__</span>
  </div>
</header>
<div class="wrap"><div class="grid" id="cardsGrid">__CARDS__</div></div>
<script>
const KEY = 'nutriscan_stage2_21_supp_v4';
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
  const cols = ['food_label','filename','relative_path_from_supp_v4','local_image_path','source_dataset','original_commons_filename','original_source_url','creator_or_attribution','license','license_url','commercial_use_permitted','attribution_requirement','image_width','image_height','blur_score','human_final_decision','human_reason','reviewer_status'];
  const lines = [cols.map(esc).join(',')];
  ROWS.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    const c = { ...r, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
    lines.push(cols.map(k => esc(c[k])).join(','));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = CAT + '_supplemental_v4_review.csv';
  a.click();
}
function exportSafeJson() {
  const s = loadS(); const decisions = {};
  ALL_META.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    decisions[r.filename] = { food_label: r.food_label, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify({ schema_version: 'stage2_21_supp_v4', exported_at: new Date().toISOString(), decisions }, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_21_supplemental_v4_safe_save.json';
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
    SUPP_V4_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_V4_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    SUPP_V4_VISUAL_DIR.mkdir(parents=True, exist_ok=True)

    # Clear old files inside supplemental_v4 cleanly
    for cat_cfg in V4_TARGETS:
        cdir = SUPP_V4_DIR / cat_cfg["food_label"]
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

    for r in read_csv_rows(MANIFEST_V1_CSV):
        u = (r.get("original_source_url") or "").strip()
        if u:
            known_urls.add(u)
            if "File:" in u:
                known_titles.add(normalize_commons_file_key(u))
                st = slug_title(u.split("File:", 1)[1])
                cr = (r.get("creator_or_attribution") or "").strip().lower()
                if cr and st:
                    known_creator_titles.add((cr, st))
            known_flickr_ids.update(extract_flickr_ids(u))
        if r.get("sha256"):
            known_hashes.add(r["sha256"].strip())
        if r.get("dhash"):
            try:
                known_dhashes.append(int(r["dhash"].strip(), 16))
            except Exception:
                pass
        elif (r.get("reviewed_relative_path") or r.get("relative_image_path")):
            lp = DATASET_DIR / (r.get("reviewed_relative_path") or r.get("relative_image_path"))
            if lp.is_file():
                known_hashes.add(sha256_file(lp))
                try:
                    with Image.open(lp) as im:
                        known_dhashes.append(compute_dhash(im))
                except Exception:
                    pass

    for csv_p in (
        DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
        OUT_SUPP_MANIFEST_CSV,
        OUT_V2_MANIFEST_CSV,
        OUT_V3_MANIFEST_CSV,
    ):
        if csv_p.exists():
            for r in read_csv_rows(csv_p):
                u = (r.get("original_source_url") or "").strip()
                cr = (r.get("creator_or_attribution") or "").strip().lower()
                if u:
                    known_urls.add(u)
                    if "File:" in u:
                        known_titles.add(normalize_commons_file_key(u))
                        st = slug_title(u.split("File:", 1)[1])
                        if cr and st:
                            known_creator_titles.add((cr, st))
                    known_flickr_ids.update(extract_flickr_ids(u))
                if r.get("original_commons_filename"):
                    t = r["original_commons_filename"].strip()
                    known_titles.add(normalize_commons_file_key(t))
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

    manifest_rows: list[dict[str, str]] = []
    audit_rows: list[dict[str, str]] = []
    review_rows: list[dict[str, str]] = []
    summary_stats: dict[str, dict] = {}
    serial = 0

    for cfg in V4_TARGETS:
        cat = cfg["food_label"]
        cap = cfg["cap"]
        cat_dir = SUPP_V4_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        cat_rows: list[dict[str, str]] = []
        skip_counts: Counter = Counter()
        evaluated = 0

        candidates: list[dict] = []
        seen_batch: set[str] = set()

        # 1. Openverse commercial-use licensed candidates (Flickr, WordPress, etc.)
        for term in cfg["openverse_terms"]:
            for it in query_openverse_pages(term, max_pages=cfg["openverse_pages"]):
                key = str(it.get("source_url") or it.get("image_url") or "")
                if key and key not in seen_batch:
                    seen_batch.add(key)
                    candidates.append(it)

        # 2. Regional Wikipedia pages + Commons searches
        wp_titles: list[str] = []
        for lang, page in cfg["wiki_pages"]:
            wp_titles.extend(query_wikipedia_images(lang, page))
        for q in cfg["commons_searches"]:
            wp_titles.extend(search_commons_files_ext(q, limit=40))

        unique_cm: list[str] = []
        cm_seen: set[str] = set()
        for t in wp_titles:
            nk = normalize_commons_file_key(t)
            if nk not in cm_seen and not NON_PHOTO_TITLE_RE.search(t):
                cm_seen.add(nk)
                unique_cm.append(t)

        if unique_cm:
            for m in fetch_metadata_batch(unique_cm):
                key = str(m.get("source_url") or m.get("title") or "")
                if key and key not in seen_batch:
                    seen_batch.add(key)
                    m["api_source"] = "Wikimedia Commons / Wikipedia"
                    candidates.append(m)

        for cand in candidates:
            if len(cat_rows) >= cap:
                break
            evaluated += 1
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
            if (
                src_url in known_urls
                or (title.startswith("File:") and normalize_commons_file_key(title) in known_titles)
                or (cand_fids & known_flickr_ids)
                or (creator and cand_ct in known_creator_titles)
            ):
                reason = "already_in_existing_datasets"
            elif not lic or DISALLOWED_LICENSE_RE.search(lic) or not ALLOWED_LICENSE_RE.search(lic):
                reason = "license_unclear_or_noncommercial"
            elif not lic_url:
                reason = "missing_license_url"
            elif not creator or creator.lower() in {"unknown", "anonymous"}:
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
                fname = f"{cat}_v4_{len(cat_rows) + 1:04d}{ext}"
                tmp_path = cat_dir / fname
                ok_dl, err_dl = download_binary(img_url, tmp_path)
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
                                w, h = im.size
                                dh = compute_dhash(im)
                                blur = round(compute_blur_score(im), 2)
                        except Exception:
                            tmp_path.unlink(missing_ok=True)
                            reason = "unreadable_image"
                            w = h = dh = 0
                            blur = 0.0
                        if not reason:
                            if min(w, h) < MIN_HEIGHT:
                                tmp_path.unlink(missing_ok=True)
                                reason = "low_resolution"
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
                                    known_flickr_ids.update(extract_flickr_ids(src_url) | extract_flickr_ids(title))
                                    if creator:
                                        known_creator_titles.add((creator.lower(), slug_title(title)))
                                    if title.startswith("File:"):
                                        known_titles.add(normalize_commons_file_key(title))
                                    status = "SELECTED_PENDING"
                                    reason = "verified_commercial_cc_unique_single_dish"
                                    serial += 1
                                    attr_req = attribution_note(lic, creator, src_url)
                                    row = {
                                        "candidate_id": f"{cat}_v4_{len(cat_rows) + 1:04d}",
                                        "food_label": cat,
                                        "filename": fname,
                                        "relative_path_from_supp_v4": f"{cat}/{fname}",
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
                                        "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT6",
                                        "collected_at": now_iso(),
                                    }
                                    cat_rows.append(row)
                                    manifest_rows.append(row)
                                    review_rows.append(
                                        {
                                            "food_label": cat,
                                            "filename": fname,
                                            "relative_path_from_supp_v4": f"{cat}/{fname}",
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
                                            "duplicate_check_status": "PASS_UNIQUE_SHA_AND_DHASH_GT6",
                                            "human_final_decision": "pending",
                                            "human_reason": "",
                                            "reviewer_status": "pending",
                                        }
                                    )
            if status != "SELECTED_PENDING":
                skip_counts[reason] += 1
            audit_rows.append(
                {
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
            )

        sheet_path = SUPP_V4_SHEETS_DIR / f"{cat}_candidates_v4_sheet_v1.jpg"
        build_v4_contact_sheet(cat, cat_rows, sheet_path)
        summary_stats[cat] = {"evaluated": evaluated, "collected": len(cat_rows), "skips": dict(skip_counts)}
        print(f"[{cat}] evaluated={evaluated} collected_v4={len(cat_rows)} skips={dict(skip_counts)}", flush=True)

    man_cols = [
        "candidate_id", "food_label", "filename", "relative_path_from_supp_v4", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permitted", "attribution_requirement",
        "image_width", "image_height", "sha256", "dhash", "blur_score", "duplicate_check_status", "collected_at",
    ]
    rev_cols = [
        "food_label", "filename", "relative_path_from_supp_v4", "local_image_path",
        "source_dataset", "original_commons_filename", "original_source_url", "creator_or_attribution",
        "license", "license_url", "commercial_use_permitted", "attribution_requirement",
        "image_width", "image_height", "blur_score", "duplicate_check_status",
        "human_final_decision", "human_reason", "reviewer_status",
    ]
    aud_cols = ["food_label", "api_source", "title", "original_source_url", "license", "license_url", "creator_or_attribution", "commercial_use_permitted", "audit_status", "reason"]

    write_csv_rows(OUT_V4_MANIFEST_CSV, man_cols, manifest_rows)
    write_csv_rows(OUT_V4_REVIEW_CSV, rev_cols, review_rows)
    write_csv_rows(OUT_V4_AUDIT_CSV, aud_cols, audit_rows)

    all_meta = json.dumps(review_rows)
    dash_rows_html = []
    for cfg in V4_TARGETS:
        cat = cfg["food_label"]
        c_rows = [r for r in review_rows if r["food_label"] == cat]
        cards = []
        for idx, r in enumerate(c_rows, start=1):
            img_rel = f"../{r['relative_path_from_supp_v4']}"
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
                f'<strong>No additional legitimate open-license candidates found for {html.escape(cat)}.</strong> All audited hits across Openverse and Wikimedia Commons were already collected in Stage 2 / v2 / v3, non-food matches, or duplicates. Rather than lowering quality or licensing standards, {html.escape(cat)} retains its existing confirmed + v3 candidate pool.'
                '</div>'
            )
        page_html = (
            SUPP_V4_PAGE_TEMPLATE
            .replace("__CAT__", html.escape(cat))
            .replace("__COUNT__", str(len(c_rows)))
            .replace("__COMB_KEEP__", str(cfg["combined_keep"]))
            .replace("__SHEET_REL__", f"contact_sheets/{cat}_candidates_v4_sheet_v1.jpg")
            .replace("__CARDS__", "\n".join(cards) if cards else empty_note)
            .replace("__CAT_JSON__", json.dumps(cat))
            .replace("__ROWS_JSON__", json.dumps(c_rows))
            .replace("__ALL_META_JSON__", all_meta)
        )
        (SUPP_V4_VISUAL_DIR / f"{cat}_v4_review_v1.html").write_text(page_html, encoding="utf-8")
        dash_rows_html.append(
            f"<tr><td><strong>{html.escape(cat)}</strong></td><td>{cfg['combined_keep']}</td><td>{cfg['pending_prior']}</td>"
            f"<td>{len(c_rows)}</td><td>{len(c_rows)} pending</td>"
            f"<td><a href=\"{cat}_v4_review_v1.html\">Open Visual Review</a></td>"
            f"<td><a href=\"../contact_sheets/{cat}_candidates_v4_sheet_v1.jpg\" target=\"_blank\">Contact Sheet</a></td></tr>"
        )

    dash_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.21 Supplemental v4 Review Dashboard</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }}
  header {{ background: #0f5257; color: #fff; padding: 18px 24px; }}
  .wrap {{ max-width: 1250px; margin: 20px auto; padding: 0 16px 40px 16px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d5e0d8; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }}
  th {{ background: #e6f4f4; color: #0f5257; }}
  a {{ color: #0f766e; font-weight: 700; }}
</style></head><body>
<header><h1>Stage 2.21 Supplemental v4 Expanded Open-License Review Dashboard ({len(review_rows)} New Pending Candidates)</h1>
<div>Commercial-use CC0/PDM/CC-BY/CC-BY-SA verified &amp; deduped against all 1,339 prior records | All remain PENDING</div></header>
<div class="wrap">
<p><a href="../../human_review_hub_v2/00_master_review_workspace_v2.html">&larr; Back to Master Hub v2</a> | Review CSV: <a href="../human_review_supplemental_v4_v1.csv">human_review_supplemental_v4_v1.csv</a> | Source/License Audit: <a href="../supplemental_v4_source_license_audit_v1.csv">supplemental_v4_source_license_audit_v1.csv</a></p>
<table><thead><tr><th>Category</th><th>Confirmed KEEP</th><th>Prior Pending (v2/v3)</th><th>Collected v4</th><th>Status</th><th>Visual Review</th><th>Contact Sheet</th></tr></thead>
<tbody>{''.join(dash_rows_html)}</tbody></table>
</div></body></html>"""
    (SUPP_V4_VISUAL_DIR / "00_supplemental_v4_dashboard_v1.html").write_text(dash_html, encoding="utf-8")

    src_c = Counter(r["source_dataset"] for r in manifest_rows)
    lic_c = Counter(r["license"] for r in manifest_rows)
    cat_c = Counter(r["food_label"] for r in manifest_rows)
    rep_lines = [
        "=" * 92,
        "NutriScan Phase 3 - Stage 2.21: Expanded Legitimate Sources Collection Report (v4)",
        "=" * 92,
        f"- Generated at                  : {now_iso()}",
        f"- Total new candidates (PENDING): {len(manifest_rows)}",
        f"- Total source items audited    : {len(audit_rows)}",
        f"- Source breakdown              : {dict(src_c)}",
        f"- License breakdown             : {dict(lic_c)}",
        "- Commercial use permitted      : 100% YES",
        "",
        "Category     | Confirmed | Prior Pend | Evaluated | Collected v4 | Skip Reasons",
        "-------------+-----------+------------+-----------+--------------+-------------",
    ]
    for cfg in V4_TARGETS:
        c = cfg["food_label"]
        st = summary_stats[c]
        rep_lines.append(f"{c:12s} | {cfg['combined_keep']:9d} | {cfg['pending_prior']:10d} | {st['evaluated']:9d} | {st['collected']:12d} | {st['skips']}")
    OUT_V4_REPORT_TXT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    assert before_imm == after_imm, "Protected snapshot changed!"
    print(f"STAGE2_21_COLLECTION_OK total_v4={len(manifest_rows)} by_cat={dict(cat_c)}")


if __name__ == "__main__":
    main()
