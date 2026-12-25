from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows

DATASET_DIR = Path(r"J:\Nutriscan\ai_model\dataset\image_recognition_v1")
S227_DIR = DATASET_DIR / "supplemental_stage2_27_v1"
GALLERY_DIR = S227_DIR / "visual_review"
OUT_GALLERY_HTML = GALLERY_DIR / "00_stage2_27_gallery_v1.html"
OUT_BATCH_INDEX_CSV = GALLERY_DIR / "stage2_27_gallery_batches_v1.csv"

S227_REVIEW_CSV = S227_DIR / "human_review_supplemental_stage2_27_v1.csv"
CLASS_225_CSV = DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv"

BATCH_SIZE = 60  # 40-100 images per batch


GALLERY_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.27 — Selectable Multi-Batch Human Review Gallery</title>
<style>
  :root { --bg:#f4f7f5; --card:#ffffff; --ink:#17211b; --muted:#526158; --border:#d5e0d8; --cols:6; }
  * { box-sizing: border-box; }
  body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: var(--ink); }
  header { background: linear-gradient(120deg, #0f5257, #166534); color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 30; box-shadow: 0 2px 8px rgba(0,0,0,0.14); }
  header h1 { margin: 0 0 4px 0; font-size: 19px; }
  .sub { font-size: 12.5px; opacity: 0.94; margin-bottom: 8px; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 7px; align-items: center; }
  .btn { background: #fff; color: #0f5257; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 10px; font-size: 12px; font-weight: 700; cursor: pointer; text-decoration: none; }
  .btn.primary { background: #14532d; color: #fff; border-color: #0f3f21; }
  .btn.keep { background: #16a34a; color: #fff; border-color: #15803d; }
  .btn.flag { background: #d97706; color: #fff; border-color: #b45309; }
  .btn.reject { background: #dc2626; color: #fff; border-color: #b91c1c; }
  .btn.pending { background: #475569; color: #fff; border-color: #334155; }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; }
  select, input[type="text"] { padding: 5px 8px; border-radius: 6px; border: 1px solid #cbd5e1; font-size: 12px; }
  .pill { background: rgba(255,255,255,0.16); padding: 5px 9px; border-radius: 6px; font-size: 12px; font-weight: 700; }
  .wrap { max-width: 1760px; margin: 14px auto 60px auto; padding: 0 14px; }
  .bulk-bar { background: #fff; border: 1px solid var(--border); border-radius: 9px; padding: 10px 12px; margin-bottom: 12px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; }
  .batch-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
  .btab { padding: 5px 10px; border-radius: 6px; border: 1px solid #cbd5e1; background: #fff; font-size: 12px; font-weight: 700; cursor: pointer; }
  .btab.active { background: #0f5257; color: #fff; border-color: #0f5257; }
  .grid { display: grid; grid-template-columns: repeat(var(--cols), minmax(0, 1fr)); gap: 10px; }
  @media (max-width: 1280px) { .grid { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
  @media (max-width: 960px) { .grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  @media (max-width: 600px) { .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  .card { background: #fff; border: 2px solid #d5e0d8; border-radius: 8px; overflow: hidden; display: flex; flex-direction: column; position: relative; transition: transform 0.1s ease; }
  .card.selected { box-shadow: 0 0 0 3px #0284c7; }
  .card.state-KEEP { border-color: #16a34a; }
  .card.state-FLAG { border-color: #d97706; }
  .card.state-REJECT { border-color: #dc2626; }
  .thumb-wrap { position: relative; height: 158px; background: #e8ece9; display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .thumb-wrap img { max-width: 100%; max-height: 100%; object-fit: cover; width: 100%; height: 100%; }
  .sel-chk { position: absolute; top: 6px; left: 6px; width: 18px; height: 18px; cursor: pointer; z-index: 5; accent-color: #0284c7; }
  .state-badge { position: absolute; top: 6px; right: 6px; padding: 2px 6px; border-radius: 999px; font-size: 10px; font-weight: 800; background: #e2e8f0; color: #334155; }
  .state-KEEP .state-badge { background: #dcfce7; color: #166534; }
  .state-FLAG .state-badge { background: #fef3c7; color: #92400e; }
  .state-REJECT .state-badge { background: #fee2e2; color: #991b1b; }
  .cbody { padding: 7px 8px; font-size: 11px; line-height: 1.35; display: flex; flex-direction: column; gap: 4px; }
  .cfn { font-weight: 800; color: #0f5257; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cmeta { color: #475569; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .qbtns { display: grid; grid-template-columns: repeat(4, 1fr); gap: 3px; }
  .qb { padding: 4px 0; border: 1px solid #cbd5e1; border-radius: 4px; background: #f8fafc; font-size: 10px; font-weight: 800; cursor: pointer; }
  .qb.active[data-v="KEEP"] { background: #16a34a; color: #fff; border-color: #16a34a; }
  .qb.active[data-v="FLAG"] { background: #d97706; color: #fff; border-color: #d97706; }
  .qb.active[data-v="REJECT"] { background: #dc2626; color: #fff; border-color: #dc2626; }
  .qb.active[data-v="pending"] { background: #475569; color: #fff; border-color: #475569; }
  .modal-backdrop { position: fixed; inset: 0; background: rgba(0,0,0,0.72); display: none; align-items: center; justify-content: center; z-index: 100; padding: 16px; }
  .modal-backdrop.open { display: flex; }
  .modal { background: #fff; border-radius: 10px; max-width: 960px; width: 100%; max-height: 92vh; overflow-y: auto; padding: 16px 18px; }
  .modal-img { max-width: 100%; max-height: 58vh; display: block; margin: 0 auto 10px auto; border-radius: 6px; background: #eee; }
</style>
</head>
<body>
<header>
  <h1>NutriScan Stage 2.27 — Selectable Grid Gallery (__TOTAL__ New Pending Candidates | 60/Batch)</h1>
  <div class="sub">All new Stage 2.27 candidates remain PENDING until your manual review. Bulk changes require explicit confirmation.</div>
  <div class="toolbar">
    <label>Class:
      <select id="catFilter" onchange="onFilterChange()">
        <option value="__ALL__">All Classes (__TOTAL__)</option>
      </select>
    </label>
    <label>Status:
      <select id="statusFilter" onchange="onFilterChange()">
        <option value="__ALL__">All Statuses</option>
        <option value="pending">PENDING only</option>
        <option value="KEEP">KEEP only</option>
        <option value="FLAG">FLAG only</option>
        <option value="REJECT">REJECT only</option>
      </select>
    </label>
    <label>Columns:
      <select id="colSelect" onchange="setCols(this.value)">
        <option value="5">5 cols</option>
        <option value="6" selected>6 cols</option>
        <option value="7">7 cols</option>
        <option value="8">8 cols</option>
      </select>
    </label>
    <span class="pill" id="globalStat">Loading...</span>
    <button type="button" class="btn" onclick="exportSafeJson()">Export Safe-Save JSON</button>
    <button type="button" class="btn" onclick="exportCsv()">Export Filtered CSV</button>
    <input type="file" id="importFile" accept=".json,application/json" style="display:none" onchange="importSafeJson(event)" />
    <button type="button" class="btn" onclick="document.getElementById('importFile').click()">Import Safe-Save JSON</button>
  </div>
</header>

<div class="wrap">
  <div class="bulk-bar">
    <div style="display:flex;flex-wrap:wrap;gap:7px;align-items:center;">
      <button type="button" class="btn" onclick="selectAllBatch()">Select All in Batch</button>
      <button type="button" class="btn" onclick="deselectAll()">Deselect All</button>
      <span id="selStat" style="font-size:12.5px;font-weight:700;color:#0369a1;">Selected: 0</span>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
      <input type="text" id="bulkReasonInput" placeholder="Optional reason for selected batch" style="width:210px;" />
      <button type="button" class="btn keep" id="bulkKeepBtn" onclick="openBulkConfirm('KEEP')" disabled>Bulk KEEP</button>
      <button type="button" class="btn flag" id="bulkFlagBtn" onclick="openBulkConfirm('FLAG')" disabled>Bulk FLAG</button>
      <button type="button" class="btn reject" id="bulkRejectBtn" onclick="openBulkConfirm('REJECT')" disabled>Bulk REJECT</button>
      <button type="button" class="btn pending" id="bulkPendBtn" onclick="openBulkConfirm('pending')" disabled>Bulk PENDING</button>
    </div>
  </div>

  <div class="batch-tabs" id="batchTabs"></div>
  <div class="grid" id="grid"></div>
</div>

<!-- Full-size preview modal -->
<div class="modal-backdrop" id="previewModal">
  <div class="modal">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <strong id="pmTitle">Preview</strong>
      <div style="display:flex;gap:6px;">
        <button type="button" class="btn" onclick="stepPreview(-1)">&larr; Prev</button>
        <button type="button" class="btn" onclick="stepPreview(1)">Next &rarr;</button>
        <button type="button" class="btn" onclick="closePreview()">Close</button>
      </div>
    </div>
    <img class="modal-img" id="pmImg" src="" alt="" />
    <div id="pmMeta" style="font-size:12.5px;line-height:1.5;margin-bottom:10px;"></div>
    <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
      <button type="button" class="btn keep" onclick="setPreviewDec('KEEP')">KEEP</button>
      <button type="button" class="btn flag" onclick="setPreviewDec('FLAG')">FLAG</button>
      <button type="button" class="btn reject" onclick="setPreviewDec('REJECT')">REJECT</button>
      <button type="button" class="btn pending" onclick="setPreviewDec('pending')">pending</button>
      <input type="text" id="pmReason" placeholder="Human reason / note" style="flex:1;min-width:200px;" oninput="setPreviewReason(this.value)" />
    </div>
  </div>
</div>

<!-- Explicit bulk confirmation modal -->
<div class="modal-backdrop" id="bulkConfirmModal">
  <div class="modal" style="max-width:520px;">
    <h3 style="margin-top:0;color:#0f5257;">Confirm Bulk Human Decision</h3>
    <p id="bcMessage" style="font-size:13.5px;line-height:1.5;"></p>
    <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px;">
      <button type="button" class="btn" onclick="closeBulkConfirm()">Cancel</button>
      <button type="button" class="btn primary" id="bcApplyBtn" onclick="executeConfirmedBulk()">Confirm &amp; Apply</button>
    </div>
  </div>
</div>

<script>
const STORAGE_KEY = 'nutriscan_stage2_27_supp_v1';
const BATCH_SIZE = __BATCH_SIZE__;
const ITEMS = __ITEMS_JSON__;

let CURRENT_FILTERED = ITEMS.slice();
let CURRENT_BATCH = 0;
const SELECTED = new Set();
let PREVIEW_IDX = -1;
let PENDING_BULK_DEC = null;

function loadStore() { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') || {}; } catch { return {}; } }
function saveStore(obj) { localStorage.setItem(STORAGE_KEY, JSON.stringify(obj)); }
function getDec(fn) { const s = loadStore(); return (s[fn] && s[fn].d) ? s[fn].d : 'pending'; }
function getReason(fn) { const s = loadStore(); return (s[fn] && s[fn].r) ? s[fn].r : ''; }

function setDecision(fn, dec, reason) {
  const s = loadStore();
  const prev = s[fn] || { d: 'pending', r: '' };
  s[fn] = { d: dec, r: (reason !== undefined ? reason : (prev.r || '')), ts: Date.now() };
  saveStore(s);
}

function setCols(n) {
  document.documentElement.style.setProperty('--cols', String(n));
}

function initClassDropdown() {
  const sel = document.getElementById('catFilter');
  const counts = {};
  ITEMS.forEach(it => { counts[it.food_label] = (counts[it.food_label] || 0) + 1; });
  Object.keys(counts).sort().forEach(cat => {
    const opt = document.createElement('option');
    opt.value = cat;
    opt.textContent = `${cat} (${counts[cat]})`;
    sel.appendChild(opt);
  });
}

function onFilterChange() {
  const cat = document.getElementById('catFilter').value;
  const st = document.getElementById('statusFilter').value;
  const store = loadStore();
  CURRENT_FILTERED = ITEMS.filter(it => {
    if (cat !== '__ALL__' && it.food_label !== cat) return false;
    const dec = (store[it.filename] && store[it.filename].d) ? store[it.filename].d : 'pending';
    if (st !== '__ALL__' && dec !== st) return false;
    return true;
  });
  CURRENT_BATCH = 0;
  SELECTED.clear();
  renderAll();
}

function renderStatsAndBulkBar() {
  const store = loadStore();
  let K = 0, F = 0, R = 0, P = 0;
  ITEMS.forEach(it => {
    const d = (store[it.filename] && store[it.filename].d) ? store[it.filename].d : 'pending';
    if (d === 'KEEP') K++; else if (d === 'FLAG') F++; else if (d === 'REJECT') R++; else P++;
  });
  document.getElementById('globalStat').textContent = `Total: ${ITEMS.length} | KEEP:${K} FLAG:${F} REJECT:${R} PENDING:${P}`;
  document.getElementById('selStat').textContent = `Selected: ${SELECTED.size}`;
  const dis = SELECTED.size === 0;
  ['bulkKeepBtn','bulkFlagBtn','bulkRejectBtn','bulkPendBtn'].forEach(id => {
    document.getElementById(id).disabled = dis;
  });
}

function renderBatchTabs() {
  const totalBatches = Math.max(1, Math.ceil(CURRENT_FILTERED.length / BATCH_SIZE));
  if (CURRENT_BATCH >= totalBatches) CURRENT_BATCH = totalBatches - 1;
  const tabs = document.getElementById('batchTabs');
  tabs.innerHTML = '';
  for (let b = 0; b < totalBatches; b++) {
    const start = b * BATCH_SIZE + 1;
    const end = Math.min(CURRENT_FILTERED.length, (b + 1) * BATCH_SIZE);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btab' + (b === CURRENT_BATCH ? ' active' : '');
    btn.textContent = CURRENT_FILTERED.length ? `Batch ${b + 1} (${start}-${end})` : 'Empty (0)';
    btn.onclick = () => { CURRENT_BATCH = b; SELECTED.clear(); renderAll(); };
    tabs.appendChild(btn);
  }
}

function currentBatchSlice() {
  const start = CURRENT_BATCH * BATCH_SIZE;
  return CURRENT_FILTERED.slice(start, start + BATCH_SIZE);
}

function renderGrid() {
  const grid = document.getElementById('grid');
  grid.innerHTML = '';
  const slice = currentBatchSlice();
  const store = loadStore();
  if (!slice.length) {
    grid.innerHTML = '<div style="grid-column:1/-1;background:#fff;padding:18px;border-radius:8px;border:1px solid #d5e0d8;">No images match the current filter.</div>';
    return;
  }
  slice.forEach((it, idx) => {
    const dec = (store[it.filename] && store[it.filename].d) ? store[it.filename].d : 'pending';
    const isSel = SELECTED.has(it.filename);
    const card = document.createElement('article');
    card.className = `card state-${dec}${isSel ? ' selected' : ''}`;
    const imgRel = '../' + it.relative_path_from_s227;

    const tw = document.createElement('div');
    tw.className = 'thumb-wrap';
    tw.onclick = (e) => {
      if (e.target.tagName === 'INPUT') return;
      openPreview(CURRENT_BATCH * BATCH_SIZE + idx);
    };

    const chk = document.createElement('input');
    chk.type = 'checkbox';
    chk.className = 'sel-chk';
    chk.checked = isSel;
    chk.onchange = () => {
      if (chk.checked) SELECTED.add(it.filename); else SELECTED.delete(it.filename);
      card.classList.toggle('selected', chk.checked);
      renderStatsAndBulkBar();
    };

    const badge = document.createElement('span');
    badge.className = 'state-badge';
    badge.textContent = dec.toUpperCase();

    const img = document.createElement('img');
    img.src = imgRel;
    img.loading = 'lazy';
    img.alt = it.filename;

    tw.appendChild(chk);
    tw.appendChild(badge);
    tw.appendChild(img);

    const body = document.createElement('div');
    body.className = 'cbody';
    body.innerHTML = `<div class="cfn" title="${it.filename}">${it.filename}</div>`
      + `<div class="cmeta">${it.food_label} | ${it.image_dimensions} | ${it.license}</div>`
      + `<div class="cmeta" title="${it.creator_or_attribution}">${it.source_dataset}</div>`;

    const qbtns = document.createElement('div');
    qbtns.className = 'qbtns';
    ['KEEP','FLAG','REJECT','pending'].forEach(val => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'qb' + (dec === val ? ' active' : '');
      b.dataset.v = val;
      b.textContent = val === 'pending' ? 'PEND' : val;
      b.onclick = () => {
        setDecision(it.filename, val);
        renderAll();
      };
      qbtns.appendChild(b);
    });
    body.appendChild(qbtns);
    card.appendChild(tw);
    card.appendChild(body);
    grid.appendChild(card);
  });
}

function renderAll() {
  renderStatsAndBulkBar();
  renderBatchTabs();
  renderGrid();
}

function selectAllBatch() {
  currentBatchSlice().forEach(it => SELECTED.add(it.filename));
  renderAll();
}

function deselectAll() {
  SELECTED.clear();
  renderAll();
}

function openBulkConfirm(dec) {
  if (SELECTED.size === 0) return;
  PENDING_BULK_DEC = dec;
  const reason = document.getElementById('bulkReasonInput').value || '';
  document.getElementById('bcMessage').innerHTML = `You are about to set <strong>${SELECTED.size}</strong> selected candidate images to <strong>${dec.toUpperCase()}</strong>` + (reason ? ` with reason: <code>${reason}</code>.` : `.`) + `<br/><br/>Click <strong>Confirm &amp; Apply</strong> to save this bulk decision.`;
  document.getElementById('bulkConfirmModal').classList.add('open');
}

function closeBulkConfirm() {
  PENDING_BULK_DEC = null;
  document.getElementById('bulkConfirmModal').classList.remove('open');
}

function executeConfirmedBulk() {
  if (!PENDING_BULK_DEC || SELECTED.size === 0) return;
  const dec = PENDING_BULK_DEC;
  const reason = document.getElementById('bulkReasonInput').value || '';
  SELECTED.forEach(fn => setDecision(fn, dec, reason));
  SELECTED.clear();
  closeBulkConfirm();
  renderAll();
}

function openPreview(filteredIdx) {
  if (filteredIdx < 0 || filteredIdx >= CURRENT_FILTERED.length) return;
  PREVIEW_IDX = filteredIdx;
  const it = CURRENT_FILTERED[PREVIEW_IDX];
  document.getElementById('pmTitle').textContent = `${it.filename} (${it.food_label}) — ${getDec(it.filename).toUpperCase()}`;
  document.getElementById('pmImg').src = '../' + it.relative_path_from_s227;
  document.getElementById('pmMeta').innerHTML =
    `<strong>Source:</strong> ${it.source_dataset} | <strong>Dims:</strong> ${it.image_dimensions} | <strong>Blur:</strong> ${it.blur_score}<br/>`
    + `<strong>Creator:</strong> ${it.creator_or_attribution} | <strong>License:</strong> ${it.license} (<a href="${it.license_url}" target="_blank">License URL</a>)<br/>`
    + `<strong>Attribution:</strong> ${it.attribution_requirement}<br/>`
    + `<strong>Source URL:</strong> <a href="${it.original_source_url}" target="_blank">${it.original_source_url}</a><br/>`
    + `<strong>SHA-256:</strong> <code>${it.sha256}</code>`;
  document.getElementById('pmReason').value = getReason(it.filename);
  document.getElementById('previewModal').classList.add('open');
}

function closePreview() {
  PREVIEW_IDX = -1;
  document.getElementById('previewModal').classList.remove('open');
}

function stepPreview(delta) {
  if (PREVIEW_IDX < 0) return;
  const nxt = PREVIEW_IDX + delta;
  if (nxt >= 0 && nxt < CURRENT_FILTERED.length) openPreview(nxt);
}

function setPreviewDec(dec) {
  if (PREVIEW_IDX < 0) return;
  const it = CURRENT_FILTERED[PREVIEW_IDX];
  const r = document.getElementById('pmReason').value || '';
  setDecision(it.filename, dec, r);
  openPreview(PREVIEW_IDX);
  renderAll();
}

function setPreviewReason(val) {
  if (PREVIEW_IDX < 0) return;
  const it = CURRENT_FILTERED[PREVIEW_IDX];
  setDecision(it.filename, getDec(it.filename), val);
}

function exportSafeJson() {
  const s = loadStore();
  const decisions = {};
  ITEMS.forEach(it => {
    const st = s[it.filename] || { d: 'pending', r: '' };
    decisions[it.filename] = {
      food_label: it.food_label,
      human_final_decision: st.d || 'pending',
      human_reason: st.r || '',
      reviewer_status: (st.d && st.d !== 'pending') ? 'confirmed' : 'pending'
    };
  });
  const payload = { schema_version: 'stage2_27_supp_v1', exported_at: new Date().toISOString(), decisions };
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }));
  a.download = 'stage2_27_supplemental_safe_save.json';
  a.click();
}

function importSafeJson(event) {
  const f = event && event.target && event.target.files ? event.target.files[0] : null;
  if (!f) return;
  const rd = new FileReader();
  rd.onload = () => {
    try {
      const payload = JSON.parse(String(rd.result || ''));
      if (payload.schema_version !== 'stage2_27_supp_v1' || !payload.decisions) {
        throw new Error('Invalid schema_version for Stage 2.27');
      }
      const s = loadStore();
      let applied = 0;
      Object.entries(payload.decisions).forEach(([fn, rec]) => {
        if (!s[fn] || s[fn].d === 'pending') {
          if (rec && rec.human_final_decision) {
            s[fn] = { d: rec.human_final_decision, r: rec.human_reason || '', ts: Date.now() };
            applied++;
          }
        }
      });
      saveStore(s);
      renderAll();
      alert(`Imported safely without overwriting existing decisions: ${applied} updated.`);
    } catch (err) {
      alert('Import failed: ' + err.message);
    }
  };
  rd.readAsText(f, 'utf-8');
}

function esc(v) { const s = String(v ?? ''); return (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) ? '"' + s.replace(/"/g, '""') + '"' : s; }
function exportCsv() {
  const s = loadStore();
  const cols = ['food_label','filename','original_source_url','creator_or_attribution','license','commercial_use_permission','attribution_requirement','collected_at','sha256','image_dimensions','human_final_decision','human_reason','reviewer_status'];
  const lines = [cols.map(esc).join(',')];
  CURRENT_FILTERED.forEach(r => {
    const st = s[r.filename] || { d: 'pending', r: '' };
    const row = { ...r, human_final_decision: st.d, human_reason: st.r || '', reviewer_status: st.d==='pending'?'pending':'confirmed' };
    lines.push(cols.map(k => esc(row[k])).join(','));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = 'stage2_27_filtered_review.csv';
  a.click();
}

if (typeof document !== 'undefined') {
  initClassDropdown();
  renderAll();
}
</script>
</body>
</html>"""


def main() -> None:
    GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    rows = read_csv_rows(S227_REVIEW_CSV) if S227_REVIEW_CSV.exists() else []
    out_html = (
        GALLERY_TEMPLATE
        .replace("__TOTAL__", str(len(rows)))
        .replace("__BATCH_SIZE__", str(BATCH_SIZE))
        .replace("__ITEMS_JSON__", json.dumps(rows))
    )
    OUT_GALLERY_HTML.write_text(out_html, encoding="utf-8")

    # Write batch index CSV (60 items/batch)
    total_batches = max(1, math.ceil(len(rows) / BATCH_SIZE)) if rows else 0
    batch_rows = []
    for b in range(total_batches):
        chunk = rows[b * BATCH_SIZE : (b + 1) * BATCH_SIZE]
        cats = dict(Counter(r["food_label"] for r in chunk))
        batch_rows.append({
            "batch_number": str(b + 1),
            "item_count": str(len(chunk)),
            "start_index": str(b * BATCH_SIZE + 1),
            "end_index": str(b * BATCH_SIZE + len(chunk)),
            "categories_summary": json.dumps(cats),
        })
    if batch_rows:
        import csv
        with OUT_BATCH_INDEX_CSV.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(batch_rows[0].keys()))
            w.writeheader()
            w.writerows(batch_rows)
    print(f"STAGE2_27_GALLERY_OK items={len(rows)} batches={total_batches} -> {OUT_GALLERY_HTML}")


if __name__ == "__main__":
    main()
