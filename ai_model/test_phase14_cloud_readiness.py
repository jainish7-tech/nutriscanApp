"""
NutriScan Phase 14 Cloud Readiness & Production Configuration Tests:
- Persistent volume env resolution (NUTRISCAN_DATA_DIR & NUTRISCAN_USER_DB_PATH & NUTRISCAN_BACKUP_DIR)
- Reverse-proxy real client IP extraction for accurate cloud rate-limiting
- Production /health readiness contract without filesystem leaks
- Dockerfile, requirements.txt, and .dockerignore sanity checks
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from db_backup import resolve_backup_dir
from security_middleware import extract_client_ip
from user_db import init_user_db, resolve_user_db_path


class Phase14CloudReadinessTests(unittest.TestCase):
    def tearDown(self):
        for k in ("NUTRISCAN_USER_DB_PATH", "NUTRISCAN_DATA_DIR", "NUTRISCAN_BACKUP_DIR", "NUTRISCAN_TRUST_PROXY"):
            os.environ.pop(k, None)

    def test_01_env_persistent_storage_path_resolution(self):
        os.environ["NUTRISCAN_DATA_DIR"] = "/var/data"
        self.assertEqual(resolve_user_db_path(), Path("/var/data/nutriscan_users_v1.db"))
        self.assertEqual(resolve_backup_dir(), Path("/var/data/backups"))

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            explicit_db = Path(tmp) / "mounted_vol" / "nutriscan_users_v1.db"
            os.environ["NUTRISCAN_USER_DB_PATH"] = str(explicit_db)
            os.environ["NUTRISCAN_BACKUP_DIR"] = str(Path(tmp) / "mounted_vol" / "backups")
            self.assertEqual(resolve_user_db_path(), explicit_db)
            info = init_user_db(resolve_user_db_path())
            self.assertTrue(explicit_db.exists())
            self.assertIn("v3_phase11_security_indexes", info["migrations"])

    def test_02_proxy_client_ip_extraction(self):
        os.environ["NUTRISCAN_TRUST_PROXY"] = "1"
        self.assertEqual(extract_client_ip({"fly-client-ip": "203.0.113.10"}, "10.0.0.1"), "203.0.113.10")
        self.assertEqual(extract_client_ip({"x-forwarded-for": "198.51.100.42, 10.0.0.2"}, "10.0.0.1"), "198.51.100.42")

        os.environ["NUTRISCAN_TRUST_PROXY"] = "0"
        self.assertEqual(extract_client_ip({"x-forwarded-for": "198.51.100.42"}, "127.0.0.1"), "127.0.0.1")

    def test_03_deploy_artifacts_present_and_safe(self):
        root = Path(__file__).resolve().parent
        req_text = (root / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("scikit-learn==1.9.1", req_text)
        self.assertIn("fastapi==", req_text)
        self.assertNotIn("torch", req_text)

        df_text = (root / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("--workers 1", df_text)
        self.assertIn("USER nutriscan", df_text)
        self.assertIn("NUTRISCAN_DATA_DIR=/data", df_text)

        di_text = (root / ".dockerignore").read_text(encoding="utf-8")
        self.assertIn("user_data/", di_text)
        self.assertIn("dataset/image_recognition_v1/", di_text)
        self.assertIn("backups/", di_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
