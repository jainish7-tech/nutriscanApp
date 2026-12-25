from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

MASTER_CSV = REPORTS_DIR / "master_human_review_checklist_v1.csv"
OUT_SHEETS_DIR = REPORTS_DIR / "contact_sheets_stage2_7_v1"
OUT_DECISIONS_CSV = REPORTS_DIR / "remaining_14_categories_human_decisions_v1.csv"
OUT_GUIDE_TXT = REPORTS_DIR / "stage2_7_remaining_14_categories_review_guide_v1.txt"

CATEGORIES_14 = [
    "biryani",
    "chole_bhature",
    "dal",
    "dhokla",
    "dosa",
    "jalebi",
    "kathi_roll",
    "kofta",
    "naan",
    "pakora",
    "paneer_dish",
    "pani_puri",
    "pav_bhaji",
    "vada_pav",
]

PROTECTED_BASELINE_HASHES = {
    BASE_DIR / "models" / "nova_model.joblib": "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    BASE_DIR / "dataset" / "nova_training_data.csv": "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv": "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
}

# Full-resolution inspection resolutions for the 35 formerly-pending items across the 14 categories
PENDING_RESOLUTIONS: dict[str, tuple[str, str]] = {
    "chole_bhature_0018.jpg": ("FLAG", "Close-up of red curry bowl topped with shredded paneer/ginger only; no bhatura visible."),
    "chole_bhature_0026.jpg": ("FLAG", "Herb-flecked fried puris/kachoris beside chole bowl rather than classic puffed bhatura."),
    "chole_bhature_0039.jpg": ("KEEP", "Clear single plate of two puffed bhature with chole garnished with paneer slices and pickle."),
    "chole_bhature_0050.jpg": ("KEEP", "Clear single leaf-plate serving of puffed bhature with disposable bowls of chole and aloo sabzi."),
    "chole_bhature_0054.jpg": ("FLAG", "Bowl of chole paired with crisp folded naan/kulcha rather than puffed bhatura."),
    "dhokla_0021.jpg": ("KEEP", "Clear full steel thali of steamed white khatta/suji dhokla pieces with mustard-sesame tempering."),
    "dhokla_0026.jpg": ("KEEP", "Clear steel thali of steamed yellow khaman dhokla garnished with green chilies and mustard seeds."),
    "dhokla_0030.png": ("KEEP", "Clear yellow steamed dhokla mound resting on foil with fried green chilies."),
    "dhokla_0033.jpg": ("FLAG", "Soft-focus close-up in dark ceramic bowl with second bowl behind; low visual clarity."),
    "dhokla_0035.jpg": ("FLAG", "Deep red-orange spiced square pieces under whole green chilies; atypical color creates ambiguity."),
    "dosa_0022.jpg": ("KEEP", "Clear circular lacy rava/neer dosa on steel plate with chutney dollops."),
    "dosa_0025.jpg": ("FLAG", "White spongy uttapam/appam-style pancake dotted with shredded carrot; verify dosa inclusion."),
    "dosa_0027.jpg": ("FLAG", "Cut dosa triangles topped with tomato slices, coconut/cheese, and forks across two plates."),
    "dosa_0028.jpg": ("FLAG", "Stack of thick spongy porous appam/set-dosa pancakes rather than classic crisp dosa."),
    "dosa_0053.jpg": ("FLAG", "Camera watermark bottom-left, large foreground chutney bowl, and thick stacked pesarattu pancakes."),
    "jalebi_0033.jpg": ("FLAG", "Signature watermark ('~@D~'), wide black top/bottom borders, and prominent rabdi cream portion."),
    "kofta_0007.jpg": ("FLAG", "Tight-cropped near-duplicate of kofta_0038.jpg; retain uncropped wider plate version."),
    "kofta_0010.jpg": ("KEEP", "Clear glass dish of Indian-style malai kofta garnished with slivered almonds and cilantro."),
    "kofta_0019.jpg": ("KEEP", "Clear bowl of green palak kofta curry garnished with onion, tomato, and green chilies."),
    "kofta_0030.jpg": ("FLAG", "Close-up of thick golden malai gravy with nut garnish where kofta balls are submerged/hidden."),
    "kofta_0038.jpg": ("KEEP", "Clear plate of cooked kofta meatballs in spiced red gravy on patterned tablecloth."),
    "kofta_0039.jpg": ("FLAG", "Steel plate of bare fried kofta balls before gravy; uncertain vs dry vada/bonda."),
    "naan_0041.jpg": ("FLAG", "Large metal bowl of orange paneer curry dominates top ~60% of frame above folded naan triangle."),
    "pakora_0015.jpg": ("FLAG", "Three dark Middle Eastern falafel patties with pita bread and hummus, not Indian pakora."),
    "pakora_0019.jpg": ("FLAG", "Halved deep-fried croquette/cutlet on black slate with dip ramekin and fork, not pakora."),
    "pakora_0046.jpg": ("FLAG", "Mixed close-up showing samosa crust edge on left and near-duplicate framing of pakora_0048.jpg."),
    "pakora_0048.jpg": ("FLAG", "Mixed close-up showing samosa crust edge on left and near-duplicate framing of pakora_0046.jpg."),
    "pani_puri_0023.jpg": ("FLAG", "Plates of dahi sev puri topped with curd and dense sev rather than pani puri."),
    "pani_puri_0038.jpg": ("FLAG", "Single dry stuffed puri with moong beans in white styrofoam box without spiced pani."),
    "pani_puri_0055.jpg": ("KEEP", "Clear steel plate of stuffed pani puris filled with green spiced pani, onion, and cilantro."),
    "pav_bhaji_0053.jpg": ("KEEP", "Clear steel plate of two pav buns with bhaji bowl and chopped onions (minor softness)."),
    "pav_bhaji_0054.jpg": ("KEEP", "Clear dark-table plate of vegetable bhaji topped with butter beside toasted bread/pav wedges."),
    "pav_bhaji_0055.png": ("KEEP", "Clear overhead plate of red bhaji garnished with onions beside two buttered toasted pav buns."),
    "vada_pav_0041.jpg": ("FLAG", "Two closed plain buns (one with ketchup smiley art) beside bare vadas rather than assembled vada pav."),
    "vada_pav_0055.jpg": ("FLAG", "Single vada and uncut pav bun served side-by-side rather than assembled inside bun."),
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
        REPORTS_DIR / "dabeli_human_decisions_v1.csv",
        REPORTS_DIR / "dabeli_human_review_v4_final_decisions.csv",
        REPORTS_DIR / "manual_visual_review_v1.csv",
        REPORTS_DIR / "manual_visual_review_v2.csv",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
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
            raise RuntimeError(f"Protected baseline hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def build_category_group_sheet(
    category: str,
    group_name: str,
    items: list[tuple[int, dict[str, str]]],
    out_path: Path,
) -> tuple[int, int]:
    count = len(items)
    if count <= 4:
        cols, thumb_w, thumb_h = 2, 1000, 740
    elif count <= 12:
        cols, thumb_w, thumb_h = 3, 760, 580
    else:
        cols, thumb_w, thumb_h = 4, 580, 440

    rows = (count + cols - 1) // cols
    outer_pad = 36
    header_h = 112
    gap = 24
    card_pad = 14
    label_h = 84
    card_w = thumb_w + card_pad * 2
    card_h = card_pad + thumb_h + 10 + label_h + card_pad

    canvas_w = outer_pad * 2 + cols * card_w + (cols - 1) * gap
    canvas_h = outer_pad * 2 + header_h + rows * card_h + (rows - 1) * gap

    styles = {
        "KEEP": ((214, 242, 222), (20, 108, 46)),
        "FLAG": ((254, 241, 204), (140, 82, 0)),
        "REJECT": ((252, 222, 222), (155, 28, 28)),
    }
    bg_band, fg_band = styles[group_name]

    canvas = Image.new("RGB", (canvas_w, canvas_h), (248, 250, 248))
    draw = ImageDraw.Draw(canvas)

    font_title = load_font(34, bold=True)
    font_sub = load_font(20, bold=False)
    font_fn = load_font(22, bold=True)
    font_meta = load_font(17, bold=False)

    draw.rectangle([(0, 0), (canvas_w, outer_pad + header_h - 18)], fill=bg_band)
    draw.text(
        (outer_pad, 22),
        f"NutriScan Stage 2.7 — {category} ({group_name} Group: {count} Images)",
        fill=fg_band,
        font=font_title,
    )
    draw.text(
        (outer_pad, 72),
        "Uncropped aspect-preserved thumbnails  |  All human final decisions remain PENDING",
        fill=(55, 65, 75),
        font=font_sub,
    )

    for pos, (cat_idx, rec) in enumerate(items):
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
            im.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            tw, th = im.size

        px = tx0 + (thumb_w - tw) // 2
        py = ty0 + (thumb_h - th) // 2
        canvas.paste(im, (px, py))

        ly = ty0 + thumb_h + 10
        draw.text((tx0, ly), f"#{cat_idx:02d}  |  {rec['filename']}", fill=(18, 24, 28), font=font_fn)
        draw.text(
            (tx0, ly + 30),
            f"Rec: {rec['inspection_recommendation']}  |  Human: {rec['human_final_decision']}  |  {orig_w}x{orig_h}",
            fill=fg_band,
            font=font_meta,
        )
        reason_preview = rec["inspection_reason"]
        if len(reason_preview) > 74:
            reason_preview = reason_preview[:71] + "..."
        draw.text((tx0, ly + 56), reason_preview, fill=(90, 100, 110), font=font_meta)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=91, optimize=True)
    return canvas_w, canvas_h


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    with MASTER_CSV.open("r", encoding="utf-8", newline="") as f:
        master_rows = list(csv.DictReader(f))

    rows_14 = [r for r in master_rows if r["food_label"] in CATEGORIES_14]
    if len(rows_14) != 506:
        raise RuntimeError(f"Expected 506 records across the 14 categories, found {len(rows_14)}")

    by_cat: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows_14:
        by_cat[r["food_label"]].append(r)

    assert set(by_cat.keys()) == set(CATEGORIES_14), f"Category mismatch: {set(by_cat.keys())}"

    decision_rows: list[dict[str, str]] = []
    sheet_manifest: list[tuple[str, str, int, Path, tuple[int, int]]] = []

    for cat in CATEGORIES_14:
        cat_items = by_cat[cat]
        cat_indexed: list[tuple[int, dict[str, str]]] = []
        for idx, r in enumerate(cat_items, start=1):
            fn = r["filename"]
            img_abs = DATASET_DIR / r["image_path"]
            if not img_abs.exists():
                raise FileNotFoundError(f"Missing image: {img_abs}")
            with Image.open(img_abs) as im:
                im.verify()
            with Image.open(img_abs) as im:
                im.load()

            if fn in PENDING_RESOLUTIONS:
                rec, reason = PENDING_RESOLUTIONS[fn]
            else:
                rec = r["proposed_decision"].strip()
                reason = r["proposed_reason"].strip()

            if rec not in {"KEEP", "FLAG", "REJECT"}:
                raise RuntimeError(f"Unresolved recommendation for {fn}: {rec}")

            row_out = {
                "category_number": f"{idx:02d}",
                "image_id": r["image_id"],
                "food_label": cat,
                "filename": fn,
                "image_path": r["image_path"],
                "inspection_recommendation": rec,
                "inspection_reason": reason,
                "human_final_decision": "pending",
                "human_final_reason": "",
                "reviewer_status": "pending",
                "original_review_source": r["original_review_source"],
                "source_dataset": r["source_dataset"],
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
                "sha256": r["sha256"],
            }
            decision_rows.append(row_out)
            cat_indexed.append((idx, row_out))

        # Generate category-wise KEEP / FLAG / REJECT contact sheets
        for group_name in ("KEEP", "FLAG", "REJECT"):
            grp = [(i, item) for i, item in cat_indexed if item["inspection_recommendation"] == group_name]
            if not grp:
                continue
            out_jpg = OUT_SHEETS_DIR / f"{cat}_{group_name.lower()}_review.jpg"
            dims = build_category_group_sheet(cat, group_name, grp, out_jpg)
            sheet_manifest.append((cat, group_name, len(grp), out_jpg, dims))

    fieldnames = [
        "category_number",
        "image_id",
        "food_label",
        "filename",
        "image_path",
        "inspection_recommendation",
        "inspection_reason",
        "human_final_decision",
        "human_final_reason",
        "reviewer_status",
        "original_review_source",
        "source_dataset",
        "original_source_url",
        "creator_or_attribution",
        "license",
        "sha256",
    ]
    with OUT_DECISIONS_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(decision_rows)

    # Build summary stats
    tot_counts = Counter(r["inspection_recommendation"] for r in decision_rows)
    cat_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for r in decision_rows:
        cat_counts[r["food_label"]][r["inspection_recommendation"]] += 1

    guide_lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.7: Remaining 14 Categories Human Visual Review Guide",
        "================================================================================",
        "",
        "1. WORKSHEET & CONTACT SHEETS",
        "-----------------------------",
        f"- Excel-ready decision-entry CSV (506 rows): {OUT_DECISIONS_CSV}",
        f"- Contact sheets directory                 : {OUT_SHEETS_DIR}",
        "- Scope: All 14 food categories excluding Dabeli (Dabeli uses reports/dabeli_human_decisions_v1.csv).",
        "- All 35 formerly-pending recommendations in these 14 categories were inspected at full",
        "  resolution and resolved cleanly to KEEP or FLAG (0 pending recommendations remain).",
        "- ALL 506 `human_final_decision` and `reviewer_status` fields remain `pending`.",
        "",
        "2. DECISION DEFINITIONS & EXCEL ENTRY INSTRUCTIONS",
        "--------------------------------------------------",
        "- KEEP   = clearly identifiable single food dish belonging to its category.",
        "- FLAG   = uncertain identity, mixed thali/plate, cooking/vendor scene, near-duplicate, watermark, or ambiguous dish.",
        "- REJECT = unrelated non-food photo, graphic/infographic, or clearly unusable image.",
        "",
        "How to enter your decisions:",
        f"1. Open {OUT_DECISIONS_CSV.name} in Microsoft Excel (UTF-8 with BOM).",
        "2. Inspect the category contact sheets under `contact_sheets_stage2_7_v1/`.",
        "3. Overwrite `pending` in `human_final_decision` with KEEP, FLAG, or REJECT.",
        "4. Optionally record notes in `human_final_reason` and set `reviewer_status` = reviewed.",
        "5. Save the CSV without modifying preserved columns.",
        "",
        "3. OVERALL & PER-CATEGORY RECOMMENDATION SUMMARY (506 IMAGES)",
        "-------------------------------------------------------------",
        f"- Total images across 14 categories : {len(decision_rows)}",
        f"- Combined recommendations          : KEEP={tot_counts['KEEP']}, FLAG={tot_counts['FLAG']}, REJECT={tot_counts['REJECT']}",
        f"- Human final decisions pending     : {sum(1 for r in decision_rows if r['human_final_decision'] == 'pending')} / {len(decision_rows)}",
        "",
        "Category         | Total | Rec KEEP | Rec FLAG | Rec REJECT | Human Pending",
        "-----------------+-------+----------+----------+------------+--------------",
    ]
    for cat in CATEGORIES_14:
        c = cat_counts[cat]
        tot = sum(c.values())
        guide_lines.append(
            f"{cat:16s} | {tot:5d} | {c['KEEP']:8d} | {c['FLAG']:8d} | {c['REJECT']:10d} | {tot:13d}"
        )

    guide_lines.extend(
        [
            "",
            "4. CATEGORY-SPECIFIC ATTENTION NOTES FOR HUMAN REVIEW",
            "-----------------------------------------------------",
            "- dal (4 KEEP, 18 FLAG): Heavy mixed thalis (roti/paratha/rice/fish) and macro texture; very sparse clean samples.",
            "- naan (6 KEEP, 19 FLAG): Curries, green vegetable soup, fried eggs, tandoor kitchen scenes, and roti lookalikes.",
            "- kofta (15 KEEP, 18 FLAG, 5 REJECT): 5 non-food images (Jonasz Kofta portraits/plaque/statue + Armenian infographic),",
            "  non-Indian grilled/kebab variants, bare dry kofta balls, and tight-crop duplicate (kofta_0007 vs kofta_0038).",
            "- pakora (10 KEEP, 18 FLAG): Falafel with pita (pakora_0015), halved croquette/cutlet (pakora_0019), samosa combos",
            "  with duplicate pair (pakora_0046/0048), ribbon crisps, and tikka sizzler.",
            "- biryani (14 KEEP, 25 FLAG, 2 REJECT): Check infographics (0038.png, 0048), kebab bowls, and tawa pulao/curry-rice.",
            "- paneer_dish (16 KEEP, 28 FLAG): Curries & tikka unified cleanly; verify mixed thalis, kadhai/campfire cooking, and borders.",
            "- pani_puri (14 KEEP, 17 FLAG): Check dahi sev puri (0023), dry hollow puri boxes/piles, and multi-chaat spreads.",
            "- kathi_roll (14 KEEP, 8 FLAG, 3 REJECT): Check 3 unrelated outdoor FEMA photos (0029-0031) and wrap vs shawarma framing.",
            "- chole_bhature (28 KEEP, 25 FLAG): Verify curry-only bowls (0018, 0006, 0037, 0043) and kulcha/poori lookalikes (0026, 0054).",
            "- dhokla (29 KEEP, 18 FLAG): Confirm white khatta/yellow khaman dhokla vs idli/uttapam/red chili cake ambiguity.",
            "- dosa (25 KEEP, 22 FLAG): Verify uttapam/appam/pesarattu pancakes vs classic dosa, and multi-idli breakfast combos.",
            "- jalebi (20 KEEP, 17 FLAG): Verify jalebi vs imarti spiral shape and deep-frying kadhai / newspaper scenes.",
            "- pav_bhaji (22 KEEP, 10 FLAG, 1 REJECT): Check Mumbai street cityscape (0008), toast/sandwich bread, and bhaji-only bowls.",
            "- vada_pav (20 KEEP, 13 FLAG, 2 REJECT): Check Armenian infographic (0031.png), annotated diagram (0054), and unassembled servings (0041, 0055).",
            "",
            "5. GENERATED CONTACT SHEETS DIRECTORY (contact_sheets_stage2_7_v1/)",
            "-------------------------------------------------------------------",
        ]
    )
    for cat, grp, cnt, path, (w, h) in sheet_manifest:
        guide_lines.append(f"- {cat:14s} | {grp:6s} ({cnt:2d}) | {path.name} ({w}x{h} px)")

    guide_lines.extend(
        [
            "",
            "Categories with 0 REJECT items (no reject contact sheet generated): chole_bhature, dal, dhokla, dosa, jalebi, naan, pakora, paneer_dish, pani_puri.",
            "",
        ]
    )

    OUT_GUIDE_TXT.write_text("\n".join(guide_lines), encoding="utf-8")

    # Post-write validation
    with OUT_DECISIONS_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        written = list(csv.DictReader(f))
    assert len(written) == 506
    assert len({r["filename"] for r in written}) == 506
    assert len({r["food_label"] for r in written}) == 14
    assert all(r["human_final_decision"] == "pending" for r in written)
    assert all(r["reviewer_status"] == "pending" for r in written)
    assert all(r["inspection_recommendation"] in {"KEEP", "FLAG", "REJECT"} for r in written)

    for _, _, _, sp, _ in sheet_manifest:
        with Image.open(sp) as check_im:
            check_im.verify()

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    accepted_files = [p for p in (DATASET_DIR / "reviewed" / "accepted").rglob("*") if p.is_file()]
    assert len(accepted_files) == 553

    print(f"Wrote {OUT_DECISIONS_CSV} ({len(written)} rows across 14 categories)")
    print(f"Wrote {len(sheet_manifest)} category contact sheets in {OUT_SHEETS_DIR}")
    print(f"Wrote {OUT_GUIDE_TXT}")
    print(f"Combined recommendations: {dict(tot_counts)}")
    print("STAGE2_7_ALL_14_READY_OK")


if __name__ == "__main__":
    main()
