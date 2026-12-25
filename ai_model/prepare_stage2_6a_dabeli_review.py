from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

MASTER_CSV = REPORTS_DIR / "master_human_review_checklist_v1.csv"
OUT_CONTACT_DIR = REPORTS_DIR / "contact_sheets_stage2_6_v1"
OUT_CONTACT_SHEET = OUT_CONTACT_DIR / "dabeli_contact_sheet.jpg"
OUT_REVIEW_CSV = REPORTS_DIR / "dabeli_human_review_v1.csv"
OUT_REPORT_TXT = REPORTS_DIR / "stage2_6_dabeli_review_report_v1.txt"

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


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            Path(r"C:\Windows\Fonts\segoeuib.ttf"),
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
            Path(r"C:\Windows\Fonts\calibrib.ttf"),
        ]
        if bold
        else [
            Path(r"C:\Windows\Fonts\segoeui.ttf"),
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\calibri.ttf"),
        ]
    )
    for fp in candidates:
        if fp.exists():
            try:
                return ImageFont.truetype(str(fp), size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def collect_immutable_snapshot() -> dict[Path, str]:
    targets = [
        MASTER_CSV,
        REPORTS_DIR / "master_human_review_summary_v1.txt",
        REPORTS_DIR / "manual_visual_review_v1.csv",
        REPORTS_DIR / "manual_visual_review_v2.csv",
        REPORTS_DIR / "manual_visual_review_stage2_3_v1.csv",
        REPORTS_DIR / "stage2_3_human_confirmation_checklist_v1.csv",
        REPORTS_DIR / "stage2_3_human_review_guide_v1.txt",
        REPORTS_DIR / "stage2_4_remaining_categories_review_v1.csv",
        REPORTS_DIR / "stage2_4_remaining_categories_report_v1.txt",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "manifests" / "dataset_splits_v1.csv",
    ]
    snap: dict[Path, str] = {}
    for p in targets:
        if not p.exists():
            raise FileNotFoundError(f"Expected file missing: {p}")
        snap[p] = sha256_file(p)
    for p, expected in PROTECTED_BASELINE_HASHES.items():
        actual = sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Protected hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def build_contact_sheet(records: list[dict[str, str]]) -> tuple[int, int]:
    cols = 5
    rows = (len(records) + cols - 1) // cols

    outer_pad = 36
    header_h = 110
    gap = 24
    card_w = 460
    thumb_w = 436
    thumb_h = 330
    card_pad = 12
    label_h = 74
    card_h = card_pad + thumb_h + 10 + label_h + card_pad

    canvas_w = outer_pad * 2 + cols * card_w + (cols - 1) * gap
    canvas_h = outer_pad * 2 + header_h + rows * card_h + (rows - 1) * gap

    canvas = Image.new("RGB", (canvas_w, canvas_h), (248, 250, 248))
    draw = ImageDraw.Draw(canvas)

    font_title = load_font(34, bold=True)
    font_sub = load_font(20, bold=False)
    font_num = load_font(22, bold=True)
    font_fn = load_font(21, bold=True)
    font_meta = load_font(17, bold=False)

    # Header band
    draw.rectangle([(0, 0), (canvas_w, outer_pad + header_h - 16)], fill=(232, 244, 236))
    draw.text(
        (outer_pad, 24),
        "NutriScan Phase 3 - Stage 2.6A Human Visual Review: Dabeli (47 Images)",
        fill=(18, 72, 36),
        font=font_title,
    )
    draw.text(
        (outer_pad, 74),
        "Source: master_human_review_checklist_v1.csv  |  All human decisions remain PENDING  |  Inspect food vs botanical/non-food items carefully",
        fill=(55, 82, 64),
        font=font_sub,
    )

    badge_colors = {
        "KEEP": ((214, 242, 222), (20, 108, 46)),
        "FLAG": ((254, 241, 204), (150, 92, 0)),
        "REJECT": ((252, 222, 222), (168, 30, 30)),
        "pending": ((230, 234, 240), (70, 80, 95)),
    }

    for idx, rec in enumerate(records, start=1):
        r_idx = (idx - 1) // cols
        c_idx = (idx - 1) % cols
        x0 = outer_pad + c_idx * (card_w + gap)
        y0 = outer_pad + header_h + r_idx * (card_h + gap)
        x1 = x0 + card_w
        y1 = y0 + card_h

        # Card background & border
        draw.rectangle([(x0, y0), (x1, y1)], fill=(255, 255, 255), outline=(208, 218, 212), width=2)

        # Thumbnail frame
        tx0 = x0 + card_pad
        ty0 = y0 + card_pad
        draw.rectangle([(tx0, ty0), (tx0 + thumb_w, ty0 + thumb_h)], fill=(242, 244, 242), outline=(228, 232, 228), width=1)

        img_abs = DATASET_DIR / rec["image_path"]
        with Image.open(img_abs) as raw_im:
            raw_im = ImageOps.exif_transpose(raw_im).convert("RGB")
            orig_w, orig_h = raw_im.size
            thumb = ImageOps.contain(raw_im, (thumb_w, thumb_h), method=Image.Resampling.LANCZOS)

        px = tx0 + (thumb_w - thumb.width) // 2
        py = ty0 + (thumb_h - thumb.height) // 2
        canvas.paste(thumb, (px, py))

        # Image number tag & proposed pill row
        text_y = ty0 + thumb_h + 10
        num_label = f"#{idx:02d}"
        draw.text((tx0, text_y), num_label, fill=(24, 90, 46), font=font_num)

        prop = rec["proposed_decision"]
        bg_c, fg_c = badge_colors.get(prop, badge_colors["pending"])
        pill_text = f"Prop: {prop}"
        pill_w = 136
        pill_x1 = tx0 + thumb_w
        pill_x0 = pill_x1 - pill_w
        draw.rounded_rectangle([(pill_x0, text_y), (pill_x1, text_y + 28)], radius=6, fill=bg_c)
        draw.text((pill_x0 + 10, text_y + 3), pill_text, fill=fg_c, font=font_meta)

        # Exact filename + resolution
        fn_y = text_y + 34
        draw.text((tx0, fn_y), rec["filename"], fill=(20, 24, 28), font=font_fn)
        dim_text = f"{orig_w}x{orig_h}"
        draw.text((pill_x1 - 98, fn_y + 3), dim_text, fill=(105, 115, 125), font=font_meta)

    OUT_CONTACT_DIR.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT_CONTACT_SHEET, format="JPEG", quality=92, optimize=True)
    return canvas_w, canvas_h


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    with MASTER_CSV.open("r", encoding="utf-8", newline="") as f:
        master_rows = list(csv.DictReader(f))

    dabeli_rows = [r for r in master_rows if r["food_label"] == "dabeli"]
    if len(dabeli_rows) != 47:
        raise RuntimeError(f"Expected 47 Dabeli records in master checklist, found {len(dabeli_rows)}")

    # Verify all 47 image files open cleanly before building sheet
    for r in dabeli_rows:
        img_abs = DATASET_DIR / r["image_path"]
        if not img_abs.exists():
            raise FileNotFoundError(f"Missing image file: {img_abs}")
        with Image.open(img_abs) as im:
            im.verify()
        with Image.open(img_abs) as im:
            im.load()

    canvas_w, canvas_h = build_contact_sheet(dabeli_rows)

    review_cols = [
        "filename",
        "image_path",
        "proposed_decision",
        "proposed_reason",
        "human_decision",
        "human_notes",
        "confirmation_status",
        "original_source_url",
        "creator_or_attribution",
        "license",
    ]
    out_rows = [
        {
            "filename": r["filename"],
            "image_path": r["image_path"],
            "proposed_decision": r["proposed_decision"],
            "proposed_reason": r["proposed_reason"],
            "human_decision": "pending",
            "human_notes": "",
            "confirmation_status": "pending",
            "original_source_url": r["original_source_url"],
            "creator_or_attribution": r["creator_or_attribution"],
            "license": r["license"],
        }
        for r in dabeli_rows
    ]
    with OUT_REVIEW_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=review_cols)
        writer.writeheader()
        writer.writerows(out_rows)

    prop_counts = Counter(r["proposed_decision"] for r in out_rows)
    report_lines = [
        "======================================================================",
        "NutriScan Phase 3 - Stage 2.6A: Dabeli Human Visual Review Preparation",
        "======================================================================",
        "",
        "1. INPUT & PROTECTION VERIFICATION",
        "----------------------------------",
        f"- Source master checklist : {MASTER_CSV}",
        f"- Total Dabeli records    : {len(out_rows)} (all verified against master checklist)",
        "- Missing / unreadable    : 0 (all 47 files verified via Pillow verify() + load())",
        "- Human decisions applied : 0 (human_decision = pending and confirmation_status = pending on all 47 rows)",
        "",
        "2. PRELIMINARY PROPOSALS BREAKDOWN (UNCONFIRMED — AWAITING HUMAN DECISION)",
        "--------------------------------------------------------------------------",
        f"- Proposed KEEP    : {prop_counts['KEEP']}",
        f"- Proposed FLAG    : {prop_counts['FLAG']}",
        f"- Proposed REJECT  : {prop_counts['REJECT']}",
        f"- Proposed pending : {prop_counts['pending']}",
        "",
        "3. REVIEW MATERIALS GENERATED",
        "-----------------------------",
        f"- High-resolution contact sheet : {OUT_CONTACT_SHEET} ({canvas_w}x{canvas_h} px, 5x10 grid, #01-#47)",
        f"- Dabeli human review CSV       : {OUT_REVIEW_CSV}",
        "",
        "4. RECORD INDEX (#01 - #47)",
        "---------------------------",
    ]
    for idx, r in enumerate(out_rows, start=1):
        report_lines.append(
            f"#{idx:02d} | {r['filename']:15s} | Prop: {r['proposed_decision']:7s} | Human: {r['human_decision']} | {r['proposed_reason']}"
        )

    report_lines.extend(
        [
            "",
            "5. NEXT ACTION REQUIRED",
            "-----------------------",
            f"- Visually inspect {OUT_CONTACT_SHEET}.",
            "- Provide your final KEEP / FLAG / REJECT instructions for #01-#47 before modifying",
            "  dabeli_human_review_v1.csv or master_human_review_checklist_v1.csv.",
            "",
        ]
    )
    OUT_REPORT_TXT.write_text("\n".join(report_lines), encoding="utf-8")

    # Post-write validation
    with OUT_REVIEW_CSV.open("r", encoding="utf-8", newline="") as f:
        written = list(csv.DictReader(f))
    assert len(written) == 47
    assert list(written[0].keys()) == review_cols
    assert [r["filename"] for r in written] == [r["filename"] for r in dabeli_rows]
    assert all(r["human_decision"] == "pending" for r in written)
    assert all(r["confirmation_status"] == "pending" for r in written)
    assert OUT_CONTACT_SHEET.exists() and OUT_CONTACT_SHEET.stat().st_size > 100000

    for p, h_before in before_snapshot.items():
        if sha256_file(p) != h_before:
            raise RuntimeError(f"Protected or previous-stage file was modified: {p}")

    accepted_files = [p for p in (DATASET_DIR / "reviewed" / "accepted").rglob("*") if p.is_file()]
    assert len(accepted_files) == 553

    print(f"Wrote {OUT_CONTACT_SHEET} ({canvas_w}x{canvas_h})")
    print(f"Wrote {OUT_REVIEW_CSV} ({len(written)} rows)")
    print(f"Wrote {OUT_REPORT_TXT}")
    print(f"Dabeli proposed breakdown: {dict(prop_counts)}")
    print("VALIDATION_OK: 47 Dabeli records, all readable, all pending, all previous/protected files unchanged.")


if __name__ == "__main__":
    main()
