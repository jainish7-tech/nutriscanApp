from __future__ import annotations

import csv
import html
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(r"J:\Nutriscan\ai_model\dataset\image_recognition_v1")
OUT_DIR = ROOT / "human_review_hub_v2"

COMBINED_CAT_CSV = ROOT / "readiness_audit_v1" / "combined_category_summary_v1.csv"
FLAG_CSV = ROOT / "flag_reconsideration_v1" / "flag_reconsideration_manifest_v1.csv"
SUPP_V2_CSV = ROOT / "supplemental_v2" / "human_review_supplemental_v2_v1.csv"
SUPP_V3_CSV = ROOT / "supplemental_v3" / "human_review_supplemental_v3_v1.csv"
SUPP_V4_CSV = ROOT / "supplemental_v4" / "human_review_supplemental_v4_v1.csv"
QUAL_42_CSV = ROOT / "metadata_and_quality_v1" / "quality_review_42_manifest_v1.csv"


def load_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def count_statuses(rows: list[dict[str, str]], status_col: str) -> dict[str, int]:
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


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cat_rows = load_csv(COMBINED_CAT_CSV)
    flag_rows = load_csv(FLAG_CSV)
    v2_rows = load_csv(SUPP_V2_CSV)
    v3_rows = load_csv(SUPP_V3_CSV)
    q42_rows = load_csv(QUAL_42_CSV)
    v4_rows = load_csv(SUPP_V4_CSV)

    queues = [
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
            "direct_href": "../supplemental_v2/visual_review/dal_v2_review_v1.html",
            "csv_href": "../supplemental_v2/human_review_supplemental_v2_v1.csv",
            "safe_save_schema": "stage2_15_supp_v2",
            "dec_field": "human_final_decision",
            "reason_field": "human_reason",
            "counts": count_statuses(v2_rows, "human_final_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("human_final_decision", "pending") or "pending"} for r in v2_rows],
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
            "counts": count_statuses(v3_rows, "human_final_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("human_final_decision", "pending") or "pending"} for r in v3_rows],
        },
        {
            "queue_id": "stage2_18_quality_review_42",
            "stage": "Stage 2.18",
            "title": "Soft-Flagged KEEP Quality Review",
            "kind": "Existing KEEP images with blur < 100 or min_dim < 224 px",
            "storage_key": "nutriscan_stage2_18_quality_v1",
            "dashboard_href": "../metadata_and_quality_v1/quality_review_42_enhanced_v1.html",
            "direct_href": "../metadata_and_quality_v1/quality_review_42_enhanced_v1.html",
            "csv_href": "../metadata_and_quality_v1/quality_review_42_manifest_v1.csv",
            "safe_save_schema": "stage2_18_quality_v1",
            "dec_field": "quality_review_decision",
            "reason_field": "quality_review_note",
            "counts": count_statuses(q42_rows, "quality_review_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("quality_review_decision", "pending") or "pending"} for r in q42_rows],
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
            "counts": count_statuses(v4_rows, "human_final_decision"),
            "items": [{"fn": r["filename"], "cat": r["food_label"], "def": r.get("human_final_decision", "pending") or "pending"} for r in v4_rows],
        },
    ]

    summary_csv_path = OUT_DIR / "workspace_queues_summary_v2.csv"
    with summary_csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "queue_id", "stage", "title", "kind", "storage_key", "safe_save_schema",
                "dashboard_href", "direct_href", "csv_href",
                "total_items", "pending_in_csv", "keep_in_csv", "flag_in_csv", "reject_in_csv",
            ],
        )
        w.writeheader()
        for q in queues:
            w.writerow({
                "queue_id": q["queue_id"],
                "stage": q["stage"],
                "title": q["title"],
                "kind": q["kind"],
                "storage_key": q["storage_key"],
                "safe_save_schema": q["safe_save_schema"],
                "dashboard_href": q["dashboard_href"],
                "direct_href": q["direct_href"],
                "csv_href": q["csv_href"],
                "total_items": q["counts"]["total"],
                "pending_in_csv": q["counts"]["pending"],
                "keep_in_csv": q["counts"]["KEEP"],
                "flag_in_csv": q["counts"]["FLAG"],
                "reject_in_csv": q["counts"]["REJECT"],
            })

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
            "v4_count": 0,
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
    for r in v4_rows:
        if r["food_label"] in cat_map:
            cat_map[r["food_label"]]["v4_count"] += 1
    for r in q42_rows:
        if r["food_label"] in cat_map:
            cat_map[r["food_label"]]["q42_count"] += 1

    ordered_cats = sorted(cat_map.values(), key=lambda x: x["priority_order"])
    cat_summary_csv = OUT_DIR / "workspace_category_shortages_v2.csv"
    with cat_summary_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ordered_cats[0].keys()))
        w.writeheader()
        w.writerows(ordered_cats)

    total_combined_keep = sum(c["combined_keep"] for c in ordered_cats)
    total_all_pending = sum(q["counts"]["pending"] for q in queues)

    queue_cards_html = []
    for q in queues:
        c = q["counts"]
        qid = html.escape(q["queue_id"])
        queue_cards_html.append(
            f'<div class="qcard" id="qcard_{qid}">'
            f'<div class="qtop"><span class="qstage">{html.escape(q["stage"])}</span><span class="qbadge" id="qbadge_{qid}">0% reviewed</span></div>'
            f'<h3>{html.escape(q["title"])}</h3>'
            f'<div class="qsub">{html.escape(q["kind"])}</div>'
            f'<div class="chips" id="qchips_{qid}">'
            f'<span class="chip k">KEEP: {c["KEEP"]}</span>'
            f'<span class="chip f">FLAG: {c["FLAG"]}</span>'
            f'<span class="chip r">REJECT: {c["REJECT"]}</span>'
            f'<span class="chip p">PENDING: {c["pending"]}</span>'
            f'</div>'
            f'<div class="pbar"><div class="pfill" id="pfill_{qid}" style="width:0%"></div></div>'
            f'<div class="qkey">Key: <code>{html.escape(q["storage_key"])}</code> | Schema: <code>{html.escape(q["safe_save_schema"])}</code></div>'
            f'<div class="qactions">'
            f'<a class="btn primary" href="{html.escape(q["dashboard_href"])}">Dashboard</a>'
            f'<a class="btn" href="{html.escape(q["direct_href"])}">Start Review</a>'
            f'<a class="btn" href="{html.escape(q["csv_href"])}">CSV</a>'
            f'<button type="button" class="btn" onclick="exportQueueSafeSave(\'{qid}\')">Safe Export</button>'
            f'</div></div>'
        )

    cat_rows_html = []
    for c in ordered_cats:
        cat = c["food_label"]
        comb = c["combined_keep"]
        alert_cls = "crit" if comb < 20 else ("warn" if comb < 25 else "ok")
        badge = "&lt; 20 CRITICAL" if comb < 20 else ("&lt; 25 BELOW MIN" if comb < 25 else "MIN 25 MET")

        flag_href = f"../flag_reconsideration_v1/visual_review/{'flag_priority_review_v1.html' if cat in {'dal','dabeli','naan','kathi_roll','kofta','biryani','pakora'} else 'flag_secondary_review_v1.html'}"
        flag_cell = f'<a href="{flag_href}">{c["flag_count"]} FLAG</a>' if c["flag_count"] else "0"
        v2_cell = f'<a href="../supplemental_v2/visual_review/{html.escape(cat)}_v2_review_v1.html">{c["v2_count"]} v2</a>' if c["v2_count"] else "0"
        v3_cell = f'<a href="../supplemental_v3/visual_review/{html.escape(cat)}_v3_review_v1.html">{c["v3_count"]} v3</a>' if c["v3_count"] else "0"
        v4_cell = f'<a href="../supplemental_v4/visual_review/{html.escape(cat)}_v4_review_v1.html">{c["v4_count"]} v4</a>' if c["v4_count"] else ("<a href=\"../supplemental_v4/visual_review/" + html.escape(cat) + "_v4_review_v1.html\">0 (doc)</a>" if cat == "dabeli" else "0")
        q42_cell = f'<a href="../metadata_and_quality_v1/quality_review_42_enhanced_v1.html">{c["q42_count"]} items</a>' if c["q42_count"] else "0"

        cat_rows_html.append(
            f'<tr data-cat="{html.escape(cat)}">'
            f'<td>{c["priority_order"]:02d}</td>'
            f'<td><strong>{html.escape(cat)}</strong></td>'
            f'<td>{c["original_keep"]} + {c["supplemental_keep"]} = <strong>{comb}</strong></td>'
            f'<td><span class="tag {alert_cls}">{badge}</span></td>'
            f'<td>{c["gap_to_25"]}</td>'
            f'<td>{c["gap_to_50"]}</td>'
            f'<td>{flag_cell}</td>'
            f'<td>{v2_cell}</td>'
            f'<td>{v3_cell}</td>'
            f'<td>{v4_cell}</td>'
            f'<td>{q42_cell}</td>'
            f'</tr>'
        )

    hub_payload = {
        "schema_version": "stage2_20_hub_snapshot_v2",
        "generated_at": datetime.now().astimezone().isoformat(),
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
<title>NutriScan Stage 2.20 Master Human Review Workspace (v2)</title>
<style>
  :root {{ --bg:#f4f7f5; --card:#ffffff; --ink:#17211b; --muted:#526158; --accent:#14532d; --border:#d5e0d8; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: var(--bg); color: var(--ink); }}
  header {{ background: linear-gradient(120deg, #0f5257, #166534); color: #fff; padding: 20px 24px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 21px; }}
  header p {{ margin: 0; font-size: 13px; opacity: 0.94; }}
  .wrap {{ max-width: 1420px; margin: 18px auto 52px auto; padding: 0 16px; }}
  .rules {{ background: #fffbeb; border: 1px solid #fcd34d; border-radius: 9px; padding: 12px 14px; font-size: 13px; color: #78350f; margin-bottom: 14px; line-height: 1.5; }}
  .topbar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; }}
  .btn {{ display: inline-block; padding: 8px 12px; border-radius: 7px; border: 1px solid #cbd5e1; background: #fff; color: #1e293b; text-decoration: none; font-size: 12.5px; font-weight: 700; cursor: pointer; }}
  .btn.primary {{ background: #14532d; color: #fff; border-color: #0f3f21; }}
  .btn.warn {{ background: #b45309; color: #fff; border-color: #92400e; }}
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
  .chip {{ font-size: 11.5px; font-weight: 800; padding: 3px 8px; border-radius: 6px; }}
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
  .two-col {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }}
  .info-box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; font-size: 12.5px; line-height: 1.5; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ padding: 8px 9px; border-bottom: 1px solid #e6ede8; text-align: left; white-space: nowrap; }}
  th {{ background: #e8f4ec; color: #14532d; }}
  td a {{ color: #0f766e; font-weight: 700; text-decoration: none; }}
  td a:hover {{ text-decoration: underline; }}
  .tag {{ font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 999px; }}
  .tag.crit {{ background: #fee2e2; color: #991b1b; }}
  .tag.warn {{ background: #fef3c7; color: #92400e; }}
  .tag.ok {{ background: #dcfce7; color: #166534; }}
  .conflict-box {{ border: 2px solid #dc2626; background: #fef2f2; color: #7f1d1d; border-radius: 8px; padding: 12px; margin-top: 10px; display: none; }}
  .preview-box {{ border: 1px solid #cbd5e1; background: #f8fafc; border-radius: 8px; padding: 12px; margin-top: 10px; display: none; font-size: 12.5px; }}
  @media (max-width: 720px) {{
    header {{ padding: 16px; }}
    header h1 {{ font-size: 18px; }}
    .qgrid {{ grid-template-columns: 1fr; }}
    .kpi-row {{ grid-template-columns: repeat(2, 1fr); }}
  }}
</style>
</head>
<body>
<header>
  <h1>NutriScan Stage 2.20 Master Human Review Workspace (v2)</h1>
  <p>Unified Safe-Save Hub: Stage 2.14 FLAG ({len(flag_rows)}) + Stage 2.15 Supp v2 ({len(v2_rows)}) + Stage 2.17 Supp v3 ({len(v3_rows)}) + Stage 2.18 Quality ({len(q42_rows)}) + Stage 2.21 Supp v4 ({len(v4_rows)}).</p>
</header>

<div class="wrap">
  <div class="rules">
    <strong>Human Authority &amp; Preservation Guarantee:</strong> Confirmed finalized baseline (<code>{total_combined_keep}</code> KEEP across 15 categories) is strictly preserved. No <code>PENDING</code>, <code>FLAG</code>, or <code>REJECT</code> item is ever auto-promoted. Browser reviews persist separately in their original <code>localStorage</code> keys and include conflict-protected JSON Safe-Save export/import below.
  </div>

  <div class="topbar">
    <button type="button" class="btn primary" onclick="refreshWorkspace()">Refresh Live Counts</button>
    <button type="button" class="btn" onclick="exportProgressSnapshot()">Export Consolidated Snapshot JSON</button>
    <a class="btn" href="workspace_queues_summary_v2.csv">Queues Summary CSV</a>
    <a class="btn" href="workspace_category_shortages_v2.csv">Category Shortages CSV</a>
    <a class="btn" href="../training_prep_v2/stage2_22_dataset_readiness_report_v1.txt">Stage 2.22 Readiness Report</a>
    <a class="btn" href="../stage2_8a_human_review_workflow_v1/visual_review/00_review_dashboard_v1.html">Stage 2.8B Historical (554)</a>
    <a class="btn" href="../supplemental_v1/visual_review/00_supplemental_dashboard_v1.html">Stage 2.11 Historical (211)</a>
  </div>

  <div class="kpi-row">
    <div class="kpi"><div class="lbl">Confirmed KEEP</div><div class="val">{total_combined_keep}</div><div class="sub">343 orig + 77 supp_v1</div></div>
    <div class="kpi"><div class="lbl">Live KEEP (Queues)</div><div class="val" id="kpiLiveKeep">0</div><div class="sub">Pending consolidation after review</div></div>
    <div class="kpi"><div class="lbl">Live FLAG (Queues)</div><div class="val" id="kpiLiveFlag">0</div><div class="sub">Flagged across active queues</div></div>
    <div class="kpi"><div class="lbl">Live REJECT (Queues)</div><div class="val" id="kpiLiveReject">0</div><div class="sub">Rejected across active queues</div></div>
    <div class="kpi"><div class="lbl">Live PENDING (Queues)</div><div class="val" id="kpiLivePending">{total_all_pending}</div><div class="sub" id="kpiTotalItems">Across {len(queues)} queues</div></div>
  </div>

  <div class="qgrid">
    {''.join(queue_cards_html)}
  </div>

  <div class="panel">
    <h2>Safe Export / Import With Conflict Detection &amp; Overwrite Protection</h2>
    <p style="font-size:13px;margin:0 0 10px 0;">
      Import any individual Safe-Save JSON (<code>stage2_14_flag_v1</code>, <code>stage2_15_supp_v2</code>, <code>stage2_17_supp_v3</code>, <code>stage2_18_quality_v1</code>, <code>stage2_21_supp_v4</code>) or Consolidated Hub Snapshot JSON. No decision is written until you inspect conflicts and choose a merge action.
    </p>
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
    <h2>Priority Shortage Tracker Across All 15 Food Categories</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Prio</th><th>Category</th><th>Confirmed KEEP</th><th>Status</th><th>Short to 25</th><th>Short to 50</th>
            <th>2.14 FLAG</th><th>2.15 v2</th><th>2.17 v3</th><th>2.21 v4</th><th>2.18 Quality</th>
          </tr>
        </thead>
        <tbody>
          {''.join(cat_rows_html)}
        </tbody>
      </table>
    </div>
  </div>

  <div class="panel">
    <h2>Image Quality &amp; Open-License Rules</h2>
    <div class="two-col">
      <div class="info-box">
        <strong>Image Quality &amp; Single-Dish Standards:</strong>
        <ul>
          <li>Minimum width &amp; height <code>&ge; 224 px</code>; readable natural photograph cleanly showing one target dish.</li>
          <li>Laplacian variance blur score <code>&lt; 100</code> triggers soft quality review (Stage 2.18 queue) — human visually confirms whether blurred images stay KEEP, FLAG, or REJECT.</li>
          <li>Strictly exclude multi-dish thalis, collages, illustrations, watermarks, text overlays, and lookalike cross-labeling (e.g., never label pav bhaji or generic burgers as dabeli).</li>
          <li>All candidates pass exact <code>SHA-256</code> and perceptual <code>dHash &gt; 6 bits</code> deduplication against all historical &amp; prior supplemental datasets.</li>
        </ul>
      </div>
      <div class="info-box">
        <strong>Licensing &amp; Commercial-Use Attribution Policy:</strong>
        <ul>
          <li>Allowed licenses ONLY: <code>CC0</code>, <code>PDM / Public Domain</code>, <code>CC BY</code> (all versions), <code>CC BY-SA</code> (all versions) with explicit <code>commercial_use_permitted = YES</code>.</li>
          <li>Forbidden: Non-Commercial (<code>NC</code>), No-Derivatives (<code>ND</code>), unverified Google scrapes, proprietary stock previews, and user uploads without explicit written consent.</li>
          <li>Every image stores original source URL, creator/photographer, license name, license URL, and attribution requirement.</li>
        </ul>
      </div>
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
  setTxt('kpiTotalItems', `${{grandTot}} total items across ${{HUB_DATA.queues.length}} queues`);
}}

function buildQueueSafeSavePayload(queue, storeObj) {{
  const decisions = {{}};
  queue.items.forEach(it => {{
    const st = storeObj[it.fn] || {{ d: 'pending', r: '' }};
    const dec = st.d || 'pending';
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
      itemsOut[it.fn] = {{ food_label: it.cat, decision: entry.d || it.def || 'pending', reason: entry.r || '' }};
    }});
    queuesOut[q.queue_id] = {{
      storage_key: q.storage_key,
      safe_save_schema: q.safe_save_schema,
      counts: computeQueueStats(q, store),
      decisions: itemsOut
    }};
  }});
  return {{ schema_version: 'stage2_20_hub_snapshot_v2', exported_at: new Date().toISOString(), queues: queuesOut }};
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
  const name = prefix ? `${{prefix}}_stage2_20_hub_snapshot.json` : 'stage2_20_master_hub_snapshot.json';
  downloadJson(buildSnapshotPayload(), name);
}}

function detectAndExtractImportEntries(payload, hubData) {{
  if (!payload || typeof payload !== 'object') throw new Error('Invalid JSON root object.');
  const VALID_DEC = new Set(['KEEP', 'FLAG', 'REJECT', 'pending']);
  const extracted = []; // {{ queue, fn, dec, reason }}

  if (payload.queues && typeof payload.queues === 'object' && (payload.schema_version === 'stage2_20_hub_snapshot_v2' || payload.schema_version === 'stage2_16_hub_snapshot_v1')) {{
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
    const cur = storesByKey[sk][item.fn] || {{ d: 'pending', r: '' }};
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
        confEl.innerHTML = `<strong>WARNING — Conflicting Existing Decisions Detected (${{analysis.conflicts.length}}):</strong> Overwriting is blocked by default to protect your previous work. Export a backup first or use <em>Merge Non-Conflicting Only</em>.<ul>${{sample}}</ul>`;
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
  refreshWorkspace();
}}
</script>
</body>
</html>"""

    (OUT_DIR / "00_master_review_workspace_v2.html").write_text(hub_html, encoding="utf-8")
    print(f"STAGE2_20_HUB_V2_OK queues={len(queues)} total_pending={total_all_pending}")


if __name__ == "__main__":
    main()
