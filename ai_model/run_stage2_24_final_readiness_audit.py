from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageOps

from audit_and_split_food_images_v1 import compute_blur_score, compute_dhash, hamming_distance
from audit_stage2_13_readiness import DHASH_NEAR_DUP_MAX_BITS, PROVISIONAL_TARGET_KEEP
from collect_indian_food_images_v1 import ALLOWED_LICENSE_RE, DISALLOWED_LICENSE_RE
from consolidate_stage2_9_final_dataset import ACCEPTED_MANIFEST_CSV
from consolidate_stage2_12_supplemental import OUT_FINAL_ACC_CSV
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, sha256_file, write_csv_rows

MIN_CLASS_KEEP_FOR_SPLIT = 25
MIN_CLASS_CREATOR_GROUPS = 10

PREP_V3_DIR = DATASET_DIR / "training_prep_v3"
OUT_PROPOSED_FINAL_MANIFEST_V2 = PREP_V3_DIR / "final_proposed_dataset_manifest_v2.csv"
OUT_CLASS_MATRIX_V3 = PREP_V3_DIR / "updated_class_readiness_matrix_v3.csv"
OUT_REMAINING_QUEUES_V2 = PREP_V3_DIR / "remaining_human_review_queue_summary_v2.csv"
OUT_AUDIT_FINDINGS_CSV = PREP_V3_DIR / "dataset_quality_duplicate_license_audit_v1.csv"
OUT_TRAIN_CONFIG_V3_JSON = PREP_V3_DIR / "training_config_template_v3.json"
OUT_READINESS_REPORT_V3_TXT = PREP_V3_DIR / "stage2_24_dataset_readiness_report_v2.txt"

META_QUALITY_DIR = DATASET_DIR / "metadata_and_quality_v1"
RESOLVED_CREATORS_CSV = META_QUALITY_DIR / "proposed_creator_resolution_v1.csv"


def main() -> dict:
    before_imm = collect_immutable_snapshot()
    PREP_V3_DIR.mkdir(parents=True, exist_ok=True)

    orig_keep = read_csv_rows(ACCEPTED_MANIFEST_CSV)
    orig_reject = read_csv_rows(DATASET_DIR / "finalized_v1" / "rejected_images_manifest_v1.csv")
    supp_keep = read_csv_rows(OUT_FINAL_ACC_CSV)
    supp_reject = read_csv_rows(DATASET_DIR / "supplemental_finalized_v1" / "supplemental_rejected_manifest_v1.csv")
    res_rows = read_csv_rows(RESOLVED_CREATORS_CSV)
    res_by_id = {r["record_id"]: r for r in res_rows}

    label_map_rows = read_csv_rows(DATASET_DIR / "labels" / "indian_food_image_label_map_v1.csv")
    valid_labels = {r["food_label"] for r in label_map_rows}

    flag_rows = read_csv_rows(DATASET_DIR / "flag_reconsideration_v1" / "flag_reconsideration_manifest_v1.csv")
    v2_rows = read_csv_rows(DATASET_DIR / "supplemental_v2" / "human_review_supplemental_v2_v1.csv")
    v3_rows = read_csv_rows(DATASET_DIR / "supplemental_v3" / "human_review_supplemental_v3_v1.csv")
    q42_rows = read_csv_rows(META_QUALITY_DIR / "quality_review_42_manifest_v1.csv")
    v4_csv = DATASET_DIR / "supplemental_v4" / "human_review_supplemental_v4_v1.csv"
    v4_rows = read_csv_rows(v4_csv) if v4_csv.exists() else []
    v5_csv = DATASET_DIR / "supplemental_v5" / "human_review_supplemental_v5_v1.csv"
    v5_rows = read_csv_rows(v5_csv) if v5_csv.exists() else []

    confirmed_rows: list[dict[str, str]] = []
    sha_map: dict[str, list[tuple[str, str]]] = defaultdict(list)
    url_map: dict[str, list[tuple[str, str]]] = defaultdict(list)
    dhash_ints: list[tuple[str, str, int, str]] = []
    audit_findings: list[dict[str, str]] = []

    def inspect_and_add_active(rec_id: str, pool_name: str, cat: str, img_p: Path, r: dict[str, str]) -> tuple[str, int, int, int, float]:
        assert img_p.exists(), f"Missing image: {img_p}"
        sh = sha256_file(img_p)
        with Image.open(img_p) as im:
            im.verify()
        with Image.open(img_p) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            w, h = rgb.size
            blur = round(compute_blur_score(rgb), 2)
            dh = compute_dhash(rgb)
        sha_map[sh].append((pool_name, rec_id))
        u = (r.get("original_source_url") or "").strip()
        if u:
            url_map[u].append((pool_name, rec_id))
        dhash_ints.append((pool_name, rec_id, dh, cat))
        return sh, w, h, dh, blur

    def ingest_confirmed(rows: list[dict[str, str]], pool_name: str):
        for r in rows:
            rec_id = r["image_id"] if pool_name == "original_finalized_v1" else r["candidate_id"]
            img_p = Path(r["original_image_path"] if pool_name == "original_finalized_v1" else r["local_image_path"])
            sh, w, h, dh, blur = inspect_and_add_active(rec_id, pool_name, r["food_label"], img_p, r)
            assert sh == r["sha256"], f"SHA mismatch for {rec_id}"
            assert r["food_label"] in valid_labels, f"Invalid label: {r['food_label']}"
            assert r["human_final_decision"] == "KEEP"
            res_meta = res_by_id.get(rec_id, {})
            resolved_creator = res_meta.get("proposed_resolved_creator", r["creator_or_attribution"])
            split_group = res_meta.get("proposed_split_group_key", resolved_creator)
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
    write_csv_rows(OUT_PROPOSED_FINAL_MANIFEST_V2, list(confirmed_rows[0].keys()), confirmed_rows)

    for r in flag_rows:
        p = Path(r["original_image_path"])
        _, w, h, _, blur = inspect_and_add_active(r["image_id"], "stage2_14_flag_reconsideration", r["food_label"], p, r)
        if min(w, h) < 224 or blur < 100.0:
            audit_findings.append({"pool": "stage2_14_flag_reconsideration", "record_id": r["image_id"], "food_label": r["food_label"], "finding": f"soft_quality_w{w}xh{h}_blur{blur}"})

    for pname, qrows in (
        ("stage2_15_supplemental_v2", v2_rows),
        ("stage2_17_supplemental_v3", v3_rows),
        ("stage2_21_supplemental_v4", v4_rows),
        ("stage2_23_supplemental_v5", v5_rows),
    ):
        for r in qrows:
            p = Path(r["local_image_path"])
            rid = r.get("candidate_id") or r["filename"]
            assert r["food_label"] in valid_labels, f"Invalid label in {pname}: {r['food_label']}"
            _, w, h, _, blur = inspect_and_add_active(rid, pname, r["food_label"], p, r)
            if min(w, h) < 224:
                audit_findings.append({"pool": pname, "record_id": rid, "food_label": r["food_label"], "finding": f"low_res_{w}x{h}"})
            if blur < 100.0:
                audit_findings.append({"pool": pname, "record_id": rid, "food_label": r["food_label"], "finding": f"soft_blur_{blur}"})
            comm_val = (r.get("commercial_use_permitted") or "").strip().upper()
            lic_val = (r.get("license") or "").strip()
            if comm_val:
                if comm_val != "YES":
                    audit_findings.append({"pool": pname, "record_id": rid, "food_label": r["food_label"], "finding": f"non_commercial_{lic_val}"})
            elif not lic_val or DISALLOWED_LICENSE_RE.search(lic_val) or not ALLOWED_LICENSE_RE.search(lic_val):
                audit_findings.append({"pool": pname, "record_id": rid, "food_label": r["food_label"], "finding": f"license_unverified_{lic_val}"})

    exact_sha_dups = sum(1 for v in sha_map.values() if len(v) > 1)
    exact_url_dups = sum(1 for v in url_map.values() if len(v) > 1)
    near_dhash_pairs_6 = []
    for i in range(len(dhash_ints)):
        pa, ida, dha, ca = dhash_ints[i]
        for j in range(i + 1, len(dhash_ints)):
            pb, idb, dhb, cb = dhash_ints[j]
            dist = hamming_distance(dha, dhb)
            if dist <= DHASH_NEAR_DUP_MAX_BITS:
                near_dhash_pairs_6.append((pa, ida, ca, pb, idb, cb, dist))
                audit_findings.append({"pool": f"{pa}_vs_{pb}", "record_id": f"{ida}__{idb}", "food_label": f"{ca}/{cb}", "finding": f"dhash_dist_{dist}"})

    write_csv_rows(OUT_AUDIT_FINDINGS_CSV, ["pool", "record_id", "food_label", "finding"], audit_findings)

    pending_queues = [
        ("stage2_14_flag_reconsideration", "Stage 2.14", flag_rows, "reconsideration_decision", "existing_flag_reconsideration"),
        ("stage2_15_supplemental_v2", "Stage 2.15", v2_rows, "human_final_decision", "new_candidates"),
        ("stage2_17_supplemental_v3", "Stage 2.17", v3_rows, "human_final_decision", "new_candidates"),
        ("stage2_18_quality_review_42", "Stage 2.18", q42_rows, "quality_review_decision", "existing_keep_soft_quality"),
        ("stage2_21_supplemental_v4", "Stage 2.21", v4_rows, "human_final_decision", "new_candidates"),
        ("stage2_23_supplemental_v5", "Stage 2.23", v5_rows, "human_final_decision", "new_candidates"),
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
    write_csv_rows(OUT_REMAINING_QUEUES_V2, list(queue_summary_rows[0].keys()), queue_summary_rows)

    by_cat = defaultdict(list)
    for r in confirmed_rows:
        by_cat[r["food_label"]].append(r)

    rej_c = Counter(r["food_label"] for r in (orig_reject + supp_reject))
    flag_c = Counter(r["food_label"] for r in flag_rows)
    v2_c = Counter(r["food_label"] for r in v2_rows)
    v3_c = Counter(r["food_label"] for r in v3_rows)
    v4_c = Counter(r["food_label"] for r in v4_rows)
    v5_c = Counter(r["food_label"] for r in v5_rows)
    q42_c = Counter(r["food_label"] for r in q42_rows)

    matrix_rows: list[dict[str, str]] = []
    failing_classes_25: list[str] = []
    failing_classes_50: list[str] = []

    for idx, cat in enumerate(PRIORITY_ORDER, start=1):
        items = by_cat[cat]
        ck = len(items)
        distinct_groups = len({r["proposed_split_group_key"] for r in items})
        meets_25 = ck >= MIN_CLASS_KEEP_FOR_SPLIT
        meets_10_grp = distinct_groups >= MIN_CLASS_CREATOR_GROUPS
        meets_50 = ck >= PROVISIONAL_TARGET_KEEP
        pend_new_and_flag = flag_c[cat] + v2_c[cat] + v3_c[cat] + v4_c[cat] + v5_c[cat]
        max_theo = ck + pend_new_and_flag
        class_ok_25 = meets_25 and meets_10_grp
        if not class_ok_25:
            failing_classes_25.append(f"{cat}(keep={ck}, groups={distinct_groups})")
        if not meets_50:
            failing_classes_50.append(f"{cat}(keep={ck}, short={50-ck})")
        matrix_rows.append({
            "priority_order": f"{idx:02d}",
            "food_label": cat,
            "confirmed_keep": str(ck),
            "distinct_creator_groups": str(distinct_groups),
            "rejected_total": str(rej_c[cat]),
            "pending_flag_reconsider": str(flag_c[cat]),
            "pending_supp_v2": str(v2_c[cat]),
            "pending_supp_v3": str(v3_c[cat]),
            "pending_supp_v4": str(v4_c[cat]),
            "pending_supp_v5": str(v5_c[cat]),
            "pending_total_for_growth": str(pend_new_and_flag),
            "pending_quality_42": str(q42_c[cat]),
            "gap_to_25": str(max(0, 25 - ck)),
            "gap_to_50": str(max(0, 50 - ck)),
            "max_theoretical_if_all_approved": str(max_theo),
            "meets_min_25_keep": str(meets_25),
            "meets_provisional_target_50": str(meets_50),
            "class_readiness_status": "MEETS_MIN_25" if class_ok_25 else "BELOW_MIN_GATE",
        })
    write_csv_rows(OUT_CLASS_MATRIX_V3, list(matrix_rows[0].keys()), matrix_rows)

    all_pending_count = sum(int(q["pending_count"]) for q in queue_summary_rows)
    overall_ready = (len(failing_classes_25) == 0) and (all_pending_count == 0)
    readiness_label = "READY" if overall_ready else "NOT READY"

    cfg_v3 = {
        "schema_version": "nutriscan_stage3_training_config_template_v3",
        "generated_at": now_iso(),
        "overall_readiness_status": readiness_label,
        "ready_to_execute": overall_ready,
        "confirmed_keep_total": len(confirmed_rows),
        "new_v5_candidates_total": len(v5_rows),
        "pending_human_review_items_total": all_pending_count,
        "failing_classes_min_25": failing_classes_25,
        "failing_classes_target_50_count": len(failing_classes_50),
        "exact_sha256_duplicates_all_active": exact_sha_dups,
        "exact_url_duplicates_all_active": exact_url_dups,
        "near_dhash_le6_pairs_all_active": len(near_dhash_pairs_6),
    }
    OUT_TRAIN_CONFIG_V3_JSON.write_text(json.dumps(cfg_v3, indent=2), encoding="utf-8")

    rep_lines = [
        "=" * 96,
        "NutriScan Phase 3 - Stage 2.24: Updated Dataset Readiness & Audit Report (Post-v5)",
        "=" * 96,
        f"- Generated at                       : {now_iso()}",
        f"- OVERALL TRAINING READINESS         : {readiness_label}",
        f"- Confirmed KEEP baseline            : {len(confirmed_rows)} (343 finalized_v1 + 77 supplemental_finalized_v1)",
        f"- Historical REJECT baseline         : {len(orig_reject) + len(supp_reject)} (138 orig + 134 supp_v1)",
        f"- Historical FLAG in reconsideration : {len(flag_rows)}",
        f"- Stage 2.23 Supplemental v5 added   : {len(v5_rows)} new PENDING candidates",
        f"- Total active pending items (6 q)   : {all_pending_count} (42 of which are soft-quality checks already in KEEP)",
        f"- Total audited active images        : {len(dhash_ints)}",
        f"- Exact SHA-256 collisions (all)     : {exact_sha_dups}",
        f"- Exact URL collisions (all)         : {exact_url_dups}",
        f"- Near perceptual dHash<=6 pairs     : {len(near_dhash_pairs_6)}",
        f"- Soft quality audit notes           : {len(audit_findings)} (logged in dataset_quality_duplicate_license_audit_v1.csv)",
        "",
        "Class Readiness Matrix (Target = 50 confirmed KEEP per class):",
    ]
    for m in matrix_rows:
        rep_lines.append(
            f" - {m['priority_order']} {m['food_label']:14s} | KEEP={m['confirmed_keep']:2s} | FLAG={m['pending_flag_reconsider']:2s} | REJ={m['rejected_total']:2s} | "
            f"v2={m['pending_supp_v2']:2s} v3={m['pending_supp_v3']:2s} v4={m['pending_supp_v4']:2s} v5={m['pending_supp_v5']:2s} | "
            f"pend={m['pending_total_for_growth']:3s} | short50={m['gap_to_50']:2s} | max_if_all={m['max_theoretical_if_all_approved']:3s} | {m['class_readiness_status']}"
        )
    OUT_READINESS_REPORT_V3_TXT.write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    assert before_imm == after_imm, "Protected snapshot changed during Stage 2.24 audit!"
    print(f"STAGE2_24_AUDIT_OK status={readiness_label} confirmed={len(confirmed_rows)} v5={len(v5_rows)} pending_all={all_pending_count} sha_dups={exact_sha_dups} dhash6={len(near_dhash_pairs_6)}")
    return cfg_v3


if __name__ == "__main__":
    main()
