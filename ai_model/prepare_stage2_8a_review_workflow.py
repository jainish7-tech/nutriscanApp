from __future__ import annotations

import csv
import hashlib
import html
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"
SHEETS_26_DIR = REPORTS_DIR / "contact_sheets_stage2_6_v2"
SHEETS_27_DIR = REPORTS_DIR / "contact_sheets_stage2_7_v1"

IN_DABELI_CSV = REPORTS_DIR / "dabeli_human_decisions_v1.csv"
IN_REMAINING_CSV = REPORTS_DIR / "remaining_14_categories_human_decisions_v1.csv"
IN_MANIFEST_CSV = DATASET_DIR / "manifests" / "dataset_manifest_v1.csv"

OUT_WORKFLOW_DIR = REPORTS_DIR / "stage2_8a_human_review_workflow_v1"
OUT_WORKSHEETS_DIR = OUT_WORKFLOW_DIR / "worksheets"
OUT_PROGRESS_DIR = OUT_WORKFLOW_DIR / "progress"
OUT_VISUAL_DIR = OUT_WORKFLOW_DIR / "visual_review"

OUT_ALL_554_CSV = OUT_WORKSHEETS_DIR / "00_all_554_working_review_v1.csv"
OUT_PROGRESS_CSV = OUT_PROGRESS_DIR / "category_wise_progress_v1.csv"
OUT_PROGRESS_TXT = OUT_PROGRESS_DIR / "stage2_8a_category_progress_report_v1.txt"
OUT_WORKFLOW_REPORT_TXT = REPORTS_DIR / "stage2_8a_human_review_workflow_report_v1.txt"

# Suggested review priority order (1..15)
PRIORITY_ORDER = [
    "dabeli",
    "dal",
    "naan",
    "biryani",
    "kofta",
    "pakora",
    "pani_puri",
    "paneer_dish",
    "kathi_roll",
    "chole_bhature",
    "dhokla",
    "dosa",
    "jalebi",
    "pav_bhaji",
    "vada_pav",
]

PROTECTED_BASELINE_HASHES = {
    BASE_DIR / "models" / "nova_model.joblib": "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    BASE_DIR / "dataset" / "nova_training_data.csv": "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv": "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def collect_immutable_snapshot() -> dict[Path, str]:
    targets = [
        IN_DABELI_CSV,
        IN_REMAINING_CSV,
        IN_MANIFEST_CSV,
        REPORTS_DIR / "master_human_review_checklist_v1.csv",
        REPORTS_DIR / "dabeli_human_review_v4_final_decisions.csv",
        DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv",
        DATASET_DIR / "raw" / "dabeli.zip",
    ]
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


def resolve_contact_sheet(food_label: str, rec: str) -> str:
    if food_label == "dabeli":
        name = f"dabeli_{rec.lower()}_review.jpg"
        p = SHEETS_26_DIR / name
        if not p.exists():
            raise FileNotFoundError(f"Missing Dabeli sheet: {p}")
        return f"reports/contact_sheets_stage2_6_v2/{name}"
    name = f"{food_label}_{rec.lower()}_review.jpg"
    p = SHEETS_27_DIR / name
    if not p.exists():
        raise FileNotFoundError(f"Missing Stage 2.7 sheet: {p}")
    return f"reports/contact_sheets_stage2_7_v1/{name}"


def render_category_html(
    prio_idx: int,
    cat: str,
    rows: list[dict[str, str]],
    csv_filename: str,
    sheet_links: list[tuple[str, str]],
) -> str:
    cards_html: list[str] = []
    for r in rows:
        rec = r["antigravity_recommendation"]
        badge_cls = {"KEEP": "badge-keep", "FLAG": "badge-flag", "REJECT": "badge-reject"}[rec]
        img_rel_from_html = "../../../" + r["relative_image_path"].replace("\\", "/")
        cards_html.append(
            f"""
        <div class="card" data-filename="{html.escape(r['filename'])}">
          <div class="thumb-wrap">
            <a href="{html.escape(img_rel_from_html)}" target="_blank" title="Open full-resolution image">
              <img src="{html.escape(img_rel_from_html)}" alt="{html.escape(r['filename'])}" loading="lazy" />
            </a>
          </div>
          <div class="card-body">
            <div class="card-top">
              <span class="num">#{html.escape(r['review_order'])}</span>
              <span class="fn">{html.escape(r['filename'])}</span>
              <span class="badge {badge_cls}">Rec: {html.escape(rec)}</span>
            </div>
            <p class="reason"><strong>Antigravity Reason:</strong> {html.escape(r['recommendation_reason'])}</p>
            <p class="meta">Path: <code>{html.escape(r['original_image_path'])}</code> | License: {html.escape(r['license'])} | Author: {html.escape(r['creator_or_attribution'])}</p>
            <div class="controls">
              <label>Human Final Decision:
                <select class="decision-select" data-fn="{html.escape(r['filename'])}">
                  <option value="pending" selected>pending (unreviewed)</option>
                  <option value="KEEP">KEEP</option>
                  <option value="FLAG">FLAG</option>
                  <option value="REJECT">REJECT</option>
                </select>
              </label>
              <label>Human Reason:
                <input type="text" class="reason-input" data-fn="{html.escape(r['filename'])}" placeholder="Optional reason / override note" value="" />
              </label>
            </div>
          </div>
        </div>"""
        )

    sheets_nav = " | ".join(
        f'<a href="../../{html.escape(rel_from_reports)}" target="_blank">{html.escape(label)}</a>'
        for label, rel_from_reports in sheet_links
    )

    import json
    rows_json = json.dumps(rows, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>NutriScan Stage 2.8A — {prio_idx:02d} {html.escape(cat)}</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f5f8f6; color: #1b2420; }}
  header {{ background: #166534; color: #fff; padding: 18px 28px; position: sticky; top: 0; z-index: 10; box-shadow: 0 2px 6px rgba(0,0,0,0.12); }}
  header h1 {{ margin: 0 0 6px 0; font-size: 22px; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; font-size: 14px; }}
  .toolbar a {{ color: #dcfce7; text-decoration: underline; }}
  .btn {{ background: #ffffff; color: #166534; border: none; padding: 8px 14px; border-radius: 6px; font-weight: 700; cursor: pointer; }}
  .btn:hover {{ background: #dcfce7; }}
  .stats {{ background: rgba(255,255,255,0.14); padding: 6px 12px; border-radius: 6px; }}
  .container {{ max-width: 1500px; margin: 22px auto; padding: 0 20px 40px 20px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 18px; }}
  .card {{ background: #fff; border: 1px solid #d4dfd7; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
  .thumb-wrap {{ background: #eef2ef; height: 290px; display: flex; align-items: center; justify-content: center; overflow: hidden; }}
  .thumb-wrap img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
  .card-body {{ padding: 14px; display: flex; flex-direction: column; gap: 8px; flex: 1; }}
  .card-top {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .num {{ font-weight: 700; color: #166534; font-size: 16px; }}
  .fn {{ font-weight: 700; font-size: 15px; flex: 1; }}
  .badge {{ padding: 3px 9px; border-radius: 99px; font-size: 12px; font-weight: 700; }}
  .badge-keep {{ background: #dcfce7; color: #166534; }}
  .badge-flag {{ background: #fef3c7; color: #92400e; }}
  .badge-reject {{ background: #fee2e2; color: #991b1b; }}
  .reason {{ margin: 0; font-size: 13px; line-height: 1.4; }}
  .meta {{ margin: 0; font-size: 11px; color: #5b6760; word-break: break-all; }}
  .controls {{ margin-top: auto; padding-top: 8px; border-top: 1px solid #e6ede8; display: flex; flex-direction: column; gap: 6px; font-size: 13px; }}
  .controls label {{ display: flex; flex-direction: column; gap: 3px; font-weight: 600; }}
  select, input[type=text] {{ padding: 6px 8px; border: 1px solid #b8c7bd; border-radius: 5px; font-size: 13px; }}
</style>
</head>
<body>
<header>
  <h1>Stage 2.8A Visual Review — #{prio_idx:02d} {html.escape(cat)} ({len(rows)} Images)</h1>
  <div class="toolbar">
    <a href="00_review_dashboard_v1.html">← All 15 Categories Dashboard</a>
    <span>| Contact Sheets: {sheets_nav}</span>
    <span class="stats" id="progressStats">Confirmed: 0 / {len(rows)} | Pending: {len(rows)}</span>
    <button class="btn" onclick="exportCsv()">Download Updated {html.escape(csv_filename)}</button>
  </div>
</header>
<div class="container">
  <p><strong>Instructions:</strong> Recommendations are NOT pre-applied. Select your independent decision (<code>KEEP</code>, <code>FLAG</code>, or <code>REJECT</code>) for each image, add optional notes, then download the updated Excel-ready CSV into <code>worksheets/{html.escape(csv_filename)}</code>.</p>
  <div class="grid">
    {''.join(cards_html)}
  </div>
</div>
<script>
const BASE_ROWS = {rows_json};
function updateStats() {{
  const selects = document.querySelectorAll('.decision-select');
  let reviewed = 0;
  selects.forEach(s => {{ if (s.value !== 'pending') reviewed++; }});
  const total = selects.length;
  document.getElementById('progressStats').textContent = `Confirmed: ${{reviewed}} / ${{total}} | Pending: ${{total - reviewed}}`;
}}
document.querySelectorAll('.decision-select').forEach(s => s.addEventListener('change', updateStats));

function csvEscape(v) {{
  const str = String(v ?? '');
  if (str.includes(',') || str.includes('"') || str.includes('\\n')) {{
    return '"' + str.replace(/"/g, '""') + '"';
  }}
  return str;
}}

function exportCsv() {{
  const decMap = {{}};
  const reasonMap = {{}};
  document.querySelectorAll('.decision-select').forEach(s => {{ decMap[s.dataset.fn] = s.value; }});
  document.querySelectorAll('.reason-input').forEach(i => {{ reasonMap[i.dataset.fn] = i.value.trim(); }});
  const cols = Object.keys(BASE_ROWS[0]);
  const lines = [cols.map(csvEscape).join(',')];
  BASE_ROWS.forEach(r => {{
    const copy = {{...r}};
    const dec = decMap[r.filename] || 'pending';
    copy.human_final_decision = dec;
    copy.human_reason = reasonMap[r.filename] || '';
    copy.reviewer_status = (dec === 'pending') ? 'pending' : 'confirmed';
    lines.push(cols.map(c => csvEscape(copy[c])).join(','));
  }});
  const blob = new Blob(['\\ufeff' + lines.join('\\r\\n')], {{ type: 'text/csv;charset=utf-8;' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = '{html.escape(csv_filename)}';
  a.click();
}}
</script>
</body>
</html>
"""


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    d_rows = read_csv_rows(IN_DABELI_CSV)
    r_rows = read_csv_rows(IN_REMAINING_CSV)
    m_rows = read_csv_rows(IN_MANIFEST_CSV)

    # Verify inputs are still unmodified/pending
    assert len(d_rows) == 48, f"Expected 48 Dabeli rows, got {len(d_rows)}"
    assert len(r_rows) == 506, f"Expected 506 remaining rows, got {len(r_rows)}"
    assert all(r["human_final_decision"] == "pending" for r in d_rows + r_rows)
    assert all(r["reviewer_status"] == "pending" for r in d_rows + r_rows)

    man_by_fn = {Path(r["reviewed_relative_path"]).name: r for r in m_rows}

    # Unify all 554 records keyed by category
    by_cat: dict[str, list[dict[str, str]]] = defaultdict(list)

    for r in d_rows:
        fn = r["filename"]
        img_rel = r["image_path"]
        img_abs = DATASET_DIR / img_rel
        if not img_abs.exists():
            raise FileNotFoundError(f"Missing image: {img_abs}")
        with Image.open(img_abs) as im:
            im.verify()
        auth = man_by_fn[fn]
        by_cat["dabeli"].append(
            {
                "food_label": "dabeli",
                "filename": fn,
                "original_image_path": str(img_abs),
                "relative_image_path": img_rel,
                "contact_sheet_path": resolve_contact_sheet("dabeli", r["inspection_recommendation"]),
                "antigravity_recommendation": r["inspection_recommendation"],
                "recommendation_reason": r["inspection_reason"],
                "human_final_decision": "pending",
                "human_reason": "",
                "reviewer_status": "pending",
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
                "sha256": auth["sha256"],
            }
        )

    for r in r_rows:
        cat = r["food_label"]
        fn = r["filename"]
        img_rel = r["image_path"]
        img_abs = DATASET_DIR / img_rel
        if not img_abs.exists():
            raise FileNotFoundError(f"Missing image: {img_abs}")
        with Image.open(img_abs) as im:
            im.verify()
        by_cat[cat].append(
            {
                "food_label": cat,
                "filename": fn,
                "original_image_path": str(img_abs),
                "relative_image_path": img_rel,
                "contact_sheet_path": resolve_contact_sheet(cat, r["inspection_recommendation"]),
                "antigravity_recommendation": r["inspection_recommendation"],
                "recommendation_reason": r["inspection_reason"],
                "human_final_decision": "pending",
                "human_reason": "",
                "reviewer_status": "pending",
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
                "sha256": r["sha256"],
            }
        )

    assert set(by_cat.keys()) == set(PRIORITY_ORDER), f"Categories mismatch: {set(by_cat.keys())}"

    OUT_WORKSHEETS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_VISUAL_DIR.mkdir(parents=True, exist_ok=True)

    worksheet_cols = [
        "priority_order",
        "review_order",
        "food_label",
        "filename",
        "original_image_path",
        "relative_image_path",
        "contact_sheet_path",
        "antigravity_recommendation",
        "recommendation_reason",
        "human_final_decision",
        "human_reason",
        "reviewer_status",
        "original_source_url",
        "creator_or_attribution",
        "license",
        "sha256",
    ]

    all_554_rows: list[dict[str, str]] = []
    progress_rows: list[dict[str, str]] = []
    dashboard_rows_html: list[str] = []
    created_files: list[Path] = []

    for prio_idx, cat in enumerate(PRIORITY_ORDER, start=1):
        cat_list = by_cat[cat]
        cat_rows_formatted: list[dict[str, str]] = []
        for idx, item in enumerate(cat_list, start=1):
            row = {
                "priority_order": f"{prio_idx:02d}",
                "review_order": f"{idx:02d}",
                **item,
            }
            cat_rows_formatted.append(row)
            all_554_rows.append(row)

        cat_csv_name = f"{prio_idx:02d}_{cat}_review_v1.csv"
        cat_csv_path = OUT_WORKSHEETS_DIR / cat_csv_name
        with cat_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=worksheet_cols)
            writer.writeheader()
            writer.writerows(cat_rows_formatted)
        created_files.append(cat_csv_path)

        rec_c = Counter(x["antigravity_recommendation"] for x in cat_rows_formatted)
        sheet_links: list[tuple[str, str]] = []
        for grp in ("KEEP", "FLAG", "REJECT"):
            if rec_c[grp] > 0:
                if cat == "dabeli":
                    rel_rep = f"contact_sheets_stage2_6_v2/dabeli_{grp.lower()}_review.jpg"
                else:
                    rel_rep = f"contact_sheets_stage2_7_v1/{cat}_{grp.lower()}_review.jpg"
                sheet_links.append((f"{grp} ({rec_c[grp]})", rel_rep))
        if cat == "dabeli":
            sheet_links.append(("0019 Detail Copy", "contact_sheets_stage2_6_v2/dabeli_0019_detail.jpg"))

        html_name = f"{prio_idx:02d}_{cat}_visual_review_v1.html"
        html_path = OUT_VISUAL_DIR / html_name
        html_path.write_text(
            render_category_html(prio_idx, cat, cat_rows_formatted, cat_csv_name, sheet_links),
            encoding="utf-8",
        )
        created_files.append(html_path)

        prog_row = {
            "priority_order": f"{prio_idx:02d}",
            "food_label": cat,
            "total_images": str(len(cat_rows_formatted)),
            "rec_keep": str(rec_c["KEEP"]),
            "rec_flag": str(rec_c["FLAG"]),
            "rec_reject": str(rec_c["REJECT"]),
            "reviewed_count": "0",
            "pending_count": str(len(cat_rows_formatted)),
            "confirmed_keep": "0",
            "confirmed_flag": "0",
            "confirmed_reject": "0",
            "percent_complete": "0.0%",
            "worksheet_csv": f"worksheets/{cat_csv_name}",
            "visual_review_html": f"visual_review/{html_name}",
        }
        progress_rows.append(prog_row)

        sheets_td = " | ".join(
            f'<a href="../../{html.escape(rel_rep)}" target="_blank">{html.escape(lbl)}</a>'
            for lbl, rel_rep in sheet_links
        )
        dashboard_rows_html.append(
            f"<tr><td>{prio_idx:02d}</td><td><strong>{html.escape(cat)}</strong></td>"
            f"<td>{len(cat_rows_formatted)}</td><td>{rec_c['KEEP']}</td><td>{rec_c['FLAG']}</td><td>{rec_c['REJECT']}</td>"
            f"<td>0 / {len(cat_rows_formatted)} (0.0%)</td>"
            f'<td><a href="{html.escape(html_name)}">Open Visual Review</a></td>'
            f'<td><a href="../worksheets/{html.escape(cat_csv_name)}">{html.escape(cat_csv_name)}</a></td>'
            f"<td>{sheets_td}</td></tr>"
        )

    # Combined 554-record working copy
    with OUT_ALL_554_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=worksheet_cols)
        writer.writeheader()
        writer.writerows(all_554_rows)
    created_files.append(OUT_ALL_554_CSV)

    # Progress CSV
    prog_cols = list(progress_rows[0].keys())
    with OUT_PROGRESS_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=prog_cols)
        writer.writeheader()
        writer.writerows(progress_rows)
    created_files.append(OUT_PROGRESS_CSV)

    # Dashboard HTML
    dash_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>NutriScan Stage 2.8A — Human Review Dashboard (554 Images)</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f5f8f6; color: #1b2420; }}
  header {{ background: #166534; color: #fff; padding: 20px 28px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 24px; }}
  .container {{ max-width: 1400px; margin: 24px auto; padding: 0 20px 40px 20px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d4dfd7; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e5ede7; text-align: left; font-size: 13px; }}
  th {{ background: #e8f4ec; color: #14532d; }}
  tr:hover {{ background: #f8fbf9; }}
  a {{ color: #15803d; font-weight: 600; }}
</style>
</head>
<body>
<header>
  <h1>NutriScan Stage 2.8A — Category-wise Human Review Dashboard (15 Categories, 554 Images)</h1>
  <div>Suggested priority order (#01 Dabeli → #15 Vada Pav) | All human decisions initialized PENDING | Existing CSVs & images preserved</div>
</header>
<div class="container">
  <p>Open any category's visual review page to inspect full-resolution images alongside Antigravity's recommendations, or edit the Excel-ready CSV directly in <code>worksheets/</code>.</p>
  <table>
    <thead>
      <tr>
        <th>Order</th><th>Category</th><th>Total</th><th>Rec KEEP</th><th>Rec FLAG</th><th>Rec REJECT</th>
        <th>Human Progress</th><th>Visual Review Page</th><th>Excel CSV Worksheet</th><th>Contact Sheets</th>
      </tr>
    </thead>
    <tbody>
      {''.join(dashboard_rows_html)}
    </tbody>
  </table>
</div>
</body>
</html>
"""
    dash_path = OUT_VISUAL_DIR / "00_review_dashboard_v1.html"
    dash_path.write_text(dash_html, encoding="utf-8")
    created_files.append(dash_path)

    # Category-wise progress report TXT
    total_rec = Counter(r["antigravity_recommendation"] for r in all_554_rows)
    prog_txt_lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.8A: Category-Wise Review Progress Report (v1)",
        "================================================================================",
        "",
        f"- Total unique image records : {len(all_554_rows)} (across 15 categories)",
        f"- Antigravity recommendations: KEEP={total_rec['KEEP']}, FLAG={total_rec['FLAG']}, REJECT={total_rec['REJECT']}",
        f"- Human reviewed count       : 0 / {len(all_554_rows)} (0.0%)",
        f"- Human pending count        : {len(all_554_rows)} / {len(all_554_rows)} (100.0%)",
        "",
        "Priority | Category         | Total | Rec KEEP | Rec FLAG | Rec REJECT | Reviewed | Pending | Progress",
        "---------+------------------+-------+----------+----------+------------+----------+---------+---------",
    ]
    for pr in progress_rows:
        prog_txt_lines.append(
            f"   {pr['priority_order']}    | {pr['food_label']:16s} | {int(pr['total_images']):5d} | "
            f"{int(pr['rec_keep']):8d} | {int(pr['rec_flag']):8d} | {int(pr['rec_reject']):10d} | "
            f"{int(pr['reviewed_count']):8d} | {int(pr['pending_count']):7d} | {pr['percent_complete']:>7s}"
        )
    prog_txt_lines.append("")
    OUT_PROGRESS_TXT.write_text("\n".join(prog_txt_lines), encoding="utf-8")
    created_files.append(OUT_PROGRESS_TXT)

    # Validation checks on all created CSVs
    assert len(all_554_rows) == 554
    assert len({r["filename"] for r in all_554_rows}) == 554
    assert len({r["original_image_path"] for r in all_554_rows}) == 554
    assert all(r["human_final_decision"] == "pending" for r in all_554_rows)
    assert all(r["reviewer_status"] == "pending" for r in all_554_rows)

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    # Master workflow report
    wf_lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.8A: Category-Wise Human Review Workflow Report (v1)",
        "================================================================================",
        "",
        "1. PRESERVED SOURCE FILES (VERIFIED UNCHANGED BY SHA-256)",
        "----------------------------------------------------------",
        f"- {IN_DABELI_CSV} (48 rows, all pending)",
        f"- {IN_REMAINING_CSV} (506 rows, all pending)",
        f"- {REPORTS_DIR / 'master_human_review_checklist_v1.csv'} (553 rows)",
        f"- models/nova_model.joblib                         : {after_snapshot[BASE_DIR / 'models' / 'nova_model.joblib']}",
        f"- dataset/nova_training_data.csv                   : {after_snapshot[BASE_DIR / 'dataset' / 'nova_training_data.csv']}",
        f"- dataset/processed/nutriscan_indian_food_db_v3    : {after_snapshot[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']}",
        "",
        "2. WORKFLOW DIRECTORY STRUCTURE & FILES CREATED",
        "-----------------------------------------------",
        f"- Workflow root         : {OUT_WORKFLOW_DIR}",
        f"- Excel CSV worksheets  : {OUT_WORKSHEETS_DIR} (15 per-category CSVs + 00_all_554_working_review_v1.csv)",
        f"- Visual HTML dashboard : {dash_path} (+ 15 per-category visual review HTML pages)",
        f"- Progress CSV & report : {OUT_PROGRESS_CSV}, {OUT_PROGRESS_TXT}",
        "",
        "3. SUGGESTED REVIEW PRIORITY ORDER (15 CATEGORIES, 554 IMAGES)",
        "--------------------------------------------------------------",
    ]
    for pr in progress_rows:
        wf_lines.append(
            f"  #{pr['priority_order']} {pr['food_label']:14s} | Total={int(pr['total_images']):2d} "
            f"(Rec KEEP={int(pr['rec_keep']):2d}, FLAG={int(pr['rec_flag']):2d}, REJECT={int(pr['rec_reject']):2d}) | "
            f"CSV={pr['worksheet_csv']} | HTML={pr['visual_review_html']}"
        )

    wf_lines.extend(
        [
            "",
            "4. VALIDATION RESULTS (ALL PASS)",
            "--------------------------------",
            "- Unique image records            : 554 (48 Dabeli + 506 remaining 14 categories; 0 duplicates)",
            "- Missing / unreadable images     : 0 (all 554 images verified on disk)",
            "- Auto-converted decisions        : 0 (all 554 human_final_decision & reviewer_status remain pending)",
            "- Prior CSVs / metadata / hashes  : 100% unchanged",
            "",
        ]
    )
    OUT_WORKFLOW_REPORT_TXT.write_text("\n".join(wf_lines), encoding="utf-8")

    print(f"Created workflow under {OUT_WORKFLOW_DIR} ({len(created_files)} files)")
    print(f"Wrote {OUT_WORKFLOW_REPORT_TXT}")
    print(f"Combined 554 recommendations: {dict(total_rec)} | Human pending: {len(all_554_rows)}")
    print("STAGE2_8A_WORKFLOW_OK")


if __name__ == "__main__":
    main()
