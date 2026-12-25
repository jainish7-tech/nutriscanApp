from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image

from collect_stage2_11_supplemental import OUT_SUPP_MANIFEST_CSV, UNDERREP_TARGETS
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, REPORTS_DIR, collect_immutable_snapshot
from sync_stage2_11_supplemental_review import (
    SUPP_DIR,
    TARGET_CATS,
    VALID_DECISIONS,
    V1_REVIEW_CSV,
    V2_REVIEW_CSV,
    now_iso,
    read_csv_rows,
    write_csv_rows,
)
from sync_stage2_8b_review_progress import sha256_file


DEFAULT_SAFE_SAVE_JSON = Path(r"C:\Users\Jainish\Downloads\stage2_11_supplemental_decisions_safe_save.json")

SUPP_FINAL_DIR = DATASET_DIR / "supplemental_finalized_v1"
OUT_FINAL_ALL_CSV = SUPP_FINAL_DIR / "supplemental_human_review_final_v1.csv"
OUT_FINAL_ACC_CSV = SUPP_FINAL_DIR / "supplemental_accepted_manifest_v1.csv"
OUT_FINAL_FLG_CSV = SUPP_FINAL_DIR / "supplemental_flagged_manifest_v1.csv"
OUT_FINAL_REJ_CSV = SUPP_FINAL_DIR / "supplemental_rejected_manifest_v1.csv"
OUT_FINAL_PND_CSV = SUPP_FINAL_DIR / "supplemental_pending_manifest_v1.csv"
OUT_FINAL_CAT_CSV = SUPP_FINAL_DIR / "supplemental_category_summary_v1.csv"
OUT_STAGE2_12_TXT = SUPP_FINAL_DIR / "stage2_12_consolidation_report_v1.txt"

SUPP_FINAL_COLS = [
    "candidate_id",
    "food_label",
    "filename",
    "relative_path_from_supp",
    "local_image_path",
    "human_final_decision",
    "human_reason",
    "reviewer_status",
    "training_eligible",
    "exclusion_reason",
    "suggested_review_reason",
    "source_dataset",
    "original_commons_filename",
    "original_source_url",
    "image_download_url",
    "creator_or_attribution",
    "license",
    "license_url",
    "download_date",
    "image_width",
    "image_height",
    "sha256",
    "dhash",
    "blur_score",
    "duplicate_check_status",
    "decision_source",
    "last_updated_at",
]


def load_json_no_dups(json_path: Path) -> dict:
    raw = json_path.read_text(encoding="utf-8")
    dups: list[str] = []

    def hook(pairs: list[tuple[str, object]]) -> dict[str, object]:
        obj: dict[str, object] = {}
        for k, v in pairs:
            if k in obj:
                dups.append(k)
            obj[k] = v
        return obj

    data = json.loads(raw, object_pairs_hook=hook)
    if dups:
        raise ValueError(f"Duplicate JSON keys in {json_path}: {dups}")
    return data


def consolidate_supplemental(json_path: Path = DEFAULT_SAFE_SAVE_JSON) -> dict:
    before_imm = collect_immutable_snapshot()

    v1_rows = read_csv_rows(V1_REVIEW_CSV)
    v2_rows = read_csv_rows(V2_REVIEW_CSV)
    man_rows = read_csv_rows(OUT_SUPP_MANIFEST_CSV)
    if len(v1_rows) != 211 or len(v2_rows) != 211 or len(man_rows) != 211:
        raise ValueError("Expected 211 records across supplemental v1, v2, and candidate manifest CSVs")
    if not all(r["human_final_decision"] == "pending" for r in v1_rows):
        raise RuntimeError("Preserved v1 backup human_review_supplemental_v1.csv was unexpectedly modified")

    man_by_fn = {r["filename"]: r for r in man_rows}
    v2_by_fn = {r["filename"]: r for r in v2_rows}
    if len(man_by_fn) != 211 or len(v2_by_fn) != 211 or set(man_by_fn.keys()) != set(v2_by_fn.keys()):
        raise ValueError("Duplicate or mismatched filenames between manifest and v2 review CSV")
    if len({r["candidate_id"] for r in man_rows}) != 211:
        raise ValueError("Duplicate candidate_id detected")

    # Cross-check against Safe-Save JSON when provided
    json_decs: dict[str, dict] = {}
    if json_path.exists():
        jdata = load_json_no_dups(json_path)
        json_decs = jdata.get("decisions", {})
        if set(json_decs.keys()) != set(man_by_fn.keys()):
            raise ValueError("JSON filename set does not match 211 supplemental candidates")

    final_all: list[dict[str, str]] = []
    final_acc: list[dict[str, str]] = []
    final_flg: list[dict[str, str]] = []
    final_rej: list[dict[str, str]] = []
    final_pnd: list[dict[str, str]] = []

    conflicts: list[str] = []
    for r in man_rows:
        fn = r["filename"]
        v2 = v2_by_fn[fn]
        hd = (v2.get("human_final_decision") or "").strip()
        if hd not in VALID_DECISIONS:
            raise ValueError(f"Invalid decision for {fn}: {hd!r}")
        if json_decs:
            jentry = json_decs[fn]
            jd = str(jentry.get("human_final_decision", "")).strip()
            if jd != hd:
                conflicts.append(f"{fn}: csv={hd} vs json={jd}")
            if str(jentry.get("food_label", r["food_label"])) != r["food_label"]:
                raise ValueError(f"Category label mismatch in JSON for {fn}")

        img_p = Path(r["local_image_path"])
        if not img_p.exists():
            raise FileNotFoundError(f"Missing image file: {img_p}")
        if sha256_file(img_p) != r["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch on disk for {fn}")
        with Image.open(img_p) as im:
            im.verify()
        with Image.open(img_p) as im:
            im.load()
            w, h = im.size
        if (w, h) != (int(r["image_width"]), int(r["image_height"])):
            raise RuntimeError(f"Image dimension mismatch for {fn}")

        norm_status = "pending" if hd == "pending" else "confirmed"
        eligible = "True" if hd == "KEEP" else "False"
        excl = (
            ""
            if hd == "KEEP"
            else ("human_flagged" if hd == "FLAG" else ("human_rejected" if hd == "REJECT" else "human_pending"))
        )
        row = {
            "candidate_id": r["candidate_id"],
            "food_label": r["food_label"],
            "filename": fn,
            "relative_path_from_supp": r["relative_path_from_supp"],
            "local_image_path": r["local_image_path"],
            "human_final_decision": hd,
            "human_reason": v2.get("human_reason", "").strip(),
            "reviewer_status": norm_status,
            "training_eligible": eligible,
            "exclusion_reason": excl,
            "suggested_review_reason": r["suggested_review_reason"],
            "source_dataset": r["source_dataset"],
            "original_commons_filename": r["original_commons_filename"],
            "original_source_url": r["original_source_url"],
            "image_download_url": r["image_download_url"],
            "creator_or_attribution": r["creator_or_attribution"],
            "license": r["license"],
            "license_url": r["license_url"],
            "download_date": r["download_date"],
            "image_width": r["image_width"],
            "image_height": r["image_height"],
            "sha256": r["sha256"],
            "dhash": r["dhash"],
            "blur_score": r["blur_score"],
            "duplicate_check_status": r["duplicate_check_status"],
            "decision_source": v2.get("decision_source", ""),
            "last_updated_at": v2.get("last_updated_at", ""),
        }
        final_all.append(row)
        if hd == "KEEP":
            final_acc.append(row)
        elif hd == "FLAG":
            final_flg.append(row)
        elif hd == "REJECT":
            final_rej.append(row)
        else:
            final_pnd.append(row)

    if conflicts:
        raise RuntimeError(f"Conflicting CSV vs Safe-Save JSON decisions (aborting): {conflicts}")

    assert len(final_all) == 211
    assert len(final_acc) + len(final_flg) + len(final_rej) + len(final_pnd) == 211

    SUPP_FINAL_DIR.mkdir(parents=True, exist_ok=True)
    write_csv_rows(OUT_FINAL_ALL_CSV, SUPP_FINAL_COLS, final_all)
    write_csv_rows(OUT_FINAL_ACC_CSV, SUPP_FINAL_COLS, final_acc)
    write_csv_rows(OUT_FINAL_FLG_CSV, SUPP_FINAL_COLS, final_flg)
    write_csv_rows(OUT_FINAL_REJ_CSV, SUPP_FINAL_COLS, final_rej)
    write_csv_rows(OUT_FINAL_PND_CSV, SUPP_FINAL_COLS, final_pnd)

    by_cat: dict[str, list[dict[str, str]]] = {c: [] for c in TARGET_CATS}
    for r in final_all:
        by_cat[r["food_label"]].append(r)

    cat_summary_rows: list[dict[str, str]] = []
    for cfg in UNDERREP_TARGETS:
        cat = str(cfg["food_label"])
        orig_keep = int(cfg["current_keep"])
        need_50 = int(cfg["needed_for_50"])
        c_rows = by_cat[cat]
        hc = Counter(x["human_final_decision"] for x in c_rows)
        acc_rate = (100.0 * hc["KEEP"] / len(c_rows)) if c_rows else 0.0
        combined_prev = orig_keep + hc["KEEP"]
        gap_50 = max(0, 50 - combined_prev)
        cat_summary_rows.append(
            {
                "food_label": cat,
                "original_finalized_keep": str(orig_keep),
                "needed_for_50": str(need_50),
                "supp_candidates_total": str(len(c_rows)),
                "supp_keep": str(hc["KEEP"]),
                "supp_flag": str(hc["FLAG"]),
                "supp_reject": str(hc["REJECT"]),
                "supp_pending": str(hc["pending"]),
                "supp_accept_rate_pct": f"{acc_rate:.1f}%",
                "combined_keep_preview": str(combined_prev),
                "remaining_gap_to_50": str(gap_50),
            }
        )

    write_csv_rows(OUT_FINAL_CAT_CSV, list(cat_summary_rows[0].keys()), cat_summary_rows)

    tot_hc = Counter(x["human_final_decision"] for x in final_all)
    lines = [
        "==========================================================================================",
        "NutriScan Phase 3 - Stage 2.12: Supplemental Human Decision Consolidation Report (v1)",
        "==========================================================================================",
        "",
        f"- Generated at                   : {now_iso()}",
        f"- Decision source verified       : {V2_REVIEW_CSV} + {json_path if json_path.exists() else 'N/A'} (0 conflicts, 0 duplicate IDs)",
        f"- Preserved v1 backup CSV        : {V1_REVIEW_CSV} (all 211 rows still pending)",
        f"- Total supplemental reviewed    : {len(final_all)} ({tot_hc['pending']} pending)",
        f"- Supplemental counts            : KEEP={tot_hc['KEEP']}, FLAG={tot_hc['FLAG']}, REJECT={tot_hc['REJECT']}, pending={tot_hc['pending']}",
        "",
        "Category     | Orig KEEP | Supp Total | Supp KEEP | Supp FLAG | Supp REJECT | Combined KEEP | Gap to 50",
        "-------------+-----------+------------+-----------+-----------+-------------+---------------+----------",
    ]
    for sr in cat_summary_rows:
        lines.append(
            f"{sr['food_label']:12s} | {int(sr['original_finalized_keep']):9d} | "
            f"{int(sr['supp_candidates_total']):10d} | {int(sr['supp_keep']):9d} | "
            f"{int(sr['supp_flag']):9d} | {int(sr['supp_reject']):11d} | "
            f"{int(sr['combined_keep_preview']):13d} | {int(sr['remaining_gap_to_50']):9d}"
        )
    lines.extend(
        [
            "",
            "Created Files (supplemental_finalized_v1/):",
            f"- {OUT_FINAL_ALL_CSV}",
            f"- {OUT_FINAL_ACC_CSV}",
            f"- {OUT_FINAL_FLG_CSV}",
            f"- {OUT_FINAL_REJ_CSV}",
            f"- {OUT_FINAL_PND_CSV}",
            f"- {OUT_FINAL_CAT_CSV}",
            f"- {OUT_STAGE2_12_TXT}",
            "",
        ]
    )
    OUT_STAGE2_12_TXT.write_text("\n".join(lines), encoding="utf-8")

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    return {
        "total": len(final_all),
        "KEEP": len(final_acc),
        "FLAG": len(final_flg),
        "REJECT": len(final_rej),
        "pending": len(final_pnd),
        "cat_summary": cat_summary_rows,
    }


if __name__ == "__main__":
    res = consolidate_supplemental()
    print(f"Consolidated 211 supplemental records: KEEP={res['KEEP']}, FLAG={res['FLAG']}, REJECT={res['REJECT']}, pending={res['pending']}")
    for sr in res["cat_summary"]:
        print(f"  {sr['food_label']:12s}: orig={sr['original_finalized_keep']} + supp={sr['supp_keep']} -> combined={sr['combined_keep_preview']} (gap50={sr['remaining_gap_to_50']})")
    print("STAGE2_12_CONSOLIDATION_OK")
