SHELL := /bin/bash
.DEFAULT_GOAL := help

PY := uv run
WEB := pnpm --filter @gramlens/web
BUN ?= $(HOME)/.bun/bin/bun

.PHONY: help install data seed dev dev-api dev-web test test-api test-web lint lint-api lint-web check smoke-providers eval migrate auth-password build clean android-typecheck android-build

help:
	@echo "GramLens targets:"
	@echo "  make install          Install Python + Node dependencies"
	@echo "  make data             Build data/nutrition.db from public curated data"
	@echo "  make seed             Create/update the local user + kitchenware presets"
	@echo "  make dev              Run FastAPI (:8000) and Next.js (:3000)"
	@echo "  make test             Run pytest + web vitest"
	@echo "  make lint             Run ruff + eslint + tsc"
	@echo "  make smoke-providers  Tiny live provider checks (no keys printed)"
	@echo "  make eval             Gold-set metrics/regression gate"
	@echo "  make migrate          Apply Alembic migrations"
	@echo "  make auth-password    Generate an Argon2id hash for APP_PASSWORD_HASH"
	@echo "  make android-typecheck Typecheck the NitroUI Android client"
	@echo "  make android-build    Build the Android debug APK"

install:
	uv sync
	pnpm install

data:
	$(PY) python scripts/build_nutrition_db.py

seed:
	$(PY) python scripts/seed_dev.py

dev:
	@echo "API :8000  ·  Web :3000"
	@trap 'kill 0' EXIT; \
		$(PY) uvicorn app.main:app --app-dir apps/api --reload --port 8000 & \
		$(WEB) dev & \
		wait

dev-api:
	$(PY) uvicorn app.main:app --app-dir apps/api --reload --port 8000

dev-web:
	$(WEB) dev

test: test-api test-web

test-api:
	$(PY) pytest

test-web:
	$(WEB) test

check:
	$(PY) python scripts/check_repo.py

lint: check lint-api lint-web

lint-api:
	$(PY) ruff check apps/api scripts

lint-web:
	$(WEB) lint
	$(WEB) typecheck

smoke-providers:
	$(PY) python scripts/smoke_providers.py

eval:
	$(PY) python scripts/eval_gold.py

migrate:
	$(PY) alembic -c alembic.ini upgrade head

auth-password:
	@$(PY) python -c "from argon2 import PasswordHasher; import getpass; print(PasswordHasher().hash(getpass.getpass('Password: ')))"

build:
	$(WEB) build

android-typecheck:
	cd apps/android && $(BUN) run typecheck

android-build:
	cd apps/android && $(BUN) run android --build-only

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache apps/web/.next
