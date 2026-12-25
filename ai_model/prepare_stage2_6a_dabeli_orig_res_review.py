from __future__ import annotations

import csv
import hashlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

IN_V3_WORKING_CSV = REPORTS_DIR / "dabeli_human_review_v3_working.csv"
OUT_DIR = REPORTS_DIR / "contact_sheets_stage2_6_v2"
OUT_KEEP_JPG = OUT_DIR / "dabeli_keep_review.jpg"
OUT_FLAG_JPG = OUT_DIR / "dabeli_flag_review.jpg"
OUT_REJECT_JPG = OUT_DIR / "dabeli_reject_review.jpg"
OUT_0019_JPG = OUT_DIR / "dabeli_0019_detail.jpg"
OUT_REPORT_TXT = REPORTS_DIR / "stage2_6a_dabeli_original_resolution_report_v1.txt"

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
        IN_V3_WORKING_CSV,
        REPORTS_DIR / "dabeli_human_review_v2_corrected.csv",
        REPORTS_DIR / "dabeli_human_review_v1.csv",
        REPORTS_DIR / "master_human_review_checklist_v1.csv",
        REPORTS_DIR / "manual_visual_review_v1.csv",
        REPORTS_DIR / "manual_visual_review_v2.csv",
        DATASET_DIR / "raw" / "dabeli.zip",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv",
    ]
    snap: dict[Path, str] = {}
    for p in targets:
        if not p.exists():
            raise FileNotFoundError(f"Expected immutable file missing: {p}")
        snap[p] = sha256_file(p)
    for p, expected in PROTECTED_BASELINE_HASHES.items():
        actual = sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Protected baseline hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def build_group_sheet(
    items: list[tuple[int, dict[str, str]]],
    out_path: Path,
    title: str,
    subtitle: str,
    cols: int,
    thumb_w: int,
    thumb_h: int,
    accent_bg: tuple[int, int, int],
    accent_fg: tuple[int, int, int],
) -> tuple[int, int]:
    rows = (len(items) + cols - 1) // cols
    outer_pad = 40
    header_h = 120
    gap = 28
    card_pad = 16
    label_h = 96
    card_w = thumb_w + card_pad * 2
    card_h = card_pad + thumb_h + 12 + label_h + card_pad

    canvas_w = outer_pad * 2 + cols * card_w + (cols - 1) * gap
    canvas_h = outer_pad * 2 + header_h + rows * card_h + (rows - 1) * gap

    canvas = Image.new("RGB", (canvas_w, canvas_h), (248, 250, 248))
    draw = ImageDraw.Draw(canvas)

    font_title = load_font(38, bold=True)
    font_sub = load_font(22, bold=False)
    font_num = load_font(26, bold=True)
    font_fn = load_font(24, bold=True)
    font_meta = load_font(19, bold=False)

    draw.rectangle([(0, 0), (canvas_w, outer_pad + header_h - 16)], fill=accent_bg)
    draw.text((outer_pad, 24), title, fill=accent_fg, font=font_title)
    draw.text((outer_pad, 78), subtitle, fill=(55, 65, 75), font=font_sub)

    for pos, (global_idx, rec) in enumerate(items):
        r_idx = pos // cols
        c_idx = pos % cols
        x0 = outer_pad + c_idx * (card_w + gap)
        y0 = outer_pad + header_h + r_idx * (card_h + gap)
        x1 = x0 + card_w
        y1 = y0 + card_h

        draw.rectangle([(x0, y0), (x1, y1)], fill=(255, 255, 255), outline=(204, 212, 208), width=2)

        tx0 = x0 + card_pad
        ty0 = y0 + card_pad
        draw.rectangle([(tx0, ty0), (tx0 + thumb_w, ty0 + thumb_h)], fill=(241, 243, 241), outline=(224, 228, 224), width=1)

        img_abs = DATASET_DIR / rec["image_path"]
        with Image.open(img_abs) as raw_im:
            im = ImageOps.exif_transpose(raw_im).convert("RGB")
            orig_w, orig_h = im.size
            # Preserve aspect ratio without cropping; keep native size if already smaller than box
            im.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            tw, th = im.size

        px = tx0 + (thumb_w - tw) // 2
        py = ty0 + (thumb_h - th) // 2
        canvas.paste(im, (px, py))

        text_y = ty0 + thumb_h + 10
        draw.text((tx0, text_y), f"#{global_idx:02d}  |  {rec['filename']}", fill=(18, 24, 28), font=font_fn)

        line2_y = text_y + 34
        draw.text(
            (tx0, line2_y),
            f"Draft: {rec['draft_review_decision']}  |  Orig Prop: {rec['proposed_decision']}  |  Final: {rec['final_human_decision']}",
            fill=accent_fg,
            font=font_meta,
        )
        line3_y = line2_y + 28
        draw.text(
            (tx0, line3_y),
            f"Original: {orig_w}x{orig_h}  |  Displayed: {tw}x{th}  |  Path: {rec['image_path']}",
            fill=(95, 105, 115),
            font=font_meta,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=93, optimize=True)
    return canvas_w, canvas_h


def build_detail_sheet(global_idx: int, rec: dict[str, str], out_path: Path) -> tuple[int, int, tuple[int, int]]:
    img_abs = DATASET_DIR / rec["image_path"]
    with Image.open(img_abs) as raw_im:
        im = ImageOps.exif_transpose(raw_im).convert("RGB")
        orig_w, orig_h = im.size

    outer_pad = 48
    header_h = 130
    footer_h = 210
    canvas_w = max(orig_w + outer_pad * 2, 1800)
    canvas_h = header_h + orig_h + footer_h + outer_pad

    canvas = Image.new("RGB", (canvas_w, canvas_h), (250, 250, 248))
    draw = ImageDraw.Draw(canvas)

    font_title = load_font(42, bold=True)
    font_sub = load_font(26, bold=False)
    font_body = load_font(24, bold=False)
    font_bold = load_font(26, bold=True)

    draw.rectangle([(0, 0), (canvas_w, header_h - 16)], fill=(254, 241, 204))
    draw.text(
        (outer_pad, 24),
        f"Dabeli Original-Resolution Detail Sheet (Additional Copy) — #{global_idx:02d} {rec['filename']}",
        fill=(140, 82, 0),
        font=font_title,
    )
    draw.text(
        (outer_pad, 80),
        f"Native 1:1 uncropped display ({orig_w}x{orig_h} px)  |  Inspection copy only (not a duplicate dataset record)",
        fill=(75, 55, 20),
        font=font_sub,
    )

    px = (canvas_w - orig_w) // 2
    py = header_h
    draw.rectangle([(px - 3, py - 3), (px + orig_w + 2, py + orig_h + 2)], outline=(190, 195, 200), width=3)
    canvas.paste(im, (px, py))

    fy = py + orig_h + 24
    draw.text(
        (outer_pad, fy),
        f"Filename: {rec['filename']}   |   Image Path: {rec['image_path']}   |   Final Decision: {rec['final_human_decision']} / {rec['final_confirmation_status']}",
        fill=(20, 24, 28),
        font=font_bold,
    )
    draw.text(
        (outer_pad, fy + 40),
        f"Draft Decision: {rec['draft_review_decision']}  —  {rec['draft_review_reason']}",
        fill=(140, 82, 0),
        font=font_body,
    )
    draw.text(
        (outer_pad, fy + 80),
        f"Original Proposal: {rec['proposed_decision']}  —  {rec['proposed_reason']}",
        fill=(70, 80, 90),
        font=font_body,
    )
    draw.text(
        (outer_pad, fy + 120),
        f"Attribution: {rec['creator_or_attribution']}  |  License: {rec['license']}  |  Source: {rec['original_source_url']}",
        fill=(70, 80, 90),
        font=font_body,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=94, optimize=True)
    return canvas_w, canvas_h, (orig_w, orig_h)


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    with IN_V3_WORKING_CSV.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    if len(rows) != 48:
        raise RuntimeError(f"Expected 48 rows in {IN_V3_WORKING_CSV}, found {len(rows)}")

    indexed_rows = list(enumerate(rows, start=1))
    keep_items = [(i, r) for i, r in indexed_rows if r["draft_review_decision"] == "KEEP"]
    flag_items = [(i, r) for i, r in indexed_rows if r["draft_review_decision"] == "FLAG"]
    reject_items = [(i, r) for i, r in indexed_rows if r["draft_review_decision"] == "REJECT"]

    # Validate strict 48-record partition across KEEP / FLAG / REJECT
    represented_fns = [r["filename"] for _, r in (keep_items + flag_items + reject_items)]
    assert len(represented_fns) == 48 and len(set(represented_fns)) == 48
    assert set(represented_fns) == {r["filename"] for r in rows}

    keep_dims = build_group_sheet(
        items=keep_items,
        out_path=OUT_KEEP_JPG,
        title=f"NutriScan Stage 2.6A — Dabeli Proposed KEEP Group ({len(keep_items)} Images)",
        subtitle="Uncropped aspect-preserved high-resolution contact sheet  |  All human decisions remain PENDING",
        cols=3,
        thumb_w=880,
        thumb_h=660,
        accent_bg=(214, 242, 222),
        accent_fg=(20, 108, 46),
    )

    flag_dims = build_group_sheet(
        items=flag_items,
        out_path=OUT_FLAG_JPG,
        title=f"NutriScan Stage 2.6A — Dabeli Proposed FLAG Group ({len(flag_items)} Images)",
        subtitle="Uncropped aspect-preserved high-resolution contact sheet (includes #17 and #19)  |  All human decisions remain PENDING",
        cols=2,
        thumb_w=1200,
        thumb_h=900,
        accent_bg=(254, 241, 204),
        accent_fg=(140, 82, 0),
    )

    reject_dims = build_group_sheet(
        items=reject_items,
        out_path=OUT_REJECT_JPG,
        title=f"NutriScan Stage 2.6A — Dabeli Proposed REJECT Group ({len(reject_items)} Images)",
        subtitle="Uncropped aspect-preserved contact sheet (verify vegetation/non-food items)  |  All human decisions remain PENDING",
        cols=5,
        thumb_w=520,
        thumb_h=420,
        accent_bg=(252, 222, 222),
        accent_fg=(155, 28, 28),
    )

    item_0019 = [(i, r) for i, r in indexed_rows if r["filename"] == "dabeli_0019.jpg"][0]
    detail_w, detail_h, native_0019 = build_detail_sheet(item_0019[0], item_0019[1], OUT_0019_JPG)

    report_lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.6A: Dabeli Original-Resolution Review Report (v1)",
        "================================================================================",
        "",
        "1. INPUT & UNIQUENESS VALIDATION",
        "--------------------------------",
        f"- Source working CSV           : {IN_V3_WORKING_CSV}",
        f"- Total unique Dabeli records  : {len(rows)} (dabeli_0001.jpg - dabeli_0048.jpg)",
        f"- Category sheet coverage      : {len(keep_items)} KEEP + {len(flag_items)} FLAG + {len(reject_items)} REJECT = {len(represented_fns)} unique records (100% covered once each)",
        "- Separate dabeli_0019 detail  : Additional 1:1 inspection copy only (NOT counted as a duplicate dataset record)",
        "- Final human decisions        : pending on all 48 rows (0 decisions applied)",
        "",
        "2. GENERATED HIGH-RESOLUTION REVIEW SHEETS",
        "------------------------------------------",
        f"- KEEP sheet ({len(keep_items)} images)   : {OUT_KEEP_JPG} ({keep_dims[0]}x{keep_dims[1]} px, 3-col, max 880x660/tile)",
        f"- FLAG sheet ({len(flag_items)} images)   : {OUT_FLAG_JPG} ({flag_dims[0]}x{flag_dims[1]} px, 2-col, max 1200x900/tile)",
        f"- REJECT sheet ({len(reject_items)} images) : {OUT_REJECT_JPG} ({reject_dims[0]}x{reject_dims[1]} px, 5-col, max 520x420/tile)",
        f"- 0019 detail sheet (copy)   : {OUT_0019_JPG} ({detail_w}x{detail_h} px; native {native_0019[0]}x{native_0019[1]} unscaled)",
        "",
        "3. GROUP MEMBERSHIP LIST",
        "------------------------",
        f"- Proposed KEEP ({len(keep_items)}): " + ", ".join(f"#{i:02d} {r['filename']}" for i, r in keep_items),
        f"- Proposed FLAG ({len(flag_items)}): " + ", ".join(f"#{i:02d} {r['filename']}" for i, r in flag_items),
        f"- Proposed REJECT ({len(reject_items)}): " + ", ".join(f"#{i:02d} {r['filename']}" for i, r in reject_items),
        "",
        "4. PROTECTED & IMMUTABLE HASH VERIFICATION",
        "------------------------------------------",
    ]

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    for name, path in [
        ("models/nova_model.joblib", BASE_DIR / "models" / "nova_model.joblib"),
        ("dataset/nova_training_data.csv", BASE_DIR / "dataset" / "nova_training_data.csv"),
        ("dataset/processed/nutriscan_indian_food_database_v3.csv", BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv"),
        ("reports/dabeli_human_review_v3_working.csv", IN_V3_WORKING_CSV),
        ("reports/master_human_review_checklist_v1.csv", REPORTS_DIR / "master_human_review_checklist_v1.csv"),
        ("raw/dabeli.zip", DATASET_DIR / "raw" / "dabeli.zip"),
    ]:
        report_lines.append(f"- {name:56s}: {after_snapshot[path]} (UNCHANGED)")

    OUT_REPORT_TXT.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    for p in (OUT_KEEP_JPG, OUT_FLAG_JPG, OUT_REJECT_JPG, OUT_0019_JPG):
        with Image.open(p) as check_im:
            check_im.verify()

    print(f"Wrote {OUT_KEEP_JPG} ({keep_dims[0]}x{keep_dims[1]})")
    print(f"Wrote {OUT_FLAG_JPG} ({flag_dims[0]}x{flag_dims[1]})")
    print(f"Wrote {OUT_REJECT_JPG} ({reject_dims[0]}x{reject_dims[1]})")
    print(f"Wrote {OUT_0019_JPG} ({detail_w}x{detail_h})")
    print(f"Wrote {OUT_REPORT_TXT}")
    print("STAGE2_6A_ORIG_RES_REVIEW_OK")


if __name__ == "__main__":
    main()
