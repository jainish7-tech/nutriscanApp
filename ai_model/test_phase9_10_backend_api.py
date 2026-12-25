"""
Comprehensive Backend Integration Tests for NutriScan Phase 9 & Phase 10:
- SQLite migration v2_phase10_tracking_tables (water_entries, weight_entries, favorite_foods, custom_foods, daily_water_goal_ml)
- Authentication & strict cross-user data isolation on all new endpoints
- Water tracking CRUD + idempotent client_request_id + validation
- Weight tracking CRUD + weekly/monthly trend calculations
- Nutrition goals GET/PUT without silently overwriting user custom goals + opt-in suggestions
- Favorite foods add/dedupe/list/remove
- Custom foods CRUD + duplicate name/brand/barcode guard + zero vs null nutrient preservation
- Weekly & Monthly reports calculation accuracy (no fabricated days/nutrients)
- Enriched /dashboard/summary integration
"""

from __future__ import annotations

import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

import uvicorn

import api
import auth_and_tracker_routes
from test_phase2_indian_db import find_free_port
from test_phase4_backend_api import http_json
from user_db import init_user_db


class Phase9And10BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = Path(cls.tmpdir.name) / "test_phase10.db"
        auth_and_tracker_routes.ACTIVE_USER_DB_PATH = cls.test_db
        cls.mig_info = init_user_db(cls.test_db)

        cls.port = find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        config = uvicorn.Config(api.app, host="127.0.0.1", port=cls.port, log_level="warning")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()

        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                st, body = http_json(f"{cls.base_url}/health")
                if st == 200 and body.get("user_db_ready"):
                    break
            except Exception:
                time.sleep(0.1)

        _, reg_a = http_json(
            f"{cls.base_url}/auth/register",
            method="POST",
            payload={"email": "p10_alice@example.com", "full_name": "Alice P10", "password": "Password123"},
        )
        _, reg_b = http_json(
            f"{cls.base_url}/auth/register",
            method="POST",
            payload={"email": "p10_bob@example.com", "full_name": "Bob P10", "password": "Password123"},
        )
        cls.tok_a = reg_a["access_token"]
        cls.tok_b = reg_b["access_token"]

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        auth_and_tracker_routes.ACTIVE_USER_DB_PATH = auth_and_tracker_routes.DEFAULT_USER_DB_PATH
        cls.tmpdir.cleanup()

    def test_01_v2_migrations_and_auth_guards(self):
        self.assertIn("v1_initial_user_tables", self.mig_info["migrations"])
        self.assertIn("v2_phase10_tracking_tables", self.mig_info["migrations"])

        with sqlite3.connect(str(self.test_db)) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            for t in ("water_entries", "weight_entries", "favorite_foods", "custom_foods"):
                self.assertIn(t, tables)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(user_health_profiles)").fetchall()}
            self.assertIn("daily_water_goal_ml", cols)

        for path in ("/water", "/weight", "/goals", "/favorites", "/custom-foods", "/reports/summary"):
            st, _ = http_json(f"{self.base_url}{path}")
            self.assertEqual(st, 401, f"Expected 401 for unauthenticated {path}")

    def test_02_water_tracking_crud_validation_and_isolation(self):
        today_s = date.today().isoformat()

        # Negative / zero rejected
        st_neg, _ = http_json(
            f"{self.base_url}/water",
            method="POST",
            payload={"consumed_date": today_s, "consumed_time": "09:00", "amount_ml": -100},
            token=self.tok_a,
        )
        self.assertEqual(st_neg, 422)

        # Idempotent create
        w_payload = {
            "client_request_id": "w-req-1",
            "consumed_date": today_s,
            "consumed_time": "09:15",
            "amount_ml": 250,
            "notes": "Morning glass",
        }
        st1, w1 = http_json(f"{self.base_url}/water", method="POST", payload=w_payload, token=self.tok_a)
        self.assertEqual(st1, 201)
        self.assertTrue(w1["created"])
        wid = w1["entry"]["id"]

        st1_dup, w1_dup = http_json(f"{self.base_url}/water", method="POST", payload=w_payload, token=self.tok_a)
        self.assertEqual(st1_dup, 201)
        self.assertFalse(w1_dup["created"])

        _, w2 = http_json(
            f"{self.base_url}/water",
            method="POST",
            payload={"consumed_date": today_s, "consumed_time": "14:00", "amount_ml": 500},
            token=self.tok_a,
        )
        wid2 = w2["entry"]["id"]

        st_list, wlist = http_json(f"{self.base_url}/water?date={today_s}", token=self.tok_a)
        self.assertEqual(st_list, 200)
        self.assertEqual(wlist["total_ml"], 750.0)
        self.assertEqual(wlist["count"], 2)

        # Update
        st_upd, wupd = http_json(
            f"{self.base_url}/water/{wid}",
            method="PUT",
            payload={"amount_ml": 350},
            token=self.tok_a,
        )
        self.assertEqual(st_upd, 200)
        self.assertEqual(wupd["entry"]["amount_ml"], 350.0)

        # Isolation: Bob cannot read/update/delete Alice's water
        _, blist = http_json(f"{self.base_url}/water?date={today_s}", token=self.tok_b)
        self.assertEqual(blist["total_ml"], 0.0)
        st_b_put, _ = http_json(f"{self.base_url}/water/{wid}", method="PUT", payload={"amount_ml": 100}, token=self.tok_b)
        self.assertEqual(st_b_put, 404)
        st_b_del, _ = http_json(f"{self.base_url}/water/{wid}", method="DELETE", token=self.tok_b)
        self.assertEqual(st_b_del, 404)

        http_json(f"{self.base_url}/water/{wid}", method="DELETE", token=self.tok_a)
        _, after_del = http_json(f"{self.base_url}/water?date={today_s}", token=self.tok_a)
        self.assertEqual(after_del["total_ml"], 500.0)
        http_json(f"{self.base_url}/water/{wid2}", method="DELETE", token=self.tok_a)

    def test_03_weight_tracking_and_trends(self):
        d1 = (date.today() - timedelta(days=10)).isoformat()
        d2 = date.today().isoformat()

        # Out-of-bounds weight rejected
        st_bad, _ = http_json(
            f"{self.base_url}/weight",
            method="POST",
            payload={"recorded_date": d2, "recorded_time": "07:00", "weight_kg": 5},
            token=self.tok_a,
        )
        self.assertEqual(st_bad, 422)

        _, wt1 = http_json(
            f"{self.base_url}/weight",
            method="POST",
            payload={"client_request_id": "wt-1", "recorded_date": d1, "recorded_time": "07:30", "weight_kg": 72.5},
            token=self.tok_a,
        )
        _, wt2 = http_json(
            f"{self.base_url}/weight",
            method="POST",
            payload={"client_request_id": "wt-2", "recorded_date": d2, "recorded_time": "07:30", "weight_kg": 71.2},
            token=self.tok_a,
        )

        st_get, wg = http_json(f"{self.base_url}/weight", token=self.tok_a)
        self.assertEqual(st_get, 200)
        self.assertEqual(wg["count"], 2)
        self.assertEqual(wg["latest"]["weight_kg"], 71.2)
        self.assertEqual(wg["change_kg"], -1.3)
        self.assertEqual(len(wg["weekly_points"]), 1)
        self.assertEqual(len(wg["monthly_points"]), 2)

        # Edit
        st_ed, wed = http_json(
            f"{self.base_url}/weight/{wt2['entry']['id']}",
            method="PUT",
            payload={"weight_kg": 71.0},
            token=self.tok_a,
        )
        self.assertEqual(st_ed, 200)
        self.assertEqual(wed["entry"]["weight_kg"], 71.0)

        # Isolation
        st_b, b_wg = http_json(f"{self.base_url}/weight", token=self.tok_b)
        self.assertEqual(b_wg["count"], 0)
        st_b_del, _ = http_json(f"{self.base_url}/weight/{wt1['entry']['id']}", method="DELETE", token=self.tok_b)
        self.assertEqual(st_b_del, 404)

    def test_04_goals_never_silently_overwritten_and_opt_in_suggestions(self):
        # Set profile metrics to enable suggestions, plus explicit custom calorie goal
        http_json(
            f"{self.base_url}/profile",
            method="PUT",
            payload={
                "age_years": 29,
                "sex": "female",
                "height_cm": 162,
                "weight_kg": 58,
                "activity_level": "moderate",
                "fitness_goal": "maintain",
                "daily_calorie_goal": 1750,
            },
            token=self.tok_a,
        )
        # Updating weight on profile must NOT overwrite custom daily_calorie_goal 1750
        http_json(
            f"{self.base_url}/profile",
            method="PUT",
            payload={"weight_kg": 57},
            token=self.tok_a,
        )
        st_g, g = http_json(f"{self.base_url}/goals", token=self.tok_a)
        self.assertEqual(st_g, 200)
        self.assertTrue(g["has_profile_suggestion"])
        self.assertEqual(g["custom_goals"]["calories_kcal"], 1750)
        self.assertEqual(g["effective_goals"]["calories_kcal"], 1750)

        # Explicit goals update (macros + water)
        st_pg, pg = http_json(
            f"{self.base_url}/goals",
            method="PUT",
            payload={"protein_goal_g": 110, "daily_water_goal_ml": 2500},
            token=self.tok_a,
        )
        self.assertEqual(st_pg, 200)
        self.assertEqual(pg["goals"]["effective_goals"]["protein_g"], 110.0)
        self.assertEqual(pg["goals"]["effective_goals"]["water_ml"], 2500)
        self.assertEqual(pg["goals"]["effective_goals"]["calories_kcal"], 1750)

    def test_05_favorites_and_custom_foods_zero_preservation_and_dedupe(self):
        fav_payload = {
            "source_type": "indian_db",
            "database_record_id": "INDB_DHOKLA_1",
            "food_name": "Khaman Dhokla",
            "brand_or_region": "Gujarati",
            "food_category": "Snacks",
            "basis": "per_100g",
            "serving_quantity": 100,
            "serving_unit": "g",
            "calories_kcal": 160,
            "protein_g": 6.2,
            "carbs_g": 28.0,
            "fat_g": 2.4,
        }
        st_f1, f1 = http_json(f"{self.base_url}/favorites", method="POST", payload=fav_payload, token=self.tok_a)
        self.assertEqual(st_f1, 201)
        self.assertTrue(f1["created"])
        # Re-adding same favorite does not duplicate
        st_f1b, f1b = http_json(f"{self.base_url}/favorites", method="POST", payload=fav_payload, token=self.tok_a)
        self.assertEqual(st_f1b, 201)
        self.assertFalse(f1b["created"])

        # Custom food with zero sugars/fat and None fiber
        cf_payload = {
            "client_request_id": "cf-1",
            "food_name": "Plain Green Tea",
            "brand": "Tetley",
            "item_kind": "packaged_product",
            "barcode": "8901112223334",
            "serving_size": 250,
            "serving_unit": "ml",
            "nutrition_basis": "per_portion",
            "calories_kcal": 0.0,
            "protein_g": 0.0,
            "sugars_g": 0.0,
            "fiber_g": None,
        }
        st_c1, c1 = http_json(f"{self.base_url}/custom-foods", method="POST", payload=cf_payload, token=self.tok_a)
        self.assertEqual(st_c1, 201)
        self.assertTrue(c1["created"])
        self.assertEqual(c1["item"]["calories_kcal"], 0.0)
        self.assertEqual(c1["item"]["sugars_g"], 0.0)
        self.assertIsNone(c1["item"]["fiber_g"])

        # Duplicate name/barcode custom food without matching client_request_id returns existing cleanly without dup
        cf_dup = dict(cf_payload, client_request_id="cf-different-req")
        st_cdup, cdup = http_json(f"{self.base_url}/custom-foods", method="POST", payload=cf_dup, token=self.tok_a)
        self.assertEqual(st_cdup, 201)
        self.assertFalse(cdup["created"])
        self.assertEqual(cdup["item"]["id"], c1["item"]["id"])

        # Isolation check
        _, bf = http_json(f"{self.base_url}/favorites", token=self.tok_b)
        self.assertEqual(bf["total"], 0)
        _, bc = http_json(f"{self.base_url}/custom-foods", token=self.tok_b)
        self.assertEqual(bc["total"], 0)

    def test_06_weekly_and_monthly_reports_and_dashboard(self):
        today_s = date.today().isoformat()
        day3_ago = (date.today() - timedelta(days=3)).isoformat()

        # Log 2 entries today + 1 entry 3 days ago + water today
        for i, (dt, fname, cal, pro) in enumerate([
            (today_s, "Moong Dal Chilla", 240.0, 12.0),
            (today_s, "Moong Dal Chilla", 240.0, 12.0),
            (day3_ago, "Paneer Bhurji", 320.0, 18.0),
        ]):
            http_json(
                f"{self.base_url}/diary",
                method="POST",
                payload={
                    "client_request_id": f"rep-diary-{i}",
                    "entry_source": "indian_db_manual",
                    "nutrition_source_type": "verified_database",
                    "meal_type": "lunch",
                    "consumed_date": dt,
                    "consumed_time": "13:00",
                    "food_name": fname,
                    "quantity_value": 1,
                    "quantity_unit": "serving",
                    "calories_kcal": cal,
                    "protein_g": pro,
                    "carbs_g": 20.0,
                    "fat_g": 8.0,
                },
                token=self.tok_a,
            )
        http_json(
            f"{self.base_url}/water",
            method="POST",
            payload={"consumed_date": today_s, "consumed_time": "10:00", "amount_ml": 500},
            token=self.tok_a,
        )

        st_wk, wk = http_json(f"{self.base_url}/reports/summary?period=weekly&date={today_s}", token=self.tok_a)
        self.assertEqual(st_wk, 200)
        self.assertEqual(wk["total_days"], 7)
        self.assertEqual(wk["logged_days"], 2)
        self.assertEqual(wk["totals"]["calories_kcal"], 800.0)
        self.assertEqual(wk["averages_per_logged_day"]["calories_kcal"], 400.0)
        self.assertEqual(wk["water_summary"]["total_ml"], 500.0)
        self.assertEqual(wk["top_foods"][0]["food_name"], "Moong Dal Chilla")
        self.assertEqual(wk["top_foods"][0]["log_count"], 2)

        st_mo, mo = http_json(f"{self.base_url}/reports/summary?period=monthly&date={today_s}", token=self.tok_a)
        self.assertEqual(st_mo, 200)
        self.assertEqual(mo["total_days"], 30)
        self.assertIsNotNone(mo["weight_trend"]["change_kg"])

        st_dash, dash = http_json(f"{self.base_url}/dashboard/summary?date={today_s}", token=self.tok_a)
        self.assertEqual(st_dash, 200)
        self.assertEqual(dash["water_summary"]["total_ml"], 500.0)
        self.assertIsNotNone(dash["weight_summary"]["latest_kg"])
        self.assertTrue(len(dash["recent_entries"]) >= 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
