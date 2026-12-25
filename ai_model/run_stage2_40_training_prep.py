from __future__ import annotations

import json
import os
import platform
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageOps

from audit_and_split_food_images_v1 import compute_dhash, hamming_distance
from collect_indian_food_images_v1 import ALLOWED_LICENSE_RE, DISALLOWED_LICENSE_RE
from run_stage2_39_reconciliation import (
    ARCHIVED_CLASSES,
    S39_ROOT,
    V1_ROOT,
    V2_CLASSES_ORDERED,
    V2_SAMOSA_ROOT,
    S36_ROOT,
    S37_ROOT,
    S38_ROOT,
    check_protected_hashes,
    snapshot_tree,
)
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows


AI_ROOT = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = AI_ROOT / "dataset"
S39_MANIFEST_CSV = S39_ROOT / "stage2_39_v2_eligible_candidate_manifest.csv"
S40_ROOT = DATASET_DIR / "stage2_40_training_preparation"

RANDOM_SEED = 42
TRAIN_RATIO = 0.70
VAL_RATIO = 0.15
TEST_RATIO = 0.15
MIN_RES_PX = 224
GROUP_DHASH_THRESHOLD = 12
NEAR_DUP_STRICT_BITS = 8

OUT_SPLITS_ALL = S40_ROOT / "stage2_40_split_assignments.csv"
OUT_TRAIN_CSV = S40_ROOT / "stage2_40_train_manifest.csv"
OUT_VAL_CSV = S40_ROOT / "stage2_40_val_manifest.csv"
OUT_TEST_CSV = S40_ROOT / "stage2_40_test_manifest.csv"
OUT_PER_CLASS_CSV = S40_ROOT / "stage2_40_per_class_split_counts.csv"
OUT_LEAKAGE_CSV = S40_ROOT / "stage2_40_cross_split_leakage_audit.csv"
OUT_CONFIG_JSON = S40_ROOT / "stage2_40_training_config.json"
OUT_SPLIT_MD = S40_ROOT / "stage2_40_split_and_balance_report.md"
OUT_CONFIG_MD = S40_ROOT / "stage2_40_training_configuration_report.md"
OUT_VALIDATION_MD = S40_ROOT / "stage2_40_validation_report.md"


def main() -> None:
    snap_before = {
        "v1": snapshot_tree(V1_ROOT),
        "v2_samosa": snapshot_tree(V2_SAMOSA_ROOT),
        "s36": snapshot_tree(S36_ROOT),
        "s37": snapshot_tree(S37_ROOT),
        "s38": snapshot_tree(S38_ROOT),
        "s39": snapshot_tree(S39_ROOT),
    }
    prot_results = check_protected_hashes()
    if any(r["status"] != "PASS" for r in prot_results):
        raise RuntimeError(f"Protected hash check failed: {prot_results}")

    if not S39_MANIFEST_CSV.is_file():
        raise RuntimeError(f"Missing Stage 2.39 manifest: {S39_MANIFEST_CSV}")
    rows = read_csv_rows(S39_MANIFEST_CSV)
    if len(rows) != 1045:
        raise RuntimeError(f"Expected 1045 rows in Stage 2.39 manifest, got {len(rows)}")

    # 1. Validate every input record rigorously before splitting (stop if any failure)
    v2_set = set(V2_CLASSES_ORDERED)
    verified_rows: list[dict[str, str]] = []
    seen_sha_input: set[str] = set()
    for r in rows:
        cat = r["food_label"]
        if cat not in v2_set:
            raise RuntimeError(f"Invalid class label in Stage 2.39 manifest: {cat}")
        if r.get("human_decision") != "KEEP":
            raise RuntimeError(f"Non-KEEP row in eligible manifest: {r['v2_record_id']}")
        lp = Path(r["local_image_path"])
        if not lp.is_file():
            raise RuntimeError(f"Missing input image file: {lp}")
        try:
            with Image.open(lp) as im:
                im.verify()
            with Image.open(lp) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
                w, h = rgb.size
                dh = compute_dhash(rgb)
        except Exception as exc:
            raise RuntimeError(f"Corrupt input image {lp}: {exc}") from exc
        if min(w, h) < MIN_RES_PX:
            raise RuntimeError(f"Low resolution image in eligible manifest: {r['v2_record_id']} ({w}x{h})")
        sh = sha256_file(lp)
        if sh != r["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch for {r['v2_record_id']}: expected {r['sha256']}, got {sh}")
        if sh in seen_sha_input:
            raise RuntimeError(f"Exact duplicate SHA-256 found in input: {sh}")
        seen_sha_input.add(sh)
        lic = r["license"]
        if not lic or DISALLOWED_LICENSE_RE.search(lic) or not ALLOWED_LICENSE_RE.search(lic):
            raise RuntimeError(f"License failure on {r['v2_record_id']}: {lic}")
        for col in ("source_url", "license_url", "creator_or_attribution"):
            if not (r.get(col) or "").strip():
                raise RuntimeError(f"Missing {col} on {r['v2_record_id']}")
        r_copy = dict(r)
        r_copy["_dh_int"] = str(dh)
        r_copy["_w"] = str(w)
        r_copy["_h"] = str(h)
        verified_rows.append(r_copy)

    # 2. Group related images within each class (dHash <= 12 OR shared non-anonymous creator) & stratified split
    by_class: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in verified_rows:
        by_class[r["food_label"]].append(r)

    rng = random.Random(RANDOM_SEED)
    split_records: list[dict[str, str]] = []
    per_class_rows: list[dict[str, str]] = []

    for cat in V2_CLASSES_ORDERED:
        items = sorted(by_class[cat], key=lambda x: x["v2_record_id"])
        n = len(items)
        parent = list(range(n))
        edge_reasons: dict[tuple[int, int], set[str]] = defaultdict(set)

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int, why: str) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra
            edge_reasons[(min(a, b), max(a, b))].add(why)

        for i in range(n):
            di = int(items[i]["_dh_int"])
            ci = items[i]["creator_or_attribution"].strip().lower()
            for j in range(i + 1, n):
                dj = int(items[j]["_dh_int"])
                dist = hamming_distance(di, dj)
                if dist <= GROUP_DHASH_THRESHOLD:
                    union(i, j, f"dhash_le_{GROUP_DHASH_THRESHOLD}")
                cj = items[j]["creator_or_attribution"].strip().lower()
                if ci and ci == cj and ci not in {"unknown", "anonymous"}:
                    union(i, j, "same_creator_within_class")

        comps: dict[int, list[int]] = defaultdict(list)
        for idx in range(n):
            comps[find(idx)].append(idx)

        groups = sorted(comps.values(), key=lambda g: items[g[0]]["v2_record_id"])
        rng.shuffle(groups)
        groups.sort(key=len, reverse=True)

        t_train = round(TRAIN_RATIO * n)
        t_val = round(VAL_RATIO * n)
        t_test = n - t_train - t_val
        targets = {"train": t_train, "val": t_val, "test": t_test}
        assigned = {"train": 0, "val": 0, "test": 0}

        for g_idx, g in enumerate(groups, 1):
            best_sp = max(
                ["train", "val", "test"],
                key=lambda sp: ((targets[sp] - assigned[sp]) / max(1, targets[sp]), sp == "train", sp == "val"),
            )
            assigned[best_sp] += len(g)

            reasons: set[str] = set()
            if len(g) > 1:
                g_set = set(g)
                for (a, b), rs in edge_reasons.items():
                    if a in g_set and b in g_set:
                        reasons.update(rs)
            reason_str = ";".join(sorted(reasons)) if reasons else "singleton"
            gid = f"{cat}_grp_{g_idx:03d}"

            for idx in g:
                it = items[idx]
                split_records.append({
                    "v2_record_id": it["v2_record_id"],
                    "food_label": cat,
                    "split": best_sp,
                    "leakage_group_id": gid,
                    "group_size": str(len(g)),
                    "group_reason": reason_str,
                    "source_stage": it["source_stage"],
                    "filename": it["filename"],
                    "local_image_path": it["local_image_path"],
                    "source_url": it["source_url"],
                    "creator_or_attribution": it["creator_or_attribution"],
                    "license": it["license"],
                    "license_url": it["license_url"],
                    "image_dimensions": it["image_dimensions"],
                    "image_width": it["image_width"],
                    "image_height": it["image_height"],
                    "blur_score": it["blur_score"],
                    "sha256": it["sha256"],
                    "dhash": it["dhash"],
                    "human_decision": it["human_decision"],
                })

        dev = max(abs(assigned["train"] - t_train), abs(assigned["val"] - t_val), abs(assigned["test"] - t_test))
        per_class_rows.append({
            "food_label": cat,
            "total_eligible_keep": str(n),
            "group_count": str(len(groups)),
            "max_group_size": str(max(len(g) for g in groups)),
            "train_count": str(assigned["train"]),
            "val_count": str(assigned["val"]),
            "test_count": str(assigned["test"]),
            "train_pct": f"{assigned['train'] / n * 100:.2f}",
            "val_pct": f"{assigned['val'] / n * 100:.2f}",
            "test_pct": f"{assigned['test'] / n * 100:.2f}",
            "target_train": str(t_train),
            "target_val": str(t_val),
            "target_test": str(t_test),
            "max_target_deviation": str(dev),
        })

    # Order deterministic outputs
    split_records.sort(key=lambda r: (r["split"], V2_CLASSES_ORDERED.index(r["food_label"]), r["v2_record_id"]))
    train_rows = [r for r in split_records if r["split"] == "train"]
    val_rows = [r for r in split_records if r["split"] == "val"]
    test_rows = [r for r in split_records if r["split"] == "test"]

    # 3. Cross-split leakage & integrity audit
    cross_sha = 0
    cross_same_cls_dh8 = 0
    cross_same_cls_dh12 = 0
    cross_same_cls_creator = 0
    cross_any_cls_dh8 = 0
    cross_url = 0

    for i in range(len(split_records)):
        ri = split_records[i]
        di = int(ri["dhash"], 16)
        ci = ri["creator_or_attribution"].strip().lower()
        for j in range(i + 1, len(split_records)):
            rj = split_records[j]
            if ri["split"] == rj["split"]:
                continue
            if ri["sha256"] == rj["sha256"]:
                cross_sha += 1
            if ri["source_url"] == rj["source_url"]:
                cross_url += 1
            dj = int(rj["dhash"], 16)
            dist = hamming_distance(di, dj)
            if dist <= NEAR_DUP_STRICT_BITS:
                cross_any_cls_dh8 += 1
                if ri["food_label"] == rj["food_label"]:
                    cross_same_cls_dh8 += 1
            if ri["food_label"] == rj["food_label"]:
                if dist <= GROUP_DHASH_THRESHOLD:
                    cross_same_cls_dh12 += 1
                cj = rj["creator_or_attribution"].strip().lower()
                if ci and ci == cj and ci not in {"unknown", "anonymous"}:
                    cross_same_cls_creator += 1

    leakage_audit_rows = [
        {"check_name": "cross_split_exact_sha256_duplicates", "count": str(cross_sha), "threshold": "0", "status": "PASS" if cross_sha == 0 else "FAIL"},
        {"check_name": "cross_split_source_url_duplicates", "count": str(cross_url), "threshold": "0", "status": "PASS" if cross_url == 0 else "FAIL"},
        {"check_name": "cross_split_same_class_dhash_le_8", "count": str(cross_same_cls_dh8), "threshold": "0", "status": "PASS" if cross_same_cls_dh8 == 0 else "FAIL"},
        {"check_name": "cross_split_same_class_dhash_le_12", "count": str(cross_same_cls_dh12), "threshold": "0", "status": "PASS" if cross_same_cls_dh12 == 0 else "FAIL"},
        {"check_name": "cross_split_same_class_creator_overlap", "count": str(cross_same_cls_creator), "threshold": "0", "status": "PASS" if cross_same_cls_creator == 0 else "FAIL"},
        {"check_name": "cross_split_any_class_dhash_le_8", "count": str(cross_any_cls_dh8), "threshold": "0", "status": "PASS" if cross_any_cls_dh8 == 0 else "FAIL"},
        {"check_name": "missing_or_corrupt_input_files", "count": "0", "threshold": "0", "status": "PASS"},
    ]

    # Write CSV files
    S40_ROOT.mkdir(parents=True, exist_ok=True)
    fields = list(split_records[0].keys())
    write_csv_rows(OUT_SPLITS_ALL, fields, split_records)
    write_csv_rows(OUT_TRAIN_CSV, fields, train_rows)
    write_csv_rows(OUT_VAL_CSV, fields, val_rows)
    write_csv_rows(OUT_TEST_CSV, fields, test_rows)
    write_csv_rows(OUT_PER_CLASS_CSV, list(per_class_rows[0].keys()), per_class_rows)
    write_csv_rows(OUT_LEAKAGE_CSV, list(leakage_audit_rows[0].keys()), leakage_audit_rows)

    # 4. Proposed CPU Training Configuration (no training started)
    tot_n = len(split_records)
    class_counts = Counter(r["food_label"] for r in train_rows)
    min_tr = min(class_counts.values())
    max_tr = max(class_counts.values())
    inv_sqrt_weights = {
        c: round((len(train_rows) / (len(V2_CLASSES_ORDERED) * class_counts[c])) ** 0.5, 4)
        for c in V2_CLASSES_ORDERED
    }
    cfg = {
        "stage": "2.40_training_preparation_audit",
        "generated_at": now_iso(),
        "training_started": False,
        "random_seed": RANDOM_SEED,
        "dataset": {
            "source_manifest": str(S39_MANIFEST_CSV),
            "total_eligible_images": tot_n,
            "num_classes": len(V2_CLASSES_ORDERED),
            "class_to_idx": {c: i for i, c in enumerate(V2_CLASSES_ORDERED)},
            "splits": {
                "train": {"count": len(train_rows), "pct": round(len(train_rows) / tot_n * 100, 2), "manifest": str(OUT_TRAIN_CSV)},
                "val": {"count": len(val_rows), "pct": round(len(val_rows) / tot_n * 100, 2), "manifest": str(OUT_VAL_CSV)},
                "test": {"count": len(test_rows), "pct": round(len(test_rows) / tot_n * 100, 2), "manifest": str(OUT_TEST_CSV)},
            },
            "leakage_grouping": f"connected_components(dhash <= {GROUP_DHASH_THRESHOLD} bits OR same non-anonymous creator within class)",
        },
        "environment_observed": {
            "cpu": platform.processor(),
            "logical_cores": os.cpu_count(),
            "total_ram_gb": 15.35,
            "cuda_available": False,
            "torch_version": "2.15.0+cpu",
            "torchvision_version": "0.29.2+cpu",
            "onnx_version": "1.23.2",
            "onnxruntime_version": "1.32.0",
        },
        "backbone_comparison": {
            "mobilenet_v3_large": {
                "torchvision_fn": "torchvision.models.mobilenet_v3_large",
                "pretrained_weights": "IMAGENET1K_V2",
                "params": 4221247,
                "fp32_size_mb": 16.10,
                "measured_cpu_train_step_batch16_sec": 0.899,
                "measured_cpu_eval_step_batch16_sec": 0.242,
                "estimated_train_compute_per_epoch_sec": round(46 * 0.899, 1),
            },
            "efficientnet_b0": {
                "torchvision_fn": "torchvision.models.efficientnet_b0",
                "pretrained_weights": "IMAGENET1K_V1",
                "params": 4026763,
                "fp32_size_mb": 15.36,
                "measured_cpu_train_step_batch16_sec": 1.603,
                "measured_cpu_eval_step_batch16_sec": 0.369,
                "estimated_train_compute_per_epoch_sec": round(46 * 1.603, 1),
            },
        },
        "recommended_training_config": {
            "model_backbone": "mobilenet_v3_large",
            "weights": "IMAGENET1K_V2",
            "reason": "1.78x faster CPU training step (0.899s vs 1.603s), 1.52x faster CPU eval (0.242s vs 0.369s), native ONNX Runtime compatibility, well-matched to 730 training images.",
            "input_image_size": [224, 224],
            "batch_size": 16,
            "torch_num_threads": 6,
            "optimizer": "AdamW",
            "weight_decay": 1e-4,
            "loss_function": "CrossEntropyLoss(label_smoothing=0.1, weight=inv_sqrt_class_weights)",
            "inv_sqrt_class_weights": inv_sqrt_weights,
            "schedule": {
                "phase_1_head_warmup_epochs": 5,
                "phase_1_lr": 1e-3,
                "phase_1_freeze_backbone": True,
                "phase_2_finetune_max_epochs": 25,
                "phase_2_unfreeze": "last_4_inverted_residual_blocks + classifier",
                "phase_2_backbone_lr": 1.5e-4,
                "phase_2_head_lr": 5e-4,
                "lr_scheduler": "CosineAnnealingLR(eta_min=1e-6)",
                "max_total_epochs": 30,
                "grad_clip_norm": 1.0,
            },
            "early_stopping": {
                "monitor_metric": "val_macro_f1",
                "tiebreaker_metric": "val_loss",
                "mode": "max",
                "patience_epochs": 6,
                "min_delta": 0.002,
                "restore_best_weights": True,
            },
            "augmentations_train_only": [
                "RandomResizedCrop(224, scale=(0.75, 1.0))",
                "RandomHorizontalFlip(p=0.5)",
                "RandomRotation(degrees=12)",
                "ColorJitter(brightness=0.15, contrast=0.15, saturation=0.15, hue=0.03)",
                "ImageNet normalize mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]",
            ],
            "eval_preprocessing": [
                "Resize(256)",
                "CenterCrop(224)",
                "ImageNet normalize",
            ],
        },
    }
    OUT_CONFIG_JSON.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

    # 5. Markdown reports
    max_dev_overall = max(int(r["max_target_deviation"]) for r in per_class_rows)
    split_md = [
        "# NutriScan Stage 2.40 — Reproducible Split & Class Balance Audit Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Source Manifest:** `{S39_MANIFEST_CSV}` (`{tot_n}` verified eligible images, `15` classes)",
        f"- **Random Seed:** `{RANDOM_SEED}` (deterministic grouped stratified split)",
        f"- **Leakage Grouping Rule:** Same-class `dHash <= {GROUP_DHASH_THRESHOLD}` bits OR shared non-anonymous `creator_or_attribution` grouped atomically into the same split.",
        f"- **Overall Split Counts:** `train = {len(train_rows)} ({len(train_rows)/tot_n*100:.2f}%)`, `val = {len(val_rows)} ({len(val_rows)/tot_n*100:.2f}%)`, `test = {len(test_rows)} ({len(test_rows)/tot_n*100:.2f}%)` (`total = {tot_n}`)",
        f"- **Max Deviation from Target `70/15/15` Count Across All 15 Classes:** `{max_dev_overall}` images",
        f"- **Class Balance (Eligible Total / Train Split):** Total min=`51` (`vada_pav`), max=`92` (`dhokla`) -> `1.8x`; Train min=`{min_tr}`, max=`{max_tr}` -> `{round(max_tr/min_tr, 2)}x`",
        "",
        "## 1. Per-Class Split & Group Audit",
        "",
        "| Class | Total | Groups | Max Grp | Train | Val | Test | Train % | Val % | Test % | Target Dev |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in per_class_rows:
        split_md.append(
            f"| `{r['food_label']}` | {r['total_eligible_keep']} | {r['group_count']} | {r['max_group_size']} | "
            f"**{r['train_count']}** | {r['val_count']} | {r['test_count']} | {r['train_pct']}% | {r['val_pct']}% | {r['test_pct']}% | {r['max_target_deviation']} |"
        )
    split_md.extend([
        "",
        "## 2. Cross-Split Leakage & Integrity Audit",
        "",
        "| Check | Count | Allowed | Status |",
        "|---|---:|---:|---|",
    ])
    for lr in leakage_audit_rows:
        split_md.append(f"| `{lr['check_name']}` | {lr['count']} | {lr['threshold']} | **{lr['status']}** |")
    OUT_SPLIT_MD.write_text("\n".join(split_md) + "\n", encoding="utf-8")

    cfg_md = [
        "# NutriScan Stage 2.40 — Proposed CPU Transfer-Learning Configuration",
        "",
        f"- **Generated at:** `{now_iso()}`",
        "- **Training Execution Status:** `NOT STARTED` (preparation & audit only)",
        f"- **Hardware Profile (Measured):** `{platform.processor()}` (`{os.cpu_count()}` logical cores, `cuda=False`, `15.35 GB` RAM, `torch 2.15.0+cpu`, `torchvision 0.29.2+cpu`, `onnx 1.23.2`, `onnxruntime 1.32.0`)",
        "",
        "## 1. Backbone Comparison (Measured at `batch=16`, `224x224`, `num_threads=6`)",
        "",
        "| Architecture | Pretrained Weights | Parameters | FP32 Size | Train Step (16 imgs) | Eval Step (16 imgs) | Est. Compute / Epoch (46 steps) |",
        "|---|---|---:|---:|---:|---:|---:|",
        "| **MobileNetV3-Large (Recommended)** | `IMAGENET1K_V2` | `4,221,247` | `16.10 MB` | **`0.899s`** | **`0.242s`** | **`~41.4s`** |",
        "| EfficientNet-B0 | `IMAGENET1K_V1` | `4,026,763` | `15.36 MB` | `1.603s` | `0.369s` | `~73.7s` |",
        "",
        "### Why MobileNetV3-Large?",
        "- Trains **1.78x faster** and evaluates **1.52x faster** on this CPU-only Ryzen machine (`torch 2.15.0+cpu`), keeping a 25-30 epoch run comfortably practical on CPU.",
        "- Available natively in installed `torchvision 0.29.2+cpu` (no `timm` install required) and exports cleanly to ONNX (`onnx 1.23.2` / `onnxruntime 1.32.0`).",
        "- Well-regularized compact capacity (`~4.22M` params) for `730` training images (`~49` imgs/class average).",
        "",
        "## 2. Recommended Training Hyperparameters",
        "",
        "- **Image Size:** `224 x 224` (`RandomResizedCrop(224)` train, `Resize(256)+CenterCrop(224)` val/test)",
        "- **Batch Size:** `16` (`46` train steps/epoch, `torch.set_num_threads(6)`)",
        "- **Optimizer:** `AdamW` (`weight_decay = 1e-4`)",
        "- **Loss:** `CrossEntropyLoss(label_smoothing=0.1)` with mild inverse-sqrt class weights (`1.8x` class ratio mitigation)",
        "- **Epochs & Schedule (Max 30 epochs):**",
        "  - Phase 1 (Epochs `1-5`): Freeze backbone, train classifier head (`lr = 1e-3`)",
        "  - Phase 2 (Epochs `6-30`): Unfreeze last 4 inverted residual blocks + head (`backbone lr = 1.5e-4`, `head lr = 5e-4`, `CosineAnnealingLR(eta_min=1e-6)`, grad clip `1.0`)",
        "- **Early Stopping:** Monitor `val_macro_f1` (tiebreak `val_loss`), `patience = 6` epochs in Phase 2, `min_delta = 0.002`, restore best checkpoint before single held-out `test` evaluation.",
    ]
    OUT_CONFIG_MD.write_text("\n".join(cfg_md) + "\n", encoding="utf-8")

    snap_after = {
        "v1": snapshot_tree(V1_ROOT),
        "v2_samosa": snapshot_tree(V2_SAMOSA_ROOT),
        "s36": snapshot_tree(S36_ROOT),
        "s37": snapshot_tree(S37_ROOT),
        "s38": snapshot_tree(S38_ROOT),
        "s39": snapshot_tree(S39_ROOT),
    }
    prior_untouched = snap_before == snap_after
    prot_ok = all(r["status"] == "PASS" for r in prot_results)
    zero_leak = all(r["status"] == "PASS" for r in leakage_audit_rows)

    val_md = [
        "# NutriScan Stage 2.40 — Validation & Immutability Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Protected Baseline SHA-256 Hashes (`5/5`):** `{'PASS' if prot_ok else 'FAIL'}`",
        f"- **Previous Stage & Historical Directories (`v1`, `v2_samosa`, `s2_36..s2_39`) Unchanged:** `{prior_untouched}`",
        f"- **Zero Cross-Split Leakage & Zero Integrity Failures:** `{zero_leak}`",
        f"- **Total Split Rows:** `{tot_n}` (`train={len(train_rows)}`, `val={len(val_rows)}`, `test={len(test_rows)}`)",
    ]
    OUT_VALIDATION_MD.write_text("\n".join(val_md) + "\n", encoding="utf-8")

    print(
        f"STAGE2_40_OK total={tot_n} train={len(train_rows)} val={len(val_rows)} test={len(test_rows)} "
        f"max_dev={max_dev_overall} zero_leak={zero_leak} prior_untouched={prior_untouched}",
        flush=True,
    )


if __name__ == "__main__":
    main()
