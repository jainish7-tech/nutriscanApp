"""
NutriScan User Food Diary, Scan History & Dashboard Analytics (Phases 4.5, 5, 5.5)

All reads and writes are strictly scoped to the authenticated `user_id`.
Never modifies the read-only Nutrition DB or Image Recognition Dataset.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from user_db import (
    DEFAULT_USER_DB_PATH,
    _row_to_profile,
    db_transaction,
    upsert_health_profile,
    utc_now_iso,
)


VALID_MEALS = ("breakfast", "lunch", "dinner", "snacks")


def _row_to_dict(row: Any) -> dict[str, Any]:
    return dict(row) if row is not None else {}


def create_diary_entry(user_id: int, data: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> tuple[dict[str, Any], bool]:
    """Inserts a diary entry idempotently on (user_id, client_request_id). Returns (entry, created_new)."""
    req_id = (data.get("client_request_id") or "").strip() or None
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        if req_id:
            existing = conn.execute(
                "SELECT * FROM food_diary_entries WHERE user_id = ? AND client_request_id = ?",
                (user_id, req_id),
            ).fetchone()
            if existing is not None:
                return _row_to_dict(existing), False

        cur = conn.execute(
            """
            INSERT INTO food_diary_entries (
                user_id, client_request_id, entry_source, nutrition_source_type,
                meal_type, consumed_date, consumed_time, food_name,
                brand_or_region, food_category, database_record_id, barcode,
                nova_group, quantity_value, quantity_unit, grams_equivalent,
                calories_kcal, protein_g, carbs_g, fat_g, fiber_g,
                sugars_g, sat_fat_g, sodium_mg, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                req_id,
                data["entry_source"],
                data["nutrition_source_type"],
                data["meal_type"],
                data["consumed_date"],
                data["consumed_time"],
                data["food_name"].strip(),
                (data.get("brand_or_region") or "").strip(),
                (data.get("food_category") or "").strip(),
                (data.get("database_record_id") or "").strip(),
                (data.get("barcode") or "").strip(),
                data.get("nova_group"),
                float(data["quantity_value"]),
                data["quantity_unit"],
                data.get("grams_equivalent"),
                data.get("calories_kcal"),
                data.get("protein_g"),
                data.get("carbs_g"),
                data.get("fat_g"),
                data.get("fiber_g"),
                data.get("sugars_g"),
                data.get("sat_fat_g"),
                data.get("sodium_mg"),
                (data.get("notes") or "").strip(),
                now,
                now,
            ),
        )
        new_id = int(cur.lastrowid)
        row = conn.execute(
            "SELECT * FROM food_diary_entries WHERE id = ? AND user_id = ?",
            (new_id, user_id),
        ).fetchone()
        return _row_to_dict(row), True


def list_diary_entries(
    user_id: int,
    consumed_date: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    meal_type: str | None = None,
    food_category: str | None = None,
    entry_source: str | None = None,
    limit: int = 100,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> list[dict[str, Any]]:
    clauses = ["user_id = ?"]
    params: list[Any] = [user_id]

    if consumed_date:
        clauses.append("consumed_date = ?")
        params.append(consumed_date)
    if start_date:
        clauses.append("consumed_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("consumed_date <= ?")
        params.append(end_date)
    if meal_type:
        clauses.append("meal_type = ?")
        params.append(meal_type)
    if food_category:
        clauses.append("LOWER(food_category) = LOWER(?)")
        params.append(food_category)
    if entry_source:
        clauses.append("entry_source = ?")
        params.append(entry_source)

    params.append(limit)
    sql = f"""
        SELECT * FROM food_diary_entries
        WHERE {' AND '.join(clauses)}
        ORDER BY consumed_date DESC, consumed_time DESC, id DESC
        LIMIT ?
    """
    with db_transaction(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [_row_to_dict(r) for r in rows]


def update_diary_entry(
    user_id: int,
    entry_id: int,
    updates: dict[str, Any],
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> dict[str, Any] | None:
    now = utc_now_iso()
    editable_fields = (
        "meal_type", "consumed_date", "consumed_time", "food_name",
        "brand_or_region", "food_category", "quantity_value", "quantity_unit",
        "grams_equivalent", "calories_kcal", "protein_g", "carbs_g", "fat_g",
        "fiber_g", "sugars_g", "sat_fat_g", "sodium_mg", "notes",
        "entry_source", "nutrition_source_type",
    )
    with db_transaction(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM food_diary_entries WHERE id = ? AND user_id = ?",
            (entry_id, user_id),
        ).fetchone()
        if existing is None:
            return None

        merged = _row_to_dict(existing)
        old_name = merged["food_name"]
        for k in editable_fields:
            if k in updates:
                merged[k] = updates[k]

        # If a scanned food name is modified by user and entry_source was scanned, mark user_corrected cleanly
        if (
            "entry_source" not in updates
            and merged["entry_source"] in ("barcode_scan", "ai_scan")
            and str(merged["food_name"]).strip() != old_name
        ):
            merged["entry_source"] = "user_corrected"

        conn.execute(
            """
            UPDATE food_diary_entries SET
                meal_type = ?, consumed_date = ?, consumed_time = ?, food_name = ?,
                brand_or_region = ?, food_category = ?, quantity_value = ?, quantity_unit = ?,
                grams_equivalent = ?, calories_kcal = ?, protein_g = ?, carbs_g = ?, fat_g = ?,
                fiber_g = ?, sugars_g = ?, sat_fat_g = ?, sodium_mg = ?, notes = ?,
                entry_source = ?, nutrition_source_type = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                merged["meal_type"],
                merged["consumed_date"],
                merged["consumed_time"],
                str(merged["food_name"]).strip(),
                (merged["brand_or_region"] or "").strip(),
                (merged["food_category"] or "").strip(),
                float(merged["quantity_value"]),
                merged["quantity_unit"],
                merged["grams_equivalent"],
                merged["calories_kcal"],
                merged["protein_g"],
                merged["carbs_g"],
                merged["fat_g"],
                merged["fiber_g"],
                merged["sugars_g"],
                merged["sat_fat_g"],
                merged["sodium_mg"],
                (merged["notes"] or "").strip(),
                merged["entry_source"],
                merged["nutrition_source_type"],
                now,
                entry_id,
                user_id,
            ),
        )
        updated = conn.execute(
            "SELECT * FROM food_diary_entries WHERE id = ? AND user_id = ?",
            (entry_id, user_id),
        ).fetchone()
        return _row_to_dict(updated)


def delete_diary_entry(user_id: int, entry_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    with db_transaction(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM food_diary_entries WHERE id = ? AND user_id = ?",
            (entry_id, user_id),
        )
        return cur.rowcount > 0


def create_scan_history_record(
    user_id: int,
    data: dict[str, Any],
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> tuple[dict[str, Any], bool]:
    req_id = (data.get("client_request_id") or "").strip() or None
    scanned_at = (data.get("scanned_at") or "").strip() or utc_now_iso()
    with db_transaction(db_path) as conn:
        diary_id = data.get("diary_entry_id")
        if diary_id is not None:
            own = conn.execute(
                "SELECT id FROM food_diary_entries WHERE id = ? AND user_id = ?",
                (diary_id, user_id),
            ).fetchone()
            if own is None:
                diary_id = None

        if req_id:
            existing = conn.execute(
                "SELECT * FROM scan_history WHERE user_id = ? AND client_request_id = ?",
                (user_id, req_id),
            ).fetchone()
            if existing is not None:
                # If a previously recorded scan preview now arrives with a valid diary_entry_id link,
                # attach it idempotently without creating a duplicate scan row.
                if diary_id is not None and existing["diary_entry_id"] is None:
                    conn.execute(
                        "UPDATE scan_history SET diary_entry_id = ? WHERE id = ? AND user_id = ?",
                        (diary_id, existing["id"], user_id),
                    )
                    updated_existing = conn.execute(
                        "SELECT * FROM scan_history WHERE id = ? AND user_id = ?",
                        (existing["id"], user_id),
                    ).fetchone()
                    return _row_to_dict(updated_existing), False
                return _row_to_dict(existing), False

        cur = conn.execute(
            """
            INSERT INTO scan_history (
                user_id, client_request_id, scan_type, barcode,
                scanned_food_name, brand, predicted_label, confirmed_food_name,
                confirmation_status, nova_group, food_category,
                quantity_value, quantity_unit, calories_kcal, protein_g,
                carbs_g, fat_g, fiber_g, confidence_pct, diary_entry_id, scanned_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                req_id,
                data["scan_type"],
                (data.get("barcode") or "").strip(),
                data["scanned_food_name"].strip(),
                (data.get("brand") or "").strip(),
                (data.get("predicted_label") or "").strip(),
                (data.get("confirmed_food_name") or "").strip(),
                data["confirmation_status"],
                data.get("nova_group"),
                (data.get("food_category") or "").strip(),
                data.get("quantity_value"),
                (data.get("quantity_unit") or "").strip(),
                data.get("calories_kcal"),
                data.get("protein_g"),
                data.get("carbs_g"),
                data.get("fat_g"),
                data.get("fiber_g"),
                data.get("confidence_pct"),
                diary_id,
                scanned_at,
            ),
        )
        new_id = int(cur.lastrowid)
        row = conn.execute(
            "SELECT * FROM scan_history WHERE id = ? AND user_id = ?",
            (new_id, user_id),
        ).fetchone()
        return _row_to_dict(row), True


def link_scan_history_to_diary(
    user_id: int,
    diary_entry_id: int,
    scan_id: int | None = None,
    client_request_id: str | None = None,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> dict[str, Any] | None:
    """Idempotently links a scan_history record belonging to user_id to a user-owned diary entry."""
    clean_req = (client_request_id or "").strip() or None
    if scan_id is None and clean_req is None:
        return None
    with db_transaction(db_path) as conn:
        diary_row = conn.execute(
            "SELECT id FROM food_diary_entries WHERE id = ? AND user_id = ?",
            (diary_entry_id, user_id),
        ).fetchone()
        if diary_row is None:
            return None

        target = None
        if scan_id is not None and int(scan_id) > 0:
            target = conn.execute(
                "SELECT * FROM scan_history WHERE id = ? AND user_id = ?",
                (int(scan_id), user_id),
            ).fetchone()
        if target is None and clean_req:
            target = conn.execute(
                "SELECT * FROM scan_history WHERE user_id = ? AND client_request_id = ?",
                (user_id, clean_req),
            ).fetchone()
        if target is None:
            return None

        if target["diary_entry_id"] != int(diary_row["id"]):
            conn.execute(
                "UPDATE scan_history SET diary_entry_id = ? WHERE id = ? AND user_id = ?",
                (int(diary_row["id"]), target["id"], user_id),
            )
            target = conn.execute(
                "SELECT * FROM scan_history WHERE id = ? AND user_id = ?",
                (target["id"], user_id),
            ).fetchone()
        return _row_to_dict(target)


def list_scan_history(
    user_id: int,
    date_prefix: str | None = None,
    food_category: str | None = None,
    scan_type: str | None = None,
    limit: int = 100,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> list[dict[str, Any]]:
    clauses = ["user_id = ?"]
    params: list[Any] = [user_id]
    if date_prefix:
        clauses.append("SUBSTR(scanned_at, 1, 10) = ?")
        params.append(date_prefix)
    if food_category:
        clauses.append("LOWER(food_category) = LOWER(?)")
        params.append(food_category)
    if scan_type:
        clauses.append("scan_type = ?")
        params.append(scan_type)
    params.append(limit)
    sql = f"""
        SELECT * FROM scan_history
        WHERE {' AND '.join(clauses)}
        ORDER BY scanned_at DESC, id DESC
        LIMIT ?
    """
    with db_transaction(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [_row_to_dict(r) for r in rows]


def delete_scan_history_record(user_id: int, scan_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    with db_transaction(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM scan_history WHERE id = ? AND user_id = ?",
            (scan_id, user_id),
        )
        return cur.rowcount > 0


def compute_dashboard_summary(
    user_id: int,
    target_date_str: str | None = None,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> dict[str, Any]:
    target_d = date.fromisoformat(target_date_str) if target_date_str else date.today()
    target_iso = target_d.isoformat()
    week_start_iso = (target_d - timedelta(days=6)).isoformat()

    with db_transaction(db_path) as conn:
        prof = _row_to_profile(
            conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (user_id,)).fetchone(),
            user_id,
        )
        today_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM food_diary_entries WHERE user_id = ? AND consumed_date = ? ORDER BY consumed_time ASC, id ASC",
                (user_id, target_iso),
            ).fetchall()
        ]
        week_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                """
                SELECT consumed_date, calories_kcal, protein_g, carbs_g, fat_g, fiber_g, nutrition_source_type
                FROM food_diary_entries
                WHERE user_id = ? AND consumed_date >= ? AND consumed_date <= ?
                ORDER BY consumed_date ASC
                """,
                (user_id, week_start_iso, target_iso),
            ).fetchall()
        ]
        water_today_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM water_entries WHERE user_id = ? AND consumed_date = ? ORDER BY consumed_time DESC, id DESC",
                (user_id, target_iso),
            ).fetchall()
        ]
        water_week_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                "SELECT consumed_date, amount_ml FROM water_entries WHERE user_id = ? AND consumed_date >= ? AND consumed_date <= ?",
                (user_id, week_start_iso, target_iso),
            ).fetchall()
        ]
        weight_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM weight_entries WHERE user_id = ? ORDER BY recorded_date DESC, recorded_time DESC, id DESC LIMIT 14",
                (user_id,),
            ).fetchall()
        ]
        recent_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM food_diary_entries WHERE user_id = ? ORDER BY consumed_date DESC, consumed_time DESC, id DESC LIMIT 5",
                (user_id,),
            ).fetchall()
        ]

    totals = {
        "calories_kcal": 0.0,
        "protein_g": 0.0,
        "carbs_g": 0.0,
        "fat_g": 0.0,
        "fiber_g": 0.0,
        "sugars_g": 0.0,
        "sat_fat_g": 0.0,
        "sodium_mg": 0.0,
    }
    missing_nutrient_entries = {k: 0 for k in totals}
    meal_groups: dict[str, dict[str, Any]] = {
        m: {"meal_type": m, "entry_count": 0, "calories_kcal": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0, "entries": []}
        for m in VALID_MEALS
    }
    source_counts = {"verified_database": 0, "open_food_facts": 0, "user_entered_estimate": 0, "unverified_database": 0}

    for r in today_rows:
        for k in totals:
            v = r.get(k)
            if v is not None:
                totals[k] += float(v)
            else:
                missing_nutrient_entries[k] += 1
        m = r["meal_type"] if r["meal_type"] in meal_groups else "snacks"
        grp = meal_groups[m]
        grp["entry_count"] += 1
        grp["calories_kcal"] = round(grp["calories_kcal"] + float(r["calories_kcal"] or 0.0), 1)
        grp["protein_g"] = round(grp["protein_g"] + float(r["protein_g"] or 0.0), 1)
        grp["carbs_g"] = round(grp["carbs_g"] + float(r["carbs_g"] or 0.0), 1)
        grp["fat_g"] = round(grp["fat_g"] + float(r["fat_g"] or 0.0), 1)
        grp["entries"].append(r)

        ns = r.get("nutrition_source_type") or "user_entered_estimate"
        source_counts[ns] = source_counts.get(ns, 0) + 1

    for k in totals:
        totals[k] = round(totals[k], 1)

    cal_goal = float(prof["effective_daily_calorie_goal"] or 2000)
    pro_goal = float(prof["effective_protein_goal_g"] or 100)
    carb_goal = float(prof["effective_carbs_goal_g"] or 250)
    fat_goal = float(prof["effective_fat_goal_g"] or 67)

    progress = {
        "calories_pct": round((totals["calories_kcal"] / cal_goal) * 100.0, 1) if cal_goal > 0 else 0.0,
        "calories_remaining": round(cal_goal - totals["calories_kcal"], 1),
        "protein_pct": round((totals["protein_g"] / pro_goal) * 100.0, 1) if pro_goal > 0 else 0.0,
        "carbs_pct": round((totals["carbs_g"] / carb_goal) * 100.0, 1) if carb_goal > 0 else 0.0,
        "fat_pct": round((totals["fat_g"] / fat_goal) * 100.0, 1) if fat_goal > 0 else 0.0,
    }

    day_map: dict[str, dict[str, Any]] = {}
    for offset in range(6, -1, -1):
        d_iso = (target_d - timedelta(days=offset)).isoformat()
        day_map[d_iso] = {
            "date": d_iso,
            "calories_kcal": 0.0,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "water_ml": 0.0,
            "entry_count": 0,
        }
    for wr in week_rows:
        d_iso = wr["consumed_date"]
        if d_iso in day_map:
            b = day_map[d_iso]
            b["entry_count"] += 1
            b["calories_kcal"] = round(b["calories_kcal"] + float(wr["calories_kcal"] or 0.0), 1)
            b["protein_g"] = round(b["protein_g"] + float(wr["protein_g"] or 0.0), 1)
            b["carbs_g"] = round(b["carbs_g"] + float(wr["carbs_g"] or 0.0), 1)
            b["fat_g"] = round(b["fat_g"] + float(wr["fat_g"] or 0.0), 1)
            b["fiber_g"] = round(b["fiber_g"] + float(wr["fiber_g"] or 0.0), 1)
    for wtr in water_week_rows:
        d_iso = wtr["consumed_date"]
        if d_iso in day_map:
            day_map[d_iso]["water_ml"] = round(day_map[d_iso]["water_ml"] + float(wtr["amount_ml"] or 0.0), 1)

    weekly_days = list(day_map.values())
    active_days = [d for d in weekly_days if d["entry_count"] > 0]
    weekly_avg_kcal = round(sum(d["calories_kcal"] for d in active_days) / len(active_days), 1) if active_days else 0.0
    weekly_avg_pro = round(sum(d["protein_g"] for d in active_days) / len(active_days), 1) if active_days else 0.0
    weekly_avg_carbs = round(sum(d["carbs_g"] for d in active_days) / len(active_days), 1) if active_days else 0.0
    weekly_avg_fat = round(sum(d["fat_g"] for d in active_days) / len(active_days), 1) if active_days else 0.0

    water_today_ml = round(sum(float(w["amount_ml"] or 0.0) for w in water_today_rows), 1)
    water_goal_ml = int(prof.get("effective_water_goal_ml") or 2000)
    water_summary = {
        "total_ml": water_today_ml,
        "goal_ml": water_goal_ml,
        "goal_is_custom": prof.get("daily_water_goal_ml") is not None,
        "progress_pct": round((water_today_ml / water_goal_ml) * 100.0, 1) if water_goal_ml > 0 else 0.0,
        "entry_count": len(water_today_rows),
    }

    latest_weight = weight_rows[0] if weight_rows else None
    earliest_recent_weight = weight_rows[-1] if len(weight_rows) >= 2 else None
    weight_summary = {
        "latest_kg": latest_weight["weight_kg"] if latest_weight else None,
        "latest_date": latest_weight["recorded_date"] if latest_weight else None,
        "change_kg": round(float(latest_weight["weight_kg"]) - float(earliest_recent_weight["weight_kg"]), 2)
        if latest_weight and earliest_recent_weight
        else None,
        "entry_count": len(weight_rows),
    }

    insights: list[str] = []
    if not today_rows:
        insights.append("No confirmed food entries logged for this date yet. Scan a barcode or add a meal manually to see nutrition insights.")
    else:
        insights.append(
            f"Logged {len(today_rows)} entry(ies) totaling {totals['calories_kcal']:.0f} kcal ({progress['calories_pct']:.0f}% of your {cal_goal:.0f} kcal target)."
        )
        if totals["protein_g"] < pro_goal * 0.5 and totals["calories_kcal"] >= cal_goal * 0.5:
            insights.append(f"Protein intake is at {totals['protein_g']:.1f}g vs your {pro_goal:.0f}g reference target; consider adding dal, paneer, curd, or legumes.")
        if missing_nutrient_entries["fiber_g"] > 0:
            insights.append(f"Note: {missing_nutrient_entries['fiber_g']} entry(ies) did not report dietary fibre and were excluded from fibre totals (no values invented).")
        if source_counts["user_entered_estimate"] > 0:
            insights.append(f"{source_counts['user_entered_estimate']} custom estimate(s) are included alongside verified database records.")

    return {
        "date": target_iso,
        "entry_count": len(today_rows),
        "goals": {
            "calories_kcal": cal_goal,
            "protein_g": pro_goal,
            "carbs_g": carb_goal,
            "fat_g": fat_goal,
            "water_ml": water_goal_ml,
            "goal_is_custom": prof.get("daily_calorie_goal") is not None,
        },
        "totals": totals,
        "missing_nutrient_entries": missing_nutrient_entries,
        "progress": progress,
        "meals": meal_groups,
        "source_counts": source_counts,
        "weekly_days": weekly_days,
        "weekly_active_days": len(active_days),
        "weekly_avg_calories_kcal": weekly_avg_kcal,
        "weekly_avg_protein_g": weekly_avg_pro,
        "weekly_avg_carbs_g": weekly_avg_carbs,
        "weekly_avg_fat_g": weekly_avg_fat,
        "water_summary": water_summary,
        "weight_summary": weight_summary,
        "recent_entries": recent_rows,
        "insights": insights,
        "disclaimer": "Dashboard calculations summarize confirmed logs and general lifestyle targets; missing nutrients are never fabricated and figures are not medical advice.",
    }


# ---------------------------------------------------------------------------
# Phase 10: Water Tracking, Weight Tracking, Goals, Favorites, Custom Foods, Reports
# ---------------------------------------------------------------------------


def create_water_entry(user_id: int, data: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> tuple[dict[str, Any], bool]:
    req_id = (data.get("client_request_id") or "").strip() or None
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        if req_id:
            existing = conn.execute(
                "SELECT * FROM water_entries WHERE user_id = ? AND client_request_id = ?",
                (user_id, req_id),
            ).fetchone()
            if existing is not None:
                return _row_to_dict(existing), False
        cur = conn.execute(
            """
            INSERT INTO water_entries (
                user_id, client_request_id, consumed_date, consumed_time,
                amount_ml, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                req_id,
                data["consumed_date"],
                data["consumed_time"],
                round(float(data["amount_ml"]), 1),
                (data.get("notes") or "").strip(),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM water_entries WHERE id = ? AND user_id = ?", (int(cur.lastrowid), user_id)).fetchone()
        return _row_to_dict(row), True


def list_water_entries(
    user_id: int,
    consumed_date: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 100,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> dict[str, Any]:
    clauses = ["user_id = ?"]
    params: list[Any] = [user_id]
    if consumed_date:
        clauses.append("consumed_date = ?")
        params.append(consumed_date)
    if start_date:
        clauses.append("consumed_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("consumed_date <= ?")
        params.append(end_date)
    params.append(limit)
    with db_transaction(db_path) as conn:
        rows = [
            _row_to_dict(r)
            for r in conn.execute(
                f"SELECT * FROM water_entries WHERE {' AND '.join(clauses)} ORDER BY consumed_date DESC, consumed_time DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
        ]
        prof = _row_to_profile(
            conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (user_id,)).fetchone(),
            user_id,
        )
    total_ml = round(sum(float(r["amount_ml"] or 0.0) for r in rows), 1)
    goal_ml = int(prof.get("effective_water_goal_ml") or 2000)
    return {
        "total_ml": total_ml,
        "goal_ml": goal_ml,
        "goal_is_custom": prof.get("daily_water_goal_ml") is not None,
        "progress_pct": round((total_ml / goal_ml) * 100.0, 1) if goal_ml > 0 else 0.0,
        "count": len(rows),
        "entries": rows,
        "disclaimer": "Water targets are user-selected reference goals for personal logging, not medical hydration prescriptions.",
    }


def update_water_entry(user_id: int, entry_id: int, updates: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any] | None:
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        existing = conn.execute("SELECT * FROM water_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).fetchone()
        if existing is None:
            return None
        merged = _row_to_dict(existing)
        for k in ("consumed_date", "consumed_time", "amount_ml", "notes"):
            if k in updates and updates[k] is not None:
                merged[k] = updates[k]
        conn.execute(
            """
            UPDATE water_entries SET consumed_date = ?, consumed_time = ?, amount_ml = ?, notes = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                merged["consumed_date"],
                merged["consumed_time"],
                round(float(merged["amount_ml"]), 1),
                (merged.get("notes") or "").strip(),
                now,
                entry_id,
                user_id,
            ),
        )
        row = conn.execute("SELECT * FROM water_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).fetchone()
        return _row_to_dict(row)


def delete_water_entry(user_id: int, entry_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    with db_transaction(db_path) as conn:
        cur = conn.execute("DELETE FROM water_entries WHERE id = ? AND user_id = ?", (entry_id, user_id))
        return cur.rowcount > 0


def create_weight_entry(user_id: int, data: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> tuple[dict[str, Any], bool]:
    req_id = (data.get("client_request_id") or "").strip() or None
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        if req_id:
            existing = conn.execute(
                "SELECT * FROM weight_entries WHERE user_id = ? AND client_request_id = ?",
                (user_id, req_id),
            ).fetchone()
            if existing is not None:
                return _row_to_dict(existing), False
        cur = conn.execute(
            """
            INSERT INTO weight_entries (
                user_id, client_request_id, recorded_date, recorded_time,
                weight_kg, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                req_id,
                data["recorded_date"],
                data["recorded_time"],
                round(float(data["weight_kg"]), 2),
                (data.get("notes") or "").strip(),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM weight_entries WHERE id = ? AND user_id = ?", (int(cur.lastrowid), user_id)).fetchone()
        return _row_to_dict(row), True


def list_weight_entries(
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 120,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> dict[str, Any]:
    clauses = ["user_id = ?"]
    params: list[Any] = [user_id]
    if start_date:
        clauses.append("recorded_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("recorded_date <= ?")
        params.append(end_date)
    params.append(limit)
    with db_transaction(db_path) as conn:
        rows = [
            _row_to_dict(r)
            for r in conn.execute(
                f"SELECT * FROM weight_entries WHERE {' AND '.join(clauses)} ORDER BY recorded_date DESC, recorded_time DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
        ]

    chronological = list(reversed(rows))
    latest = rows[0] if rows else None
    change_kg = (
        round(float(rows[0]["weight_kg"]) - float(rows[-1]["weight_kg"]), 2)
        if len(rows) >= 2
        else None
    )
    today_d = date.today()
    week_cutoff = (today_d - timedelta(days=6)).isoformat()
    month_cutoff = (today_d - timedelta(days=29)).isoformat()
    weekly_points = [
        {"date": r["recorded_date"], "weight_kg": r["weight_kg"], "id": r["id"]}
        for r in chronological
        if r["recorded_date"] >= week_cutoff
    ]
    monthly_points = [
        {"date": r["recorded_date"], "weight_kg": r["weight_kg"], "id": r["id"]}
        for r in chronological
        if r["recorded_date"] >= month_cutoff
    ]
    return {
        "count": len(rows),
        "latest": latest,
        "change_kg": change_kg,
        "weekly_points": weekly_points,
        "monthly_points": monthly_points,
        "entries": rows,
        "disclaimer": "Personal weight logs are informational lifestyle records and do not constitute medical diagnosis.",
    }


def update_weight_entry(user_id: int, entry_id: int, updates: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any] | None:
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        existing = conn.execute("SELECT * FROM weight_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).fetchone()
        if existing is None:
            return None
        merged = _row_to_dict(existing)
        for k in ("recorded_date", "recorded_time", "weight_kg", "notes"):
            if k in updates and updates[k] is not None:
                merged[k] = updates[k]
        conn.execute(
            """
            UPDATE weight_entries SET recorded_date = ?, recorded_time = ?, weight_kg = ?, notes = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                merged["recorded_date"],
                merged["recorded_time"],
                round(float(merged["weight_kg"]), 2),
                (merged.get("notes") or "").strip(),
                now,
                entry_id,
                user_id,
            ),
        )
        row = conn.execute("SELECT * FROM weight_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).fetchone()
        return _row_to_dict(row)


def delete_weight_entry(user_id: int, entry_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    with db_transaction(db_path) as conn:
        cur = conn.execute("DELETE FROM weight_entries WHERE id = ? AND user_id = ?", (entry_id, user_id))
        return cur.rowcount > 0


def get_user_goals(user_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any]:
    with db_transaction(db_path) as conn:
        prof = _row_to_profile(
            conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (user_id,)).fetchone(),
            user_id,
        )
    has_suggestion = prof.get("estimated_daily_calories") is not None
    return {
        "custom_goals": {
            "calories_kcal": prof.get("daily_calorie_goal"),
            "protein_g": prof.get("protein_goal_g"),
            "carbs_g": prof.get("carbs_goal_g"),
            "fat_g": prof.get("fat_goal_g"),
            "water_ml": prof.get("daily_water_goal_ml"),
        },
        "suggested_estimates": {
            "calories_kcal": prof.get("estimated_daily_calories"),
            "protein_g": prof.get("suggested_protein_goal_g"),
            "carbs_g": prof.get("suggested_carbs_goal_g"),
            "fat_g": prof.get("suggested_fat_goal_g"),
            "note": "Calculated from your profile age, sex, height, weight, activity level, and goal (reference estimate only, not a medical prescription).",
        }
        if has_suggestion
        else None,
        "effective_goals": {
            "calories_kcal": prof.get("effective_daily_calorie_goal"),
            "protein_g": prof.get("effective_protein_goal_g"),
            "carbs_g": prof.get("effective_carbs_goal_g"),
            "fat_g": prof.get("effective_fat_goal_g"),
            "water_ml": prof.get("effective_water_goal_ml"),
        },
        "has_profile_suggestion": has_suggestion,
        "disclaimer": "Calculated calorie & macro suggestions are general lifestyle estimates only — never a medical prescription or clinical nutrition plan.",
    }


def update_user_goals(user_id: int, updates: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any]:
    apply_suggestions = bool(updates.pop("apply_suggestions", False))
    if apply_suggestions:
        cur = get_user_goals(user_id, db_path=db_path)
        sugg = cur.get("suggested_estimates")
        if sugg:
            updates.setdefault("daily_calorie_goal", sugg["calories_kcal"])
            updates.setdefault("protein_goal_g", sugg["protein_g"])
            updates.setdefault("carbs_goal_g", sugg["carbs_g"])
            updates.setdefault("fat_goal_g", sugg["fat_g"])
    if updates:
        upsert_health_profile(user_id, updates, db_path=db_path)
    return get_user_goals(user_id, db_path=db_path)


def add_favorite_food(user_id: int, data: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> tuple[dict[str, Any], bool]:
    source_type = data["source_type"]
    db_id = (data.get("database_record_id") or "").strip()
    barcode = (data.get("barcode") or "").strip()
    name = data["food_name"].strip()
    food_key = (data.get("food_key") or "").strip() or f"{source_type}:{barcode or db_id or name.lower()}"
    now = utc_now_iso()

    with db_transaction(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM favorite_foods WHERE user_id = ? AND food_key = ?",
            (user_id, food_key),
        ).fetchone()
        if existing is not None:
            return _row_to_dict(existing), False

        cur = conn.execute(
            """
            INSERT INTO favorite_foods (
                user_id, food_key, source_type, database_record_id, barcode,
                food_name, brand_or_region, food_category, basis,
                serving_quantity, serving_unit, nova_group,
                calories_kcal, protein_g, carbs_g, fat_g, fiber_g,
                sugars_g, sat_fat_g, sodium_mg, nutrition_source_type, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                food_key,
                source_type,
                db_id,
                barcode,
                name,
                (data.get("brand_or_region") or "").strip(),
                (data.get("food_category") or "").strip(),
                data.get("basis") or "per_100g",
                float(data.get("serving_quantity") or 100),
                data.get("serving_unit") or "g",
                data.get("nova_group"),
                data.get("calories_kcal"),
                data.get("protein_g"),
                data.get("carbs_g"),
                data.get("fat_g"),
                data.get("fiber_g"),
                data.get("sugars_g"),
                data.get("sat_fat_g"),
                data.get("sodium_mg"),
                data.get("nutrition_source_type") or "verified_database",
                now,
            ),
        )
        row = conn.execute("SELECT * FROM favorite_foods WHERE id = ? AND user_id = ?", (int(cur.lastrowid), user_id)).fetchone()
        return _row_to_dict(row), True


def list_favorite_foods(user_id: int, limit: int = 100, db_path: Path = DEFAULT_USER_DB_PATH) -> list[dict[str, Any]]:
    with db_transaction(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM favorite_foods WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [_row_to_dict(r) for r in rows]


def delete_favorite_food(user_id: int, fav_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    with db_transaction(db_path) as conn:
        cur = conn.execute("DELETE FROM favorite_foods WHERE id = ? AND user_id = ?", (fav_id, user_id))
        return cur.rowcount > 0


def _build_custom_food_key(name: str, brand: str = "", barcode: str = "") -> str:
    clean_bc = barcode.strip()
    if clean_bc:
        return f"bc:{clean_bc.lower()}"
    return f"nm:{name.strip().lower()}|{brand.strip().lower()}"


def create_custom_food(user_id: int, data: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> tuple[dict[str, Any], bool]:
    req_id = (data.get("client_request_id") or "").strip() or None
    name = data["food_name"].strip()
    brand = (data.get("brand") or "").strip()
    barcode = (data.get("barcode") or "").strip()
    food_key = _build_custom_food_key(name, brand, barcode)
    now = utc_now_iso()

    with db_transaction(db_path) as conn:
        if req_id:
            by_req = conn.execute(
                "SELECT * FROM custom_foods WHERE user_id = ? AND client_request_id = ?",
                (user_id, req_id),
            ).fetchone()
            if by_req is not None:
                return _row_to_dict(by_req), False

        by_key = conn.execute(
            "SELECT * FROM custom_foods WHERE user_id = ? AND food_key = ?",
            (user_id, food_key),
        ).fetchone()
        if by_key is not None:
            return _row_to_dict(by_key), False

        cur = conn.execute(
            """
            INSERT INTO custom_foods (
                user_id, client_request_id, food_key, food_name, brand,
                food_category, barcode, item_kind, serving_size, serving_unit,
                nutrition_basis, calories_kcal, protein_g, carbs_g, fat_g,
                fiber_g, sugars_g, sat_fat_g, sodium_mg, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                req_id,
                food_key,
                name,
                brand,
                (data.get("food_category") or "").strip() or ("Packaged Food" if data.get("item_kind") == "packaged_product" else "Custom Food"),
                barcode,
                data.get("item_kind") or "food",
                float(data.get("serving_size") or 100),
                data.get("serving_unit") or "g",
                data.get("nutrition_basis") or "per_portion",
                data.get("calories_kcal"),
                data.get("protein_g"),
                data.get("carbs_g"),
                data.get("fat_g"),
                data.get("fiber_g"),
                data.get("sugars_g"),
                data.get("sat_fat_g"),
                data.get("sodium_mg"),
                (data.get("notes") or "").strip(),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM custom_foods WHERE id = ? AND user_id = ?", (int(cur.lastrowid), user_id)).fetchone()
        return _row_to_dict(row), True


def list_custom_foods(user_id: int, q: str = "", limit: int = 100, db_path: Path = DEFAULT_USER_DB_PATH) -> list[dict[str, Any]]:
    clauses = ["user_id = ?"]
    params: list[Any] = [user_id]
    if q.strip():
        like = f"%{q.strip().lower()}%"
        clauses.append("(LOWER(food_name) LIKE ? OR LOWER(brand) LIKE ? OR barcode LIKE ?)")
        params.extend([like, like, like])
    params.append(limit)
    with db_transaction(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM custom_foods WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC, id DESC LIMIT ?",
            params,
        ).fetchall()
        return [_row_to_dict(r) for r in rows]


def update_custom_food(user_id: int, food_id: int, updates: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any] | None:
    now = utc_now_iso()
    editable = (
        "food_name", "brand", "food_category", "barcode", "item_kind",
        "serving_size", "serving_unit", "nutrition_basis",
        "calories_kcal", "protein_g", "carbs_g", "fat_g", "fiber_g",
        "sugars_g", "sat_fat_g", "sodium_mg", "notes",
    )
    with db_transaction(db_path) as conn:
        existing = conn.execute("SELECT * FROM custom_foods WHERE id = ? AND user_id = ?", (food_id, user_id)).fetchone()
        if existing is None:
            return None
        merged = _row_to_dict(existing)
        for k in editable:
            if k in updates:
                merged[k] = updates[k]
        new_key = _build_custom_food_key(merged["food_name"], merged.get("brand") or "", merged.get("barcode") or "")
        clash = conn.execute(
            "SELECT id FROM custom_foods WHERE user_id = ? AND food_key = ? AND id != ?",
            (user_id, new_key, food_id),
        ).fetchone()
        if clash is not None:
            raise ValueError("DUPLICATE_CUSTOM_FOOD")

        conn.execute(
            """
            UPDATE custom_foods SET
                food_key = ?, food_name = ?, brand = ?, food_category = ?, barcode = ?,
                item_kind = ?, serving_size = ?, serving_unit = ?, nutrition_basis = ?,
                calories_kcal = ?, protein_g = ?, carbs_g = ?, fat_g = ?, fiber_g = ?,
                sugars_g = ?, sat_fat_g = ?, sodium_mg = ?, notes = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                new_key,
                str(merged["food_name"]).strip(),
                (merged.get("brand") or "").strip(),
                (merged.get("food_category") or "").strip(),
                (merged.get("barcode") or "").strip(),
                merged.get("item_kind") or "food",
                float(merged["serving_size"]),
                merged["serving_unit"],
                merged.get("nutrition_basis") or "per_portion",
                merged.get("calories_kcal"),
                merged.get("protein_g"),
                merged.get("carbs_g"),
                merged.get("fat_g"),
                merged.get("fiber_g"),
                merged.get("sugars_g"),
                merged.get("sat_fat_g"),
                merged.get("sodium_mg"),
                (merged.get("notes") or "").strip(),
                now,
                food_id,
                user_id,
            ),
        )
        row = conn.execute("SELECT * FROM custom_foods WHERE id = ? AND user_id = ?", (food_id, user_id)).fetchone()
        return _row_to_dict(row)


def delete_custom_food(user_id: int, food_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    with db_transaction(db_path) as conn:
        cur = conn.execute("DELETE FROM custom_foods WHERE id = ? AND user_id = ?", (food_id, user_id))
        return cur.rowcount > 0


def compute_nutrition_report(
    user_id: int,
    period: str = "weekly",
    target_date_str: str | None = None,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> dict[str, Any]:
    target_d = date.fromisoformat(target_date_str) if target_date_str else date.today()
    days_count = 30 if period == "monthly" else 7
    start_d = target_d - timedelta(days=days_count - 1)
    start_iso = start_d.isoformat()
    end_iso = target_d.isoformat()

    with db_transaction(db_path) as conn:
        diary_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                """
                SELECT * FROM food_diary_entries
                WHERE user_id = ? AND consumed_date >= ? AND consumed_date <= ?
                ORDER BY consumed_date ASC, consumed_time ASC
                """,
                (user_id, start_iso, end_iso),
            ).fetchall()
        ]
        water_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM water_entries WHERE user_id = ? AND consumed_date >= ? AND consumed_date <= ?",
                (user_id, start_iso, end_iso),
            ).fetchall()
        ]
        weight_rows = [
            _row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM weight_entries WHERE user_id = ? AND recorded_date >= ? AND recorded_date <= ? ORDER BY recorded_date ASC, recorded_time ASC",
                (user_id, start_iso, end_iso),
            ).fetchall()
        ]

    day_map: dict[str, dict[str, Any]] = {}
    for offset in range(days_count - 1, -1, -1):
        d_iso = (target_d - timedelta(days=offset)).isoformat()
        day_map[d_iso] = {
            "date": d_iso,
            "calories_kcal": 0.0,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "water_ml": 0.0,
            "entry_count": 0,
        }

    totals = {"calories_kcal": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0, "fiber_g": 0.0}
    missing = {k: 0 for k in totals}
    freq_map: dict[str, dict[str, Any]] = {}

    for dr in diary_rows:
        d_iso = dr["consumed_date"]
        for k in totals:
            val = dr.get(k)
            if val is not None:
                totals[k] += float(val)
            else:
                missing[k] += 1
        if d_iso in day_map:
            b = day_map[d_iso]
            b["entry_count"] += 1
            b["calories_kcal"] = round(b["calories_kcal"] + float(dr["calories_kcal"] or 0.0), 1)
            b["protein_g"] = round(b["protein_g"] + float(dr["protein_g"] or 0.0), 1)
            b["carbs_g"] = round(b["carbs_g"] + float(dr["carbs_g"] or 0.0), 1)
            b["fat_g"] = round(b["fat_g"] + float(dr["fat_g"] or 0.0), 1)
            b["fiber_g"] = round(b["fiber_g"] + float(dr["fiber_g"] or 0.0), 1)

        fname = str(dr["food_name"]).strip()
        fkey = fname.lower()
        if fkey not in freq_map:
            freq_map[fkey] = {"food_name": fname, "log_count": 0, "total_calories_kcal": 0.0, "kcal_reports": 0}
        fm = freq_map[fkey]
        fm["log_count"] += 1
        if dr.get("calories_kcal") is not None:
            fm["total_calories_kcal"] += float(dr["calories_kcal"])
            fm["kcal_reports"] += 1

    water_days_set: set[str] = set()
    total_water_ml = 0.0
    for wr in water_rows:
        amt = float(wr["amount_ml"] or 0.0)
        total_water_ml += amt
        water_days_set.add(wr["consumed_date"])
        if wr["consumed_date"] in day_map:
            day_map[wr["consumed_date"]]["water_ml"] = round(day_map[wr["consumed_date"]]["water_ml"] + amt, 1)

    for k in totals:
        totals[k] = round(totals[k], 1)

    daily_series = list(day_map.values())
    logged_days = sum(1 for d in daily_series if d["entry_count"] > 0)
    divisor_logged = logged_days if logged_days > 0 else 0

    averages_per_logged_day = (
        {k: round(totals[k] / divisor_logged, 1) for k in totals}
        if divisor_logged > 0
        else None
    )
    averages_per_calendar_day = {k: round(totals[k] / days_count, 1) for k in totals}

    top_foods = sorted(
        [
            {
                "food_name": v["food_name"],
                "log_count": v["log_count"],
                "avg_calories_kcal": round(v["total_calories_kcal"] / v["kcal_reports"], 1)
                if v["kcal_reports"] > 0
                else None,
            }
            for v in freq_map.values()
        ],
        key=lambda x: (-x["log_count"], -(x["avg_calories_kcal"] or 0.0), x["food_name"]),
    )[:8]

    weight_trend = {
        "entry_count": len(weight_rows),
        "start_kg": weight_rows[0]["weight_kg"] if weight_rows else None,
        "end_kg": weight_rows[-1]["weight_kg"] if weight_rows else None,
        "change_kg": round(float(weight_rows[-1]["weight_kg"]) - float(weight_rows[0]["weight_kg"]), 2)
        if len(weight_rows) >= 2
        else None,
        "points": [{"date": w["recorded_date"], "weight_kg": w["weight_kg"]} for w in weight_rows],
    }

    return {
        "period": "monthly" if period == "monthly" else "weekly",
        "start_date": start_iso,
        "end_date": end_iso,
        "total_days": days_count,
        "logged_days": logged_days,
        "total_entries": len(diary_rows),
        "totals": totals,
        "averages_per_logged_day": averages_per_logged_day,
        "averages_per_calendar_day": averages_per_calendar_day,
        "water_summary": {
            "total_ml": round(total_water_ml, 1),
            "days_logged": len(water_days_set),
            "avg_per_water_day_ml": round(total_water_ml / len(water_days_set), 1) if water_days_set else None,
        },
        "weight_trend": weight_trend,
        "top_foods": top_foods,
        "daily_series": daily_series,
        "missing_nutrient_entries": missing,
        "disclaimer": "Reports reflect only actual logged entries in your account. Missing days or nutrients are excluded rather than estimated.",
    }
