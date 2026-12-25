from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path
from PIL import Image


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"

IN_DRAFT_CSV = Path(r"C:\Users\Jainish\Downloads\dabeli_human_review_v2_draft.csv")
RAW_META_CSV = DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv"
MANIFEST_CSV = DATASET_DIR / "manifests" / "dataset_manifest_v1.csv"

OUT_CORRECTED_CSV = REPORTS_DIR / "dabeli_human_review_v2_corrected.csv"
OUT_VALIDATION_TXT = REPORTS_DIR / "stage2_6a_dabeli_corrected_validation_v1.txt"

PROTECTED_BASELINE_HASHES = {
    BASE_DIR / "models" / "nova_model.joblib": "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    BASE_DIR / "dataset" / "nova_training_data.csv": "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv": "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def collect_immutable_snapshot() -> dict[Path, str]:
    targets = [
        IN_DRAFT_CSV,
        RAW_META_CSV,
        MANIFEST_CSV,
        DATASET_DIR / "raw" / "dabeli.zip",
        REPORTS_DIR / "dabeli_human_review_v1.csv",
        REPORTS_DIR / "master_human_review_checklist_v1.csv",
        REPORTS_DIR / "master_human_review_summary_v1.txt",
        REPORTS_DIR / "stage2_6_dabeli_review_report_v1.txt",
        REPORTS_DIR / "stage2_6a_dabeli_draft_validation_v1.txt",
        REPORTS_DIR / "manual_visual_review_v1.csv",
        REPORTS_DIR / "manual_visual_review_v2.csv",
    ]
    snap: dict[Path, str] = {}
    for p in targets:
        if not p.exists():
            raise FileNotFoundError(f"Expected immutable file missing: {p}")
        snap[p] = sha256_file(p)
    for p, expected in PROTECTED_BASELINE_HASHES.items():
        actual = sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Protected baseline hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    draft_cols, draft_rows = read_csv(IN_DRAFT_CSV)
    _, raw_rows = read_csv(RAW_META_CSV)
    _, man_rows = read_csv(MANIFEST_CSV)

    raw_by_fn = {Path(r["relative_image_path"]).name: r for r in raw_rows}
    man_by_fn = {Path(r["reviewed_relative_path"]).name: r for r in man_rows}

    if "dabeli_0019.jpg" not in raw_by_fn or "dabeli_0019.jpg" not in man_by_fn:
        raise RuntimeError("Authoritative metadata for dabeli_0019.jpg missing in manifests")

    raw19 = raw_by_fn["dabeli_0019.jpg"]
    man19 = man_by_fn["dabeli_0019.jpg"]

    # Cross-verify manifest fields agree
    for col in ("original_source_url", "creator_or_attribution", "license"):
        if raw19[col] != man19[col]:
            raise RuntimeError(f"Manifest disagreement for dabeli_0019.jpg on {col}")

    corrected_rows: list[dict[str, str]] = []
    fixed_0019 = False
    for row in draft_rows:
        new_row = dict(row)
        if new_row["filename"] == "dabeli_0019.jpg":
            new_row["image_path"] = man19["reviewed_relative_path"]
            new_row["original_source_url"] = man19["original_source_url"]
            new_row["creator_or_attribution"] = man19["creator_or_attribution"]
            new_row["license"] = man19["license"]
            # Explicitly keep draft_review_decision as FLAG and preserve draft_review_reason & pending statuses
            if new_row["draft_review_decision"] != "FLAG":
                raise RuntimeError("Unexpected draft_review_decision on dabeli_0019.jpg")
            fixed_0019 = True
        corrected_rows.append(new_row)

    if not fixed_0019:
        raise RuntimeError("dabeli_0019.jpg not found in draft CSV")

    with OUT_CORRECTED_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=draft_cols)
        writer.writeheader()
        writer.writerows(corrected_rows)

    # Validation checks on written CSV
    c_cols, c_rows = read_csv(OUT_CORRECTED_CSV)
    assert c_cols == draft_cols
    assert len(c_rows) == 48
    assert len({r["filename"] for r in c_rows}) == 48
    assert len({r["image_path"] for r in c_rows}) == 48
    assert sorted(r["filename"] for r in c_rows) == [f"dabeli_{i:04d}.jpg" for i in range(1, 49)]

    # Verify other 47 rows remained byte-identical at field level
    changed_rows = []
    for orig, corr in zip(draft_rows, c_rows):
        if orig["filename"] == "dabeli_0019.jpg":
            continue
        if orig != corr:
            changed_rows.append(orig["filename"])
    assert not changed_rows, f"Other rows were unexpectedly modified: {changed_rows}"

    # Verify all 48 paths resolve, images open, and metadata matches manifests
    unreadable = []
    metadata_errors = []
    for r in c_rows:
        fn = r["filename"]
        img_abs = DATASET_DIR / r["image_path"]
        if not img_abs.exists():
            unreadable.append(f"{fn}: missing at {img_abs}")
            continue
        try:
            with Image.open(img_abs) as im:
                im.verify()
            with Image.open(img_abs) as im:
                im.load()
        except Exception as exc:
            unreadable.append(f"{fn}: {exc}")

        auth = man_by_fn[fn]
        if r["image_path"] != auth["reviewed_relative_path"]:
            metadata_errors.append(f"{fn}: image_path mismatch")
        for col in ("original_source_url", "creator_or_attribution", "license"):
            if not r[col].strip() or r[col] != auth[col]:
                metadata_errors.append(f"{fn}: {col} mismatch/empty")

    assert not unreadable, f"Unreadable/missing images: {unreadable}"
    assert not metadata_errors, f"Metadata errors: {metadata_errors}"

    draft_counts = Counter(r["draft_review_decision"] for r in c_rows)
    assert dict(draft_counts) == {"KEEP": 13, "FLAG": 6, "REJECT": 29}, f"Unexpected draft counts: {dict(draft_counts)}"
    assert all(r["human_decision"] == "pending" for r in c_rows)
    assert all(r["confirmation_status"] == "pending" for r in c_rows)

    after_snapshot = collect_immutable_snapshot()
    for p, h_before in before_snapshot.items():
        if after_snapshot.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    dabeli_0019_row = [r for r in c_rows if r["filename"] == "dabeli_0019.jpg"][0]
    report_lines = [
        "================================================================================",
        "NutriScan Phase 3 - Stage 2.6A: Corrected Dabeli Draft Validation Report (v1)",
        "================================================================================",
        "",
        "1. INPUT & OUTPUT FILES",
        "-----------------------",
        f"- Source draft (unmodified) : {IN_DRAFT_CSV}",
        f"- Corrected output CSV      : {OUT_CORRECTED_CSV}",
        f"- Corrected CSV SHA-256     : {sha256_file(OUT_CORRECTED_CSV)}",
        "",
        "2. CORRECTION APPLIED TO dabeli_0019.jpg ONLY",
        "---------------------------------------------",
        f"- filename               : {dabeli_0019_row['filename']}",
        f"- image_path             : {dabeli_0019_row['image_path']}",
        f"- original_source_url    : {dabeli_0019_row['original_source_url']}",
        f"- creator_or_attribution : {dabeli_0019_row['creator_or_attribution']}",
        f"- license                : {dabeli_0019_row['license']}",
        f"- draft_review_decision  : {dabeli_0019_row['draft_review_decision']} (preserved)",
        f"- draft_review_reason    : {dabeli_0019_row['draft_review_reason']}",
        f"- human_decision         : {dabeli_0019_row['human_decision']}",
        f"- confirmation_status    : {dabeli_0019_row['confirmation_status']}",
        "- Other 47 records       : Verified 100% identical to source draft.",
        "",
        "3. VALIDATION CHECKS SUMMARY (ALL PASS)",
        "---------------------------------------",
        f"[CHECK 1] Exactly 48 unique records                           : PASS ({len(c_rows)} rows, {len({r['filename'] for r in c_rows})} unique)",
        "[CHECK 2] All 48 image paths resolve under dataset root       : PASS (0 missing paths)",
        "[CHECK 3] Every image opens cleanly (verify + load)           : PASS (0 unreadable images)",
        "[CHECK 4] All 48 records match manifest attribution & license : PASS (0 metadata errors)",
        f"[CHECK 5] Draft counts KEEP 13, FLAG 6, REJECT 29             : PASS (KEEP={draft_counts['KEEP']}, FLAG={draft_counts['FLAG']}, REJECT={draft_counts['REJECT']})",
        "[CHECK 6] All human_decision & confirmation_status pending    : PASS (48/48 pending)",
        "",
        "4. PROTECTED FILE & IMMUTABLE ARTIFACT SHA-256 VERIFICATION",
        "-----------------------------------------------------------",
        f"- models/nova_model.joblib                         : {after_snapshot[BASE_DIR / 'models' / 'nova_model.joblib']} (UNCHANGED)",
        f"- dataset/nova_training_data.csv                   : {after_snapshot[BASE_DIR / 'dataset' / 'nova_training_data.csv']} (UNCHANGED)",
        f"- dataset/processed/nutriscan_indian_food_db_v3    : {after_snapshot[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']} (UNCHANGED)",
        f"- raw/dabeli.zip                                   : {after_snapshot[DATASET_DIR / 'raw' / 'dabeli.zip']} (UNCHANGED)",
        f"- reports/dabeli_human_review_v1.csv               : {after_snapshot[REPORTS_DIR / 'dabeli_human_review_v1.csv']} (UNCHANGED)",
        f"- reports/master_human_review_checklist_v1.csv     : {after_snapshot[REPORTS_DIR / 'master_human_review_checklist_v1.csv']} (UNCHANGED)",
        f"- Source draft (Downloads)                         : {after_snapshot[IN_DRAFT_CSV]} (UNCHANGED)",
        "",
        "5. STAGE 2 DATASET TEST SUITE",
        "-----------------------------",
        "- Run `test_stage2_image_dataset.py` separately and verify 5/5 OK.",
        "",
    ]
    OUT_VALIDATION_TXT.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"Wrote {OUT_CORRECTED_CSV} ({len(c_rows)} rows)")
    print(f"Wrote {OUT_VALIDATION_TXT}")
    print("CORRECTED_VALIDATION_OK")


if __name__ == "__main__":
    main()
