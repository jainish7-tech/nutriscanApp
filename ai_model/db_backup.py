"""
NutriScan Local SQLite Backup, Integrity Verification & Restore Utilities (Phase 11)

Uses SQLite's online atomic `backup()` API (safe while WAL mode is active), writes
versioned timestamped backup files + SHA-256 verification manifests, and prevents
accidental overwrites of live databases or existing backups.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from user_db import DEFAULT_USER_DB_PATH


def resolve_backup_dir() -> Path:
    explicit = os.getenv("NUTRISCAN_BACKUP_DIR", "").strip()
    if explicit:
        return Path(explicit)
    data_dir = os.getenv("NUTRISCAN_DATA_DIR", "").strip()
    if data_dir:
        return Path(data_dir) / "backups"
    return Path(__file__).resolve().parent.parent / "backups" / "user_db_backups"


DEFAULT_BACKUP_DIR = resolve_backup_dir()


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _integrity_check(db_path: Path) -> tuple[bool, list[str]]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10.0)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        ic_rows = [r[0] for r in conn.execute("PRAGMA integrity_check;").fetchall()]
        fk_rows = conn.execute("PRAGMA foreign_key_check;").fetchall()
        migs = []
        try:
            migs = [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]
        except sqlite3.Error:
            pass
        ok = ic_rows == ["ok"] and len(fk_rows) == 0
        return ok, migs
    finally:
        conn.close()


def create_database_backup(
    db_path: Path = DEFAULT_USER_DB_PATH,
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    label: str = "manual",
) -> dict[str, Any]:
    """Creates an atomic, versioned, SHA-256 verified local backup of the SQLite database."""
    if not db_path.exists():
        raise FileNotFoundError(f"Source database not found: {db_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_label = "".join(c for c in label if c.isalnum() or c in ("-", "_")) or "backup"
    stem = f"{db_path.stem}_{safe_label}_{ts}"
    dest = backup_dir / f"{stem}.db"
    counter = 1
    while dest.exists():
        dest = backup_dir / f"{stem}_{counter}.db"
        counter += 1

    src_conn = sqlite3.connect(str(db_path), timeout=15.0)
    dst_conn = sqlite3.connect(str(dest), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    ok, migrations = _integrity_check(dest)
    if not ok:
        dest.unlink(missing_ok=True)
        raise RuntimeError("Backup integrity verification failed after SQLite backup.")

    sha256 = compute_sha256(dest)
    meta = {
        "backup_file": str(dest),
        "source_db": str(db_path),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "sha256": sha256,
        "size_bytes": dest.stat().st_size,
        "integrity_check": "ok",
        "migrations": migrations,
    }
    sha_path = backup_dir / f"{dest.name}.sha256"
    sha_path.write_text(f"{sha256}  {dest.name}\n", encoding="utf-8")
    meta_path = backup_dir / f"{dest.stem}.meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def verify_database_backup(backup_path: Path) -> dict[str, Any]:
    """Verifies SHA-256 checksum (if present) and SQLite integrity + foreign keys of a backup."""
    if not backup_path.exists():
        return {"ok": False, "reason": "Backup file missing"}

    actual_sha = compute_sha256(backup_path)
    sha_sidecar = backup_path.parent / f"{backup_path.name}.sha256"
    expected_sha = None
    checksum_match = True
    if sha_sidecar.exists():
        expected_sha = sha_sidecar.read_text(encoding="utf-8").strip().split()[0]
        checksum_match = actual_sha.lower() == expected_sha.lower()

    ic_ok, migrations = _integrity_check(backup_path)
    return {
        "ok": bool(checksum_match and ic_ok),
        "checksum_match": checksum_match,
        "integrity_ok": ic_ok,
        "sha256": actual_sha,
        "expected_sha256": expected_sha,
        "migrations": migrations,
    }


def restore_database_from_backup(
    backup_path: Path,
    target_db_path: Path,
    allow_overwrite_live: bool = False,
) -> dict[str, Any]:
    """
    Restores a verified backup into `target_db_path`.
    Refuses to overwrite the live user database unless `allow_overwrite_live=True`.
    """
    if target_db_path.resolve() == DEFAULT_USER_DB_PATH.resolve() and not allow_overwrite_live:
        raise PermissionError(
            "Refusing to overwrite the live user database without explicit allow_overwrite_live=True."
        )

    verification = verify_database_backup(backup_path)
    if not verification["ok"]:
        raise RuntimeError(f"Backup failed verification before restore: {verification}")

    safety_snapshot = None
    if target_db_path.exists() and target_db_path.resolve() == DEFAULT_USER_DB_PATH.resolve():
        safety_snapshot = create_database_backup(target_db_path, label="pre_restore_safety")

    target_db_path.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(str(backup_path), timeout=15.0)
    dst_conn = sqlite3.connect(str(target_db_path), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    post_ok, post_migs = _integrity_check(target_db_path)
    if not post_ok:
        raise RuntimeError("Restored database failed post-restore integrity check.")

    return {
        "restored_to": str(target_db_path),
        "from_backup": str(backup_path),
        "integrity_ok": post_ok,
        "migrations": post_migs,
        "safety_snapshot": safety_snapshot,
    }
