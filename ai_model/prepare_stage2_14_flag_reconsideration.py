from __future__ import annotations

import html
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

from consolidate_stage2_9_final_dataset import FLAGGED_MANIFEST_CSV
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, REPORTS_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, write_csv_rows


FLAG_DIR = DATASET_DIR / "flag_reconsideration_v1"
FLAG_SHEETS_DIR = FLAG_DIR / "contact_sheets"
FLAG_VISUAL_DIR = FLAG_DIR / "visual_review"
OUT_FLAG_MANIFEST_CSV = FLAG_DIR / "flag_reconsideration_manifest_v1.csv"
OUT_FLAG_REPORT_TXT = FLAG_DIR / "flag_reconsideration_summary_v1.txt"

# Stage 2.14 prioritized low-count classes first
PRIORITY_7_ORDER = ["dal", "dabeli", "naan", "kathi_roll", "kofta", "biryani", "pakora"]
SECONDARY_8_ORDER = [c for c in PRIORITY_ORDER if c not in PRIORITY_7_ORDER]
FLAG_ORDER = PRIORITY_7_ORDER + SECONDARY_8_ORDER

FLAG_COLS = [
    "priority_tier",
    "priority_rank",
    "food_label",
    "image_id",
    "filename",
    "original_image_path",
    "relative_image_path",
    "original_human_decision",
    "original_reason_for_flag",
    "antigravity_recommendation",
    "recommendation_reason",
    "original_source_url",
    "creator_or_attribution",
    "license",
    "image_width",
    "image_height",
    "blur_score",
    "v1_split_reference",
    "reconsideration_decision",
    "reconsideration_reason",
    "reviewer_status",
]

FLAG_PAGE_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.14 FLAG Reconsideration — __TITLE__</title>
<style>
  :root { --green: #166534; --bg: #f4f7f5; --border: #d5e0d8; }
  * { box-sizing: border-box; }
  body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: #1b2420; }
  header { background: #78350f; color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 20; }
  header h1 { margin: 0 0 6px 0; font-size: 19px; }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 13px; }
  .btn, .nav-btn { background: #fff; color: #78350f; border: none; border-radius: 6px; padding: 7px 11px; font-weight: 700; cursor: pointer; text-decoration: none; font-size: 12.5px; }
  .stats-pill { background: rgba(255,255,255,0.18); padding: 6px 12px; border-radius: 6px; font-weight: 700; }
  .wrap { max-width: 1540px; margin: 18px auto; padding: 0 16px 48px 16px; }
  .notice { background: #fffbeb; border: 1px solid #fcd34d; border-radius: 8px; padding: 11px 14px; margin-bottom: 14px; font-size: 13px; }
  .filter-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; background: #fff; padding: 10px 14px; border: 1px solid var(--border); border-radius: 8px; }
  .filter-btn { border: 1px solid #cbd5e1; background: #f8fafc; border-radius: 6px; padding: 6px 11px; cursor: pointer; font-weight: 600; font-size: 12.5px; }
  .filter-btn.active { background: #78350f; color: #fff; border-color: #78350f; }
  .search-input { margin-left: auto; padding: 7px 10px; border: 1px solid #cbd5e1; border-radius: 6px; min-width: 220px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(430px, 1fr)); gap: 16px; }
  .card { background: #fff; border: 2px solid var(--border); border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }
  .card.state-KEEP { border-color: #16a34a; }
  .card.state-FLAG { border-color: #d97706; }
  .card.state-REJECT { border-color: #dc2626; }
  .img-box { height: 320px; background: #eaeceb; display: flex; align-items: center; justify-content: center; overflow: hidden; }
  .img-box img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .body { padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; flex: 1; font-size: 12.5px; }
  .head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
  .tag { background: #fef3c7; color: #92400e; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; text-transform: uppercase; }
  .pill { margin-left: auto; padding: 3px 10px; border-radius: 99px; font-weight: 700; font-size: 11.5px; }
  .pill-pending { background: #e5e7eb; color: #374151; }
  .pill-KEEP { background: #16a34a; color: #fff; }
  .pill-FLAG { background: #d97706; color: #fff; }
  .pill-REJECT { background: #dc2626; color: #fff; }
  .meta { word-break: break-word; color: #374151; }
  .btns { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: auto; padding-top: 8px; border-top: 1px solid #e6ede8; }
  .dec-btn { padding: 9px 4px; border: 1.5px solid #cbd5e1; border-radius: 6px; font-weight: 700; cursor: pointer; background: #f8fafc; }
  .dec-btn[data-val="KEEP"].active { background: #16a34a; color: #fff; border-color: #158034; }
  .dec-btn[data-val="FLAG"].active { background: #d97706; color: #fff; border-color: #b45309; }
  .dec-btn[data-val="REJECT"].active { background: #dc2626; color: #fff; border-color: #b91c1c; }
  .dec-btn[data-val="pending"].active { background: #475569; color: #fff; border-color: #334155; }
  .r-in { padding: 7px 9px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12.5px; width: 100%; }
  @media (max-width: 680px) { .grid { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<header>
  <h1>Stage 2.14 FLAG Reconsideration — __TITLE__ (__COUNT__ Images)</h1>
  <div class="bar">
    <a class="nav-btn" href="00_flag_reconsideration_dashboard_v1.html">← FLAG Dashboard</a>
    <a class="nav-btn" href="../__SHEET_REL__" target="_blank">High-Res Contact Sheet</a>
    <button type="button" class="btn" onclick="downloadCsv()">Export Reconsideration CSV</button>
    <button type="button" class="btn" onclick="downloadSafeJson()">Export Safe-Save JSON</button>
    <span class="stats-pill" id="statPill">Reviewed: 0 / __COUNT__ | Pending: __COUNT__</span>
  </div>
</header>
<div class="wrap">
  <div class="notice">
    <strong>Preservation Rule:</strong> Original human decisions in <code>finalized_v1/</code> remain <code>FLAG</code> and unchanged. Select your fresh reconsideration decision (<code>KEEP</code>, <code>FLAG</code>, <code>REJECT</code>, or restore <code>pending</code>); decisions persist across refreshes via versioned browser storage (<code>nutriscan_stage2_14_flag_reconsider_v1</code>).
  </div>
  <div class="filter-bar">
    <button type="button" class="filter-btn active" onclick="setFilter('ALL', this)">All (__COUNT__)</button>
    <button type="button" class="filter-btn" onclick="setFilter('pending', this)">Pending</button>
    <button type="button" class="filter-btn" onclick="setFilter('KEEP', this)">KEEP</button>
    <button type="button" class="filter-btn" onclick="setFilter('FLAG', this)">FLAG</button>
    <button type="button" class="filter-btn" onclick="setFilter('REJECT', this)">REJECT</button>
    <input type="search" class="search-input" id="searchInput" placeholder="Search filename, category, creator, or reason..." oninput="applyFilters()" />
  </div>
  <div class="grid" id="cardsGrid">__CARDS_HTML__</div>
</div>
<script>
const STORAGE_KEY = 'nutriscan_stage2_14_flag_reconsider_v1';
const ROWS = __ROWS_JSON__;
const ALL_META = __ALL_META_JSON__;
let activeFilter = 'ALL';

function loadS() { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch (e) { return {}; } }
function saveS(s) { try { localStorage.setItem(STORAGE_KEY, JSON.stringify(s)); } catch (e) {} }

function setDecision(fn, d) {
  if (!['pending','KEEP','FLAG','REJECT'].includes(d)) return;
  const s = loadS();
  const cur = s[fn] || { d: 'pending', r: '' };
  s[fn] = { d, r: cur.r || '', ts: Date.now() };
  saveS(s);
  renderAll();
}

function setReason(fn, r) {
  const s = loadS();
  const cur = s[fn] || { d: 'pending', r: '' };
  s[fn] = { d: cur.d || 'pending', r: String(r || ''), ts: Date.now() };
  saveS(s);
}

function renderAll() {
  const s = loadS();
  let rev = 0, K = 0, F = 0, R = 0;
  ROWS.forEach(row => {
    const st = s[row.filename] || { d: 'pending', r: '' };
    if (st.d !== 'pending') {
      rev++;
      if (st.d === 'KEEP') K++;
      else if (st.d === 'FLAG') F++;
      else if (st.d === 'REJECT') R++;
    }
    let card = null;
    document.querySelectorAll('article.card').forEach(c => { if (c.dataset.fn === row.filename) card = c; });
    if (card) {
      card.className = 'card state-' + st.d;
      card.dataset.human = st.d;
      const pill = card.querySelector('.pill');
      if (pill) { pill.className = 'pill pill-' + st.d; pill.textContent = st.d === 'pending' ? 'PENDING' : st.d; }
      card.querySelectorAll('.dec-btn').forEach(b => b.classList.toggle('active', b.dataset.val === st.d));
      const inp = card.querySelector('.r-in');
      if (inp && inp.value !== st.r) inp.value = st.r;
    }
  });
  const el = document.getElementById('statPill');
  if (el) el.textContent = `Reviewed: ${rev} / ${ROWS.length} | Pending: ${ROWS.length - rev} | KEEP: ${K} | FLAG: ${F} | REJECT: ${R}`;
  applyFilters();
}

function setFilter(m, btn) {
  activeFilter = m;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  applyFilters();
}

function applyFilters() {
  const qEl = document.getElementById('searchInput');
  const q = qEl ? qEl.value.trim().toLowerCase() : '';
  document.querySelectorAll('article.card').forEach(c => {
    const d = c.dataset.human || 'pending';
    let ok = true;
    if (activeFilter === 'pending') ok = (d === 'pending');
    else if (['KEEP','FLAG','REJECT'].includes(activeFilter)) ok = (d === activeFilter);
    if (ok && q) ok = c.textContent.toLowerCase().includes(q);
    c.style.display = ok ? 'flex' : 'none';
  });
}

function esc(v) {
  const s = String(v ?? '');
  return (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

function downloadCsv() {
  const s = loadS();
  const cols = Object.keys(ROWS[0] || {});
  const lines = [cols.map(esc).join(',')];
  ROWS.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    const copy = { ...r, reconsideration_decision: st.d, reconsideration_reason: st.r || '', reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed' };
    lines.push(cols.map(k => esc(copy[k])).join(','));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = 'flag_reconsideration_selection_v1.csv';
  a.click();
}

function downloadSafeJson() {
  const s = loadS();
  const decisions = {};
  ALL_META.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    decisions[r.filename] = {
      food_label: r.food_label,
      original_human_decision: 'FLAG',
      reconsideration_decision: st.d,
      reconsideration_reason: st.r || '',
      reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed'
    };
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify({ schema_version: 'stage2_14_flag_v1', exported_at: new Date().toISOString(), decisions }, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_14_flag_reconsideration_decisions.json';
  a.click();
}

document.getElementById('cardsGrid').addEventListener('click', (e) => {
  const btn = e.target.closest ? e.target.closest('.dec-btn') : null;
  if (btn && btn.dataset.fn && btn.dataset.val) setDecision(btn.dataset.fn, btn.dataset.val);
});
document.getElementById('cardsGrid').addEventListener('input', (e) => {
  const inp = e.target && e.target.classList && e.target.classList.contains('r-in') ? e.target : null;
  if (inp && inp.dataset.fn) setReason(inp.dataset.fn, inp.value);
});
renderAll();
</script>
</body>
</html>
"""


def build_flag_contact_sheet(title: str, rows: list[dict[str, str]], out_path: Path) -> None:
    cols = 4
    cell_w, cell_h = 460, 410
    pad = 16
    banner_h = 68
    grid_rows = max(1, math.ceil(max(1, len(rows)) / cols))
    canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, banner_h + grid_rows * (cell_h + pad) + pad), (250, 248, 245))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    draw.rectangle([(0, 0), (canvas.width, banner_h)], fill=(120, 53, 15))
    draw.text((18, 14), f"NutriScan Stage 2.14 FLAG Reconsideration — {title} ({len(rows)} Images)", fill=(255, 255, 255), font=font)
    draw.text((18, 38), "All remain PENDING human reconsideration. Never auto-promoted from FLAG to KEEP.", fill=(254, 243, 199), font=font)

    for idx, r in enumerate(rows):
        gc = idx % cols
        gr = idx // cols
        x0 = pad + gc * (cell_w + pad)
        y0 = banner_h + pad + gr * (cell_h + pad)
        draw.rectangle([(x0, y0), (x0 + cell_w, y0 + cell_h)], fill=(255, 255, 255), outline=(215, 200, 185), width=2)
        with Image.open(Path(r["original_image_path"])) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((cell_w - 16, 270), Image.Resampling.LANCZOS)
            canvas.paste(rgb, (x0 + (cell_w - rgb.width) // 2, y0 + 8 + (270 - rgb.height) // 2))
        ty = y0 + 286
        draw.text((x0 + 10, ty), f"#{idx + 1:02d} [{r['food_label']}] {r['filename']}", fill=(120, 53, 15), font=font)
        draw.text((x0 + 10, ty + 18), f"{r['image_width']}x{r['image_height']} | Blur={r['blur_score']} | {r['license']}", fill=(55, 65, 81), font=font)
        draw.text((x0 + 10, ty + 36), f"By: {r['creator_or_attribution'][:48]}", fill=(55, 65, 81), font=font)
        draw.text((x0 + 10, ty + 54), f"Flagged: {r['original_reason_for_flag'][:52]}", fill=(153, 27, 27), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=92)


def render_cards_html(rows: list[dict[str, str]]) -> str:
    parts: list[str] = []
    for idx, r in enumerate(rows, start=1):
        fn = r["filename"]
        img_rel = "../../" + r["relative_image_path"].replace("\\", "/")
        parts.append(
            f"""
        <article class="card state-pending" data-fn="{html.escape(fn)}" data-human="pending">
          <div class="img-box"><a href="{html.escape(img_rel)}" target="_blank"><img src="{html.escape(img_rel)}" alt="{html.escape(fn)}" loading="lazy" /></a></div>
          <div class="body">
            <div class="head">
              <strong>#{idx:02d} {html.escape(fn)}</strong>
              <span class="tag">{html.escape(r['food_label'])}</span>
              <span class="pill pill-pending">PENDING</span>
            </div>
            <div class="meta"><strong>Original Decision:</strong> {html.escape(r['original_human_decision'])} | <strong>Quality:</strong> {html.escape(r['image_width'])}x{html.escape(r['image_height'])}, Blur={html.escape(r['blur_score'])}</div>
            <div class="meta"><strong>Original FLAG Reason:</strong> {html.escape(r['original_reason_for_flag'])}</div>
            <div class="meta"><strong>Creator / License:</strong> {html.escape(r['creator_or_attribution'])} | {html.escape(r['license'])}</div>
            <div class="meta"><strong>Source URL:</strong> <a href="{html.escape(r['original_source_url'])}" target="_blank">{html.escape(r['original_source_url'])}</a></div>
            <div class="meta"><strong>Path:</strong> <code>{html.escape(r['original_image_path'])}</code></div>
            <div class="btns">
              <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="KEEP">KEEP</button>
              <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="FLAG">FLAG</button>
              <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="REJECT">REJECT</button>
              <button type="button" class="dec-btn active" data-fn="{html.escape(fn)}" data-val="pending">pending</button>
            </div>
            <input type="text" class="r-in" data-fn="{html.escape(fn)}" placeholder="Reconsideration reason / note" value="" />
          </div>
        </article>"""
        )
    return "".join(parts)


def main() -> None:
    before_imm = collect_immutable_snapshot()
    flagged_rows = read_csv_rows(FLAGGED_MANIFEST_CSV)
    assert len(flagged_rows) == 73

    by_cat: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in flagged_rows:
        by_cat[r["food_label"]].append(r)

    manifest_rows: list[dict[str, str]] = []
    rank = 0
    for cat in FLAG_ORDER:
        tier = "PRIORITY_LOW_COUNT" if cat in PRIORITY_7_ORDER else "SECONDARY"
        for r in by_cat.get(cat, []):
            rank += 1
            reason = r["human_reason"].strip() or r["recommendation_reason"].strip()
            manifest_rows.append(
                {
                    "priority_tier": tier,
                    "priority_rank": f"{rank:02d}",
                    "food_label": cat,
                    "image_id": r["image_id"],
                    "filename": r["filename"],
                    "original_image_path": r["original_image_path"],
                    "relative_image_path": r["relative_image_path"],
                    "original_human_decision": "FLAG",
                    "original_reason_for_flag": reason,
                    "antigravity_recommendation": r["antigravity_recommendation"],
                    "recommendation_reason": r["recommendation_reason"],
                    "original_source_url": r["original_source_url"],
                    "creator_or_attribution": r["creator_or_attribution"],
                    "license": r["license"],
                    "image_width": r["image_width"],
                    "image_height": r["image_height"],
                    "blur_score": r["blur_score"],
                    "v1_split_reference": r["v1_split_reference"],
                    "reconsideration_decision": "pending",
                    "reconsideration_reason": "",
                    "reviewer_status": "pending",
                }
            )

    assert len(manifest_rows) == 73
    FLAG_DIR.mkdir(parents=True, exist_ok=True)
    FLAG_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    FLAG_VISUAL_DIR.mkdir(parents=True, exist_ok=True)
    write_csv_rows(OUT_FLAG_MANIFEST_CSV, FLAG_COLS, manifest_rows)

    prio_rows = [r for r in manifest_rows if r["priority_tier"] == "PRIORITY_LOW_COUNT"]
    sec_rows = [r for r in manifest_rows if r["priority_tier"] == "SECONDARY"]
    dal_rows = [r for r in manifest_rows if r["food_label"] == "dal"]
    bir_rows = [r for r in manifest_rows if r["food_label"] == "biryani"]

    build_flag_contact_sheet("Priority 7 Categories", prio_rows, FLAG_SHEETS_DIR / "flag_reconsideration_priority_sheet_v1.jpg")
    build_flag_contact_sheet("Dal FLAG Focus", dal_rows, FLAG_SHEETS_DIR / "flag_reconsideration_dal_v1.jpg")
    build_flag_contact_sheet("Biryani FLAG Focus", bir_rows, FLAG_SHEETS_DIR / "flag_reconsideration_biryani_v1.jpg")
    build_flag_contact_sheet("Remaining 8 Categories", sec_rows, FLAG_SHEETS_DIR / "flag_reconsideration_secondary_sheet_v1.jpg")

    all_meta_json = json.dumps(manifest_rows, ensure_ascii=False)
    for fname, title, subset, sheet in (
        ("flag_priority_review_v1.html", "Priority 7 Low-Count Categories", prio_rows, "contact_sheets/flag_reconsideration_priority_sheet_v1.jpg"),
        ("flag_secondary_review_v1.html", "Secondary 8 Categories", sec_rows, "contact_sheets/flag_reconsideration_secondary_sheet_v1.jpg"),
        ("flag_all_73_review_v1.html", "All 73 FLAG Candidates", manifest_rows, "contact_sheets/flag_reconsideration_priority_sheet_v1.jpg"),
    ):
        page = (
            FLAG_PAGE_HTML.replace("__TITLE__", html.escape(title))
            .replace("__COUNT__", str(len(subset)))
            .replace("__SHEET_REL__", html.escape(sheet))
            .replace("__CARDS_HTML__", render_cards_html(subset))
            .replace("__ROWS_JSON__", json.dumps(subset, ensure_ascii=False))
            .replace("__ALL_META_JSON__", all_meta_json)
        )
        (FLAG_VISUAL_DIR / fname).write_text(page, encoding="utf-8")

    cat_cnts = Counter(r["food_label"] for r in manifest_rows)
    cat_table_rows = "".join(
        f"<tr><td>{html.escape(c)}</td><td>{'PRIORITY' if c in PRIORITY_7_ORDER else 'SECONDARY'}</td><td>{cat_cnts[c]}</td></tr>"
        for c in FLAG_ORDER
        if cat_cnts[c] > 0
    )
    dash = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.14 FLAG Reconsideration Dashboard (v1)</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }}
  header {{ background: #78350f; color: #fff; padding: 18px 24px; }}
  .wrap {{ max-width: 1100px; margin: 20px auto; padding: 0 16px 40px 16px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d5e0d8; margin-top: 14px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }}
  th {{ background: #fef3c7; color: #78350f; }}
  a.btn {{ display: inline-block; background: #78350f; color: #fff; padding: 9px 14px; border-radius: 7px; text-decoration: none; font-weight: 700; margin-right: 8px; margin-bottom: 8px; }}
</style></head>
<body>
<header><h1>Stage 2.14 FLAG Reconsideration Dashboard (73 Original FLAG Images)</h1>
<div>Priority 7 categories: {len(prio_rows)} images | Secondary 8 categories: {len(sec_rows)} images | All reconsideration decisions remain PENDING</div></header>
<div class="wrap">
  <p>
    <a class="btn" href="flag_priority_review_v1.html">Open Priority 7 FLAG Review ({len(prio_rows)})</a>
    <a class="btn" href="flag_secondary_review_v1.html">Open Secondary 8 FLAG Review ({len(sec_rows)})</a>
    <a class="btn" href="flag_all_73_review_v1.html">Open All 73 FLAG Review</a>
  </p>
  <p>Manifest CSV: <a href="../flag_reconsideration_manifest_v1.csv">flag_reconsideration_manifest_v1.csv</a> | Contact Sheets:
    <a href="../contact_sheets/flag_reconsideration_priority_sheet_v1.jpg" target="_blank">Priority Sheet</a> |
    <a href="../contact_sheets/flag_reconsideration_dal_v1.jpg" target="_blank">Dal Focus (12)</a> |
    <a href="../contact_sheets/flag_reconsideration_biryani_v1.jpg" target="_blank">Biryani Focus (16)</a> |
    <a href="../contact_sheets/flag_reconsideration_secondary_sheet_v1.jpg" target="_blank">Secondary Sheet</a>
  </p>
  <table><thead><tr><th>Category</th><th>Tier</th><th>FLAG Count</th></tr></thead><tbody>{cat_table_rows}</tbody></table>
</div></body></html>"""
    (FLAG_VISUAL_DIR / "00_flag_reconsideration_dashboard_v1.html").write_text(dash, encoding="utf-8")

    summary_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.14: FLAG Reconsideration Preparation Summary (v1)",
        "==========================================================================================",
        f"- Generated at       : {now_iso()}",
        f"- Total FLAG records : {len(manifest_rows)} (Priority 7 = {len(prio_rows)}, Secondary 8 = {len(sec_rows)})",
        f"- Category breakdown : { {c: cat_cnts[c] for c in FLAG_ORDER if cat_cnts[c] > 0} }",
        "- All reconsideration_decision values remain strictly pending.",
        f"- Manifest CSV       : {OUT_FLAG_MANIFEST_CSV}",
        f"- HTML Dashboard     : {FLAG_VISUAL_DIR / '00_flag_reconsideration_dashboard_v1.html'}",
    ]
    OUT_FLAG_REPORT_TXT.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    print(f"Prepared Stage 2.14 FLAG reconsideration workflow ({len(manifest_rows)} pending: {len(prio_rows)} priority, {len(sec_rows)} secondary)")
    print("STAGE2_14_FLAG_PREP_OK")


if __name__ == "__main__":
    main()
