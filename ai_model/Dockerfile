FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NUTRISCAN_ENV=production \
    NUTRISCAN_TRUST_PROXY=1 \
    NUTRISCAN_DATA_DIR=/data

WORKDIR /app

RUN useradd --create-home --shell /bin/bash nutriscan && \
    mkdir -p /data /data/backups && \
    chown -R nutriscan:nutriscan /app /data

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY api.py user_db.py tracker_db.py auth_and_tracker_routes.py security_middleware.py db_backup.py indian_food_service.py ./
COPY models/nova_model.joblib ./models/nova_model.joblib
COPY dataset/processed/nutriscan_indian_food_database_v3.csv ./dataset/processed/nutriscan_indian_food_database_v3.csv

RUN chown -R nutriscan:nutriscan /app

USER nutriscan

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os, urllib.request; p = os.getenv('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{p}/health', timeout=4).read()" || exit 1

# Single worker mandatory while using embedded SQLite + in-memory rate limiter
CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers"]
