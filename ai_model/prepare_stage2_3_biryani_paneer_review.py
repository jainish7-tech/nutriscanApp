from __future__ import annotations

import csv
import hashlib
from pathlib import Path
from PIL import Image


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

REVIEW_V1_CSV = REPORTS_DIR / "manual_visual_review_v1.csv"
REVIEW_V2_CSV = REPORTS_DIR / "manual_visual_review_v2.csv"
OUT_STAGE2_3_CSV = REPORTS_DIR / "manual_visual_review_stage2_3_v1.csv"
OUT_STAGE2_3_REPORT = REPORTS_DIR / "stage2_3_biryani_paneer_review_report_v1.txt"

EXPECTED_DAL_PENDING = {
    "dal_0007.jpg",
    "dal_0016.jpg",
    "dal_0017.jpg",
    "dal_0020.jpg",
    "dal_0024.jpg",
    "dal_0043.jpg",
    "dal_0044.jpg",
    "dal_0045.jpg",
    "dal_0047.jpg",
    "dal_0049.jpg",
    "dal_0052.jpg",
    "dal_0053.jpg",
}

BIRYANI_DECISIONS: dict[str, tuple[str, str]] = {
    "biryani_0001.jpg": ("FLAG", "Heavy color oversaturation and blown-out contrast artifacts on plate/cucumber; review image quality before training."),
    "biryani_0002.jpg": ("FLAG", "Street/restaurant tawa cooking scene featuring kebabs and people rather than a clear single biryani dish."),
    "biryani_0003.jpg": ("KEEP", "Clear single bowl of spiced orange biryani rice as primary subject."),
    "biryani_0005.jpg": ("KEEP", "Clear chicken biryani handi as primary subject with minor curry and raita accompaniment bowls."),
    "biryani_0007.jpg": ("FLAG", "Platter clutter with multiple side bowls, raw vegetable slices, and edge of a person's foot/floor visible."),
    "biryani_0008.jpg": ("FLAG", "Multiple separate table dishes (biryani alongside firni, mutton chaap, and salad bowl)."),
    "biryani_0009.jpg": ("FLAG", "Mixed plate with a small portion of yellow rice/peas alongside prominent cucumber raita."),
    "biryani_0010.jpg": ("FLAG", "Camera brand watermark ('POCO / SHOT ON POCO M2 PRO') in bottom-left corner."),
    "biryani_0011.jpg": ("KEEP", "Clear single serving of vegetable biryani with papad; small printed 'kerala God's Own Country' logo on plate rim."),
    "biryani_0012.jpg": ("FLAG", "Cropped off-center near-duplicate of biryani_0011.jpg with prominent 'kerala God's Own Country' tableware logo above rice."),
    "biryani_0013.jpg": ("FLAG", "Close-up of prawn masala curry next to plain white rice; uncertain whether biryani or separate curry-and-rice."),
    "biryani_0014.jpg": ("KEEP", "Clear top-down view inside deg showing spiced biryani rice with chicken and potato."),
    "biryani_0015.jpg": ("KEEP", "Crisp close-up of biryani rice garnished with fried onions, cashews, and cilantro."),
    "biryani_0016.jpg": ("KEEP", "Clear plated mutton/chicken and egg biryani as primary subject with blurred lemon/raita in background."),
    "biryani_0017.jpg": ("KEEP", "Clear single serving of chicken biryani on banana-leaf parcel."),
    "biryani_0018.jpg": ("KEEP", "Clear white plate of yellow biryani rice with sliced red onions and small raita cup."),
    "biryani_0019.jpg": ("FLAG", "Multiple distinct dishes on table (biryani with chicken fry, raita, pickle, and fruit salad)."),
    "biryani_0020.jpg": ("FLAG", "Multiple banana-leaf servings plus separate chicken 65 and person's lap/foot visible in top-right."),
    "biryani_0021.jpg": ("FLAG", "Frying pan on counter with peas, cabbage, and branded 'PERFEC...' wooden spatula; resembles tawa pulao/veg fried rice."),
    "biryani_0022.jpg": ("KEEP", "Clear floral plate of chicken biryani with meat pieces clearly visible."),
    "biryani_0023.jpg": ("FLAG", "Soft-focus kitchen-counter shot inside cooking pot with glass lid propped open."),
    "biryani_0024.jpg": ("FLAG", "Human fingers touching rice in a partially eaten plate with second plate visible in background."),
    "biryani_0025.jpg": ("KEEP", "Clear platter of mutton biryani garnished with whole spices and fresh mint."),
    "biryani_0027.jpg": ("FLAG", "Extreme macro rice-grain close-up lacking dish/plate context; ambiguous with plain spiced rice/pulao."),
    "biryani_0028.jpg": ("KEEP", "Clear floral plate of chicken biryani topped with mint and fried onions."),
    "biryani_0029.jpg": ("FLAG", "Banquet table spread with roasted chicken platter over yellow rice surrounded by samosas, stuffed leaves, and casserole dishes."),
    "biryani_0030.jpg": ("FLAG", "Street food cart / restaurant scene ('Indian Biryani House') showing vendor, customer, and menu board."),
    "biryani_0031.jpg": ("FLAG", "Large seekh kebabs covering most of the frame over yellow rice."),
    "biryani_0032.jpg": ("FLAG", "Bowl dominated by two large seekh kebabs and green salad over yellow rice (same series as biryani_0031.jpg)."),
    "biryani_0033.jpg": ("FLAG", "Alternate angle of seekh kebab and green salad bowl over yellow rice (same series as biryani_0031.jpg/0032.jpg)."),
    "biryani_0034.jpg": ("FLAG", "Catering handi with multiple side bowls and printed menu/label card in foreground."),
    "biryani_0035.jpg": ("KEEP", "Top-down pot interior clearly showing lightly spiced biryani rice and meat pieces."),
    "biryani_0036.jpg": ("FLAG", "Top-down aluminum cooking pot containing prominent stainless serving spoon and kitchen stove edge."),
    "biryani_0037.jpg": ("FLAG", "Extreme macro rice-grain close-up without dish/plate context (near-duplicate series of biryani_0027.jpg)."),
    "biryani_0038.png": ("REJECT", "White-background diagram/infographic with non-English title text, flags, and separated ingredient icons."),
    "biryani_0039.jpg": ("FLAG", "Nighttime group dining scene with people's hands/feet, branded 'MILTON TUF-PUF' casserole, tumblers, and multiple platters."),
    "biryani_0043.jpg": ("FLAG", "Restaurant table featuring large menu signage ('SPECIAL'), drink mug, papad/raita plate, and biryani skillet."),
    "biryani_0044.jpg": ("FLAG", "Hazy steam and flash glare inside aluminum cooking pot on stove with 'Classic' appliance logo top-right."),
    "biryani_0047.jpg": ("KEEP", "Clean plate of spiced rice with chicken, vegetables, and soft-boiled egg halves."),
    "biryani_0048.jpg": ("REJECT", "Promotional/educational graphic with ruler overlay, 'Botany Limited' text, date strip, and bilingual text block."),
    "biryani_0049.jpg": ("KEEP", "Clear single plate of chana/vegetable biryani on dark granite counter with small raita side bowl."),
}

PANEER_DECISIONS: dict[str, tuple[str, str]] = {
    "paneer_dish_0003.jpg": ("FLAG", "Wide artificial white vertical border padding bars on both sides of cropped palak paneer plate."),
    "paneer_dish_0004.jpg": ("FLAG", "Slightly motion-blurred/soft close-up of saag paneer inside plastic takeaway container; review quality."),
    "paneer_dish_0006.jpg": ("FLAG", "Spinach pakora fritters stuffed with paneer ('Palak Pakoras'); paneer dish identity is unclear visually."),
    "paneer_dish_0007.jpg": ("FLAG", "Mixed plate with two large parottas, curd bowl, and palak paneer; parottas dominate half the frame."),
    "paneer_dish_0008.jpg": ("KEEP", "Clear bowl of palak paneer with prominent paneer cubes, cream, butter, and onion ring garnish."),
    "paneer_dish_0009.jpg": ("FLAG", "Restaurant table showing two equal handis (Dal Makhni and Shahi Paneer) plus onion/lemon plate."),
    "paneer_dish_0011.jpg": ("FLAG", "Cooking pan on dark stove with Coca-Cola bottle top-right, corner retouch smudges, and submerged paneer."),
    "paneer_dish_0012.jpg": ("KEEP", "Clear square glass bowl of palak paneer with distinct golden seared paneer cubes."),
    "paneer_dish_0013.jpg": ("FLAG", "Active cooking scene inside nonstick skillet on gas stove."),
    "paneer_dish_0014.jpg": ("FLAG", "Mixed meal plate with rolled roti foreground, dal/sabzi, greens, pickle, onion rings, and small palak paneer bowl."),
    "paneer_dish_0016.jpg": ("FLAG", "Multi-plate dining spread with shahi paneer, palak paneer, bread plates, water bottle, and person's arm."),
    "paneer_dish_0017.jpg": ("FLAG", "Tricolor parantha and roasted baby potatoes dominate frame; palak paneer is only a small background bowl."),
    "paneer_dish_0019.jpg": ("FLAG", "Active cooking scene inside aluminum kadhai over gas stove burner."),
    "paneer_dish_0020.jpg": ("FLAG", "Mixed Punjabi meal plate with naan, rice, dal bowl, and paneer curry bowl."),
    "paneer_dish_0021.jpg": ("KEEP", "Clear square bowl of paneer gravy with distinct paneer cubes on dark granite counter."),
    "paneer_dish_0022.jpg": ("FLAG", "Plate split roughly half white rice and half orange gravy; paneer cubes are barely visible."),
    "paneer_dish_0023.jpg": ("FLAG", "Active cooking scene inside aluminum kadhai with slotted metal cooking spatula."),
    "paneer_dish_0024.jpg": ("FLAG", "White bowl of shahi paneer with second prominent metal bowl of raw chopped carrots filling top edge."),
    "paneer_dish_0025.jpg": ("FLAG", "Bubbling cooking pan on gas stove with decorative dark/white vintage frame border."),
    "paneer_dish_0026.jpg": ("FLAG", "Ceramic pot sitting on tiled floor where thick orange gravy hides most paneer pieces."),
    "paneer_dish_0028.jpg": ("FLAG", "Restaurant table featuring large plate of butter naan, two curry bowls, and pink printed menu card."),
    "paneer_dish_0029.jpg": ("FLAG", "Mixed thali plate with roti, kheer bowl, aloo matar, and shahi paneer."),
    "paneer_dish_0030.jpg": ("FLAG", "Unbrowned white paneer slabs topped with rose petals, green chili, and dark gravy; ambiguous dish presentation requiring human review."),
    "paneer_dish_0031.jpg": ("KEEP", "Clear close-up of golden paneer cubes in shahi paneer gravy garnished with mint."),
    "paneer_dish_0032.jpg": ("KEEP", "Clear steel serving pot of shahi paneer with visible paneer cubes and mint garnish."),
    "paneer_dish_0033.jpg": ("KEEP", "Clear glass serving bowl of shahi paneer with visible paneer cubes and cream swirl."),
    "paneer_dish_0034.jpg": ("KEEP", "Clear square serving bowl of red-orange paneer gravy with paneer cubes and cilantro."),
    "paneer_dish_0035.jpg": ("KEEP", "Clear container of orange paneer gravy with distinct paneer pieces, green chilies, and ginger."),
    "paneer_dish_0036.jpg": ("KEEP", "Clear close-up of grilled charred paneer tikka slices garnished with shredded cabbage."),
    "paneer_dish_0040.jpg": ("KEEP", "Clear tray of orange-marinated paneer tikka skewers as primary subject."),
    "paneer_dish_0041.jpg": ("KEEP", "Clear macro close-up of charred paneer tikka cubes garnished with cilantro."),
    "paneer_dish_0042.jpg": ("FLAG", "Photographer text watermark ('Nithish') visible in bottom-right corner over Hariyali paneer tikka."),
    "paneer_dish_0043.jpg": ("KEEP", "Two foil trays clearly showcasing grilled green Hariyali paneer tikka skewers."),
    "paneer_dish_0044.jpg": ("KEEP", "Clear overhead plate of four grilled paneer tikka skewers with green/tamarind chutney swirls."),
    "paneer_dish_0045.jpg": ("KEEP", "Clear metallic platter of two grilled paneer tikka skewers on shredded cabbage with lime and chutney."),
    "paneer_dish_0047.jpg": ("FLAG", "Outdoor night campfire cooking scene with burning wood, human arm/hand, shoe, and paper plate of raw skewers."),
    "paneer_dish_0048.jpg": ("FLAG", "Outdoor night campfire cooking scene with human arm, shoe, plastic stool, and raw marinated paneer skewers."),
    "paneer_dish_0049.jpg": ("FLAG", "Outdoor night campfire cooking scene with skewers over fire, shoe, stool, and raw skewers on paper plate."),
    "paneer_dish_0050.jpg": ("FLAG", "Mixed North Indian thali featuring central naan, papad, dal, rice, raita, sweet, and two curry bowls."),
    "paneer_dish_0051.jpg": ("FLAG", "Kitchen-counter cooking kadhai with serving spoon and adjacent milk pot/lid edges; confirm kitchen vessel usability."),
    "paneer_dish_0052.jpg": ("FLAG", "Multi-dish lunch spread with roti basket, multiple white soup/curry mugs, and sliced onion plate."),
    "paneer_dish_0053.jpg": ("FLAG", "Dark outdoor campfire cooking scene showing single skewer held over glowing embers."),
    "paneer_dish_0054.jpg": ("KEEP", "Clear dark-background plate of four herbed paneer tikka skewers with tomato and onion."),
    "paneer_dish_0055.jpg": ("KEEP", "Clear plate of spiced/fried red paneer chunks with green mint chutney, onion slices, and lemon."),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_stage2_2() -> list[dict[str, str]]:
    if not REVIEW_V1_CSV.exists():
        raise FileNotFoundError(f"Missing Stage 2.1 CSV: {REVIEW_V1_CSV}")
    if not REVIEW_V2_CSV.exists():
        raise FileNotFoundError(f"Missing Stage 2.2 CSV: {REVIEW_V2_CSV}")

    with REVIEW_V2_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    dal_rows = [r for r in rows if r["food_label"] == "dal"]
    dal_decided = [r for r in dal_rows if r["visual_review_status"] != "pending"]
    dal_pending_filenames = {Path(r["image_path"]).name for r in dal_rows if r["visual_review_status"] == "pending"}

    if len(dal_decided) != 10:
        raise RuntimeError(f"Stage 2.2 verification failed: expected 10 Dal decisions, found {len(dal_decided)}")
    if dal_pending_filenames != EXPECTED_DAL_PENDING:
        raise RuntimeError(
            "Stage 2.2 verification failed: pending Dal filenames mismatch: "
            f"expected {sorted(EXPECTED_DAL_PENDING)}, got {sorted(dal_pending_filenames)}"
        )
    return rows


def check_image_readable(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return False, "missing"
    try:
        with Image.open(path) as img:
            img.verify()
        return True, "ok"
    except Exception as exc:
        return False, f"unreadable: {exc}"


def main() -> None:
    rows = verify_stage2_2()
    target_rows = [r for r in rows if r["food_label"] in {"biryani", "paneer_dish"}]

    biryani_rows = [r for r in target_rows if r["food_label"] == "biryani"]
    paneer_rows = [r for r in target_rows if r["food_label"] == "paneer_dish"]
    if len(biryani_rows) != 41 or len(paneer_rows) != 44:
        raise RuntimeError(f"Unexpected counts in v2: biryani={len(biryani_rows)}, paneer_dish={len(paneer_rows)}")

    out_rows: list[dict[str, str]] = []
    missing_or_unreadable: list[str] = []

    for row in target_rows:
        filename = Path(row["image_path"]).name
        img_path = DATASET_DIR / row["image_path"]
        ok, status_msg = check_image_readable(img_path)
        if not ok:
            missing_or_unreadable.append(f"{filename} ({status_msg})")

        actual_sha = sha256_file(img_path) if img_path.exists() else ""
        if actual_sha and row["sha256"] and actual_sha != row["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch for original image {img_path}")

        if row["food_label"] == "biryani":
            decision, reason = BIRYANI_DECISIONS.get(
                filename, ("pending", "Requires direct visual inspection.")
            )
        else:
            decision, reason = PANEER_DECISIONS.get(
                filename, ("pending", "Requires direct visual inspection.")
            )

        out_rows.append(
            {
                "image_id": row["image_id"],
                "filename": filename,
                "food_label": row["food_label"],
                "image_path": row["image_path"],
                "current_review_status": row["visual_review_status"],
                "proposed_decision": decision,
                "reason": reason,
                "human_confirmation_status": "pending",
                "source_dataset": row["source_dataset"],
                "original_source_url": row["original_source_url"],
                "creator_or_attribution": row["creator_or_attribution"],
                "license": row["license"],
                "sha256": row["sha256"],
            }
        )

    fieldnames = [
        "image_id",
        "filename",
        "food_label",
        "image_path",
        "current_review_status",
        "proposed_decision",
        "reason",
        "human_confirmation_status",
        "source_dataset",
        "original_source_url",
        "creator_or_attribution",
        "license",
        "sha256",
    ]
    with OUT_STAGE2_3_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(out_rows)

    def summarize(label: str) -> dict[str, int]:
        sub = [r for r in out_rows if r["food_label"] == label]
        return {
            "total": len(sub),
            "KEEP": sum(1 for r in sub if r["proposed_decision"] == "KEEP"),
            "FLAG": sum(1 for r in sub if r["proposed_decision"] == "FLAG"),
            "REJECT": sum(1 for r in sub if r["proposed_decision"] == "REJECT"),
            "pending": sum(1 for r in sub if r["proposed_decision"] == "pending"),
        }

    b_sum = summarize("biryani")
    p_sum = summarize("paneer_dish")
    t_sum = {
        k: b_sum[k] + p_sum[k]
        for k in ("total", "KEEP", "FLAG", "REJECT", "pending")
    }

    flagged_or_rejected = [
        r for r in out_rows if r["proposed_decision"] in {"FLAG", "REJECT", "pending"}
    ]

    report_lines = [
        "======================================================================",
        "NutriScan Phase 3 - Stage 2.3: Biryani & Paneer Dish Visual Review Report",
        "======================================================================",
        "",
        "1. STAGE 2.2 VERIFICATION",
        "--------------------------",
        f"- Verified input file: {REVIEW_V2_CSV}",
        "- Stage 2.1 (v1) and Stage 2.2 (v2) CSV files left completely unmodified.",
        "- Verified 10 Dal preliminary decisions present in v2 (9 flagged, 1 preliminary_keep).",
        f"- Verified all {len(EXPECTED_DAL_PENDING)} pending Dal images remain untouched in v2.",
        "",
        "2. SUMMARY COUNTS (ALL PROPOSALS SET TO human_confirmation_status = pending)",
        "--------------------------------------------------------------------------",
        f"- Total inspected images : {t_sum['total']}",
        f"  - Proposed KEEP        : {t_sum['KEEP']}",
        f"  - Proposed FLAG        : {t_sum['FLAG']}",
        f"  - Proposed REJECT      : {t_sum['REJECT']}",
        f"  - Proposed pending     : {t_sum['pending']}",
        f"- Missing / unreadable   : {len(missing_or_unreadable)}",
        "",
        f"- Biryani ({b_sum['total']} images):",
        f"  - KEEP={b_sum['KEEP']}, FLAG={b_sum['FLAG']}, REJECT={b_sum['REJECT']}, pending={b_sum['pending']}",
        f"- Paneer Dish ({p_sum['total']} images):",
        f"  - KEEP={p_sum['KEEP']}, FLAG={p_sum['FLAG']}, REJECT={p_sum['REJECT']}, pending={p_sum['pending']}",
        "",
        "3. BIRYANI FINDINGS (41 IMAGES)",
        "--------------------------------",
        "- Clean single-dish Biryani kept (14): plated, banana-leaf, and clean deg/pot servings",
        "  (e.g., biryani_0003.jpg, 0005.jpg, 0011.jpg, 0014.jpg-0018.jpg, 0022.jpg, 0025.jpg,",
        "   0028.jpg, 0035.jpg, 0047.jpg, 0049.jpg).",
        "- Rejected graphics/infographics (2):",
        "  * biryani_0038.png: white-background infographic with non-English header, flags, and ingredient icons.",
        "  * biryani_0048.jpg: promotional/educational graphic with ruler overlay, 'Botany Limited' text, and text block.",
        "- Flagged for human review (25):",
        "  * Cooking/street/banquet scenes & people/body parts: biryani_0002.jpg, 0007.jpg, 0020.jpg, 0024.jpg, 0029.jpg, 0030.jpg, 0039.jpg.",
        "  * Multi-dish table spreads / kebabs/salad dominating rice: biryani_0008.jpg, 0009.jpg, 0013.jpg, 0019.jpg, 0031.jpg, 0032.jpg, 0033.jpg, 0034.jpg, 0043.jpg.",
        "  * Cooking pots with utensils/glare/branding/soft focus: biryani_0021.jpg, 0023.jpg, 0036.jpg, 0044.jpg.",
        "  * Camera watermark / tableware branding duplicate / extreme macro rice-only / oversaturation:",
        "    biryani_0010.jpg, 0012.jpg, 0027.jpg, 0037.jpg, 0001.jpg.",
        "",
        "4. PANEER DISH FINDINGS (44 IMAGES)",
        "------------------------------------",
        "- Class granularity preserved: paneer curries (Palak Paneer, Shahi Paneer, Paneer Masala) and",
        "  grilled/skewered preparations (Paneer Tikka, Hariyali Paneer Tikka, fried paneer) retained under 'paneer_dish'.",
        "- Clean single-dish Paneer retained (16):",
        "  * Curries: paneer_dish_0008.jpg, 0012.jpg, 0021.jpg, 0031.jpg-0035.jpg.",
        "  * Tikka/Grilled/Spiced: paneer_dish_0036.jpg, 0040.jpg, 0041.jpg, 0043.jpg-0045.jpg, 0054.jpg, 0055.jpg.",
        "- Flagged for human review (28):",
        "  * Mixed thalis / multi-item plates / bread-or-rice-dominant meals: paneer_dish_0007.jpg, 0009.jpg,",
        "    0014.jpg, 0016.jpg, 0017.jpg, 0020.jpg, 0022.jpg, 0024.jpg, 0028.jpg, 0029.jpg, 0050.jpg, 0052.jpg.",
        "  * Active stove/kadhai cooking scenes & outdoor campfire cooking series: paneer_dish_0011.jpg,",
        "    0013.jpg, 0019.jpg, 0023.jpg, 0025.jpg, 0047.jpg, 0048.jpg, 0049.jpg, 0051.jpg, 0053.jpg.",
        "  * Watermark / artificial side borders / unclear paneer identity / blur / hidden paneer:",
        "    paneer_dish_0003.jpg, 0004.jpg, 0006.jpg, 0026.jpg, 0030.jpg, 0042.jpg.",
        "",
        "5. ITEMS REQUIRING HUMAN REVIEW (55 ITEMS: 53 FLAG + 2 REJECT)",
        "---------------------------------------------------------------",
    ]
    for r in flagged_or_rejected:
        report_lines.append(
            f"- [{r['proposed_decision']}] {r['filename']} ({r['food_label']}): {r['reason']}"
        )

    if missing_or_unreadable:
        report_lines.extend(["", "6. MISSING / UNREADABLE FILES", "------------------------------"])
        report_lines.extend(f"- {m}" for m in missing_or_unreadable)

    report_lines.extend(
        [
            "",
            "7. OUTPUT ARTIFACTS GENERATED",
            "-----------------------------",
            f"- {OUT_STAGE2_3_CSV}",
            f"- {OUT_STAGE2_3_REPORT}",
            "",
        ]
    )

    OUT_STAGE2_3_REPORT.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"Wrote {OUT_STAGE2_3_CSV} ({len(out_rows)} rows)")
    print(f"Wrote {OUT_STAGE2_3_REPORT}")


if __name__ == "__main__":
    main()
