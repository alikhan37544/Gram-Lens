# GramLens production image: FastAPI + Next.js PWA in one container.
# One Machine, one volume, one origin. Fly routes 443 -> :3000 (Next),
# and Next rewrites /api/* to Uvicorn on 127.0.0.1:8000.

# --- Web build -------------------------------------------------------------
FROM node:22-slim AS web

ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /repo

RUN npm install -g pnpm@12.26.0

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/package.json
RUN pnpm install --frozen-lockfile

COPY apps/web apps/web
RUN pnpm --filter @gramlens/web build

# --- Runtime ---------------------------------------------------------------
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/app/.venv/bin:$PATH" \
    NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production

WORKDIR /app

ARG TARGETARCH=amd64
ARG NODE_VERSION=22.23.5

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl xz-utils tzdata \
    && rm -rf /var/lib/apt/lists/*

# Official Node binary, so the runtime base stays Python and both services
# share one process tree.
RUN case "$TARGETARCH" in \
      amd64) node_arch=x64 ;; \
      arm64) node_arch=arm64 ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac \
    && curl -fsSL "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${node_arch}.tar.xz" \
       -o /tmp/node.tar.xz \
    && tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1 --no-same-owner \
    && rm /tmp/node.tar.xz \
    && node --version

# Install uv, then Python dependencies from the lockfile only.
COPY pyproject.toml uv.lock README.md ./
RUN pip install --no-cache-dir uv==0.13.13 \
    && uv sync --frozen --no-dev

COPY apps/api ./apps/api
COPY packages ./packages
COPY scripts ./scripts
COPY data/public ./data/public
COPY alembic.ini ./

# Build the read-only nutrition DB into the image.
RUN python scripts/build_nutrition_db.py --out /app/data/nutrition.db

# Next standalone server. outputFileTracingRoot puts it under apps/web/.
COPY --from=web /repo/apps/web/.next/standalone ./web
COPY --from=web /repo/apps/web/.next/static ./web/apps/web/.next/static
COPY --from=web /repo/apps/web/public ./web/apps/web/public
COPY scripts/start_container.sh ./start_container.sh

RUN chmod +x /app/start_container.sh \
    && mkdir -p /data/photos \
    && chown -R nobody:nogroup /data /app/web

USER nobody
EXPOSE 3000

# Uvicorn stays internal. Next is the only process Fly talks to.
CMD ["/app/start_container.sh"]
