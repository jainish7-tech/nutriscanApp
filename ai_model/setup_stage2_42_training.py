from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from run_stage2_39_reconciliation import V2_CLASSES_ORDERED, check_protected_hashes
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file


AI_ROOT = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = AI_ROOT / "dataset"
S39_DIR = DATASET_DIR / "stage2_39_final_reconciliation"
S40_DIR = DATASET_DIR / "stage2_40_training_preparation"
S41_DIR = DATASET_DIR / "stage2_41_final_readiness"

S39_MANIFEST = S39_DIR / "stage2_39_v2_eligible_candidate_manifest.csv"
S40_ALL = S40_DIR / "stage2_40_split_assignments.csv"
S40_TRAIN = S40_DIR / "stage2_40_train_manifest.csv"
S40_VAL = S40_DIR / "stage2_40_val_manifest.csv"
S40_TEST = S40_DIR / "stage2_40_test_manifest.csv"
S40_CFG = S40_DIR / "stage2_40_training_config.json"

PRETRAINED_CKPT_PATH = Path(r"C:\Users\Jainish\.cache\torch\hub\checkpoints\mobilenet_v3_large-5c1a4163.pth")
EXPECTED_PRETRAINED_SHA256 = "5c1a416349c4cf298f2a6a5e2600ed0ee55e604713578f5e74e6bc8bcaef7997"

MODEL_V2_DIR = AI_ROOT / "models" / "food_recognition_v2_mobilenetv3"
CKPT_DIR = MODEL_V2_DIR / "checkpoints"
REPORTS_DIR = MODEL_V2_DIR / "reports"

OUT_CONFIG_SNAPSHOT = MODEL_V2_DIR / "training_config_snapshot.json"
OUT_CLASS_MAPPING = MODEL_V2_DIR / "class_mapping.json"
OUT_SETUP_REPORT = REPORTS_DIR / "stage2_42_setup_report.md"


def main() -> None:
    # 1. Verify no previous trained model already occupies target directory
    if MODEL_V2_DIR.exists():
        existing_weights = [
            p for p in MODEL_V2_DIR.rglob("*")
            if p.is_file() and p.suffix.lower() in {".pt", ".pth", ".onnx", ".joblib", ".pkl", ".safetensors"}
        ]
        if existing_weights:
            raise RuntimeError(f"Output directory already contains trained model files: {existing_weights}")

    # 2. Verify 5 protected SHA-256 hashes & pretrained cache
    prot_results = check_protected_hashes()
    if any(r["status"] != "PASS" for r in prot_results):
        raise RuntimeError(f"Protected SHA-256 check failed: {prot_results}")

    if not PRETRAINED_CKPT_PATH.is_file():
        raise RuntimeError(f"Cached MobileNetV3-Large checkpoint missing: {PRETRAINED_CKPT_PATH}")
    ckpt_sha = sha256_file(PRETRAINED_CKPT_PATH).lower()
    if ckpt_sha != EXPECTED_PRETRAINED_SHA256:
        raise RuntimeError(f"Pretrained checkpoint SHA-256 mismatch: expected {EXPECTED_PRETRAINED_SHA256}, got {ckpt_sha}")

    # 3. Verify Stage 2.39 & Stage 2.40 inputs read-only
    s39_rows = read_csv_rows(S39_MANIFEST)
    s40_all = read_csv_rows(S40_ALL)
    s40_tr = read_csv_rows(S40_TRAIN)
    s40_va = read_csv_rows(S40_VAL)
    s40_te = read_csv_rows(S40_TEST)
    s40_cfg = json.loads(S40_CFG.read_text(encoding="utf-8"))

    if len(s39_rows) != 1045 or len(s40_all) != 1045:
        raise RuntimeError(f"Unexpected dataset count: s39={len(s39_rows)}, s40={len(s40_all)}")
    if len(s40_tr) != 730 or len(s40_va) != 156 or len(s40_te) != 159:
        raise RuntimeError(f"Unexpected split sizes: tr={len(s40_tr)}, va={len(s40_va)}, te={len(s40_te)}")

    # Create versioned output directory & subdirectories cleanly
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # 4. Write class_mapping.json
    tr_c = Counter(r["food_label"] for r in s40_tr)
    va_c = Counter(r["food_label"] for r in s40_va)
    te_c = Counter(r["food_label"] for r in s40_te)
    tot_c = Counter(r["food_label"] for r in s40_all)
    inv_sqrt_w = s40_cfg["recommended_training_config"]["inv_sqrt_class_weights"]

    class_to_idx = {c: i for i, c in enumerate(V2_CLASSES_ORDERED)}
    idx_to_class = {str(i): c for i, c in enumerate(V2_CLASSES_ORDERED)}
    class_mapping = {
        "schema_version": "nutriscan_food_v2_15class",
        "generated_at": now_iso(),
        "num_classes": len(V2_CLASSES_ORDERED),
        "class_to_idx": class_to_idx,
        "idx_to_class": idx_to_class,
        "per_class_details": [
            {
                "class_index": i,
                "class_name": c,
                "display_name": c.replace("_", " ").title(),
                "total_count": tot_c[c],
                "train_count": tr_c[c],
                "val_count": va_c[c],
                "test_count": te_c[c],
                "loss_weight_inv_sqrt": inv_sqrt_w[c],
            }
            for i, c in enumerate(V2_CLASSES_ORDERED)
        ],
    }
    OUT_CLASS_MAPPING.write_text(json.dumps(class_mapping, indent=2), encoding="utf-8")

    # 5. Write training_config_snapshot.json (immutable copy of Stage 2.40 config + Stage 2.42 versioned output paths)
    snapshot = {
        "stage": "2.42_final_training_setup",
        "generated_at": now_iso(),
        "training_executed": False,
        "requires_explicit_approval_flag": "--approve-training",
        "source_stage2_40_config_sha256": sha256_file(S40_CFG),
        "random_seed": s40_cfg["random_seed"],
        "output_paths": {
            "model_version_dir": str(MODEL_V2_DIR),
            "checkpoints_dir": str(CKPT_DIR),
            "best_checkpoint_path": str(CKPT_DIR / "best_mobilenetv3_large.pt"),
            "last_checkpoint_path": str(CKPT_DIR / "last_mobilenetv3_large.pt"),
            "reports_dir": str(REPORTS_DIR),
            "history_csv_path": str(REPORTS_DIR / "training_history.csv"),
            "history_json_path": str(REPORTS_DIR / "training_history.json"),
            "final_test_evaluation_json": str(REPORTS_DIR / "final_test_evaluation.json"),
            "final_evaluation_report_md": str(REPORTS_DIR / "final_evaluation_report.md"),
            "class_mapping_path": str(OUT_CLASS_MAPPING),
            "nova_model_preserved_separate": str(AI_ROOT / "models" / "nova_model.joblib"),
        },
        "pretrained_checkpoint": {
            "identifier": "torchvision.models.MobileNet_V3_Large_Weights.IMAGENET1K_V2",
            "local_cache_path": str(PRETRAINED_CKPT_PATH),
            "local_cache_sha256": ckpt_sha,
            "local_cache_bytes": PRETRAINED_CKPT_PATH.stat().st_size,
            "offline_loading_only": True,
        },
        "dataset": s40_cfg["dataset"],
        "training": s40_cfg["recommended_training_config"],
        "test_set_isolation_policy": "HELD_OUT_FINAL_EVAL_ONLY_AFTER_EARLY_STOPPING",
    }
    OUT_CONFIG_SNAPSHOT.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

    # 6. Write setup report
    rep_lines = [
        "# NutriScan Stage 2.42 — Final Training Setup Report (PRE-TRAINING ONLY)",
        "",
        f"- **Generated at:** `{now_iso()}`",
        "- **Training Status:** **`NOT STARTED`** (waiting for explicit approval before executing `train_food_recognition_v2_mobilenetv3.py --approve-training`)",
        f"- **Versioned Output Directory:** `{MODEL_V2_DIR}` (`0` pre-existing trained weights)",
        f"- **Dataset & Splits Verified:** `{len(s39_rows)}` eligible images (`train={len(s40_tr)}`, `val={len(s40_va)}`, `test={len(s40_te)}`, `15` classes, `seed=42`)",
        f"- **Pretrained Checkpoint Verified Offline:** `{PRETRAINED_CKPT_PATH}` (`SHA-256={ckpt_sha}`)",
        "- **Configuration:** `MobileNetV3-Large` (`IMAGENET1K_V2`), `224x224`, `batch_size=16`, `AdamW(weight_decay=0.0001)`, Phase 1 warmup `5` epochs frozen (`lr=0.001`), Phase 2 fine-tune max `25` epochs (`backbone lr=0.00015`, `head lr=0.0005`, `CosineAnnealingLR`), early stopping on `val_macro_f1` (`patience=6`), CPU-only (`num_threads=6`).",
        "- **Test Set Isolation:** `stage2_40_test_manifest.csv` (`159` images) is blocked from training/tuning and reserved exclusively for one-shot final evaluation after early stopping.",
        "- **Protected Baseline SHA-256 Hashes (`5/5`):** `ALL PASS`",
        "",
        "| Protected File | SHA-256 Status | Hash |",
        "|---|---|---|",
    ]
    for pr in prot_results:
        rep_lines.append(f"| `{pr['path']}` | **{pr['status']}** | `{pr['actual_sha256']}` |")
    OUT_SETUP_REPORT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    print(
        f"STAGE2_42_SETUP_OK output_dir={MODEL_V2_DIR} train={len(s40_tr)} val={len(s40_va)} test={len(s40_te)} ckpt_cached=True prot=5/5",
        flush=True,
    )


if __name__ == "__main__":
    main()
