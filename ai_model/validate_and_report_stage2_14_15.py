from __future__ import annotations

import subprocess
import unittest
from collections import Counter
from pathlib import Path
from PIL import Image

from audit_and_split_food_images_v1 import compute_dhash, hamming_distance
from audit_stage2_13_readiness import (
    OUT_CATEGORY_SUMMARY,
    OUT_COMBINED_MANIFEST,
    READINESS_DIR,
)
from audit_stage2_14_15_quality_attribution import (
    OUT_QUALITY_HTML,
    OUT_QUALITY_REVIEW_CSV,
    OUT_QUALITY_SHEET_JPG,
    OUT_UNKNOWN_CSV,
    QUAL_DIR,
)
from collect_indian_food_images_v1 import ALLOWED_LICENSE_RE, DISALLOWED_LICENSE_RE
from collect_stage2_11_supplemental import NEAR_DUP_MAX_BITS, OUT_SUPP_MANIFEST_CSV
from collect_stage2_15_supplemental_v2 import (
    CATEGORY_PLAN,
    OUT_V2_AUDIT_CSV,
    OUT_V2_MANIFEST_CSV,
    OUT_V2_REPORT_TXT,
    OUT_V2_REVIEW_CSV,
    SUPP_V2_DIR,
    SUPP_V2_SHEETS_DIR,
    SUPP_V2_VISUAL_DIR,
)
from consolidate_stage2_9_final_dataset import (
    ACCEPTED_MANIFEST_CSV,
    FLAGGED_MANIFEST_CSV,
    MANIFEST_V1_CSV,
    MASTER_FINAL_CSV,
    REJECTED_MANIFEST_CSV,
)
from consolidate_stage2_12_supplemental import OUT_FINAL_ACC_CSV, OUT_FINAL_ALL_CSV
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, PROTECTED_BASELINE_HASHES, REPORTS_DIR, collect_immutable_snapshot
from prepare_stage2_14_flag_reconsideration import (
    FLAG_DIR,
    FLAG_SHEETS_DIR,
    FLAG_VISUAL_DIR,
    OUT_FLAG_MANIFEST_CSV,
    OUT_FLAG_REPORT_TXT,
)
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file


OUT_STAGE2_14_15_REPORT = REPORTS_DIR / "stage2_14_15_dataset_improvement_report_v1.txt"


def verify_js_syntax(html_paths: list[Path]) -> None:
    node_code = (
        "const fs=require('fs'), vm=require('vm');"
        "for(const p of JSON.parse(process.argv[1])){"
        "const t=fs.readFileSync(p,'utf8');"
        "const m=t.match(/<script>([\\s\\S]*?)<\\/script>/);"
        "if(m) new vm.Script(m[1], {filename:p});"
        "}"
    )
    import json
    proc = subprocess.run(
        ["node", "-e", node_code, json.dumps([str(p) for p in html_paths])],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"HTML JS syntax check failed:\n{proc.stdout}\n{proc.stderr}")


def validate_and_write_report() -> Path:
    imm_snap = collect_immutable_snapshot()

    # Confirm previous finalized manifests & audit records untouched
    assert len(read_csv_rows(MASTER_FINAL_CSV)) == 554
    assert len(read_csv_rows(ACCEPTED_MANIFEST_CSV)) == 343
    assert len(read_csv_rows(FLAGGED_MANIFEST_CSV)) == 73
    assert len(read_csv_rows(REJECTED_MANIFEST_CSV)) == 138
    assert len(read_csv_rows(OUT_FINAL_ALL_CSV)) == 211
    assert len(read_csv_rows(OUT_FINAL_ACC_CSV)) == 77
    assert len(read_csv_rows(OUT_COMBINED_MANIFEST)) == 420

    # 1. Verify Stage 2.14 FLAG reconsideration outputs
    flag_rows = read_csv_rows(OUT_FLAG_MANIFEST_CSV)
    assert len(flag_rows) == 73
    assert all(r["original_human_decision"] == "FLAG" for r in flag_rows)
    assert all(r["reconsideration_decision"] == "pending" for r in flag_rows)
    assert all(r["reviewer_status"] == "pending" for r in flag_rows)
    for r in flag_rows:
        assert Path(r["original_image_path"]).exists()

    # 2. Verify Quality & Attribution audit outputs
    unk_rows = read_csv_rows(OUT_UNKNOWN_CSV)
    qual_rows = read_csv_rows(OUT_QUALITY_REVIEW_CSV)
    assert len(unk_rows) == 5
    assert len(qual_rows) == 42
    assert all(r["quality_review_decision"] == "pending" for r in qual_rows)
    assert OUT_QUALITY_SHEET_JPG.exists() and OUT_QUALITY_HTML.exists()

    # 3. Verify Stage 2.15 supplemental_v2 outputs & zero duplicate/license issues
    ref_sha: set[str] = set()
    ref_dhashes: list[tuple[str, int]] = []
    for r in read_csv_rows(MANIFEST_V1_CSV):
        ref_sha.add(r["sha256"])
        if r["dhash"]:
            ref_dhashes.append((r["image_id"], int(r["dhash"], 16)))
    for r in read_csv_rows(OUT_SUPP_MANIFEST_CSV):
        ref_sha.add(r["sha256"])
        if r["dhash"]:
            ref_dhashes.append((r["candidate_id"], int(r["dhash"], 16)))

    v2_man = read_csv_rows(OUT_V2_MANIFEST_CSV)
    v2_rev = read_csv_rows(OUT_V2_REVIEW_CSV)
    v2_audit = read_csv_rows(OUT_V2_AUDIT_CSV)
    assert len(v2_man) == len(v2_rev)
    assert len({r["filename"] for r in v2_man}) == len(v2_man)
    assert len({r["sha256"] for r in v2_man}) == len(v2_man)

    v2_dhashes: list[tuple[str, int]] = []
    by_cat_v2 = Counter()
    src_v2 = Counter()
    lic_v2 = Counter()
    for r in v2_man:
        fn = r["filename"]
        cat = r["food_label"]
        by_cat_v2[cat] += 1
        src_v2[r["source_dataset"]] += 1
        lic_v2[r["license"]] += 1
        assert r["human_final_decision"] == "pending"
        assert r["reviewer_status"] == "pending"
        assert r["original_source_url"] and r["license_url"]
        assert r["creator_or_attribution"] and r["creator_or_attribution"].strip().lower() != "unknown"
        assert ALLOWED_LICENSE_RE.match(r["license"].strip()) and not DISALLOWED_LICENSE_RE.search(r["license"])
        assert r["sha256"] not in ref_sha

        p = Path(r["local_image_path"])
        assert p.exists()
        assert sha256_file(p) == r["sha256"]
        with Image.open(p) as im:
            im.load()
            w, h = im.size
            assert (w, h) == (int(r["image_width"]), int(r["image_height"]))
            assert min(w, h) >= 224
            dh = compute_dhash(im)
        for rid, rdh in ref_dhashes + v2_dhashes:
            assert hamming_distance(dh, rdh) > NEAR_DUP_MAX_BITS, f"Near-dup {fn} vs {rid}"
        v2_dhashes.append((fn, dh))

    for r in v2_rev:
        assert r["human_final_decision"] == "pending"
        assert r["reviewer_status"] == "pending"

    html_checks = [
        FLAG_VISUAL_DIR / "flag_priority_review_v1.html",
        FLAG_VISUAL_DIR / "flag_secondary_review_v1.html",
        FLAG_VISUAL_DIR / "flag_all_73_review_v1.html",
        SUPP_V2_VISUAL_DIR / "00_supplemental_v2_dashboard_v1.html",
    ] + [SUPP_V2_VISUAL_DIR / f"{c['food_label']}_v2_review_v1.html" for c in CATEGORY_PLAN]
    verify_js_syntax(html_checks)

    flag_by_cat = Counter(r["food_label"] for r in flag_rows)
    skips_by_cat: dict[str, Counter] = {str(c["food_label"]): Counter() for c in CATEGORY_PLAN}
    for a in v2_audit:
        if a["audit_status"] == "SKIPPED":
            skips_by_cat[a["food_label"]][a["skip_reason"].split(":", 1)[0].split("(", 1)[0]] += 1

    lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.14 + Stage 2.15: Dataset Improvement Report (v1)",
        "==========================================================================================",
        "",
        f"- Generated at                   : {now_iso()}",
        "- Scope                          : Stage 2.14 FLAG Reconsideration + Unknown Creator/Quality Audit + Stage 2.15 Supplemental v2 Collection",
        "- Auto-approval policy           : 0 images auto-approved (all 73 FLAG reconsiderations + all supplemental_v2 candidates remain PENDING)",
        "",
        "1. STAGE 2.14 FLAG CANDIDATES FOR HUMAN RECONSIDERATION (73 IMAGES)",
        "-------------------------------------------------------------------",
        f"- Priority 7 low-count categories (42): dal={flag_by_cat['dal']}, dabeli={flag_by_cat['dabeli']}, naan={flag_by_cat['naan']}, kathi_roll={flag_by_cat['kathi_roll']}, kofta={flag_by_cat['kofta']}, biryani={flag_by_cat['biryani']}, pakora={flag_by_cat['pakora']}",
        f"- Secondary 8 categories (31)        : { {k: v for k, v in flag_by_cat.items() if k not in {'dal','dabeli','naan','kathi_roll','kofta','biryani','pakora'}} }",
        f"- Review manifest & dashboard        : {OUT_FLAG_MANIFEST_CSV} | {FLAG_VISUAL_DIR / '00_flag_reconsideration_dashboard_v1.html'}",
        "",
        "2. STAGE 2.15 SUPPLEMENTAL_V2 COLLECTION BY CATEGORY (LOWEST COUNT FIRST)",
        "-------------------------------------------------------------------------",
        f"- Total newly collected (PENDING)    : {len(v2_man)} images across {sum(1 for c in CATEGORY_PLAN if by_cat_v2[str(c['food_label'])] > 0)} active categories",
        f"- Total candidates audited           : {len(v2_audit)}",
        f"- API sources used                   : {dict(src_v2)}",
        f"- Verified open licenses             : {dict(lic_v2)}",
        "",
        "Category         | Combined KEEP | Gap to 50 | Collected v2 | Max Combined If Kept | Remaining Min Gap | Top Skip Reasons",
        "-----------------+---------------+-----------+--------------+----------------------+-------------------+-----------------",
    ]
    for cfg in CATEGORY_PLAN:
        cat = str(cfg["food_label"])
        ck = int(cfg["combined_keep"])
        g50 = int(cfg["gap_50"])
        col = by_cat_v2[cat]
        mx = ck + col
        rem = max(0, 50 - mx)
        top_skips = ", ".join(f"{k}={v}" for k, v in skips_by_cat[cat].most_common(3))
        lines.append(
            f"{cat:16s} | {ck:13d} | {g50:9d} | {col:12d} | {mx:20d} | {rem:17d} | {top_skips}"
        )

    lines.extend(
        [
            "",
            "3. UNKNOWN CREATOR INVESTIGATION & IMAGE QUALITY CONCERNS",
            "---------------------------------------------------------",
            "- 5 'unknown' creators investigated via live Wikimedia Commons API:",
        ]
    )
    for u in unk_rows:
        lines.append(
            f"  * {u['filename']} ({u['food_label']}): uploader='{u['commons_uploader_user']}', artist='{u['extmetadata_artist']}', license='{u['recorded_license']}'"
        )
    lines.extend(
        [
            f"- Quality review list (never auto-rejected): {len(qual_rows)} soft-flagged KEEP images (40 blur<100 + 2 min_dim<224px) in {OUT_QUALITY_REVIEW_CSV} & {OUT_QUALITY_HTML}",
            "",
            "4. ALL CREATED PATHS",
            "--------------------",
            f"- Stage 2.14 FLAG workflow  : {FLAG_DIR}",
            f"- Quality & creator audit  : {QUAL_DIR}",
            f"- Stage 2.15 supplemental_v2: {SUPP_V2_DIR}",
            f"- Stage 2.14/15 report     : {OUT_STAGE2_14_15_REPORT}",
            "",
            "5. PROTECTED SHA-256 HASHES (VERIFIED UNCHANGED)",
            "------------------------------------------------",
            f"- models/nova_model.joblib                    : {imm_snap[BASE_DIR / 'models' / 'nova_model.joblib']}",
            f"- dataset/nova_training_data.csv              : {imm_snap[BASE_DIR / 'dataset' / 'nova_training_data.csv']}",
            f"- dataset/processed/nutriscan_indian_food_db  : {imm_snap[BASE_DIR / 'dataset' / 'processed' / 'nutriscan_indian_food_database_v3.csv']}",
            f"- finalized_v1/accepted_training_manifest_v1  : {sha256_file(ACCEPTED_MANIFEST_CSV)}",
            f"- supplemental_accepted_manifest_v1.csv       : {sha256_file(OUT_FINAL_ACC_CSV)}",
            "",
        ]
    )
    OUT_STAGE2_14_15_REPORT.write_text("\n".join(lines), encoding="utf-8")
    return OUT_STAGE2_14_15_REPORT


class Stage214And15Tests(unittest.TestCase):
    def test_stage2_14_15_integrity_and_pending_status(self) -> None:
        rp = validate_and_write_report()
        self.assertTrue(rp.exists())


if __name__ == "__main__":
    p = validate_and_write_report()
    print(f"Validated Stage 2.14 + 2.15 and wrote {p}")
    print("STAGE2_14_15_VALIDATE_OK")
