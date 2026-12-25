"""
Comprehensive Backend Integration & Security Tests for NutriScan Phases 4.2 - 6:
- Database migration & separation (`nutriscan_users_v1.db` isolated from nutrition DB & image dataset)
- Password hashing (scrypt + salt, never plaintext)
- Registration, duplicate email block, login, logout, password change
- Protected endpoints & strict cross-user data isolation (User A cannot see/edit/delete User B records)
- Food diary CRUD, idempotent client_request_id deduplication, user_corrected tracking
- Scan history & unconfirmed image prediction rejection
- Dashboard calculations (macros, meals, 7-day trend, non-fabricated missing nutrients)
- Existing /predict (NOVA) & /indian-foods/search preservation
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import uvicorn

import api
import auth_and_tracker_routes
from test_phase2_indian_db import find_free_port
from user_db import init_user_db


_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(url: str, method: str = "GET", payload: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _NO_PROXY_OPENER.open(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"detail": body}
        return err.code, parsed


class Phase4BackendIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = Path(cls.tmpdir.name) / "test_users_v1.db"
        auth_and_tracker_routes.ACTIVE_USER_DB_PATH = cls.test_db
        init_user_db(cls.test_db)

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

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        auth_and_tracker_routes.ACTIVE_USER_DB_PATH = auth_and_tracker_routes.DEFAULT_USER_DB_PATH
        cls.tmpdir.cleanup()

    def test_01_existing_nova_and_indian_endpoints_preserved(self):
        st_h, health_body = http_json(f"{self.base_url}/health")
        self.assertEqual(st_h, 200)
        self.assertTrue(health_body["model_loaded"])
        self.assertTrue(health_body["indian_food_db_loaded"])
        self.assertEqual(health_body["indian_food_records"], 8768)

        st_p, nova_body = http_json(f"{self.base_url}/predict", method="POST", payload={"ingredients": "Sugar, Palm oil, Emulsifier E322"})
        self.assertEqual(st_p, 200)
        self.assertIn(nova_body["nova_group"], (1, 2, 3, 4))

        st_i, food_body = http_json(f"{self.base_url}/indian-foods/search?q=Dhokla&limit=5")
        self.assertEqual(st_i, 200)
        self.assertGreater(food_body["total"], 0)

    def test_02_migrations_and_auth_lifecycle(self):
        # Unauthenticated requests to protected endpoints must fail 401
        st_unauth, _ = http_json(f"{self.base_url}/profile")
        self.assertEqual(st_unauth, 401)
        st_unauth_d, _ = http_json(f"{self.base_url}/diary")
        self.assertEqual(st_unauth_d, 401)

        # Weak password fails validation (422)
        st_weak, _ = http_json(f"{self.base_url}/auth/register", method="POST", payload={"email": "alice@example.com", "full_name": "Alice", "password": "short"})
        self.assertEqual(st_weak, 422)

        # Register User A cleanly
        st_reg, reg_a = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "Alice@Example.com", "full_name": "Alice Sharma", "password": "Password123"},
        )
        self.assertEqual(st_reg, 201)
        self.assertIn("access_token", reg_a)
        self.assertEqual(reg_a["user"]["email"], "alice@example.com")
        self.assertNotIn("password_hash", json.dumps(reg_a))

        # Password stored salted scrypt, NEVER plain text
        with sqlite3.connect(str(self.test_db)) as conn:
            pw_hash = conn.execute("SELECT password_hash FROM users WHERE email='alice@example.com'").fetchone()[0]
            migs = [r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()]
        self.assertTrue(pw_hash.startswith("scrypt$"))
        self.assertNotIn("Password123", pw_hash)
        self.assertIn("v1_initial_user_tables", migs)

        # Duplicate email rejected (409)
        st_dup, _ = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "alice@example.com", "full_name": "Alice Two", "password": "Password123"},
        )
        self.assertEqual(st_dup, 409)

        # Wrong password rejected (401)
        st_bad, _ = http_json(
            f"{self.base_url}/auth/login",
            method="POST",
            payload={"email": "alice@example.com", "password": "WrongPassword1"},
        )
        self.assertEqual(st_bad, 401)

        # Login succeeds
        st_log, log_a = http_json(
            f"{self.base_url}/auth/login",
            method="POST",
            payload={"email": "alice@example.com", "password": "Password123"},
        )
        self.assertEqual(st_log, 200)
        tok_a = log_a["access_token"]

        # Logout revokes token
        st_out, _ = http_json(f"{self.base_url}/auth/logout", method="POST", token=reg_a["access_token"])
        self.assertEqual(st_out, 200)
        st_after_out, _ = http_json(f"{self.base_url}/auth/me", token=reg_a["access_token"])
        self.assertEqual(st_after_out, 401)

        # Change password with tok_a succeeds and works on re-login
        st_cpw, _ = http_json(
            f"{self.base_url}/auth/change-password",
            method="POST",
            payload={"current_password": "Password123", "new_password": "NewPassword99"},
            token=tok_a,
        )
        self.assertEqual(st_cpw, 200)
        st_relog, _ = http_json(
            f"{self.base_url}/auth/login",
            method="POST",
            payload={"email": "alice@example.com", "password": "NewPassword99"},
        )
        self.assertEqual(st_relog, 200)

    def test_03_profile_diary_history_dashboard_and_user_isolation(self):
        _, reg_a = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "bob@example.com", "full_name": "Bob Patel", "password": "BobPassword1"},
        )
        _, reg_b = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "carol@example.com", "full_name": "Carol Rao", "password": "CarolPassword1"},
        )
        tok_a = reg_a["access_token"]
        tok_b = reg_b["access_token"]

        # Profile update computes BMI & calorie estimate
        st_p, prof_res = http_json(
            f"{self.base_url}/profile",
            method="PUT",
            payload={
                "age_years": 28,
                "sex": "male",
                "height_cm": 175.0,
                "weight_kg": 70.0,
                "activity_level": "moderate",
                "dietary_preference": "vegetarian",
                "fitness_goal": "maintain",
                "allergies": "Peanuts",
            },
            token=tok_a,
        )
        self.assertEqual(st_p, 200)
        self.assertEqual(prof_res["profile"]["bmi"], 22.9)
        self.assertIsNotNone(prof_res["profile"]["estimated_daily_calories"])
        self.assertIn("not a medical diagnosis", prof_res["profile"]["disclaimer"].lower())

        today_s = date.today().isoformat()
        yest_s = (date.today() - timedelta(days=1)).isoformat()

        # Idempotent diary insert
        diary_payload = {
            "client_request_id": "req-diary-001",
            "entry_source": "indian_db_manual",
            "nutrition_source_type": "verified_database",
            "meal_type": "lunch",
            "consumed_date": today_s,
            "consumed_time": "13:15",
            "food_name": "Dal Tadka",
            "brand_or_region": "North Indian",
            "food_category": "Dal & Legumes",
            "database_record_id": "INDB_TEST_01",
            "quantity_value": 250,
            "quantity_unit": "g",
            "grams_equivalent": 250,
            "calories_kcal": 310.0,
            "protein_g": 14.5,
            "carbs_g": 42.0,
            "fat_g": 9.0,
            "fiber_g": None,  # missing nutrient stays None -> never fabricated
        }
        st_d1, d1 = http_json(f"{self.base_url}/diary", method="POST", payload=diary_payload, token=tok_a)
        self.assertEqual(st_d1, 201)
        self.assertTrue(d1["created"])
        entry_id = d1["entry"]["id"]

        # Replaying same client_request_id returns existing entry without duplicate insert
        st_d1_dup, d1_dup = http_json(f"{self.base_url}/diary", method="POST", payload=diary_payload, token=tok_a)
        self.assertEqual(st_d1_dup, 201)
        self.assertFalse(d1_dup["created"])
        self.assertEqual(d1_dup["entry"]["id"], entry_id)

        # Add yesterday scanned item
        _, d2 = http_json(
            f"{self.base_url}/diary",
            method="POST",
            payload={
                "client_request_id": "req-diary-002",
                "entry_source": "barcode_scan",
                "nutrition_source_type": "open_food_facts",
                "meal_type": "snacks",
                "consumed_date": yest_s,
                "consumed_time": "17:00",
                "food_name": "Parle-G",
                "barcode": "8901719134845",
                "nova_group": 4,
                "quantity_value": 30,
                "quantity_unit": "g",
                "calories_kcal": 134.4,
                "protein_g": 2.1,
                "carbs_g": 23.0,
                "fat_g": 3.8,
            },
            token=tok_a,
        )
        scan_diary_id = d2["entry"]["id"]

        # Editing scanned item's food_name auto-marks entry_source = user_corrected
        st_upd, upd = http_json(
            f"{self.base_url}/diary/{scan_diary_id}",
            method="PUT",
            payload={"food_name": "Parle-G Gold", "quantity_value": 40, "calories_kcal": 179.2},
            token=tok_a,
        )
        self.assertEqual(st_upd, 200)
        self.assertEqual(upd["entry"]["entry_source"], "user_corrected")

        # User B MUST NOT see, edit, or delete User A's entries or history
        _, b_diary = http_json(f"{self.base_url}/diary", token=tok_b)
        self.assertEqual(b_diary["total"], 0)
        st_b_put, _ = http_json(f"{self.base_url}/diary/{entry_id}", method="PUT", payload={"calories_kcal": 999}, token=tok_b)
        self.assertEqual(st_b_put, 404)
        st_b_del, _ = http_json(f"{self.base_url}/diary/{entry_id}", method="DELETE", token=tok_b)
        self.assertEqual(st_b_del, 404)

        # Scan history: unconfirmed image_recognition_preview claiming confirmed without name rejected
        st_bad_img, _ = http_json(
            f"{self.base_url}/history",
            method="POST",
            payload={
                "scan_type": "image_recognition_preview",
                "scanned_food_name": "unknown",
                "predicted_label": "dabeli",
                "confirmed_food_name": "",
                "confirmation_status": "confirmed",
            },
            token=tok_a,
        )
        self.assertEqual(st_bad_img, 400)

        # Valid barcode scan history record
        st_hist, hist = http_json(
            f"{self.base_url}/history",
            method="POST",
            payload={
                "client_request_id": "req-hist-001",
                "scan_type": "barcode",
                "barcode": "8901719134845",
                "scanned_food_name": "Parle-G",
                "confirmed_food_name": "Parle-G Gold",
                "confirmation_status": "corrected",
                "nova_group": 4,
                "food_category": "Biscuits",
                "quantity_value": 40,
                "quantity_unit": "g",
                "calories_kcal": 179.2,
                "diary_entry_id": scan_diary_id,
            },
            token=tok_a,
        )
        self.assertEqual(st_hist, 201)
        st_hist_b, hist_b = http_json(f"{self.base_url}/history", token=tok_b)
        self.assertEqual(st_hist_b, 200)
        self.assertEqual(hist_b["total"], 0)

        # Dashboard summary matches User A's logged values accurately
        st_dash, dash = http_json(f"{self.base_url}/dashboard/summary?date={today_s}", token=tok_a)
        self.assertEqual(st_dash, 200)
        self.assertEqual(dash["totals"]["calories_kcal"], 310.0)
        self.assertEqual(dash["missing_nutrient_entries"]["fiber_g"], 1)
        self.assertEqual(dash["meals"]["lunch"]["entry_count"], 1)
        self.assertEqual(dash["weekly_active_days"], 2)
        self.assertEqual(len(dash["weekly_days"]), 7)

        # Custom packaged product entry (user_entered_estimate with brand, barcode, 0 calories allowed, missing nutrients kept None)
        st_cust, cust = http_json(
            f"{self.base_url}/diary",
            method="POST",
            payload={
                "client_request_id": "req-custom-pkg-001",
                "entry_source": "custom_manual",
                "nutrition_source_type": "user_entered_estimate",
                "meal_type": "snacks",
                "consumed_date": today_s,
                "consumed_time": "16:30",
                "food_name": "Zero Sugar Herbal Soda",
                "brand_or_region": "Local Brand",
                "food_category": "Packaged Food",
                "barcode": "8909998887771",
                "quantity_value": 250,
                "quantity_unit": "ml",
                "grams_equivalent": 250,
                "calories_kcal": 0.0,
                "protein_g": 0.0,
                "carbs_g": None,
                "sugars_g": 0.0,
                "sodium_mg": 45.0,
            },
            token=tok_a,
        )
        self.assertEqual(st_cust, 201)
        cust_id = cust["entry"]["id"]
        self.assertEqual(cust["entry"]["entry_source"], "custom_manual")
        self.assertEqual(cust["entry"]["nutrition_source_type"], "user_entered_estimate")
        self.assertEqual(cust["entry"]["barcode"], "8909998887771")
        self.assertEqual(cust["entry"]["calories_kcal"], 0.0)
        self.assertIsNone(cust["entry"]["carbs_g"])
        self.assertEqual(cust["entry"]["sodium_mg"], 45.0)
        http_json(f"{self.base_url}/diary/{cust_id}", method="DELETE", token=tok_a)

        # Delete entry updates dashboard to 0
        st_del, _ = http_json(f"{self.base_url}/diary/{entry_id}", method="DELETE", token=tok_a)
        self.assertEqual(st_del, 200)
        _, dash_after = http_json(f"{self.base_url}/dashboard/summary?date={today_s}", token=tok_a)
        self.assertEqual(dash_after["totals"]["calories_kcal"], 0.0)
        self.assertEqual(dash_after["entry_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
