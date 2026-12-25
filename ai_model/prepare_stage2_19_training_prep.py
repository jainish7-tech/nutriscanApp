from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from audit_stage2_13_readiness import OUT_CATEGORY_SUMMARY
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, write_csv_rows


PREP_DIR = DATASET_DIR / "training_prep_v1"
OUT_SPLIT_STRATEGY_MD = PREP_DIR / "creator_grouped_split_strategy_v1.md"
OUT_TRAIN_CONFIG_JSON = PREP_DIR / "training_config_template_v1.json"
OUT_READINESS_MATRIX_CSV = PREP_DIR / "class_readiness_and_imbalance_matrix_v1.csv"


def main() -> None:
    before_imm = collect_immutable_snapshot()
    PREP_DIR.mkdir(parents=True, exist_ok=True)

    cat_sum = read_csv_rows(OUT_CATEGORY_SUMMARY)
    supp_v2_man = read_csv_rows(DATASET_DIR / "supplemental_v2" / "supplemental_v2_candidate_manifest_v1.csv")
    supp_v3_man = read_csv_rows(DATASET_DIR / "supplemental_v3" / "supplemental_v3_candidate_manifest_v1.csv")
    flag_man = read_csv_rows(DATASET_DIR / "flag_reconsideration_v1" / "flag_reconsideration_manifest_v1.csv")

    v2_c = Counter(r["food_label"] for r in supp_v2_man)
    v3_c = Counter(r["food_label"] for r in supp_v3_man)
    flg_c = Counter(r["food_label"] for r in flag_man)

    matrix_rows: list[dict[str, str]] = []
    for sr in cat_sum:
        c = sr["food_label"]
        ck = int(sr["combined_keep"])
        p_flag = flg_c[c]
        p_v2 = v2_c[c]
        p_v3 = v3_c[c]
        max_if_all = ck + p_flag + p_v2 + p_v3
        matrix_rows.append(
            {
                "priority_order": sr["priority_order"],
                "food_label": c,
                "confirmed_combined_keep": str(ck),
                "unique_known_creators": sr["unique_known_creators"],
                "pending_flag_reconsideration": str(p_flag),
                "pending_supplemental_v2": str(p_v2),
                "pending_supplemental_v3": str(p_v3),
                "max_theoretical_if_all_approved": str(max_if_all),
                "meets_min_split_threshold_25_now": str(ck >= 25),
                "meets_provisional_target_50_now": str(ck >= 50),
                "min_recommended_train_val_test": "17/4/4 (for 25 min); 34/8/8 (for 50 target)",
            }
        )
    write_csv_rows(OUT_READINESS_MATRIX_CSV, list(matrix_rows[0].keys()), matrix_rows)

    strategy_md = f"""# NutriScan Stage 2.19 — Proposed Creator-Grouped Split Strategy (v1)

Generated: `{now_iso()}`  
**Status:** DESIGN PROPOSAL ONLY (Actual splits NOT generated until Stage 2.14–2.18 human reviews complete).

## 1. Hard Split & Leakage Prevention Rules
1. **Group Key:** `proposed_split_group_key` from `metadata_and_quality_v1/proposed_creator_resolution_v1.csv`
   - Resolves the 5 originally `'unknown'` Wikimedia creators (`biryani_0027` & `biryani_0037` share uploader `Valenzuela400`).
   - Also ties any remaining `manifest_duplicate_group` IDs (`DUP_IMG_*`) into the same atomic group component via connected-components union.
2. **Legacy Splits Deprecated:** `manifests/dataset_splits_v1.csv` MUST NOT be reused (human filtering removed 210/553 auto-accepted items, leaving `dal` with `0` validation images and cross-split creator reuse).
3. **Splitting Algorithm:** `StratifiedGroupKFold` / constrained creator-grouped `70% train / 15% validation / 15% test` solver verifying:
   - Exact `0` overlap in `sha256`, `dHash <= 6` bits, `creator_or_attribution`, and `manifest_duplicate_group` across `train`, `validation`, and `test`.
   - Every class present in all 3 splits with minimum validation/test floor (`>= 4` val and `>= 4` test images per class).

## 2. Minimum Class-Count Requirements & Imbalance Risks
- **Hard Minimum for Reliable 3-Way Evaluation:** **25 human-confirmed `KEEP` images** AND **`>= 10` distinct creator groups** per class (yielding `>= 17 train / >= 4 val / >= 4 test`).
- **Provisional Production Target:** **50 human-confirmed `KEEP` images** per class (`~35 train / 7-8 val / 7-8 test`).
- **Current Blockers (420 confirmed KEEP):**
  - Classes currently `< 25` KEEP (`6/15`): `dal` (`11`), `dabeli` (`14`), `kathi_roll` (`18`), `naan` (`19`), `kofta` (`21`), `pav_bhaji` (`21`).
  - Critical bottlenecks with limited online open-license supply: **`dabeli`** (`14` confirmed KEEP + `{v3_c['dabeli']}` `supplemental_v3` Openverse candidate, `{flg_c['dabeli']}` FLAG -> max `15` — likely requires direct original photography or additional non-duplicate contributions), **`kathi_roll`** (`18` confirmed KEEP + `{flg_c['kathi_roll']}` FLAG + `{v3_c['kathi_roll']}` `supplemental_v3` -> max `{18 + flg_c['kathi_roll'] + v3_c['kathi_roll']}`), **`kofta`** (`21` confirmed KEEP + `{flg_c['kofta']}` FLAG + `{v3_c['kofta']}` `supplemental_v3` -> max `{21 + flg_c['kofta'] + v3_c['kofta']}`).
- **Imbalance Mitigation Plan (When Approved for Stage 3):**
  - Compute inverse-frequency capped class weights `w_c = clip(N / (K * n_c), 0.5, 4.0)` in `CrossEntropyLoss` + optional weighted sampling **inside training batches only**.
  - Never replicate images across splits, never oversample validation/test splits, and never substitute unverified synthetic/scraped images for real evaluation folds.
"""
    OUT_SPLIT_STRATEGY_MD.write_text(strategy_md, encoding="utf-8")

    train_cfg = {
        "schema_version": "nutriscan_stage3_training_config_template_v1",
        "generated_at": now_iso(),
        "ready_to_execute": False,
        "blocked_reason": "Awaiting completion of Stage 2.14-2.18 human reviews and resolution of classes < 25 KEEP (dal=11, dabeli=14, kathi_roll=18, naan=19, kofta=21, pav_bhaji=21).",
        "dataset": {
            "label_map_csv": "dataset/image_recognition_v1/labels/indian_food_image_label_map_v1.csv",
            "num_classes": 15,
            "priority_order_labels": PRIORITY_ORDER,
            "split_policy": "creator_grouped_stratified_70_15_15",
            "min_keep_per_class_for_split": 25,
            "provisional_target_per_class": 50,
            "exclude_decisions": ["FLAG", "REJECT", "pending"],
        },
        "model": {
            "architecture_candidates": ["mobilenetv3_large_100", "efficientnet_b0", "resnet18"],
            "recommended_mobile_backbone": "mobilenetv3_large_100",
            "pretrained_weights": "IMAGENET1K_V2",
            "input_size": [3, 224, 224],
            "normalization": {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]},
        },
        "training": {
            "random_seed": 42,
            "optimizer": "AdamW",
            "learning_rate": 3e-4,
            "weight_decay": 1e-4,
            "batch_size": 32,
            "max_epochs": 40,
            "early_stopping_patience": 7,
            "early_stopping_metric": "val_macro_f1",
            "loss": "CrossEntropyLoss_with_capped_class_weights_and_label_smoothing_0.05",
            "train_only_augmentations": [
                "RandomResizedCrop(224, scale=(0.75, 1.0))",
                "RandomHorizontalFlip(p=0.5)",
                "ColorJitter(brightness=0.15, contrast=0.15, saturation=0.15)",
                "RandomRotation(degrees=12)",
            ],
            "eval_transforms": ["Resize(256)", "CenterCrop(224)"],
        },
        "export": {
            "target_format": "ONNX",
            "opset_version": 17,
            "dtype": "float32",
            "output_dir": "models/food_vision_v1/",
            "do_not_overwrite": [
                "models/nova_model.joblib",
                "dataset/nova_training_data.csv",
                "dataset/processed/nutriscan_indian_food_database_v3.csv",
            ],
        },
    }
    OUT_TRAIN_CONFIG_JSON.write_text(json.dumps(train_cfg, indent=2), encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    print("STAGE2_19_TRAINING_PREP_OK")


if __name__ == "__main__":
    main()
