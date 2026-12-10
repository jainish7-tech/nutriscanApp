from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import joblib
from pathlib import Path

from auth_and_tracker_routes import build_auth_and_tracker_router
from indian_food_service import (
    DEFAULT_DB_PATH,
    get_indian_food_by_id,
    load_indian_food_index,
    search_indian_foods,
)
from security_middleware import (
    API_RATE_LIMITER,
    extract_client_ip,
    get_allowed_cors_origins,
    get_rate_limit_rule,
    is_https_enforced,
)

app = FastAPI(
    title="NutriScan AI API",
    description="NOVA Food Classification, Indian Food Database & User Tracker API",
    version="3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_cors_origins(),
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

MAX_REQUEST_BODY_BYTES = 1_048_576  # 1 MiB safety limit against oversized JSON payloads


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    # 1. Production HTTPS enforcement (when enabled behind TLS proxy or native TLS)
    if is_https_enforced() and request.url.path != "/health":
        proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
        if proto != "https":
            return JSONResponse(
                status_code=403,
                content={"detail": "HTTPS is required for all NutriScan API requests in production mode."},
            )

    # 2. Request size guard
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request payload exceeds maximum allowed size (1 MB)."},
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})

    # 3. Sliding-window per-IP rate limiting (exempt /health probes)
    if request.url.path != "/health":
        client_ip = extract_client_ip(request.headers, request.client.host if request.client else "unknown")
        bucket, max_req, win_s = get_rate_limit_rule(request.url.path)
        allowed, retry_after = API_RATE_LIMITER.check(f"{bucket}:{client_ip}", max_req, win_s)
        if not allowed:
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry_after)},
                content={"detail": f"Too many requests. Please wait {retry_after} seconds and try again."},
            )

    response = await call_next(request)

    # 4. Security response headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/auth/") or request.url.path.startswith("/account/"):
        response.headers["Cache-Control"] = "no-store"
    if is_https_enforced():
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    return response


@app.exception_handler(Exception)
async def safe_unhandled_exception_handler(request: Request, exc: Exception):
    # Never expose internal stack traces, SQL errors, or filesystem paths to API clients
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again cleanly."},
    )


app.include_router(build_auth_and_tracker_router())

MODEL_PATH = Path(__file__).parent / "models" / "nova_model.joblib"
model = joblib.load(MODEL_PATH)

indian_food_index = (
    load_indian_food_index(DEFAULT_DB_PATH) if DEFAULT_DB_PATH.exists() else None
)


class ProductInput(BaseModel):
    ingredients: str = Field(..., max_length=15000)


@app.get("/")
def home():
    return {"message": "NutriScan AI API is running"}


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "model_loaded": model is not None,
        "indian_food_db_loaded": indian_food_index is not None,
        "indian_food_records": indian_food_index.filters_summary["total_records"]
        if indian_food_index is not None
        else 0,
        "user_db_ready": True,
        "https_enforced": is_https_enforced(),
    }


@app.post("/predict")
def predict(data: ProductInput):
    ingredients = data.ingredients.strip()

    if not ingredients:
        raise HTTPException(
            status_code=400,
            detail="Ingredients cannot be empty",
        )

    prediction = int(model.predict([ingredients])[0])

    return {
        "ingredients": ingredients,
        "nova_group": prediction,
        "message": f"Predicted NOVA Group {prediction}",
    }


@app.get("/indian-foods/filters")
def indian_food_filters():
    if indian_food_index is None:
        raise HTTPException(
            status_code=503,
            detail="Indian food database v3 is not loaded",
        )
    return indian_food_index.filters_summary


@app.get("/indian-foods/search")
def indian_food_search(
    q: str = Query(default="", description="Search query (Indian, English, or alt name)"),
    region: str = Query(default="", description="Regional cuisine filter"),
    category: str = Query(default="", description="Food category filter"),
    dietary_type: str = Query(default="", description="vegetarian / non_vegetarian / eggetarian / unverified"),
    record_type: str = Query(default="", description="traditional_food / recipe / packaged_product"),
    basis: str = Query(default="", description="per_100g / per_100ml"),
    include_flagged: bool = Query(default=True, description="Include records flagged for review"),
    dedupe: bool = Query(default=True, description="Collapse duplicate (name, brand) candidates and diversify ranking"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
):
    if indian_food_index is None:
        raise HTTPException(
            status_code=503,
            detail="Indian food database v3 is not loaded",
        )
    return search_indian_foods(
        indian_food_index,
        q=q,
        region=region,
        category=category,
        dietary_type=dietary_type,
        record_type=record_type,
        basis=basis,
        include_flagged=include_flagged,
        dedupe=dedupe,
        limit=limit,
        offset=offset,
    )


@app.get("/indian-foods/{record_id}")
def indian_food_detail(record_id: str):
    if indian_food_index is None:
        raise HTTPException(
            status_code=503,
            detail="Indian food database v2 is not loaded",
        )
    record = get_indian_food_by_id(indian_food_index, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Indian food record not found")
    return record
