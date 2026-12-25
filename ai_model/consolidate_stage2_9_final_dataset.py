from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image

from prepare_stage2_8b_review_system import (
    BASE_DIR,
    DATASET_DIR,
    PROTECTED_BASELINE_HASHES,
    REPORTS_DIR,
    V1_ALL_554_CSV,
    V2_ALL_554_CSV,
    WORKFLOW_DIR,
    collect_immutable_snapshot,
)
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, sha256_file, write_csv_rows


MANIFEST_V1_CSV = DATASET_DIR / "manifests" / "dataset_manifest_v1.csv"
SPLITS_V1_CSV = DATASET_DIR / "manifests" / "dataset_splits_v1.csv"
STAGE2_8C_REPORT = REPORTS_DIR / "stage2_8c_json_import_report_v1.txt"

FINALIZED_DIR = DATASET_DIR / "finalized_v1"
MASTER_FINAL_CSV = FINALIZED_DIR / "master_human_review_final_v1.csv"
ACCEPTED_MANIFEST_CSV = FINALIZED_DIR / "accepted_training_manifest_v1.csv"
FLAGGED_MANIFEST_CSV = FINALIZED_DIR / "flagged_images_manifest_v1.csv"
REJECTED_MANIFEST_CSV = FINALIZED_DIR / "rejected_images_manifest_v1.csv"
CATEGORY_SUMMARY_CSV = FINALIZED_DIR / "final_category_summary_v1.csv"
AUDIT_TXT = FINALIZED_DIR / "final_dataset_audit_v1.txt"
FINAL_REPORT_TXT = REPORTS_DIR / "stage2_9_final_human_label_consolidation_report_v1.txt"

MIN_RECOMMENDED_KEEP_PER_CLASS = 20
DHASH_NEAR_DUP_MAX_BITS = 6

FINAL_COLS = [
    "image_id",
    "priority_order",
    "review_order",
    "food_label",
    "filename",
    "relative_image_path",
    "original_image_path",
    "human_final_decision",
    "human_reason",
    "reviewer_status",
    "training_eligible",
    "exclusion_reason",
    "antigravity_recommendation",
    "recommendation_reason",
    "source_dataset",
    "original_source_url",
    "creator_or_attribution",
    "license",
    "download_date",
    "image_width",
    "image_height",
    "file_format",
    "sha256",
    "dhash",
    "blur_score",
    "manifest_duplicate_group",
    "v1_manifest_review_status",
    "v1_split_reference",
    "decision_source",
    "last_updated_at",
]


def dhash_hamming(h1: str, h2: str) -> int:
    if not h1 or not h2 or len(h1) != len(h2):
        return 64
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def pre_consolidation_verify() -> tuple[list[dict[str, str]], dict[str, dict[str, str]], dict[str, str]]:
    if not STAGE2_8C_REPORT.exists():
        raise FileNotFoundError(f"Missing Stage 2.8C report: {STAGE2_8C_REPORT}")
    # Read Stage 2.8C report before consolidation
    _ = STAGE2_8C_REPORT.read_text(encoding="utf-8")

    w2_rows = read_csv_rows(V2_ALL_554_CSV)
    if len(w2_rows) != 554:
        raise ValueError(f"Expected 554 rows in {V2_ALL_554_CSV}, got {len(w2_rows)}")

    if len({r["filename"] for r in w2_rows}) != 554:
        raise ValueError("Duplicate filenames in working v2 CSV")
    if len({r["sha256"] for r in w2_rows}) != 554:
        raise ValueError("Duplicate SHA-256 hashes in working v2 CSV")

    pending = [r["filename"] for r in w2_rows if r["human_final_decision"] == "pending" or r["reviewer_status"] != "confirmed"]
    if pending:
        raise ValueError(f"Pending or unconfirmed decisions remain ({len(pending)}): {pending}")

    invalid = [r["filename"] for r in w2_rows if r["human_final_decision"] not in {"KEEP", "FLAG", "REJECT"}]
    if invalid:
        raise ValueError(f"Invalid decisions found: {invalid}")

    diff_from_rec = sum(1 for r in w2_rows if r["human_final_decision"] != r["antigravity_recommendation"])
    if diff_from_rec == 0:
        raise RuntimeError("Human decisions match all recommendations 100%; verify manual review authenticity.")

    man_by_fn = {Path(r["reviewed_relative_path"]).name: r for r in read_csv_rows(MANIFEST_V1_CSV)}
    splits_by_fn = {Path(r["relative_image_path"]).name: r["split"] for r in read_csv_rows(SPLITS_V1_CSV)}

    for r in w2_rows:
        fn = r["filename"]
        if fn not in man_by_fn:
            raise KeyError(f"Missing {fn} in dataset_manifest_v1.csv")
        m = man_by_fn[fn]
        img_p = Path(r["original_image_path"])
        if not img_p.exists():
            raise FileNotFoundError(f"Image missing on disk: {img_p}")
        with Image.open(img_p) as im:
            im.verify()
        with Image.open(img_p) as im:
            im.load()
            w, h = im.size
        if w <= 0 or h <= 0:
            raise ValueError(f"Unreadable image dimensions for {fn}")
        if sha256_file(img_p) != m["sha256"]:
            raise ValueError(f"SHA-256 mismatch on disk for {fn}")
        if not m["original_source_url"] or not m["license"] or m["license"].lower() == "unknown" or not m["creator_or_attribution"]:
            raise ValueError(f"Incomplete metadata for {fn}")

    return w2_rows, man_by_fn, splits_by_fn


def main() -> None:
    before_imm = collect_immutable_snapshot()
    v2_working_before_sha = sha256_file(V2_ALL_554_CSV)

    w2_rows, man_by_fn, splits_by_fn = pre_consolidation_verify()

    master_rows: list[dict[str, str]] = []
    accepted_rows: list[dict[str, str]] = []
    flagged_rows: list[dict[str, str]] = []
    rejected_rows: list[dict[str, str]] = []

    for r in w2_rows:
        fn = r["filename"]
        m = man_by_fn[fn]
        hd = r["human_final_decision"]
        eligible = "True" if hd == "KEEP" else "False"
        excl = "" if hd == "KEEP" else ("human_flagged_for_followup" if hd == "FLAG" else "human_rejected")
        row = {
            "image_id": m["image_id"],
            "priority_order": r["priority_order"],
            "review_order": r["review_order"],
            "food_label": r["food_label"],
            "filename": fn,
            "relative_image_path": r["relative_image_path"],
            "original_image_path": r["original_image_path"],
            "human_final_decision": hd,
            "human_reason": r["human_reason"],
            "reviewer_status": r["reviewer_status"],
            "training_eligible": eligible,
            "exclusion_reason": excl,
            "antigravity_recommendation": r["antigravity_recommendation"],
            "recommendation_reason": r["recommendation_reason"],
            "source_dataset": m["source_dataset"],
            "original_source_url": m["original_source_url"],
            "creator_or_attribution": m["creator_or_attribution"],
            "license": m["license"],
            "download_date": m["download_date"],
            "image_width": m["image_width"],
            "image_height": m["image_height"],
            "file_format": m["file_format"],
            "sha256": m["sha256"],
            "dhash": m["dhash"],
            "blur_score": m["blur_score"],
            "manifest_duplicate_group": m["duplicate_group"],
            "v1_manifest_review_status": m["review_status"],
            "v1_split_reference": splits_by_fn.get(fn, "NONE"),
            "decision_source": r.get("decision_source", ""),
            "last_updated_at": r.get("last_updated_at", ""),
        }
        master_rows.append(row)
        if hd == "KEEP":
            accepted_rows.append(row)
        elif hd == "FLAG":
            flagged_rows.append(row)
        else:
            rejected_rows.append(row)

    # Strict safety assertions before writing training manifest
    assert len(master_rows) == 554
    assert len(accepted_rows) + len(flagged_rows) + len(rejected_rows) == 554
    assert all(x["human_final_decision"] == "KEEP" and x["training_eligible"] == "True" for x in accepted_rows)
    assert all(x["human_final_decision"] == "FLAG" and x["training_eligible"] == "False" for x in flagged_rows)
    assert all(x["human_final_decision"] == "REJECT" and x["training_eligible"] == "False" for x in rejected_rows)

    FINALIZED_DIR.mkdir(parents=True, exist_ok=True)
    write_csv_rows(MASTER_FINAL_CSV, FINAL_COLS, master_rows)
    write_csv_rows(ACCEPTED_MANIFEST_CSV, FINAL_COLS, accepted_rows)
    write_csv_rows(FLAGGED_MANIFEST_CSV, FINAL_COLS, flagged_rows)
    write_csv_rows(REJECTED_MANIFEST_CSV, FINAL_COLS, rejected_rows)

    # Category summary & statistics
    by_cat: dict[str, list[dict[str, str]]] = {cat: [] for cat in PRIORITY_ORDER}
    for row in master_rows:
        by_cat[row["food_label"]].append(row)

    total_keep = len(accepted_rows)
    total_flag = len(flagged_rows)
    total_reject = len(rejected_rows)

    summary_rows: list[dict[str, str]] = []
    insufficient_cats: list[tuple[str, int, int, int, int]] = []
    for idx, cat in enumerate(PRIORITY_ORDER, start=1):
        c_rows = by_cat[cat]
        k_rows = [x for x in c_rows if x["human_final_decision"] == "KEEP"]
        f_count = sum(1 for x in c_rows if x["human_final_decision"] == "FLAG")
        r_count = sum(1 for x in c_rows if x["human_final_decision"] == "REJECT")
        v1_tr = sum(1 for x in k_rows if x["v1_split_reference"] == "train")
        v1_va = sum(1 for x in k_rows if x["v1_split_reference"] == "validation")
        v1_te = sum(1 for x in k_rows if x["v1_split_reference"] == "test")
        v1_none = sum(1 for x in k_rows if x["v1_split_reference"] == "NONE")
        insufficient = (len(k_rows) < MIN_RECOMMENDED_KEEP_PER_CLASS) or (v1_va == 0) or (v1_te == 0) or (v1_tr == 0)
        if insufficient:
            insufficient_cats.append((cat, len(k_rows), v1_tr, v1_va, v1_te))
        summary_rows.append(
            {
                "priority_order": f"{idx:02d}",
                "food_label": cat,
                "total_reviewed": str(len(c_rows)),
                "keep_count": str(len(k_rows)),
                "flag_count": str(f_count),
                "reject_count": str(r_count),
                "keep_rate_pct": f"{100.0 * len(k_rows) / len(c_rows):.1f}%",
                "share_of_accepted_pct": f"{100.0 * len(k_rows) / total_keep:.2f}%",
                "v1_train_keep": str(v1_tr),
                "v1_val_keep": str(v1_va),
                "v1_test_keep": str(v1_te),
                "v1_unassigned_keep": str(v1_none),
                "insufficient_for_split": str(insufficient),
                "sufficiency_status": "CRITICAL_LOW" if len(k_rows) < 10 else ("LOW_BELOW_20" if len(k_rows) < 20 else "ADEQUATE_20_PLUS"),
            }
        )

    write_csv_rows(CATEGORY_SUMMARY_CSV, list(summary_rows[0].keys()), summary_rows)

    # Quality, duplicate, near-duplicate, license & leakage diagnostics
    lic_all = Counter(x["license"] for x in master_rows)
    lic_keep = Counter(x["license"] for x in accepted_rows)
    unknown_creators_all = [x["filename"] for x in master_rows if x["creator_or_attribution"].strip().lower() == "unknown"]
    unknown_creators_keep = [x["filename"] for x in accepted_rows if x["creator_or_attribution"].strip().lower() == "unknown"]
    low_res_keep = [
        (x["filename"], int(x["image_width"]), int(x["image_height"]))
        for x in accepted_rows
        if min(int(x["image_width"]), int(x["image_height"])) < 224
    ]
    low_blur_keep = [
        (x["filename"], float(x["blur_score"]))
        for x in accepted_rows
        if float(x["blur_score"]) < 100.0
    ]

    # Exact SHA-256 duplicates across all 554 & split leakage check across v1_split_reference
    sha_to_rows = defaultdict(list)
    dup_group_to_rows = defaultdict(list)
    creator_splits_keep = defaultdict(set)
    for x in accepted_rows:
        sha_to_rows[x["sha256"]].append(x["filename"])
        if x["manifest_duplicate_group"]:
            dup_group_to_rows[x["manifest_duplicate_group"]].append((x["filename"], x["v1_split_reference"]))
        cr = x["creator_or_attribution"].strip()
        if cr and cr.lower() != "unknown" and x["v1_split_reference"] != "NONE":
            creator_splits_keep[cr].add(x["v1_split_reference"])

    creator_leakage_in_v1_splits = {
        cr: sorted(sp) for cr, sp in creator_splits_keep.items() if len(sp) > 1
    }

    # dhash near-duplicate pairs within KEEP images and across all 554 images
    near_dup_all: list[tuple[str, str, str, str, int]] = []
    near_dup_keep: list[tuple[str, str, int, str, str]] = []
    for i in range(len(master_rows)):
        a = master_rows[i]
        for j in range(i + 1, len(master_rows)):
            b = master_rows[j]
            dist = dhash_hamming(a["dhash"], b["dhash"])
            if dist <= DHASH_NEAR_DUP_MAX_BITS:
                near_dup_all.append(
                    (a["filename"], b["filename"], a["human_final_decision"], b["human_final_decision"], dist)
                )
                if a["human_final_decision"] == "KEEP" and b["human_final_decision"] == "KEEP":
                    near_dup_keep.append(
                        (a["filename"], b["filename"], dist, a["v1_split_reference"], b["v1_split_reference"])
                    )

    keep_counts = [int(r["keep_count"]) for r in summary_rows]
    imbalance_ratio = max(keep_counts) / min(keep_counts)

    audit_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.9: Final Consolidated Dataset Audit (v1)",
        "==========================================================================================",
        "",
        f"- Generated at                   : {now_iso()}",
        f"- Total human-reviewed images    : {len(master_rows)} (0 pending)",
        f"- Human KEEP (training-eligible) : {total_keep} ({100.0 * total_keep / 554:.1f}%)",
        f"- Human FLAG (excluded)          : {total_flag} ({100.0 * total_flag / 554:.1f}%)",
        f"- Human REJECT (excluded)        : {total_reject} ({100.0 * total_reject / 554:.1f}%)",
        f"- Class imbalance (max/min KEEP) : {max(keep_counts)} / {min(keep_counts)} = {imbalance_ratio:.2f}x",
        f"- New finalized train/val/test split created? : NO (blocked due to insufficient class size & split imbalance)",
        "",
        "1. CATEGORY-WISE CONSOLIDATION & SUFFICIENCY",
        "--------------------------------------------",
        "Order | Category         | Total | KEEP | FLAG | REJECT | Acc Share | v1(Tr/Va/Te) | Status",
        "------+------------------+-------+------+------+--------+-----------+--------------+---------------",
    ]
    for sr in summary_rows:
        sp = f"{sr['v1_train_keep']}/{sr['v1_val_keep']}/{sr['v1_test_keep']}"
        audit_lines.append(
            f"  {sr['priority_order']}  | {sr['food_label']:16s} | {int(sr['total_reviewed']):5d} | "
            f"{int(sr['keep_count']):4d} | {int(sr['flag_count']):4d} | {int(sr['reject_count']):6d} | "
            f"{sr['share_of_accepted_pct']:>9s} | {sp:12s} | {sr['sufficiency_status']}"
        )

    audit_lines.extend(
        [
            "",
            "2. DUPLICATES, NEAR-DUPLICATES & SPLIT LEAKAGE AUDIT",
            "----------------------------------------------------",
            f"- Exact SHA-256 duplicates (all 554)        : {sum(1 for v in sha_to_rows.values() if len(v) > 1)} (0)",
            f"- Manifest duplicate_group entries in KEEP  : {len(dup_group_to_rows)} -> {dict(dup_group_to_rows)}",
            f"- dHash near-dup pairs (<= {DHASH_NEAR_DUP_MAX_BITS} bits, all 554): {len(near_dup_all)} -> {near_dup_all}",
            f"- dHash near-dup pairs within KEEP          : {len(near_dup_keep)} -> {near_dup_keep}",
            f"- Known creators spanning >1 v1 split (KEEP): {len(creator_leakage_in_v1_splits)} (0 = creator grouping intact in v1 splits)",
            "",
            "3. IMAGE QUALITY, RESOLUTION & METADATA AUDIT",
            "---------------------------------------------",
            f"- Missing or unreadable image files         : 0",
            f"- Missing attribution/license/URL fields    : 0 (however, creator='unknown' for {len(unknown_creators_all)}/554 total, {len(unknown_creators_keep)}/{total_keep} KEEP: {unknown_creators_keep})",
            f"- KEEP images with min dimension < 224 px   : {len(low_res_keep)} -> {low_res_keep}",
            f"- KEEP images with blur_score < 100         : {len(low_blur_keep)} -> {[x[0] for x in low_blur_keep]}",
            f"- License distribution (all 554)            : {dict(lic_all)}",
            f"- License distribution (KEEP 343)           : {dict(lic_keep)}",
            "",
            "4. WHY A NEW TRAINING SPLIT WAS NOT CREATED",
            "-------------------------------------------",
            f"- Classes below {MIN_RECOMMENDED_KEEP_PER_CLASS} KEEP images ({len(insufficient_cats)}/15): {[(c, k) for c, k, *_ in insufficient_cats]}",
            "- Critical bottleneck: 'dal' has only 4 KEEP images total (and 0 validation images in v1 split references).",
            "- Next lowest classes: 'naan' (10 KEEP, only 1 v1 validation), 'dabeli' (14 KEEP, 4 train), 'kofta' (16), 'pakora' (17), 'kathi_roll' (18), 'biryani' (19).",
            "- Recommendation: Review FLAG images (especially dal=12 FLAG, biryani=16 FLAG, paneer_dish=9 FLAG, kofta=6 FLAG) and/or collect clean samples for underrepresented classes before creating a finalized stratified train/val/test split.",
            "",
        ]
    )
    AUDIT_TXT.write_text("\n".join(audit_lines), encoding="utf-8")

    # Verify protected & v1/v2 baselines untouched
    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified during consolidation: {p}")
    if sha256_file(V2_ALL_554_CSV) != v2_working_before_sha:
        raise RuntimeError("Working v2 CSV modified during consolidation")

    # Write Stage 2.9 master report
    report_lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.9: Final Human Label Consolidation Report (v1)",
        "==========================================================================================",
        "",
        "1. FINAL CONSOLIDATED DECISION TOTALS (554 IMAGES, 0 PENDING)",
        "-------------------------------------------------------------",
        f"- Total images consolidated      : {len(master_rows)}",
        f"- Training-eligible (KEEP)       : {total_keep} ({100.0 * total_keep / 554:.1f}%)",
        f"- Excluded FLAG (for review)     : {total_flag} ({100.0 * total_flag / 554:.1f}%)",
        f"- Excluded REJECT (unusable)     : {total_reject} ({100.0 * total_reject / 554:.1f}%)",
        f"- Class imbalance ratio (max/min): {max(keep_counts)} / {min(keep_counts)} = {imbalance_ratio:.2f}x",
        f"- Finalized training split       : NOT CREATED (insufficient KEEP data in dal=4 [0 v1 val], naan=10, dabeli=14, kofta=16, pakora=17, kathi_roll=18, biryani=19)",
        "",
        "2. CREATED VERSIONED MASTER FILES (dataset\\image_recognition_v1\\finalized_v1\\)",
        "--------------------------------------------------------------------------------",
        f"- Master dataset (554)           : {MASTER_FINAL_CSV}",
        f"- Accepted training manifest (343): {ACCEPTED_MANIFEST_CSV}",
        f"- Flagged images manifest (73)   : {FLAGGED_MANIFEST_CSV}",
        f"- Rejected images manifest (138) : {REJECTED_MANIFEST_CSV}",
        f"- Category summary (15 classes)  : {CATEGORY_SUMMARY_CSV}",
        f"- Dataset audit report           : {AUDIT_TXT}",
        "",
        "3. CATEGORY-WISE STATISTICS",
        "---------------------------",
        "Order | Category         | Total | KEEP | FLAG | REJECT | Acc Share | Status",
        "------+------------------+-------+------+------+--------+-----------+---------------",
    ]
    for sr in summary_rows:
        report_lines.append(
            f"  {sr['priority_order']}  | {sr['food_label']:16s} | {int(sr['total_reviewed']):5d} | "
            f"{int(sr['keep_count']):4d} | {int(sr['flag_count']):4d} | {int(sr['reject_count']):6d} | "
            f"{sr['share_of_accepted_pct']:>9s} | {sr['sufficiency_status']}"
        )

    report_lines.extend(
        [
            "",
            "4. PROTECTED BASELINE SHA-256 HASHES (VERIFIED UNCHANGED)",
            "---------------------------------------------------------",
            f"- models/nova_model.joblib                    : {after_imm[BASE_DIR / 'models' / 'nova_model.joblib']}",
            f"- dataset/nova_training_data.csv              : {after_imm[BASE_DIR / 'dataset' / 'nova_training_data.csv']}",
            f"- dataset/processed/nutriscan_indian_food_db  : {after_imm[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']}",
            f"- dabeli_human_decisions_v1.csv               : {after_imm[REPORTS_DIR / 'dabeli_human_decisions_v1.csv']}",
            f"- remaining_14_categories_human_decisions_v1  : {after_imm[REPORTS_DIR / 'remaining_14_categories_human_decisions_v1.csv']}",
            f"- Stage 2.8A 00_all_554_working_review_v1.csv : {after_imm[V1_ALL_554_CSV]}",
            f"- Stage 2.8B/C 00_all_554_working_review_v2   : {v2_working_before_sha}",
            "",
            "5. QUALITY RISKS & RECOMMENDED NEXT STEPS (AWAITING USER APPROVAL)",
            "------------------------------------------------------------------",
            f"- 7 categories have <20 KEEP images: {[(c, k) for c, k, *_ in insufficient_cats]}",
            f"- Low resolution (<224px) in KEEP: {len(low_res_keep)} images ({[x[0] for x in low_res_keep]})",
            f"- Low blur_score (<100) in KEEP: {len(low_blur_keep)} images",
            f"- dHash near-duplicate pairs in KEEP: {len(near_dup_keep)} pairs; creator='unknown' in KEEP: {len(unknown_creators_keep)} images",
            "- Next step options once approved: review/promote legitimate FLAG images (especially 12 FLAG in dal), expand weak classes, or run controlled dataset augmentation/re-splitting.",
            "",
        ]
    )
    FINAL_REPORT_TXT.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"Created finalized dataset under {FINALIZED_DIR}")
    print(f"Summary: total=554 | KEEP={total_keep} | FLAG={total_flag} | REJECT={total_reject}")
    print(f"Wrote {FINAL_REPORT_TXT}")
    print("STAGE2_9_CONSOLIDATION_OK")


if __name__ == "__main__":
    main()
