from __future__ import annotations

import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import torch
import torchvision
from PIL import Image, ImageDraw, ImageFont, ImageOps

from audit_and_split_food_images_v1 import compute_blur_score, compute_dhash, hamming_distance
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_31_ai_review"
SHEETS_DIR = OUT_DIR / "contact_sheets"
OUT_CSV = OUT_DIR / "stage2_31_ai_review_queue.csv"
OUT_REPORT_MD = OUT_DIR / "stage2_31_ai_review_report.md"

S29_KEEP_MANIFEST_CSV = DATASET_DIR / "reconciled_stage2_25_v1" / "reconciled_active_keep_manifest_v1.csv"
S29_LICENSE_CSV = DATASET_DIR / "stage2_29_training_readiness" / "stage2_29_license_provenance_report.csv"
S30_QUEUE_CSV = DATASET_DIR / "stage2_30_human_review" / "stage2_30_priority_review_queue.csv"

PRIORITY_CLASSES = ["dal", "kofta", "kathi_roll", "vada_pav", "dabeli"]
BATCH_SIZE_INFER = 16
SHEET_BATCH_SIZE = 12  # 4 x 3

MIXED_DISH_RE = re.compile(
    r"\b(?:thali|platter|combo|feast|buffet|meal|bento|spread|served\s+with|and\s+naan|and\s+roti|and\s+rice|pakora\s+and)\b",
    re.I,
)
PACKAGED_OR_NON_DISH_TEXT_RE = re.compile(
    r"\b(?:packet|packaging|raw\s+seeds|raw\s+lentils|flour|dough\s+only|recipe\s+card|screenshot|menu\s+card|illustration|cartoon|clipart)\b",
    re.I,
)
IMAGENET_NONFOOD_OR_UI = {
    "web site", "monitor", "screen", "desktop computer", "laptop", "notebook", "menu",
    "book jacket", "comic book", "scoreboard", "street sign", "envelope", "crossword puzzle",
    "jigsaw puzzle", "binder", "packet", "carton", "plastic bag", "shopping basket",
    "cellular telephone", "iPod", "television", "digital clock",
}
IMAGENET_MULTI_OR_TABLE = {"dining table", "restaurant", "cafeteria", "buffet"}
IMAGENET_FOOD_POSITIVE = {
    "soup bowl", "plate", "wok", "frying pan", "Dutch oven", "Crock Pot", "hot pot",
    "burrito", "hotdog", "cheeseburger", "bagel", "pretzel", "meat loaf", "mashed potato",
    "guacamole", "consomme", "potpie", "pizza", "ice cream", "bakery", "dough", "French loaf",
    "chocolate sauce", "carbonara", "egg nog", "trifle", "strawberry", "mushroom", "cucumber",
    "broccoli", "cauliflower", "bell pepper", "ladle", "wooden spoon", "tray",
}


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


def detect_screenshot_or_collage_signal(rgb: Image.Image) -> tuple[bool, float, str]:
    """Detect uniform margins, sharp white/black divider bands typical of screenshots or collages."""
    small = rgb.resize((160, 160), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32)
    row_std = arr.std(axis=(1, 2))
    col_std = arr.std(axis=(0, 2))
    flat_row_frac = float(np.mean(row_std < 3.5))
    flat_col_frac = float(np.mean(col_std < 3.5))
    flat_max = max(flat_row_frac, flat_col_frac)
    if flat_max >= 0.22:
        return True, round(flat_max, 3), f"flat_margin_or_divider_band={flat_max:.2f}"
    return False, round(flat_max, 3), ""


@torch.no_grad()
def extract_features_batched(
    model: torch.nn.Module,
    preprocess,
    paths: list[Path],
    batch_size: int = 16,
) -> tuple[np.ndarray, np.ndarray]:
    """Run frozen MobileNetV3Large in batches returning (L2-normed embeddings [N, 960], probs [N, 1000])."""
    feats_list: list[np.ndarray] = []
    probs_list: list[np.ndarray] = []

    for start in range(0, len(paths), batch_size):
        batch_paths = paths[start : start + batch_size]
        tensors = []
        for p in batch_paths:
            with Image.open(p) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
                tensors.append(preprocess(rgb))
        x = torch.stack(tensors, dim=0)
        # Extract frozen backbone pooled features before classifier
        feat = model.features(x)
        feat = model.avgpool(feat)
        feat_flat = torch.flatten(feat, 1)
        logits = model.classifier(feat_flat)
        probs = torch.softmax(logits, dim=1)

        emb = feat_flat.cpu().numpy()
        norms = np.linalg.norm(emb, axis=1, keepdims=True) + 1e-8
        emb_norm = emb / norms

        feats_list.append(emb_norm)
        probs_list.append(probs.cpu().numpy())

    return np.vstack(feats_list), np.vstack(probs_list)


def render_ai_contact_sheet(food_label: str, batch_idx: int, total_batches: int, items: list[dict], out_path: Path) -> None:
    cols = 4
    tile_w = 450
    tile_h = 425
    margin = 20
    header_h = 72
    canvas_w = margin * 2 + cols * tile_w + (cols - 1) * 14
    actual_rows = max(1, (len(items) + cols - 1) // cols)
    canvas_h = header_h + margin + actual_rows * tile_h + (actual_rows - 1) * 14 + margin

    canvas = Image.new("RGB", (canvas_w, canvas_h), (244, 246, 250))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(22)
    f_sub = load_font(14)
    f_id = load_font(13)
    f_small = load_font(11)

    draw.rectangle([0, 0, canvas_w, header_h], fill=(20, 30, 44))
    draw.text(
        (margin, 12),
        f"NutriScan Stage 2.31 AI-Assisted Review  |  Class: {food_label}  |  Batch {batch_idx}/{total_batches}",
        fill=(255, 255, 255),
        font=f_title,
    )
    draw.text(
        (margin, 44),
        "Advisory AI predictions only (NEVER auto-KEEP). Verify dish, framing, quality, and license, then record final_human_decision in stage2_31_ai_review_queue.csv",
        fill=(185, 205, 225),
        font=f_sub,
    )

    rec_colors = {
        "LIKELY_CORRECT": ((22, 163, 74), (240, 253, 244)),
        "UNCERTAIN": ((217, 119, 6), (255, 251, 235)),
        "LIKELY_INCORRECT": ((220, 38, 38), (254, 242, 242)),
    }

    for i, item in enumerate(items):
        r_idx = i // cols
        c_idx = i % cols
        x0 = margin + c_idx * (tile_w + 14)
        y0 = header_h + margin + r_idx * (tile_h + 14)
        x1 = x0 + tile_w
        y1 = y0 + tile_h

        rec_lbl = item["ai_recommendation"]
        badge_col, card_tint = rec_colors[rec_lbl]
        draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255), outline=badge_col, width=3)

        # Top recommendation bar
        draw.rectangle([x0, y0, x1, y0 + 28], fill=badge_col)
        slot_s = item["contact_sheet_slot"].split()[-1]
        draw.text(
            (x0 + 8, y0 + 6),
            f"{slot_s}  {rec_lbl} ({item['ai_confidence']})  |  Orig: {item['existing_human_decision']}",
            fill=(255, 255, 255),
            font=f_id,
        )

        # Thumbnail
        tb_w = tile_w - 16
        tb_h = 228
        tx0 = x0 + 8
        ty0 = y0 + 34
        draw.rectangle([tx0, ty0, tx0 + tb_w, ty0 + tb_h], fill=(235, 238, 242))
        with Image.open(item["local_image_path"]) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((tb_w, tb_h), Image.Resampling.LANCZOS)
            canvas.paste(rgb, (tx0 + (tb_w - rgb.width) // 2, ty0 + (tb_h - rgb.height) // 2))

        ly = ty0 + tb_h + 8
        draw.text((x0 + 8, ly), f"ID: {item['image_id']}  |  File: {item['filename']}"[:56], fill=(20, 25, 30), font=f_id)
        ly += 19
        match_s = "MATCH" if item["target_class_match"] == "True" else "MISMATCH"
        draw.text(
            (x0 + 8, ly),
            f"Pred: {item['predicted_class']} ({match_s}) | Dim: {item['image_dimensions']} | Blur: {item['blur_score']}"[:62],
            fill=(55, 65, 81),
            font=f_small,
        )
        ly += 17
        draw.text(
            (x0 + 8, ly),
            f"ImageNet: {item['imagenet_top3']}"[:62],
            fill=(75, 85, 99),
            font=f_small,
        )
        ly += 17
        draw.text(
            (x0 + 8, ly),
            f"Lic (Indep): {item['license']} [{item['license_verification_status']}]"[:62],
            fill=(55, 65, 81),
            font=f_small,
        )
        ly += 18
        draw.rectangle([x0 + 6, ly, x1 - 6, y1 - 8], fill=card_tint, outline=badge_col, width=1)
        draw.text((x0 + 10, ly + 4), f"Quality: {item['quality_findings']}"[:58], fill=(31, 41, 55), font=f_small)
        draw.text((x0 + 10, ly + 20), f"AI: {item['ai_explanation']}"[:58], fill=(31, 41, 55), font=f_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def main() -> None:
    t0 = time.time()
    before_imm = collect_immutable_snapshot()
    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        if sha256_file(Path(p_str)).lower() != exp_h.lower():
            raise RuntimeError(f"Protected hash mismatch on {p_str}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load frozen lightweight pretrained model (MobileNetV3-Large IMAGENET1K_V2, CPU-only, 0 training)
    weights = torchvision.models.MobileNet_V3_Large_Weights.IMAGENET1K_V2
    model = torchvision.models.mobilenet_v3_large(weights=weights).eval()
    preprocess = weights.transforms()
    imnet_cats = weights.meta["categories"]

    # 2. Load human-verified KEEP gallery (849 images) as frozen cosine-similarity reference index
    keep_rows = read_csv_rows(S29_KEEP_MANIFEST_CSV)
    keep_paths = [Path(r["image_path"]) for r in keep_rows]
    keep_labels = [r["food_label"] for r in keep_rows]
    keep_dhashes = [int(r["dhash"], 16) for r in keep_rows]
    keep_shas = {r["sha256"]: r["filename"] for r in keep_rows}

    t_emb0 = time.time()
    keep_embs, _ = extract_features_batched(model, preprocess, keep_paths, batch_size=32)
    print(f"Embedded {len(keep_rows)} verified KEEP references in {time.time() - t_emb0:.1f}s.", flush=True)

    # 3. Load 153 Stage 2.30 priority records + independent license verification table
    s30_rows = read_csv_rows(S30_QUEUE_CSV)
    lic_by_fn = {
        (r["food_label"], r["filename"]): r
        for r in read_csv_rows(S29_LICENSE_CSV)
        if r["food_label"] in PRIORITY_CLASSES and r["human_decision"] in {"FLAG", "pending"}
    }

    cand_paths = [Path(r["local_image_path"]) for r in s30_rows]
    t_cand0 = time.time()
    cand_embs, cand_probs = extract_features_batched(model, preprocess, cand_paths, batch_size=BATCH_SIZE_INFER)
    print(f"Evaluated {len(s30_rows)} priority candidates in {time.time() - t_cand0:.1f}s.", flush=True)

    # Cosine similarity matrix: [153, 849]
    sim_mat = cand_embs @ keep_embs.T

    # Compute candidate SHA-256 & dHash for duplicate checks against KEEP + siblings
    cand_hashes: list[str] = []
    cand_dhashes: list[int] = []
    for p in cand_paths:
        cand_hashes.append(sha256_file(p))
        with Image.open(p) as im:
            cand_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))

    evaluated_by_class: dict[str, list[dict]] = defaultdict(list)
    errors_list: list[str] = []
    rec_counts_by_class: dict[str, Counter] = {c: Counter() for c in PRIORITY_CLASSES}

    for i, r in enumerate(s30_rows):
        target_cls = r["food_label"]
        lp = Path(r["local_image_path"])
        try:
            with Image.open(lp) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
                w, h = rgb.size
                blur = round(compute_blur_score(rgb), 2)
                is_sc_hint, flat_val, sc_note = detect_screenshot_or_collage_signal(rgb)
        except Exception as exc:
            errors_list.append(f"{r['image_id']}: {exc}")
            continue

        # A. ImageNet top-3 semantic labels
        p_vec = cand_probs[i]
        top_idx = np.argsort(p_vec)[::-1][:5]
        imnet_top3 = " | ".join(f"{imnet_cats[idx]}:{p_vec[idx]:.2f}" for idx in top_idx[:3])
        imnet_nonfood_prob = float(sum(p_vec[idx] for idx in top_idx if imnet_cats[idx] in IMAGENET_NONFOOD_OR_UI))
        imnet_multi_prob = float(sum(p_vec[idx] for idx in top_idx if imnet_cats[idx] in IMAGENET_MULTI_OR_TABLE))
        imnet_food_prob = float(sum(p_vec[idx] for idx in top_idx if imnet_cats[idx] in IMAGENET_FOOD_POSITIVE))

        # B. k-NN (k=15) temperature-weighted cosine vote against 849 KEEP references
        sims = sim_mat[i]
        nn_idx = np.argsort(sims)[::-1][:15]
        class_scores: dict[str, float] = {c: 0.0 for c in PRIORITY_ORDER}
        class_sims_top: dict[str, list[float]] = defaultdict(list)
        for j in nn_idx:
            lbl = keep_labels[j]
            s_val = float(sims[j])
            class_sims_top[lbl].append(s_val)
            class_scores[lbl] += float(np.exp((s_val - 0.5) * 12.0))

        total_vote = sum(class_scores.values()) + 1e-8
        class_probs = {c: v / total_vote for c, v in class_scores.items()}
        predicted_cls = max(class_probs, key=lambda k: class_probs[k])
        target_prob = class_probs[target_cls]
        pred_prob = class_probs[predicted_cls]
        target_match = (predicted_cls == target_cls)

        target_sim_all = sims[np.array([lbl == target_cls for lbl in keep_labels])]
        target_top3_sim = float(np.mean(np.sort(target_sim_all)[::-1][:3]))
        other_sim_all = sims[np.array([lbl != target_cls for lbl in keep_labels])]
        other_top3_sim = float(np.mean(np.sort(other_sim_all)[::-1][:3]))
        sim_margin = target_top3_sim - other_top3_sim

        # C. Duplicate checks (vs 849 KEEP and vs earlier Stage 2.30 siblings)
        dup_finding = ""
        exact_dup = cand_hashes[i] in keep_shas
        if exact_dup:
            dup_finding = f"EXACT_SHA_MATCH_KEEP:{keep_shas[cand_hashes[i]]}"
        else:
            min_keep_d = min(hamming_distance(cand_dhashes[i], kd) for kd in keep_dhashes)
            sib_dists = [hamming_distance(cand_dhashes[i], cand_dhashes[k]) for k in range(len(s30_rows)) if k != i]
            min_sib_d = min(sib_dists) if sib_dists else 64
            min_d = min(min_keep_d, min_sib_d)
            if min_d <= 8:
                dup_finding = f"NEAR_DUP_DHASH_{min_d}"
            elif min_d <= 12:
                dup_finding = f"CLOSE_SIBLING_DHASH_{min_d}"

        # D. Resolution, blur, aspect & metadata text hints
        aspect = max(w / max(1, h), h / max(1, w))
        q_findings: list[str] = []
        if min(w, h) < 224:
            q_findings.append(f"LOW_RES_LT224({w}x{h})")
        elif min(w, h) < 400:
            q_findings.append(f"SMALL_RES_LT400({w}x{h})")
        if blur < 45.0:
            q_findings.append(f"HARD_BLUR({blur})")
        elif blur < 100.0:
            q_findings.append(f"SOFT_BLUR({blur})")
        if aspect > 3.0:
            q_findings.append(f"EXTREME_ASPECT({aspect:.2f})")
        if is_sc_hint:
            q_findings.append(f"SCREENSHOT_OR_DIVIDER_HINT({flat_val})")
        if imnet_nonfood_prob >= 0.25:
            q_findings.append(f"NONFOOD_OR_UI_SIGNAL({imnet_nonfood_prob:.2f})")
        if imnet_multi_prob >= 0.22 or MIXED_DISH_RE.search(f"{r['source_url']} {r['filename']}"):
            q_findings.append("MULTI_DISH_OR_PLATTER_HINT")
        if PACKAGED_OR_NON_DISH_TEXT_RE.search(f"{r['source_url']} {r['filename']}"):
            q_findings.append("PACKAGED_OR_NON_SINGLE_DISH_HINT")
        if dup_finding:
            q_findings.append(dup_finding)

        # E. AI Recommendation (independent of license verification)
        hard_reject_signals = (
            min(w, h) < 224
            or blur < 45.0
            or aspect > 3.0
            or exact_dup
            or (dup_finding.startswith("NEAR_DUP_DHASH_") and int(dup_finding.rsplit("_", 1)[1]) <= 6)
            or (imnet_nonfood_prob >= 0.35 and target_top3_sim < 0.56)
            or (not target_match and pred_prob >= 0.42 and sim_margin <= -0.04)
            or PACKAGED_OR_NON_DISH_TEXT_RE.search(f"{r['source_url']} {r['filename']}") is not None
        )
        uncertain_signals = (
            r["existing_human_decision" if "existing_human_decision" in r else "current_human_decision"] == "FLAG"
            or blur < 100.0
            or min(w, h) < 400
            or is_sc_hint
            or imnet_nonfood_prob >= 0.20
            or imnet_multi_prob >= 0.22
            or bool(MIXED_DISH_RE.search(f"{r['source_url']} {r['filename']}"))
            or bool(dup_finding)
            or not target_match
            or target_prob < 0.35
            or target_top3_sim < 0.57
        )

        if hard_reject_signals:
            ai_rec = "LIKELY_INCORRECT"
            conf = min(0.97, max(0.55, 0.50 + abs(sim_margin) * 2.0 + (0.25 if imnet_nonfood_prob >= 0.35 else 0.0)))
        elif not uncertain_signals:
            ai_rec = "LIKELY_CORRECT"
            conf = min(0.95, max(0.55, 0.45 * target_prob + 0.55 * min(1.0, (target_top3_sim - 0.40) / 0.45)))
        else:
            ai_rec = "UNCERTAIN"
            conf = round(0.40 + 0.35 * target_prob, 3)

        rec_counts_by_class[target_cls][ai_rec] += 1

        # Independent license metadata (NEVER enters ai_rec calculation)
        lic_meta = lic_by_fn.get((target_cls, r["filename"]), {})
        lic_ok_str = "VERIFIED_COMMERCIAL" if lic_meta.get("commercial_license_verified") == "True" else "NEEDS_LICENSE_CHECK"
        if lic_ok_str == "VERIFIED_COMMERCIAL" and lic_meta.get("has_explicit_license_url") != "True":
            lic_ok_str = "VERIFIED_NO_URL_META"

        expl_parts = [
            f"kNN target={target_cls} prob={target_prob:.2f}, top_sim={target_top3_sim:.2f} (margin={sim_margin:+.2f})",
            f"pred={predicted_cls}",
        ]
        if q_findings:
            expl_parts.append("flags=" + "+".join(q_findings))
        else:
            expl_parts.append("clean single-dish framing & sharpness")

        evaluated_by_class[target_cls].append({
            "priority_rank": r["priority_rank"],
            "image_id": r["image_id"],
            "food_label": target_cls,
            "filename": r["filename"],
            "existing_human_decision": r["current_human_decision"],
            "ai_recommendation": ai_rec,
            "ai_confidence": f"{conf:.3f}",
            "predicted_class": predicted_cls,
            "target_class_match": str(target_match),
            "target_top3_cosine_sim": f"{target_top3_sim:.3f}",
            "imagenet_top3": imnet_top3,
            "image_dimensions": r["image_dimensions"],
            "blur_score": str(blur),
            "quality_findings": "|".join(q_findings) if q_findings else "OK",
            "ai_explanation": "; ".join(expl_parts),
            "license_verification_status": lic_ok_str,
            "license": r["license"],
            "creator_or_attribution": r["creator_or_attribution"],
            "source_url": r["source_url"],
            "final_human_decision": "",
            "reviewer_notes": "",
            "local_image_path": r["local_image_path"],
        })

    # 4. Write CSV & generate class-wise AI contact sheets
    out_rows: list[dict[str, str]] = []
    sheet_summary: list[dict[str, str]] = []
    rec_rank = {"LIKELY_CORRECT": 0, "UNCERTAIN": 1, "LIKELY_INCORRECT": 2}

    for cat in PRIORITY_CLASSES:
        items = sorted(
            evaluated_by_class[cat],
            key=lambda x: (0 if x["existing_human_decision"] == "FLAG" else 1, rec_rank[x["ai_recommendation"]], -float(x["ai_confidence"])),
        )
        n_batches = max(1, (len(items) + SHEET_BATCH_SIZE - 1) // SHEET_BATCH_SIZE)
        for b_idx in range(n_batches):
            batch = items[b_idx * SHEET_BATCH_SIZE : (b_idx + 1) * SHEET_BATCH_SIZE]
            sh_name = f"{cat}_ai_batch_{b_idx + 1:02d}.png"
            rel_sh = f"contact_sheets/{cat}/{sh_name}"
            sh_path = SHEETS_DIR / cat / sh_name
            for sl, it in enumerate(batch, 1):
                it["contact_sheet_file"] = rel_sh
                it["contact_sheet_slot"] = f"{cat}_ai_batch_{b_idx + 1:02d} #{sl:02d}"
                out_rows.append(it)
            render_ai_contact_sheet(cat, b_idx + 1, n_batches, batch, sh_path)
            sheet_summary.append({
                "food_label": cat,
                "sheet": rel_sh,
                "tiles": str(len(batch)),
                "likely_correct": str(sum(1 for x in batch if x["ai_recommendation"] == "LIKELY_CORRECT")),
                "uncertain": str(sum(1 for x in batch if x["ai_recommendation"] == "UNCERTAIN")),
                "likely_incorrect": str(sum(1 for x in batch if x["ai_recommendation"] == "LIKELY_INCORRECT")),
            })

    cols = list(out_rows[0].keys())
    write_csv_rows(OUT_CSV, cols, out_rows)

    elapsed_s = round(time.time() - t0, 2)
    after_imm = collect_immutable_snapshot()
    imm_ok = (before_imm == after_imm)

    tot_lc = sum(rec_counts_by_class[c]["LIKELY_CORRECT"] for c in PRIORITY_CLASSES)
    tot_un = sum(rec_counts_by_class[c]["UNCERTAIN"] for c in PRIORITY_CLASSES)
    tot_li = sum(rec_counts_by_class[c]["LIKELY_INCORRECT"] for c in PRIORITY_CLASSES)

    md = [
        "# NutriScan Stage 2.31 — AI-Assisted Human Review Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Model Selected:** Frozen `torchvision.models.mobilenet_v3_large` (`MobileNet_V3_Large_Weights.IMAGENET1K_V2`, CPU-only, `5,483,032` parameters, zero training/fine-tuning/augmentation)",
        f"- **Assessment Method:** Batched frozen feature embeddings (`batch_size={BATCH_SIZE_INFER}`) + k-NN cosine voting against `849` human-verified `KEEP` references + ImageNet-1K UI/food/table probabilities + PIL clarity/screenshot/dHash checks (license metadata kept strictly decoupled)",
        f"- **NOVA Model Usage:** `NONE` (protected baseline untouched)",
        f"- **Total Evaluated Items:** `{len(out_rows)}` (`149 pending` + `4 FLAG`)",
        f"- **Total Summary Counts:** `LIKELY_CORRECT={tot_lc}`, `UNCERTAIN={tot_un}`, `LIKELY_INCORRECT={tot_li}`",
        f"- **Processing Time:** `{elapsed_s}s`",
        f"- **Errors Encountered:** `{len(errors_list)}`",
        f"- **Auto-Approved Decisions (`KEEP`):** `0` (`final_human_decision` and `reviewer_notes` left 100% blank; existing decisions preserved)",
        f"- **Protected Assets & Prior Datasets Preserved:** `{imm_ok}`",
        "",
        "## 1. Per-Class AI Recommendation Summary",
        "",
        "| Priority | Class | Total Evaluated | `LIKELY_CORRECT` | `UNCERTAIN` | `LIKELY_INCORRECT` | Short to 50 KEEP (2.29) |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    short_map = {"dal": 1, "kofta": 10, "kathi_roll": 17, "vada_pav": 8, "dabeli": 35}
    for p_i, cat in enumerate(PRIORITY_CLASSES, 1):
        c = rec_counts_by_class[cat]
        tot_c = sum(c.values())
        md.append(
            f"| {p_i} | `{cat}` | {tot_c} | **{c['LIKELY_CORRECT']}** | **{c['UNCERTAIN']}** | **{c['LIKELY_INCORRECT']}** | {short_map[cat]} |"
        )

    md.extend([
        "",
        "## 2. Contact Sheet Index (`15` Annotated Sheets)",
        "",
        "| Class | Contact Sheet | Tiles | `LIKELY_CORRECT` | `UNCERTAIN` | `LIKELY_INCORRECT` |",
        "|---|---|---:|---:|---:|---:|",
    ])
    for s in sheet_summary:
        md.append(f"| `{s['food_label']}` | `{s['sheet']}` | {s['tiles']} | {s['likely_correct']} | {s['uncertain']} | {s['likely_incorrect']} |")

    md.extend([
        "",
        "## 3. Outputs & Human Review Instructions",
        f"- **Review CSV:** `{OUT_CSV}`",
        f"- **Annotated Contact Sheets:** `{SHEETS_DIR}`",
        "- **Important:** AI recommendations are advisory triage only (`green=LIKELY_CORRECT`, `amber=UNCERTAIN`, `red=LIKELY_INCORRECT`). Review the tiles and record your own `KEEP` / `FLAG` / `REJECT` in **`final_human_decision`** and notes in **`reviewer_notes`**.",
    ])
    OUT_REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(
        f"\nSTAGE2_31_AI_REVIEW_OK total={len(out_rows)} LC={tot_lc} UN={tot_un} LI={tot_li} time_s={elapsed_s} errors={len(errors_list)} imm_ok={imm_ok}",
        flush=True,
    )


if __name__ == "__main__":
    main()
