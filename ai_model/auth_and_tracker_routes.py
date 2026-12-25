"""
NutriScan FastAPI Router for Authentication, Health Profile, Food Diary,
Scan History & Nutrition Dashboard (Phases 4.2 - 6).

All user endpoints require a valid bearer session token and isolate every
query/mutation strictly to `current_user["id"]`.
"""

from __future__ import annotations

import logging
import re
from datetime import date as dt_date
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path as FastApiPath, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator

from security_middleware import LOGIN_ATTEMPT_GUARD
from tracker_db import (
    add_favorite_food,
    compute_dashboard_summary,
    compute_nutrition_report,
    create_custom_food,
    create_diary_entry,
    create_scan_history_record,
    create_water_entry,
    create_weight_entry,
    delete_custom_food,
    delete_diary_entry,
    delete_favorite_food,
    delete_scan_history_record,
    delete_water_entry,
    delete_weight_entry,
    get_user_goals,
    link_scan_history_to_diary,
    list_custom_foods,
    list_diary_entries,
    list_favorite_foods,
    list_scan_history,
    list_water_entries,
    list_weight_entries,
    update_custom_food,
    update_diary_entry,
    update_user_goals,
    update_water_entry,
    update_weight_entry,
)
from user_db import (
    DEFAULT_USER_DB_PATH,
    authenticate_user,
    change_user_password,
    create_user_account,
    delete_user_account,
    export_user_account_data,
    get_user_by_token,
    init_user_db,
    purge_expired_sessions,
    resolve_user_db_path,
    revoke_session_token,
    upsert_health_profile,
)

logger = logging.getLogger("nutriscan.auth_api")
security_scheme = HTTPBearer(auto_error=False)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_HM_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

ACTIVE_USER_DB_PATH: Path | None = None


def get_active_db_path() -> Path:
    if ACTIVE_USER_DB_PATH is not None:
        return ACTIVE_USER_DB_PATH
    return resolve_user_db_path()


def parse_valid_iso_date(v: str, field_name: str = "date") -> str:
    s = v.strip()
    if not ISO_DATE_RE.match(s):
        raise ValueError(f"{field_name} must use YYYY-MM-DD format.")
    try:
        dt_date.fromisoformat(s)
    except ValueError:
        raise ValueError(f"{field_name} is not a valid calendar date.")
    return s


def validate_query_date(v: Optional[str], field_name: str = "date") -> Optional[str]:
    if v is None:
        return None
    try:
        return parse_valid_iso_date(v, field_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    full_name: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        s = v.strip().lower()
        if not EMAIL_RE.match(s):
            raise ValueError("Please enter a valid email address.")
        return s

    @field_validator("full_name")
    @classmethod
    def check_name(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return s

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters.")
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must include at least one letter and one number.")
        return v


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def norm_email(cls, v: str) -> str:
        return v.strip().lower()


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_pw(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("New password must include at least one letter and one number.")
        return v


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    age_years: Optional[int] = Field(default=None, ge=13, le=120)
    date_of_birth: Optional[str] = Field(default=None, max_length=10)
    sex: Optional[Literal["male", "female", "other", "unspecified"]] = None
    height_cm: Optional[float] = Field(default=None, ge=80, le=260)
    weight_kg: Optional[float] = Field(default=None, ge=25, le=350)
    activity_level: Optional[Literal["sedentary", "light", "moderate", "active", "very_active"]] = None
    dietary_preference: Optional[Literal["none", "vegetarian", "non_vegetarian", "eggetarian", "vegan"]] = None
    fitness_goal: Optional[Literal["lose", "maintain", "gain", "general_health"]] = None
    daily_calorie_goal: Optional[int] = Field(default=None, ge=800, le=6000)
    protein_goal_g: Optional[float] = Field(default=None, ge=10, le=400)
    carbs_goal_g: Optional[float] = Field(default=None, ge=10, le=800)
    fat_goal_g: Optional[float] = Field(default=None, ge=10, le=300)
    daily_water_goal_ml: Optional[int] = Field(default=None, ge=250, le=10000)
    dietary_restrictions: Optional[str] = Field(default=None, max_length=300)
    allergies: Optional[str] = Field(default=None, max_length=300)

    @field_validator("date_of_birth")
    @classmethod
    def check_dob(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v.strip() == "":
            return None
        return parse_valid_iso_date(v, "date_of_birth")


class DiaryCreateRequest(BaseModel):
    client_request_id: Optional[str] = Field(default=None, max_length=80)
    entry_source: Literal["ai_scan", "barcode_scan", "indian_db_manual", "custom_manual", "user_corrected"]
    nutrition_source_type: Literal["verified_database", "open_food_facts", "user_entered_estimate", "unverified_database"]
    meal_type: Literal["breakfast", "lunch", "dinner", "snacks"]
    consumed_date: str
    consumed_time: str = "12:00"
    food_name: str = Field(..., min_length=1, max_length=180)
    brand_or_region: Optional[str] = Field(default="", max_length=120)
    food_category: Optional[str] = Field(default="", max_length=100)
    database_record_id: Optional[str] = Field(default="", max_length=80)
    barcode: Optional[str] = Field(default="", max_length=40)
    nova_group: Optional[int] = Field(default=None, ge=1, le=4)
    quantity_value: float = Field(..., gt=0, le=10000)
    quantity_unit: Literal["g", "ml", "piece", "bowl", "plate", "cup", "tbsp", "serving"]
    grams_equivalent: Optional[float] = Field(default=None, gt=0, le=20000)
    calories_kcal: Optional[float] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=None, ge=0, le=2000)
    fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(default=None, ge=0, le=500)
    sugars_g: Optional[float] = Field(default=None, ge=0, le=1000)
    sat_fat_g: Optional[float] = Field(default=None, ge=0, le=500)
    sodium_mg: Optional[float] = Field(default=None, ge=0, le=50000)
    notes: Optional[str] = Field(default="", max_length=300)

    @field_validator("consumed_date")
    @classmethod
    def check_cdate(cls, v: str) -> str:
        return parse_valid_iso_date(v, "consumed_date")

    @field_validator("consumed_time")
    @classmethod
    def check_ctime(cls, v: str) -> str:
        if not TIME_HM_RE.match(v.strip()):
            raise ValueError("consumed_time must be HH:MM (24h).")
        return v.strip()


class DiaryUpdateRequest(BaseModel):
    meal_type: Optional[Literal["breakfast", "lunch", "dinner", "snacks"]] = None
    consumed_date: Optional[str] = None
    consumed_time: Optional[str] = None
    food_name: Optional[str] = Field(default=None, min_length=1, max_length=180)
    brand_or_region: Optional[str] = Field(default=None, max_length=120)
    food_category: Optional[str] = Field(default=None, max_length=100)
    quantity_value: Optional[float] = Field(default=None, gt=0, le=10000)
    quantity_unit: Optional[Literal["g", "ml", "piece", "bowl", "plate", "cup", "tbsp", "serving"]] = None
    grams_equivalent: Optional[float] = Field(default=None, gt=0, le=20000)
    calories_kcal: Optional[float] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=None, ge=0, le=2000)
    fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(default=None, ge=0, le=500)
    sugars_g: Optional[float] = Field(default=None, ge=0, le=1000)
    sat_fat_g: Optional[float] = Field(default=None, ge=0, le=500)
    sodium_mg: Optional[float] = Field(default=None, ge=0, le=50000)
    notes: Optional[str] = Field(default=None, max_length=300)
    entry_source: Optional[Literal["barcode_scan", "indian_db_manual", "custom_manual", "user_corrected"]] = None

    @field_validator("consumed_date")
    @classmethod
    def check_udate(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return parse_valid_iso_date(v, "consumed_date")

    @field_validator("consumed_time")
    @classmethod
    def check_utime(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not TIME_HM_RE.match(v.strip()):
            raise ValueError("consumed_time must be HH:MM (24h).")
        return v.strip()


class ScanHistoryCreateRequest(BaseModel):
    client_request_id: Optional[str] = Field(default=None, max_length=80)
    scan_type: Literal["barcode", "indian_lookup", "image_recognition_preview"]
    barcode: Optional[str] = Field(default="", max_length=40)
    scanned_food_name: str = Field(..., min_length=1, max_length=180)
    brand: Optional[str] = Field(default="", max_length=120)
    predicted_label: Optional[str] = Field(default="", max_length=120)
    confirmed_food_name: Optional[str] = Field(default="", max_length=180)
    confirmation_status: Literal["confirmed", "preview_only", "corrected"]
    nova_group: Optional[int] = Field(default=None, ge=1, le=4)
    food_category: Optional[str] = Field(default="", max_length=100)
    quantity_value: Optional[float] = Field(default=None, gt=0, le=10000)
    quantity_unit: Optional[str] = Field(default="", max_length=32)
    calories_kcal: Optional[float] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=None, ge=0, le=2000)
    fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(default=None, ge=0, le=500)
    confidence_pct: Optional[float] = Field(default=None, ge=0, le=100)
    diary_entry_id: Optional[int] = Field(default=None, ge=1)
    scanned_at: Optional[str] = Field(default=None, max_length=40)


class ScanHistoryLinkDiaryRequest(BaseModel):
    scan_id: Optional[int] = Field(default=None, ge=1)
    client_request_id: Optional[str] = Field(default=None, max_length=80)
    diary_entry_id: int = Field(..., ge=1)


class WaterCreateRequest(BaseModel):
    client_request_id: Optional[str] = Field(default=None, max_length=80)
    consumed_date: str
    consumed_time: str = "12:00"
    amount_ml: float = Field(..., gt=0, le=5000)
    notes: Optional[str] = Field(default="", max_length=200)

    @field_validator("consumed_date")
    @classmethod
    def check_wdate(cls, v: str) -> str:
        return parse_valid_iso_date(v, "consumed_date")

    @field_validator("consumed_time")
    @classmethod
    def check_wtime(cls, v: str) -> str:
        if not TIME_HM_RE.match(v.strip()):
            raise ValueError("consumed_time must be HH:MM (24h).")
        return v.strip()


class WaterUpdateRequest(BaseModel):
    consumed_date: Optional[str] = None
    consumed_time: Optional[str] = None
    amount_ml: Optional[float] = Field(default=None, gt=0, le=5000)
    notes: Optional[str] = Field(default=None, max_length=200)

    @field_validator("consumed_date")
    @classmethod
    def check_uwdate(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return parse_valid_iso_date(v, "consumed_date")

    @field_validator("consumed_time")
    @classmethod
    def check_uwtime(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not TIME_HM_RE.match(v.strip()):
            raise ValueError("consumed_time must be HH:MM (24h).")
        return v.strip()


class WeightCreateRequest(BaseModel):
    client_request_id: Optional[str] = Field(default=None, max_length=80)
    recorded_date: str
    recorded_time: str = "08:00"
    weight_kg: float = Field(..., ge=20, le=350)
    notes: Optional[str] = Field(default="", max_length=200)

    @field_validator("recorded_date")
    @classmethod
    def check_rdate(cls, v: str) -> str:
        return parse_valid_iso_date(v, "recorded_date")

    @field_validator("recorded_time")
    @classmethod
    def check_rtime(cls, v: str) -> str:
        if not TIME_HM_RE.match(v.strip()):
            raise ValueError("recorded_time must be HH:MM (24h).")
        return v.strip()


class WeightUpdateRequest(BaseModel):
    recorded_date: Optional[str] = None
    recorded_time: Optional[str] = None
    weight_kg: Optional[float] = Field(default=None, ge=20, le=350)
    notes: Optional[str] = Field(default=None, max_length=200)

    @field_validator("recorded_date")
    @classmethod
    def check_urdate(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return parse_valid_iso_date(v, "recorded_date")

    @field_validator("recorded_time")
    @classmethod
    def check_urtime(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not TIME_HM_RE.match(v.strip()):
            raise ValueError("recorded_time must be HH:MM (24h).")
        return v.strip()


class GoalsUpdateRequest(BaseModel):
    daily_calorie_goal: Optional[int] = Field(default=None, ge=800, le=6000)
    protein_goal_g: Optional[float] = Field(default=None, ge=10, le=400)
    carbs_goal_g: Optional[float] = Field(default=None, ge=10, le=800)
    fat_goal_g: Optional[float] = Field(default=None, ge=10, le=300)
    daily_water_goal_ml: Optional[int] = Field(default=None, ge=250, le=10000)
    apply_suggestions: bool = False


class FavoriteFoodCreateRequest(BaseModel):
    food_key: Optional[str] = Field(default="", max_length=160)
    source_type: Literal["indian_db", "open_food_facts", "custom_food"]
    database_record_id: Optional[str] = Field(default="", max_length=80)
    barcode: Optional[str] = Field(default="", max_length=40)
    food_name: str = Field(..., min_length=1, max_length=180)
    brand_or_region: Optional[str] = Field(default="", max_length=120)
    food_category: Optional[str] = Field(default="", max_length=100)
    basis: Literal["per_100g", "per_100ml", "per_serving"] = "per_100g"
    serving_quantity: float = Field(default=100, gt=0, le=10000)
    serving_unit: Literal["g", "ml", "piece", "bowl", "plate", "cup", "tbsp", "serving"] = "g"
    nova_group: Optional[int] = Field(default=None, ge=1, le=4)
    calories_kcal: Optional[float] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=None, ge=0, le=2000)
    fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(default=None, ge=0, le=500)
    sugars_g: Optional[float] = Field(default=None, ge=0, le=1000)
    sat_fat_g: Optional[float] = Field(default=None, ge=0, le=500)
    sodium_mg: Optional[float] = Field(default=None, ge=0, le=50000)
    nutrition_source_type: Literal["verified_database", "open_food_facts", "user_entered_estimate", "unverified_database"] = "verified_database"


class CustomFoodCreateRequest(BaseModel):
    client_request_id: Optional[str] = Field(default=None, max_length=80)
    food_name: str = Field(..., min_length=1, max_length=180)
    brand: Optional[str] = Field(default="", max_length=120)
    food_category: Optional[str] = Field(default="Custom Food", max_length=100)
    barcode: Optional[str] = Field(default="", max_length=40)
    item_kind: Literal["food", "packaged_product"] = "food"
    serving_size: float = Field(default=100, gt=0, le=10000)
    serving_unit: Literal["g", "ml", "piece", "bowl", "plate", "cup", "tbsp", "serving"] = "g"
    nutrition_basis: Literal["per_portion", "per_100g", "per_100ml"] = "per_portion"
    calories_kcal: Optional[float] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=None, ge=0, le=2000)
    fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(default=None, ge=0, le=500)
    sugars_g: Optional[float] = Field(default=None, ge=0, le=1000)
    sat_fat_g: Optional[float] = Field(default=None, ge=0, le=500)
    sodium_mg: Optional[float] = Field(default=None, ge=0, le=50000)
    notes: Optional[str] = Field(default="", max_length=300)


class CustomFoodUpdateRequest(BaseModel):
    food_name: Optional[str] = Field(default=None, min_length=1, max_length=180)
    brand: Optional[str] = Field(default=None, max_length=120)
    food_category: Optional[str] = Field(default=None, max_length=100)
    barcode: Optional[str] = Field(default=None, max_length=40)
    item_kind: Optional[Literal["food", "packaged_product"]] = None
    serving_size: Optional[float] = Field(default=None, gt=0, le=10000)
    serving_unit: Optional[Literal["g", "ml", "piece", "bowl", "plate", "cup", "tbsp", "serving"]] = None
    nutrition_basis: Optional[Literal["per_portion", "per_100g", "per_100ml"]] = None
    calories_kcal: Optional[float] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=None, ge=0, le=2000)
    fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(default=None, ge=0, le=500)
    sugars_g: Optional[float] = Field(default=None, ge=0, le=1000)
    sat_fat_g: Optional[float] = Field(default=None, ge=0, le=500)
    sodium_mg: Optional[float] = Field(default=None, ge=0, le=50000)
    notes: Optional[str] = Field(default=None, max_length=300)


class AccountDeleteRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    confirm_text: str = Field(..., min_length=1, max_length=40)


def require_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> tuple[dict, str]:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )
    user = get_user_by_token(creds.credentials, db_path=get_active_db_path())
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired or is invalid. Please log in again.",
        )
    return user, creds.credentials


router = APIRouter()


def build_auth_and_tracker_router() -> APIRouter:
    init_user_db(get_active_db_path())
    return router


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest):
    init_user_db(get_active_db_path())
    try:
        user, raw_token = create_user_account(req.email, req.full_name, req.password, db_path=get_active_db_path())
    except ValueError as exc:
        if str(exc) == "DUPLICATE_EMAIL":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        raise HTTPException(status_code=400, detail="Registration failed.")
    logger.info("Registered new account user_id=%s", user["id"])
    return {"access_token": raw_token, "token_type": "bearer", "user": user}


@router.post("/auth/login")
def login(req: LoginRequest):
    init_user_db(get_active_db_path())
    locked, retry_after = LOGIN_ATTEMPT_GUARD.is_locked(req.email)
    if locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Please wait {retry_after} seconds before retrying.",
            headers={"Retry-After": str(retry_after)},
        )
    res = authenticate_user(req.email, req.password, db_path=get_active_db_path())
    if res is None:
        now_locked, fail_retry = LOGIN_ATTEMPT_GUARD.record_failure(req.email)
        logger.warning("Failed login attempt for normalized email domain")
        if now_locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Please wait {fail_retry} seconds before retrying.",
                headers={"Retry-After": str(fail_retry)},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    user, raw_token = res
    LOGIN_ATTEMPT_GUARD.clear_account(req.email)
    purge_expired_sessions(db_path=get_active_db_path())
    logger.info("Authenticated session for user_id=%s", user["id"])
    return {"access_token": raw_token, "token_type": "bearer", "user": user}


@router.post("/auth/logout")
def logout(auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, raw_token = auth_ctx
    revoked = revoke_session_token(raw_token, db_path=get_active_db_path())
    logger.info("Logged out session user_id=%s revoked=%s", user["id"], revoked)
    return {"ok": True, "logged_out": revoked}


@router.post("/auth/change-password")
def change_password(req: ChangePasswordRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, raw_token = auth_ctx
    ok = change_user_password(user["id"], req.current_password, req.new_password, raw_token, db_path=get_active_db_path())
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    return {"ok": True, "message": "Password updated and other sessions revoked."}


@router.get("/auth/me")
def me(auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    return {"user": user}


@router.get("/profile")
def get_profile(auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    return {"user": user, "profile": user["profile"]}


@router.put("/profile")
def update_profile(req: ProfileUpdateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    payload = req.model_dump(exclude_unset=True)
    updated_prof = upsert_health_profile(user["id"], payload, db_path=get_active_db_path())
    refreshed_user = get_user_by_token(auth_ctx[1], db_path=get_active_db_path())
    return {"user": refreshed_user or user, "profile": updated_prof}


@router.get("/diary")
def get_diary(
    date: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    meal_type: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    entries = list_diary_entries(
        user["id"],
        consumed_date=validate_query_date(date, "date"),
        start_date=validate_query_date(start_date, "start_date"),
        end_date=validate_query_date(end_date, "end_date"),
        meal_type=meal_type,
        food_category=category,
        entry_source=source,
        limit=limit,
        db_path=get_active_db_path(),
    )
    return {"total": len(entries), "entries": entries}


@router.post("/diary", status_code=status.HTTP_201_CREATED)
def post_diary(req: DiaryCreateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    entry, created = create_diary_entry(user["id"], req.model_dump(), db_path=get_active_db_path())
    return {"created": created, "entry": entry}


@router.put("/diary/{entry_id}")
def put_diary(
    req: DiaryUpdateRequest,
    entry_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    updated = update_diary_entry(user["id"], entry_id, req.model_dump(exclude_unset=True), db_path=get_active_db_path())
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food diary entry not found.")
    return {"entry": updated}


@router.delete("/diary/{entry_id}")
def remove_diary(
    entry_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    deleted = delete_diary_entry(user["id"], entry_id, db_path=get_active_db_path())
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food diary entry not found.")
    return {"ok": True, "deleted_id": entry_id}


@router.get("/history")
def get_history(
    date: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    scan_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    items = list_scan_history(
        user["id"],
        date_prefix=date,
        food_category=category,
        scan_type=scan_type,
        limit=limit,
        db_path=get_active_db_path(),
    )
    return {"total": len(items), "items": items}


@router.post("/history", status_code=status.HTTP_201_CREATED)
def post_history(req: ScanHistoryCreateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    if req.scan_type == "image_recognition_preview" and req.confirmation_status == "confirmed" and not req.confirmed_food_name.strip():
        raise HTTPException(
            status_code=400,
            detail="Image recognition predictions cannot be recorded as confirmed without a confirmed food name.",
        )
    item, created = create_scan_history_record(user["id"], req.model_dump(), db_path=get_active_db_path())
    return {"created": created, "item": item}


@router.post("/history/link-diary")
def post_history_link_diary(
    req: ScanHistoryLinkDiaryRequest,
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    if req.scan_id is None and not (req.client_request_id or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either scan_id or client_request_id is required.",
        )
    linked = link_scan_history_to_diary(
        user["id"],
        diary_entry_id=req.diary_entry_id,
        scan_id=req.scan_id,
        client_request_id=req.client_request_id,
        db_path=get_active_db_path(),
    )
    if linked is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Matching scan history or diary entry not found.",
        )
    return {"ok": True, "item": linked}


@router.delete("/history/{scan_id}")
def remove_history(
    scan_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    deleted = delete_scan_history_record(user["id"], scan_id, db_path=get_active_db_path())
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan history item not found.")
    return {"ok": True, "deleted_id": scan_id}


@router.get("/dashboard/summary")
def dashboard_summary(
    date: Optional[str] = Query(default=None),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    valid_d = validate_query_date(date, "date")
    return compute_dashboard_summary(user["id"], target_date_str=valid_d, db_path=get_active_db_path())


@router.get("/water")
def get_water(
    date: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    return list_water_entries(
        user["id"],
        consumed_date=validate_query_date(date, "date"),
        start_date=validate_query_date(start_date, "start_date"),
        end_date=validate_query_date(end_date, "end_date"),
        limit=limit,
        db_path=get_active_db_path(),
    )


@router.post("/water", status_code=status.HTTP_201_CREATED)
def post_water(req: WaterCreateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    entry, created = create_water_entry(user["id"], req.model_dump(), db_path=get_active_db_path())
    return {"created": created, "entry": entry}


@router.put("/water/{entry_id}")
def put_water(
    req: WaterUpdateRequest,
    entry_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    updated = update_water_entry(user["id"], entry_id, req.model_dump(exclude_unset=True), db_path=get_active_db_path())
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Water entry not found.")
    return {"entry": updated}


@router.delete("/water/{entry_id}")
def remove_water(
    entry_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    deleted = delete_water_entry(user["id"], entry_id, db_path=get_active_db_path())
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Water entry not found.")
    return {"ok": True, "deleted_id": entry_id}


@router.get("/weight")
def get_weight(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    limit: int = Query(default=120, ge=1, le=365),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    return list_weight_entries(
        user["id"],
        start_date=validate_query_date(start_date, "start_date"),
        end_date=validate_query_date(end_date, "end_date"),
        limit=limit,
        db_path=get_active_db_path(),
    )


@router.post("/weight", status_code=status.HTTP_201_CREATED)
def post_weight(req: WeightCreateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    entry, created = create_weight_entry(user["id"], req.model_dump(), db_path=get_active_db_path())
    return {"created": created, "entry": entry}


@router.put("/weight/{entry_id}")
def put_weight(
    req: WeightUpdateRequest,
    entry_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    updated = update_weight_entry(user["id"], entry_id, req.model_dump(exclude_unset=True), db_path=get_active_db_path())
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Weight entry not found.")
    return {"entry": updated}


@router.delete("/weight/{entry_id}")
def remove_weight(
    entry_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    deleted = delete_weight_entry(user["id"], entry_id, db_path=get_active_db_path())
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Weight entry not found.")
    return {"ok": True, "deleted_id": entry_id}


@router.get("/goals")
def get_goals(auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    return get_user_goals(user["id"], db_path=get_active_db_path())


@router.put("/goals")
def put_goals(req: GoalsUpdateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    goals = update_user_goals(user["id"], req.model_dump(exclude_unset=True), db_path=get_active_db_path())
    refreshed_user = get_user_by_token(auth_ctx[1], db_path=get_active_db_path())
    return {"goals": goals, "user": refreshed_user or user}


@router.get("/favorites")
def get_favorites(
    limit: int = Query(default=100, ge=1, le=200),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    items = list_favorite_foods(user["id"], limit=limit, db_path=get_active_db_path())
    return {"total": len(items), "items": items}


@router.post("/favorites", status_code=status.HTTP_201_CREATED)
def post_favorite(req: FavoriteFoodCreateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    item, created = add_favorite_food(user["id"], req.model_dump(), db_path=get_active_db_path())
    return {"created": created, "item": item}


@router.delete("/favorites/{fav_id}")
def remove_favorite(
    fav_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    deleted = delete_favorite_food(user["id"], fav_id, db_path=get_active_db_path())
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Favorite food not found.")
    return {"ok": True, "deleted_id": fav_id}


@router.get("/custom-foods")
def get_custom_foods(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=100, ge=1, le=200),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    items = list_custom_foods(user["id"], q=q, limit=limit, db_path=get_active_db_path())
    return {"total": len(items), "items": items}


@router.post("/custom-foods", status_code=status.HTTP_201_CREATED)
def post_custom_food(req: CustomFoodCreateRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    item, created = create_custom_food(user["id"], req.model_dump(), db_path=get_active_db_path())
    return {"created": created, "item": item}


@router.put("/custom-foods/{food_id}")
def put_custom_food(
    req: CustomFoodUpdateRequest,
    food_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    try:
        updated = update_custom_food(user["id"], food_id, req.model_dump(exclude_unset=True), db_path=get_active_db_path())
    except ValueError as exc:
        if str(exc) == "DUPLICATE_CUSTOM_FOOD":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A custom food with this name/brand or barcode already exists.")
        raise HTTPException(status_code=400, detail="Could not update custom food.")
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom food not found.")
    return {"item": updated}


@router.delete("/custom-foods/{food_id}")
def remove_custom_food(
    food_id: int = FastApiPath(..., ge=1),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    deleted = delete_custom_food(user["id"], food_id, db_path=get_active_db_path())
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom food not found.")
    return {"ok": True, "deleted_id": food_id}


@router.get("/reports/summary")
def reports_summary(
    period: Literal["weekly", "monthly"] = Query(default="weekly"),
    date: Optional[str] = Query(default=None),
    auth_ctx: tuple[dict, str] = Depends(require_current_user),
):
    user, _ = auth_ctx
    valid_d = validate_query_date(date, "date")
    return compute_nutrition_report(user["id"], period=period, target_date_str=valid_d, db_path=get_active_db_path())


@router.get("/account/privacy")
def account_privacy_info():
    return {
        "storage_location": "Local NutriScan SQLite database (user_data/nutriscan_users_v1.db), separate from nutrition and image datasets.",
        "data_collected": [
            {"category": "Account Identity", "fields": "email, full_name, scrypt password hash", "purpose": "Private account authentication & session scoping"},
            {"category": "Health Profile & Goals", "fields": "optional age, sex, height, weight, activity level, fitness goal, calorie/macro/water targets", "purpose": "Daily progress comparisons & opt-in target estimation"},
            {"category": "Nutrition & Activity Logs", "fields": "food diary entries, water intake logs, weight logs, favorite foods, custom foods, scan history", "purpose": "User-private food tracking, charts & weekly/monthly reports"},
        ],
        "external_services": "Only scanned barcode numbers are queried against Open Food Facts when you scan a product. Your diary, profile, water, weight, and custom food records are never uploaded to third-party services.",
        "user_controls": [
            "GET /account/export — download all personal records in JSON",
            "POST /account/delete — permanently erase your account and all logs after password + explicit text confirmation",
        ],
    }


@router.get("/account/export")
def export_my_account_data(auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    data = export_user_account_data(user["id"], db_path=get_active_db_path())
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    return data


@router.post("/account/delete")
def delete_my_account(req: AccountDeleteRequest, auth_ctx: tuple[dict, str] = Depends(require_current_user)):
    user, _ = auth_ctx
    if req.confirm_text.strip() != "DELETE MY ACCOUNT":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation text must match 'DELETE MY ACCOUNT' exactly.",
        )
    deleted = delete_user_account(user["id"], req.current_password, db_path=get_active_db_path())
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    logger.info("User account deleted permanently user_id=%s", user["id"])
    return {"ok": True, "deleted_user_id": user["id"], "message": "Your account and all associated records have been permanently deleted."}
