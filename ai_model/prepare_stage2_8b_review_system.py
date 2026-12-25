from __future__ import annotations

import csv
import hashlib
import html
import json
from collections import Counter
from pathlib import Path
from PIL import Image

from sync_stage2_8b_review_progress import (
    BASE_DIR,
    DEFAULT_WORKFLOW_DIR,
    PRIORITY_ORDER,
    V2_WORKSHEET_COLS,
    create_non_overwriting_backup,
    now_epoch_ms,
    now_iso,
    normalize_row,
    read_csv_rows,
    sha256_file,
    validate_all_554_rows,
    write_v2_worksheets_and_progress,
)


DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"
WORKFLOW_DIR = DEFAULT_WORKFLOW_DIR

V1_WORKSHEETS_DIR = WORKFLOW_DIR / "worksheets"
V1_ALL_554_CSV = V1_WORKSHEETS_DIR / "00_all_554_working_review_v1.csv"
V1_PROGRESS_CSV = WORKFLOW_DIR / "progress" / "category_wise_progress_v1.csv"
V1_PROGRESS_TXT = WORKFLOW_DIR / "progress" / "stage2_8a_category_progress_report_v1.txt"

V2_WORKSHEETS_DIR = WORKFLOW_DIR / "worksheets_v2"
V2_ALL_554_CSV = V2_WORKSHEETS_DIR / "00_all_554_working_review_v2.csv"
V2_PROGRESS_CSV = WORKFLOW_DIR / "progress" / "category_wise_progress_v2.csv"
V2_PROGRESS_TXT = WORKFLOW_DIR / "progress" / "stage2_8b_category_progress_report_v2.txt"
V2_DASHBOARD_HTML = WORKFLOW_DIR / "visual_review" / "00_review_dashboard_v2.html"
V2_BACKUPS_DIR = WORKFLOW_DIR / "backups"

OUT_STAGE2_8B_REPORT_TXT = REPORTS_DIR / "stage2_8b_review_progress_system_v1.txt"

PROTECTED_BASELINE_HASHES = {
    BASE_DIR / "models" / "nova_model.joblib": "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    BASE_DIR / "dataset" / "nova_training_data.csv": "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv": "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
}


def collect_immutable_snapshot() -> dict[Path, str]:
    targets: list[Path] = [
        REPORTS_DIR / "dabeli_human_decisions_v1.csv",
        REPORTS_DIR / "remaining_14_categories_human_decisions_v1.csv",
        REPORTS_DIR / "master_human_review_checklist_v1.csv",
        REPORTS_DIR / "dabeli_human_review_v4_final_decisions.csv",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv",
        DATASET_DIR / "raw" / "dabeli.zip",
        V1_ALL_554_CSV,
        V1_PROGRESS_CSV,
        V1_PROGRESS_TXT,
    ]
    for prio_idx, cat in enumerate(PRIORITY_ORDER, start=1):
        targets.append(V1_WORKSHEETS_DIR / f"{prio_idx:02d}_{cat}_review_v1.csv")

    snap: dict[Path, str] = {}
    for p in targets:
        if not p.exists():
            raise FileNotFoundError(f"Expected immutable file missing: {p}")
        snap[p] = sha256_file(p)

    for p, expected in PROTECTED_BASELINE_HASHES.items():
        actual = sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Protected hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def get_sheet_links(cat: str, rec_counts: Counter[str]) -> list[tuple[str, str]]:
    links: list[tuple[str, str]] = []
    for grp in ("KEEP", "FLAG", "REJECT"):
        if rec_counts[grp] > 0:
            if cat == "dabeli":
                rel_rep = f"contact_sheets_stage2_6_v2/dabeli_{grp.lower()}_review.jpg"
            else:
                rel_rep = f"contact_sheets_stage2_7_v1/{cat}_{grp.lower()}_review.jpg"
            links.append((f"{grp} ({rec_counts[grp]})", rel_rep))
    if cat == "dabeli":
        links.append(("0019 Detail Copy", "contact_sheets_stage2_6_v2/dabeli_0019_detail.jpg"))
    return links


def render_category_v2_html(
    prio_idx: int,
    cat: str,
    cat_rows: list[dict[str, str]],
    all_rows: list[dict[str, str]],
    sheet_links: list[tuple[str, str]],
) -> str:
    cat_csv_name = f"{prio_idx:02d}_{cat}_review_v2.csv"
    prev_link = (
        f"{prio_idx - 1:02d}_{PRIORITY_ORDER[prio_idx - 2]}_visual_review_v2.html"
        if prio_idx > 1
        else ""
    )
    next_link = (
        f"{prio_idx + 1:02d}_{PRIORITY_ORDER[prio_idx]}_visual_review_v2.html"
        if prio_idx < len(PRIORITY_ORDER)
        else ""
    )

    cat_options_html = "\n".join(
        f'<option value="{i:02d}_{html.escape(c)}_visual_review_v2.html"{" selected" if c == cat else ""}>#{i:02d} {html.escape(c)}</option>'
        for i, c in enumerate(PRIORITY_ORDER, start=1)
    )

    sheets_nav = " ".join(
        f'<a class="chip-link" href="../../{html.escape(rel_rep)}" target="_blank">{html.escape(lbl)}</a>'
        for lbl, rel_rep in sheet_links
    )

    cards_html: list[str] = []
    for r in cat_rows:
        rec = r["antigravity_recommendation"]
        rec_cls = {"KEEP": "rec-keep", "FLAG": "rec-flag", "REJECT": "rec-reject"}[rec]
        img_rel = "../../../" + r["relative_image_path"].replace("\\", "/")
        fn = r["filename"]
        src_url = r["original_source_url"]
        cards_html.append(
            f"""
        <article class="card state-pending" data-fn="{html.escape(fn)}" data-rec="{html.escape(rec)}">
          <div class="img-box">
            <img src="{html.escape(img_rel)}" alt="{html.escape(fn)}" loading="lazy"
                 onclick="openLightbox('{html.escape(img_rel)}', '{html.escape(fn)}', '#{html.escape(r['review_order'])} {html.escape(cat)}')" />
            <a class="open-orig" href="{html.escape(img_rel)}" target="_blank" title="Open original full-resolution image in new tab">Full Res ↗</a>
          </div>
          <div class="card-body">
            <div class="card-head">
              <span class="order-num">#{html.escape(r['review_order'])}</span>
              <span class="cat-tag">{html.escape(cat)}</span>
              <span class="fn-text">{html.escape(fn)}</span>
            </div>
            <div class="status-row">
              <span class="badge {rec_cls}" title="Pre-check suggestion only">Antigravity Rec: {html.escape(rec)}</span>
              <span class="badge human-pill pill-pending" data-pill="{html.escape(fn)}">Human: PENDING</span>
            </div>
            <p class="rec-reason"><strong>Recommendation reason:</strong> {html.escape(r['recommendation_reason'])}</p>
            <div class="meta-box">
              <div><strong>Attribution:</strong> {html.escape(r['creator_or_attribution'])} | <strong>License:</strong> {html.escape(r['license'])}</div>
              <div><strong>Source:</strong> <a href="{html.escape(src_url)}" target="_blank" rel="noopener noreferrer">{html.escape(src_url)}</a></div>
            </div>
            <div class="decision-box">
              <div class="btn-group" role="group" aria-label="Human decision for {html.escape(fn)}">
                <button type="button" class="dec-btn dec-keep" data-fn="{html.escape(fn)}" data-val="KEEP" onclick="setDecision('{html.escape(fn)}', 'KEEP')">KEEP</button>
                <button type="button" class="dec-btn dec-flag" data-fn="{html.escape(fn)}" data-val="FLAG" onclick="setDecision('{html.escape(fn)}', 'FLAG')">FLAG</button>
                <button type="button" class="dec-btn dec-reject" data-fn="{html.escape(fn)}" data-val="REJECT" onclick="setDecision('{html.escape(fn)}', 'REJECT')">REJECT</button>
                <button type="button" class="dec-btn dec-pending" data-fn="{html.escape(fn)}" data-val="pending" onclick="setDecision('{html.escape(fn)}', 'pending')">Pending</button>
              </div>
              <label class="reason-label">
                <span>Human reason / note:</span>
                <input type="text" class="reason-input" data-fn="{html.escape(fn)}"
                       placeholder="Optional reason (auto-saved in browser + included in exports)"
                       oninput="setReason('{html.escape(fn)}', this.value)" />
              </label>
            </div>
          </div>
        </article>"""
        )

    state_map = {
        r["filename"]: {
            "d": r["human_final_decision"],
            "r": r["human_reason"],
            "s": r["reviewer_status"],
            "cat": r["food_label"],
        }
        for r in all_rows
    }
    initial_payload = json.dumps(
        {
            "generatedAtIso": now_iso(),
            "generatedAtMs": now_epoch_ms(),
            "decisions": state_map,
        },
        ensure_ascii=False,
    )
    cat_rows_json = json.dumps(cat_rows, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.8B — #{prio_idx:02d} {html.escape(cat)}</title>
<style>
  :root {{ --green: #166534; --green-dark: #14532d; --bg: #f4f7f5; --card: #ffffff; --border: #d5e0d8; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: #1a231e; }}
  header {{ background: var(--green); color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 20; box-shadow: 0 2px 8px rgba(0,0,0,0.16); }}
  .head-top {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; }}
  header h1 {{ margin: 0; font-size: 20px; }}
  .nav-bar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 10px; font-size: 13px; }}
  .nav-btn, .action-btn {{ background: #fff; color: var(--green-dark); border: none; border-radius: 6px; padding: 7px 12px; font-weight: 700; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 5px; font-size: 13px; }}
  .nav-btn:hover, .action-btn:hover {{ background: #dcfce7; }}
  .nav-btn.disabled {{ opacity: 0.45; pointer-events: none; }}
  .nav-select {{ padding: 6px 10px; border-radius: 6px; border: none; font-weight: 600; font-size: 13px; }}
  .stats-pill {{ background: rgba(255,255,255,0.16); padding: 6px 12px; border-radius: 6px; font-size: 13px; font-weight: 600; }}
  .chip-link {{ background: rgba(255,255,255,0.18); color: #fff; text-decoration: none; padding: 4px 9px; border-radius: 99px; font-size: 12px; }}
  .chip-link:hover {{ background: rgba(255,255,255,0.3); }}
  .container {{ max-width: 1560px; margin: 18px auto; padding: 0 16px 48px 16px; }}
  .notice {{ background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 8px; padding: 12px 14px; margin-bottom: 14px; font-size: 13px; line-height: 1.45; }}
  .unsaved-banner {{ display: none; background: #fffbeb; border: 1px solid #f59e0b; color: #92400e; border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; font-size: 13px; font-weight: 600; }}
  .filter-bar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; background: #fff; padding: 10px 14px; border: 1px solid var(--border); border-radius: 8px; }}
  .filter-btn {{ border: 1px solid #bfd0c5; background: #f8fbf9; color: #1b2420; border-radius: 6px; padding: 6px 11px; cursor: pointer; font-weight: 600; font-size: 13px; }}
  .filter-btn.active {{ background: var(--green); color: #fff; border-color: var(--green); }}
  .search-input {{ margin-left: auto; padding: 7px 10px; border: 1px solid #bfd0c5; border-radius: 6px; min-width: 210px; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(430px, 1fr)); gap: 18px; }}
  .card {{ background: var(--card); border: 2px solid var(--border); border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; transition: border-color 0.15s; }}
  .card.state-KEEP {{ border-color: #16a34a; }}
  .card.state-FLAG {{ border-color: #d97706; }}
  .card.state-REJECT {{ border-color: #dc2626; }}
  .img-box {{ position: relative; background: #eaeceb; height: 340px; display: flex; align-items: center; justify-content: center; overflow: hidden; }}
  .img-box img {{ max-width: 100%; max-height: 100%; object-fit: contain; cursor: zoom-in; }}
  .open-orig {{ position: absolute; right: 8px; bottom: 8px; background: rgba(17,24,39,0.75); color: #fff; text-decoration: none; padding: 4px 8px; border-radius: 5px; font-size: 11px; font-weight: 600; }}
  .card-body {{ padding: 14px; display: flex; flex-direction: column; gap: 8px; flex: 1; }}
  .card-head {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
  .order-num {{ font-weight: 800; color: var(--green); font-size: 16px; }}
  .cat-tag {{ background: #e8f4ec; color: var(--green-dark); font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 4px; text-transform: uppercase; }}
  .fn-text {{ font-weight: 700; font-size: 15px; word-break: break-word; }}
  .status-row {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .badge {{ padding: 3px 10px; border-radius: 99px; font-size: 12px; font-weight: 700; }}
  .rec-keep {{ background: #dcfce7; color: #166534; }}
  .rec-flag {{ background: #fef3c7; color: #92400e; }}
  .rec-reject {{ background: #fee2e2; color: #991b1b; }}
  .pill-pending {{ background: #e5e7eb; color: #374151; }}
  .pill-KEEP {{ background: #16a34a; color: #fff; }}
  .pill-FLAG {{ background: #d97706; color: #fff; }}
  .pill-REJECT {{ background: #dc2626; color: #fff; }}
  .rec-reason {{ margin: 0; font-size: 13px; line-height: 1.45; }}
  .meta-box {{ font-size: 11.5px; color: #4b5563; line-height: 1.4; word-break: break-word; }}
  .meta-box a {{ color: #15803d; }}
  .decision-box {{ margin-top: auto; padding-top: 10px; border-top: 1px solid #e5ede7; display: flex; flex-direction: column; gap: 8px; }}
  .btn-group {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }}
  .dec-btn {{ border: 1.5px solid #cbd5e1; background: #f8fafc; color: #1e293b; border-radius: 6px; padding: 9px 6px; font-weight: 700; font-size: 13px; cursor: pointer; }}
  .dec-btn.dec-keep.active {{ background: #16a34a; border-color: #158034; color: #fff; }}
  .dec-btn.dec-flag.active {{ background: #d97706; border-color: #b45309; color: #fff; }}
  .dec-btn.dec-reject.active {{ background: #dc2626; border-color: #b91c1c; color: #fff; }}
  .dec-btn.dec-pending.active {{ background: #475569; border-color: #334155; color: #fff; }}
  .reason-label {{ display: flex; flex-direction: column; gap: 4px; font-size: 12px; font-weight: 600; }}
  .reason-input {{ padding: 8px 10px; border: 1px solid #b8c7bd; border-radius: 6px; font-size: 13px; width: 100%; }}
  .modal {{ display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.88); z-index: 50; align-items: center; justify-content: center; flex-direction: column; padding: 18px; }}
  .modal.open {{ display: flex; }}
  .modal img {{ max-width: 94vw; max-height: 82vh; object-fit: contain; border-radius: 6px; }}
  .modal-cap {{ color: #fff; margin-top: 10px; font-size: 14px; text-align: center; }}
  .modal-close {{ position: absolute; top: 14px; right: 20px; background: #fff; color: #111; border: none; border-radius: 99px; width: 36px; height: 36px; font-size: 20px; font-weight: 700; cursor: pointer; }}
  @media (max-width: 680px) {{
    .grid {{ grid-template-columns: 1fr; }}
    .img-box {{ height: 260px; }}
    .search-input {{ margin-left: 0; width: 100%; }}
    .btn-group {{ grid-template-columns: repeat(2, 1fr); }}
  }}
</style>
</head>
<body>
<header>
  <div class="head-top">
    <h1>Stage 2.8B Review — #{prio_idx:02d} {html.escape(cat)} ({len(cat_rows)} Images)</h1>
    <div class="stats-pill" id="catStatsPill">Reviewed: 0 / {len(cat_rows)} (0.0%) | Pending: {len(cat_rows)} | KEEP: 0 | FLAG: 0 | REJECT: 0</div>
  </div>
  <div class="nav-bar">
    <a class="nav-btn" href="00_review_dashboard_v2.html">← All 15 Categories Dashboard</a>
    <a class="nav-btn {'disabled' if not prev_link else ''}" href="{html.escape(prev_link or '#')}">‹ Prev Category</a>
    <select class="nav-select" aria-label="Switch category" onchange="if(this.value) location.href=this.value;">{cat_options_html}</select>
    <a class="nav-btn {'disabled' if not next_link else ''}" href="{html.escape(next_link or '#')}">Next Category ›</a>
    <button type="button" class="action-btn" onclick="exportCategoryCsv()">Export {html.escape(cat_csv_name)}</button>
    <button type="button" class="action-btn" onclick="exportSyncJson()">Export Safe-Save JSON (All 554)</button>
    <label class="action-btn" style="cursor:pointer;">
      Load CSV/JSON <input type="file" accept=".csv,.json" style="display:none;" onchange="importFile(event)" />
    </label>
    <span>Sheets: {sheets_nav}</span>
  </div>
</header>

<div class="container">
  <div class="notice">
    <strong>Safe Saving Workflow:</strong> Recommendations are <em>NOT</em> pre-applied; unreviewed images stay <code>pending</code>. Decisions you select here save automatically in this browser and can be exported via <strong>Export Safe-Save JSON</strong> or <strong>Export {html.escape(cat_csv_name)}</strong>, then committed with automatic non-overwriting backups using <code>sync_stage2_8b_review_progress.py</code> (or edited directly in Excel in <code>worksheets_v2/{html.escape(cat_csv_name)}</code>).
  </div>
  <div class="unsaved-banner" id="unsavedBanner"></div>

  <div class="filter-bar">
    <button type="button" class="filter-btn active" onclick="setFilter('ALL', this)">All ({len(cat_rows)})</button>
    <button type="button" class="filter-btn" onclick="setFilter('pending', this)">Pending</button>
    <button type="button" class="filter-btn" onclick="setFilter('REVIEWED', this)">Reviewed</button>
    <button type="button" class="filter-btn" onclick="setFilter('KEEP', this)">Human KEEP</button>
    <button type="button" class="filter-btn" onclick="setFilter('FLAG', this)">Human FLAG</button>
    <button type="button" class="filter-btn" onclick="setFilter('REJECT', this)">Human REJECT</button>
    <input type="search" class="search-input" id="searchInput" placeholder="Filter by filename or reason..." oninput="applyFilters()" />
  </div>

  <div class="grid" id="cardsGrid">
    {''.join(cards_html)}
  </div>
</div>

<div class="modal" id="lightbox" onclick="if(event.target===this) closeLightbox()">
  <button type="button" class="modal-close" onclick="closeLightbox()">×</button>
  <img id="lightboxImg" src="" alt="" />
  <div class="modal-cap" id="lightboxCap"></div>
</div>

<script>
const STORAGE_KEY = 'nutriscan_stage2_8b_review_state_v2';
const CATEGORY_ROWS = {cat_rows_json};
const CATEGORY_CSV_NAME = '{html.escape(cat_csv_name)}';
// __STAGE2_8B_SAVED_STATE_START__
const SAVED_DISK_STATE = {initial_payload};
// __STAGE2_8B_SAVED_STATE_END__

let activeFilter = 'ALL';

function loadBrowserEdits() {{
  try {{
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : {{}};
  }} catch (e) {{
    return {{}};
  }}
}}

function saveBrowserEdits(edits) {{
  try {{
    localStorage.setItem(STORAGE_KEY, JSON.stringify(edits));
  }} catch (e) {{}}
}}

function getMergedDecision(fn) {{
  const disk = (SAVED_DISK_STATE.decisions && SAVED_DISK_STATE.decisions[fn]) || {{ d: 'pending', r: '', s: 'pending' }};
  const edits = loadBrowserEdits();
  const ed = edits[fn];
  if (ed && typeof ed.ts === 'number' && ed.ts > (SAVED_DISK_STATE.generatedAtMs || 0)) {{
    return {{ d: ed.d || 'pending', r: ed.r || '', unsynced: (ed.d !== disk.d || (ed.r || '') !== (disk.r || '')) }};
  }}
  return {{ d: disk.d || 'pending', r: disk.r || '', unsynced: false }};
}}

function setDecision(fn, dec) {{
  const edits = loadBrowserEdits();
  const cur = getMergedDecision(fn);
  edits[fn] = {{ d: dec, r: cur.r || '', ts: Date.now() }};
  saveBrowserEdits(edits);
  renderCardState(fn);
  updateHeaderStats();
  applyFilters();
}}

function setReason(fn, text) {{
  const edits = loadBrowserEdits();
  const cur = getMergedDecision(fn);
  edits[fn] = {{ d: cur.d || 'pending', r: text, ts: Date.now() }};
  saveBrowserEdits(edits);
  updateUnsavedBanner();
}}

function renderCardState(fn) {{
  const card = document.querySelector(`article.card[data-fn="${{CSS.escape(fn)}}"]`);
  if (!card) return;
  const st = getMergedDecision(fn);
  card.classList.remove('state-pending', 'state-KEEP', 'state-FLAG', 'state-REJECT');
  card.classList.add('state-' + st.d);
  card.dataset.human = st.d;

  const pill = card.querySelector('.human-pill');
  if (pill) {{
    pill.className = 'badge human-pill pill-' + st.d;
    pill.textContent = st.d === 'pending' ? 'Human: PENDING' : 'Human: ' + st.d;
  }}
  card.querySelectorAll('.dec-btn').forEach(btn => {{
    btn.classList.toggle('active', btn.dataset.val === st.d);
  }});
  const inp = card.querySelector('.reason-input');
  if (inp && inp.value !== st.r) {{
    inp.value = st.r;
  }}
}}

function updateUnsavedBanner() {{
  let unsyncedCount = 0;
  Object.keys(SAVED_DISK_STATE.decisions || {{}}).forEach(fn => {{
    if (getMergedDecision(fn).unsynced) unsyncedCount++;
  }});
  const banner = document.getElementById('unsavedBanner');
  if (unsyncedCount > 0) {{
    banner.style.display = 'block';
    banner.textContent = `You have ${{unsyncedCount}} unsynced browser change(s) stored safely in this browser. Click "Export Safe-Save JSON (All 554)" and run sync_stage2_8b_review_progress.py --import-json to create a backup and save to worksheets_v2 CSV files.`;
  }} else {{
    banner.style.display = 'none';
  }}
}}

function updateHeaderStats() {{
  let total = CATEGORY_ROWS.length, reviewed = 0, keep = 0, flag = 0, reject = 0;
  CATEGORY_ROWS.forEach(row => {{
    const st = getMergedDecision(row.filename);
    if (st.d !== 'pending') reviewed++;
    if (st.d === 'KEEP') keep++;
    else if (st.d === 'FLAG') flag++;
    else if (st.d === 'REJECT') reject++;
  }});
  const pending = total - reviewed;
  const pct = total ? ((100 * reviewed) / total).toFixed(1) : '0.0';
  document.getElementById('catStatsPill').textContent =
    `Reviewed: ${{reviewed}} / ${{total}} (${{pct}}%) | Pending: ${{pending}} | KEEP: ${{keep}} | FLAG: ${{flag}} | REJECT: ${{reject}}`;
  updateUnsavedBanner();
}}

function setFilter(mode, btn) {{
  activeFilter = mode;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  applyFilters();
}}

function applyFilters() {{
  const q = (document.getElementById('searchInput').value || '').trim().toLowerCase();
  document.querySelectorAll('article.card').forEach(card => {{
    const d = card.dataset.human || 'pending';
    let ok = true;
    if (activeFilter === 'pending') ok = (d === 'pending');
    else if (activeFilter === 'REVIEWED') ok = (d !== 'pending');
    else if (activeFilter === 'KEEP' || activeFilter === 'FLAG' || activeFilter === 'REJECT') ok = (d === activeFilter);
    if (ok && q) {{
      ok = card.textContent.toLowerCase().includes(q);
    }}
    card.style.display = ok ? 'flex' : 'none';
  }});
}}

function csvEscape(v) {{
  const str = String(v ?? '');
  if (str.includes(',') || str.includes('"') || str.includes('\\n')) {{
    return '"' + str.replace(/"/g, '""') + '"';
  }}
  return str;
}}

function exportCategoryCsv() {{
  const cols = Object.keys(CATEGORY_ROWS[0]);
  const lines = [cols.map(csvEscape).join(',')];
  const ts = new Date().toISOString();
  CATEGORY_ROWS.forEach(row => {{
    const st = getMergedDecision(row.filename);
    const copy = {{ ...row }};
    copy.human_final_decision = st.d;
    copy.human_reason = (st.r || '').trim();
    copy.reviewer_status = st.d === 'pending' ? 'pending' : 'confirmed';
    copy.decision_source = st.d === 'pending' ? '' : 'html_category_csv';
    copy.last_updated_at = st.d === 'pending' ? '' : ts;
    lines.push(cols.map(c => csvEscape(copy[c])).join(','));
  }});
  const blob = new Blob(['\\ufeff' + lines.join('\\r\\n')], {{ type: 'text/csv;charset=utf-8;' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = CATEGORY_CSV_NAME;
  a.click();
}}

function exportSyncJson() {{
  const decisions = {{}};
  Object.keys(SAVED_DISK_STATE.decisions || {{}}).forEach(fn => {{
    const st = getMergedDecision(fn);
    decisions[fn] = {{
      human_final_decision: st.d,
      human_reason: (st.r || '').trim(),
      reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed'
    }};
  }});
  const payload = {{
    exported_at: new Date().toISOString(),
    source: CATEGORY_CSV_NAME,
    decisions
  }};
  const blob = new Blob([JSON.stringify(payload, null, 2)], {{ type: 'application/json' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'stage2_8b_decisions_export.json';
  a.click();
}}

function parseCsvSimple(text) {{
  const rows = [];
  let row = [], cell = '', inQuotes = false;
  for (let i = 0; i < text.length; i++) {{
    const ch = text[i];
    if (inQuotes) {{
      if (ch === '"' && text[i+1] === '"') {{ cell += '"'; i++; }}
      else if (ch === '"') {{ inQuotes = false; }}
      else {{ cell += ch; }}
    }} else {{
      if (ch === '"') inQuotes = true;
      else if (ch === ',') {{ row.push(cell); cell = ''; }}
      else if (ch === '\\r') {{}}
      else if (ch === '\\n') {{ row.push(cell); rows.push(row); row = []; cell = ''; }}
      else cell += ch;
    }}
  }}
  if (cell.length || row.length) {{ row.push(cell); rows.push(row); }}
  const hdr = rows[0].map(h => h.replace(/^\\ufeff/, '').trim());
  return rows.slice(1).filter(r => r.length > 1).map(r => {{
    const obj = {{}};
    hdr.forEach((h, idx) => obj[h] = r[idx] ?? '');
    return obj;
  }});
}}

function importFile(ev) {{
  const f = ev.target.files && ev.target.files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {{
    const text = String(reader.result || '');
    const edits = loadBrowserEdits();
    const now = Date.now();
    if (f.name.toLowerCase().endsWith('.json')) {{
      const parsed = JSON.parse(text);
      const decs = parsed.decisions || parsed;
      Object.entries(decs).forEach(([fn, v]) => {{
        const d = (v.human_final_decision || v.decision || v.d || 'pending');
        const r = (v.human_reason || v.reason || v.r || '');
        if (d !== 'pending' || r) edits[fn] = {{ d, r, ts: now }};
      }});
    }} else {{
      parseCsvSimple(text).forEach(r => {{
        if (!r.filename) return;
        const d = (r.human_final_decision || 'pending').trim() || 'pending';
        const reason = (r.human_reason || '').trim();
        if (d !== 'pending' || reason) edits[r.filename] = {{ d, r: reason, ts: now }};
      }});
    }}
    saveBrowserEdits(edits);
    CATEGORY_ROWS.forEach(r => renderCardState(r.filename));
    updateHeaderStats();
    applyFilters();
    alert('Loaded saved decisions into browser view.');
  }};
  reader.readAsText(f);
}}

function openLightbox(src, fn, cap) {{
  document.getElementById('lightboxImg').src = src;
  document.getElementById('lightboxCap').textContent = `${{cap}} — ${{fn}}`;
  document.getElementById('lightbox').classList.add('open');
}}
function closeLightbox() {{
  document.getElementById('lightbox').classList.remove('open');
}}
document.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeLightbox(); }});

CATEGORY_ROWS.forEach(r => renderCardState(r.filename));
updateHeaderStats();
</script>
</body>
</html>
"""


def render_dashboard_v2_html(all_rows: list[dict[str, str]], category_meta: list[dict[str, str]]) -> str:
    state_map = {
        r["filename"]: {
            "d": r["human_final_decision"],
            "r": r["human_reason"],
            "s": r["reviewer_status"],
            "cat": r["food_label"],
        }
        for r in all_rows
    }
    initial_payload = json.dumps(
        {
            "generatedAtIso": now_iso(),
            "generatedAtMs": now_epoch_ms(),
            "decisions": state_map,
        },
        ensure_ascii=False,
    )
    meta_json = json.dumps(category_meta, ensure_ascii=False)
    all_rows_json = json.dumps(all_rows, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.8B — Human Review Dashboard (554 Images)</title>
<style>
  :root {{ --green: #166534; --green-dark: #14532d; --bg: #f4f7f5; --border: #d5e0d8; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: #1b2420; }}
  header {{ background: var(--green); color: #fff; padding: 18px 24px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 22px; }}
  .sub {{ font-size: 13px; color: #dcfce7; }}
  .container {{ max-width: 1480px; margin: 20px auto; padding: 0 16px 48px 16px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 16px; }}
  .kpi {{ background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; }}
  .kpi-label {{ font-size: 12px; color: #4b5563; font-weight: 700; text-transform: uppercase; }}
  .kpi-val {{ font-size: 26px; font-weight: 800; margin-top: 4px; color: var(--green-dark); }}
  .progress-wrap {{ background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-bottom: 16px; }}
  .bar-bg {{ width: 100%; height: 14px; background: #e5e7eb; border-radius: 99px; overflow: hidden; margin-top: 8px; }}
  .bar-fill {{ height: 100%; background: #16a34a; width: 0%; transition: width 0.2s; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px; }}
  .btn {{ background: var(--green); color: #fff; border: none; border-radius: 7px; padding: 9px 14px; font-weight: 700; cursor: pointer; font-size: 13px; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; }}
  .btn:hover {{ background: var(--green-dark); }}
  .btn-light {{ background: #fff; color: var(--green-dark); border: 1px solid #b6cbbd; }}
  .btn-light:hover {{ background: #ecfdf5; }}
  .unsaved-banner {{ display: none; background: #fffbeb; border: 1px solid #f59e0b; color: #92400e; border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; font-size: 13px; font-weight: 600; }}
  .quick-nav {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px; }}
  .quick-pill {{ background: #fff; border: 1px solid var(--border); color: var(--green-dark); text-decoration: none; padding: 5px 10px; border-radius: 99px; font-size: 12px; font-weight: 700; }}
  .quick-pill:hover {{ background: #dcfce7; }}
  .table-wrap {{ background: #fff; border: 1px solid var(--border); border-radius: 10px; overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; min-width: 980px; }}
  th, td {{ padding: 11px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }}
  th {{ background: #e8f4ec; color: var(--green-dark); font-weight: 700; }}
  tr:hover {{ background: #f8fbf9; }}
  a {{ color: #15803d; font-weight: 600; }}
  .mini-bar {{ width: 90px; height: 8px; background: #e5e7eb; border-radius: 99px; overflow: hidden; display: inline-block; vertical-align: middle; margin-right: 6px; }}
  .mini-fill {{ height: 100%; background: #16a34a; }}
  .pill {{ padding: 2px 8px; border-radius: 99px; font-size: 11.5px; font-weight: 700; }}
  .p-k {{ background: #dcfce7; color: #166534; }}
  .p-f {{ background: #fef3c7; color: #92400e; }}
  .p-r {{ background: #fee2e2; color: #991b1b; }}
  .workflow-box {{ background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-top: 18px; font-size: 13px; line-height: 1.5; }}
</style>
</head>
<body>
<header>
  <h1>NutriScan Stage 2.8B — Category-wise Human Review Dashboard (15 Categories, 554 Images)</h1>
  <div class="sub">Preserved v1 CSVs untouched | Versioned v2 working files | Safe non-overwriting backups & regenerable progress tracking</div>
</header>

<div class="container">
  <div class="kpi-grid">
    <div class="kpi"><div class="kpi-label">Total Images</div><div class="kpi-val" id="kpiTotal">554</div></div>
    <div class="kpi"><div class="kpi-label">Reviewed</div><div class="kpi-val" id="kpiReviewed">0</div></div>
    <div class="kpi"><div class="kpi-label">Pending</div><div class="kpi-val" id="kpiPending">554</div></div>
    <div class="kpi"><div class="kpi-label">Human KEEP</div><div class="kpi-val" id="kpiKeep">0</div></div>
    <div class="kpi"><div class="kpi-label">Human FLAG</div><div class="kpi-val" id="kpiFlag">0</div></div>
    <div class="kpi"><div class="kpi-label">Human REJECT</div><div class="kpi-val" id="kpiReject">0</div></div>
    <div class="kpi"><div class="kpi-label">Overall Progress</div><div class="kpi-val" id="kpiPct">0.0%</div></div>
  </div>

  <div class="progress-wrap">
    <div style="display:flex; justify-content:space-between; font-size:13px; font-weight:700;">
      <span>Overall Review Completion</span>
      <span id="barText">0 / 554 (0.0%)</span>
    </div>
    <div class="bar-bg"><div class="bar-fill" id="overallBar"></div></div>
  </div>

  <div class="unsaved-banner" id="unsavedBanner"></div>

  <div class="toolbar">
    <button type="button" class="btn" onclick="exportAllJson()">Export Safe-Save JSON (All 554)</button>
    <button type="button" class="btn btn-light" onclick="exportCombinedCsv()">Export Combined 554 CSV</button>
    <label class="btn btn-light" style="cursor:pointer;">
      Load Saved JSON / CSV <input type="file" accept=".json,.csv" style="display:none;" onchange="importAnyFile(event)" />
    </label>
    <select id="catFilter" class="btn btn-light" onchange="renderDashboard()">
      <option value="ALL">Show: All 15 Categories</option>
      <option value="INCOMPLETE">Show: Pending Categories Only</option>
      <option value="DONE">Show: Completed Categories</option>
    </select>
  </div>

  <div class="quick-nav" id="quickNav"></div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Order</th>
          <th>Category</th>
          <th>Total</th>
          <th>Reviewed</th>
          <th>Pending</th>
          <th>Human KEEP / FLAG / REJECT</th>
          <th>Progress</th>
          <th>Antigravity Recs (K/F/R)</th>
          <th>Visual Review</th>
          <th>Excel CSV (v2)</th>
          <th>Contact Sheets</th>
        </tr>
      </thead>
      <tbody id="dashBody"></tbody>
    </table>
  </div>

  <div class="workflow-box">
    <strong>How Safe Saving &amp; Resuming Works:</strong>
    <ul>
      <li><strong>Browser visual review:</strong> Open any category below, click <strong>KEEP</strong>, <strong>FLAG</strong>, or <strong>REJECT</strong>, and add notes. Decisions auto-save in your browser immediately.</li>
      <li><strong>Permanent safe-save to CSV + backup:</strong> Click <em>Export Safe-Save JSON (All 554)</em> above and run:<br/>
          <code>J:\\Nutriscan\\ai_model\\food_vision_env\\Scripts\\python.exe J:\\Nutriscan\\ai_model\\sync_stage2_8b_review_progress.py --import-json &lt;downloaded_json&gt;</code></li>
      <li><strong>Excel workflow:</strong> Edit any file in <code>worksheets_v2\\01_dabeli_review_v2.csv</code> .. <code>15_vada_pav_review_v2.csv</code>, then run:<br/>
          <code>J:\\Nutriscan\\ai_model\\food_vision_env\\Scripts\\python.exe J:\\Nutriscan\\ai_model\\sync_stage2_8b_review_progress.py --from-category-csvs</code></li>
      <li>Every sync automatically creates a timestamped backup in <code>backups\\</code> (never overwriting existing backups), updates <code>worksheets_v2\\</code>, regenerates <code>progress\\stage2_8b_category_progress_report_v2.txt</code>, and embeds confirmed decisions directly into all HTML pages so progress is never lost on reopen.</li>
    </ul>
  </div>
</div>

<script>
const STORAGE_KEY = 'nutriscan_stage2_8b_review_state_v2';
const CATEGORY_META = {meta_json};
const ALL_ROWS = {all_rows_json};
// __STAGE2_8B_SAVED_STATE_START__
const SAVED_DISK_STATE = {initial_payload};
// __STAGE2_8B_SAVED_STATE_END__

function loadBrowserEdits() {{
  try {{
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : {{}};
  }} catch (e) {{
    return {{}};
  }}
}}

function saveBrowserEdits(edits) {{
  try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(edits)); }} catch (e) {{}}
}}

function getMergedDecision(fn) {{
  const disk = (SAVED_DISK_STATE.decisions && SAVED_DISK_STATE.decisions[fn]) || {{ d: 'pending', r: '', s: 'pending' }};
  const edits = loadBrowserEdits();
  const ed = edits[fn];
  if (ed && typeof ed.ts === 'number' && ed.ts > (SAVED_DISK_STATE.generatedAtMs || 0)) {{
    return {{ d: ed.d || 'pending', r: ed.r || '', unsynced: (ed.d !== disk.d || (ed.r || '') !== (disk.r || '')) }};
  }}
  return {{ d: disk.d || 'pending', r: disk.r || '', unsynced: false }};
}}

function renderDashboard() {{
  const byCat = {{}};
  CATEGORY_META.forEach(m => byCat[m.food_label] = {{ total: 0, rev: 0, pend: 0, K: 0, F: 0, R: 0 }});
  let gTotal = 0, gRev = 0, gK = 0, gF = 0, gR = 0, unsynced = 0;

  ALL_ROWS.forEach(row => {{
    const st = getMergedDecision(row.filename);
    if (st.unsynced) unsynced++;
    const c = byCat[row.food_label];
    c.total++;
    gTotal++;
    if (st.d !== 'pending') {{ c.rev++; gRev++; }} else {{ c.pend++; }}
    if (st.d === 'KEEP') {{ c.K++; gK++; }}
    else if (st.d === 'FLAG') {{ c.F++; gF++; }}
    else if (st.d === 'REJECT') {{ c.R++; gR++; }}
  }});

  const gPend = gTotal - gRev;
  const gPct = gTotal ? ((100 * gRev) / gTotal).toFixed(1) : '0.0';
  document.getElementById('kpiTotal').textContent = gTotal;
  document.getElementById('kpiReviewed').textContent = gRev;
  document.getElementById('kpiPending').textContent = gPend;
  document.getElementById('kpiKeep').textContent = gK;
  document.getElementById('kpiFlag').textContent = gF;
  document.getElementById('kpiReject').textContent = gR;
  document.getElementById('kpiPct').textContent = gPct + '%';
  document.getElementById('barText').textContent = `${{gRev}} / ${{gTotal}} (${{gPct}}%)`;
  document.getElementById('overallBar').style.width = gPct + '%';

  const banner = document.getElementById('unsavedBanner');
  if (unsynced > 0) {{
    banner.style.display = 'block';
    banner.textContent = `You have ${{unsynced}} unsynced browser decision/note change(s). Click "Export Safe-Save JSON (All 554)" and run sync_stage2_8b_review_progress.py --import-json to back up and permanently save into worksheets_v2/.`;
  }} else {{
    banner.style.display = 'none';
  }}

  document.getElementById('quickNav').innerHTML = CATEGORY_META.map(m => {{
    const c = byCat[m.food_label];
    return `<a class="quick-pill" href="${{m.visual_html}}">#${{m.priority_order}} ${{m.food_label}} (${{c.rev}}/${{c.total}})</a>`;
  }}).join('');

  const filterMode = document.getElementById('catFilter').value;
  const tbody = document.getElementById('dashBody');
  tbody.innerHTML = CATEGORY_META.filter(m => {{
    const c = byCat[m.food_label];
    if (filterMode === 'INCOMPLETE') return c.pend > 0;
    if (filterMode === 'DONE') return c.pend === 0;
    return true;
  }}).map(m => {{
    const c = byCat[m.food_label];
    const pct = c.total ? ((100 * c.rev) / c.total).toFixed(1) : '0.0';
    return `<tr>
      <td><strong>${{m.priority_order}}</strong></td>
      <td><strong>${{m.food_label}}</strong></td>
      <td>${{c.total}}</td>
      <td>${{c.rev}}</td>
      <td>${{c.pend}}</td>
      <td><span class="pill p-k">K:${{c.K}}</span> <span class="pill p-f">F:${{c.F}}</span> <span class="pill p-r">R:${{c.R}}</span></td>
      <td><span class="mini-bar"><span class="mini-fill" style="width:${{pct}}%"></span></span>${{pct}}%</td>
      <td>${{m.rec_keep}} / ${{m.rec_flag}} / ${{m.rec_reject}}</td>
      <td><a href="${{m.visual_html}}">Open Visual Review</a></td>
      <td><a href="${{m.csv_rel}}">${{m.csv_name}}</a></td>
      <td>${{m.sheets_html}}</td>
    </tr>`;
  }}).join('');
}}

function csvEscape(v) {{
  const str = String(v ?? '');
  if (str.includes(',') || str.includes('"') || str.includes('\\n')) return '"' + str.replace(/"/g, '""') + '"';
  return str;
}}

function exportCombinedCsv() {{
  const cols = Object.keys(ALL_ROWS[0]);
  const lines = [cols.map(csvEscape).join(',')];
  const ts = new Date().toISOString();
  ALL_ROWS.forEach(row => {{
    const st = getMergedDecision(row.filename);
    const copy = {{ ...row }};
    copy.human_final_decision = st.d;
    copy.human_reason = (st.r || '').trim();
    copy.reviewer_status = st.d === 'pending' ? 'pending' : 'confirmed';
    copy.decision_source = st.d === 'pending' ? '' : 'dashboard_csv_export';
    copy.last_updated_at = st.d === 'pending' ? '' : ts;
    lines.push(cols.map(c => csvEscape(copy[c])).join(','));
  }});
  const blob = new Blob(['\\ufeff' + lines.join('\\r\\n')], {{ type: 'text/csv;charset=utf-8;' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = '00_all_554_working_review_v2.csv';
  a.click();
}}

function exportAllJson() {{
  const decisions = {{}};
  ALL_ROWS.forEach(row => {{
    const st = getMergedDecision(row.filename);
    decisions[row.filename] = {{
      human_final_decision: st.d,
      human_reason: (st.r || '').trim(),
      reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed'
    }};
  }});
  const blob = new Blob([JSON.stringify({{ exported_at: new Date().toISOString(), decisions }}, null, 2)], {{ type: 'application/json' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'stage2_8b_all_554_decisions.json';
  a.click();
}}

function parseCsvSimple(text) {{
  const rows = [];
  let row = [], cell = '', inQuotes = false;
  for (let i = 0; i < text.length; i++) {{
    const ch = text[i];
    if (inQuotes) {{
      if (ch === '"' && text[i+1] === '"') {{ cell += '"'; i++; }}
      else if (ch === '"') inQuotes = false;
      else cell += ch;
    }} else {{
      if (ch === '"') inQuotes = true;
      else if (ch === ',') {{ row.push(cell); cell = ''; }}
      else if (ch === '\\r') {{}}
      else if (ch === '\\n') {{ row.push(cell); rows.push(row); row = []; cell = ''; }}
      else cell += ch;
    }}
  }}
  if (cell.length || row.length) {{ row.push(cell); rows.push(row); }}
  const hdr = rows[0].map(h => h.replace(/^\\ufeff/, '').trim());
  return rows.slice(1).filter(r => r.length > 1).map(r => {{
    const obj = {{}};
    hdr.forEach((h, idx) => obj[h] = r[idx] ?? '');
    return obj;
  }});
}}

function importAnyFile(ev) {{
  const f = ev.target.files && ev.target.files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {{
    const text = String(reader.result || '');
    const edits = loadBrowserEdits();
    const now = Date.now();
    if (f.name.toLowerCase().endsWith('.json')) {{
      const parsed = JSON.parse(text);
      const decs = parsed.decisions || parsed;
      Object.entries(decs).forEach(([fn, v]) => {{
        const d = (v.human_final_decision || v.decision || v.d || 'pending');
        const r = (v.human_reason || v.reason || v.r || '');
        if (d !== 'pending' || r) edits[fn] = {{ d, r, ts: now }};
      }});
    }} else {{
      parseCsvSimple(text).forEach(r => {{
        if (!r.filename) return;
        const d = (r.human_final_decision || 'pending').trim() || 'pending';
        const reason = (r.human_reason || '').trim();
        if (d !== 'pending' || reason) edits[r.filename] = {{ d, r: reason, ts: now }};
      }});
    }}
    saveBrowserEdits(edits);
    renderDashboard();
    alert('Imported decisions into browser view.');
  }};
  reader.readAsText(f);
}}

renderDashboard();
</script>
</body>
</html>
"""


def main() -> None:
    before_snap = collect_immutable_snapshot()

    # Load from v1 working combined CSV cleanly (or preserve existing confirmed v2 edits if re-run)
    v1_rows = [normalize_row(r) for r in read_csv_rows(V1_ALL_554_CSV)]
    validate_all_554_rows(v1_rows)
    assert all(r["human_final_decision"] == "pending" for r in v1_rows)
    assert all(r["reviewer_status"] == "pending" for r in v1_rows)

    # Verify every image opens with PIL and no recommendations were converted
    for r in v1_rows:
        p = Path(r["original_image_path"])
        if not p.exists():
            raise FileNotFoundError(f"Missing image: {p}")
        with Image.open(p) as im:
            im.verify()

    working_rows = v1_rows
    if V2_ALL_554_CSV.exists():
        # Preserve any already saved human decisions in v2 via non-overwriting backup
        existing_v2 = {r["filename"]: normalize_row(r) for r in read_csv_rows(V2_ALL_554_CSV)}
        has_confirmed = any(r["human_final_decision"] != "pending" for r in existing_v2.values())
        if has_confirmed:
            create_non_overwriting_backup(WORKFLOW_DIR, reason_tag="pre_rebuild")
        merged_list: list[dict[str, str]] = []
        for r in v1_rows:
            prev = existing_v2.get(r["filename"])
            if prev and (prev["human_final_decision"] != "pending" or prev["human_reason"]):
                merged_list.append(prev)
            else:
                merged_list.append(r)
        working_rows = merged_list

    by_cat: dict[str, list[dict[str, str]]] = {cat: [] for cat in PRIORITY_ORDER}
    for r in working_rows:
        by_cat[r["food_label"]].append(r)

    category_meta: list[dict[str, str]] = []
    V2_BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    (WORKFLOW_DIR / "visual_review").mkdir(parents=True, exist_ok=True)

    for prio_idx, cat in enumerate(PRIORITY_ORDER, start=1):
        c_rows = by_cat[cat]
        rec_c = Counter(r["antigravity_recommendation"] for r in c_rows)
        sheet_links = get_sheet_links(cat, rec_c)
        sheets_html = " | ".join(
            f'<a href="../../{html.escape(rel_rep)}" target="_blank">{html.escape(lbl)}</a>'
            for lbl, rel_rep in sheet_links
        )
        cat_html_name = f"{prio_idx:02d}_{cat}_visual_review_v2.html"
        cat_csv_name = f"{prio_idx:02d}_{cat}_review_v2.csv"

        category_meta.append(
            {
                "priority_order": f"{prio_idx:02d}",
                "food_label": cat,
                "rec_keep": str(rec_c["KEEP"]),
                "rec_flag": str(rec_c["FLAG"]),
                "rec_reject": str(rec_c["REJECT"]),
                "visual_html": cat_html_name,
                "csv_name": cat_csv_name,
                "csv_rel": f"../worksheets_v2/{cat_csv_name}",
                "sheets_html": sheets_html,
            }
        )

        (WORKFLOW_DIR / "visual_review" / cat_html_name).write_text(
            render_category_v2_html(prio_idx, cat, c_rows, working_rows, sheet_links),
            encoding="utf-8",
        )

    V2_DASHBOARD_HTML.write_text(
        render_dashboard_v2_html(working_rows, category_meta),
        encoding="utf-8",
    )

    sync_res = write_v2_worksheets_and_progress(WORKFLOW_DIR, working_rows)

    after_snap = collect_immutable_snapshot()
    for p, h_before in before_snap.items():
        if after_snap.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    summary = sync_res["summary"]
    report_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.8B: Human Review Progress Tracking & Safe Saving System (v1)",
        "==========================================================================================",
        "",
        "1. VERSIONED v2 FILES CREATED (ALL v1 FILES PRESERVED UNCHANGED)",
        "---------------------------------------------------------------",
        f"- Improved offline dashboard      : {V2_DASHBOARD_HTML}",
        f"- Improved category HTML pages    : {WORKFLOW_DIR / 'visual_review'} (01_dabeli_visual_review_v2.html .. 15_vada_pav_visual_review_v2.html)",
        f"- Combined v2 working CSV         : {V2_ALL_554_CSV}",
        f"- 15 category v2 CSV worksheets   : {V2_WORKSHEETS_DIR} (01_dabeli_review_v2.csv .. 15_vada_pav_review_v2.csv)",
        f"- Regenerable progress CSV        : {V2_PROGRESS_CSV}",
        f"- Regenerable progress TXT report : {V2_PROGRESS_TXT}",
        f"- Safe non-overwriting backups dir: {V2_BACKUPS_DIR}",
        f"- Build / sync / test scripts     : {BASE_DIR / 'prepare_stage2_8b_review_system.py'}, {BASE_DIR / 'sync_stage2_8b_review_progress.py'}, {BASE_DIR / 'test_stage2_8b_review_system.py'}",
        "",
        "2. PRESERVED ORIGINAL & PROTECTED BASELINE HASHES (VERIFIED UNCHANGED)",
        "----------------------------------------------------------------------",
        f"- dabeli_human_decisions_v1.csv               : {after_snap[REPORTS_DIR / 'dabeli_human_decisions_v1.csv']}",
        f"- remaining_14_categories_human_decisions_v1  : {after_snap[REPORTS_DIR / 'remaining_14_categories_human_decisions_v1.csv']}",
        f"- master_human_review_checklist_v1.csv        : {after_snap[REPORTS_DIR / 'master_human_review_checklist_v1.csv']}",
        f"- Stage 2.8A 00_all_554_working_review_v1.csv : {after_snap[V1_ALL_554_CSV]}",
        f"- models/nova_model.joblib                    : {after_snap[BASE_DIR / 'models' / 'nova_model.joblib']}",
        f"- dataset/nova_training_data.csv              : {after_snap[BASE_DIR / 'dataset' / 'nova_training_data.csv']}",
        f"- dataset/processed/nutriscan_indian_food_db  : {after_snap[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']}",
        "",
        "3. CURRENT PROGRESS & VALIDATION SUMMARY",
        "----------------------------------------",
        f"- Unique image records            : {summary['total_images']} (0 duplicates; all 554 image files verified on disk)",
        f"- Human reviewed / pending        : {summary['reviewed_count']} reviewed / {summary['pending_count']} pending ({summary['overall_percent']})",
        f"- Human KEEP / FLAG / REJECT      : KEEP={summary['human_keep']}, FLAG={summary['human_flag']}, REJECT={summary['human_reject']}",
        f"- Antigravity reference counts    : KEEP={summary['rec_keep']}, FLAG={summary['rec_flag']}, REJECT={summary['rec_reject']}",
        "- Auto-converted recommendations    : 0",
        "",
        "4. SAFE SAVING & PROGRESS SYNC COMMANDS",
        "---------------------------------------",
        "- Sync from browser-exported JSON (with automatic non-overwriting backup):",
        "  J:\\Nutriscan\\ai_model\\food_vision_env\\Scripts\\python.exe J:\\Nutriscan\\ai_model\\sync_stage2_8b_review_progress.py --import-json <path_to_json>",
        "- Sync from edited Excel v2 category CSVs in worksheets_v2/ (with automatic backup):",
        "  J:\\Nutriscan\\ai_model\\food_vision_env\\Scripts\\python.exe J:\\Nutriscan\\ai_model\\sync_stage2_8b_review_progress.py --from-category-csvs",
        "- Regenerate progress CSV/TXT and embed disk decisions into HTML dashboard/pages:",
        "  J:\\Nutriscan\\ai_model\\food_vision_env\\Scripts\\python.exe J:\\Nutriscan\\ai_model\\sync_stage2_8b_review_progress.py",
        "",
    ]
    OUT_STAGE2_8B_REPORT_TXT.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"Built Stage 2.8B dashboard & v2 files under {WORKFLOW_DIR}")
    print(f"Wrote {OUT_STAGE2_8B_REPORT_TXT}")
    print("STAGE2_8B_SYSTEM_OK")


if __name__ == "__main__":
    main()
