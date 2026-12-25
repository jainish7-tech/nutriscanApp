"""
NutriScan Phase 3 (Stage 2.1) – Visual Dataset Review Generator (v1)

Reads accepted images from `dataset/image_recognition_v1/reviewed/accepted/`
and provenance from `dataset/image_recognition_v1/manifests/dataset_manifest_v1.csv`
without modifying, deleting, or moving any existing images or manifests.

Outputs:
- `dataset/image_recognition_v1/reports/contact_sheets_v1/<food_label>_contact_sheet_v1.png` (15 sheets)
- `dataset/image_recognition_v1/reports/contact_sheets_v1/contact_sheet_summary_v1.txt`
- `dataset/image_recognition_v1/reports/contact_sheets_v1/contact_sheet_summary_v1.csv`
- `dataset/image_recognition_v1/reports/manual_visual_review_v1.csv`
"""

from __future__ import annotations

import csv
import hashlib
import math
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


BASE_DIR = Path(__file__).resolve().parent
V1_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
ACCEPTED_DIR = V1_DIR / "reviewed" / "accepted"
MANIFEST_PATH = V1_DIR / "manifests" / "dataset_manifest_v1.csv"
REPORTS_DIR = V1_DIR / "reports"
CONTACT_DIR = REPORTS_DIR / "contact_sheets_v1"

CONTACT_DIR.mkdir(parents=True, exist_ok=True)

PRIORITY_ATTENTION_CATEGORIES = {
    "dal": "Low accepted count (22/55); 33 flagged for non-English/uncertain relevance; high intra-class soup/lentil visual variation",
    "naan": "Low accepted count (25/55); 29 flagged; risk of confusion with roti/chapati/paratha/kulcha",
    "pakora": "Lower accepted count (28/55); 24 flagged; wide shape/ingredient variance across onion/potato/mixed pakoras",
    "paneer_dish": "Broad umbrella class (44 accepted); mixes dry Paneer Tikka with gravies (Palak/Shahi/Matar Paneer)",
    "kofta": "Moderate accepted count (38/43); non-Indian kofta variants possible from Wikimedia Category:Kofta",
    "jalebi": "37 accepted, 16 flagged; risk of Imarti / street-stall background scenes",
    "pani_puri": "31 accepted, 24 flagged; plated vs street-cart vs multi-item chaat confusion",
    "pav_bhaji": "33 accepted, 22 flagged; check for multi-item combos or close-ups missing pav/bhaji",
    "kathi_roll": "Lowest total downloaded (32) and 25 accepted; verify wrap vs frankie/shawarma lookalikes",
}

COLS = 5
THUMB_W = 240
THUMB_H = 180
CELL_PAD = 16
CAPTION_H = 44
HEADER_H = 92
MARGIN = 24


def load_font(size: int):
    for candidate in [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
    ]:
        p = Path(candidate)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_contact_sheet(
    food_label: str,
    rows: list[dict],
    total_downloaded: int,
    flagged_count: int,
    rejected_count: int,
    out_path: Path,
) -> None:
    font_title = load_font(24)
    font_sub = load_font(14)
    font_cap = load_font(12)

    count = len(rows)
    num_rows = max(1, math.ceil(count / COLS))

    cell_w = THUMB_W + CELL_PAD
    cell_h = THUMB_H + CAPTION_H + CELL_PAD
    canvas_w = MARGIN * 2 + COLS * cell_w
    canvas_h = HEADER_H + MARGIN + num_rows * cell_h + MARGIN

    sheet = Image.new("RGB", (canvas_w, canvas_h), color=(245, 248, 246))
    draw = ImageDraw.Draw(sheet)

    attention_note = PRIORITY_ATTENTION_CATEGORIES.get(food_label, "")
    header_bg = (255, 246, 230) if attention_note else (229, 244, 234)
    header_border = (230, 185, 102) if attention_note else (185, 220, 199)
    draw.rectangle([0, 0, canvas_w, HEADER_H], fill=header_bg)
    draw.line([0, HEADER_H, canvas_w, HEADER_H], fill=header_border, width=2)

    title_text = f"Category: {food_label}   |   Accepted Images: {count} (of {total_downloaded} downloaded; {flagged_count} flagged, {rejected_count} rejected)"
    draw.text((MARGIN, 16), title_text, fill=(23, 59, 45), font=font_title)

    if attention_note:
        sub_text = f"ATTENTION REVIEW: {attention_note}"
        sub_color = (122, 78, 11)
    else:
        sub_text = "Standard visual verification: confirm dish identity, single-dish framing, and absence of watermarks."
        sub_color = (22, 134, 83)
    draw.text((MARGIN, 54), sub_text, fill=sub_color, font=font_sub)

    for idx, r in enumerate(rows):
        col_i = idx % COLS
        row_i = idx // COLS
        x0 = MARGIN + col_i * cell_w + CELL_PAD // 2
        y0 = HEADER_H + MARGIN // 2 + row_i * cell_h + CELL_PAD // 2

        # Card background
        draw.rectangle(
            [x0 - 4, y0 - 4, x0 + THUMB_W + 4, y0 + THUMB_H + CAPTION_H],
            fill=(255, 255, 255),
            outline=(226, 235, 229),
            width=1,
        )

        img_path = ACCEPTED_DIR / food_label / Path(r["reviewed_relative_path"]).name
        try:
            with Image.open(img_path) as im:
                im_rgb = ImageOps.exif_transpose(im).convert("RGB")
                # Contain preserves aspect ratio strictly without stretching or cropping
                thumb = ImageOps.contain(im_rgb, (THUMB_W, THUMB_H), method=Image.Resampling.LANCZOS)
            tx = x0 + (THUMB_W - thumb.width) // 2
            ty = y0 + (THUMB_H - thumb.height) // 2
            draw.rectangle([x0, y0, x0 + THUMB_W, y0 + THUMB_H], fill=(240, 243, 241))
            sheet.paste(thumb, (tx, ty))
        except Exception:
            draw.rectangle([x0, y0, x0 + THUMB_W, y0 + THUMB_H], fill=(250, 225, 225))
            draw.text((x0 + 16, y0 + THUMB_H // 2 - 8), "UNREADABLE", fill=(180, 30, 30), font=font_sub)

        fname = Path(r["reviewed_relative_path"]).name
        dims = f"{r['image_width']}x{r['image_height']} | {r['license']}"
        draw.text((x0 + 4, y0 + THUMB_H + 5), fname[:34], fill=(23, 59, 45), font=font_cap)
        draw.text((x0 + 4, y0 + THUMB_H + 22), dims[:36], fill=(102, 128, 115), font=font_cap)

    sheet.save(out_path, format="PNG", optimize=True)


def main():
    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest = list(csv.DictReader(fh))

    by_label_all = defaultdict(list)
    by_label_accepted = defaultdict(list)
    for row in manifest:
        lbl = row["food_label"]
        by_label_all[lbl].append(row)
        if row["review_status"] == "accepted":
            by_label_accepted[lbl].append(row)

    summary_rows = []
    manual_review_rows = []

    for lbl in sorted(by_label_all.keys()):
        all_rows = by_label_all[lbl]
        acc_rows = sorted(by_label_accepted[lbl], key=lambda r: r["image_id"])
        flagged_cnt = sum(1 for r in all_rows if r["review_status"] == "needs_review")
        rejected_cnt = sum(1 for r in all_rows if r["review_status"] == "rejected")

        sheet_name = f"{lbl}_contact_sheet_v1.png"
        sheet_path = CONTACT_DIR / sheet_name
        build_contact_sheet(
            food_label=lbl,
            rows=acc_rows,
            total_downloaded=len(all_rows),
            flagged_count=flagged_cnt,
            rejected_count=rejected_cnt,
            out_path=sheet_path,
        )

        attention_reason = PRIORITY_ATTENTION_CATEGORIES.get(lbl, "")
        needs_extra = bool(attention_reason) or len(acc_rows) < 35

        summary_rows.append({
            "food_label": lbl,
            "contact_sheet_file": sheet_name,
            "accepted_images": len(acc_rows),
            "needs_review_flagged": flagged_cnt,
            "rejected_images": rejected_cnt,
            "total_downloaded": len(all_rows),
            "requires_extra_attention": "True" if needs_extra else "False",
            "attention_notes": attention_reason or "Balanced count; standard visual pass",
        })

        for r in acc_rows:
            manual_review_rows.append({
                "image_id": r["image_id"],
                "food_label": lbl,
                "image_path": r["reviewed_relative_path"],
                "visual_review_status": "pending",
                "confirmed_food_label": "",
                "reviewer_notes": "",
                "source_dataset": r["source_dataset"],
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
                "sha256": r["sha256"],
            })

        print(f"[{lbl}] sheet={sheet_name} accepted={len(acc_rows)}")

    # Save contact sheet summary CSV & TXT
    sum_csv = CONTACT_DIR / "contact_sheet_summary_v1.csv"
    with sum_csv.open("w", encoding="utf-8-sig", newline="") as fh:
        fields = [
            "food_label",
            "contact_sheet_file",
            "accepted_images",
            "needs_review_flagged",
            "rejected_images",
            "total_downloaded",
            "requires_extra_attention",
            "attention_notes",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summary_rows)

    lines = [
        "NUTRISCAN PHASE 3 (STAGE 2.1) – CONTACT SHEET SUMMARY (v1)",
        "=" * 72,
        f"Total categories: {len(summary_rows)}",
        f"Total accepted images across contact sheets: {sum(s['accepted_images'] for s in summary_rows)}",
        "",
        "CATEGORY BREAKDOWN",
        "-" * 72,
    ]
    for s in summary_rows:
        flag_tag = "[ATTENTION]" if s["requires_extra_attention"] == "True" else "[OK]       "
        lines.append(
            f"{flag_tag} {s['food_label']:15s} | accepted={s['accepted_images']:2d} | "
            f"flagged={s['needs_review_flagged']:2d} | rejected={s['rejected_images']:2d} | "
            f"sheet={s['contact_sheet_file']}"
        )
        if s["requires_extra_attention"] == "True":
            lines.append(f"            Note: {s['attention_notes']}")

    sum_txt = CONTACT_DIR / "contact_sheet_summary_v1.txt"
    sum_txt.write_text("\n".join(lines), encoding="utf-8")

    # Save manual visual review CSV
    review_csv = REPORTS_DIR / "manual_visual_review_v1.csv"
    with review_csv.open("w", encoding="utf-8-sig", newline="") as fh:
        fields = [
            "image_id",
            "food_label",
            "image_path",
            "visual_review_status",
            "confirmed_food_label",
            "reviewer_notes",
            "source_dataset",
            "original_source_url",
            "creator_or_attribution",
            "license",
            "sha256",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(manual_review_rows)

    print("Saved summary:", sum_txt)
    print("Saved checklist:", review_csv, f"({len(manual_review_rows)} rows)")


if __name__ == "__main__":
    main()
