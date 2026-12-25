from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from pathlib import Path

from audit_stage2_13_readiness import OUT_COMBINED_MANIFEST
from audit_stage2_14_15_quality_attribution import OUT_QUALITY_REVIEW_CSV, OUT_UNKNOWN_CSV
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, write_csv_rows


META_QUAL_DIR = DATASET_DIR / "metadata_and_quality_v1"
OUT_RESOLVED_CREATORS_CSV = META_QUAL_DIR / "proposed_creator_resolution_v1.csv"
OUT_CREATOR_GROUPING_CSV = META_QUAL_DIR / "combined_creator_grouping_leakage_analysis_v1.csv"
OUT_QUAL42_CSV = META_QUAL_DIR / "quality_review_42_manifest_v1.csv"
OUT_QUAL42_HTML = META_QUAL_DIR / "quality_review_42_enhanced_v1.html"
OUT_STAGE2_18_TXT = META_QUAL_DIR / "stage2_18_creator_and_quality_report_v1.txt"


QUAL42_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.18 Quality Review (42 Soft-Flagged KEEP Images)</title>
<style>
  body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f7f5; color: #1b2420; }
  header { background: #1e40af; color: #fff; padding: 14px 20px; position: sticky; top: 0; z-index: 20; }
  header h1 { margin: 0 0 6px 0; font-size: 19px; }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 13px; }
  .btn, .nav-btn { background: #fff; color: #1e3a8a; border: none; border-radius: 6px; padding: 7px 11px; font-weight: 700; cursor: pointer; text-decoration: none; font-size: 12.5px; }
  .wrap { max-width: 1520px; margin: 18px auto; padding: 0 16px 40px 16px; }
  .notice { background: #eff6ff; border: 1px solid #93c5fd; border-radius: 8px; padding: 11px 14px; margin-bottom: 14px; font-size: 13px; }
  .filter-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; background: #fff; padding: 10px 14px; border: 1px solid #d5e0d8; border-radius: 8px; }
  .filter-btn { border: 1px solid #cbd5e1; background: #f8fafc; border-radius: 6px; padding: 6px 11px; cursor: pointer; font-weight: 600; font-size: 12.5px; }
  .filter-btn.active { background: #1e40af; color: #fff; border-color: #1e40af; }
  .search-input { margin-left: auto; padding: 7px 10px; border: 1px solid #cbd5e1; border-radius: 6px; min-width: 220px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 16px; }
  .card { background: #fff; border: 2px solid #cbd5e1; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }
  .card.state-KEEP { border-color: #16a34a; }
  .card.state-FLAG { border-color: #d97706; }
  .card.state-REJECT { border-color: #dc2626; }
  .img-box { height: 300px; background: #e2e8f0; display: flex; align-items: center; justify-content: center; }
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
  <h1>Stage 2.18 Visual Quality Review (42 Soft-Flagged KEEP Images: 40 Blur &lt; 100 + 2 Min Dim &lt; 224 px)</h1>
  <div class="bar">
    <a class="nav-btn" href="../human_review_hub_v1/00_master_review_workspace_v1.html">← Master Review Hub</a>
    <a class="nav-btn" href="../quality_attribution_audit_v1/visual_quality_review_sheet_v1.jpg" target="_blank">Contact Sheet</a>
    <button type="button" class="btn" onclick="exportCsv()">Export Quality Review CSV</button>
    <button type="button" class="btn" onclick="exportSafeJson()">Export Safe-Save JSON</button>
    <span id="statPill">Reviewed: 0 / 42 | Pending: 42</span>
  </div>
</header>
<div class="wrap">
  <div class="notice">
    <strong>Preservation Rule:</strong> None of these 42 images are automatically removed or rejected. Confirm visually whether sharpness/resolution is adequate for training (<code>KEEP</code>), needs caution (<code>FLAG</code>), or should be dropped (<code>REJECT</code>). Stored in <code>nutriscan_stage2_18_quality_v1</code>.
  </div>
  <div class="filter-bar">
    <button type="button" class="filter-btn active" onclick="setFilter('ALL', this)">All (42)</button>
    <button type="button" class="filter-btn" onclick="setFilter('pending', this)">Pending</button>
    <button type="button" class="filter-btn" onclick="setFilter('KEEP', this)">KEEP</button>
    <button type="button" class="filter-btn" onclick="setFilter('FLAG', this)">FLAG</button>
    <button type="button" class="filter-btn" onclick="setFilter('REJECT', this)">REJECT</button>
    <input type="search" class="search-input" id="searchInput" placeholder="Search filename, category, or flag..." oninput="applyFilters()" />
  </div>
  <div class="grid" id="cardsGrid">__CARDS__</div>
</div>
<script>
const STORAGE_KEY = 'nutriscan_stage2_18_quality_v1';
const ROWS = __ROWS_JSON__;
let activeFilter = 'ALL';

function loadS() { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch (e) { return {}; } }
function saveS(s) { try { localStorage.setItem(STORAGE_KEY, JSON.stringify(s)); } catch (e) {} }
function setDec(fn, d) { const s = loadS(); const cur = s[fn] || { d: 'pending', r: '' }; s[fn] = { d, r: cur.r || '', ts: Date.now() }; saveS(s); render(); }
function setNote(fn, r) { const s = loadS(); const cur = s[fn] || { d: 'pending', r: '' }; s[fn] = { d: cur.d || 'pending', r: String(r || ''), ts: Date.now() }; saveS(s); }
function render() {
  const s = loadS(); let rev = 0, K = 0, F = 0, R = 0;
  ROWS.forEach(row => {
    const st = s[row.filename] || { d: 'pending', r: '' };
    if (st.d !== 'pending') { rev++; if (st.d === 'KEEP') K++; else if (st.d === 'FLAG') F++; else R++; }
    let card = null;
    document.querySelectorAll('article.card').forEach(c => { if (c.dataset.fn === row.filename) card = c; });
    if (card) {
      card.className = 'card state-' + st.d;
      card.dataset.human = st.d;
      const p = card.querySelector('.pill');
      if (p) { p.className = 'pill pill-' + st.d; p.textContent = st.d.toUpperCase(); }
      card.querySelectorAll('.dec-btn').forEach(b => b.classList.toggle('active', b.dataset.val === st.d));
      const inp = card.querySelector('.r-in');
      if (inp && inp.value !== st.r) inp.value = st.r;
    }
  });
  document.getElementById('statPill').textContent = `Reviewed: ${rev} / ${ROWS.length} | Pending: ${ROWS.length - rev} | KEEP:${K} FLAG:${F} REJECT:${R}`;
  applyFilters();
}
function setFilter(m, btn) { activeFilter = m; document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active')); if (btn) btn.classList.add('active'); applyFilters(); }
function applyFilters() {
  const qEl = document.getElementById('searchInput'); const q = qEl ? qEl.value.trim().toLowerCase() : '';
  document.querySelectorAll('article.card').forEach(c => {
    const d = c.dataset.human || 'pending';
    let ok = true;
    if (activeFilter === 'pending') ok = (d === 'pending');
    else if (['KEEP','FLAG','REJECT'].includes(activeFilter)) ok = (d === activeFilter);
    if (ok && q) ok = c.textContent.toLowerCase().includes(q);
    c.style.display = ok ? 'flex' : 'none';
  });
}
function esc(v) { const s = String(v ?? ''); return (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) ? '"' + s.replace(/"/g, '""') + '"' : s; }
function exportCsv() {
  const s = loadS(); const cols = Object.keys(ROWS[0] || {}); const lines = [cols.map(esc).join(',')];
  ROWS.forEach(r => { const st = s[r.filename] || { d: 'pending', r: '' }; lines.push(cols.map(k => esc(k==='quality_review_decision'?st.d:(k==='quality_review_note'?st.r:r[k]))).join(',')); });
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' })); a.download = 'quality_review_42_decisions.csv'; a.click();
}
function exportSafeJson() {
  const s = loadS(); const decisions = {};
  ROWS.forEach(r => { const st = s[r.filename] || { d: 'pending', r: '' }; decisions[r.filename] = { food_label: r.food_label, quality_review_decision: st.d, quality_review_note: st.r || '' }; });
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify({ schema_version: 'stage2_18_quality_v1', exported_at: new Date().toISOString(), decisions }, null, 2)], { type: 'application/json' })); a.download = 'stage2_18_quality_review_safe_save.json'; a.click();
}
document.getElementById('cardsGrid').addEventListener('click', (e) => { const btn = e.target.closest ? e.target.closest('.dec-btn') : null; if (btn && btn.dataset.fn && btn.dataset.val) setDec(btn.dataset.fn, btn.dataset.val); });
document.getElementById('cardsGrid').addEventListener('input', (e) => { const inp = e.target && e.target.classList && e.target.classList.contains('r-in') ? e.target : null; if (inp && inp.dataset.fn) setNote(inp.dataset.fn, inp.value); });
render();
</script></body></html>
"""


def main() -> None:
    before_imm = collect_immutable_snapshot()
    combined = read_csv_rows(OUT_COMBINED_MANIFEST)
    unk_rows = read_csv_rows(OUT_UNKNOWN_CSV)
    qual_rows = read_csv_rows(OUT_QUALITY_REVIEW_CSV)

    META_QUAL_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Proposed creator resolution overlay for all 420 combined KEEP records (never alters finalized_v1/)
    recovered_map = {u["filename"]: u["commons_uploader_user"] for u in unk_rows}
    resolved_rows: list[dict[str, str]] = []
    by_resolved_creator: dict[str, list[dict[str, str]]] = defaultdict(list)

    for r in combined:
        fn = r["filename"]
        orig_cr = r["creator_or_attribution"].strip()
        rec_cr = recovered_map.get(fn, "")
        resolved = rec_cr if (orig_cr.lower() == "unknown" and rec_cr) else orig_cr
        # Normalize grouping key cleanly
        group_key = f"creator:{resolved.lower()}" if resolved and resolved.lower() != "unknown" else f"file:{r['record_id']}"
        item = {
            "record_id": r["record_id"],
            "source_pool": r["source_pool"],
            "food_label": r["food_label"],
            "filename": fn,
            "original_recorded_creator": orig_cr,
            "recovered_wikimedia_uploader": rec_cr,
            "proposed_resolved_creator": resolved,
            "proposed_split_group_key": group_key,
            "manifest_duplicate_group": r["manifest_duplicate_group"],
            "license": r["license"],
            "original_source_url": r["original_source_url"],
            "resolution_note": "Recovered from Wikimedia API user field" if rec_cr else "Original creator intact",
        }
        resolved_rows.append(item)
        by_resolved_creator[resolved].append(item)

    write_csv_rows(OUT_RESOLVED_CREATORS_CSV, list(resolved_rows[0].keys()), resolved_rows)

    # 2. Creator grouping & leakage audit with recovered creators applied
    grouping_rows: list[dict[str, str]] = []
    for cr, items in sorted(by_resolved_creator.items(), key=lambda x: (-len(x[1]), x[0].lower())):
        cats = sorted({x["food_label"] for x in items})
        if len(items) > 1:
            grouping_rows.append(
                {
                    "proposed_resolved_creator": cr,
                    "total_keep_images": str(len(items)),
                    "categories_count": str(len(cats)),
                    "categories": "; ".join(cats),
                    "pools": "; ".join(sorted({x["source_pool"] for x in items})),
                    "leakage_prevention_rule": "MUST assign all images from this creator to the SAME split (train/val/test)",
                    "sample_records": "; ".join(x["record_id"] for x in items[:10]),
                }
            )
    write_csv_rows(OUT_CREATOR_GROUPING_CSV, list(grouping_rows[0].keys()), grouping_rows)

    # 3. Interactive 42-item quality review manifest & HTML
    qual_enhanced = []
    cards_parts = []
    for idx, q in enumerate(qual_rows, start=1):
        fn = q["filename"]
        res_cr = recovered_map.get(fn, q["creator_or_attribution"])
        row = {**q, "proposed_resolved_creator": res_cr}
        qual_enhanced.append(row)
        img_rel = Path(q["image_path"]).relative_to(DATASET_DIR).as_posix()
        cards_parts.append(
            f"""<article class="card state-pending" data-fn="{html.escape(fn)}" data-human="pending">
              <div class="img-box"><a href="../{html.escape(img_rel)}" target="_blank"><img src="../{html.escape(img_rel)}" loading="lazy" /></a></div>
              <div class="body">
                <div class="head"><strong>#{idx:02d} [{html.escape(q['food_label'])}] {html.escape(fn)}</strong><span class="pill">PENDING</span></div>
                <div><strong>Pool:</strong> {html.escape(q['source_pool'])} | <strong>Dims:</strong> {html.escape(q['image_width'])}x{html.escape(q['image_height'])} | <strong>Blur:</strong> {html.escape(q['blur_score'])}</div>
                <div><strong>Flags:</strong> <span style="color:#b45309;font-weight:700;">{html.escape(q['quality_flags'])}</span></div>
                <div><strong>Creator / License:</strong> {html.escape(res_cr)} | {html.escape(q['license'])}</div>
                <div><strong>Source:</strong> <a href="{html.escape(q['original_source_url'])}" target="_blank">{html.escape(q['original_source_url'])}</a></div>
                <div class="btns">
                  <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="KEEP">KEEP</button>
                  <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="FLAG">FLAG</button>
                  <button type="button" class="dec-btn" data-fn="{html.escape(fn)}" data-val="REJECT">REJECT</button>
                  <button type="button" class="dec-btn active" data-fn="{html.escape(fn)}" data-val="pending">pending</button>
                </div>
                <input type="text" class="r-in" data-fn="{html.escape(fn)}" placeholder="Quality review note" value="" />
              </div>
            </article>"""
        )

    write_csv_rows(OUT_QUAL42_CSV, list(qual_enhanced[0].keys()), qual_enhanced)
    OUT_QUAL42_HTML.write_text(
        QUAL42_HTML_TEMPLATE.replace("__CARDS__", "".join(cards_parts)).replace("__ROWS_JSON__", json.dumps(qual_enhanced, ensure_ascii=False)),
        encoding="utf-8",
    )

    rep_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.18: Creator Resolution & Quality Audit Report (v1)",
        "==========================================================================================",
        f"- Generated at                   : {now_iso()}",
        f"- Combined KEEP audited          : {len(combined)} (343 original + 77 supplemental_v1)",
        "- Recovered creator identities   : 5 / 5 resolved from Wikimedia Commons uploader metadata (biryani_0027 & biryani_0037 share 'Valenzuela400')",
        f"- Multi-image resolved creators  : {len(grouping_rows)} creators appear >= 2 times across the 420-image pool (must be grouped in splits)",
        f"- Quality-flagged KEEP prepared  : {len(qual_enhanced)} items (40 blur<100 + 2 min_dim<224px; all remain PENDING manual visual confirmation)",
        f"- Proposed metadata report CSV   : {OUT_RESOLVED_CREATORS_CSV}",
        f"- Creator grouping analysis CSV  : {OUT_CREATOR_GROUPING_CSV}",
        f"- Interactive quality review HTML: {OUT_QUAL42_HTML}",
    ]
    OUT_STAGE2_18_TXT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    print("STAGE2_18_METADATA_QUALITY_OK")


if __name__ == "__main__":
    main()
