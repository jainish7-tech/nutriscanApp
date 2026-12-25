from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"
SHEETS_DIR = REPORTS_DIR / "contact_sheets_v1"

V1_CSV = REPORTS_DIR / "manual_visual_review_v1.csv"
V2_CSV = REPORTS_DIR / "manual_visual_review_v2.csv"
S23_CSV = REPORTS_DIR / "manual_visual_review_stage2_3_v1.csv"
S23_CHECKLIST_CSV = REPORTS_DIR / "stage2_3_human_confirmation_checklist_v1.csv"
S23_GUIDE_TXT = REPORTS_DIR / "stage2_3_human_review_guide_v1.txt"
S24_CSV = REPORTS_DIR / "stage2_4_remaining_categories_review_v1.csv"
S24_REPORT_TXT = REPORTS_DIR / "stage2_4_remaining_categories_report_v1.txt"

OUT_MASTER_CSV = REPORTS_DIR / "master_human_review_checklist_v1.csv"
OUT_SUMMARY_TXT = REPORTS_DIR / "master_human_review_summary_v1.txt"

PROTECTED_BASELINE_HASHES = {
    BASE_DIR / "models" / "nova_model.joblib": "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    BASE_DIR / "dataset" / "nova_training_data.csv": "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv": "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
}

METADATA_COLS = (
    "image_id",
    "food_label",
    "source_dataset",
    "original_source_url",
    "creator_or_attribution",
    "license",
    "sha256",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_immutable_snapshot() -> dict[Path, str]:
    immutable_paths = [
        V1_CSV,
        V2_CSV,
        S23_CSV,
        S23_CHECKLIST_CSV,
        S23_GUIDE_TXT,
        S24_CSV,
        S24_REPORT_TXT,
        REPORTS_DIR / "stage2_3_biryani_paneer_review_report_v1.txt",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "manifests" / "dataset_splits_v1.csv",
        DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv",
        DATASET_DIR / "labels" / "indian_food_image_label_map_v1.csv",
        REPORTS_DIR / "skipped_license_or_download_v1.csv",
        SHEETS_DIR / "contact_sheet_summary_v1.csv",
    ]
    snap: dict[Path, str] = {}
    for p in immutable_paths:
        if not p.exists():
            raise FileNotFoundError(f"Required previous artifact missing: {p}")
        snap[p] = sha256_file(p)
    for p, expected in PROTECTED_BASELINE_HASHES.items():
        actual = sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Protected baseline hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    v2_rows = read_csv_rows(V2_CSV)
    s23_rows = read_csv_rows(S23_CSV)
    s23_chk_rows = read_csv_rows(S23_CHECKLIST_CSV)
    s24_rows = read_csv_rows(S24_CSV)

    # Index V2 by (filename, image_path)
    v2_by_key: dict[tuple[str, str], dict[str, str]] = {}
    for r in v2_rows:
        key = (Path(r["image_path"]).name, r["image_path"])
        if key in v2_by_key:
            raise RuntimeError(f"Duplicate key in V2: {key}")
        v2_by_key[key] = r

    if len(v2_by_key) != 553:
        raise RuntimeError(f"Expected 553 unique V2 keys, found {len(v2_by_key)}")

    # Verify Stage 2.3 human checklist matches Stage 2.3 review CSV cleanly by filename
    s23_chk_by_fn: dict[str, dict[str, str]] = {}
    for r in s23_chk_rows:
        fn = r["filename"]
        if fn in s23_chk_by_fn:
            raise RuntimeError(f"Duplicate filename in stage2_3_human_confirmation_checklist_v1.csv: {fn}")
        s23_chk_by_fn[fn] = r

    # Collect consolidated records keyed by (filename, image_path)
    consolidated_by_key: dict[tuple[str, str], dict[str, str]] = {}

    def register_record(
        key: tuple[str, str],
        src_row: dict[str, str],
        proposed_decision: str,
        proposed_reason: str,
        source_label: str,
    ) -> None:
        if key not in v2_by_key:
            raise RuntimeError(f"Record from {source_label} missing in V2 master: {key}")
        if key in consolidated_by_key:
            raise RuntimeError(f"Conflicting/duplicate record across stages for {key}: {source_label}")

        v2_ref = v2_by_key[key]
        for col in METADATA_COLS:
            if src_row[col] != v2_ref[col]:
                raise RuntimeError(
                    f"Metadata conflict on {key} ({col}) in {source_label}: "
                    f"{src_row[col]!r} != {v2_ref[col]!r}"
                )

        if proposed_decision not in {"KEEP", "FLAG", "REJECT", "pending"}:
            raise RuntimeError(f"Invalid normalized proposed_decision {proposed_decision!r} for {key}")

        consolidated_by_key[key] = {
            "image_id": v2_ref["image_id"],
            "filename": key[0],
            "food_label": v2_ref["food_label"],
            "image_path": key[1],
            "proposed_decision": proposed_decision,
            "proposed_reason": proposed_reason,
            "human_decision": "pending",
            "human_notes": "",
            "confirmation_status": "pending",
            "original_review_source": source_label,
            "source_dataset": v2_ref["source_dataset"],
            "original_source_url": v2_ref["original_source_url"],
            "creator_or_attribution": v2_ref["creator_or_attribution"],
            "license": v2_ref["license"],
            "sha256": v2_ref["sha256"],
        }

    # 1) 10 preliminary Dal decisions from Stage 2.2 (manual_visual_review_v2.csv)
    dal_s22_count = 0
    for r in v2_rows:
        if r["food_label"] == "dal" and r["visual_review_status"] != "pending":
            key = (Path(r["image_path"]).name, r["image_path"])
            raw_status = r["visual_review_status"].strip()
            if raw_status == "flagged":
                norm_decision = "FLAG"
            elif raw_status == "preliminary_keep":
                norm_decision = "KEEP"
            else:
                raise RuntimeError(f"Unexpected Stage 2.2 status {raw_status!r} for {key}")
            register_record(
                key=key,
                src_row=r,
                proposed_decision=norm_decision,
                proposed_reason=r["reviewer_notes"].strip(),
                source_label="manual_visual_review_v2.csv (Stage 2.2)",
            )
            dal_s22_count += 1
    if dal_s22_count != 10:
        raise RuntimeError(f"Expected 10 Stage 2.2 Dal records, found {dal_s22_count}")

    # 2) 85 Biryani and Paneer records from Stage 2.3
    if len(s23_rows) != 85:
        raise RuntimeError(f"Expected 85 Stage 2.3 records, found {len(s23_rows)}")
    for r in s23_rows:
        key = (r["filename"], r["image_path"])
        if key[0] != Path(key[1]).name:
            raise RuntimeError(f"Filename/image_path mismatch in Stage 2.3: {key}")
        chk = s23_chk_by_fn.get(key[0])
        if not chk:
            raise RuntimeError(f"Missing in stage2_3_human_confirmation_checklist_v1.csv: {key[0]}")
        if (
            chk["food_label"] != r["food_label"]
            or chk["proposed_decision"] != r["proposed_decision"]
            or chk["proposed_reason"] != r["reason"]
        ):
            raise RuntimeError(f"Conflict between Stage 2.3 CSV and Stage 2.3.1 checklist for {key[0]}")
        register_record(
            key=key,
            src_row=r,
            proposed_decision=r["proposed_decision"].strip(),
            proposed_reason=r["reason"].strip(),
            source_label="manual_visual_review_stage2_3_v1.csv (Stage 2.3)",
        )

    # 3) 458 records from Stage 2.4
    if len(s24_rows) != 458:
        raise RuntimeError(f"Expected 458 Stage 2.4 records, found {len(s24_rows)}")
    for r in s24_rows:
        key = (r["filename"], r["image_path"])
        if key[0] != Path(key[1]).name:
            raise RuntimeError(f"Filename/image_path mismatch in Stage 2.4: {key}")
        register_record(
            key=key,
            src_row=r,
            proposed_decision=r["proposed_decision"].strip(),
            proposed_reason=r["proposed_reason"].strip(),
            source_label="stage2_4_remaining_categories_review_v1.csv (Stage 2.4)",
        )

    # Verify exact 553-record coverage matching V2 keys
    if set(consolidated_by_key.keys()) != set(v2_by_key.keys()):
        missing = set(v2_by_key.keys()) - set(consolidated_by_key.keys())
        extra = set(consolidated_by_key.keys()) - set(v2_by_key.keys())
        raise RuntimeError(f"Coverage mismatch! missing={missing}, extra={extra}")

    # Preserve V2 canonical ordering
    master_rows = [
        consolidated_by_key[(Path(r["image_path"]).name, r["image_path"])]
        for r in v2_rows
    ]

    fieldnames = [
        "image_id",
        "filename",
        "food_label",
        "image_path",
        "proposed_decision",
        "proposed_reason",
        "human_decision",
        "human_notes",
        "confirmation_status",
        "original_review_source",
        "source_dataset",
        "original_source_url",
        "creator_or_attribution",
        "license",
        "sha256",
    ]
    with OUT_MASTER_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(master_rows)

    # Build category summary
    by_cat: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in master_rows:
        by_cat[r["food_label"]].append(r)

    overall_decisions = Counter(r["proposed_decision"] for r in master_rows)
    overall_sources = Counter(r["original_review_source"] for r in master_rows)

    summary_lines = [
        "======================================================================",
        "NutriScan Phase 3 - Stage 2.5: Master Human Review Summary (553 Images)",
        "======================================================================",
        "",
        "1. CONSOLIDATION OVERVIEW",
        "-------------------------",
        f"- Master checklist file   : {OUT_MASTER_CSV}",
        f"- Total unique image rows : {len(master_rows)}",
        f"- Food categories         : {len(by_cat)} (all 15 categories represented)",
        "- Source composition (matched by filename + image_path):",
        f"  * manual_visual_review_v2.csv (Stage 2.2 Dal)            : {overall_sources['manual_visual_review_v2.csv (Stage 2.2)']}",
        f"  * manual_visual_review_stage2_3_v1.csv (Stage 2.3)       : {overall_sources['manual_visual_review_stage2_3_v1.csv (Stage 2.3)']}",
        f"  * stage2_4_remaining_categories_review_v1.csv (Stage 2.4): {overall_sources['stage2_4_remaining_categories_review_v1.csv (Stage 2.4)']}",
        "- Proposed decisions total (ALL UNCONFIRMED PROPOSALS):",
        f"  * KEEP={overall_decisions['KEEP']}, FLAG={overall_decisions['FLAG']}, "
        f"REJECT={overall_decisions['REJECT']}, pending={overall_decisions['pending']}",
        f"- Human confirmation status: pending on ALL {sum(1 for r in master_rows if r['confirmation_status'] == 'pending')} rows.",
        "",
        "2. PER-CATEGORY SUMMARY (ALL 15 CATEGORIES)",
        "-------------------------------------------",
        "Category         | Total | Prop KEEP | Prop FLAG | Prop REJECT | Prop pending | Human Pending",
        "-----------------+-------+-----------+-----------+-------------+--------------+--------------",
    ]

    cat_stats: dict[str, tuple[int, int, int, int, int]] = {}
    for cat in sorted(by_cat):
        rows = by_cat[cat]
        tot = len(rows)
        k = sum(1 for r in rows if r["proposed_decision"] == "KEEP")
        fl = sum(1 for r in rows if r["proposed_decision"] == "FLAG")
        rj = sum(1 for r in rows if r["proposed_decision"] == "REJECT")
        pn = sum(1 for r in rows if r["proposed_decision"] == "pending")
        hp = sum(1 for r in rows if r["confirmation_status"] == "pending")
        cat_stats[cat] = (tot, k, fl, rj, pn)
        summary_lines.append(
            f"{cat:16s} | {tot:5d} | {k:9d} | {fl:9d} | {rj:11d} | {pn:12d} | {hp:13d}"
        )

    keep_values = [v[1] for v in cat_stats.values()]
    summary_lines.extend(
        [
            "",
            "3. KEY QUALITY CONCERNS TO VERIFY DURING HUMAN REVIEW",
            "-----------------------------------------------------",
            f"- Dal has very few proposed clean examples: only {cat_stats['dal'][1]} proposed KEEP out of {cat_stats['dal'][0]} images "
            "(dal_0054 from Stage 2.2 plus dal_0016, dal_0017, dal_0020 from Stage 2.4); 18 flagged (mostly mixed thalis).",
            f"- Dabeli has {cat_stats['dabeli'][3]} proposed REJECTs (Arbres_rue_Dabeli_Yopougon_* / Fleurs_rue_Dabeli_Yopougon_* "
            "street trees and flowers) out of 47 accepted images, leaving only 13 proposed KEEP — verify carefully before removal.",
            f"- Naan has only {cat_stats['naan'][1]} proposed KEEP out of {cat_stats['naan'][0]} accepted images "
            "(heavy curries, green soup, fried eggs, tandoor people, and newspaper backgrounds).",
            f"- Kofta needs additional investigation: {cat_stats['kofta'][0]} accepted includes {cat_stats['kofta'][3]} proposed REJECTs "
            f"(Jonasz Kofta portraits/plaque/statue + Armenian infographic), {cat_stats['kofta'][4]} pending uncertain items, "
            "and non-Indian kofta variants mixed with Indian curry koftas.",
            f"- Pakora ({cat_stats['pakora'][1]} KEEP, {cat_stats['pakora'][2]} FLAG, {cat_stats['pakora'][4]} pending) and "
            f"Pani Puri ({cat_stats['pani_puri'][1]} KEEP, {cat_stats['pani_puri'][2]} FLAG, {cat_stats['pani_puri'][4]} pending) "
            "have potential category confusion (pakora vs samosas, ribbon crisps, and cutlets/vadas; pani puri vs sev/dahi puri, ragda chaat, and empty dry puri piles).",
            "",
            "4. CATEGORIES NEEDING ADDITIONAL IMAGES & CLASS IMBALANCE",
            "---------------------------------------------------------",
            "- Severe proposed-KEEP scarcity (< 15 proposed KEEP) — require additional clean images before final training:",
            "  * dal (4 proposed KEEP / 22 accepted)",
            "  * naan (6 proposed KEEP / 25 accepted)",
            "  * pakora (10 proposed KEEP / 28 accepted)",
            "  * kofta (12 proposed KEEP / 38 accepted)",
            "  * dabeli (13 proposed KEEP / 47 accepted)",
            "  * pani_puri (13 proposed KEEP / 31 accepted)",
            "  * biryani (14 proposed KEEP / 41 accepted)",
            "  * kathi_roll (14 proposed KEEP / 25 accepted)",
            "- Moderate clean yield (15-20 proposed KEEP — benefit from review recovery or light augmentation/sourcing):",
            "  * paneer_dish (16 KEEP / 44 accepted)",
            "  * pav_bhaji (19 KEEP / 33 accepted)",
            "  * jalebi (20 KEEP / 37 accepted)",
            "  * vada_pav (20 KEEP / 35 accepted)",
            "- Highest clean yield (>= 24 proposed KEEP):",
            "  * dosa (24 KEEP / 47), chole_bhature (26 KEEP / 53), dhokla (26 KEEP / 47).",
            f"- Class imbalance summary: proposed KEEP counts range from {min(keep_values)} (dal) to {max(keep_values)} "
            "(chole_bhature / dhokla) — a 6.5x spread across classes that will skew classifier training unless balanced via "
            "human recovery of flagged borderline items and targeted Stage 2 sourcing for sparse classes.",
            "",
            "5. CATEGORIES WITH AMBIGUOUS FOOD IDENTITIES REQUIRING CLOSE HUMAN REVIEW",
            "--------------------------------------------------------------------------",
            "- kofta: Indian curry koftas vs non-Indian meatballs/kebab koftas vs Nargisi egg kofta.",
            "- pakora: mixed snack spreads with samosas, ribbon pakoda crisps, and cutlet/vada cross-sections.",
            "- pani_puri: pani puri vs dahi puri / sev puri / ragda chaat and empty packaged puri shells.",
            "- biryani: biryani vs pulao / tawa vegetable fried rice / separate curry-beside-plain-rice.",
            "- jalebi: jalebi vs imarti spiral shape overlap.",
            "- kathi_roll: kathi roll vs shawarma / frankie lookalikes.",
            "- dosa / dhokla / naan: uttapam vs dosa, idli vs dhokla, paratha/chapati vs naan.",
            "",
            "6. NEXT ACTION REQUIRED (NO DECISIONS APPLIED YET)",
            "--------------------------------------------------",
            f"- Human reviewer completes `human_decision`, optional `human_notes`, and `confirmation_status` in:",
            f"  {OUT_MASTER_CSV}",
            "- Contact sheets for visual verification remain under:",
            f"  {SHEETS_DIR}",
            "- Do NOT apply decisions, delete images, merge splits, train models, or export ONNX until approved.",
            "",
        ]
    )

    OUT_SUMMARY_TXT.write_text("\n".join(summary_lines), encoding="utf-8")

    # Strict validation after writing
    written = read_csv_rows(OUT_MASTER_CSV)
    assert len(written) == 553, f"Expected 553 rows in master CSV, got {len(written)}"
    assert len({r["filename"] for r in written}) == 553, "Duplicate filenames in master CSV!"
    assert len({r["food_label"] for r in written}) == 15, "Not all 15 categories present!"
    assert all(r["human_decision"] == "pending" for r in written), "Non-pending human_decision!"
    assert all(r["confirmation_status"] == "pending" for r in written), "Non-pending confirmation_status!"
    assert list(written[0].keys()) == fieldnames, f"Column mismatch: {list(written[0].keys())}"

    for r in written:
        img_abs = DATASET_DIR / r["image_path"]
        assert img_abs.exists(), f"Missing image on disk: {img_abs}"

    for p, h_before in before_snapshot.items():
        if sha256_file(p) != h_before:
            raise RuntimeError(f"Immutable file modified during consolidation: {p}")

    accepted_files = [p for p in (DATASET_DIR / "reviewed" / "accepted").rglob("*") if p.is_file()]
    assert len(accepted_files) == 553, f"Expected 553 accepted images on disk, got {len(accepted_files)}"

    print(f"Wrote {OUT_MASTER_CSV} ({len(written)} rows)")
    print(f"Wrote {OUT_SUMMARY_TXT}")
    print(f"Overall proposed counts: {dict(overall_decisions)}")
    print("VALIDATION_OK: 553 unique records, all 15 categories, all human decisions pending, all protected files/hashes unchanged.")


if __name__ == "__main__":
    main()
