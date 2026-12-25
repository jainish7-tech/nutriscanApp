"""
NutriScan Phase 12 Backend Security Tests:
- Per-account brute-force login lockout (429 + Retry-After)
- Per-IP sliding-window API rate limiter
- Security headers (X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Cache-Control: no-store)
- Production HTTPS enforcement & HSTS header (via NUTRISCAN_ENFORCE_HTTPS=1)
- Environment-aware CORS policy
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import uvicorn

import api
import auth_and_tracker_routes
from security_middleware import get_allowed_cors_origins, reset_rate_limiters
from test_phase2_indian_db import find_free_port
from test_phase4_backend_api import http_json
from user_db import init_user_db


def http_raw_with_headers(url: str, headers: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers=headers or {"Accept": "application/json"}, method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}


class Phase12BackendSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_rate_limiters()
        cls.tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = Path(cls.tmpdir.name) / "test_phase12.db"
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
        reset_rate_limiters()
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        auth_and_tracker_routes.ACTIVE_USER_DB_PATH = auth_and_tracker_routes.DEFAULT_USER_DB_PATH
        cls.tmpdir.cleanup()

    def tearDown(self):
        reset_rate_limiters()
        os.environ.pop("NUTRISCAN_ENFORCE_HTTPS", None)
        os.environ.pop("NUTRISCAN_CORS_ORIGINS", None)
        os.environ.pop("NUTRISCAN_ENV", None)
        os.environ.pop("NUTRISCAN_RATE_LIMIT_AUTH_RPM", None)

    def test_01_security_headers_and_cors_config(self):
        st, hdrs = http_raw_with_headers(f"{self.base_url}/account/privacy")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdrs.get("x-frame-options"), "DENY")
        self.assertEqual(hdrs.get("referrer-policy"), "no-referrer")
        self.assertEqual(hdrs.get("cache-control"), "no-store")

        os.environ["NUTRISCAN_ENV"] = "production"
        self.assertEqual(get_allowed_cors_origins(), [])
        os.environ["NUTRISCAN_CORS_ORIGINS"] = "https://app.nutriscan.example"
        self.assertEqual(get_allowed_cors_origins(), ["https://app.nutriscan.example"])

    def test_02_login_brute_force_cooldown(self):
        http_json(
            f"{self.base_url}/auth/register",
            method="POST",
            payload={"email": "bf_target@example.com", "full_name": "Target", "password": "ValidPassword1"},
        )
        # 4 bad logins return 401; 5th consecutive failure triggers 429 cooldown
        for i in range(4):
            st, _ = http_json(
                f"{self.base_url}/auth/login",
                method="POST",
                payload={"email": "bf_target@example.com", "password": f"WrongPass{i}"},
            )
            self.assertEqual(st, 401)

        st_lock, lock_body = http_json(
            f"{self.base_url}/auth/login",
            method="POST",
            payload={"email": "bf_target@example.com", "password": "WrongPassFinal"},
        )
        self.assertEqual(st_lock, 429)
        self.assertIn("wait", lock_body["detail"].lower())

        # Subsequent attempt during lockout stays blocked even with valid password until cooldown expires
        st_blocked, _ = http_json(
            f"{self.base_url}/auth/login",
            method="POST",
            payload={"email": "bf_target@example.com", "password": "ValidPassword1"},
        )
        self.assertEqual(st_blocked, 429)

    def test_03_ip_rate_limiting_and_https_enforcement(self):
        os.environ["NUTRISCAN_RATE_LIMIT_AUTH_RPM"] = "3"
        reset_rate_limiters()
        for _ in range(3):
            st, _ = http_json(
                f"{self.base_url}/auth/login",
                method="POST",
                payload={"email": "nobody@example.com", "password": "SomePassword1"},
            )
            self.assertEqual(st, 401)
        st_429, _ = http_json(
            f"{self.base_url}/auth/login",
            method="POST",
            payload={"email": "nobody@example.com", "password": "SomePassword1"},
        )
        self.assertEqual(st_429, 429)

        # HTTPS enforcement checks X-Forwarded-Proto cleanly & emits HSTS header
        reset_rate_limiters()
        os.environ["NUTRISCAN_ENFORCE_HTTPS"] = "1"
        st_http, _ = http_raw_with_headers(f"{self.base_url}/account/privacy")
        self.assertEqual(st_http, 403)
        st_https, hdrs_https = http_raw_with_headers(
            f"{self.base_url}/account/privacy",
            headers={"Accept": "application/json", "X-Forwarded-Proto": "https"},
        )
        self.assertEqual(st_https, 200)
        self.assertIn("max-age=31536000", hdrs_https.get("strict-transport-security", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
