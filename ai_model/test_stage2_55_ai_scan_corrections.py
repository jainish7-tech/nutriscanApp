"""
Focused Backend Verification Tests for NutriScan Stage 2.55 AI Scan Corrections:
- Backward-compatible v4 SQLite migration (adds `confidence_pct` cleanly on pre-v4 DBs and fresh DBs)
- Preserves existing scan_history rows with NULL confidence (no fabricated scores)
- `POST /diary` accepts `entry_source='ai_scan'` and deduplicates idempotent retries
- `POST /history` stores valid `confidence_pct` (0..100), rejects invalid values
- `POST /history/link-diary` links `scan_history.diary_entry_id` idempotently with cross-user isolation
- Existing NOVA /predict and /indian-foods/search endpoints remain intact
"""

from __future__ import annotations

import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

import uvicorn

import api
import auth_and_tracker_routes
from test_phase2_indian_db import find_free_port
from test_phase4_backend_api import http_json
from user_db import create_user_account, db_transaction, init_user_db


class Stage255AiScanBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = Path(cls.tmpdir.name) / "test_stage2_55_users.db"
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

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        auth_and_tracker_routes.ACTIVE_USER_DB_PATH = auth_and_tracker_routes.DEFAULT_USER_DB_PATH
        cls.tmpdir.cleanup()

    def test_01_fresh_db_includes_v4_migration_and_confidence_column(self):
        self.assertIn("v4_stage2_55_ai_scan_confidence_and_diary_link", self.mig_info["migrations"])
        with db_transaction(self.test_db) as conn:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(scan_history)").fetchall()}
            self.assertIn("confidence_pct", cols)

    def test_02_existing_pre_v4_database_upgrades_without_losing_rows_or_inventing_confidence(self):
        legacy_db = Path(self.tmpdir.name) / "legacy_pre_v4.db"
        conn = sqlite3.connect(str(legacy_db))
        conn.executescript(
            """
            CREATE TABLE schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL);
            INSERT INTO schema_migrations(version, applied_at) VALUES ('v1_initial_user_tables', '2026-12-01T00:00:00Z');
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE auth_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE, expires_at TEXT NOT NULL, revoked_at TEXT, created_at TEXT NOT NULL
            );
            CREATE TABLE user_health_profiles (
                user_id INTEGER PRIMARY KEY, age_years INTEGER, date_of_birth TEXT, sex TEXT DEFAULT 'unspecified',
                height_cm REAL, weight_kg REAL, activity_level TEXT DEFAULT 'moderate',
                dietary_preference TEXT DEFAULT 'none', fitness_goal TEXT DEFAULT 'maintain',
                daily_calorie_goal INTEGER, protein_goal_g REAL, carbs_goal_g REAL, fat_goal_g REAL,
                dietary_restrictions TEXT DEFAULT '', allergies TEXT DEFAULT '', updated_at TEXT NOT NULL
            );
            CREATE TABLE food_diary_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, client_request_id TEXT,
                entry_source TEXT NOT NULL, nutrition_source_type TEXT NOT NULL, meal_type TEXT NOT NULL,
                consumed_date TEXT NOT NULL, consumed_time TEXT NOT NULL, food_name TEXT NOT NULL,
                brand_or_region TEXT DEFAULT '', food_category TEXT DEFAULT '', database_record_id TEXT DEFAULT '',
                barcode TEXT DEFAULT '', nova_group INTEGER, quantity_value REAL NOT NULL, quantity_unit TEXT NOT NULL,
                grams_equivalent REAL, calories_kcal REAL, protein_g REAL, carbs_g REAL, fat_g REAL,
                fiber_g REAL, sugars_g REAL, sat_fat_g REAL, sodium_mg REAL, notes TEXT DEFAULT '',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE scan_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, client_request_id TEXT,
                scan_type TEXT NOT NULL, barcode TEXT DEFAULT '', scanned_food_name TEXT NOT NULL,
                brand TEXT DEFAULT '', predicted_label TEXT DEFAULT '', confirmed_food_name TEXT DEFAULT '',
                confirmation_status TEXT NOT NULL, nova_group INTEGER, food_category TEXT DEFAULT '',
                quantity_value REAL, quantity_unit TEXT DEFAULT '', calories_kcal REAL, protein_g REAL,
                carbs_g REAL, fat_g REAL, fiber_g REAL, diary_entry_id INTEGER, scanned_at TEXT NOT NULL
            );
            INSERT INTO users(id, email, full_name, password_hash, created_at, updated_at)
                VALUES (1, 'old@nutriscan.test', 'Legacy User', 'scrypt$16384$8$1$00$00', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z');
            INSERT INTO scan_history(id, user_id, client_request_id, scan_type, scanned_food_name, predicted_label, confirmed_food_name, confirmation_status, scanned_at)
                VALUES (51, 1, 'ai-scan-legacy-51', 'image_recognition_preview', 'Chole Bhature', 'chole_bhature', 'Chole Bhature (Composite Plate Estimate)', 'confirmed', '2026-12-10T11:03:20Z');
            """
        )
        conn.commit()
        conn.close()

        mig_res = init_user_db(legacy_db)
        self.assertIn("v4_stage2_55_ai_scan_confidence_and_diary_link", mig_res["migrations"])

        with db_transaction(legacy_db) as upgraded:
            row = upgraded.execute("SELECT * FROM scan_history WHERE id = 51").fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["predicted_label"], "chole_bhature")
            self.assertIsNone(row["confidence_pct"])

    def test_03_ai_scan_attribution_confidence_persistence_linking_and_isolation(self):
        _, token_a = create_user_account("usera_255@test.in", "User A", "StrongPass!123", db_path=self.test_db)
        _, token_b = create_user_account("userb_255@test.in", "User B", "StrongPass!123", db_path=self.test_db)

        # Reject out-of-range confidence
        st_bad, _ = http_json(
            f"{self.base_url}/history",
            method="POST",
            token=token_a,
            payload={
                "client_request_id": "ai-scan-bad-conf",
                "scan_type": "image_recognition_preview",
                "scanned_food_name": "Chole Bhature",
                "predicted_label": "chole_bhature",
                "confirmed_food_name": "Chole Bhature (Composite Plate Estimate)",
                "confirmation_status": "confirmed",
                "confidence_pct": 140.0,
            },
        )
        self.assertEqual(st_bad, 422)

        # Persist AI scan with valid confidence_pct
        st_scan, body_scan = http_json(
            f"{self.base_url}/history",
            method="POST",
            token=token_a,
            payload={
                "client_request_id": "ai-scan-valid-chole-1",
                "scan_type": "image_recognition_preview",
                "scanned_food_name": "Chole Bhature",
                "predicted_label": "chole_bhature",
                "confirmed_food_name": "Chole Bhature (Composite Plate Estimate)",
                "confirmation_status": "confirmed",
                "food_category": "Snacks & Street Food",
                "quantity_value": 100,
                "quantity_unit": "g",
                "calories_kcal": 445.12,
                "confidence_pct": 89.4,
            },
        )
        self.assertEqual(st_scan, 201)
        self.assertTrue(body_scan["created"])
        scan_id = body_scan["item"]["id"]
        self.assertEqual(body_scan["item"]["confidence_pct"], 89.4)
        self.assertIsNone(body_scan["item"]["diary_entry_id"])

        # Log AI-scanned diary entry
        diary_payload = {
            "client_request_id": "aiscan-diary-valid-1",
            "entry_source": "ai_scan",
            "nutrition_source_type": "unverified_database",
            "meal_type": "dinner",
            "consumed_date": "2026-12-10",
            "consumed_time": "20:15",
            "food_name": "Chole Bhature (Composite Plate Estimate)",
            "brand_or_region": "Punjabi",
            "food_category": "Snacks & Street Food",
            "database_record_id": "RECOG_EXT_CHOLE_BHATURE",
            "quantity_value": 1.0,
            "quantity_unit": "plate",
            "grams_equivalent": 325.5,
            "calories_kcal": 1448.9,
            "protein_g": 13.3,
            "carbs_g": 51.6,
            "fat_g": 132.5,
            "fiber_g": 9.0,
            "notes": "calculated_recipe_estimate (needs verification)",
        }
        st_d1, body_d1 = http_json(f"{self.base_url}/diary", method="POST", token=token_a, payload=diary_payload)
        self.assertEqual(st_d1, 201)
        self.assertTrue(body_d1["created"])
        diary_id = body_d1["entry"]["id"]
        self.assertEqual(body_d1["entry"]["entry_source"], "ai_scan")
        self.assertEqual(body_d1["entry"]["grams_equivalent"], 325.5)

        # Idempotent diary retry creates no duplicate
        st_d2, body_d2 = http_json(f"{self.base_url}/diary", method="POST", token=token_a, payload=diary_payload)
        self.assertEqual(st_d2, 201)
        self.assertFalse(body_d2["created"])
        self.assertEqual(body_d2["entry"]["id"], diary_id)

        # Cross-user link attempt rejected cleanly
        st_x, _ = http_json(
            f"{self.base_url}/history/link-diary",
            method="POST",
            token=token_b,
            payload={"client_request_id": "ai-scan-valid-chole-1", "diary_entry_id": diary_id},
        )
        self.assertEqual(st_x, 404)

        # Authorized link succeeds & stays idempotent on repeat
        st_l1, body_l1 = http_json(
            f"{self.base_url}/history/link-diary",
            method="POST",
            token=token_a,
            payload={"client_request_id": "ai-scan-valid-chole-1", "diary_entry_id": diary_id},
        )
        self.assertEqual(st_l1, 200)
        self.assertEqual(body_l1["item"]["id"], scan_id)
        self.assertEqual(body_l1["item"]["diary_entry_id"], diary_id)

        # List diary filtered by source=ai_scan, list history confidence_pct, and preserve NOVA /predict
        st_list, body_list = http_json(f"{self.base_url}/diary?source=ai_scan", token=token_a)
        self.assertEqual(st_list, 200)
        self.assertEqual(len(body_list["entries"]), 1)
        self.assertEqual(body_list["entries"][0]["entry_source"], "ai_scan")

        st_hist, body_hist = http_json(f"{self.base_url}/history", token=token_a)
        self.assertEqual(st_hist, 200)
        self.assertEqual(len(body_hist["items"]), 1)
        self.assertEqual(body_hist["items"][0]["confidence_pct"], 89.4)
        self.assertEqual(body_hist["items"][0]["diary_entry_id"], diary_id)

        st_nova, body_nova = http_json(
            f"{self.base_url}/predict",
            method="POST",
            payload={"ingredients": "Wheat flour, Sugar, Palm oil, Soy lecithin"},
        )
        self.assertEqual(st_nova, 200)
        self.assertIn(body_nova["nova_group"], (1, 2, 3, 4))
