# GramLens API image. The Next.js PWA deploys separately (Vercel or any Node host).
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install uv, then dependencies from the lockfile only.
COPY pyproject.toml uv.lock README.md ./
RUN pip install --no-cache-dir uv==0.13.13 \
    && uv sync --frozen --no-dev

COPY apps/api ./apps/api
COPY packages ./packages
COPY scripts ./scripts
COPY data/public ./data/public
COPY alembic.ini ./

# Build the read-only nutrition DB into the image.
RUN python scripts/build_nutrition_db.py --output /app/data/nutrition.db

ENV APP_ENV=production \
    DATA_DIR=/data \
    DATABASE_URL=sqlite:////data/app.db \
    NUTRITION_DB_PATH=/app/data/nutrition.db \
    PHOTO_STORAGE_DIR=/data/photos \
    VLM_PROVIDER=deepinfra \
    VLM_FALLBACK_CHAIN=none \
    ALLOW_FALLBACKS=false \
    ALLOW_OPENCODE_GO=false \
    SEARCH_PROVIDER=none

RUN mkdir -p /data/photos && chown -R nobody:nogroup /data

USER nobody
EXPOSE 8000

# One worker: the in-process job runner and SQLite writes assume a single process.
CMD ["sh", "-c", "alembic -c alembic.ini upgrade head && uvicorn app.main:app --app-dir apps/api --host 0.0.0.0 --port 8000 --workers 1"]
