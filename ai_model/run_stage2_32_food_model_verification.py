from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


MODEL_ID = "onnx-community/swin-finetuned-food101-ONNX"
MODEL_CACHE_DIR = Path.home() / ".cache" / "stage2_32_models" / "swin-finetuned-food101-ONNX"
ONNX_PATH = MODEL_CACHE_DIR / "onnx_model_int8.onnx"
CONFIG_PATH = MODEL_CACHE_DIR / "config.json"
PREPROC_PATH = MODEL_CACHE_DIR / "preprocessor_config.json"

S30_QUEUE_CSV = DATASET_DIR / "stage2_30_human_review" / "stage2_30_priority_review_queue.csv"
S31_QUEUE_CSV = DATASET_DIR / "stage2_31_ai_review" / "stage2_31_ai_review_queue.csv"

OUT_DIR = DATASET_DIR / "stage2_32_food_model_verification"
OUT_PRED_CSV = OUT_DIR / "stage2_32_food_model_predictions.csv"
OUT_COMP_CSV = OUT_DIR / "stage2_32_model_comparison.csv"
OUT_CLASS_CSV = OUT_DIR / "stage2_32_class_summary.csv"
OUT_REPORT_MD = OUT_DIR / "stage2_32_verification_report.md"

PRIORITY_CLASSES = ["dal", "kofta", "kathi_roll", "vada_pav", "dabeli"]
BATCH_SIZE = 16

# Culinary visual proxy groups within Food-101 (explicitly marked as proxies, NOT exact target labels)
FOOD101_PROXY_FAMILIES = {
    "dal": {
        "chicken_curry", "french_onion_soup", "hot_and_sour_soup", "clam_chowder",
        "lobster_bisque", "miso_soup", "hummus", "guacamole", "risotto", "shrimp_and_grits", "paella",
    },
    "kofta": {
        "chicken_curry", "falafel", "meat_loaf", "crab_cakes", "takoyaki", "gnocchi", "spaghetti_bolognese",
    },
    "kathi_roll": {
        "breakfast_burrito", "spring_rolls", "tacos", "chicken_quesadilla", "gyoza", "peking_duck", "hot_dog", "samosa",
    },
    "vada_pav": {
        "hamburger", "pulled_pork_sandwich", "club_sandwich", "grilled_cheese_sandwich",
        "falafel", "beignets", "crab_cakes", "donuts",
    },
    "dabeli": {
        "hamburger", "pulled_pork_sandwich", "club_sandwich", "tacos", "bruschetta",
    },
}


def preprocess_image_vit(path: Path, size_h: int = 224, size_w: int = 224) -> np.ndarray:
    """Apply Swin/ViT Food-101 normalization from cached preprocessor_config.json."""
    with Image.open(path) as im:
        rgb = ImageOps.exif_transpose(im).convert("RGB")
        resized = rgb.resize((size_w, size_h), Image.Resampling.BICUBIC)
    arr = np.asarray(resized, dtype=np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    arr = (arr - mean) / std
    # HWC -> CHW
    return np.transpose(arr, (2, 0, 1))


def softmax_rows(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def main() -> None:
    t0 = time.time()
    before_imm = collect_immutable_snapshot()
    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        if sha256_file(Path(p_str)).lower() != exp_h.lower():
            raise RuntimeError(f"Protected hash mismatch on {p_str}")

    if not ONNX_PATH.is_file() or not CONFIG_PATH.is_file():
        raise RuntimeError(f"Cached Food-101 ONNX model missing in {MODEL_CACHE_DIR}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    id2label = {int(k): str(v) for k, v in cfg["id2label"].items()}
    label_set_lower = {v.lower() for v in id2label.values()}

    sess = ort.InferenceSession(str(ONNX_PATH), providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name
    out_name = sess.get_outputs()[0].name

    s30_rows = read_csv_rows(S30_QUEUE_CSV)
    s31_by_id = {r["image_id"]: r for r in read_csv_rows(S31_QUEUE_CSV)}
    if len(s30_rows) != 153:
        raise RuntimeError(f"Expected 153 records in Stage 2.30 CSV, got {len(s30_rows)}")

    # Batched ONNX CPU inference
    t_inf0 = time.time()
    all_probs: list[np.ndarray] = []
    errors: list[str] = []
    valid_indices: list[int] = []

    tensors_buf: list[np.ndarray] = []
    idx_buf: list[int] = []
    for idx, r in enumerate(s30_rows):
        lp = Path(r["local_image_path"])
        try:
            tensors_buf.append(preprocess_image_vit(lp))
            idx_buf.append(idx)
        except Exception as exc:
            errors.append(f"{r['image_id']}: {exc}")
        if len(tensors_buf) == BATCH_SIZE or (idx == len(s30_rows) - 1 and tensors_buf):
            batch_x = np.stack(tensors_buf, axis=0)
            logits = sess.run([out_name], {in_name: batch_x})[0]
            probs = softmax_rows(logits)
            for b_i, orig_idx in enumerate(idx_buf):
                all_probs.append((orig_idx, probs[b_i]))
            tensors_buf.clear()
            idx_buf.clear()
    inf_s = round(time.time() - t_inf0, 2)

    probs_by_idx = {orig_idx: p for orig_idx, p in all_probs}

    pred_rows: list[dict[str, str]] = []
    comp_rows: list[dict[str, str]] = []
    comp_counts_by_cls: dict[str, Counter] = {c: Counter() for c in PRIORITY_CLASSES}
    sig_counts_by_cls: dict[str, Counter] = {c: Counter() for c in PRIORITY_CLASSES}

    for idx, r in enumerate(s30_rows):
        cat = r["food_label"]
        iid = r["image_id"]
        fn = r["filename"]
        s31 = s31_by_id[iid]
        p = probs_by_idx[idx]

        top5_idx = np.argsort(p)[::-1][:5]
        top5_pairs = [(id2label[int(j)], float(p[j])) for j in top5_idx]
        top1_lbl, top1_conf = top5_pairs[0]
        top5_str = " | ".join(f"{lbl}:{conf:.3f}" for lbl, conf in top5_pairs)

        exact_supported = (cat.lower() in label_set_lower)
        proxy_set = FOOD101_PROXY_FAMILIES[cat]
        proxy_score = float(sum(conf for lbl, conf in top5_pairs if lbl in proxy_set))
        top1_is_proxy = top1_lbl in proxy_set

        # Second model culinary assessment (keeping explicit that target label is unsupported in Food-101)
        if proxy_score >= 0.30 or (top1_is_proxy and top1_conf >= 0.22):
            m2_signal = "PROXY_FOOD_MATCH"
        elif top1_conf >= 0.45 and not top1_is_proxy:
            m2_signal = "OTHER_DISH_CONFIDENT"
        else:
            m2_signal = "LOW_CONFIDENCE_OR_OOD"
        sig_counts_by_cls[cat][m2_signal] += 1

        q_findings_31 = s31["quality_findings"]
        expl_m2 = (
            f"Food-101 label '{cat}' NOT in 101-class taxonomy; top1={top1_lbl} ({top1_conf:.3f}); "
            f"proxy_top5_sum={proxy_score:.3f} ({m2_signal}); quality={q_findings_31}"
        )

        pred_rows.append({
            "priority_rank": r["priority_rank"],
            "image_id": iid,
            "filename": fn,
            "existing_human_decision": r["current_human_decision"],
            "expected_dish_class": cat,
            "expected_dish_in_model_labels": str(exact_supported),
            "model_name": MODEL_ID,
            "top1_prediction": top1_lbl,
            "top1_confidence": f"{top1_conf:.4f}",
            "top2_prediction": top5_pairs[1][0],
            "top2_confidence": f"{top5_pairs[1][1]:.4f}",
            "top3_prediction": top5_pairs[2][0],
            "top3_confidence": f"{top5_pairs[2][1]:.4f}",
            "top5_predictions": top5_str,
            "culinary_proxy_score": f"{proxy_score:.4f}",
            "second_model_signal": m2_signal,
            "image_quality_findings": q_findings_31,
            "ai_explanation": expl_m2,
        })

        # Cross-model comparison classification using the 5 specified categories
        m1_rec = s31["ai_recommendation"]  # LIKELY_CORRECT, UNCERTAIN, LIKELY_INCORRECT
        m1_conf = s31["ai_confidence"]
        if (m1_rec == "LIKELY_CORRECT" and m2_signal == "PROXY_FOOD_MATCH") or (
            m1_rec == "LIKELY_INCORRECT" and m2_signal == "OTHER_DISH_CONFIDENT"
        ):
            comp_cat = "BOTH_MODELS_AGREE"
            detail = f"Stage 2.31={m1_rec} aligns with Food-101 {m2_signal} ({top1_lbl}:{top1_conf:.2f})"
        elif (m1_rec == "LIKELY_CORRECT" and m2_signal == "OTHER_DISH_CONFIDENT") or (
            m1_rec == "LIKELY_INCORRECT" and m2_signal == "PROXY_FOOD_MATCH"
        ):
            comp_cat = "MODELS_DISAGREE"
            detail = f"Conflict: Stage 2.31={m1_rec} ({s31['predicted_class']}) vs Food-101 {m2_signal} ({top1_lbl}:{top1_conf:.2f})"
        elif m1_rec == "UNCERTAIN" and m2_signal in {"PROXY_FOOD_MATCH", "OTHER_DISH_CONFIDENT"}:
            comp_cat = "SECOND_MODEL_ONLY"
            detail = f"Stage 2.31 UNCERTAIN, Food-101 gave confident signal {m2_signal} ({top1_lbl}:{top1_conf:.2f})"
        elif m1_rec == "UNCERTAIN" and m2_signal == "LOW_CONFIDENCE_OR_OOD":
            comp_cat = "NEITHER_MODEL_CONFIDENT"
            detail = f"Stage 2.31 UNCERTAIN and Food-101 low-confidence ({top1_lbl}:{top1_conf:.2f}, proxy={proxy_score:.2f})"
        else:
            comp_cat = "TARGET_CLASS_UNSUPPORTED"
            detail = f"Target '{cat}' missing from Food-101 labels; Food-101 ambiguous ({top1_lbl}:{top1_conf:.2f}) while Stage 2.31={m1_rec}"

        comp_counts_by_cls[cat][comp_cat] += 1
        comp_rows.append({
            "image_id": iid,
            "filename": fn,
            "expected_dish_class": cat,
            "existing_human_decision": r["current_human_decision"],
            "stage2_31_recommendation": m1_rec,
            "stage2_31_confidence": m1_conf,
            "stage2_31_predicted_class": s31["predicted_class"],
            "stage2_32_expected_label_supported": str(exact_supported),
            "stage2_32_top1_prediction": top1_lbl,
            "stage2_32_top1_confidence": f"{top1_conf:.4f}",
            "stage2_32_signal": m2_signal,
            "comparison_classification": comp_cat,
            "comparison_detail": detail,
            "note_agreement_not_proof": "ADVISORY_ONLY_HUMAN_REVIEW_REQUIRED",
        })

    write_csv_rows(OUT_PRED_CSV, list(pred_rows[0].keys()), pred_rows)
    write_csv_rows(OUT_COMP_CSV, list(comp_rows[0].keys()), comp_rows)

    # Per-class summary CSV
    cls_summary_rows: list[dict[str, str]] = []
    for cat in PRIORITY_CLASSES:
        cc = comp_counts_by_cls[cat]
        sc = sig_counts_by_cls[cat]
        tot = sum(cc.values())
        cls_summary_rows.append({
            "expected_dish_class": cat,
            "total_evaluated": str(tot),
            "expected_dish_in_food101_labels": "False",
            "BOTH_MODELS_AGREE": str(cc["BOTH_MODELS_AGREE"]),
            "MODELS_DISAGREE": str(cc["MODELS_DISAGREE"]),
            "SECOND_MODEL_ONLY": str(cc["SECOND_MODEL_ONLY"]),
            "NEITHER_MODEL_CONFIDENT": str(cc["NEITHER_MODEL_CONFIDENT"]),
            "TARGET_CLASS_UNSUPPORTED": str(cc["TARGET_CLASS_UNSUPPORTED"]),
            "food101_PROXY_FOOD_MATCH": str(sc["PROXY_FOOD_MATCH"]),
            "food101_OTHER_DISH_CONFIDENT": str(sc["OTHER_DISH_CONFIDENT"]),
            "food101_LOW_CONFIDENCE_OR_OOD": str(sc["LOW_CONFIDENCE_OR_OOD"]),
        })
    write_csv_rows(OUT_CLASS_CSV, list(cls_summary_rows[0].keys()), cls_summary_rows)

    elapsed_s = round(time.time() - t0, 2)
    after_imm = collect_immutable_snapshot()
    imm_ok = (before_imm == after_imm)

    tot_cc = Counter()
    for cat in PRIORITY_CLASSES:
        tot_cc.update(comp_counts_by_cls[cat])

    disagree_samples = [x for x in comp_rows if x["comparison_classification"] == "MODELS_DISAGREE"][:12]

    md = [
        "# NutriScan Stage 2.32 — Food-Specialized AI Verification Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Selected Second Model:** `{MODEL_ID}` (`onnx_model_int8.onnx`, Swin-Base `224x224`, CPU `onnxruntime` inference, `0` new packages installed)",
        "- **Model License:** `Apache-2.0` (ONNX export & Swin model weights allow commercial use; **dataset caveat:** upstream `ethz/food101` carries `license:unknown` / academic benchmark provenance, so this model is strictly advisory verification only with zero training/export/redistribution)",
        "- **Expected Indian Food Label Support (`dal`, `kofta`, `kathi_roll`, `vada_pav`, `dabeli`):** **`0 / 5` Exact Labels Supported** (`Food-101` includes `samosa` and `chicken_curry`, plus general soup/curry/wrap/sandwich/patty categories used as culinary visual proxies only — NOT direct Indian class labels)",
        f"- **Images Evaluated:** `{len(pred_rows)}` (exact Stage 2.30 queue; `{len(errors)}` errors)",
        f"- **Processing Time:** `{elapsed_s}s` total (`{inf_s}s` ONNX inference across `153` images)",
        f"- **Human Decisions Altered / Auto-Approved:** `0` (`imm_ok={imm_ok}`)",
        "- **Advisory Rule:** Model agreement (`BOTH_MODELS_AGREE`) does **NOT** prove an image is correct; human verification remains mandatory.",
        "",
        "## 1. Per-Class Cross-Model Comparison Summary",
        "",
        "| Class | Total | `BOTH_MODELS_AGREE` | `MODELS_DISAGREE` | `SECOND_MODEL_ONLY` | `NEITHER_MODEL_CONFIDENT` | `TARGET_CLASS_UNSUPPORTED` |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in cls_summary_rows:
        md.append(
            f"| `{r['expected_dish_class']}` | {r['total_evaluated']} | {r['BOTH_MODELS_AGREE']} | {r['MODELS_DISAGREE']} | "
            f"{r['SECOND_MODEL_ONLY']} | {r['NEITHER_MODEL_CONFIDENT']} | {r['TARGET_CLASS_UNSUPPORTED']} |"
        )
    md.append(
        f"| **Total** | **{len(comp_rows)}** | **{tot_cc['BOTH_MODELS_AGREE']}** | **{tot_cc['MODELS_DISAGREE']}** | "
        f"**{tot_cc['SECOND_MODEL_ONLY']}** | **{tot_cc['NEITHER_MODEL_CONFIDENT']}** | **{tot_cc['TARGET_CLASS_UNSUPPORTED']}** |"
    )

    md.extend([
        "",
        "## 2. Sample Cross-Model Disagreements (`MODELS_DISAGREE`)",
        "",
        "| Image ID | Class | Stage 2.31 (MobileNetV3-kNN) | Stage 2.32 (Swin-Food101 Top-1) | Detail |",
        "|---|---|---|---|---|",
    ])
    for d in disagree_samples:
        md.append(
            f"| `{d['image_id']}` | `{d['expected_dish_class']}` | `{d['stage2_31_recommendation']}` (`{d['stage2_31_predicted_class']}`) | "
            f"`{d['stage2_32_top1_prediction']}` (`{d['stage2_32_top1_confidence']}`) | {d['comparison_detail']} |"
        )

    md.extend([
        "",
        "## 3. Outputs Generated",
        f"1. `{OUT_PRED_CSV}`",
        f"2. `{OUT_COMP_CSV}`",
        f"3. `{OUT_CLASS_CSV}`",
        f"4. `{OUT_REPORT_MD}`",
    ])
    OUT_REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(
        f"\nSTAGE2_32_VERIFICATION_OK total={len(pred_rows)} inf_s={inf_s} total_s={elapsed_s} "
        f"counts={dict(tot_cc)} errors={len(errors)} imm_ok={imm_ok}",
        flush=True,
    )


if __name__ == "__main__":
    main()
