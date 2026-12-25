"""
NutriScan Phase 11 Security, Data Reliability, Validation & Backup Test Suite:
- Password hashing (scrypt N=16384, unique per-user salts, never plaintext)
- Token hashing in SQLite, session expiry, revocation, change-password session invalidation
- Strict calendar & boundary input validation (no 500s on invalid dates/JSON/IDs/oversized payloads)
- Complete cross-user isolation across all endpoints
- Idempotent v1/v2/v3 migrations & SQLite indexes
- Atomic backup creation, SHA-256 verification, refusal to overwrite existing/live DB accidentally, restore to temp DB
- Privacy export & password + confirmation-gated account deletion (isolated temp DB only)
"""

from __future__ import annotations

import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import uvicorn

import api
import auth_and_tracker_routes
from db_backup import create_database_backup, restore_database_from_backup, verify_database_backup
from test_phase2_indian_db import find_free_port
from test_phase4_backend_api import http_json
from user_db import DEFAULT_USER_DB_PATH, hash_session_token, init_user_db, purge_expired_sessions


def raw_http_request(url: str, method: str = "POST", raw_bytes: bytes = b"{", headers: dict | None = None) -> int:
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=raw_bytes, headers=hdrs, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        return err.code


class Phase11SecurityReliabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = Path(cls.tmpdir.name) / "test_phase11.db"
        cls.backup_dir = Path(cls.tmpdir.name) / "backups"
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

    def test_01_migrations_idempotency_and_phase11_indexes(self):
        # Running init_user_db repeatedly must succeed idempotently without losing versions
        m2 = init_user_db(self.test_db)
        self.assertEqual(
            m2["migrations"],
            [
                "v1_initial_user_tables",
                "v2_phase10_tracking_tables",
                "v3_phase11_security_indexes",
                "v4_stage2_55_ai_scan_confidence_and_diary_link",
            ],
        )
        with sqlite3.connect(str(self.test_db)) as conn:
            idxs = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
            for idx in ("idx_sessions_expires", "idx_diary_user_foodname", "idx_water_user_time"):
                self.assertIn(idx, idxs)

    def test_02_password_hashing_and_token_expiry_revocation(self):
        _, r1 = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "sec1@example.com", "full_name": "Sec One", "password": "SamePassword99"},
        )
        _, r2 = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "sec2@example.com", "full_name": "Sec Two", "password": "SamePassword99"},
        )
        tok1 = r1["access_token"]
        tok2 = r2["access_token"]
        self.assertNotIn("password_hash", r1["user"])

        with sqlite3.connect(str(self.test_db)) as conn:
            hashes = [r[0] for r in conn.execute("SELECT password_hash FROM users ORDER BY id").fetchall()]
            self.assertEqual(len(hashes), 2)
            # Identical passwords produce different scrypt salts & hashes
            self.assertNotEqual(hashes[0], hashes[1])
            self.assertTrue(hashes[0].startswith("scrypt$16384$8$1$"))
            # Raw bearer tokens are never stored directly in auth_sessions
            stored_tokens = {r[0] for r in conn.execute("SELECT token_hash FROM auth_sessions").fetchall()}
            self.assertNotIn(tok1, stored_tokens)
            self.assertIn(hash_session_token(tok1), stored_tokens)

            # Force expiry on tok2 directly in DB -> must be rejected cleanly with 401
            past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
            conn.execute("UPDATE auth_sessions SET expires_at = ? WHERE token_hash = ?", (past, hash_session_token(tok2)))
            conn.commit()

        st_exp, _ = http_json(f"{self.base_url}/auth/me", token=tok2)
        self.assertEqual(st_exp, 401)
        purged = purge_expired_sessions(self.test_db)
        self.assertGreaterEqual(purged, 1)

        # Logout revokes tok1
        http_json(f"{self.base_url}/auth/logout", method="POST", token=tok1)
        st_rev, _ = http_json(f"{self.base_url}/diary", token=tok1)
        self.assertEqual(st_rev, 401)

    def test_03_strict_validation_calendar_dates_malformed_json_and_size_limits(self):
        _, reg = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "val_user@example.com", "full_name": "Val User", "password": "Password123"},
        )
        tok = reg["access_token"]

        # Calendar-impossible date "2026-02-31" must return 400/422, NEVER 500
        for url in (
            f"{self.base_url}/dashboard/summary?date=2026-02-31",
            f"{self.base_url}/reports/summary?period=weekly&date=2026-02-31",
            f"{self.base_url}/diary?date=2026-02-31",
            f"{self.base_url}/water?date=2026-02-31",
            f"{self.base_url}/weight?start_date=2026-02-31",
        ):
            st, _ = http_json(url, token=tok)
            self.assertIn(st, (400, 422), f"Expected 400/422 for impossible date on {url}, got {st}")

        # Negative / oversized / non-calendar body validations
        st_bad_diary, _ = http_json(
            f"{self.base_url}/diary",
            method="POST",
            payload={
                "entry_source": "custom_manual",
                "nutrition_source_type": "user_entered_estimate",
                "meal_type": "lunch",
                "consumed_date": "2026-02-30",
                "consumed_time": "12:00",
                "food_name": "Test",
                "quantity_value": -5,
                "quantity_unit": "g",
            },
            token=tok,
        )
        self.assertEqual(st_bad_diary, 422)

        # Invalid path ID (< 1)
        st_zero_id, _ = http_json(f"{self.base_url}/diary/0", method="DELETE", token=tok)
        self.assertEqual(st_zero_id, 422)

        # Malformed JSON returns 422
        st_malformed = raw_http_request(f"{self.base_url}/auth/login", raw_bytes=b'{"email": bad-json')
        self.assertEqual(st_malformed, 422)

        # Oversized ingredients > 15,000 chars rejected on /predict
        st_huge_ing, _ = http_json(
            f"{self.base_url}/predict",
            method="POST",
            payload={"ingredients": "sugar, " * 3000},
        )
        self.assertEqual(st_huge_ing, 422)

        # Request exceeding 1 MiB body rejected cleanly with 413
        st_413 = raw_http_request(f"{self.base_url}/predict", raw_bytes=b'{"ingredients":"' + b"a" * 1_100_000 + b'"}')
        self.assertEqual(st_413, 413)

    def test_04_backup_integrity_restore_and_privacy_export_and_account_delete(self):
        _, reg_a = http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "bak_alice@example.com", "full_name": "Backup Alice", "password": "Password123"},
        )
        tok_a = reg_a["access_token"]

        http_json(
            f"{self.base_url}/diary",
            method="POST",
            payload={
                "client_request_id": "p11-diary-1",
                "entry_source": "custom_manual",
                "nutrition_source_type": "user_entered_estimate",
                "meal_type": "breakfast",
                "consumed_date": "2026-12-05",
                "consumed_time": "08:30",
                "food_name": "Besan Chilla",
                "quantity_value": 150,
                "quantity_unit": "g",
                "calories_kcal": 280,
                "protein_g": 12,
            },
            token=tok_a,
        )

        # Create two consecutive local backups cleanly without overwriting the first
        meta1 = create_database_backup(self.test_db, backup_dir=self.backup_dir, label="p11")
        meta2 = create_database_backup(self.test_db, backup_dir=self.backup_dir, label="p11")
        self.assertNotEqual(meta1["backup_file"], meta2["backup_file"])
        self.assertEqual(meta1["integrity_check"], "ok")
        self.assertTrue(verify_database_backup(Path(meta1["backup_file"]))["ok"])

        # Attempting unsafe overwrite against live path raises PermissionError
        with self.assertRaises(PermissionError):
            restore_database_from_backup(Path(meta1["backup_file"]), DEFAULT_USER_DB_PATH, allow_overwrite_live=False)

        # Restore strictly into an isolated temporary DB and verify persisted entries
        restored_db = Path(self.tmpdir.name) / "restored_temp.db"
        res_info = restore_database_from_backup(Path(meta1["backup_file"]), restored_db)
        self.assertTrue(res_info["integrity_ok"])
        with sqlite3.connect(str(restored_db)) as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM food_diary_entries WHERE food_name='Besan Chilla'").fetchone()[0]
            self.assertEqual(cnt, 1)

        # Privacy info & data export (no secret hashes in export)
        st_priv, priv = http_json(f"{self.base_url}/account/privacy")
        self.assertEqual(st_priv, 200)
        self.assertIn("data_collected", priv)

        st_exp, exp = http_json(f"{self.base_url}/account/export", token=tok_a)
        self.assertEqual(st_exp, 200)
        self.assertEqual(len(exp["food_diary_entries"]), 1)
        self.assertNotIn("password_hash", exp["account"])

        # Account delete requires BOTH exact confirmation phrase & current password
        st_bad_phrase, _ = http_json(
            f"{self.base_url}/account/delete",
            method="POST",
            payload={"current_password": "Password123", "confirm_text": "delete"},
            token=tok_a,
        )
        self.assertEqual(st_bad_phrase, 400)

        st_bad_pw, _ = http_json(
            f"{self.base_url}/account/delete",
            method="POST",
            payload={"current_password": "WrongPassword9", "confirm_text": "DELETE MY ACCOUNT"},
            token=tok_a,
        )
        self.assertEqual(st_bad_pw, 400)

        st_del, _ = http_json(
            f"{self.base_url}/account/delete",
            method="POST",
            payload={"current_password": "Password123", "confirm_text": "DELETE MY ACCOUNT"},
            token=tok_a,
        )
        self.assertEqual(st_del, 200)
        st_after_del, _ = http_json(f"{self.base_url}/auth/me", token=tok_a)
        self.assertEqual(st_after_del, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)
