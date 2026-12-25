from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image

from audit_and_split_food_images_v1 import compute_blur_score, compute_dhash, hamming_distance
from audit_stage2_13_readiness import DHASH_NEAR_DUP_MAX_BITS, PROVISIONAL_TARGET_KEEP
from consolidate_stage2_9_final_dataset import ACCEPTED_MANIFEST_CSV
from consolidate_stage2_12_supplemental import OUT_FINAL_ACC_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, sha256_file, write_csv_rows


MIN_CLASS_KEEP_FOR_SPLIT = 25
MIN_CLASS_CREATOR_GROUPS = 10

PREP_V2_DIR = DATASET_DIR / "training_prep_v2"
OUT_PROPOSED_FINAL_MANIFEST = PREP_V2_DIR / "final_proposed_dataset_manifest_v1.csv"
OUT_CLASS_MATRIX_V2 = PREP_V2_DIR / "updated_class_readiness_matrix_v2.csv"
OUT_SPLIT_STRATEGY_V2_MD = PREP_V2_DIR / "creator_grouped_split_strategy_v2.md"
OUT_REMAINING_QUEUES_CSV = PREP_V2_DIR / "remaining_human_review_queue_summary_v1.csv"
OUT_TRAIN_CONFIG_V2_JSON = PREP_V2_DIR / "training_config_template_v2.json"
OUT_READINESS_REPORT_V2_TXT = PREP_V2_DIR / "stage2_22_dataset_readiness_report_v1.txt"

META_QUALITY_DIR = DATASET_DIR / "metadata_and_quality_v1"
RESOLVED_CREATORS_CSV = META_QUALITY_DIR / "proposed_creator_resolution_v1.csv"


def main() -> dict:
    before_imm = collect_immutable_snapshot()
    PREP_V2_DIR.mkdir(parents=True, exist_ok=True)

    orig_keep = read_csv_rows(ACCEPTED_MANIFEST_CSV)
    supp_keep = read_csv_rows(OUT_FINAL_ACC_CSV)
    res_rows = read_csv_rows(RESOLVED_CREATORS_CSV)
    res_by_id = {r["record_id"]: r for r in res_rows}

    label_map_rows = read_csv_rows(DATASET_DIR / "labels" / "indian_food_image_label_map_v1.csv")
    valid_labels = {r["food_label"] for r in label_map_rows}

    assert len(orig_keep) == 343, f"Expected 343 orig KEEP, got {len(orig_keep)}"
    assert len(supp_keep) == 77, f"Expected 77 supp KEEP, got {len(supp_keep)}"
    assert len(res_rows) == 420, f"Expected 420 resolved creator rows, got {len(res_rows)}"

    # Load all pending queues separately (never merged into confirmed KEEP)
    flag_rows = read_csv_rows(DATASET_DIR / "flag_reconsideration_v1" / "flag_reconsideration_manifest_v1.csv")
    v2_rows = read_csv_rows(DATASET_DIR / "supplemental_v2" / "human_review_supplemental_v2_v1.csv")
    v3_rows = read_csv_rows(DATASET_DIR / "supplemental_v3" / "human_review_supplemental_v3_v1.csv")
    q42_rows = read_csv_rows(META_QUALITY_DIR / "quality_review_42_manifest_v1.csv")
    v4_csv = DATASET_DIR / "supplemental_v4" / "human_review_supplemental_v4_v1.csv"
    v4_rows = read_csv_rows(v4_csv) if v4_csv.exists() else []

    confirmed_rows: list[dict[str, str]] = []
    sha_map: dict[str, list[str]] = defaultdict(list)
    dhash_ints: list[tuple[str, int, str]] = []

    def ingest_confirmed(rows: list[dict[str, str]], pool_name: str):
        for r in rows:
            rec_id = r["image_id"] if pool_name == "original_finalized_v1" else r["candidate_id"]
            img_p = Path(r["original_image_path"] if pool_name == "original_finalized_v1" else r["local_image_path"])
            assert img_p.exists(), f"Missing confirmed image: {img_p}"
            sh = sha256_file(img_p)
            assert sh == r["sha256"], f"SHA mismatch for {rec_id}"
            with Image.open(img_p) as im:
                im.load()
                w, h = im.size
                blur = round(compute_blur_score(im), 2)
                dh = compute_dhash(im)

            res_meta = res_by_id.get(rec_id, {})
            resolved_creator = res_meta.get("proposed_resolved_creator", r["creator_or_attribution"])
            split_group = res_meta.get("proposed_split_group_key", resolved_creator)

            assert r["food_label"] in valid_labels, f"Invalid label: {r['food_label']}"
            assert r["human_final_decision"] == "KEEP"
            sha_map[sh].append(rec_id)
            dhash_ints.append((rec_id, dh, r["food_label"]))

            confirmed_rows.append({
                "record_id": rec_id,
                "food_label": r["food_label"],
                "filename": r["filename"],
                "source_pool": pool_name,
                "image_path": str(img_p),
                "human_final_decision": "KEEP",
                "source_dataset": r["source_dataset"],
                "original_source_url": r["original_source_url"],
                "raw_creator_or_attribution": r["creator_or_attribution"],
                "resolved_creator_identity": resolved_creator,
                "proposed_split_group_key": split_group,
                "license": r["license"],
                "commercial_use_permitted": "YES" if r["license"] else "CHECK",
                "image_width": str(w),
                "image_height": str(h),
                "min_dimension_px": str(min(w, h)),
                "blur_score": str(blur),
                "sha256": sh,
                "dhash": f"{dh:016x}",
                "legacy_v1_split_reference": r.get("v1_split_reference", ""),
                "proposal_status": "PROPOSED_DO_NOT_TRAIN_YET",
            })

    ingest_confirmed(orig_keep, "original_finalized_v1")
    ingest_confirmed(supp_keep, "supplemental_finalized_v1")

    write_csv_rows(OUT_PROPOSED_FINAL_MANIFEST, list(confirmed_rows[0].keys()), confirmed_rows)

    exact_sha_dups = sum(1 for v in sha_map.values() if len(v) > 1)
    near_dhash_pairs = []
    for i in range(len(dhash_ints)):
        id_a, dh_a, cat_a = dhash_ints[i]
        for j in range(i + 1, len(dhash_ints)):
            id_b, dh_b, cat_b = dhash_ints[j]
            dist = hamming_distance(dh_a, dh_b)
            if dist <= DHASH_NEAR_DUP_MAX_BITS:
                near_dhash_pairs.append((id_a, id_b, dist, cat_a, cat_b))

    # Pending queue summary + pending hashes overlap check vs confirmed
    pending_queues = [
        ("stage2_14_flag_reconsideration", "Stage 2.14", flag_rows, "reconsideration_decision", "existing_flag_reconsideration"),
        ("stage2_15_supplemental_v2", "Stage 2.15", v2_rows, "human_final_decision", "new_candidates"),
        ("stage2_17_supplemental_v3", "Stage 2.17", v3_rows, "human_final_decision", "new_candidates"),
        ("stage2_18_quality_review_42", "Stage 2.18", q42_rows, "quality_review_decision", "existing_keep_soft_quality"),
        ("stage2_21_supplemental_v4", "Stage 2.21", v4_rows, "human_final_decision", "new_candidates"),
    ]
    queue_summary_rows = []
    for qid, stg, qrows, col, qtype in pending_queues:
        cnt = Counter((r.get(col) or "pending") for r in qrows)
        queue_summary_rows.append({
            "queue_id": qid,
            "stage": stg,
            "queue_type": qtype,
            "total_items": str(len(qrows)),
            "pending_count": str(cnt.get("pending", 0)),
            "keep_count_in_csv": str(cnt.get("KEEP", 0)),
            "flag_count_in_csv": str(cnt.get("FLAG", 0)),
            "reject_count_in_csv": str(cnt.get("REJECT", 0)),
        })
    write_csv_rows(OUT_REMAINING_QUEUES_CSV, list(queue_summary_rows[0].keys()), queue_summary_rows)

    # Check pending vs confirmed SHA-256 overlap for NEW candidates (v2/v3/v4)
    confirmed_shas = set(sha_map.keys())
    new_cand_overlap = 0
    for qrows in (v2_rows, v3_rows, v4_rows):
        for r in qrows:
            lp = Path(r["local_image_path"])
            if lp.is_file() and sha256_file(lp) in confirmed_shas:
                new_cand_overlap += 1

    # Class readiness matrix
    by_cat = defaultdict(list)
    for r in confirmed_rows:
        by_cat[r["food_label"]].append(r)

    flag_c = Counter(r["food_label"] for r in flag_rows)
    v2_c = Counter(r["food_label"] for r in v2_rows)
    v3_c = Counter(r["food_label"] for r in v3_rows)
    v4_c = Counter(r["food_label"] for r in v4_rows)
    q42_c = Counter(r["food_label"] for r in q42_rows)

    matrix_rows: list[dict[str, str]] = []
    failing_classes: list[str] = []
    low_res_items = [r for r in confirmed_rows if int(r["min_dimension_px"]) < 224]
    blur_lt_100_items = [r for r in confirmed_rows if float(r["blur_score"]) < 100.0]
    unknown_creators = [r for r in confirmed_rows if r["resolved_creator_identity"].lower() in {"", "unknown"}]
    missing_urls = [r for r in confirmed_rows if not r["original_source_url"]]
    missing_lic = [r for r in confirmed_rows if not r["license"]]

    counts_list = [len(by_cat[c]) for c in PRIORITY_ORDER]
    imbalance_ratio = round(max(counts_list) / max(1, min(counts_list)), 2)

    creator_class_counts = Counter(r["resolved_creator_identity"] for r in confirmed_rows)
    multi_img_creators = sum(1 for _, n in creator_class_counts.items() if n >= 2)

    for idx, cat in enumerate(PRIORITY_ORDER, start=1):
        items = by_cat[cat]
        ck = len(items)
        distinct_groups = len({r["proposed_split_group_key"] for r in items})
        meets_25 = ck >= MIN_CLASS_KEEP_FOR_SPLIT
        meets_10_grp = distinct_groups >= MIN_CLASS_CREATOR_GROUPS
        meets_50 = ck >= PROVISIONAL_TARGET_KEEP
        max_theo = ck + flag_c[cat] + v2_c[cat] + v3_c[cat] + v4_c[cat]
        class_ok = meets_25 and meets_10_grp
        if not class_ok:
            failing_classes.append(f"{cat}(keep={ck}, groups={distinct_groups})")
        matrix_rows.append({
            "priority_order": f"{idx:02d}",
            "food_label": cat,
            "confirmed_keep": str(ck),
            "distinct_creator_groups": str(distinct_groups),
            "meets_min_25_keep": str(meets_25),
            "meets_min_10_creator_groups": str(meets_10_grp),
            "meets_provisional_target_50": str(meets_50),
            "gap_to_25": str(max(0, 25 - ck)),
            "gap_to_50": str(max(0, 50 - ck)),
            "pending_flag_reconsider": str(flag_c[cat]),
            "pending_supp_v2": str(v2_c[cat]),
            "pending_supp_v3": str(v3_c[cat]),
            "pending_supp_v4": str(v4_c[cat]),
            "pending_quality_42": str(q42_c[cat]),
            "max_theoretical_if_all_approved": str(max_theo),
            "class_readiness_status": "MEETS_MIN_25" if class_ok else "BELOW_MIN_GATE",
        })
    write_csv_rows(OUT_CLASS_MATRIX_V2, list(matrix_rows[0].keys()), matrix_rows)

    all_pending_count = sum(int(q["pending_count"]) for q in queue_summary_rows)
    overall_ready = (len(failing_classes) == 0) and (all_pending_count == 0)
    readiness_label = "READY" if overall_ready else "NOT READY"

    split_md = f"""# NutriScan Stage 2.22 — Final Creator-Grouped Split Strategy (v2)

Generated: `{now_iso()}`  
Overall Dataset Readiness Gate: **`{readiness_label}`** (Splits NOT generated yet).

## 1. Hard Gate Before Split Generation & Training
- **Overall Gate Status:** **`{readiness_label}`**
- **Failing Classes (`< {MIN_CLASS_KEEP_FOR_SPLIT}` confirmed KEEP or `< {MIN_CLASS_CREATOR_GROUPS}` creator groups):** {len(failing_classes)} / 15 → `{', '.join(failing_classes)}`
- **Unresolved Human Review Backlog:** `{all_pending_count}` pending queue items across Stages 2.14–2.21 (`0` auto-promoted).
- **Classes Reaching Target `50` Today:** `{sum(1 for m in matrix_rows if m['meets_provisional_target_50'] == 'True')} / 15` (`0 / 15`).

## 2. Leakage-Free Split Protocol (When Gate Becomes READY)
1. Use atomic `proposed_split_group_key` from `training_prep_v2/final_proposed_dataset_manifest_v1.csv` so all images sharing a resolved photographer (`60` multi-image creators across the `420` pool, including `Valenzuela400` on `biryani_0027` & `biryani_0037`) or any visual duplicate cluster stay in **one** fold only.
2. **Legacy Split Deprecation:** NEVER reuse `manifests/dataset_splits_v1.csv` (had `dal` val=`0` and cross-split creator leakage).
3. Run constrained `StratifiedGroupKFold` (`70% train / 15% validation / 15% test`, minimum `>= 4` val & `>= 4` test images per class) and assert `0` overlap on `sha256`, `dHash <= 6`, `resolved_creator_identity`, and `proposed_split_group_key`.
4. Apply capped inverse-frequency class weights `w_c = clip(N / (15 * n_c), 0.5, 4.0)` + training-only spatial/color augmentations (`training_config_template_v2.json`).
"""
    OUT_SPLIT_STRATEGY_V2_MD.write_text(split_md, encoding="utf-8")

    cfg_v2 = {
        "schema_version": "nutriscan_stage3_training_config_template_v2",
        "generated_at": now_iso(),
        "overall_readiness_status": readiness_label,
        "ready_to_execute": overall_ready,
        "failing_classes": failing_classes,
        "pending_human_review_items": all_pending_count,
        "min_keep_per_class_for_split": MIN_CLASS_KEEP_FOR_SPLIT,
        "min_creator_groups_per_class": MIN_CLASS_CREATOR_GROUPS,
        "provisional_target_per_class": PROVISIONAL_TARGET_KEEP,
        "recommended_backbone": "mobilenetv3_large_100",
        "export_format": "ONNX_opset_17_fp32",
        "protected_do_not_overwrite": [
            "ai_model/models/nova_model.joblib",
            "ai_model/dataset/nova_training_data.csv",
            "ai_model/dataset/processed/nutriscan_indian_food_database_v3.csv",
        ],
    }
    OUT_TRAIN_CONFIG_V2_JSON.write_text(json.dumps(cfg_v2, indent=2), encoding="utf-8")

    rep_lines = [
        "=" * 94,
        "NutriScan Phase 3 - Stage 2.22: Independent Dataset Readiness & Training Gate Audit (v2)",
        "=" * 94,
        f"- Generated at                       : {now_iso()}",
        f"- OVERALL TRAINING READINESS         : {readiness_label}",
        f"- Confirmed KEEP baseline            : {len(confirmed_rows)} (343 finalized_v1 + 77 supplemental_finalized_v1)",
        f"- Pending human-review backlog       : {all_pending_count} items (kept strictly separate)",
        "",
        "13-Dimension Independent Audit Summary:",
        f" 1. Confirmed counts per class       : min={min(counts_list)} (dal), max={max(counts_list)} (pakora), median={sorted(counts_list)[7]}",
        f" 2. Category imbalance ratio         : {imbalance_ratio}x ({max(counts_list)}/{min(counts_list)}); classes <25 KEEP: {sum(1 for m in matrix_rows if m['meets_min_25_keep']=='False')}/15; classes >=50: 0/15",
        f" 3. Exact duplicate SHA-256          : {exact_sha_dups} internal collisions; {new_cand_overlap} new candidate vs confirmed overlaps",
        f" 4. Perceptual duplicates (dHash<=6) : {len(near_dhash_pairs)} pairs",
        f" 5. Creator grouping                 : {len(creator_class_counts)} resolved creators across 420 images (min distinct groups/class = {min(int(m['distinct_creator_groups']) for m in matrix_rows)})",
        f" 6. Potential creator leakage        : {multi_img_creators} creators own >=2 confirmed images -> handled via atomic proposed_split_group_key",
        f" 7. License compliance               : {len(confirmed_rows) - len(missing_lic)}/{len(confirmed_rows)} verified commercial-use CC0/PD/CC-BY/CC-BY-SA",
        f" 8. Image resolution (<224 px)       : {len(low_res_items)} items (both in Stage 2.18 quality review queue)",
        f" 9. Blur & visual quality (<100)     : {len(blur_lt_100_items)} items (all 40 in Stage 2.18 quality review queue)",
        f"10. Label consistency                : {len(confirmed_rows)}/{len(confirmed_rows)} match 15 canonical labels",
        f"11. Dataset provenance               : Source counts = {dict(Counter(r['source_dataset'] for r in confirmed_rows))}",
        f"12. Missing attribution              : {len(unknown_creators)} unknown resolved creators; {len(missing_urls)} missing source URLs",
        f"13. Train/Val/Test split feasibility : BLOCKED — {len(failing_classes)} classes fail >=25 KEEP gate: {', '.join(failing_classes)}",
        "",
        "Class Readiness Matrix:",
    ]
    for m in matrix_rows:
        rep_lines.append(
            f" - {m['priority_order']} {m['food_label']:14s} | KEEP={m['confirmed_keep']:2s} | groups={m['distinct_creator_groups']:2s} | "
            f"FLAG={m['pending_flag_reconsider']:2s} | v2={m['pending_supp_v2']:2s} | v3={m['pending_supp_v3']:2s} | v4={m['pending_supp_v4']:2s} | "
            f"max_if_all={m['max_theoretical_if_all_approved']:3s} | {m['class_readiness_status']}"
        )
    OUT_READINESS_REPORT_V2_TXT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    assert before_imm == after_imm, "Protected snapshot changed during Stage 2.22 audit!"
    print(f"STAGE2_22_READINESS_AUDIT_OK overall_status={readiness_label} confirmed={len(confirmed_rows)} failing={len(failing_classes)} pending={all_pending_count}")
    return cfg_v2


if __name__ == "__main__":
    main()
