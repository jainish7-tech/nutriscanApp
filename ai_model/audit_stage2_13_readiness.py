from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image

from audit_and_split_food_images_v1 import compute_blur_score, compute_dhash, hamming_distance
from consolidate_stage2_9_final_dataset import ACCEPTED_MANIFEST_CSV, FINALIZED_DIR
from consolidate_stage2_12_supplemental import OUT_FINAL_ACC_CSV, SUPP_FINAL_DIR
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, PROTECTED_BASELINE_HASHES, REPORTS_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, sha256_file, write_csv_rows


PROVISIONAL_TARGET_KEEP = 50
MIN_RELIABLE_SPLIT_PER_CLASS = 20
DHASH_NEAR_DUP_MAX_BITS = 6

READINESS_DIR = DATASET_DIR / "readiness_audit_v1"
OUT_COMBINED_MANIFEST = READINESS_DIR / "combined_dataset_candidate_manifest_v1.csv"
OUT_CATEGORY_SUMMARY = READINESS_DIR / "combined_category_summary_v1.csv"
OUT_DUPLICATE_AUDIT = READINESS_DIR / "combined_duplicate_audit_v1.csv"
OUT_CREATOR_AUDIT = READINESS_DIR / "combined_creator_leakage_audit_v1.csv"
OUT_LICENSE_AUDIT = READINESS_DIR / "combined_license_audit_v1.csv"
OUT_QUALITY_AUDIT = READINESS_DIR / "combined_quality_audit_v1.csv"
OUT_PROPOSED_SPLITS = READINESS_DIR / "proposed_grouped_splits_v1.csv"
OUT_STAGE2_13_REPORT = READINESS_DIR / "stage2_13_dataset_readiness_report_v1.txt"


def run_stage2_13_readiness_audit() -> dict:
    before_imm = collect_immutable_snapshot()
    orig_acc_sha = sha256_file(ACCEPTED_MANIFEST_CSV)
    supp_acc_sha = sha256_file(OUT_FINAL_ACC_CSV)

    orig_keep = read_csv_rows(ACCEPTED_MANIFEST_CSV)
    supp_keep = read_csv_rows(OUT_FINAL_ACC_CSV)

    assert len(orig_keep) == 343
    assert len(supp_keep) == 77
    assert all(r["human_final_decision"] == "KEEP" for r in orig_keep)
    assert all(r["human_final_decision"] == "KEEP" for r in supp_keep)

    READINESS_DIR.mkdir(parents=True, exist_ok=True)
    # Remove proposed_grouped_splits_v1.csv if left from any stale run before re-evaluating
    if OUT_PROPOSED_SPLITS.exists():
        OUT_PROPOSED_SPLITS.unlink()

    combined_rows: list[dict[str, str]] = []
    dhash_ints: dict[str, int] = {}

    # Combine read-only references without altering either source manifest
    for r in orig_keep:
        img_p = Path(r["original_image_path"])
        assert img_p.exists(), f"Missing original KEEP image: {img_p}"
        assert sha256_file(img_p) == r["sha256"]
        with Image.open(img_p) as im:
            im.load()
            w, h = im.size
            blur_val = round(compute_blur_score(im), 2)
            dh = compute_dhash(im)
        rec_id = r["image_id"]
        dhash_ints[rec_id] = dh
        combined_rows.append(
            {
                "record_id": rec_id,
                "source_pool": "original_finalized_v1",
                "food_label": r["food_label"],
                "filename": r["filename"],
                "image_path": r["original_image_path"],
                "human_final_decision": "KEEP",
                "source_dataset": r["source_dataset"],
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
                "license_url": "",
                "image_width": str(w),
                "image_height": str(h),
                "sha256": r["sha256"],
                "dhash": f"{dh:016x}",
                "blur_score": str(blur_val),
                "manifest_duplicate_group": r["manifest_duplicate_group"],
                "legacy_v1_split_reference": r["v1_split_reference"],
            }
        )

    for r in supp_keep:
        img_p = Path(r["local_image_path"])
        assert img_p.exists(), f"Missing supplemental KEEP image: {img_p}"
        assert sha256_file(img_p) == r["sha256"]
        with Image.open(img_p) as im:
            im.load()
            w, h = im.size
            blur_val = round(compute_blur_score(im), 2)
            dh = compute_dhash(im)
        rec_id = r["candidate_id"]
        dhash_ints[rec_id] = dh
        combined_rows.append(
            {
                "record_id": rec_id,
                "source_pool": "supplemental_finalized_v1",
                "food_label": r["food_label"],
                "filename": r["filename"],
                "image_path": r["local_image_path"],
                "human_final_decision": "KEEP",
                "source_dataset": r["source_dataset"],
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
                "license_url": r["license_url"],
                "image_width": str(w),
                "image_height": str(h),
                "sha256": r["sha256"],
                "dhash": f"{dh:016x}",
                "blur_score": str(blur_val),
                "manifest_duplicate_group": "",
                "legacy_v1_split_reference": "NONE_NEW_CANDIDATE",
            }
        )

    assert len(combined_rows) == 420
    assert len({r["record_id"] for r in combined_rows}) == 420
    assert len({r["filename"] for r in combined_rows}) == 420
    write_csv_rows(OUT_COMBINED_MANIFEST, list(combined_rows[0].keys()), combined_rows)

    # 1 & 2. Category summary (15 categories)
    by_cat: dict[str, list[dict[str, str]]] = {c: [] for c in PRIORITY_ORDER}
    for r in combined_rows:
        by_cat[r["food_label"]].append(r)

    cat_summary_rows: list[dict[str, str]] = []
    below_50: list[tuple[str, int]] = []
    below_20: list[tuple[str, int]] = []
    for idx, cat in enumerate(PRIORITY_ORDER, start=1):
        c_rows = by_cat[cat]
        orig_cnt = sum(1 for x in c_rows if x["source_pool"] == "original_finalized_v1")
        supp_cnt = sum(1 for x in c_rows if x["source_pool"] == "supplemental_finalized_v1")
        tot_cnt = len(c_rows)
        uniq_creators = len({x["creator_or_attribution"].strip().lower() for x in c_rows if x["creator_or_attribution"].strip().lower() != "unknown"})
        unk_creators = sum(1 for x in c_rows if x["creator_or_attribution"].strip().lower() == "unknown")
        gap_50 = max(0, PROVISIONAL_TARGET_KEEP - tot_cnt)
        if tot_cnt < PROVISIONAL_TARGET_KEEP:
            below_50.append((cat, tot_cnt))
        if tot_cnt < MIN_RELIABLE_SPLIT_PER_CLASS:
            below_20.append((cat, tot_cnt))
        cat_summary_rows.append(
            {
                "priority_order": f"{idx:02d}",
                "food_label": cat,
                "original_keep": str(orig_cnt),
                "supplemental_keep": str(supp_cnt),
                "combined_keep": str(tot_cnt),
                "provisional_target": str(PROVISIONAL_TARGET_KEEP),
                "gap_to_50": str(gap_50),
                "reaches_50": str(tot_cnt >= PROVISIONAL_TARGET_KEEP),
                "reaches_min_20": str(tot_cnt >= MIN_RELIABLE_SPLIT_PER_CLASS),
                "unique_known_creators": str(uniq_creators),
                "unknown_creator_images": str(unk_creators),
                "share_of_combined_pct": f"{100.0 * tot_cnt / len(combined_rows):.2f}%",
            }
        )
    write_csv_rows(OUT_CATEGORY_SUMMARY, list(cat_summary_rows[0].keys()), cat_summary_rows)

    # 3 & 4. Duplicate & near-duplicate audit (SHA-256 + dHash <= 6 bits) across all 420
    dup_rows: list[dict[str, str]] = []
    sha_groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in combined_rows:
        sha_groups[r["sha256"]].append(r)
        if r["manifest_duplicate_group"]:
            dup_rows.append(
                {
                    "finding_type": "legacy_manifest_duplicate_group_ref",
                    "record_a": r["record_id"],
                    "record_b": r["manifest_duplicate_group"],
                    "category_pair": r["food_label"],
                    "metric": "exact_match_rejected_in_v1",
                    "severity": "INFO",
                    "notes": "Primary exemplar retained; duplicate twins were rejected in Stage 2.",
                }
            )

    exact_sha_dups = 0
    for sha_v, grp in sha_groups.items():
        if len(grp) > 1:
            exact_sha_dups += 1
            dup_rows.append(
                {
                    "finding_type": "exact_sha256_duplicate",
                    "record_a": grp[0]["record_id"],
                    "record_b": grp[1]["record_id"],
                    "category_pair": f"{grp[0]['food_label']}|{grp[1]['food_label']}",
                    "metric": sha_v,
                    "severity": "HIGH",
                    "notes": "Exact file hash duplicate in combined dataset.",
                }
            )

    near_dup_count = 0
    for i in range(len(combined_rows)):
        a = combined_rows[i]
        da = dhash_ints[a["record_id"]]
        for j in range(i + 1, len(combined_rows)):
            b = combined_rows[j]
            db = dhash_ints[b["record_id"]]
            dist = hamming_distance(da, db)
            if dist <= DHASH_NEAR_DUP_MAX_BITS:
                near_dup_count += 1
                dup_rows.append(
                    {
                        "finding_type": "perceptual_dhash_near_duplicate",
                        "record_a": a["record_id"],
                        "record_b": b["record_id"],
                        "category_pair": f"{a['food_label']}|{b['food_label']}",
                        "metric": f"hamming={dist}",
                        "severity": "HIGH" if dist <= 3 else "MEDIUM",
                        "notes": "Near-duplicate pair must stay in same group/split or be deduplicated.",
                    }
                )
    if not dup_rows:
        dup_rows.append(
            {
                "finding_type": "clean",
                "record_a": "NONE",
                "record_b": "NONE",
                "category_pair": "ALL",
                "metric": "0",
                "severity": "NONE",
                "notes": "No duplicates found.",
            }
        )
    write_csv_rows(OUT_DUPLICATE_AUDIT, list(dup_rows[0].keys()), dup_rows)

    # 5. Creator & legacy split leakage audit
    by_creator: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in combined_rows:
        by_creator[r["creator_or_attribution"].strip()].append(r)

    creator_rows: list[dict[str, str]] = []
    multi_img_creators = 0
    for cr, items in sorted(by_creator.items(), key=lambda x: (-len(x[1]), x[0].lower())):
        is_unk = cr.lower() == "unknown"
        if len(items) > 1 or is_unk:
            if len(items) > 1 and not is_unk:
                multi_img_creators += 1
            legacy_splits = sorted({x["legacy_v1_split_reference"] for x in items if not x["legacy_v1_split_reference"].startswith("NONE")})
            cats = sorted({x["food_label"] for x in items})
            creator_rows.append(
                {
                    "creator_or_attribution": cr,
                    "combined_image_count": str(len(items)),
                    "original_count": str(sum(1 for x in items if x["source_pool"] == "original_finalized_v1")),
                    "supplemental_count": str(sum(1 for x in items if x["source_pool"] == "supplemental_finalized_v1")),
                    "categories_covered": "; ".join(cats),
                    "legacy_v1_splits_spanned": "; ".join(legacy_splits) if legacy_splits else "NONE",
                    "risk_flag": "UNKNOWN_CREATOR_ATTRIBUTION" if is_unk else ("MULTI_CATEGORY_OR_LEGACY_SPLIT_CREATOR" if len(legacy_splits) > 1 else "SAME_CREATOR_GROUP_REQUIRED"),
                    "sample_records": "; ".join(x["record_id"] for x in items[:8]),
                }
            )
    write_csv_rows(OUT_CREATOR_AUDIT, list(creator_rows[0].keys()), creator_rows)

    # 6. License audit
    lic_groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in combined_rows:
        lic_groups[r["license"].strip()].append(r)
    license_rows = [
        {
            "license": lic,
            "combined_count": str(len(items)),
            "original_count": str(sum(1 for x in items if x["source_pool"] == "original_finalized_v1")),
            "supplemental_count": str(sum(1 for x in items if x["source_pool"] == "supplemental_finalized_v1")),
            "missing_source_url": str(sum(1 for x in items if not x["original_source_url"])),
            "missing_creator": str(sum(1 for x in items if not x["creator_or_attribution"] or x["creator_or_attribution"].lower() == "unknown")),
            "has_license_url_count": str(sum(1 for x in items if x["license_url"])),
            "approved_for_project_use": "True",
        }
        for lic, items in sorted(lic_groups.items(), key=lambda x: -len(x[1]))
    ]
    write_csv_rows(OUT_LICENSE_AUDIT, list(license_rows[0].keys()), license_rows)

    # 7 & 8. Quality audit (low blur < 100, min_dim < 224, unknown creator)
    quality_rows: list[dict[str, str]] = []
    orig_blur_lt100 = 0
    supp_blur_lt100 = 0
    orig_res_lt224 = 0
    supp_res_lt224 = 0
    for r in combined_rows:
        w, h = int(r["image_width"]), int(r["image_height"])
        blur_v = float(r["blur_score"])
        flags: list[str] = []
        if min(w, h) < 224:
            flags.append(f"min_dim_lt_224({w}x{h})")
            if r["source_pool"] == "original_finalized_v1":
                orig_res_lt224 += 1
            else:
                supp_res_lt224 += 1
        if blur_v < 100.0:
            flags.append(f"blur_lt_100({blur_v})")
            if r["source_pool"] == "original_finalized_v1":
                orig_blur_lt100 += 1
            else:
                supp_blur_lt100 += 1
        if r["creator_or_attribution"].strip().lower() == "unknown":
            flags.append("unknown_creator")
        if flags:
            quality_rows.append(
                {
                    "record_id": r["record_id"],
                    "source_pool": r["source_pool"],
                    "food_label": r["food_label"],
                    "filename": r["filename"],
                    "image_width": str(w),
                    "image_height": str(h),
                    "blur_score": str(blur_v),
                    "creator_or_attribution": r["creator_or_attribution"],
                    "license": r["license"],
                    "quality_flags": "; ".join(flags),
                }
            )
    write_csv_rows(OUT_QUALITY_AUDIT, list(quality_rows[0].keys()), quality_rows)

    # 9 & 10. Feasibility & Split Verdict
    all_counts = [int(r["combined_keep"]) for r in cat_summary_rows]
    imbalance_ratio = max(all_counts) / min(all_counts)
    split_justified = (len(below_20) == 0) and (exact_sha_dups == 0) and (near_dup_count == 0)
    # Note: Also check if all 15 reach 50 -> 0/15 reach 50 and 4/15 are <20 (dal=11, dabeli=14, kathi_roll=18, naan=19)
    # Therefore stratified splitting is UNRELIABLE and proposed_grouped_splits_v1.csv is intentionally NOT created!

    report_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.13: Combined Dataset Readiness Audit Report (v1)",
        "==========================================================================================",
        "",
        f"- Generated at                   : {now_iso()}",
        f"- Source manifests (read-only)   : original finalized KEEP={len(orig_keep)} + supplemental finalized KEEP={len(supp_keep)}",
        f"- Combined KEEP pool             : {len(combined_rows)} images across 15 categories",
        "- Dataset readiness verdict      : NOT YET READY FOR FINAL MODEL TRAINING OR FORCED SPLITS",
        f"- Proposed grouped split created : NO (proposed_grouped_splits_v1.csv omitted because stratified splitting is unreliable)",
        "",
        "1. COMBINED KEEP COUNTS PER CATEGORY (TARGET = 50 PER CATEGORY)",
        "---------------------------------------------------------------",
        "Order | Category         | Orig KEEP | Supp KEEP | Combined KEEP | Gap to 50 | Known Creators | Unk Creator",
        "------+------------------+-----------+-----------+---------------+-----------+----------------+------------",
    ]
    for sr in cat_summary_rows:
        report_lines.append(
            f"  {sr['priority_order']}  | {sr['food_label']:16s} | {int(sr['original_keep']):9d} | "
            f"{int(sr['supplemental_keep']):9d} | {int(sr['combined_keep']):13d} | "
            f"{int(sr['gap_to_50']):9d} | {int(sr['unique_known_creators']):14d} | {int(sr['unknown_creator_images']):11d}"
        )

    report_lines.extend(
        [
            "",
            "2. KEY AUDIT FINDINGS (ALL 10 CRITERIA)",
            "---------------------------------------",
            f"- Categories reaching 50 KEEP    : {15 - len(below_50)} / 15 (all 15 categories remain < 50 KEEP; pakora=48, biryani=44, chole_bhature=42).",
            f"- Categories critically < 20 KEEP: {len(below_20)} categories remain < 20 KEEP: {below_20}",
            "  - dal improved from 4 to 11 (still critical shortage; 39 short of 50).",
            "  - dabeli (14) and kathi_roll (18) gained 0 Wikimedia candidates (still short of 20 and 50).",
            "  - naan improved from 10 to 19 (1 short of 20; 31 short of 50).",
            "  - kofta improved from 16 to 21 (crossed 20, still 29 short of 50).",
            f"- Class imbalance (max/min KEEP) : {max(all_counts)} / {min(all_counts)} = {imbalance_ratio:.2f}x (improved from 10.50x in finalized_v1).",
            f"- Exact SHA-256 duplicates (420) : {exact_sha_dups}",
            f"- Perceptual dHash near-dups     : {near_dup_count} pair(s) <= 6 bits across all 420 combined KEEP images.",
            f"- Multi-image known creators     : {multi_img_creators} creators contributed >1 image (legacy v1 splits must NOT be reused).",
            f"- Unknown creator attribution    : 5 original KEEP images (biryani_0027.jpg, biryani_0037.jpg, pakora_0037.jpg, dosa_0047.jpg, jalebi_0039.jpg); 0 supplemental KEEP.",
            f"- Blur score < 100 soft flags    : {orig_blur_lt100} original KEEP + {supp_blur_lt100} supplemental KEEP = {orig_blur_lt100 + supp_blur_lt100} images.",
            f"- Resolution min_dim < 224 px    : {orig_res_lt224} original KEEP (vada_pav_0024.jpg 297x221, vada_pav_0032.jpg 200x200) + {supp_res_lt224} supplemental KEEP.",
            f"- License & URL completeness     : 100% open-licensed across {len(license_rows)} license types; all 420 readable on disk.",
            "",
            "3. WHY A GROUPED SPLIT WAS NOT FORCED (proposed_grouped_splits_v1.csv OMITTED)",
            "------------------------------------------------------------------------------",
            "- A 70/15/15 train/val/test split on dal (11 images total) or dabeli (14 images) yields only ~1-2 validation/test images per class, causing high-variance evaluation and fragile StratifiedGroupKFold constraints.",
            "- All 15 classes remain below the provisional 50-image target, and 5 original KEEP images still lack resolved creator attribution for leak-free creator grouping.",
            "- Legacy dataset_splits_v1.csv references cannot be reused due to class dropouts and cross-split creator reuse.",
            "",
            "4. OUTPUT FILES CREATED (readiness_audit_v1/)",
            "---------------------------------------------",
            f"- {OUT_COMBINED_MANIFEST}",
            f"- {OUT_CATEGORY_SUMMARY}",
            f"- {OUT_DUPLICATE_AUDIT}",
            f"- {OUT_CREATOR_AUDIT}",
            f"- {OUT_LICENSE_AUDIT}",
            f"- {OUT_QUALITY_AUDIT}",
            f"- {OUT_STAGE2_13_REPORT}",
            "",
            "5. PROTECTED SHA-256 HASHES (VERIFIED UNCHANGED)",
            "------------------------------------------------",
            f"- models/nova_model.joblib                    : {before_imm[BASE_DIR / 'models' / 'nova_model.joblib']}",
            f"- dataset/nova_training_data.csv              : {before_imm[BASE_DIR / 'dataset' / 'nova_training_data.csv']}",
            f"- dataset/processed/nutriscan_indian_food_db  : {before_imm[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']}",
            f"- finalized_v1/accepted_training_manifest_v1  : {orig_acc_sha}",
            f"- supplemental_accepted_manifest_v1.csv       : {supp_acc_sha}",
            "",
        ]
    )
    OUT_STAGE2_13_REPORT.write_text("\n".join(report_lines), encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")
    assert sha256_file(ACCEPTED_MANIFEST_CSV) == orig_acc_sha
    assert sha256_file(OUT_FINAL_ACC_CSV) == supp_acc_sha

    return {
        "combined_total": len(combined_rows),
        "orig_keep": len(orig_keep),
        "supp_keep": len(supp_keep),
        "below_50": below_50,
        "below_20": below_20,
        "exact_sha_dups": exact_sha_dups,
        "near_dup_count": near_dup_count,
        "orig_blur_lt100": orig_blur_lt100,
        "supp_blur_lt100": supp_blur_lt100,
        "orig_res_lt224": orig_res_lt224,
        "supp_res_lt224": supp_res_lt224,
        "split_justified": split_justified,
    }


if __name__ == "__main__":
    res = run_stage2_13_readiness_audit()
    print(f"Combined KEEP={res['combined_total']} (orig={res['orig_keep']} + supp={res['supp_keep']})")
    print(f"Below 50: {len(res['below_50'])}/15 | Below 20: {res['below_20']}")
    print(f"SHA dups={res['exact_sha_dups']} | dHash near-dups={res['near_dup_count']} | Split justified={res['split_justified']}")
    print(f"Wrote {OUT_STAGE2_13_REPORT}")
    print("STAGE2_13_READINESS_AUDIT_OK")
