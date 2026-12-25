"""
NutriScan Phase 3 (Stage 2) – Image Quality Audit, Deduplication, Label Mapping & Splitting (v1)

Operates strictly inside `dataset/image_recognition_v1/` and reads
`dataset/processed/nutriscan_indian_food_database_v3.csv` read-only.
Never resizes, augments, or modifies original images in `raw/`.
Never deletes questionable images; moves/copies them to `reviewed/review_flagged/` with reasons.
"""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


BASE_DIR = Path(__file__).resolve().parent
V1_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
RAW_DIR = V1_DIR / "raw"
REVIEWED_ACCEPTED_DIR = V1_DIR / "reviewed" / "accepted"
REVIEWED_FLAGGED_DIR = V1_DIR / "reviewed" / "review_flagged"
MANIFESTS_DIR = V1_DIR / "manifests"
REPORTS_DIR = V1_DIR / "reports"
LABELS_DIR = V1_DIR / "labels"

PHASE2_DB_PATH = BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv"

MIN_DIM = 120
MIN_AREA = 15_000
BLUR_VAR_THRESHOLD = 18.0
NEAR_DUP_HAMMING_THRESHOLD = 6

NON_FOOD_OR_TEXT_RE = re.compile(
    r"\b(?:logo|icon|diagram|map|flag|signboard|poster|menu|shop|stall|storefront|"
    r"restaurant\s+exterior|watermark|shutterstock|alamy|getty|istock|collage|"
    r"infographic|chart|packaging|packet|wrapper)\b",
    re.IGNORECASE,
)
MULTI_DISH_RE = re.compile(
    r"\b(?:thali|platter|combo\s+meal|buffet|feast|assorted\s+dishes)\b",
    re.IGNORECASE,
)

# Expected keywords per category to catch search-fallback off-topic images
CATEGORY_RELEVANCE_TERMS = {
    "biryani": ["biryani", "biriyani", "biriani"],
    "chole_bhature": ["chole", "bhature", "bhatura", "chana", "chhole"],
    "dabeli": ["dabeli", "kutchi"],
    "dal": ["dal", "daal", "dhal", "lentil", "makhani", "tadka", "toor", "moong", "masoor", "urad"],
    "dhokla": ["dhokla", "khaman"],
    "dosa": ["dosa", "dosai", "dose"],
    "jalebi": ["jalebi", "jilabi", "imarti"],
    "kathi_roll": ["kathi", "kati", "roll"],
    "kofta": ["kofta", "malai kofta"],
    "naan": ["naan", "nan"],
    "pakora": ["pakora", "pakoda", "pakori", "bhajji", "bhajiya"],
    "paneer_dish": ["paneer", "panir", "palak", "shahi", "matar", "tikka"],
    "pani_puri": ["pani puri", "panipuri", "golgappa", "puchka", "phuchka", "gupchup"],
    "pav_bhaji": ["pav bhaji", "pao bhaji", "pavbhaji"],
    "vada_pav": ["vada pav", "wada pav", "vadapav"],
}

LABEL_METADATA = [
    ("biryani", "Biryani", "biriyani;dum biryani;hyderabadi biryani;veg biryani;mutton biryani", ["biryani", "biriyani"]),
    ("chole_bhature", "Chole Bhature", "chana bhatura;chhole bhature;bhatura", ["chole", "bhature", "bhatura", "chhole"]),
    ("dabeli", "Dabeli", "kutchi dabeli;kachchhi dabeli", ["dabeli"]),
    ("dal", "Dal", "daal;dhal;dal tadka;dal fry;dal makhani;lentil curry", ["dal", "daal", "dhal"]),
    ("dhokla", "Dhokla", "khaman;khaman dhokla;besan dhokla;rava dhokla", ["dhokla", "khaman"]),
    ("dosa", "Dosa", "masala dosa;plain dosa;rava dosa;dosai", ["dosa", "dosai"]),
    ("jalebi", "Jalebi", "jilabi;crispy jalebi", ["jalebi"]),
    ("kathi_roll", "Kathi Roll", "kati roll;paneer kathi roll;kaathi roll", ["kathi roll", "kaathi roll"]),
    ("kofta", "Kofta", "malai kofta;palak kofta;paneer kofta;kofta curry", ["kofta"]),
    ("naan", "Naan", "butter naan;garlic naan;tandoori naan", ["naan"]),
    ("pakora", "Pakora", "pakoda;bhajiya;onion pakora;aloo pakora;vegetable pakora", ["pakora", "pakoda", "pakodies"]),
    ("paneer_dish", "Paneer Dish", "palak paneer;shahi paneer;matar paneer;paneer curry;paneer butter masala", ["paneer"]),
    ("pani_puri", "Pani Puri", "panipuri;golgappa;puchka;phuchka", ["pani puri", "panipuri", "golgappa", "puchka"]),
    ("pav_bhaji", "Pav Bhaji", "pao bhaji;pavbhaji", ["pav bhaji", "pao bhaji"]),
    ("vada_pav", "Vada Pav", "wada pav;vadapav", ["vada pav", "wada pav"]),
]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_dhash(img: Image.Image) -> int:
    # 9x8 grayscale for 64-bit difference hash (in-memory only; never modifies disk file)
    gray = ImageOps.exif_transpose(img).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = 0
    for bit in diff.flatten():
        bits = (bits << 1) | int(bit)
    return bits


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def compute_blur_score(img: Image.Image) -> float:
    # Normalized edge-variance sharpness metric on <= 512px grayscale
    work = ImageOps.exif_transpose(img).convert("L")
    w, h = work.size
    if max(w, h) > 512:
        scale = 512.0 / max(w, h)
        work = work.resize((max(16, int(w * scale)), max(16, int(h * scale))), Image.Resampling.BILINEAR)
    arr = np.asarray(work, dtype=np.float32)
    if arr.shape[0] < 4 or arr.shape[1] < 4:
        return 0.0
    lap = (
        -4.0 * arr[1:-1, 1:-1]
        + arr[:-2, 1:-1]
        + arr[2:, 1:-1]
        + arr[1:-1, :-2]
        + arr[1:-1, 2:]
    )
    return float(np.var(lap))


def build_phase2_label_map() -> list[dict]:
    with PHASE2_DB_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    indb_rows = [r for r in rows if r["dataset_source"] == "Anuvaad INDB 2024.11"]

    mappings = []
    for idx, (food_label, display_name, aliases, search_terms) in enumerate(LABEL_METADATA):
        pat = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in search_terms) + r")\b", re.IGNORECASE)

        matched_indb = [
            r for r in indb_rows
            if pat.search(r.get("food_name", "")) or pat.search(r.get("alternative_names", ""))
        ]

        # Exclude spice mixes / masala powders / fillings while keeping prepared dishes like Masala dosa
        dish_indb = [
            r for r in matched_indb
            if not re.search(
                r"(?:pav\s+bhaji\s+masala|biryani\s+masala|spice|powder|fillings|gravy\s+for|\bmix\b)",
                r.get("food_name", ""),
                re.IGNORECASE,
            )
            and (
                r.get("food_category", "") != "Chutneys, Pickles & Condiments"
                or "masala dosa" in r.get("food_name", "").lower()
            )
        ]

        if dish_indb:
            matched_ids = [r["record_id"] for r in dish_indb]
            matched_names = [r["food_name"] for r in dish_indb]
            if len(dish_indb) == 1 and food_label in {"naan", "pav_bhaji"}:
                status = "exact_single_match"
                manual_rev = "False"
                note = f"Single verified INDB match: {matched_names[0]}"
            elif len(dish_indb) == 1 and food_label == "chole_bhature":
                status = "partial_match_needs_review"
                manual_rev = "True"
                note = f"Only Bhatura ({matched_names[0]}) found in INDB; Chole curry is separate (INDB_ASC164/BFP165)."
            elif len(dish_indb) == 1 and food_label == "kathi_roll":
                status = "partial_match_needs_review"
                manual_rev = "True"
                note = f"Only {matched_names[0]} found in INDB; chicken/egg kathi rolls require manual selection."
            else:
                status = "ambiguous_multiple_matches"
                manual_rev = "True"
                note = f"{len(dish_indb)} INDB variants match ({'; '.join(matched_names[:5])})"
        else:
            # Check if PackSense packaged items exist in v3
            pack_matches = [
                r for r in rows
                if r["dataset_source"] != "Anuvaad INDB 2024.11"
                and (pat.search(r.get("food_name", "")) or pat.search(r.get("alternative_names", "")))
            ]
            if pack_matches:
                matched_ids = [r["record_id"] for r in pack_matches[:10]]
                status = "packaged_only_no_indb_match"
                manual_rev = "True"
                note = f"0 INDB dishes; {len(pack_matches)} packaged Mix/Snack records in v3 (requires manual recipe/portion mapping)."
            else:
                matched_ids = []
                status = "no_phase2_match"
                manual_rev = "True"
                note = "No matching dish record in Phase 2 INDB/v3 database; requires curated nutrition entry."

        mappings.append({
            "label_id": idx,
            "food_label": food_label,
            "display_name": display_name,
            "aliases": aliases,
            "matching_phase2_food_ids": ";".join(matched_ids),
            "matching_status": status,
            "manual_review_required": manual_rev,
            "match_count": len(matched_ids),
            "notes": note,
        })

    map_path = LABELS_DIR / "indian_food_image_label_map_v1.csv"
    with map_path.open("w", encoding="utf-8-sig", newline="") as fh:
        fields = [
            "label_id",
            "food_label",
            "display_name",
            "aliases",
            "matching_phase2_food_ids",
            "matching_status",
            "manual_review_required",
            "match_count",
            "notes",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(mappings)

    return mappings


def main():
    REVIEWED_ACCEPTED_DIR.mkdir(parents=True, exist_ok=True)
    REVIEWED_FLAGGED_DIR.mkdir(parents=True, exist_ok=True)

    raw_meta_path = MANIFESTS_DIR / "raw_download_metadata_v1.csv"
    with raw_meta_path.open("r", encoding="utf-8-sig", newline="") as fh:
        raw_rows = list(csv.DictReader(fh))

    inspected = []
    for row in raw_rows:
        rel_path = row["relative_image_path"]
        abs_path = V1_DIR / rel_path
        label = row["food_label"]
        title = row.get("source_title", "")
        desc = row.get("source_description", "")
        cats = row.get("commons_categories", "")
        combined_meta = f"{title} {desc} {cats}"

        reasons = []
        width = 0
        height = 0
        fmt = "unknown"
        sha = ""
        dhash_val = None
        blur_score = 0.0

        if not abs_path.exists():
            reasons.append("missing_file")
        else:
            sha = file_sha256(abs_path)
            try:
                with Image.open(abs_path) as im:
                    im.verify()
                with Image.open(abs_path) as im:
                    im.load()
                    fmt = im.format or "unknown"
                    width, height = im.size
                    rgb = im.convert("RGB")
                    dhash_val = compute_dhash(rgb)
                    blur_score = compute_blur_score(rgb)
            except Exception:
                reasons.append("corrupt_or_unreadable")

        if width and height:
            if min(width, height) < MIN_DIM or (width * height) < MIN_AREA:
                reasons.append(f"very_small_{width}x{height}")
            if blur_score < BLUR_VAR_THRESHOLD:
                reasons.append(f"blurry_score_{blur_score:.1f}")

        if NON_FOOD_OR_TEXT_RE.search(combined_meta):
            reasons.append("non_food_text_or_logo_flag")
        if MULTI_DISH_RE.search(combined_meta):
            reasons.append("multiple_dishes_thali_review")

        rel_terms = CATEGORY_RELEVANCE_TERMS.get(label, [])
        if rel_terms and not any(t in combined_meta.lower() for t in rel_terms):
            reasons.append("uncertain_category_relevance")

        inspected.append({
            **row,
            "image_width": width,
            "image_height": height,
            "file_format": fmt,
            "sha256": sha,
            "dhash_int": dhash_val,
            "dhash": f"{dhash_val:016x}" if dhash_val is not None else "",
            "blur_score": round(blur_score, 2),
            "initial_reasons": reasons,
        })

    # Union-Find for exact (sha256) and near-duplicate (dHash <= 6) clustering
    n = len(inspected)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    sha_first = {}
    for i, item in enumerate(inspected):
        s = item["sha256"]
        if not s:
            continue
        if s in sha_first:
            union(sha_first[s], i)
        else:
            sha_first[s] = i

    for i in range(n):
        hi = inspected[i]["dhash_int"]
        if hi is None:
            continue
        for j in range(i + 1, n):
            hj = inspected[j]["dhash_int"]
            if hj is None:
                continue
            if hamming_distance(hi, hj) <= NEAR_DUP_HAMMING_THRESHOLD:
                union(i, j)

    clusters = defaultdict(list)
    for i in range(n):
        clusters[find(i)].append(i)

    dup_group_seq = 0
    exact_dup_count = 0
    near_dup_count = 0

    for root, idxs in clusters.items():
        if len(idxs) <= 1:
            inspected[idxs[0]]["duplicate_group"] = ""
            continue
        dup_group_seq += 1
        gid = f"DUP_IMG_{dup_group_seq:04d}"

        # Pick cleanest, highest-resolution representative
        idxs_sorted = sorted(
            idxs,
            key=lambda k: (
                len(inspected[k]["initial_reasons"]) == 0,
                inspected[k]["image_width"] * inspected[k]["image_height"],
                -k,
            ),
            reverse=True,
        )
        rep_idx = idxs_sorted[0]
        rep_sha = inspected[rep_idx]["sha256"]
        rep_id = inspected[rep_idx]["image_id"]

        for k in idxs_sorted:
            inspected[k]["duplicate_group"] = gid
            if k != rep_idx:
                if inspected[k]["sha256"] == rep_sha:
                    exact_dup_count += 1
                    inspected[k]["initial_reasons"].append(f"exact_duplicate_of_{rep_id}")
                else:
                    near_dup_count += 1
                    inspected[k]["initial_reasons"].append(f"near_duplicate_of_{rep_id}")

    # Finalize review status and copy byte-identical files into reviewed/accepted or reviewed/review_flagged
    manifest_rows = []
    for item in inspected:
        reasons = item["initial_reasons"]
        hard_reject = any(
            r.startswith(("missing_file", "corrupt_or_unreadable", "very_small_", "exact_duplicate_", "near_duplicate_"))
            for r in reasons
        )
        if not reasons:
            quality_status = "clean"
            review_status = "accepted"
            rejection_reason = ""
            dest_dir = REVIEWED_ACCEPTED_DIR / item["food_label"]
        elif hard_reject:
            quality_status = "rejected"
            review_status = "rejected"
            rejection_reason = ";".join(reasons)
            dest_dir = REVIEWED_FLAGGED_DIR / item["food_label"]
        else:
            quality_status = "needs_review"
            review_status = "needs_review"
            rejection_reason = ";".join(reasons)
            dest_dir = REVIEWED_FLAGGED_DIR / item["food_label"]

        src_abs = V1_DIR / item["relative_image_path"]
        reviewed_rel = ""
        if src_abs.exists():
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_abs = dest_dir / src_abs.name
            shutil.copy2(src_abs, dest_abs)
            reviewed_rel = dest_abs.relative_to(V1_DIR).as_posix()

        manifest_rows.append({
            "image_id": item["image_id"],
            "relative_image_path": item["relative_image_path"],
            "reviewed_relative_path": reviewed_rel,
            "food_label": item["food_label"],
            "source_dataset": item["source_dataset"],
            "original_source_url": item["original_source_url"],
            "creator_or_attribution": item["creator_or_attribution"] or "unknown",
            "license": item["license"] or "unknown",
            "download_date": item["download_date"],
            "image_width": item["image_width"],
            "image_height": item["image_height"],
            "file_format": item["file_format"],
            "sha256": item["sha256"],
            "dhash": item["dhash"],
            "blur_score": item["blur_score"],
            "duplicate_group": item["duplicate_group"],
            "quality_status": quality_status,
            "review_status": review_status,
            "rejection_reason": rejection_reason,
        })

    manifest_path = MANIFESTS_DIR / "dataset_manifest_v1.csv"
    manifest_fields = [
        "image_id",
        "relative_image_path",
        "reviewed_relative_path",
        "food_label",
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
        "duplicate_group",
        "quality_status",
        "review_status",
        "rejection_reason",
    ]
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=manifest_fields)
        writer.writeheader()
        writer.writerows(manifest_rows)

    # Group-aware stratified split over accepted images (grouping by duplicate_group + creator)
    accepted = [r for r in manifest_rows if r["review_status"] == "accepted"]
    by_label = defaultdict(list)
    for r in accepted:
        by_label[r["food_label"]].append(r)

    split_rows = []
    split_counts = defaultdict(lambda: {"train": 0, "validation": 0, "test": 0})

    for label, rows_lbl in sorted(by_label.items()):
        # Group by duplicate_group (if any) else creator_or_attribution to prevent session/author leakage
        groups = defaultdict(list)
        for r in rows_lbl:
            gkey = r["duplicate_group"] or f"CREATOR::{r['creator_or_attribution'].lower()[:60]}"
            groups[gkey].append(r)

        # Deterministic sort by group size desc then group key
        group_list = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        total_lbl = len(rows_lbl)
        target_test = max(1, round(total_lbl * 0.15)) if total_lbl >= 5 else 0
        target_val = max(1, round(total_lbl * 0.15)) if total_lbl >= 3 else 0

        cur_counts = {"train": 0, "validation": 0, "test": 0}
        for g_idx, (_, g_items) in enumerate(group_list):
            if g_idx == 0 and len(group_list) >= 3:
                # Largest creator group goes to train to avoid starvation
                chosen = "train"
            elif cur_counts["test"] < target_test and (cur_counts["train"] >= max(1, target_val) or len(group_list) <= 3):
                chosen = "test"
            elif cur_counts["validation"] < target_val and cur_counts["train"] >= 1:
                chosen = "validation"
            else:
                chosen = "train"

            # Ensure train always stays majority if single large group would tip test/val
            if chosen in ("test", "validation") and len(g_items) > total_lbl * 0.45:
                chosen = "train"

            cur_counts[chosen] += len(g_items)
            for r in g_items:
                split_rows.append({
                    "image_id": r["image_id"],
                    "food_label": label,
                    "split": chosen,
                    "relative_image_path": r["reviewed_relative_path"] or r["relative_image_path"],
                    "sha256": r["sha256"],
                    "duplicate_group": r["duplicate_group"],
                    "creator_or_attribution": r["creator_or_attribution"],
                })
                split_counts[label][chosen] += 1

    splits_path = MANIFESTS_DIR / "dataset_splits_v1.csv"
    with splits_path.open("w", encoding="utf-8-sig", newline="") as fh:
        fields = [
            "image_id",
            "food_label",
            "split",
            "relative_image_path",
            "sha256",
            "duplicate_group",
            "creator_or_attribution",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(split_rows)

    label_mappings = build_phase2_label_map()

    # Build summary audit report
    cat_summary = defaultdict(lambda: {"total": 0, "accepted": 0, "needs_review": 0, "rejected": 0})
    lic_counts = defaultdict(int)
    for r in manifest_rows:
        c = cat_summary[r["food_label"]]
        c["total"] += 1
        c[r["review_status"]] += 1
        lic_counts[r["license"]] += 1

    lines = [
        "NUTRISCAN PHASE 3 (STAGE 2) – IMAGE DATASET AUDIT REPORT (v1)",
        "=" * 64,
        f"Total downloaded images audited: {len(manifest_rows)}",
        f"Accepted: {sum(c['accepted'] for c in cat_summary.values())}",
        f"Needs Review (flagged): {sum(c['needs_review'] for c in cat_summary.values())}",
        f"Rejected (corrupt/small/duplicates): {sum(c['rejected'] for c in cat_summary.values())}",
        f"Duplicate clusters: {dup_group_seq} (exact duplicates={exact_dup_count}, near-duplicates={near_dup_count})",
        "",
        "PER-CATEGORY COUNTS & SPLITS",
        "-" * 64,
    ]
    for lbl in sorted(cat_summary.keys()):
        c = cat_summary[lbl]
        sc = split_counts[lbl]
        lines.append(
            f"{lbl:15s} | total={c['total']:3d} | acc={c['accepted']:3d} | "
            f"rev={c['needs_review']:2d} | rej={c['rejected']:2d} | "
            f"split(T/V/Te)={sc['train']}/{sc['validation']}/{sc['test']}"
        )

    lines.extend(["", "LICENSES RECORDED", "-" * 64])
    for lic, cnt in sorted(lic_counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"  {lic}: {cnt}")

    lines.extend(["", "PHASE 2 DATABASE MAPPING SUMMARY", "-" * 64])
    for m in label_mappings:
        lines.append(
            f"  {m['food_label']:15s} | status={m['matching_status']:30s} | "
            f"review={m['manual_review_required']:5s} | matches={m['match_count']}"
        )

    report_path = REPORTS_DIR / "stage2_dataset_audit_report_v1.txt"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print("Audit complete:", manifest_path)
    print("Splits saved:", splits_path)
    print("Report saved:", report_path)


if __name__ == "__main__":
    main()
