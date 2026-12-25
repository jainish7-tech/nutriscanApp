from __future__ import annotations

import csv
import html
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from sync_stage2_8b_review_progress import PRIORITY_ORDER, read_csv_rows

ROOT = Path(r"J:\Nutriscan\ai_model\dataset\image_recognition_v1")
OUT_DIR = ROOT / "human_review_hub_v4"

RECON_CSV = ROOT / "reconciled_stage2_25_v1" / "reconciled_queue_decisions_v1.csv"
CLASS_MATRIX_CSV = ROOT / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv"
CONFLICTS_CSV = ROOT / "reports" / "stage2_25" / "stage2_25_import_conflicts.csv"
MISSING_CSV = ROOT / "reports" / "stage2_25" / "stage2_25_missing_records.csv"

QUEUE_META = [
    {
        "queue_id": "stage2_14_flag_reconsideration",
        "stage": "Stage 2.14",
        "title": "FLAG Reconsideration Queue",
        "kind": "Existing finalized_v1 FLAG items",
        "storage_key": "nutriscan_stage2_14_flag_reconsider_v1",
        "dashboard_href": "../flag_reconsideration_v1/visual_review/00_flag_reconsideration_dashboard_v1.html",
        "direct_href": "../flag_reconsideration_v1/visual_review/flag_priority_review_v1.html",
        "csv_href": "../flag_reconsideration_v1/flag_reconsideration_manifest_v1.csv",
        "safe_save_schema": "stage2_14_flag_v1",
        "dec_field": "reconsideration_decision",
        "reason_field": "reconsideration_reason",
    },
    {
        "queue_id": "stage2_15_supplemental_v2",
        "stage": "Stage 2.15",
        "title": "Supplemental v2 Candidates Queue",
        "kind": "New Wikimedia Commons candidates",
        "storage_key": "nutriscan_stage2_15_supp_v2",
        "dashboard_href": "../supplemental_v2/visual_review/00_supplemental_v2_dashboard_v1.html",
        "direct_href": "../supplemental_v2/visual_review/dal_v2_review_v1.html",
        "csv_href": "../supplemental_v2/human_review_supplemental_v2_v1.csv",
        "safe_save_schema": "stage2_15_supp_v2",
        "dec_field": "human_final_decision",
        "reason_field": "human_reason",
    },
    {
        "queue_id": "stage2_17_supplemental_v3",
        "stage": "Stage 2.17",
        "title": "Supplemental v3 Alternative-Source Queue",
        "kind": "New Openverse / Wikipedia candidates (dabeli, kathi_roll, kofta)",
        "storage_key": "nutriscan_stage2_17_supp_v3",
        "dashboard_href": "../supplemental_v3/visual_review/00_supplemental_v3_dashboard_v1.html",
        "direct_href": "../supplemental_v3/visual_review/kathi_roll_v3_review_v1.html",
        "csv_href": "../supplemental_v3/human_review_supplemental_v3_v1.csv",
        "safe_save_schema": "stage2_17_supp_v3",
        "dec_field": "human_final_decision",
        "reason_field": "human_reason",
    },
    {
        "queue_id": "stage2_18_quality_review_42",
        "stage": "Stage 2.18",
        "title": "Soft-Flagged KEEP Quality Review",
        "kind": "Baseline KEEP images with blur < 100 or min_dim < 224 px",
        "storage_key": "nutriscan_stage2_18_quality_v1",
        "dashboard_href": "../metadata_and_quality_v1/quality_review_42_enhanced_v1.html",
        "direct_href": "../metadata_and_quality_v1/quality_review_42_enhanced_v1.html",
        "csv_href": "../metadata_and_quality_v1/quality_review_42_manifest_v1.csv",
        "safe_save_schema": "stage2_18_quality_v1",
        "dec_field": "quality_review_decision",
        "reason_field": "quality_review_note",
    },
    {
        "queue_id": "stage2_21_supplemental_v4",
        "stage": "Stage 2.21",
        "title": "Supplemental v4 Priority Open-License Queue",
        "kind": "New CC0/PDM/CC-BY/CC-BY-SA candidates for priority shortage classes",
        "storage_key": "nutriscan_stage2_21_supp_v4",
        "dashboard_href": "../supplemental_v4/visual_review/00_supplemental_v4_dashboard_v1.html",
        "direct_href": "../supplemental_v4/visual_review/dal_v4_review_v1.html",
        "csv_href": "../supplemental_v4/human_review_supplemental_v4_v1.csv",
        "safe_save_schema": "stage2_21_supp_v4",
        "dec_field": "human_final_decision",
        "reason_field": "human_reason",
    },
    {
        "queue_id": "stage2_23_supplemental_v5",
        "stage": "Stage 2.23",
        "title": "Supplemental v5 Shortage Fill Queue",
        "kind": "New CC0/PDM/CC-BY/CC-BY-SA candidates across vada_pav, pani_puri & shortage classes",
        "storage_key": "nutriscan_stage2_23_supp_v5",
        "dashboard_href": "../supplemental_v5/visual_review/00_supplemental_v5_dashboard_v1.html",
        "direct_href": "../supplemental_v5/visual_review/pani_puri_v5_review_v1.html",
        "csv_href": "../supplemental_v5/human_review_supplemental_v5_v1.csv",
        "safe_save_schema": "stage2_23_supp_v5",
        "dec_field": "human_final_decision",
        "reason_field": "human_reason",
    },
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    recon_rows = read_csv_rows(RECON_CSV)
    class_rows = read_csv_rows(CLASS_MATRIX_CSV)
    conflict_rows = read_csv_rows(CONFLICTS_CSV)
    missing_rows = read_csv_rows(MISSING_CSV)

    by_q: dict[str, list[dict[str, str]]] = {m["queue_id"]: [] for m in QUEUE_META}
    for r in recon_rows:
        by_q[r["queue_id"]].append(r)

    queues = []
    summary_rows = []
    pending_items_list = []

    for meta in QUEUE_META:
        qid = meta["queue_id"]
        qrows = by_q[qid]
        cnt = Counter(r["reconciled_decision"] for r in qrows)
        counts = {
            "total": len(qrows),
            "KEEP": cnt.get("KEEP", 0),
            "FLAG": cnt.get("FLAG", 0),
            "REJECT": cnt.get("REJECT", 0),
            "pending": cnt.get("pending", 0),
        }
        items = []
        for r in qrows:
            dec = r["reconciled_decision"]
            if dec == "pending":
                pending_items_list.append(r)
            items.append({
                "fn": r["filename"],
                "cat": r["food_label"],
                "def": dec,
                "reason": r.get("reconciled_reason", ""),
            })
        qobj = {**meta, "counts": counts, "items": items}
        queues.append(qobj)
        summary_rows.append({
            "queue_id": qid,
            "stage": meta["stage"],
            "title": meta["title"],
            "storage_key": meta["storage_key"],
            "safe_save_schema": meta["safe_save_schema"],
            "total_items": str(counts["total"]),
            "keep_reconciled": str(counts["KEEP"]),
            "flag_reconciled": str(counts["FLAG"]),
            "reject_reconciled": str(counts["REJECT"]),
            "pending_reconciled": str(counts["pending"]),
            "dashboard_href": meta["dashboard_href"],
            "direct_href": meta["direct_href"],
            "csv_href": meta["csv_href"],
        })

    with (OUT_DIR / "workspace_queues_summary_v4.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    with (OUT_DIR / "workspace_category_shortages_v4.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(class_rows[0].keys()))
        w.writeheader()
        w.writerows(class_rows)

    total_recon_keep = sum(int(r["confirmed_keep"]) for r in class_rows)
    total_q_keep = sum(q["counts"]["KEEP"] for q in queues)
    total_q_flag = sum(q["counts"]["FLAG"] for q in queues)
    total_q_rej = sum(q["counts"]["REJECT"] for q in queues)
    total_q_pend = sum(q["counts"]["pending"] for q in queues)
    total_q_items = sum(q["counts"]["total"] for q in queues)

    queue_cards_html = []
    for q in queues:
        c = q["counts"]
        qid = html.escape(q["queue_id"])
        rev = c["KEEP"] + c["FLAG"] + c["REJECT"]
        pct = round((rev / c["total"]) * 100) if c["total"] else 100
        queue_cards_html.append(
            f'<div class="qcard" id="qcard_{qid}">'
            f'<div class="qtop"><span class="qstage">{html.escape(q["stage"])}</span><span class="qbadge" id="qbadge_{qid}">{pct}% reviewed ({rev}/{c["total"]})</span></div>'
            f'<h3>{html.escape(q["title"])}</h3>'
            f'<div class="qsub">{html.escape(q["kind"])}</div>'
            f'<div class="chips" id="qchips_{qid}">'
            f'<span class="chip k">KEEP: {c["KEEP"]}</span>'
            f'<span class="chip f">FLAG: {c["FLAG"]}</span>'
            f'<span class="chip r">REJECT: {c["REJECT"]}</span>'
            f'<span class="chip p">PENDING: {c["pending"]}</span>'
            f'</div>'
            f'<div class="pbar"><div class="pfill" id="pfill_{qid}" style="width:{pct}%"></div></div>'
            f'<div class="qkey">Key: <code>{html.escape(q["storage_key"])}</code> | Schema: <code>{html.escape(q["safe_save_schema"])}</code></div>'
            f'<div class="qactions">'
            f'<a class="btn primary" href="{html.escape(q["dashboard_href"])}">Dashboard</a>'
            f'<a class="btn" href="{html.escape(q["direct_href"])}">Review Page</a>'
            f'<a class="btn" href="{html.escape(q["csv_href"])}">Source CSV</a>'
            f'<button type="button" class="btn" onclick="exportQueueSafeSave(\'{qid}\')">Safe Export</button>'
            f'</div></div>'
        )

    pending_cards_html = []
    for p in pending_items_list:
        rel_img = "../" + Path(p["image_path"]).relative_to(ROOT).as_posix()
        rev_href = f"../supplemental_v5/visual_review/{html.escape(p['food_label'])}_v5_review_v1.html"
        pending_cards_html.append(
            f'<div class="pcard">'
            f'<a href="{html.escape(rel_img)}" target="_blank"><img src="{html.escape(rel_img)}" alt="{html.escape(p["filename"])}" /></a>'
            f'<div><strong>{html.escape(p["filename"])}</strong><br/>Class: <code>{html.escape(p["food_label"])}</code> | Queue: <code>{html.escape(p["stage"])}</code><br/>'
            f'Status: <span class="chip p">PENDING</span><br/>'
            f'<a class="btn" style="margin-top:6px;" href="{rev_href}">Open {html.escape(p["food_label"])} v5 Review</a></div></div>'
        )

    if conflict_rows or missing_rows:
        conflict_html = "<ul>" + "".join(
            f"<li><code>{html.escape(c['conflict_type'])}</code> {html.escape(c['queue_id'])} / {html.escape(c['filename'])}</li>"
            for c in conflict_rows
        ) + "".join(
            f"<li><code>{html.escape(m['missing_side'])}</code> {html.escape(m['queue_id'])} / {html.escape(m['filename'])}</li>"
            for m in missing_rows
        ) + "</ul>"
    else:
        conflict_html = "<div class='okbox'>0 unresolved decision/label conflicts and 0 missing records across all 771 reconciled items.</div>"

    cat_rows_html = []
    for m in class_rows:
        cat = m["food_label"]
        rk = int(m["confirmed_keep"])
        st = m["eligible_for_future_training_prep"]
        tag_cls = "crit" if rk < 25 else ("warn" if rk < 50 else "ok")
        cat_rows_html.append(
            f'<tr>'
            f'<td>{html.escape(m["priority_order"])}</td>'
            f'<td><strong>{html.escape(cat)}</strong></td>'
            f'<td>{html.escape(m["baseline_keep_pre_2_18"])} - {html.escape(m["stage2_18_rejected"])} + {html.escape(m["newly_approved_keep_2_14_to_2_23"])} = <strong>{rk}</strong></td>'
            f'<td><span class="tag {tag_cls}">{html.escape(st)}</span></td>'
            f'<td>{html.escape(m["flag_count"])}</td>'
            f'<td>{html.escape(m["reject_total_hist_plus_new"])}</td>'
            f'<td>{html.escape(m["pending_count"])}</td>'
            f'<td>{html.escape(m["shortage_to_50"])}</td>'
            f'<td>{html.escape(m["keep_low_res_lt224"])} / {html.escape(m["keep_soft_blur_lt100"])}</td>'
            f'</tr>'
        )

    hub_payload = {
        "schema_version": "stage2_25_hub_snapshot_v4",
        "generated_at": datetime.now().astimezone().isoformat(),
        "reconciled_source": "reconciled_stage2_25_v1/reconciled_queue_decisions_v1.csv",
        "queues": [
            {
                "queue_id": q["queue_id"],
                "stage": q["stage"],
                "title": q["title"],
                "storage_key": q["storage_key"],
                "safe_save_schema": q["safe_save_schema"],
                "dec_field": q["dec_field"],
                "reason_field": q["reason_field"],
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
<title>NutriScan Stage 2.25 Master Human Review Workspace (v4)</title>
<style>
  :root {{ --bg:#f4f7f5; --card:#ffffff; --ink:#17211b; --muted:#526158; --border:#d5e0d8; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: var(--ink); }}
  header {{ background: linear-gradient(120deg, #0f5257, #166534); color: #fff; padding: 20px 24px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 21px; }}
  header p {{ margin: 0; font-size: 13px; opacity: 0.94; }}
  .wrap {{ max-width: 1460px; margin: 18px auto 52px auto; padding: 0 16px; }}
  .rules {{ background: #fffbeb; border: 1px solid #fcd34d; border-radius: 9px; padding: 12px 14px; font-size: 13px; color: #78350f; margin-bottom: 14px; line-height: 1.5; }}
  .okbox {{ background: #dcfce7; border: 1px solid #86efac; border-radius: 8px; padding: 10px 12px; color: #166534; font-weight: 700; font-size: 13px; }}
  .topbar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; }}
  .btn {{ display: inline-block; padding: 8px 12px; border-radius: 7px; border: 1px solid #cbd5e1; background: #fff; color: #1e293b; text-decoration: none; font-size: 12.5px; font-weight: 700; cursor: pointer; }}
  .btn.primary {{ background: #14532d; color: #fff; border-color: #0f3f21; }}
  .btn.danger {{ background: #b91c1c; color: #fff; border-color: #991b1b; }}
  .btn:disabled {{ opacity: 0.45; cursor: not-allowed; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 11px; margin-bottom: 18px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 13px 15px; }}
  .kpi .lbl {{ font-size: 11.5px; color: var(--muted); font-weight: 700; text-transform: uppercase; }}
  .kpi .val {{ font-size: 24px; font-weight: 800; margin: 4px 0; color: #14532d; }}
  .kpi .sub {{ font-size: 12px; color: var(--muted); }}
  .qgrid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 13px; margin-bottom: 20px; }}
  .qcard {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 15px; display: flex; flex-direction: column; gap: 8px; }}
  .qtop {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; }}
  .qstage {{ font-size: 11px; font-weight: 800; background: #e6f4f4; color: #0f5257; padding: 3px 8px; border-radius: 999px; }}
  .qbadge {{ font-size: 11px; font-weight: 700; color: #334155; background: #f1f5f9; padding: 3px 8px; border-radius: 999px; }}
  .qcard h3 {{ margin: 0; font-size: 16px; }}
  .qsub {{ font-size: 12.5px; color: var(--muted); min-height: 32px; }}
  .chips {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .chip {{ font-size: 11.5px; font-weight: 800; padding: 3px 8px; border-radius: 6px; display: inline-block; }}
  .chip.k {{ background: #dcfce7; color: #166534; }}
  .chip.f {{ background: #fef3c7; color: #92400e; }}
  .chip.r {{ background: #fee2e2; color: #991b1b; }}
  .chip.p {{ background: #e2e8f0; color: #334155; }}
  .qkey {{ font-size: 11px; color: var(--muted); word-break: break-all; }}
  .pbar {{ width: 100%; height: 8px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }}
  .pfill {{ height: 100%; background: #16a34a; transition: width 0.2s ease; }}
  .qactions {{ display: flex; gap: 6px; flex-wrap: wrap; margin-top: auto; padding-top: 4px; }}
  .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 18px; }}
  .panel h2 {{ margin: 0 0 10px 0; font-size: 17px; color: #14532d; }}
  .pgrid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 12px; }}
  .pcard {{ display: flex; gap: 12px; align-items: center; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px; font-size: 12.5px; }}
  .pcard img {{ width: 110px; height: 90px; object-fit: cover; border-radius: 6px; border: 1px solid #cbd5e1; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ padding: 8px 9px; border-bottom: 1px solid #e6ede8; text-align: left; white-space: nowrap; }}
  th {{ background: #e8f4ec; color: #14532d; }}
  .tag {{ font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 999px; }}
  .tag.crit {{ background: #fee2e2; color: #991b1b; }}
  .tag.warn {{ background: #fef3c7; color: #92400e; }}
  .tag.ok {{ background: #dcfce7; color: #166534; }}
  .conflict-box {{ border: 2px solid #dc2626; background: #fef2f2; color: #7f1d1d; border-radius: 8px; padding: 12px; margin-top: 10px; display: none; }}
  .preview-box {{ border: 1px solid #cbd5e1; background: #f8fafc; border-radius: 8px; padding: 12px; margin-top: 10px; display: none; font-size: 12.5px; }}
</style>
</head>
<body>
<header>
  <h1>NutriScan Stage 2.25 Master Human Review Workspace (v4 — Reconciled Snapshot)</h1>
  <p>Reconciled `771` items across `6` queues from `pre_import_backup_stage2_24_hub_snapshot (1).json` | Net Confirmed KEEP = {total_recon_keep} | Unresolved PENDING = {total_q_pend} | Unresolved FLAG = {total_q_flag}</p>
</header>

<div class="wrap">
  <div class="rules">
    <strong>Human Authority &amp; Preservation Guarantee:</strong> Overall training readiness remains <strong>NOT READY</strong> (`dabeli` has `15 KEEP &lt; 25`, `5` classes `&lt; 50 KEEP`, `{total_q_pend}` `PENDING`, `{total_q_flag}` `FLAG`). No `PENDING`, `FLAG`, or `REJECT` item has been auto-promoted.
  </div>

  <div class="topbar">
    <button type="button" class="btn primary" onclick="seedReconciledToStorage(); refreshWorkspace();">Sync Reconciled Snapshot to Browser</button>
    <button type="button" class="btn" onclick="exportProgressSnapshot()">Export Consolidated Snapshot JSON</button>
    <a class="btn" href="workspace_queues_summary_v4.csv">Queues Summary v4 CSV</a>
    <a class="btn" href="workspace_category_shortages_v4.csv">Class Readiness Matrix CSV</a>
    <a class="btn" href="../reports/stage2_25/stage2_25_final_readiness_report.md">Stage 2.25 Readiness Report</a>
    <a class="btn" href="../human_review_hub_v3/00_master_review_workspace_v3.html">Previous Hub v3</a>
  </div>

  <div class="kpi-row">
    <div class="kpi"><div class="lbl">Net Confirmed KEEP</div><div class="val">{total_recon_keep}</div><div class="sub">413 baseline + 436 approved</div></div>
    <div class="kpi"><div class="lbl">Queues KEEP</div><div class="val" id="kpiLiveKeep">{total_q_keep}</div><div class="sub">Across 6 active queues</div></div>
    <div class="kpi"><div class="lbl">Queues FLAG</div><div class="val" id="kpiLiveFlag">{total_q_flag}</div><div class="sub">7 (2.14) + 1 (2.23 v5)</div></div>
    <div class="kpi"><div class="lbl">Queues REJECT</div><div class="val" id="kpiLiveReject">{total_q_rej}</div><div class="sub">Preserved strictly as REJECT</div></div>
    <div class="kpi"><div class="lbl">Queues PENDING</div><div class="val" id="kpiLivePending">{total_q_pend}</div><div class="sub" id="kpiTotalItems">{total_q_items} total queue items</div></div>
  </div>

  <div class="panel">
    <h2>Remaining Unresolved PENDING Records ({total_q_pend}) — Action Required</h2>
    <div class="pgrid">{''.join(pending_cards_html)}</div>
  </div>

  <div class="panel">
    <h2>Reconciliation Conflict &amp; Missing Record Status</h2>
    {conflict_html}
  </div>

  <div class="qgrid">
    {''.join(queue_cards_html)}
  </div>

  <div class="panel">
    <h2>Safe Export / Import With Conflict Detection &amp; Overwrite Protection</h2>
    <div class="topbar">
      <input type="file" id="importJsonFile" accept=".json,application/json" onchange="handleImportFileSelect(event)" />
      <button type="button" class="btn" onclick="exportProgressSnapshot('pre_import_backup')">Download Pre-Import Backup JSON</button>
    </div>
    <div class="preview-box" id="importPreviewBox">
      <div id="importSummaryText"></div>
      <div class="conflict-box" id="importConflictBox"></div>
      <div style="margin-top:10px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
        <button type="button" class="btn primary" id="btnMergeNonConflict" onclick="confirmImport(false)">Merge Non-Conflicting Only (Preserve Existing)</button>
        <label style="font-size:12.5px;font-weight:700;color:#991b1b;display:flex;gap:6px;align-items:center;">
          <input type="checkbox" id="confirmOverwriteChk" onchange="toggleForceBtn()" /> I confirm overwriting conflicting prior decisions
        </label>
        <button type="button" class="btn danger" id="btnForceOverwrite" onclick="confirmImport(true)" disabled>Apply All Including Overwrites</button>
        <button type="button" class="btn" onclick="cancelImportPreview()">Cancel</button>
      </div>
    </div>
  </div>

  <div class="panel">
    <h2>Updated Reconciled Class Readiness Across All 15 Categories (Target = 50 KEEP)</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Prio</th><th>Category</th><th>Baseline - 2.18Rej + Approved = Net KEEP</th><th>Eligibility Status</th>
            <th>FLAG</th><th>REJECT Total</th><th>PENDING</th><th>Short to 50</th><th>LowRes / Blur(KEEP)</th>
          </tr>
        </thead>
        <tbody>
          {''.join(cat_rows_html)}
        </tbody>
      </table>
    </div>
  </div>
</div>

<script>
const HUB_DATA = {json.dumps(hub_payload)};
let PENDING_IMPORT_ANALYSIS = null;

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

function safeWriteStorage(key, obj) {{
  localStorage.setItem(key, JSON.stringify(obj));
}}

function seedReconciledToStorage() {{
  HUB_DATA.queues.forEach(q => {{
    const cur = safeReadStorage(q.storage_key);
    let changed = false;
    q.items.forEach(it => {{
      if (!cur[it.fn] || cur[it.fn].d === 'pending') {{
        if (it.def && it.def !== 'pending') {{
          cur[it.fn] = {{ d: it.def, r: it.reason || '', ts: Date.now() }};
          changed = true;
        }}
      }}
    }});
    if (changed) safeWriteStorage(q.storage_key, cur);
  }});
}}

function computeQueueStats(queue, storeObj) {{
  let K = 0, F = 0, R = 0, P = 0;
  queue.items.forEach(it => {{
    const entry = storeObj[it.fn];
    const dec = (entry && entry.d) ? String(entry.d) : (it.def || 'pending');
    if (dec === 'KEEP') K++;
    else if (dec === 'FLAG') F++;
    else if (dec === 'REJECT') R++;
    else P++;
  }});
  const total = queue.items.length;
  const reviewed = K + F + R;
  const pct = total > 0 ? Math.round((reviewed / total) * 100) : 100;
  return {{ total, reviewed, KEEP: K, FLAG: F, REJECT: R, pending: P, pct }};
}}

function refreshWorkspace() {{
  let grandK = 0, grandF = 0, grandR = 0, grandP = 0, grandTot = 0;
  HUB_DATA.queues.forEach(q => {{
    const st = computeQueueStats(q, safeReadStorage(q.storage_key));
    grandK += st.KEEP; grandF += st.FLAG; grandR += st.REJECT; grandP += st.pending; grandTot += st.total;
    const chips = document.getElementById('qchips_' + q.queue_id);
    if (chips) {{
      chips.innerHTML = `<span class="chip k">KEEP: ${{st.KEEP}}</span><span class="chip f">FLAG: ${{st.FLAG}}</span><span class="chip r">REJECT: ${{st.REJECT}}</span><span class="chip p">PENDING: ${{st.pending}}</span>`;
    }}
    const badge = document.getElementById('qbadge_' + q.queue_id);
    if (badge) badge.textContent = `${{st.pct}}% reviewed (${{st.reviewed}}/${{st.total}})`;
    const fill = document.getElementById('pfill_' + q.queue_id);
    if (fill) fill.style.width = `${{st.pct}}%`;
  }});
  const setTxt = (id, v) => {{ const el = document.getElementById(id); if (el) el.textContent = String(v); }};
  setTxt('kpiLiveKeep', grandK);
  setTxt('kpiLiveFlag', grandF);
  setTxt('kpiLiveReject', grandR);
  setTxt('kpiLivePending', grandP);
  setTxt('kpiTotalItems', `${{grandTot}} total queue items`);
}}

function buildQueueSafeSavePayload(queue, storeObj) {{
  const decisions = {{}};
  queue.items.forEach(it => {{
    const st = storeObj[it.fn] || {{ d: it.def || 'pending', r: it.reason || '' }};
    const dec = st.d || it.def || 'pending';
    const rec = {{ food_label: it.cat }};
    if (queue.safe_save_schema === 'stage2_14_flag_v1') {{
      rec.original_human_decision = 'FLAG';
      rec.reconsideration_decision = dec;
      rec.reconsideration_reason = st.r || '';
      rec.reviewer_status = dec === 'pending' ? 'pending' : 'confirmed';
    }} else if (queue.safe_save_schema === 'stage2_18_quality_v1') {{
      rec.quality_review_decision = dec;
      rec.quality_review_note = st.r || '';
    }} else {{
      rec.human_final_decision = dec;
      rec.human_reason = st.r || '';
      rec.reviewer_status = dec === 'pending' ? 'pending' : 'confirmed';
    }}
    decisions[it.fn] = rec;
  }});
  return {{ schema_version: queue.safe_save_schema, exported_at: new Date().toISOString(), decisions }};
}}

function buildSnapshotPayload() {{
  const queuesOut = {{}};
  HUB_DATA.queues.forEach(q => {{
    const store = safeReadStorage(q.storage_key);
    const itemsOut = {{}};
    q.items.forEach(it => {{
      const entry = store[it.fn] || {{}};
      itemsOut[it.fn] = {{ food_label: it.cat, decision: entry.d || it.def || 'pending', reason: entry.r || it.reason || '' }};
    }});
    queuesOut[q.queue_id] = {{
      storage_key: q.storage_key,
      safe_save_schema: q.safe_save_schema,
      counts: computeQueueStats(q, store),
      decisions: itemsOut
    }};
  }});
  return {{ schema_version: 'stage2_25_hub_snapshot_v4', exported_at: new Date().toISOString(), queues: queuesOut }};
}}

function downloadJson(obj, filename) {{
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(obj, null, 2)], {{ type: 'application/json' }}));
  a.download = filename;
  a.click();
}}

function exportQueueSafeSave(queueId) {{
  const q = HUB_DATA.queues.find(x => x.queue_id === queueId);
  if (!q) return;
  downloadJson(buildQueueSafeSavePayload(q, safeReadStorage(q.storage_key)), `${{q.queue_id}}_safe_save.json`);
}}

function exportProgressSnapshot(prefix) {{
  const name = prefix ? `${{prefix}}_stage2_25_hub_snapshot.json` : 'stage2_25_master_hub_snapshot.json';
  downloadJson(buildSnapshotPayload(), name);
}}

function detectAndExtractImportEntries(payload, hubData) {{
  if (!payload || typeof payload !== 'object') throw new Error('Invalid JSON root object.');
  const VALID_DEC = new Set(['KEEP', 'FLAG', 'REJECT', 'pending']);
  const extracted = [];

  if (payload.queues && typeof payload.queues === 'object' && (
    payload.schema_version === 'stage2_25_hub_snapshot_v4' ||
    payload.schema_version === 'stage2_24_hub_snapshot_v3' ||
    payload.schema_version === 'stage2_20_hub_snapshot_v2' ||
    payload.schema_version === 'stage2_16_hub_snapshot_v1'
  )) {{
    Object.entries(payload.queues).forEach(([qid, qBody]) => {{
      const queue = hubData.queues.find(q => q.queue_id === qid);
      if (!queue || !qBody || typeof qBody.decisions !== 'object') return;
      const validFns = new Set(queue.items.map(i => i.fn));
      Object.entries(qBody.decisions).forEach(([fn, rec]) => {{
        if (!validFns.has(fn) || !rec || typeof rec !== 'object') return;
        const dec = String(rec.decision || 'pending');
        if (!VALID_DEC.has(dec)) throw new Error(`Invalid decision '${{dec}}' for ${{fn}}`);
        extracted.push({{ queue, fn, dec, reason: String(rec.reason || '') }});
      }});
    }});
    return extracted;
  }}

  const queue = hubData.queues.find(q => q.safe_save_schema === payload.schema_version);
  if (!queue || !payload.decisions || typeof payload.decisions !== 'object') {{
    throw new Error('Unrecognized or unsupported Safe-Save JSON schema_version.');
  }}
  const validFns = new Set(queue.items.map(i => i.fn));
  Object.entries(payload.decisions).forEach(([fn, rec]) => {{
    if (!validFns.has(fn) || !rec || typeof rec !== 'object') return;
    const dec = String(rec[queue.dec_field] || rec.decision || 'pending');
    if (!VALID_DEC.has(dec)) throw new Error(`Invalid decision '${{dec}}' for ${{fn}}`);
    const reason = String(rec[queue.reason_field] || rec.reason || '');
    extracted.push({{ queue, fn, dec, reason }});
  }});
  return extracted;
}}

function analyzeImportConflicts(entries, readerFn) {{
  const additions = [];
  const matches = [];
  const conflicts = [];
  const storesByKey = {{}};

  entries.forEach(item => {{
    const sk = item.queue.storage_key;
    if (!storesByKey[sk]) storesByKey[sk] = readerFn(sk);
    const baseItem = item.queue.items.find(x => x.fn === item.fn);
    const cur = storesByKey[sk][item.fn] || {{ d: (baseItem ? baseItem.def : 'pending'), r: (baseItem ? baseItem.reason : '') }};
    const curDec = String(cur.d || 'pending');
    const curReason = String(cur.r || '');

    if (curDec === item.dec && curReason === item.reason) {{
      matches.push(item);
    }} else if (curDec === 'pending' && item.dec !== 'pending') {{
      additions.push(item);
    }} else if (curDec === 'pending' && item.dec === 'pending' && item.reason !== '') {{
      additions.push(item);
    }} else if (curDec !== 'pending' && (item.dec !== curDec || (item.reason !== curReason && item.reason !== ''))) {{
      conflicts.push({{ ...item, existingDec: curDec, existingReason: curReason }});
    }} else {{
      matches.push(item);
    }}
  }});
  return {{ additions, matches, conflicts, totalEntries: entries.length }};
}}

function applySafeImport(analysis, allowOverwriteConflicts, readerFn, writerFn) {{
  const touched = {{}};
  const getStore = (sk) => {{
    if (!touched[sk]) touched[sk] = {{ ...readerFn(sk) }};
    return touched[sk];
  }};
  let appliedAdditions = 0;
  let appliedOverwrites = 0;
  let skippedConflicts = 0;

  analysis.additions.forEach(item => {{
    const s = getStore(item.queue.storage_key);
    s[item.fn] = {{ d: item.dec, r: item.reason, ts: Date.now() }};
    appliedAdditions++;
  }});

  analysis.conflicts.forEach(item => {{
    if (allowOverwriteConflicts) {{
      const s = getStore(item.queue.storage_key);
      s[item.fn] = {{ d: item.dec, r: item.reason, ts: Date.now() }};
      appliedOverwrites++;
    }} else {{
      skippedConflicts++;
    }}
  }});

  Object.entries(touched).forEach(([sk, obj]) => writerFn(sk, obj));
  return {{ appliedAdditions, appliedOverwrites, skippedConflicts }};
}}

function handleImportFileSelect(event) {{
  const file = event && event.target && event.target.files ? event.target.files[0] : null;
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {{
    try {{
      const payload = JSON.parse(String(reader.result || ''));
      const entries = detectAndExtractImportEntries(payload, HUB_DATA);
      const analysis = analyzeImportConflicts(entries, safeReadStorage);
      PENDING_IMPORT_ANALYSIS = analysis;

      const box = document.getElementById('importPreviewBox');
      const sumEl = document.getElementById('importSummaryText');
      const confEl = document.getElementById('importConflictBox');
      const chk = document.getElementById('confirmOverwriteChk');
      chk.checked = false;
      toggleForceBtn();
      box.style.display = 'block';
      sumEl.innerHTML = `<strong>File:</strong> ${{file.name}} | Parsed <strong>${{analysis.totalEntries}}</strong> entries: <strong>${{analysis.additions.length}}</strong> new additions, <strong>${{analysis.matches.length}}</strong> identical matches, <strong>${{analysis.conflicts.length}}</strong> conflicts.`;
      if (analysis.conflicts.length > 0) {{
        confEl.style.display = 'block';
        const sample = analysis.conflicts.slice(0, 12).map(c => `<li><code>[${{c.queue.stage}}] ${{c.fn}}</code>: existing=<strong>${{c.existingDec}}</strong> &rarr; incoming=<strong>${{c.dec}}</strong></li>`).join('');
        confEl.innerHTML = `<strong>WARNING — Conflicting Existing Decisions Detected (${{analysis.conflicts.length}}):</strong> Overwriting is blocked by default.<ul>${{sample}}</ul>`;
      }} else {{
        confEl.style.display = 'none';
        confEl.innerHTML = '';
      }}
    }} catch (err) {{
      PENDING_IMPORT_ANALYSIS = null;
      alert('Failed to validate Safe-Save JSON: ' + err.message);
    }}
  }};
  reader.readAsText(file, 'utf-8');
}}

function toggleForceBtn() {{
  const chk = document.getElementById('confirmOverwriteChk');
  const btn = document.getElementById('btnForceOverwrite');
  if (btn && chk) btn.disabled = !chk.checked;
}}

function confirmImport(allowOverwrite) {{
  if (!PENDING_IMPORT_ANALYSIS) return;
  if (allowOverwrite && !document.getElementById('confirmOverwriteChk').checked) return;
  const res = applySafeImport(PENDING_IMPORT_ANALYSIS, allowOverwrite, safeReadStorage, safeWriteStorage);
  PENDING_IMPORT_ANALYSIS = null;
  document.getElementById('importPreviewBox').style.display = 'none';
  document.getElementById('importJsonFile').value = '';
  refreshWorkspace();
  alert(`Import completed safely: ${{res.appliedAdditions}} added, ${{res.appliedOverwrites}} overwritten, ${{res.skippedConflicts}} conflicts preserved.`);
}}

function cancelImportPreview() {{
  PENDING_IMPORT_ANALYSIS = null;
  document.getElementById('importPreviewBox').style.display = 'none';
  document.getElementById('importJsonFile').value = '';
}}

if (typeof document !== 'undefined') {{
  seedReconciledToStorage();
  refreshWorkspace();
}}
</script>
</body>
</html>"""

    (OUT_DIR / "00_master_review_workspace_v4.html").write_text(hub_html, encoding="utf-8")
    print(f"STAGE2_25_HUB_V4_OK queues={len(queues)} net_keep={total_recon_keep} q_keep={total_q_keep} q_flag={total_q_flag} q_rej={total_q_rej} q_pend={total_q_pend}")


if __name__ == "__main__":
    main()
