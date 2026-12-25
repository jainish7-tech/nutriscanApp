"""
NutriScan User Database & Security Storage Layer (Phase 5.5)

Logically & physically separate SQLite database (`user_data/nutriscan_users_v1.db`)
for user accounts, hashed sessions, health profiles, food diary entries, and scan history.
Never touches the Phase 2 Indian Food DB CSV, NOVA joblib model, or Image Recognition dataset.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger("nutriscan.user_db")


def resolve_user_db_path() -> Path:
    """Resolves SQLite path from env vars for cloud persistent disks, defaulting locally."""
    explicit = os.getenv("NUTRISCAN_USER_DB_PATH", "").strip()
    if explicit:
        return Path(explicit)
    data_dir = os.getenv("NUTRISCAN_DATA_DIR", "").strip()
    if data_dir:
        return Path(data_dir) / "nutriscan_users_v1.db"
    return Path(__file__).resolve().parent / "user_data" / "nutriscan_users_v1.db"


DEFAULT_USER_DB_PATH = resolve_user_db_path()
SESSION_TTL_DAYS = 30
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    """Hashes a password using random 16-byte salt + stdlib hashlib.scrypt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=32,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against a stored scrypt hash."""
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


MIGRATION_V1_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

CREATE TABLE IF NOT EXISTS auth_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON auth_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_token ON auth_sessions(token_hash);

CREATE TABLE IF NOT EXISTS user_health_profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    age_years INTEGER CHECK (age_years IS NULL OR (age_years >= 13 AND age_years <= 120)),
    date_of_birth TEXT,
    sex TEXT NOT NULL DEFAULT 'unspecified',
    height_cm REAL CHECK (height_cm IS NULL OR (height_cm >= 80 AND height_cm <= 260)),
    weight_kg REAL CHECK (weight_kg IS NULL OR (weight_kg >= 25 AND weight_kg <= 350)),
    activity_level TEXT NOT NULL DEFAULT 'moderate',
    dietary_preference TEXT NOT NULL DEFAULT 'none',
    fitness_goal TEXT NOT NULL DEFAULT 'maintain',
    daily_calorie_goal INTEGER CHECK (daily_calorie_goal IS NULL OR (daily_calorie_goal >= 800 AND daily_calorie_goal <= 6000)),
    protein_goal_g REAL CHECK (protein_goal_g IS NULL OR (protein_goal_g >= 10 AND protein_goal_g <= 400)),
    carbs_goal_g REAL CHECK (carbs_goal_g IS NULL OR (carbs_goal_g >= 10 AND carbs_goal_g <= 800)),
    fat_goal_g REAL CHECK (fat_goal_g IS NULL OR (fat_goal_g >= 10 AND fat_goal_g <= 300)),
    dietary_restrictions TEXT NOT NULL DEFAULT '',
    allergies TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS food_diary_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_request_id TEXT,
    entry_source TEXT NOT NULL,
    nutrition_source_type TEXT NOT NULL,
    meal_type TEXT NOT NULL,
    consumed_date TEXT NOT NULL,
    consumed_time TEXT NOT NULL,
    food_name TEXT NOT NULL,
    brand_or_region TEXT NOT NULL DEFAULT '',
    food_category TEXT NOT NULL DEFAULT '',
    database_record_id TEXT NOT NULL DEFAULT '',
    barcode TEXT NOT NULL DEFAULT '',
    nova_group INTEGER CHECK (nova_group IS NULL OR (nova_group >= 1 AND nova_group <= 4)),
    quantity_value REAL NOT NULL CHECK (quantity_value > 0),
    quantity_unit TEXT NOT NULL,
    grams_equivalent REAL CHECK (grams_equivalent IS NULL OR grams_equivalent > 0),
    calories_kcal REAL CHECK (calories_kcal IS NULL OR calories_kcal >= 0),
    protein_g REAL CHECK (protein_g IS NULL OR protein_g >= 0),
    carbs_g REAL CHECK (carbs_g IS NULL OR carbs_g >= 0),
    fat_g REAL CHECK (fat_g IS NULL OR fat_g >= 0),
    fiber_g REAL CHECK (fiber_g IS NULL OR fiber_g >= 0),
    sugars_g REAL CHECK (sugars_g IS NULL OR sugars_g >= 0),
    sat_fat_g REAL CHECK (sat_fat_g IS NULL OR sat_fat_g >= 0),
    sodium_mg REAL CHECK (sodium_mg IS NULL OR sodium_mg >= 0),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_diary_user_req
    ON food_diary_entries(user_id, client_request_id)
    WHERE client_request_id IS NOT NULL AND client_request_id != '';
CREATE INDEX IF NOT EXISTS idx_diary_user_date ON food_diary_entries(user_id, consumed_date, meal_type);

CREATE TABLE IF NOT EXISTS scan_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_request_id TEXT,
    scan_type TEXT NOT NULL,
    barcode TEXT NOT NULL DEFAULT '',
    scanned_food_name TEXT NOT NULL,
    brand TEXT NOT NULL DEFAULT '',
    predicted_label TEXT NOT NULL DEFAULT '',
    confirmed_food_name TEXT NOT NULL DEFAULT '',
    confirmation_status TEXT NOT NULL,
    nova_group INTEGER CHECK (nova_group IS NULL OR (nova_group >= 1 AND nova_group <= 4)),
    food_category TEXT NOT NULL DEFAULT '',
    quantity_value REAL,
    quantity_unit TEXT NOT NULL DEFAULT '',
    calories_kcal REAL,
    protein_g REAL,
    carbs_g REAL,
    fat_g REAL,
    fiber_g REAL,
    confidence_pct REAL CHECK (confidence_pct IS NULL OR (confidence_pct >= 0 AND confidence_pct <= 100)),
    diary_entry_id INTEGER REFERENCES food_diary_entries(id) ON DELETE SET NULL,
    scanned_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_history_user_req
    ON scan_history(user_id, client_request_id)
    WHERE client_request_id IS NOT NULL AND client_request_id != '';
CREATE INDEX IF NOT EXISTS idx_history_user_time ON scan_history(user_id, scanned_at DESC);
"""

MIGRATION_V2_SQL = """
CREATE TABLE IF NOT EXISTS water_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_request_id TEXT,
    consumed_date TEXT NOT NULL,
    consumed_time TEXT NOT NULL,
    amount_ml REAL NOT NULL CHECK (amount_ml > 0 AND amount_ml <= 5000),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_water_user_req
    ON water_entries(user_id, client_request_id)
    WHERE client_request_id IS NOT NULL AND client_request_id != '';
CREATE INDEX IF NOT EXISTS idx_water_user_date ON water_entries(user_id, consumed_date DESC);

CREATE TABLE IF NOT EXISTS weight_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_request_id TEXT,
    recorded_date TEXT NOT NULL,
    recorded_time TEXT NOT NULL,
    weight_kg REAL NOT NULL CHECK (weight_kg >= 20 AND weight_kg <= 350),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_weight_user_req
    ON weight_entries(user_id, client_request_id)
    WHERE client_request_id IS NOT NULL AND client_request_id != '';
CREATE INDEX IF NOT EXISTS idx_weight_user_date ON weight_entries(user_id, recorded_date DESC, recorded_time DESC);

CREATE TABLE IF NOT EXISTS favorite_foods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    food_key TEXT NOT NULL,
    source_type TEXT NOT NULL,
    database_record_id TEXT NOT NULL DEFAULT '',
    barcode TEXT NOT NULL DEFAULT '',
    food_name TEXT NOT NULL,
    brand_or_region TEXT NOT NULL DEFAULT '',
    food_category TEXT NOT NULL DEFAULT '',
    basis TEXT NOT NULL DEFAULT 'per_100g',
    serving_quantity REAL NOT NULL DEFAULT 100 CHECK (serving_quantity > 0),
    serving_unit TEXT NOT NULL DEFAULT 'g',
    nova_group INTEGER CHECK (nova_group IS NULL OR (nova_group >= 1 AND nova_group <= 4)),
    calories_kcal REAL CHECK (calories_kcal IS NULL OR calories_kcal >= 0),
    protein_g REAL CHECK (protein_g IS NULL OR protein_g >= 0),
    carbs_g REAL CHECK (carbs_g IS NULL OR carbs_g >= 0),
    fat_g REAL CHECK (fat_g IS NULL OR fat_g >= 0),
    fiber_g REAL CHECK (fiber_g IS NULL OR fiber_g >= 0),
    sugars_g REAL CHECK (sugars_g IS NULL OR sugars_g >= 0),
    sat_fat_g REAL CHECK (sat_fat_g IS NULL OR sat_fat_g >= 0),
    sodium_mg REAL CHECK (sodium_mg IS NULL OR sodium_mg >= 0),
    nutrition_source_type TEXT NOT NULL DEFAULT 'verified_database',
    created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_fav_user_key ON favorite_foods(user_id, food_key);

CREATE TABLE IF NOT EXISTS custom_foods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_request_id TEXT,
    food_key TEXT NOT NULL,
    food_name TEXT NOT NULL,
    brand TEXT NOT NULL DEFAULT '',
    food_category TEXT NOT NULL DEFAULT 'Custom Food',
    barcode TEXT NOT NULL DEFAULT '',
    item_kind TEXT NOT NULL DEFAULT 'food',
    serving_size REAL NOT NULL DEFAULT 100 CHECK (serving_size > 0),
    serving_unit TEXT NOT NULL DEFAULT 'g',
    nutrition_basis TEXT NOT NULL DEFAULT 'per_portion',
    calories_kcal REAL CHECK (calories_kcal IS NULL OR calories_kcal >= 0),
    protein_g REAL CHECK (protein_g IS NULL OR protein_g >= 0),
    carbs_g REAL CHECK (carbs_g IS NULL OR carbs_g >= 0),
    fat_g REAL CHECK (fat_g IS NULL OR fat_g >= 0),
    fiber_g REAL CHECK (fiber_g IS NULL OR fiber_g >= 0),
    sugars_g REAL CHECK (sugars_g IS NULL OR sugars_g >= 0),
    sat_fat_g REAL CHECK (sat_fat_g IS NULL OR sat_fat_g >= 0),
    sodium_mg REAL CHECK (sodium_mg IS NULL OR sodium_mg >= 0),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_custom_user_req
    ON custom_foods(user_id, client_request_id)
    WHERE client_request_id IS NOT NULL AND client_request_id != '';
CREATE UNIQUE INDEX IF NOT EXISTS idx_custom_user_key ON custom_foods(user_id, food_key);
"""

MIGRATION_V3_SQL = """
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON auth_sessions(expires_at, revoked_at);
CREATE INDEX IF NOT EXISTS idx_diary_user_foodname ON food_diary_entries(user_id, LOWER(food_name));
CREATE INDEX IF NOT EXISTS idx_water_user_time ON water_entries(user_id, consumed_date DESC, consumed_time DESC);
"""

MIGRATION_V4_SQL = """
CREATE INDEX IF NOT EXISTS idx_diary_user_source ON food_diary_entries(user_id, entry_source);
CREATE INDEX IF NOT EXISTS idx_history_user_diary_link ON scan_history(user_id, diary_entry_id);
"""


def get_connection(db_path: Path = DEFAULT_USER_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_transaction(db_path: Path = DEFAULT_USER_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_user_db(db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any]:
    with db_transaction(db_path) as conn:
        conn.executescript(MIGRATION_V1_SQL)
        cur = conn.execute("SELECT version FROM schema_migrations WHERE version = 'v1_initial_user_tables'")
        if cur.fetchone() is None:
            conn.execute(
                "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                ("v1_initial_user_tables", utc_now_iso()),
            )
        conn.executescript(MIGRATION_V2_SQL)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(user_health_profiles)").fetchall()}
        if "daily_water_goal_ml" not in cols:
            conn.execute(
                "ALTER TABLE user_health_profiles ADD COLUMN daily_water_goal_ml INTEGER CHECK (daily_water_goal_ml IS NULL OR (daily_water_goal_ml >= 250 AND daily_water_goal_ml <= 10000))"
            )
        cur2 = conn.execute("SELECT version FROM schema_migrations WHERE version = 'v2_phase10_tracking_tables'")
        if cur2.fetchone() is None:
            conn.execute(
                "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                ("v2_phase10_tracking_tables", utc_now_iso()),
            )
        conn.executescript(MIGRATION_V3_SQL)
        cur3 = conn.execute("SELECT version FROM schema_migrations WHERE version = 'v3_phase11_security_indexes'")
        if cur3.fetchone() is None:
            conn.execute(
                "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                ("v3_phase11_security_indexes", utc_now_iso()),
            )
        scan_cols = {r["name"] for r in conn.execute("PRAGMA table_info(scan_history)").fetchall()}
        if "confidence_pct" not in scan_cols:
            conn.execute(
                "ALTER TABLE scan_history ADD COLUMN confidence_pct REAL CHECK (confidence_pct IS NULL OR (confidence_pct >= 0 AND confidence_pct <= 100))"
            )
        conn.executescript(MIGRATION_V4_SQL)
        cur4 = conn.execute(
            "SELECT version FROM schema_migrations WHERE version = 'v4_stage2_55_ai_scan_confidence_and_diary_link'"
        )
        if cur4.fetchone() is None:
            conn.execute(
                "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                ("v4_stage2_55_ai_scan_confidence_and_diary_link", utc_now_iso()),
            )
        migs = [r["version"] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]
    return {"db_path": str(db_path), "migrations": migs}


def compute_bmi_and_calorie_estimate(profile: dict[str, Any]) -> dict[str, Any]:
    """Calculates optional BMI category & Mifflin-St Jeor daily calorie estimate (not medical advice)."""
    height_cm = profile.get("height_cm")
    weight_kg = profile.get("weight_kg")
    age_years = profile.get("age_years")
    sex = (profile.get("sex") or "unspecified").lower()
    activity = (profile.get("activity_level") or "moderate").lower()
    goal = (profile.get("fitness_goal") or "maintain").lower()

    bmi = None
    bmi_category = None
    if height_cm and weight_kg and height_cm > 0:
        h_m = float(height_cm) / 100.0
        bmi = round(float(weight_kg) / (h_m * h_m), 1)
        if bmi < 18.5:
            bmi_category = "Underweight range"
        elif bmi < 25.0:
            bmi_category = "Standard healthy range"
        elif bmi < 30.0:
            bmi_category = "Overweight range"
        else:
            bmi_category = "Obesity range"

    activity_mult = {
        "sedentary": 1.2,
        "light": 1.375,
        "moderate": 1.55,
        "active": 1.725,
        "very_active": 1.9,
    }.get(activity, 1.55)

    goal_delta = {
        "lose": -400,
        "maintain": 0,
        "gain": 300,
        "general_health": 0,
    }.get(goal, 0)

    estimated_kcal = None
    if height_cm and weight_kg and age_years:
        sex_offset = 5 if sex == "male" else (-161 if sex == "female" else -78)
        bmr = 10.0 * float(weight_kg) + 6.25 * float(height_cm) - 5.0 * float(age_years) + sex_offset
        tdee = bmr * activity_mult + goal_delta
        estimated_kcal = int(max(1200, min(4800, round(tdee / 10.0) * 10)))

    effective_kcal = profile.get("daily_calorie_goal") or estimated_kcal or 2000
    est_protein = profile.get("protein_goal_g") or round((effective_kcal * 0.20) / 4.0, 1)
    est_carbs = profile.get("carbs_goal_g") or round((effective_kcal * 0.50) / 4.0, 1)
    est_fat = profile.get("fat_goal_g") or round((effective_kcal * 0.30) / 9.0, 1)
    effective_water = profile.get("daily_water_goal_ml") or 2000

    suggested_protein = round((estimated_kcal * 0.20) / 4.0, 1) if estimated_kcal else None
    suggested_carbs = round((estimated_kcal * 0.50) / 4.0, 1) if estimated_kcal else None
    suggested_fat = round((estimated_kcal * 0.30) / 9.0, 1) if estimated_kcal else None

    return {
        "bmi": bmi,
        "bmi_category": bmi_category,
        "estimated_daily_calories": estimated_kcal,
        "suggested_protein_goal_g": suggested_protein,
        "suggested_carbs_goal_g": suggested_carbs,
        "suggested_fat_goal_g": suggested_fat,
        "effective_daily_calorie_goal": effective_kcal,
        "effective_protein_goal_g": est_protein,
        "effective_carbs_goal_g": est_carbs,
        "effective_fat_goal_g": est_fat,
        "effective_water_goal_ml": effective_water,
        "disclaimer": "General lifestyle estimates only — not a medical diagnosis, prescription, or clinical nutrition plan.",
    }


def _row_to_profile(row: sqlite3.Row | None, user_id: int) -> dict[str, Any]:
    base = {
        "user_id": user_id,
        "age_years": None,
        "date_of_birth": None,
        "sex": "unspecified",
        "height_cm": None,
        "weight_kg": None,
        "activity_level": "moderate",
        "dietary_preference": "none",
        "fitness_goal": "maintain",
        "daily_calorie_goal": None,
        "protein_goal_g": None,
        "carbs_goal_g": None,
        "fat_goal_g": None,
        "daily_water_goal_ml": None,
        "dietary_restrictions": "",
        "allergies": "",
        "updated_at": None,
    }
    if row is not None:
        for k in base:
            if k in row.keys():
                base[k] = row[k]
    base.update(compute_bmi_and_calorie_estimate(base))
    return base


def create_user_account(
    email: str,
    full_name: str,
    password: str,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> tuple[dict[str, Any], str]:
    clean_email = email.strip().lower()
    clean_name = full_name.strip()
    now = utc_now_iso()
    raw_token = secrets.token_urlsafe(32)
    token_h = hash_session_token(raw_token)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).isoformat()

    with db_transaction(db_path) as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
        if existing is not None:
            raise ValueError("DUPLICATE_EMAIL")
        cur = conn.execute(
            "INSERT INTO users(email, full_name, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (clean_email, clean_name, hash_password(password), now, now),
        )
        uid = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO user_health_profiles(user_id, updated_at) VALUES (?, ?)",
            (uid, now),
        )
        conn.execute(
            "INSERT INTO auth_sessions(user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (uid, token_h, expires, now),
        )
        profile = _row_to_profile(
            conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (uid,)).fetchone(),
            uid,
        )
    return {"id": uid, "email": clean_email, "full_name": clean_name, "created_at": now, "profile": profile}, raw_token


def authenticate_user(
    email: str,
    password: str,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> tuple[dict[str, Any], str] | None:
    clean_email = email.strip().lower()
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        row = conn.execute(
            "SELECT id, email, full_name, password_hash, created_at FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
        if row is None or not verify_password(password, row["password_hash"]):
            return None
        uid = int(row["id"])
        raw_token = secrets.token_urlsafe(32)
        expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).isoformat()
        conn.execute(
            "INSERT INTO auth_sessions(user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (uid, hash_session_token(raw_token), expires, now),
        )
        profile = _row_to_profile(
            conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (uid,)).fetchone(),
            uid,
        )
        user_out = {
            "id": uid,
            "email": row["email"],
            "full_name": row["full_name"],
            "created_at": row["created_at"],
            "profile": profile,
        }
    return user_out, raw_token


def get_user_by_token(raw_token: str, db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any] | None:
    if not raw_token or len(raw_token) < 16:
        return None
    token_h = hash_session_token(raw_token)
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.created_at, s.expires_at, s.revoked_at
            FROM auth_sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_h,),
        ).fetchone()
        if row is None or row["revoked_at"] is not None or row["expires_at"] <= now:
            return None
        uid = int(row["id"])
        profile = _row_to_profile(
            conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (uid,)).fetchone(),
            uid,
        )
        return {
            "id": uid,
            "email": row["email"],
            "full_name": row["full_name"],
            "created_at": row["created_at"],
            "profile": profile,
        }


def revoke_session_token(raw_token: str, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    if not raw_token:
        return False
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        cur = conn.execute(
            "UPDATE auth_sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
            (now, hash_session_token(raw_token)),
        )
        return cur.rowcount > 0


def change_user_password(
    user_id: int,
    current_password: str,
    new_password: str,
    keep_token: str,
    db_path: Path = DEFAULT_USER_DB_PATH,
) -> bool:
    now = utc_now_iso()
    keep_h = hash_session_token(keep_token)
    with db_transaction(db_path) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None or not verify_password(current_password, row["password_hash"]):
            return False
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(new_password), now, user_id),
        )
        conn.execute(
            "UPDATE auth_sessions SET revoked_at = ? WHERE user_id = ? AND token_hash != ? AND revoked_at IS NULL",
            (now, user_id, keep_h),
        )
    return True


def upsert_health_profile(user_id: int, payload: dict[str, Any], db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any]:
    now = utc_now_iso()
    fields = (
        "age_years", "date_of_birth", "sex", "height_cm", "weight_kg",
        "activity_level", "dietary_preference", "fitness_goal",
        "daily_calorie_goal", "protein_goal_g", "carbs_goal_g", "fat_goal_g",
        "daily_water_goal_ml", "dietary_restrictions", "allergies",
    )
    with db_transaction(db_path) as conn:
        if payload.get("full_name"):
            conn.execute(
                "UPDATE users SET full_name = ?, updated_at = ? WHERE id = ?",
                (str(payload["full_name"]).strip(), now, user_id),
            )
        cur_row = conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (user_id,)).fetchone()
        current = _row_to_profile(cur_row, user_id)
        for k in fields:
            if k in payload:
                current[k] = payload[k]
        conn.execute(
            """
            INSERT INTO user_health_profiles (
                user_id, age_years, date_of_birth, sex, height_cm, weight_kg,
                activity_level, dietary_preference, fitness_goal,
                daily_calorie_goal, protein_goal_g, carbs_goal_g, fat_goal_g,
                daily_water_goal_ml, dietary_restrictions, allergies, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                age_years=excluded.age_years,
                date_of_birth=excluded.date_of_birth,
                sex=excluded.sex,
                height_cm=excluded.height_cm,
                weight_kg=excluded.weight_kg,
                activity_level=excluded.activity_level,
                dietary_preference=excluded.dietary_preference,
                fitness_goal=excluded.fitness_goal,
                daily_calorie_goal=excluded.daily_calorie_goal,
                protein_goal_g=excluded.protein_goal_g,
                carbs_goal_g=excluded.carbs_goal_g,
                fat_goal_g=excluded.fat_goal_g,
                daily_water_goal_ml=excluded.daily_water_goal_ml,
                dietary_restrictions=excluded.dietary_restrictions,
                allergies=excluded.allergies,
                updated_at=excluded.updated_at
            """,
            (
                user_id,
                current["age_years"],
                current["date_of_birth"],
                current["sex"],
                current["height_cm"],
                current["weight_kg"],
                current["activity_level"],
                current["dietary_preference"],
                current["fitness_goal"],
                current["daily_calorie_goal"],
                current["protein_goal_g"],
                current["carbs_goal_g"],
                current["fat_goal_g"],
                current["daily_water_goal_ml"],
                current["dietary_restrictions"] or "",
                current["allergies"] or "",
                now,
            ),
        )
        updated = conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (user_id,)).fetchone()
        return _row_to_profile(updated, user_id)


def purge_expired_sessions(db_path: Path = DEFAULT_USER_DB_PATH) -> int:
    """Safely removes already expired or revoked auth sessions older than current UTC timestamp."""
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM auth_sessions WHERE expires_at <= ? OR (revoked_at IS NOT NULL AND revoked_at < ?)",
            (now, (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()),
        )
        return cur.rowcount


def export_user_account_data(user_id: int, db_path: Path = DEFAULT_USER_DB_PATH) -> dict[str, Any] | None:
    """Exports all user-specific NutriScan records cleanly, excluding secrets (password/token hashes)."""
    with db_transaction(db_path) as conn:
        user_row = conn.execute(
            "SELECT id, email, full_name, created_at, updated_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user_row is None:
            return None

        profile = _row_to_profile(
            conn.execute("SELECT * FROM user_health_profiles WHERE user_id = ?", (user_id,)).fetchone(),
            user_id,
        )
        diary = [dict(r) for r in conn.execute("SELECT * FROM food_diary_entries WHERE user_id = ? ORDER BY consumed_date DESC, id DESC", (user_id,)).fetchall()]
        water = [dict(r) for r in conn.execute("SELECT * FROM water_entries WHERE user_id = ? ORDER BY consumed_date DESC, id DESC", (user_id,)).fetchall()]
        weight = [dict(r) for r in conn.execute("SELECT * FROM weight_entries WHERE user_id = ? ORDER BY recorded_date DESC, id DESC", (user_id,)).fetchall()]
        favorites = [dict(r) for r in conn.execute("SELECT * FROM favorite_foods WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,)).fetchall()]
        custom_foods = [dict(r) for r in conn.execute("SELECT * FROM custom_foods WHERE user_id = ? ORDER BY updated_at DESC, id DESC", (user_id,)).fetchall()]
        scan_history = [dict(r) for r in conn.execute("SELECT * FROM scan_history WHERE user_id = ? ORDER BY scanned_at DESC, id DESC", (user_id,)).fetchall()]

    return {
        "exported_at": utc_now_iso(),
        "export_version": "nutriscan_user_export_v1",
        "privacy_notice": "This archive contains only your personal account records. Password hashes and session tokens are excluded.",
        "account": dict(user_row),
        "health_profile": profile,
        "food_diary_entries": diary,
        "water_entries": water,
        "weight_entries": weight,
        "favorite_foods": favorites,
        "custom_foods": custom_foods,
        "scan_history": scan_history,
    }


def delete_user_account(user_id: int, current_password: str, db_path: Path = DEFAULT_USER_DB_PATH) -> bool:
    """Re-verifies the user's current password before irreversibly cascading account deletion."""
    with db_transaction(db_path) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None or not verify_password(current_password, row["password_hash"]):
            return False
        cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return cur.rowcount > 0
