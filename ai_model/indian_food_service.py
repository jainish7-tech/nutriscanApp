"""
Pure-stdlib search and lookup service for NutriScan Indian Food Database v3.
Designed to run in any Python environment (including minimal venv without pandas).
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_DB_PATH = (
    Path(__file__).resolve().parent
    / "dataset"
    / "processed"
    / "nutriscan_indian_food_database_v3.csv"
)

SPICE_MIX_RE = re.compile(
    r"\b(?:masala|spice\s*mix|spice\s*blend|seasoning|curry\s*powder|"
    r"biryani\s*mix|gravy\s*mix|recipe\s*mix)\b",
    re.IGNORECASE,
)


def _to_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = val.strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _to_bool(val: str | None) -> bool:
    if val is None:
        return False
    return val.strip().lower() in {"true", "1", "yes"}


def _round_opt(val: float | None, digits: int = 2) -> float | None:
    if val is None:
        return None
    return round(val, digits)


@dataclass
class IndianFoodIndex:
    records: list[dict[str, Any]]
    by_id: dict[str, dict[str, Any]]
    filters_summary: dict[str, Any]


def load_indian_food_index(db_path: Path = DEFAULT_DB_PATH) -> IndianFoodIndex:
    if not db_path.exists():
        raise FileNotFoundError(f"Indian food database not found: {db_path}")

    records: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}

    regions: dict[str, int] = {}
    categories: dict[str, int] = {}
    dietary_types: dict[str, int] = {}
    record_types: dict[str, int] = {}
    bases: dict[str, int] = {}
    quality_counts: dict[str, int] = {}
    verification_counts: dict[str, int] = {}

    with db_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            rec_id = (row.get("record_id") or "").strip()
            if not rec_id:
                continue

            region = (row.get("regional_cuisine") or "").strip() or "Other"
            category = (row.get("food_category") or "").strip() or "Other Foods"
            dietary = (row.get("dietary_type") or "").strip() or "unverified"
            rec_type = (row.get("record_type") or "").strip() or "other"
            basis = (row.get("nutrition_basis") or "").strip() or "per_100g"
            q_status = (row.get("quality_status") or "").strip() or "verified_clean"
            n_status = (row.get("nutrition_verification_status") or "").strip() or "unverified"

            regions[region] = regions.get(region, 0) + 1
            categories[category] = categories.get(category, 0) + 1
            dietary_types[dietary] = dietary_types.get(dietary, 0) + 1
            record_types[rec_type] = record_types.get(rec_type, 0) + 1
            bases[basis] = bases.get(basis, 0) + 1
            quality_counts[q_status] = quality_counts.get(q_status, 0) + 1
            verification_counts[n_status] = verification_counts.get(n_status, 0) + 1

            food_name = (row.get("food_name") or "").strip()
            indian_name = (row.get("indian_name") or "").strip()
            english_name = (row.get("english_name") or "").strip()
            alt_names = (row.get("alternative_names") or "").strip()
            brand = (row.get("brand") or "").strip()
            barcode = (row.get("barcode") or "").strip()

            # Bug 1: Explicitly exclude food_category from search text
            search_text = (
                row.get("search_text")
                or f"{food_name} {indian_name} {english_name} {alt_names} {region} {brand} {barcode}"
            ).lower()

            dedupe_sig = (row.get("dedupe_signature") or f"{food_name.lower()}||{brand.lower()}").strip()

            item = {
                "record_id": rec_id,
                "dataset_source": (row.get("dataset_source") or "").strip(),
                "source_record_id": (row.get("source_record_id") or "").strip(),
                "barcode": barcode,
                "record_type": rec_type,
                "is_recipe_record": _to_bool(row.get("is_recipe_record")),
                "nutrition_basis": basis,
                "food_name": food_name,
                "indian_name": indian_name,
                "english_name": english_name,
                "alternative_names": alt_names,
                "regional_cuisine": region,
                "food_category": category,
                "dietary_type": dietary,
                "dietary_evidence": (row.get("dietary_evidence") or "").strip(),
                "brand": brand,
                "ingredients_text": (row.get("ingredients_text") or "").strip(),
                "servings_unit": (row.get("servings_unit") or "").strip(),
                "serving_values_available": _to_bool(row.get("serving_values_available")),
                "unit_serving_energy_kcal": _round_opt(_to_float(row.get("unit_serving_energy_kcal")), 1),
                "energy_kcal": _round_opt(_to_float(row.get("energy_kcal")), 1),
                "protein_g": _round_opt(_to_float(row.get("protein_g")), 2),
                "carbohydrates_g": _round_opt(_to_float(row.get("carbohydrates_g")), 2),
                "fat_g": _round_opt(_to_float(row.get("fat_g")), 2),
                "saturated_fat_g": _round_opt(_to_float(row.get("saturated_fat_g")), 2),
                "sugars_g": _round_opt(_to_float(row.get("sugars_g")), 2),
                "free_sugars_g": _round_opt(_to_float(row.get("free_sugars_g")), 2),
                "fiber_g": _round_opt(_to_float(row.get("fiber_g")), 2),
                "salt_g": _round_opt(_to_float(row.get("salt_g")), 3),
                "sodium_g": _round_opt(_to_float(row.get("sodium_g")), 3),
                "sodium_mg": _round_opt(_to_float(row.get("sodium_mg")), 1),
                "calcium_mg": _round_opt(_to_float(row.get("calcium_mg")), 1),
                "iron_mg": _round_opt(_to_float(row.get("iron_mg")), 2),
                "potassium_mg": _round_opt(_to_float(row.get("potassium_mg")), 1),
                "vitc_mg": _round_opt(_to_float(row.get("vitc_mg")), 2),
                "nova_group": _round_opt(_to_float(row.get("nova_group")), 0),
                "nova_label_status": (row.get("nova_label_status") or "").strip(),
                "nutrition_verification_status": n_status,
                "quality_status": q_status,
                "quality_flags": (row.get("quality_flags") or "").strip(),
                "needs_review": _to_bool(row.get("needs_review")),
                "is_duplicate_candidate": _to_bool(row.get("is_duplicate_candidate")),
                "duplicate_group_id": (row.get("duplicate_group_id") or "").strip(),
                "_dedupe_sig": dedupe_sig,
                "_search_text": search_text,
                "_name_lower": food_name.lower(),
                "_indian_lower": indian_name.lower(),
                "_english_lower": english_name.lower(),
                "_alt_lower": alt_names.lower(),
                "_brand_lower": brand.lower(),
            }
            records.append(item)
            by_id[rec_id] = item

    filters_summary = {
        "total_records": len(records),
        "regions": dict(sorted(regions.items(), key=lambda kv: -kv[1])),
        "categories": dict(sorted(categories.items(), key=lambda kv: -kv[1])),
        "dietary_types": dict(sorted(dietary_types.items(), key=lambda kv: -kv[1])),
        "record_types": dict(sorted(record_types.items(), key=lambda kv: -kv[1])),
        "nutrition_bases": dict(sorted(bases.items(), key=lambda kv: -kv[1])),
        "quality_status": quality_counts,
        "nutrition_verification_status": verification_counts,
    }
    return IndianFoodIndex(records=records, by_id=by_id, filters_summary=filters_summary)


def _public_record(item: dict[str, Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
    out = {k: v for k, v in item.items() if not k.startswith("_")}
    if extra:
        out.update(extra)
    return out


def search_indian_foods(
    index: IndianFoodIndex,
    q: str = "",
    region: str = "",
    category: str = "",
    dietary_type: str = "",
    record_type: str = "",
    basis: str = "",
    include_flagged: bool = True,
    dedupe: bool = True,
    limit: int = 30,
    offset: int = 0,
) -> dict[str, Any]:
    query = re.sub(r"\s+", " ", (q or "").strip().lower())
    tokens = [t for t in query.split(" ") if t]
    region_f = (region or "").strip().lower()
    cat_f = (category or "").strip().lower()
    diet_f = (dietary_type or "").strip().lower()
    type_f = (record_type or "").strip().lower()
    basis_f = (basis or "").strip().lower()
    query_mentions_spice = any(
        w in query for w in ("masala", "spice", "mix", "seasoning", "powder")
    )

    limit = max(1, min(int(limit), 100))
    offset = max(0, int(offset))

    scored: list[tuple[float, dict[str, Any]]] = []
    for item in index.records:
        if region_f and item["regional_cuisine"].lower() != region_f:
            continue
        if cat_f and item["food_category"].lower() != cat_f:
            continue
        if diet_f and item["dietary_type"].lower() != diet_f:
            continue
        if type_f and item["record_type"].lower() != type_f:
            continue
        if basis_f and item["nutrition_basis"].lower() != basis_f:
            continue
        if not include_flagged and item["needs_review"]:
            continue

        score = 0.0
        if tokens:
            st = item["_search_text"]
            if not all(tok in st for tok in tokens):
                continue

            nl = item["_name_lower"]
            il = item["_indian_lower"]
            el = item["_english_lower"]
            al = item["_alt_lower"]
            bl = item["_brand_lower"]

            if nl == query or il == query or el == query:
                score += 110.0
            elif nl.startswith(query) or il.startswith(query) or el.startswith(query):
                score += 85.0
            elif re.search(rf"\b{re.escape(query)}\b", nl) or re.search(rf"\b{re.escape(query)}\b", il):
                score += 75.0
            elif query in nl or query in il:
                score += 60.0
            elif query in al:
                score += 50.0
            elif query in bl:
                score += 35.0
            else:
                score += 20.0

            # If user searched for a dish (e.g., "Biryani") rather than a masala/mix,
            # rank prepared dishes above spice mixes.
            if not query_mentions_spice and SPICE_MIX_RE.search(nl):
                score -= 22.0
        else:
            score += 10.0

        # Prioritize curated INDB traditional dishes & recipes over generic packaged rows
        if item["dataset_source"] == "Anuvaad INDB 2024.11":
            score += 35.0
        elif item["brand"]:
            score += 4.0

        if not item["needs_review"]:
            score += 8.0
        if item["energy_kcal"] is not None:
            score += 3.0
        if item["is_duplicate_candidate"]:
            score -= 2.0

        scored.append((score, item))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["food_name"].lower(), pair[1]["brand"].lower()))

    if dedupe:
        # Bug 2: Collapse exact (norm_name, norm_brand) duplicates while keeping a variant count,
        # and cap consecutive generic same-name packaged items so diverse dishes appear early.
        seen_sig_counts: dict[str, int] = {}
        deduped_entries: list[tuple[float, dict[str, Any]]] = []
        sig_to_pos: dict[str, int] = {}

        for sc, item in scored:
            sig = item["_dedupe_sig"]
            seen_sig_counts[sig] = seen_sig_counts.get(sig, 0) + 1
            if sig not in sig_to_pos:
                sig_to_pos[sig] = len(deduped_entries)
                deduped_entries.append((sc, item))

        # Re-order so repeated identical generic food_name (e.g. multiple brands of plain "Paneer")
        # don't crowd out traditional dishes and varied items in the top results.
        name_occurrence: dict[str, int] = {}
        diversified: list[tuple[float, dict[str, Any]]] = []
        for sc, item in deduped_entries:
            nl = item["_name_lower"]
            occ = name_occurrence.get(nl, 0)
            name_occurrence[nl] = occ + 1
            # Penalize 2nd+ identical-title packaged products slightly so varied dishes surface first
            adj = sc - (occ * 12.0 if item["record_type"] == "packaged_product" else 0.0)
            diversified.append((adj, item))

        diversified.sort(key=lambda pair: (-pair[0], pair[1]["food_name"].lower(), pair[1]["brand"].lower()))
        total = len(diversified)
        page = [
            _public_record(
                pair[1],
                {"duplicate_variants_count": seen_sig_counts.get(pair[1]["_dedupe_sig"], 1)},
            )
            for pair in diversified[offset : offset + limit]
        ]
    else:
        total = len(scored)
        page = [_public_record(pair[1], {"duplicate_variants_count": 1}) for pair in scored[offset : offset + limit]]

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": page,
    }


def get_indian_food_by_id(index: IndianFoodIndex, record_id: str) -> dict[str, Any] | None:
    item = index.by_id.get((record_id or "").strip())
    return _public_record(item) if item else None
