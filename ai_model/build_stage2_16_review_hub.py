import csv
import html
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(r"J:\Nutriscan\ai_model\dataset\image_recognition_v1")
OUT_DIR = ROOT / "human_review_hub_v1"

COMBINED_CAT_CSV = ROOT / "readiness_audit_v1" / "combined_category_summary_v1.csv"
FLAG_CSV = ROOT / "flag_reconsideration_v1" / "flag_reconsideration_manifest_v1.csv"
SUPP_V2_CSV = ROOT / "supplemental_v2" / "human_review_supplemental_v2_v1.csv"
SUPP_V3_CSV = ROOT / "supplemental_v3" / "human_review_supplemental_v3_v1.csv"
QUAL_42_CSV = ROOT / "metadata_and_quality_v1" / "quality_review_42_manifest_v1.csv"


def load_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def count_statuses(rows, status_col):
    counts = {"total": len(rows), "pending": 0, "KEEP": 0, "FLAG": 0, "REJECT": 0}
    for r in rows:
        v = (r.get(status_col) or "pending").strip()
        if v.lower() == "pending" or v == "":
            counts["pending"] += 1
        elif v in ("KEEP", "FLAG", "REJECT"):
            counts[v] += 1
        else:
            counts["pending"] += 1
    return counts


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cat_rows = load_csv(COMBINED_CAT_CSV)
    flag_rows = load_csv(FLAG_CSV)
    v2_rows = load_csv(SUPP_V2_CSV)
    v3_rows = load_csv(SUPP_V3_CSV)
    q42_rows = load_csv(QUAL_42_CSV)

    queues = [
        {
            "queue_id": "stage2_14_flag_reconsideration",
            "stage": "Stage 2.14",
            "title": "FLAG Reconsideration Queue",
            "kind": "Existing finalized_v1 FLAG items",
            "storage_key": "nutriscan_stage2_14_flag_reconsider_v1",
            "dashboard_href": "../flag_reconsideration_v1/visual_review/00_flag_reconsideration_dashboard_v1.html",
            "csv_href": "../flag_reconsideration_v1/flag_reconsideration_manifest_v1.csv",
            "safe_save_schema": "stage2_14_flag_v1",
            "counts": count_statuses(flag_rows, "reconsideration_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("reconsideration_decision", "pending") or "pending"} for r in flag_rows],
        },
        {
            "queue_id": "stage2_15_supplemental_v2",
            "stage": "Stage 2.15",
            "title": "Supplemental v2 Candidates Queue",
            "kind": "New Wikimedia Commons candidates",
            "storage_key": "nutriscan_stage2_15_supp_v2",
            "dashboard_href": "../supplemental_v2/visual_review/00_supplemental_v2_dashboard_v1.html",
            "csv_href": "../supplemental_v2/human_review_supplemental_v2_v1.csv",
            "safe_save_schema": "stage2_15_supp_v2",
            "counts": count_statuses(v2_rows, "human_final_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("human_final_decision", "pending") or "pending"} for r in v2_rows],
        },
        {
            "queue_id": "stage2_17_supplemental_v3",
            "stage": "Stage 2.17",
            "title": "Supplemental v3 Alternative-Source Queue",
            "kind": "New Openverse/Wikipedia/Commons candidates (dabeli, kathi_roll, kofta)",
            "storage_key": "nutriscan_stage2_17_supp_v3",
            "dashboard_href": "../supplemental_v3/visual_review/00_supplemental_v3_dashboard_v1.html",
            "csv_href": "../supplemental_v3/human_review_supplemental_v3_v1.csv",
            "safe_save_schema": "stage2_17_supp_v3",
            "counts": count_statuses(v3_rows, "human_final_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("human_final_decision", "pending") or "pending"} for r in v3_rows],
        },
        {
            "queue_id": "stage2_18_quality_review_42",
            "stage": "Stage 2.18",
            "title": "Soft-Flagged KEEP Quality Inspection Queue",
            "kind": "Existing KEEP images with blur < 100 or min_dim < 224 px",
            "storage_key": "nutriscan_stage2_18_quality_v1",
            "dashboard_href": "../metadata_and_quality_v1/quality_review_42_enhanced_v1.html",
            "csv_href": "../metadata_and_quality_v1/quality_review_42_manifest_v1.csv",
            "safe_save_schema": "stage2_18_quality_v1",
            "counts": count_statuses(q42_rows, "quality_review_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("quality_review_decision", "pending") or "pending"} for r in q42_rows],
        },
    ]

    summary_csv_path = OUT_DIR / "workspace_queues_summary_v1.csv"
    with summary_csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "queue_id",
                "stage",
                "title",
                "kind",
                "storage_key",
                "dashboard_href",
                "csv_href",
                "total_items",
                "pending_in_csv",
                "keep_in_csv",
                "flag_in_csv",
                "reject_in_csv",
            ],
        )
        w.writeheader()
        for q in queues:
            w.writerow(
                {
                    "queue_id": q["queue_id"],
                    "stage": q["stage"],
                    "title": q["title"],
                    "kind": q["kind"],
                    "storage_key": q["storage_key"],
                    "dashboard_href": q["dashboard_href"],
                    "csv_href": q["csv_href"],
                    "total_items": q["counts"]["total"],
                    "pending_in_csv": q["counts"]["pending"],
                    "keep_in_csv": q["counts"]["KEEP"],
                    "flag_in_csv": q["counts"]["FLAG"],
                    "reject_in_csv": q["counts"]["REJECT"],
                }
            )

    cat_map = {}
    for c in cat_rows:
        cat = c["food_label"]
        comb = int(c["combined_keep"])
        cat_map[cat] = {
            "priority_order": int(c["priority_order"]),
            "food_label": cat,
            "original_keep": int(c["original_keep"]),
            "supplemental_keep": int(c["supplemental_keep"]),
            "combined_keep": comb,
            "gap_to_25": max(0, 25 - comb),
            "gap_to_50": int(c["gap_to_50"]),
            "flag_count": 0,
            "v2_count": 0,
            "v3_count": 0,
            "q42_count": 0,
        }
    for r in flag_rows:
        if r["food_label"] in cat_map:
            cat_map[r["food_label"]]["flag_count"] += 1
    for r in v2_rows:
        if r["food_label"] in cat_map:
            cat_map[r["food_label"]]["v2_count"] += 1
    for r in v3_rows:
        if r["food_label"] in cat_map:
            cat_map[r["food_label"]]["v3_count"] += 1
    for r in q42_rows:
        if r["food_label"] in cat_map:
            cat_map[r["food_label"]]["q42_count"] += 1

    ordered_cats = sorted(cat_map.values(), key=lambda x: x["priority_order"])

    cat_summary_csv = OUT_DIR / "workspace_category_shortages_v1.csv"
    with cat_summary_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ordered_cats[0].keys()))
        w.writeheader()
        w.writerows(ordered_cats)

    total_combined_keep = sum(c["combined_keep"] for c in ordered_cats)
    total_new_candidates = len(v2_rows) + len(v3_rows)
    total_existing_audits = len(flag_rows) + len(q42_rows)

    queue_cards_html = []
    for q in queues:
        c = q["counts"]
        queue_cards_html.append(
            f'<div class="qcard" id="qcard_{html.escape(q["queue_id"])}">'
            f'<div class="qtop"><span class="qstage">{html.escape(q["stage"])}</span><span class="qbadge" id="qbadge_{html.escape(q["queue_id"])}">0% reviewed</span></div>'
            f'<h3>{html.escape(q["title"])}</h3>'
            f'<div class="qsub">{html.escape(q["kind"])}</div>'
            f'<div class="qmetrics" id="qmet_{html.escape(q["queue_id"])}">Total: {c["total"]} | Reviewed: {c["total"] - c["pending"]} | Pending: {c["pending"]}</div>'
            f'<div class="pbar"><div class="pfill" id="pfill_{html.escape(q["queue_id"])}" style="width:0%"></div></div>'
            f'<div class="qkey">Storage key: <code>{html.escape(q["storage_key"])}</code></div>'
            f'<div class="qactions">'
            f'<a class="btn primary" href="{html.escape(q["dashboard_href"])}">Open Review UI</a>'
            f'<a class="btn" href="{html.escape(q["csv_href"])}">Open CSV</a>'
            f'</div></div>'
        )

    cat_rows_html = []
    for c in ordered_cats:
        cat = c["food_label"]
        comb = c["combined_keep"]
        alert_cls = "crit" if comb < 20 else ("warn" if comb < 25 else "ok")
        badge = "&lt; 20 CRITICAL" if comb < 20 else ("&lt; 25 BELOW MIN" if comb < 25 else "OK (&ge; 25)")

        flag_cell = (
            f'<a href="../flag_reconsideration_v1/visual_review/{"flag_priority_review_v1.html" if cat in {"dal","dabeli","naan","kathi_roll","kofta","biryani","pakora"} else "flag_secondary_review_v1.html"}">{c["flag_count"]} FLAG</a>'
            if c["flag_count"] > 0
            else "0"
        )
        v2_cell = (
            f'<a href="../supplemental_v2/visual_review/{html.escape(cat)}_v2_review_v1.html">{c["v2_count"]} v2</a>'
            if c["v2_count"] > 0
            else "0"
        )
        v3_cell = (
            f'<a href="../supplemental_v3/visual_review/{html.escape(cat)}_v3_review_v1.html">{c["v3_count"]} v3</a>'
            if c["v3_count"] > 0
            else "0"
        )
        q42_cell = (
            f'<a href="../metadata_and_quality_v1/quality_review_42_enhanced_v1.html">{c["q42_count"]} items</a>'
            if c["q42_count"] > 0
            else "0"
        )
        cat_rows_html.append(
            f'<tr data-cat="{html.escape(cat)}">'
            f'<td>{c["priority_order"]:02d}</td>'
            f'<td><strong>{html.escape(cat)}</strong></td>'
            f'<td>{c["original_keep"]} + {c["supplemental_keep"]} = <strong>{comb}</strong></td>'
            f'<td><span class="tag {alert_cls}">{badge}</span></td>'
            f'<td>{c["gap_to_25"]}</td>'
            f'<td>{c["gap_to_50"]}</td>'
            f'<td id="live_{html.escape(cat)}_flag">{flag_cell}</td>'
            f'<td id="live_{html.escape(cat)}_v2">{v2_cell}</td>'
            f'<td id="live_{html.escape(cat)}_v3">{v3_cell}</td>'
            f'<td id="live_{html.escape(cat)}_q42">{q42_cell}</td>'
            f'</tr>'
        )

    hub_payload = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "queues": [
            {
                "queue_id": q["queue_id"],
                "stage": q["stage"],
                "title": q["title"],
                "storage_key": q["storage_key"],
                "safe_save_schema": q["safe_save_schema"],
                "items": q["items"],
            }
            for q in queues
        ],
    }

    hub_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NutriScan Stage 2.16 Consolidated Human Review Workspace (v1)</title>
<style>
  :root {{ --bg:#f4f7f5; --card:#ffffff; --ink:#17211b; --muted:#56655c; --accent:#166534; --border:#d5e0d8; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: var(--ink); }}
  header {{ background: linear-gradient(120deg, #14532d, #166534); color: #fff; padding: 20px 26px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 21px; }}
  header p {{ margin: 0; font-size: 13px; opacity: 0.92; }}
  .wrap {{ max-width: 1380px; margin: 18px auto 50px auto; padding: 0 18px; }}
  .topbar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 18px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .kpi .lbl {{ font-size: 12px; color: var(--muted); font-weight: 600; text-transform: uppercase; }}
  .kpi .val {{ font-size: 24px; font-weight: 800; margin: 4px 0; color: #14532d; }}
  .kpi .sub {{ font-size: 12px; color: var(--muted); }}
  .qgrid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(295px, 1fr)); gap: 14px; margin-bottom: 22px; }}
  .qcard {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 15px; display: flex; flex-direction: column; gap: 8px; }}
  .qtop {{ display: flex; justify-content: space-between; align-items: center; }}
  .qstage {{ font-size: 11px; font-weight: 800; background: #e8f4ec; color: #14532d; padding: 3px 8px; border-radius: 999px; }}
  .qbadge {{ font-size: 11px; font-weight: 700; color: #334155; background: #f1f5f9; padding: 3px 8px; border-radius: 999px; }}
  .qcard h3 {{ margin: 0; font-size: 16px; }}
  .qsub {{ font-size: 12.5px; color: var(--muted); min-height: 32px; }}
  .qmetrics {{ font-size: 13px; font-weight: 600; }}
  .qkey {{ font-size: 11.5px; color: var(--muted); }}
  .pbar {{ width: 100%; height: 8px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }}
  .pfill {{ height: 100%; background: #16a34a; transition: width 0.2s ease; }}
  .qactions {{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: auto; padding-top: 4px; }}
  .btn {{ display: inline-block; padding: 7px 12px; border-radius: 6px; border: 1px solid #cbd5e1; background: #fff; color: #1e293b; text-decoration: none; font-size: 12.5px; font-weight: 700; cursor: pointer; }}
  .btn.primary {{ background: #166534; color: #fff; border-color: #14532d; }}
  .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 20px; }}
  .panel h2 {{ margin: 0 0 10px 0; font-size: 17px; color: #14532d; }}
  ol.steps {{ margin: 8px 0 0 20px; padding: 0; font-size: 13px; line-height: 1.55; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 9px 10px; border-bottom: 1px solid #e6ede8; text-align: left; white-space: nowrap; }}
  th {{ background: #e8f4ec; color: #14532d; }}
  td a {{ color: #15803d; font-weight: 700; text-decoration: none; }}
  td a:hover {{ text-decoration: underline; }}
  .tag {{ font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 999px; }}
  .tag.crit {{ background: #fee2e2; color: #991b1b; }}
  .tag.warn {{ background: #fef3c7; color: #92400e; }}
  .tag.ok {{ background: #dcfce7; color: #166534; }}
  .rules {{ background: #fffbeb; border: 1px solid #fcd34d; border-radius: 8px; padding: 12px 14px; font-size: 13px; color: #78350f; margin-bottom: 16px; }}
</style>
</head>
<body>
<header>
  <h1>NutriScan Stage 2.16 Consolidated Human Review Workspace</h1>
  <p>Unified hub across Stage 2.14 FLAG reconsideration (73), Stage 2.15 Supplemental v2 (282), Stage 2.17 Supplemental v3 ({len(v3_rows)}), and Stage 2.18 Soft-Flagged KEEP Quality Review (42).</p>
</header>
<div class="wrap">
  <div class="rules">
    <strong>Preservation &amp; Read-Only Guarantee:</strong> Existing finalized KEEP records (<code>{total_combined_keep}</code> confirmed across 15 categories in <code>finalized_v1/</code> + <code>supplemental_finalized_v1/</code>) remain untouched. Every pending item across all 4 review queues requires explicit human decision (<code>KEEP</code>, <code>FLAG</code>, or <code>REJECT</code>) and is never auto-approved. Live browser progress below reads each queue's separate <code>localStorage</code> key in read-only mode.
  </div>

  <div class="topbar">
    <button type="button" class="btn primary" onclick="refreshWorkspace()">Refresh Live Browser Counts</button>
    <button type="button" class="btn" onclick="exportProgressSnapshot()">Export Read-Only Progress Snapshot JSON</button>
    <a class="btn" href="workspace_queues_summary_v1.csv">Queues Summary CSV</a>
    <a class="btn" href="workspace_category_shortages_v1.csv">Category Shortages CSV</a>
    <a class="btn" href="../training_prep_v1/creator_grouped_split_strategy_v1.md">Split Strategy Doc</a>
    <a class="btn" href="../stage2_8a_human_review_workflow_v1/visual_review/00_review_dashboard_v1.html">Stage 2.8B (Historical 554)</a>
    <a class="btn" href="../supplemental_v1/visual_review/00_supplemental_dashboard_v1.html">Stage 2.11 (Historical 211)</a>
  </div>

  <div class="kpi-row">
    <div class="kpi"><div class="lbl">Confirmed KEEP Baseline</div><div class="val">{total_combined_keep}</div><div class="sub">343 original + 77 supplemental_v1 (0/15 at 50)</div></div>
    <div class="kpi"><div class="lbl">New Candidate Pool (v2 + v3)</div><div class="val" id="kpiNewCand">{total_new_candidates}</div><div class="sub">{len(v2_rows)} supp_v2 + {len(v3_rows)} supp_v3</div></div>
    <div class="kpi"><div class="lbl">Existing Record Audits</div><div class="val">{total_existing_audits}</div><div class="sub">{len(flag_rows)} FLAG reconsider + {len(q42_rows)} quality audit</div></div>
    <div class="kpi"><div class="lbl">Live Pending Across 4 Queues</div><div class="val" id="kpiTotalPending">{len(flag_rows) + len(v2_rows) + len(v3_rows) + len(q42_rows)}</div><div class="sub" id="kpiTotalReviewed">0 reviewed in browser storage so far</div></div>
  </div>

  <div class="qgrid">
    {''.join(queue_cards_html)}
  </div>

  <div class="panel">
    <h2>Priority Order &amp; Category-Wise Shortage Tracker (All 15 Categories)</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Prio</th>
            <th>Category</th>
            <th>Confirmed KEEP (Orig + Supp1)</th>
            <th>Readiness</th>
            <th>Shortage to 25</th>
            <th>Shortage to 50</th>
            <th>Stage 2.14 FLAG</th>
            <th>Stage 2.15 Supp v2</th>
            <th>Stage 2.17 Supp v3</th>
            <th>Stage 2.18 Quality (42)</th>
          </tr>
        </thead>
        <tbody>
          {''.join(cat_rows_html)}
        </tbody>
      </table>
    </div>
  </div>

  <div class="panel">
    <h2>Human Review &amp; Safe-Save Workflow Instructions</h2>
    <ol class="steps">
      <li><strong>Start with Critical Shortage Categories (&lt; 20 KEEP):</strong> <code>dal</code> (11), <code>dabeli</code> (14), <code>kathi_roll</code> (18), and <code>naan</code> (19), followed by <code>kofta</code> (21) and <code>pav_bhaji</code> (21).</li>
      <li><strong>Open Each Review Queue Using Its Dedicated Dashboard:</strong> Decisions automatically persist inside that workflow's isolated browser <code>localStorage</code> key even if you pause or close the tab. Reload this Master Hub and click <em>Refresh Live Browser Counts</em> at any time to see updated progress.</li>
      <li><strong>Use Safe-Save JSON Exports Inside Each Queue:</strong> When done reviewing a queue (or part of a queue), click <em>Export Safe-Save JSON</em> inside that workflow's page to save a portable backup file to your Downloads folder for future consolidation.</li>
      <li><strong>Do Not Edit Historical Finalized Folders:</strong> <code>finalized_v1/</code>, <code>supplemental_finalized_v1/</code>, and <code>readiness_audit_v1/</code> stay frozen until you decide to consolidate reviewed outputs in a future versioned stage.</li>
    </ol>
  </div>
</div>

<script>
const HUB_DATA = {json.dumps(hub_payload)};

function safeReadStorage(key) {{
  try {{
    const raw = localStorage.getItem(key);
    if (!raw) return {{}};
    const parsed = JSON.parse(raw);
    return (parsed && typeof parsed === 'object') ? parsed : {{}};
  }} catch (e) {{
    return {{}};
  }}
}}

function refreshWorkspace() {{
  let grandTotal = 0;
  let grandPending = 0;
  let grandReviewed = 0;

  HUB_DATA.queues.forEach(q => {{
    const store = safeReadStorage(q.storage_key);
    let rev = 0, pend = 0, K = 0, F = 0, R = 0;
    q.items.forEach(it => {{
      const entry = store[it.fn];
      const dec = (entry && entry.d) ? String(entry.d) : (it.def || 'pending');
      if (dec === 'KEEP') {{ K++; rev++; }}
      else if (dec === 'FLAG') {{ F++; rev++; }}
      else if (dec === 'REJECT') {{ R++; rev++; }}
      else {{ pend++; }}
    }});
    const tot = q.items.length;
    const pct = tot > 0 ? Math.round((rev / tot) * 100) : 100;
    grandTotal += tot;
    grandPending += pend;
    grandReviewed += rev;

    const met = document.getElementById('qmet_' + q.queue_id);
    if (met) met.textContent = `Total: ${{tot}} | Reviewed: ${{rev}} (K:${{K}}, F:${{F}}, R:${{R}}) | Pending: ${{pend}}`;
    const badge = document.getElementById('qbadge_' + q.queue_id);
    if (badge) badge.textContent = `${{pct}}% reviewed`;
    const fill = document.getElementById('pfill_' + q.queue_id);
    if (fill) fill.style.width = `${{pct}}%`;
  }});

  const pEl = document.getElementById('kpiTotalPending');
  const rEl = document.getElementById('kpiTotalReviewed');
  if (pEl) pEl.textContent = String(grandPending);
  if (rEl) rEl.textContent = `${{grandReviewed}} / ${{grandTotal}} reviewed across 4 queues`;
}}

function exportProgressSnapshot() {{
  const snapshot = {{
    schema_version: 'stage2_16_hub_snapshot_v1',
    exported_at: new Date().toISOString(),
    queues: {{}}
  }};
  HUB_DATA.queues.forEach(q => {{
    const store = safeReadStorage(q.storage_key);
    const itemsOut = {{}};
    let K = 0, F = 0, R = 0, P = 0;
    q.items.forEach(it => {{
      const entry = store[it.fn] || {{}};
      const dec = entry.d || it.def || 'pending';
      const note = entry.r || '';
      if (dec === 'KEEP') K++;
      else if (dec === 'FLAG') F++;
      else if (dec === 'REJECT') R++;
      else P++;
      itemsOut[it.fn] = {{ food_label: it.cat, decision: dec, reason: note }};
    }});
    snapshot.queues[q.queue_id] = {{
      storage_key: q.storage_key,
      counts: {{ total: q.items.length, pending: P, KEEP: K, FLAG: F, REJECT: R }},
      decisions: itemsOut
    }};
  }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(snapshot, null, 2)], {{ type: 'application/json' }}));
  a.download = 'stage2_16_master_hub_progress_snapshot.json';
  a.click();
}}

refreshWorkspace();
</script>
</body>
</html>"""

    out_html = OUT_DIR / "00_master_review_workspace_v1.html"
    out_html.write_text(hub_html, encoding="utf-8")
    print(f"STAGE2_16_HUB_OK total_pending_queues={sum(q['counts']['pending'] for q in queues)}")


if __name__ == "__main__":
    main()
