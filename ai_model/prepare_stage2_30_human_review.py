from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

from audit_and_split_food_images_v1 import compute_blur_score
from collect_stage2_26_expanded import OUT_S226_MANIFEST_CSV
from collect_stage2_27_acquisition import S227_CKPT_DIR
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_30_human_review"
SHEETS_DIR = OUT_DIR / "contact_sheets"
OUT_REVIEW_CSV = OUT_DIR / "stage2_30_priority_review_queue.csv"
OUT_SUMMARY_MD = OUT_DIR / "stage2_30_review_summary.md"

PRIORITY_CLASSES = ["dal", "kofta", "kathi_roll", "vada_pav", "dabeli"]
BATCH_SIZE = 12  # 4 cols x 3 rows per contact sheet

S29_INTEGRITY_CSV = DATASET_DIR / "stage2_29_training_readiness" / "stage2_29_image_integrity_report.csv"
S29_LICENSE_CSV = DATASET_DIR / "stage2_29_training_readiness" / "stage2_29_license_provenance_report.csv"
RECON_QUEUE_CSV = DATASET_DIR / "reconciled_stage2_25_v1" / "reconciled_queue_decisions_v1.csv"
FLAG_214_CSV = DATASET_DIR / "flag_reconsideration_v1" / "flag_reconsideration_manifest_v1.csv"
V5_HUMAN_CSV = DATASET_DIR / "supplemental_v5" / "human_review_supplemental_v5_v1.csv"
API_V1_MANIFEST_CSV = DATASET_DIR / "supplemental_dataset_api_v1" / "candidate_image_manifest_v1.csv"

MIXED_DISH_HINT_RE = re.compile(
    r"\b(?:thali|platter|combo|meal|feast|buffet|spread|bent?o|with\s+rice|with\s+roti|with\s+naan|chawal|served\s+with|assorted)\b",
    re.I,
)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\consola.ttf",
    ]:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_manifest_index() -> dict[tuple[str, str], dict[str, str]]:
    """Map (stage_pool, filename) to exact original manifest record & path."""
    idx: dict[tuple[str, str], dict[str, str]] = {}

    # Stage 2.25 reconciled queue metadata
    recon_by_qfn = {(r["queue_id"], r["filename"]): r for r in read_csv_rows(RECON_QUEUE_CSV)}
    for r in read_csv_rows(FLAG_214_CSV):
        fn = r["filename"]
        rec_q = recon_by_qfn.get(("stage2_14_flag_reconsideration", fn), {})
        idx[("stage2_14_flag_reconsideration", fn)] = {
            "manifest_source": str(FLAG_214_CSV),
            "record_id": r.get("image_id") or r.get("record_id") or fn,
            "local_path": r.get("original_image_path") or r.get("local_image_path") or "",
            "title": r.get("original_title") or fn,
            "reason": rec_q.get("reconciled_reason") or r.get("reconsideration_reason") or r.get("flag_reason") or "",
        }
    for r in read_csv_rows(V5_HUMAN_CSV):
        fn = r["filename"]
        rec_q = recon_by_qfn.get(("stage2_23_supplemental_v5", fn), {})
        idx[("stage2_23_supplemental_v5", fn)] = {
            "manifest_source": str(V5_HUMAN_CSV),
            "record_id": r.get("candidate_id") or r.get("image_id") or r.get("record_id") or rec_q.get("record_id") or fn,
            "local_path": r.get("local_image_path") or r.get("image_path") or "",
            "title": r.get("original_commons_filename") or r.get("original_title") or fn,
            "reason": rec_q.get("reconciled_reason") or r.get("human_reason") or r.get("suggested_review_reason") or "",
        }

    # Stage 2.26
    for r in read_csv_rows(OUT_S226_MANIFEST_CSV):
        fn = r["filename"]
        idx[("stage2_26_pending", fn)] = {
            "manifest_source": str(OUT_S226_MANIFEST_CSV),
            "record_id": r["candidate_id"],
            "local_path": r["local_image_path"],
            "title": r.get("original_title") or fn,
            "reason": "",
        }

    # Stage 2.27 checkpoints
    for ck in sorted(S227_CKPT_DIR.glob("*.json")):
        ckd = json.loads(ck.read_text(encoding="utf-8"))
        for r in ckd.get("manifest_rows", []):
            fn = r["filename"]
            idx[("stage2_27_pending", fn)] = {
                "manifest_source": str(ck),
                "record_id": r["candidate_id"],
                "local_path": r["local_image_path"],
                "title": r.get("original_title") or fn,
                "reason": "",
            }

    # Stage 2.28 api_v1
    for r in read_csv_rows(API_V1_MANIFEST_CSV):
        fn = r["filename"]
        idx[("supplemental_dataset_api_v1_pending", fn)] = {
            "manifest_source": str(API_V1_MANIFEST_CSV),
            "record_id": r["candidate_id"],
            "local_path": r["local_image_path"],
            "title": r.get("original_title") or fn,
            "reason": "",
        }

    return idx


def render_contact_sheet(food_label: str, batch_idx: int, total_batches: int, items: list[dict], out_path: Path) -> None:
    cols = 4
    rows = 3
    tile_w = 430
    tile_h = 395
    margin = 20
    header_h = 68
    canvas_w = margin * 2 + cols * tile_w + (cols - 1) * 14
    actual_rows = max(1, (len(items) + cols - 1) // cols)
    canvas_h = header_h + margin + actual_rows * tile_h + (actual_rows - 1) * 14 + margin

    canvas = Image.new("RGB", (canvas_w, canvas_h), (245, 247, 250))
    draw = ImageDraw.Draw(canvas)

    f_title = load_font(22)
    f_sub = load_font(14)
    f_id = load_font(13)
    f_small = load_font(11)

    draw.rectangle([0, 0, canvas_w, header_h], fill=(24, 34, 48))
    draw.text(
        (margin, 12),
        f"NutriScan Stage 2.30 Review  |  Class: {food_label}  |  Batch {batch_idx}/{total_batches} ({len(items)} images)",
        fill=(255, 255, 255),
        font=f_title,
    )
    draw.text(
        (margin, 42),
        "Instructions: Inspect each tile, then fill `review_decision` (KEEP / FLAG / REJECT) and `reviewer_notes` in stage2_30_priority_review_queue.csv",
        fill=(185, 205, 225),
        font=f_sub,
    )

    for i, item in enumerate(items):
        r_idx = i // cols
        c_idx = i % cols
        x0 = margin + c_idx * (tile_w + 14)
        y0 = header_h + margin + r_idx * (tile_h + 14)
        x1 = x0 + tile_w
        y1 = y0 + tile_h

        is_flag = item["current_human_decision"] == "FLAG"
        has_warn = item["quality_and_license_flags"] != "NONE"
        border_col = (210, 90, 20) if is_flag else ((195, 130, 20) if has_warn else (195, 204, 214))
        draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255), outline=border_col, width=3 if is_flag or has_warn else 1)

        # Top badge bar
        bar_col = (215, 100, 20) if is_flag else (37, 99, 235)
        draw.rectangle([x0, y0, x1, y0 + 28], fill=bar_col)
        slot_lbl = item["contact_sheet_slot"].split()[-1]
        top_txt = f"{slot_lbl}  [{item['current_human_decision'].upper()}]  ID: {item['image_id']}"
        draw.text((x0 + 8, y0 + 6), top_txt[:48], fill=(255, 255, 255), font=f_id)

        # Image thumbnail box
        thumb_box_w = tile_w - 16
        thumb_box_h = 232
        tx0 = x0 + 8
        ty0 = y0 + 34
        draw.rectangle([tx0, ty0, tx0 + thumb_box_w, ty0 + thumb_box_h], fill=(235, 238, 242))
        with Image.open(item["local_image_path"]) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((thumb_box_w, thumb_box_h), Image.Resampling.LANCZOS)
            px = tx0 + (thumb_box_w - rgb.width) // 2
            py = ty0 + (thumb_box_h - rgb.height) // 2
            canvas.paste(rgb, (px, py))

        # Text metadata lines
        ly = ty0 + thumb_box_h + 8
        draw.text((x0 + 8, ly), f"File: {item['filename']}"[:52], fill=(20, 25, 30), font=f_id)
        ly += 19
        draw.text(
            (x0 + 8, ly),
            f"Dim: {item['image_dimensions']} | Blur: {item['blur_score']} | Lic: {item['license']}"[:56],
            fill=(65, 75, 88),
            font=f_small,
        )
        ly += 17
        attr = f"Creator: {item['creator_or_attribution']}"[:56]
        draw.text((x0 + 8, ly), attr, fill=(80, 90, 102), font=f_small)
        ly += 17

        flag_str = item["quality_and_license_flags"]
        if flag_str != "NONE":
            draw.rectangle([x0 + 6, ly - 1, x1 - 6, y1 - 8], fill=(254, 242, 242), outline=(220, 38, 38), width=1)
            draw.text((x0 + 10, ly + 2), f"FLAGS: {flag_str}"[:54], fill=(185, 28, 28), font=f_small)
            if item["hint_note"]:
                draw.text((x0 + 10, ly + 17), f"Note: {item['hint_note']}"[:54], fill=(120, 40, 40), font=f_small)
        else:
            draw.text((x0 + 8, ly + 2), f"Title: {item['title']}"[:56], fill=(90, 100, 112), font=f_small)
            draw.text((x0 + 8, ly + 17), "Checks: OK (no automated quality/license warning)", fill=(22, 128, 61), font=f_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def main() -> None:
    before_imm = collect_immutable_snapshot()
    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        if sha256_file(Path(p_str)).lower() != exp_h.lower():
            raise RuntimeError(f"Protected hash mismatch on {p_str}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    s29_int = read_csv_rows(S29_INTEGRITY_CSV)
    s29_lic_by_key = {(r["stage_pool"], r["filename"]): r for r in read_csv_rows(S29_LICENSE_CSV)}
    manifest_idx = build_manifest_index()

    # Locate all PENDING and FLAG records in the 5 failing classes
    by_class: dict[str, list[dict]] = defaultdict(list)
    for r in s29_int:
        cat = r["food_label"]
        dec = r["human_decision"]
        if cat not in PRIORITY_CLASSES or dec not in {"FLAG", "pending"}:
            continue
        key = (r["stage_pool"], r["filename"])
        lic_r = s29_lic_by_key[key]
        m_info = manifest_idx.get(key)
        if not m_info:
            raise RuntimeError(f"Unmapped manifest record for {key}")

        lp = Path(m_info["local_path"])
        if not lp.is_file():
            raise RuntimeError(f"Missing image file on disk: {lp}")
        with Image.open(lp) as im:
            im.verify()
        with Image.open(lp) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            w, h = rgb.size
            blur = round(compute_blur_score(rgb), 2)

        aspect = max(w / max(1, h), h / max(1, w))
        flags: list[str] = []
        if dec == "FLAG":
            flags.append("EXISTING_FLAG_REVERIFY")
        if min(w, h) < 224:
            flags.append("LOW_RES_LT224")
        elif min(w, h) < 400:
            flags.append("SMALL_RES_LT400")
        if blur < 100.0:
            flags.append("SOFT_BLUR_LT100")
        if aspect > 3.0:
            flags.append("EXTREME_ASPECT_GT3")

        title_txt = m_info["title"]
        src_url = lic_r["source_url"]
        if MIXED_DISH_HINT_RE.search(f"{title_txt} {src_url} {m_info['reason']}"):
            flags.append("MIXED_DISH_OR_COMBO_HINT")

        if lic_r["commercial_license_verified"] != "True" or not lic_r["license"].strip():
            flags.append("QUESTIONABLE_OR_INCOMPLETE_LICENSE")
        elif lic_r["has_explicit_license_url"] != "True":
            flags.append("MISSING_LICENSE_URL_META")

        by_class[cat].append({
            "image_id": m_info["record_id"],
            "food_label": cat,
            "filename": r["filename"],
            "current_human_decision": dec,
            "source_url": src_url,
            "license": lic_r["license"],
            "license_url": lic_r["license_url"],
            "creator_or_attribution": lic_r["creator_or_attribution"],
            "image_dimensions": f"{w}x{h}",
            "blur_score": str(blur),
            "quality_and_license_flags": "|".join(flags) if flags else "NONE",
            "hint_note": m_info["reason"],
            "title": title_txt,
            "stage_pool": r["stage_pool"],
            "original_manifest_source": m_info["manifest_source"],
            "local_image_path": str(lp),
            "_sort_order": (0 if dec == "FLAG" else 1, r["stage_pool"], r["filename"]),
        })

    csv_rows: list[dict[str, str]] = []
    sheet_inventory: list[dict[str, str]] = []
    priority_rank = 0
    flag_counter: Counter = Counter()

    for cat in PRIORITY_CLASSES:
        items = sorted(by_class[cat], key=lambda x: x["_sort_order"])
        total_batches = max(1, (len(items) + BATCH_SIZE - 1) // BATCH_SIZE)
        for b_idx in range(total_batches):
            batch = items[b_idx * BATCH_SIZE : (b_idx + 1) * BATCH_SIZE]
            sheet_name = f"{cat}_batch_{b_idx + 1:02d}.png"
            rel_sheet = f"contact_sheets/{cat}/{sheet_name}"
            sheet_path = SHEETS_DIR / cat / sheet_name

            for slot_i, it in enumerate(batch, 1):
                priority_rank += 1
                it["contact_sheet_file"] = rel_sheet
                it["contact_sheet_slot"] = f"{cat}_batch_{b_idx + 1:02d} #{slot_i:02d}"
                if it["quality_and_license_flags"] != "NONE":
                    for fl in it["quality_and_license_flags"].split("|"):
                        flag_counter[fl] += 1
                csv_rows.append({
                    "priority_rank": str(priority_rank),
                    "image_id": it["image_id"],
                    "food_label": it["food_label"],
                    "filename": it["filename"],
                    "current_human_decision": it["current_human_decision"],
                    "source_url": it["source_url"],
                    "license": it["license"],
                    "creator_or_attribution": it["creator_or_attribution"],
                    "image_dimensions": it["image_dimensions"],
                    "review_decision": "",
                    "reviewer_notes": "",
                    "quality_and_license_flags": it["quality_and_license_flags"],
                    "blur_score": it["blur_score"],
                    "license_url": it["license_url"],
                    "original_manifest_source": it["original_manifest_source"],
                    "local_image_path": it["local_image_path"],
                    "contact_sheet_file": rel_sheet,
                    "contact_sheet_slot": it["contact_sheet_slot"],
                })

            render_contact_sheet(cat, b_idx + 1, total_batches, batch, sheet_path)
            sheet_inventory.append({
                "food_label": cat,
                "sheet": rel_sheet,
                "count": str(len(batch)),
                "flag_count": str(sum(1 for x in batch if x["current_human_decision"] == "FLAG")),
                "warning_tiles": str(sum(1 for x in batch if x["quality_and_license_flags"] != "NONE")),
            })
        print(f"[{cat}] Generated {total_batches} contact sheets for {len(items)} items.", flush=True)

    cols = list(csv_rows[0].keys())
    write_csv_rows(OUT_REVIEW_CSV, cols, csv_rows)

    after_imm = collect_immutable_snapshot()
    imm_ok = (before_imm == after_imm)

    # Summary Markdown
    lines = [
        "# NutriScan Stage 2.30 — Priority Human Review Preparation Summary",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Output Directory:** `{OUT_DIR}`",
        f"- **Total Priority Items Prepared:** `{len(csv_rows)}` (`{sum(1 for r in csv_rows if r['current_human_decision']=='pending')}` `pending` + `{sum(1 for r in csv_rows if r['current_human_decision']=='FLAG')}` `FLAG`)",
        f"- **Total Contact Sheets Generated:** `{len(sheet_inventory)}` (`<= {BATCH_SIZE}` images/sheet, separated by class)",
        f"- **Auto-Approved / Modified Decisions:** `0` (`review_decision` and `reviewer_notes` left 100% blank for human review)",
        f"- **Original Images, Manifests, Backups & Protected Hashes Preserved:** `{imm_ok}`",
        "",
        "## 1. Per-Class Queue Counts & Target Gaps (Stage 2.29 Failing Classes)",
        "",
        "| Priority | Class | Eligible KEEP (2.29) | Short to 50 KEEP | Queue `FLAG` | Queue `pending` | Total Prepared | Contact Sheets |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    short_map = {"dal": (49, 1), "kofta": (40, 10), "kathi_roll": (33, 17), "vada_pav": (42, 8), "dabeli": (15, 35)}
    for p_i, cat in enumerate(PRIORITY_CLASSES, 1):
        sub = [r for r in csv_rows if r["food_label"] == cat]
        sh_n = len([s for s in sheet_inventory if s["food_label"] == cat])
        ek, st50 = short_map[cat]
        fl_n = sum(1 for r in sub if r["current_human_decision"] == "FLAG")
        pn_n = sum(1 for r in sub if r["current_human_decision"] == "pending")
        lines.append(f"| {p_i} | `{cat}` | {ek} | {st50} | {fl_n} | {pn_n} | **{len(sub)}** | {sh_n} |")

    lines.extend([
        "",
        "## 2. Automated Pre-Review Warning Flags (For Human Attention Only)",
        f"- **Flag Counts Observed Across the `{len(csv_rows)}` Tiles:** `{dict(flag_counter)}`",
        "- Tiles with `EXISTING_FLAG_REVERIFY`, `LOW_RES_LT224`, `SMALL_RES_LT400`, `SOFT_BLUR_LT100`, `MIXED_DISH_OR_COMBO_HINT`, or `QUESTIONABLE_OR_INCOMPLETE_LICENSE` are highlighted visually on the contact sheets in red/amber boxes.",
        "",
        "## 3. Contact Sheet Index",
        "",
        "| Class | Contact Sheet | Tiles | Existing `FLAG` | Tiles w/ Warning Badges |",
        "|---|---|---:|---:|---:|",
    ])
    for s in sheet_inventory:
        lines.append(f"| `{s['food_label']}` | `{s['sheet']}` | {s['count']} | {s['flag_count']} | {s['warning_tiles']} |")

    lines.extend([
        "",
        "## 4. How to Review Contact Sheets & Record Decisions",
        f"1. Open the contact sheets inside `{SHEETS_DIR}` class by class (`dal` -> `kofta` -> `kathi_roll` -> `vada_pav` -> `dabeli`). Existing `FLAG` items appear first in each class.",
        f"2. Open `{OUT_REVIEW_CSV}` in Excel, LibreOffice Calc, or Google Sheets. Match each tile using `contact_sheet_slot`, `image_id`, and `filename`.",
        "3. Inspect visual dish accuracy, single-dish framing (reject thalis/collages or wrong dishes), sharpness/blur, and any red `FLAGS:` warning shown under the tile. For full-resolution check, open `local_image_path` directly.",
        "4. Record your decision in the blank **`review_decision`** column using strictly **`KEEP`**, **`FLAG`**, or **`REJECT`**, and write any brief reasoning (especially for `FLAG` or `REJECT`, or mixed-dish/blur notes) in **`reviewer_notes`**.",
        "5. Save the completed CSV without modifying earlier columns (`image_id`, `filename`, `source_url`, `license`). Once saved, ask me to import & reconcile Stage 2.30 decisions and re-run the training readiness audit.",
    ])
    OUT_SUMMARY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSTAGE2_30_PREP_OK total={len(csv_rows)} sheets={len(sheet_inventory)} imm_ok={imm_ok}", flush=True)


if __name__ == "__main__":
    main()
