from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path

from collect_stage2_11_supplemental import UNDERREP_TARGETS
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, REPORTS_DIR, collect_immutable_snapshot
from sync_stage2_11_supplemental_review import (
    SUPP_DIR,
    SUPP_VISUAL_DIR,
    TARGET_CATS,
    V1_REVIEW_CSV,
    V2_REVIEW_CSV,
    V2_SUPP_COLS,
    compute_and_write_progress,
    create_backup,
    make_embedded_state_js,
    normalize_row,
    read_csv_rows,
    write_csv_rows,
)
from sync_stage2_8b_review_progress import sha256_file


CATEGORY_PAGE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.11 Supplemental Review (v2) — __CAT_LABEL__</title>
<style>
  :root { --green: #166534; --green-dark: #14532d; --bg: #f4f7f5; --border: #d5e0d8; }
  * { box-sizing: border-box; }
  body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: #1b2420; }
  header { background: var(--green); color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 20; box-shadow: 0 2px 8px rgba(0,0,0,0.16); }
  .head-top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; }
  header h1 { margin: 0; font-size: 19px; }
  .stats-pill { background: rgba(255,255,255,0.16); padding: 6px 12px; border-radius: 6px; font-size: 13px; font-weight: 700; }
  .nav-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 10px; font-size: 13px; }
  .btn, .nav-btn { background: #fff; color: var(--green-dark); border: none; border-radius: 6px; padding: 7px 11px; font-weight: 700; cursor: pointer; text-decoration: none; font-size: 12.5px; display: inline-flex; align-items: center; gap: 5px; }
  .btn:hover, .nav-btn:hover { background: #dcfce7; }
  .nav-btn.disabled { opacity: 0.45; pointer-events: none; }
  .nav-select { padding: 6px 10px; border-radius: 6px; border: none; font-weight: 700; font-size: 12.5px; }
  .wrap { max-width: 1540px; margin: 18px auto; padding: 0 16px 48px 16px; }
  .notice { background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 8px; padding: 11px 14px; margin-bottom: 12px; font-size: 12.5px; line-height: 1.45; }
  .shortcuts { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 9px 14px; margin-bottom: 12px; font-size: 12.5px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  .kbd { background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; padding: 1px 6px; font-family: Consolas, monospace; font-weight: 700; }
  .filter-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; background: #fff; padding: 10px 14px; border: 1px solid var(--border); border-radius: 8px; }
  .filter-btn { border: 1px solid #bfd0c5; background: #f8fbf9; color: #1b2420; border-radius: 6px; padding: 6px 11px; cursor: pointer; font-weight: 600; font-size: 12.5px; }
  .filter-btn.active { background: var(--green); color: #fff; border-color: var(--green); }
  .search-input { margin-left: auto; padding: 7px 10px; border: 1px solid #bfd0c5; border-radius: 6px; min-width: 220px; font-size: 13px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(430px, 1fr)); gap: 16px; }
  .card { background: #fff; border: 2px solid var(--border); border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; transition: border-color 0.15s, box-shadow 0.15s; }
  .card.card-focused { box-shadow: 0 0 0 3px rgba(22, 101, 52, 0.35); }
  .card.state-KEEP { border-color: #16a34a; }
  .card.state-FLAG { border-color: #d97706; }
  .card.state-REJECT { border-color: #dc2626; }
  .img-box { position: relative; height: 320px; background: #eaeceb; display: flex; align-items: center; justify-content: center; overflow: hidden; }
  .img-box img { max-width: 100%; max-height: 100%; object-fit: contain; cursor: zoom-in; }
  .zoom-btn { position: absolute; right: 8px; bottom: 8px; background: rgba(17,24,39,0.78); color: #fff; border: none; border-radius: 5px; padding: 5px 9px; font-size: 11.5px; font-weight: 700; cursor: pointer; }
  .card-body { padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; flex: 1; font-size: 12.5px; }
  .head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
  .cat { background: #e8f4ec; color: var(--green-dark); padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; text-transform: uppercase; }
  .pill { margin-left: auto; padding: 3px 10px; border-radius: 99px; font-weight: 700; font-size: 11.5px; }
  .pill-pending { background: #e5e7eb; color: #374151; }
  .pill-KEEP { background: #16a34a; color: #fff; }
  .pill-FLAG { background: #d97706; color: #fff; }
  .pill-REJECT { background: #dc2626; color: #fff; }
  .meta { word-break: break-word; color: #374151; }
  .meta a { color: #15803d; }
  .reason { background: #fffbeb; padding: 6px 8px; border-radius: 6px; color: #78350f; }
  .btns { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: auto; padding-top: 8px; border-top: 1px solid #e6ede8; }
  .dec-btn { padding: 9px 4px; border: 1.5px solid #cbd5e1; border-radius: 6px; font-weight: 700; cursor: pointer; background: #f8fafc; color: #1e293b; font-size: 12.5px; }
  .dec-btn[data-val="KEEP"].active { background: #16a34a; border-color: #158034; color: #fff; }
  .dec-btn[data-val="FLAG"].active { background: #d97706; border-color: #b45309; color: #fff; }
  .dec-btn[data-val="REJECT"].active { background: #dc2626; border-color: #b91c1c; color: #fff; }
  .dec-btn[data-val="pending"].active { background: #475569; border-color: #334155; color: #fff; }
  .r-in { padding: 7px 9px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12.5px; width: 100%; }
  .empty-state { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 28px; text-align: center; font-size: 14px; }
  .modal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.88); z-index: 60; align-items: center; justify-content: center; padding: 16px; }
  .modal.open { display: flex; }
  .lb-box { background: #111827; color: #f9fafb; border-radius: 12px; max-width: 1120px; width: 100%; padding: 16px; display: flex; flex-direction: column; gap: 12px; max-height: 94vh; overflow-y: auto; }
  .lb-img-wrap { display: flex; justify-content: center; align-items: center; background: #030712; border-radius: 8px; max-height: 62vh; overflow: hidden; }
  .lb-img-wrap img { max-width: 100%; max-height: 62vh; object-fit: contain; }
  .lb-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; }
  .conflict-box { background: #fff; color: #1b2420; border-radius: 12px; max-width: 680px; width: 100%; padding: 20px; max-height: 85vh; overflow-y: auto; }
  .conflict-list { background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 10px 12px; max-height: 220px; overflow-y: auto; font-size: 12.5px; margin: 10px 0; }
  @media (max-width: 680px) {
    .grid { grid-template-columns: 1fr; }
    .img-box { height: 250px; }
    .search-input { margin-left: 0; width: 100%; }
    .btns { grid-template-columns: repeat(2, 1fr); }
  }
</style>
</head>
<body>
<header>
  <div class="head-top">
    <h1>Stage 2.11 Supplemental Review (v2) — __CAT_LABEL__ (__CAT_COUNT__ Candidates | Current KEEP: __CUR_KEEP__ | Needed: __NEEDED__)</h1>
    <div class="stats-pill" id="statPill">Reviewed: 0 / __CAT_COUNT__ (0.0%) | Pending: __CAT_COUNT__ | KEEP: 0 | FLAG: 0 | REJECT: 0</div>
  </div>
  <div class="nav-bar">
    <a class="nav-btn" href="00_supplemental_dashboard_v2.html">← Supplemental Dashboard</a>
    <a class="nav-btn __PREV_DISABLED__" href="__PREV_HREF__">‹ Prev Category</a>
    <select class="nav-select" aria-label="Switch category" onchange="if(this.value) location.href=this.value;">__CAT_OPTIONS__</select>
    <a class="nav-btn __NEXT_DISABLED__" href="__NEXT_HREF__">Next Category ›</a>
    <a class="nav-btn" href="../__SHEET_REL__" target="_blank">Contact Sheet</a>
    <button type="button" class="btn" id="prevImgBtn" onclick="navigateImage(-1)">‹ Prev Image</button>
    <button type="button" class="btn" id="nextImgBtn" onclick="navigateImage(1)">Next Image ›</button>
    <button type="button" class="btn" onclick="openActiveLightbox()">Focus Viewer</button>
    <button type="button" class="btn" onclick="downloadCategoryCsv()">Export Category CSV</button>
    <button type="button" class="btn" onclick="downloadSafeSaveJson()">Export Safe-Save JSON</button>
    <label class="btn" style="cursor:pointer;">
      Import Safe-Save JSON <input type="file" id="importJsonInput" accept=".json" style="display:none;" onchange="handleImportFile(event)" />
    </label>
  </div>
</header>

<div class="wrap">
  <div class="notice">
    <strong>Safe Saving &amp; Browser Limitation Notice:</strong> Offline HTML pages running via <code>file://</code> cannot silently overwrite arbitrary local CSV files on disk without browser security restrictions. Therefore, every click saves immediately under versioned browser storage (<code>nutriscan_stage2_11_supp_review_v2</code>) across refreshes. Use <strong>Export Safe-Save JSON</strong> + <code>sync_stage2_11_supplemental_review.py --import-json &lt;file&gt;</code> (or <strong>Import Safe-Save JSON</strong> here) to back up and synchronize permanently into <code>human_review_supplemental_v2.csv</code>. Conflicting imports always pause and ask before overwriting.
  </div>

  <div class="shortcuts">
    <strong>Keyboard Shortcuts:</strong>
    <span><span class="kbd">K</span> KEEP</span>
    <span><span class="kbd">F</span> FLAG</span>
    <span><span class="kbd">R</span> REJECT</span>
    <span><span class="kbd">P</span> Pending</span>
    <span><span class="kbd">←</span> / <span class="kbd">→</span> Prev / Next Image</span>
    <span><span class="kbd">V</span> Focus Viewer</span>
    <span><span class="kbd">Esc</span> Close Modal</span>
    <span style="margin-left:auto;font-weight:700;" id="activeCardLabel">Active: none</span>
  </div>

  <div class="filter-bar">
    <button type="button" class="filter-btn active" data-filter="ALL" onclick="setFilter('ALL', this)">All (__CAT_COUNT__)</button>
    <button type="button" class="filter-btn" data-filter="pending" onclick="setFilter('pending', this)">Pending</button>
    <button type="button" class="filter-btn" data-filter="REVIEWED" onclick="setFilter('REVIEWED', this)">Reviewed</button>
    <button type="button" class="filter-btn" data-filter="KEEP" onclick="setFilter('KEEP', this)">KEEP</button>
    <button type="button" class="filter-btn" data-filter="FLAG" onclick="setFilter('FLAG', this)">FLAG</button>
    <button type="button" class="filter-btn" data-filter="REJECT" onclick="setFilter('REJECT', this)">REJECT</button>
    <input type="search" class="search-input" id="searchInput" placeholder="Search filename, creator, license, or note..." oninput="applyFilters()" />
  </div>

  <div class="grid" id="cardsGrid">__CARDS_HTML__</div>
</div>

<div class="modal" id="lightboxModal" onclick="if(event.target===this) closeLightbox()">
  <div class="lb-box">
    <div style="display:flex; justify-content:space-between; align-items:center; gap:10px;">
      <strong id="lbTitle">Image Preview</strong>
      <button type="button" class="btn" onclick="closeLightbox()">Close (Esc)</button>
    </div>
    <div class="lb-img-wrap"><img id="lbImg" src="" alt="" /></div>
    <div id="lbMeta" style="font-size:12.5px; color:#d1d5db; word-break:break-word;"></div>
    <div class="lb-controls">
      <div style="display:flex; gap:8px;">
        <button type="button" class="btn" onclick="navigateImage(-1); if(activeFn) openLightbox(activeFn);">‹ Prev Image</button>
        <button type="button" class="btn" onclick="navigateImage(1); if(activeFn) openLightbox(activeFn);">Next Image ›</button>
      </div>
      <div style="display:flex; gap:8px;">
        <button type="button" class="dec-btn" data-val="KEEP" onclick="if(activeFn){setDecision(activeFn,'KEEP'); openLightbox(activeFn);}">KEEP (K)</button>
        <button type="button" class="dec-btn" data-val="FLAG" onclick="if(activeFn){setDecision(activeFn,'FLAG'); openLightbox(activeFn);}">FLAG (F)</button>
        <button type="button" class="dec-btn" data-val="REJECT" onclick="if(activeFn){setDecision(activeFn,'REJECT'); openLightbox(activeFn);}">REJECT (R)</button>
        <button type="button" class="dec-btn" data-val="pending" onclick="if(activeFn){setDecision(activeFn,'pending'); openLightbox(activeFn);}">Pending (P)</button>
      </div>
    </div>
  </div>
</div>

<div class="modal" id="conflictModal">
  <div class="conflict-box">
    <h2 style="margin-top:0; color:#991b1b;">Import Conflicts Detected</h2>
    <p id="conflictSummary" style="font-size:13px;"></p>
    <div class="conflict-list" id="conflictList"></div>
    <div style="display:flex; flex-wrap:wrap; gap:8px; justify-content:flex-end;">
      <button type="button" class="btn" style="border:1px solid #cbd5e1;" onclick="resolveConflictModal('cancel')">Cancel Import</button>
      <button type="button" class="btn" style="background:#d97706;color:#fff;" onclick="resolveConflictModal('skip_conflicts')">Import Non-Conflicting Only</button>
      <button type="button" class="btn" style="background:#dc2626;color:#fff;" onclick="resolveConflictModal('overwrite')">Overwrite All Conflicts</button>
    </div>
  </div>
</div>

<script>
const STORAGE_KEY = 'nutriscan_stage2_11_supp_review_v2';
const CATEGORY_NAME = __CAT_JSON__;
const CATEGORY_ROWS = __CAT_ROWS_JSON__;
const ALL_ROWS_META = __ALL_META_JSON__;
// __STAGE2_11_SUPP_STATE_START__
const SAVED_DISK_STATE = __INITIAL_STATE_JSON__;
// __STAGE2_11_SUPP_STATE_END__

let activeFilter = 'ALL';
let activeFn = CATEGORY_ROWS.length ? CATEGORY_ROWS[0].filename : null;
let pendingImportData = null;

function readStorageMap() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch (e) {
    return {};
  }
}

function writeStorageMap(obj) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(obj));
  } catch (e) {}
}

function getMergedDecision(fn) {
  const disk = (SAVED_DISK_STATE.decisions && SAVED_DISK_STATE.decisions[fn]) || { d: 'pending', r: '', s: 'pending' };
  const edits = readStorageMap();
  const ed = edits[fn];
  if (ed && typeof ed.ts === 'number' && ed.ts > (SAVED_DISK_STATE.generatedAtMs || 0)) {
    const dec = ed.d || 'pending';
    return { d: dec, r: ed.r || '', s: dec === 'pending' ? 'pending' : 'confirmed' };
  }
  const dec = disk.d || 'pending';
  return { d: dec, r: disk.r || '', s: dec === 'pending' ? 'pending' : 'confirmed' };
}

function setActiveCard(fn) {
  activeFn = fn;
  document.querySelectorAll('article.card').forEach(c => {
    c.classList.toggle('card-focused', c.dataset.fn === fn);
  });
  const lbl = document.getElementById('activeCardLabel');
  if (lbl) lbl.textContent = fn ? ('Active: ' + fn) : 'Active: none';
}

function setDecision(fn, dec) {
  if (!['pending', 'KEEP', 'FLAG', 'REJECT'].includes(dec)) return false;
  const edits = readStorageMap();
  const cur = getMergedDecision(fn);
  edits[fn] = { d: dec, r: cur.r || '', ts: Date.now() };
  writeStorageMap(edits);
  setActiveCard(fn);
  renderCardState(fn);
  updateStats();
  applyFilters();
  return true;
}

function setReason(fn, text) {
  const edits = readStorageMap();
  const cur = getMergedDecision(fn);
  edits[fn] = { d: cur.d || 'pending', r: String(text || ''), ts: Date.now() };
  writeStorageMap(edits);
}

function renderCardState(fn) {
  const cards = document.querySelectorAll('article.card');
  let card = null;
  cards.forEach(c => { if (c.dataset.fn === fn) card = c; });
  if (!card) return;
  const st = getMergedDecision(fn);
  card.classList.remove('state-pending', 'state-KEEP', 'state-FLAG', 'state-REJECT');
  card.classList.add('state-' + st.d);
  card.dataset.human = st.d;

  const pill = card.querySelector('.pill');
  if (pill) {
    pill.className = 'pill pill-' + st.d;
    pill.textContent = st.d === 'pending' ? 'PENDING' : st.d;
  }
  card.querySelectorAll('.dec-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.val === st.d);
  });
  const inp = card.querySelector('.r-in');
  if (inp && inp.value !== st.r) inp.value = st.r;
}

function getCategoryCounts() {
  const counts = { total: CATEGORY_ROWS.length, reviewed: 0, pending: 0, KEEP: 0, FLAG: 0, REJECT: 0 };
  CATEGORY_ROWS.forEach(r => {
    const st = getMergedDecision(r.filename);
    if (st.d === 'pending') counts.pending++;
    else {
      counts.reviewed++;
      counts[st.d]++;
    }
  });
  return counts;
}

function updateStats() {
  const c = getCategoryCounts();
  const pct = c.total ? ((100 * c.reviewed) / c.total).toFixed(1) : '0.0';
  const el = document.getElementById('statPill');
  if (el) {
    el.textContent = `Reviewed: ${c.reviewed} / ${c.total} (${pct}%) | Pending: ${c.pending} | KEEP: ${c.KEEP} | FLAG: ${c.FLAG} | REJECT: ${c.REJECT}`;
  }
  return c;
}

function setFilter(mode, btn) {
  activeFilter = mode;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  applyFilters();
}

function applyFilters() {
  const qEl = document.getElementById('searchInput');
  const q = qEl ? qEl.value.trim().toLowerCase() : '';
  document.querySelectorAll('article.card').forEach(card => {
    const d = card.dataset.human || 'pending';
    let show = true;
    if (activeFilter === 'pending') show = (d === 'pending');
    else if (activeFilter === 'REVIEWED') show = (d !== 'pending');
    else if (activeFilter === 'KEEP' || activeFilter === 'FLAG' || activeFilter === 'REJECT') show = (d === activeFilter);
    if (show && q) show = card.textContent.toLowerCase().includes(q);
    card.style.display = show ? 'flex' : 'none';
  });
}

function getVisibleFilenames() {
  const list = [];
  document.querySelectorAll('article.card').forEach(c => {
    if (c.style.display !== 'none') list.push(c.dataset.fn);
  });
  return list;
}

function navigateImage(delta) {
  const visible = getVisibleFilenames();
  if (!visible.length) return null;
  let idx = visible.indexOf(activeFn);
  if (idx === -1) idx = 0;
  else idx = Math.max(0, Math.min(visible.length - 1, idx + delta));
  const nextFn = visible[idx];
  setActiveCard(nextFn);
  document.querySelectorAll('article.card').forEach(c => {
    if (c.dataset.fn === nextFn && typeof c.scrollIntoView === 'function') {
      c.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  });
  return nextFn;
}

function openLightbox(fn) {
  const row = CATEGORY_ROWS.find(r => r.filename === fn);
  if (!row) return;
  setActiveCard(fn);
  const st = getMergedDecision(fn);
  const idx = CATEGORY_ROWS.findIndex(r => r.filename === fn) + 1;
  document.getElementById('lbTitle').textContent = `#${idx} / ${CATEGORY_ROWS.length} — ${row.filename} [Human: ${st.d.toUpperCase()}]`;
  document.getElementById('lbImg').src = '../' + row.relative_path_from_supp.replace(/\\/g, '/');
  document.getElementById('lbMeta').textContent = `${row.original_commons_filename} | ${row.image_width}x${row.image_height} | ${row.license} | Creator: ${row.creator_or_attribution}`;
  document.querySelectorAll('#lightboxModal .dec-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.val === st.d);
  });
  document.getElementById('lightboxModal').classList.add('open');
}

function openActiveLightbox() {
  if (activeFn) openLightbox(activeFn);
}

function closeLightbox() {
  document.getElementById('lightboxModal').classList.remove('open');
}

function csvEscape(v) {
  const s = String(v ?? '');
  if (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) {
    return '"' + s.replace(/"/g, '""') + '"';
  }
  return s;
}

function buildCategoryCsvContent() {
  const cols = [
    'food_label','filename','relative_path_from_supp','local_image_path',
    'original_commons_filename','original_source_url','creator_or_attribution',
    'license','license_url','image_width','image_height','blur_score',
    'duplicate_check_status','suggested_review_reason',
    'human_final_decision','human_reason','reviewer_status'
  ];
  const lines = [cols.map(csvEscape).join(',')];
  CATEGORY_ROWS.forEach(r => {
    const st = getMergedDecision(r.filename);
    const copy = {
      ...r,
      human_final_decision: st.d,
      human_reason: (st.r || '').trim(),
      reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed'
    };
    lines.push(cols.map(k => csvEscape(copy[k])).join(','));
  });
  return '\ufeff' + lines.join('\r\n');
}

function downloadCategoryCsv() {
  const content = buildCategoryCsvContent();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8;' }));
  a.download = CATEGORY_NAME + '_supplemental_review_v2.csv';
  a.click();
}

function buildSafeSaveJsonObject() {
  const decisions = {};
  ALL_ROWS_META.forEach(r => {
    const st = getMergedDecision(r.filename);
    decisions[r.filename] = {
      food_label: r.food_label,
      human_final_decision: st.d,
      human_reason: (st.r || '').trim(),
      reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed'
    };
  });
  return {
    schema_version: 'stage2_11_supp_v2',
    exported_at: new Date().toISOString(),
    source_page: CATEGORY_NAME + '_review_v2.html',
    total_records: ALL_ROWS_META.length,
    decisions
  };
}

function downloadSafeSaveJson() {
  const payload = buildSafeSaveJsonObject();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_11_supplemental_decisions_safe_save.json';
  a.click();
}

function analyzeImportPayload(payload) {
  const rawDecs = (payload && typeof payload === 'object' && payload.decisions && typeof payload.decisions === 'object')
    ? payload.decisions
    : payload;
  if (!rawDecs || typeof rawDecs !== 'object') {
    throw new Error('Invalid JSON structure: expected decisions object.');
  }
  const validSet = new Set(['pending', 'KEEP', 'FLAG', 'REJECT']);
  const conflicts = [];
  const updates = {};
  const validFns = new Set(ALL_ROWS_META.map(r => r.filename));

  Object.entries(rawDecs).forEach(([fn, val]) => {
    if (!validFns.has(fn)) return;
    const rawD = (typeof val === 'string') ? val : (val.human_final_decision || val.decision || val.d || 'pending');
    const normD = String(rawD).trim().toLowerCase() === 'pending' ? 'pending' : String(rawD).trim().toUpperCase();
    if (!validSet.has(normD)) throw new Error('Invalid decision for ' + fn + ': ' + rawD);
    const normR = (typeof val === 'object' && val) ? String(val.human_reason || val.reason || val.r || '').trim() : '';

    const cur = getMergedDecision(fn);
    const isConflict = (cur.d !== 'pending' && normD !== cur.d);
    if (isConflict) {
      conflicts.push({ filename: fn, existing: cur.d, incoming: normD, reason: normR });
    }
    updates[fn] = { d: normD, r: normR, conflict: isConflict };
  });

  return { updates, conflicts };
}

function applyImportAnalysis(analysis, mode) {
  if (mode === 'cancel') return { applied: 0, skippedConflicts: analysis.conflicts.length };
  const edits = readStorageMap();
  const ts = Date.now();
  let applied = 0, skippedConflicts = 0;

  Object.entries(analysis.updates).forEach(([fn, item]) => {
    if (item.conflict && mode === 'skip_conflicts') {
      skippedConflicts++;
      return;
    }
    if (item.d !== 'pending' || item.r !== '' || mode === 'overwrite') {
      edits[fn] = { d: item.d, r: item.r, ts };
      applied++;
    }
  });

  writeStorageMap(edits);
  CATEGORY_ROWS.forEach(r => renderCardState(r.filename));
  updateStats();
  applyFilters();
  return { applied, skippedConflicts };
}

function handleImportFile(ev) {
  const f = ev.target.files && ev.target.files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const parsed = JSON.parse(String(reader.result || '{}'));
      const analysis = analyzeImportPayload(parsed);
      if (analysis.conflicts.length > 0) {
        pendingImportData = analysis;
        document.getElementById('conflictSummary').textContent =
          `Found ${analysis.conflicts.length} conflict(s) where incoming JSON differs from an already confirmed decision. Existing decisions will NOT be overwritten silently.`;
        document.getElementById('conflictList').innerHTML = analysis.conflicts
          .map(c => `<div><strong>${c.filename}</strong>: existing=<code>${c.existing}</code> vs incoming=<code>${c.incoming}</code></div>`)
          .join('');
        document.getElementById('conflictModal').classList.add('open');
      } else {
        const res = applyImportAnalysis(analysis, 'skip_conflicts');
        alert(`Imported ${res.applied} record(s) with 0 conflicts.`);
      }
    } catch (err) {
      alert('Failed to import JSON: ' + err.message);
    }
  };
  reader.readAsText(f);
  ev.target.value = '';
}

function resolveConflictModal(mode) {
  document.getElementById('conflictModal').classList.remove('open');
  if (!pendingImportData) return;
  const res = applyImportAnalysis(pendingImportData, mode);
  pendingImportData = null;
  if (mode !== 'cancel') {
    alert(`Import finished: ${res.applied} applied, ${res.skippedConflicts} conflict(s) preserved.`);
  }
}

document.getElementById('cardsGrid').addEventListener('click', (e) => {
  const btn = e.target.closest ? e.target.closest('.dec-btn') : null;
  if (btn && btn.dataset.fn && btn.dataset.val) {
    setDecision(btn.dataset.fn, btn.dataset.val);
    return;
  }
  const zoom = e.target.closest ? e.target.closest('.zoom-btn') : null;
  if (zoom && zoom.dataset.fn) {
    openLightbox(zoom.dataset.fn);
    return;
  }
  const img = e.target && e.target.tagName === 'IMG' && e.target.dataset.fn ? e.target : null;
  if (img) {
    openLightbox(img.dataset.fn);
    return;
  }
  const card = e.target.closest ? e.target.closest('article.card') : null;
  if (card && card.dataset.fn) {
    setActiveCard(card.dataset.fn);
  }
});

document.getElementById('cardsGrid').addEventListener('input', (e) => {
  const inp = e.target && e.target.classList && e.target.classList.contains('r-in') ? e.target : null;
  if (inp && inp.dataset.fn) {
    setReason(inp.dataset.fn, inp.value);
  }
});

function handleKeydown(e) {
  const tag = document.activeElement && document.activeElement.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
  if (e.key === 'Escape') {
    closeLightbox();
    resolveConflictModal('cancel');
    return;
  }
  if (!activeFn) return;
  const k = e.key.toLowerCase();
  const isLbOpen = document.getElementById('lightboxModal').classList.contains('open');
  if (k === 'k') { setDecision(activeFn, 'KEEP'); if (isLbOpen) openLightbox(activeFn); }
  else if (k === 'f') { setDecision(activeFn, 'FLAG'); if (isLbOpen) openLightbox(activeFn); }
  else if (k === 'r') { setDecision(activeFn, 'REJECT'); if (isLbOpen) openLightbox(activeFn); }
  else if (k === 'p' || k === '0') { setDecision(activeFn, 'pending'); if (isLbOpen) openLightbox(activeFn); }
  else if (e.key === 'ArrowRight' || k === 'j') {
    const nxt = navigateImage(1);
    if (isLbOpen && nxt) openLightbox(nxt);
  } else if (e.key === 'ArrowLeft' || k === 'u') {
    const prv = navigateImage(-1);
    if (isLbOpen && prv) openLightbox(prv);
  } else if (k === 'v') {
    openActiveLightbox();
  }
}
document.addEventListener('keydown', handleKeydown);

CATEGORY_ROWS.forEach(r => renderCardState(r.filename));
if (activeFn) setActiveCard(activeFn);
updateStats();
</script>
</body>
</html>
"""


DASHBOARD_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.11 Supplemental Human Review Dashboard (v2)</title>
<style>
  :root { --green: #166534; --green-dark: #14532d; --bg: #f4f7f5; --border: #d5e0d8; }
  * { box-sizing: border-box; }
  body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: #1b2420; }
  header { background: var(--green); color: #fff; padding: 18px 24px; }
  header h1 { margin: 0 0 6px 0; font-size: 22px; }
  .sub { font-size: 13px; color: #dcfce7; }
  .wrap { max-width: 1400px; margin: 20px auto; padding: 0 16px 48px 16px; }
  .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .kpi { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
  .kpi-label { font-size: 11.5px; color: #4b5563; font-weight: 700; text-transform: uppercase; }
  .kpi-val { font-size: 25px; font-weight: 800; margin-top: 4px; color: var(--green-dark); }
  .toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px; }
  .btn { background: var(--green); color: #fff; border: none; border-radius: 7px; padding: 9px 14px; font-weight: 700; cursor: pointer; font-size: 13px; text-decoration: none; display: inline-flex; align-items: center; }
  .btn-light { background: #fff; color: var(--green-dark); border: 1px solid #b6cbbd; }
  .table-wrap { background: #fff; border: 1px solid var(--border); border-radius: 10px; overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; min-width: 900px; }
  th, td { padding: 11px 12px; border-bottom: 1px solid #e6ede8; text-align: left; font-size: 13px; }
  th { background: #e8f4ec; color: var(--green-dark); font-weight: 700; }
  a { color: #15803d; font-weight: 700; }
  .mini-bar { width: 90px; height: 8px; background: #e5e7eb; border-radius: 99px; overflow: hidden; display: inline-block; vertical-align: middle; margin-right: 6px; }
  .mini-fill { height: 100%; background: #16a34a; }
  .note-box { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-top: 16px; font-size: 13px; line-height: 1.5; }
  .modal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.75); z-index: 60; align-items: center; justify-content: center; padding: 16px; }
  .modal.open { display: flex; }
  .conflict-box { background: #fff; color: #1b2420; border-radius: 12px; max-width: 680px; width: 100%; padding: 20px; max-height: 85vh; overflow-y: auto; }
  .conflict-list { background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 10px 12px; max-height: 220px; overflow-y: auto; font-size: 12.5px; margin: 10px 0; }
</style>
</head>
<body>
<header>
  <h1>NutriScan Stage 2.11 Supplemental Human Review Dashboard (v2 — __TOTAL_CANDS__ New Pending Images)</h1>
  <div class="sub">Versioned v2 UI | LocalStorage key: <code>nutriscan_stage2_11_supp_review_v2</code> | Preserves v1 backups &amp; 554 finalized records</div>
</header>

<div class="wrap">
  <div class="kpi-grid">
    <div class="kpi"><div class="kpi-label">Supplemental Total</div><div class="kpi-val" id="kpiTotal">__TOTAL_CANDS__</div></div>
    <div class="kpi"><div class="kpi-label">Reviewed</div><div class="kpi-val" id="kpiReviewed">0</div></div>
    <div class="kpi"><div class="kpi-label">Pending</div><div class="kpi-val" id="kpiPending">__TOTAL_CANDS__</div></div>
    <div class="kpi"><div class="kpi-label">KEEP</div><div class="kpi-val" id="kpiKeep">0</div></div>
    <div class="kpi"><div class="kpi-label">FLAG</div><div class="kpi-val" id="kpiFlag">0</div></div>
    <div class="kpi"><div class="kpi-label">REJECT</div><div class="kpi-val" id="kpiReject">0</div></div>
    <div class="kpi"><div class="kpi-label">Progress</div><div class="kpi-val" id="kpiPct">0.0%</div></div>
  </div>

  <div class="toolbar">
    <button type="button" class="btn" onclick="downloadSafeSaveJson()">Export Safe-Save JSON (All __TOTAL_CANDS__)</button>
    <button type="button" class="btn btn-light" onclick="downloadCombinedCsv()">Export Combined CSV</button>
    <label class="btn btn-light" style="cursor:pointer;">
      Import Safe-Save JSON <input type="file" id="dashImportInput" accept=".json" style="display:none;" onchange="handleImportFile(event)" />
    </label>
    <a class="btn btn-light" href="../human_review_supplemental_v2.csv">Working v2 CSV</a>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Category</th><th>Baseline KEEP</th><th>Needed (50)</th><th>Collected</th>
          <th>Reviewed</th><th>Pending</th><th>KEEP / FLAG / REJECT</th><th>Progress</th>
          <th>Visual Review (v2)</th><th>Contact Sheet</th>
        </tr>
      </thead>
      <tbody id="dashBody"></tbody>
    </table>
  </div>

  <div class="note-box">
    <strong>Offline Saving &amp; Synchronization Workflow:</strong>
    <ul>
      <li>Open any category page to mark <strong>KEEP</strong>, <strong>FLAG</strong>, <strong>REJECT</strong>, or restore <strong>pending</strong> (with keyboard shortcuts <code>K</code>/<code>F</code>/<code>R</code>/<code>P</code>/<code>←</code>/<code>→</code>). Changes persist across refreshes via <code>localStorage</code>.</li>
      <li>Because browser security prevents <code>file://</code> pages from silently overwriting disk CSVs directly, click <strong>Export Safe-Save JSON</strong> and run:<br/>
          <code>J:\Nutriscan\ai_model\food_vision_env\Scripts\python.exe J:\Nutriscan\ai_model\sync_stage2_11_supplemental_review.py --import-json &lt;downloaded_json&gt;</code></li>
      <li>Importing JSON back into the browser checks for conflicts against any non-pending decisions and warns before overwriting.</li>
    </ul>
  </div>
</div>

<div class="modal" id="conflictModal">
  <div class="conflict-box">
    <h2 style="margin-top:0; color:#991b1b;">Import Conflicts Detected</h2>
    <p id="conflictSummary" style="font-size:13px;"></p>
    <div class="conflict-list" id="conflictList"></div>
    <div style="display:flex; flex-wrap:wrap; gap:8px; justify-content:flex-end;">
      <button type="button" class="btn btn-light" onclick="resolveConflictModal('cancel')">Cancel Import</button>
      <button type="button" class="btn" style="background:#d97706;" onclick="resolveConflictModal('skip_conflicts')">Import Non-Conflicting Only</button>
      <button type="button" class="btn" style="background:#dc2626;" onclick="resolveConflictModal('overwrite')">Overwrite All Conflicts</button>
    </div>
  </div>
</div>

<script>
const STORAGE_KEY = 'nutriscan_stage2_11_supp_review_v2';
const CAT_CONFIG = __CAT_CFG_JSON__;
const ALL_ROWS_META = __ALL_META_JSON__;
// __STAGE2_11_SUPP_STATE_START__
const SAVED_DISK_STATE = __INITIAL_STATE_JSON__;
// __STAGE2_11_SUPP_STATE_END__

let pendingImportData = null;

function readStorageMap() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch (e) {
    return {};
  }
}

function writeStorageMap(obj) {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(obj)); } catch (e) {}
}

function getMergedDecision(fn) {
  const disk = (SAVED_DISK_STATE.decisions && SAVED_DISK_STATE.decisions[fn]) || { d: 'pending', r: '', s: 'pending' };
  const edits = readStorageMap();
  const ed = edits[fn];
  if (ed && typeof ed.ts === 'number' && ed.ts > (SAVED_DISK_STATE.generatedAtMs || 0)) {
    const dec = ed.d || 'pending';
    return { d: dec, r: ed.r || '', s: dec === 'pending' ? 'pending' : 'confirmed' };
  }
  const dec = disk.d || 'pending';
  return { d: dec, r: disk.r || '', s: dec === 'pending' ? 'pending' : 'confirmed' };
}

function renderDashboard() {
  const byCat = {};
  CAT_CONFIG.forEach(c => { byCat[c.food_label] = { col: 0, rev: 0, pend: 0, K: 0, F: 0, R: 0 }; });
  let tot = 0, rev = 0, K = 0, F = 0, R = 0;

  ALL_ROWS_META.forEach(row => {
    const c = byCat[row.food_label];
    const st = getMergedDecision(row.filename);
    c.col++; tot++;
    if (st.d === 'pending') c.pend++;
    else { c.rev++; rev++; c[st.d === 'KEEP' ? 'K' : st.d === 'FLAG' ? 'F' : 'R']++; }
    if (st.d === 'KEEP') K++;
    else if (st.d === 'FLAG') F++;
    else if (st.d === 'REJECT') R++;
  });

  const pend = tot - rev;
  const pct = tot ? ((100 * rev) / tot).toFixed(1) : '0.0';
  document.getElementById('kpiTotal').textContent = tot;
  document.getElementById('kpiReviewed').textContent = rev;
  document.getElementById('kpiPending').textContent = pend;
  document.getElementById('kpiKeep').textContent = K;
  document.getElementById('kpiFlag').textContent = F;
  document.getElementById('kpiReject').textContent = R;
  document.getElementById('kpiPct').textContent = pct + '%';

  document.getElementById('dashBody').innerHTML = CAT_CONFIG.map(cfg => {
    const c = byCat[cfg.food_label];
    const cpct = c.col ? ((100 * c.rev) / c.col).toFixed(1) : '0.0';
    return `<tr>
      <td><strong>${cfg.food_label}</strong></td>
      <td>${cfg.current_keep}</td>
      <td>${cfg.needed_for_50}</td>
      <td>${c.col}</td>
      <td>${c.rev}</td>
      <td>${c.pend}</td>
      <td>KEEP:${c.K} / FLAG:${c.F} / REJECT:${c.R}</td>
      <td><span class="mini-bar"><span class="mini-fill" style="width:${cpct}%"></span></span>${cpct}%</td>
      <td><a href="${cfg.food_label}_review_v2.html">Open Visual Review (${c.col})</a></td>
      <td><a href="../contact_sheets/${cfg.food_label}_candidates_sheet_v1.jpg" target="_blank">Contact Sheet</a></td>
    </tr>`;
  }).join('');
}

function buildSafeSaveJsonObject() {
  const decisions = {};
  ALL_ROWS_META.forEach(r => {
    const st = getMergedDecision(r.filename);
    decisions[r.filename] = {
      food_label: r.food_label,
      human_final_decision: st.d,
      human_reason: (st.r || '').trim(),
      reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed'
    };
  });
  return {
    schema_version: 'stage2_11_supp_v2',
    exported_at: new Date().toISOString(),
    source_page: '00_supplemental_dashboard_v2.html',
    total_records: ALL_ROWS_META.length,
    decisions
  };
}

function downloadSafeSaveJson() {
  const payload = buildSafeSaveJsonObject();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_11_supplemental_decisions_safe_save.json';
  a.click();
}

function csvEscape(v) {
  const s = String(v ?? '');
  if (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) {
    return '"' + s.replace(/"/g, '""') + '"';
  }
  return s;
}

function downloadCombinedCsv() {
  const cols = Object.keys(ALL_ROWS_META[0]);
  const lines = [cols.map(csvEscape).join(',')];
  ALL_ROWS_META.forEach(r => {
    const st = getMergedDecision(r.filename);
    const copy = { ...r, human_final_decision: st.d, human_reason: (st.r || '').trim(), reviewer_status: st.d === 'pending' ? 'pending' : 'confirmed' };
    lines.push(cols.map(k => csvEscape(copy[k])).join(','));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = 'human_review_supplemental_v2.csv';
  a.click();
}

function analyzeImportPayload(payload) {
  const rawDecs = (payload && typeof payload === 'object' && payload.decisions && typeof payload.decisions === 'object')
    ? payload.decisions : payload;
  if (!rawDecs || typeof rawDecs !== 'object') throw new Error('Invalid JSON structure.');
  const validSet = new Set(['pending', 'KEEP', 'FLAG', 'REJECT']);
  const validFns = new Set(ALL_ROWS_META.map(r => r.filename));
  const conflicts = [], updates = {};
  Object.entries(rawDecs).forEach(([fn, val]) => {
    if (!validFns.has(fn)) return;
    const rawD = (typeof val === 'string') ? val : (val.human_final_decision || val.decision || val.d || 'pending');
    const normD = String(rawD).trim().toLowerCase() === 'pending' ? 'pending' : String(rawD).trim().toUpperCase();
    if (!validSet.has(normD)) throw new Error('Invalid decision for ' + fn + ': ' + rawD);
    const normR = (typeof val === 'object' && val) ? String(val.human_reason || val.reason || val.r || '').trim() : '';
    const cur = getMergedDecision(fn);
    const isConflict = (cur.d !== 'pending' && normD !== cur.d);
    if (isConflict) conflicts.push({ filename: fn, existing: cur.d, incoming: normD, reason: normR });
    updates[fn] = { d: normD, r: normR, conflict: isConflict };
  });
  return { updates, conflicts };
}

function applyImportAnalysis(analysis, mode) {
  if (mode === 'cancel') return { applied: 0, skippedConflicts: analysis.conflicts.length };
  const edits = readStorageMap();
  const ts = Date.now();
  let applied = 0, skippedConflicts = 0;
  Object.entries(analysis.updates).forEach(([fn, item]) => {
    if (item.conflict && mode === 'skip_conflicts') { skippedConflicts++; return; }
    if (item.d !== 'pending' || item.r !== '' || mode === 'overwrite') {
      edits[fn] = { d: item.d, r: item.r, ts };
      applied++;
    }
  });
  writeStorageMap(edits);
  renderDashboard();
  return { applied, skippedConflicts };
}

function handleImportFile(ev) {
  const f = ev.target.files && ev.target.files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const parsed = JSON.parse(String(reader.result || '{}'));
      const analysis = analyzeImportPayload(parsed);
      if (analysis.conflicts.length > 0) {
        pendingImportData = analysis;
        document.getElementById('conflictSummary').textContent =
          `Found ${analysis.conflicts.length} conflict(s) against existing non-pending decisions.`;
        document.getElementById('conflictList').innerHTML = analysis.conflicts
          .map(c => `<div><strong>${c.filename}</strong>: existing=<code>${c.existing}</code> vs incoming=<code>${c.incoming}</code></div>`)
          .join('');
        document.getElementById('conflictModal').classList.add('open');
      } else {
        const res = applyImportAnalysis(analysis, 'skip_conflicts');
        alert(`Imported ${res.applied} record(s) with 0 conflicts.`);
      }
    } catch (err) {
      alert('Failed to import JSON: ' + err.message);
    }
  };
  reader.readAsText(f);
  ev.target.value = '';
}

function resolveConflictModal(mode) {
  document.getElementById('conflictModal').classList.remove('open');
  if (!pendingImportData) return;
  const res = applyImportAnalysis(pendingImportData, mode);
  pendingImportData = null;
  if (mode !== 'cancel') {
    alert(`Import finished: ${res.applied} applied, ${res.skippedConflicts} conflict(s) preserved.`);
  }
}

renderDashboard();
</script>
</body>
</html>
"""


def render_category_cards_html(cat: str, cat_rows: list[dict[str, str]]) -> str:
    if not cat_rows:
        return (
            '<div class="empty-state">'
            f'<h3>0 New Candidates Collected for <code>{html.escape(cat)}</code></h3>'
            '<p>Wikimedia Commons had no verified, non-duplicate open-license candidates beyond Stage 2 for this category. '
            'Review the existing Stage 2 <code>FLAG</code> items or switch to another category above.</p>'
            '</div>'
        )
    parts: list[str] = []
    for idx, r in enumerate(cat_rows, start=1):
        fn = r["filename"]
        img_rel = "../" + r["relative_path_from_supp"].replace("\\", "/")
        parts.append(
            f"""
        <article class="card state-pending" data-fn="{html.escape(fn)}" data-human="pending">
          <div class="img-box">
            <img src="{html.escape(img_rel)}" alt="{html.escape(fn)}" data-fn="{html.escape(fn)}" loading="lazy" />
            <button type="button" class="zoom-btn" data-fn="{html.escape(fn)}">Inspect Full Res</button>
          </div>
          <div class="card-body">
            <div class="head">
              <strong>#{idx:02d} {html.escape(fn)}</strong>
              <span class="cat">{html.escape(cat)}</span>
              <span class="pill pill-pending" data-pill="{html.escape(fn)}">PENDING</span>
            </div>
            <div class="meta"><strong>Original File:</strong> {html.escape(r['original_commons_filename'])}</div>
            <div class="meta"><strong>Dimensions / Blur:</strong> {html.escape(r['image_width'])}x{html.escape(r['image_height'])} | Blur={html.escape(r['blur_score'])} | <strong>Dup Check:</strong> {html.escape(r['duplicate_check_status'])}</div>
            <div class="meta"><strong>Creator:</strong> {html.escape(r['creator_or_attribution'])}</div>
            <div class="meta"><strong>License:</strong> {html.escape(r['license'])} (<a href="{html.escape(r['license_url'])}" target="_blank" rel="noopener noreferrer">License URL</a>)</div>
            <div class="meta"><strong>Source:</strong> <a href="{html.escape(r['original_source_url'])}" target="_blank" rel="noopener noreferrer">{html.escape(r['original_source_url'])}</a></div>
            <div class="reason"><strong>Suggested Review Reason:</strong> {html.escape(r['suggested_review_reason'])}</div>
            <div class="btns" role="group" aria-label="Decision controls for {html.escape(fn)}">
              <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="KEEP">KEEP</button>
              <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="FLAG">FLAG</button>
              <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="REJECT">REJECT</button>
              <button type="button" class="dec-btn active" data-fn="{html.escape(fn)}" data-val="pending">Pending</button>
            </div>
            <input type="text" class="r-in" data-fn="{html.escape(fn)}" placeholder="Human reason / note" value="" />
          </div>
        </article>"""
        )
    return "".join(parts)


def main() -> None:
    before_imm = collect_immutable_snapshot()
    v1_rows = [normalize_row(r) for r in read_csv_rows(V1_REVIEW_CSV)]
    assert len(v1_rows) == 211
    assert all(r["human_final_decision"] == "pending" for r in v1_rows)

    working_rows = v1_rows
    if V2_REVIEW_CSV.exists():
        existing_v2 = {r["filename"]: normalize_row(r) for r in read_csv_rows(V2_REVIEW_CSV)}
        if any(r["human_final_decision"] != "pending" for r in existing_v2.values()):
            create_backup(SUPP_DIR, tag="pre_v2_rebuild")
        working_rows = [
            existing_v2[r["filename"]]
            if (r["filename"] in existing_v2 and (existing_v2[r["filename"]]["human_final_decision"] != "pending" or existing_v2[r["filename"]]["human_reason"]))
            else r
            for r in v1_rows
        ]

    write_csv_rows(V2_REVIEW_CSV, V2_SUPP_COLS, working_rows)
    compute_and_write_progress(SUPP_DIR, working_rows)

    by_cat: dict[str, list[dict[str, str]]] = {c: [] for c in TARGET_CATS}
    for r in working_rows:
        by_cat[r["food_label"]].append(r)

    cfg_by_cat = {str(cfg["food_label"]): cfg for cfg in UNDERREP_TARGETS}
    all_meta_json = json.dumps(working_rows, ensure_ascii=False)
    state_block = make_embedded_state_js(working_rows)
    initial_json = state_block.split("const SAVED_DISK_STATE =", 1)[1].rsplit(";", 1)[0].strip()

    SUPP_VISUAL_DIR.mkdir(parents=True, exist_ok=True)

    for idx, cat in enumerate(TARGET_CATS):
        cfg = cfg_by_cat[cat]
        cat_rows = by_cat[cat]
        prev_href = f"{TARGET_CATS[idx - 1]}_review_v2.html" if idx > 0 else "#"
        next_href = f"{TARGET_CATS[idx + 1]}_review_v2.html" if idx + 1 < len(TARGET_CATS) else "#"
        cat_opts = "".join(
            f'<option value="{html.escape(c)}_review_v2.html"{" selected" if c == cat else ""}>{html.escape(c)} ({len(by_cat[c])})</option>'
            for c in TARGET_CATS
        )

        page = (
            CATEGORY_PAGE_TEMPLATE.replace("__CAT_LABEL__", html.escape(cat))
            .replace("__CAT_COUNT__", str(len(cat_rows)))
            .replace("__CUR_KEEP__", str(cfg["current_keep"]))
            .replace("__NEEDED__", str(cfg["needed_for_50"]))
            .replace("__PREV_DISABLED__", "disabled" if idx == 0 else "")
            .replace("__NEXT_DISABLED__", "disabled" if idx + 1 == len(TARGET_CATS) else "")
            .replace("__PREV_HREF__", html.escape(prev_href))
            .replace("__NEXT_HREF__", html.escape(next_href))
            .replace("__CAT_OPTIONS__", cat_opts)
            .replace("__SHEET_REL__", f"contact_sheets/{cat}_candidates_sheet_v1.jpg")
            .replace("__CARDS_HTML__", render_category_cards_html(cat, cat_rows))
            .replace("__CAT_JSON__", json.dumps(cat))
            .replace("__CAT_ROWS_JSON__", json.dumps(cat_rows, ensure_ascii=False))
            .replace("__ALL_META_JSON__", all_meta_json)
            .replace("__INITIAL_STATE_JSON__", initial_json)
        )
        (SUPP_VISUAL_DIR / f"{cat}_review_v2.html").write_text(page, encoding="utf-8")

    cat_cfg_min = [
        {"food_label": c["food_label"], "current_keep": c["current_keep"], "needed_for_50": c["needed_for_50"]}
        for c in UNDERREP_TARGETS
    ]
    dash_html = (
        DASHBOARD_TEMPLATE.replace("__TOTAL_CANDS__", str(len(working_rows)))
        .replace("__CAT_CFG_JSON__", json.dumps(cat_cfg_min, ensure_ascii=False))
        .replace("__ALL_META_JSON__", all_meta_json)
        .replace("__INITIAL_STATE_JSON__", initial_json)
    )
    (SUPP_VISUAL_DIR / "00_supplemental_dashboard_v2.html").write_text(dash_html, encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable baseline modified: {p}")

    print("Prepared Stage 2.11 Supplemental v2 dashboard & 7 category pages cleanly.")
    print("STAGE2_11_DASHBOARD_V2_OK")


if __name__ == "__main__":
    main()
