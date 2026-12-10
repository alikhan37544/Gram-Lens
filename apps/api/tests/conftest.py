"""Shared test fixtures. No network calls, temp DBs/dirs only."""

from __future__ import annotations

import io
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import hash_password  # noqa: E402

TEST_PASSWORD = "test-password-123"
TEST_HASH = hash_password(TEST_PASSWORD)
TEST_SECRET = "test-session-secret-0123456789abcdef0123456789abcdef"


def _write_env(path: Path, tmp_path: Path, extra: dict[str, str] | None = None) -> Path:
    data_dir = tmp_path / "data"
    values = {
        "APP_ENV": "development",
        "APP_NAME": "GramLens",
        "APP_BASE_URL": "http://localhost:3000",
        "API_BASE_URL": "http://localhost:8000",
        "TIMEZONE": "Asia/Kolkata",
        "LOG_LEVEL": "WARNING",
        "APP_PASSWORD": "",
        "APP_PASSWORD_HASH": TEST_HASH,
        "SESSION_SECRET": TEST_SECRET,
        "SESSION_COOKIE_NAME": "gramlens_session",
        "DATA_DIR": str(data_dir),
        "DATABASE_URL": f"sqlite:///{data_dir / 'app.db'}",
        "NUTRITION_DB_PATH": str(data_dir / "nutrition.db"),
        "PHOTO_STORAGE_DIR": str(data_dir / "photos"),
        "MAX_PHOTOS_PER_MEAL": "4",
        "MAX_PHOTOS_SCALE_MODE": "8",
        "MAX_UPLOAD_MB": "10",
        "LABEL_MAX_EDGE": "1280",
        "IMAGE_MAX_EDGE": "1024",
        "IMAGE_QUALITY": "0.8",
        "VLM_PROVIDER": "mock",
        "VLM_FALLBACK_CHAIN": "none",
        "ALLOW_FALLBACKS": "false",
        "ALLOW_OPENCODE_GO": "false",
        "VLM_REASONING_EFFORT": "none",
        "VLM_MAX_OUTPUT_TOKENS": "1600",
        "VLM_TEMPERATURE": "0.2",
        "VLM_TIMEOUT_SECONDS": "12",
        "VLM_MAX_RETRIES": "1",
        "VLM_TOTAL_TIMEOUT_SECONDS": "30",
        "DEEPINFRA_API_KEY": "",
        "DEEPINFRA_BASE_URL": "https://api.deepinfra.com/v1/openai",
        "DEEPINFRA_MODEL": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
        "DEEPINFRA_SERVICE_TIER": "standard",
        "DEEPINFRA_PROMPT_CACHE_KEY": "gramlens-stage1-v1",
        "DEEPINFRA_TIMEOUT_SECONDS": "12",
        "MIMO_API_KEY": "",
        "MIMO_BASE_URL": "https://token-plan-sgp.xiaomimimo.com/v1",
        "MIMO_MODEL": "mimo-v2.6-flash",
        "MIMO_REASONING_EFFORT": "none",
        "MIMO_TIMEOUT_SECONDS": "8",
        "OPENCODE_GO_API_KEY": "",
        "OPENCODE_GO_BASE_URL": "https://opencode.ai/inference/go/openai/v1",
        "OPENCODE_GO_MODEL": "deepseek-v4.1-flash",
        "OPENCODE_GO_REASONING_EFFORT": "none",
        "OPENCODE_GO_USER_AGENT": "gramlens/0.1",
        "OPENCODE_GO_TIMEOUT_SECONDS": "8",
        "SEARCH_PROVIDER": "none",
        "DAILY_COST_CAP_USD": "0.50",
        "MONTHLY_COST_CAP_USD": "10.00",
        "MAX_COST_PER_MEAL_USD": "0.005",
        "RUN_JOBS_INLINE": "true",
        "ALLOW_DEMO": "true",
    }
    if extra:
        values.update(extra)
    text = "\n".join(f"{key}={value}" for key, value in values.items()) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


# Point module-level app creation (import app.main) at a safe bootstrap env.
_BOOTSTRAP_DIR = Path(tempfile.mkdtemp(prefix="gramlens-bootstrap-"))
_write_env(_BOOTSTRAP_DIR / ".env", _BOOTSTRAP_DIR)
import os  # noqa: E402

os.environ.setdefault("ENV_FILE", str(_BOOTSTRAP_DIR / ".env"))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def build_nutrition_db(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE foods (
          id TEXT PRIMARY KEY,
          source TEXT NOT NULL,
          source_id TEXT,
          name TEXT NOT NULL,
          brand TEXT,
          aliases_text TEXT,
          category TEXT,
          description TEXT,
          serving_size_g REAL,
          density_g_ml REAL,
          edible_portion REAL NOT NULL DEFAULT 1.0,
          state TEXT,
          preparation TEXT,
          energy_kcal_100g REAL,
          protein_g_100g REAL,
          carb_g_100g REAL,
          fat_g_100g REAL,
          fiber_g_100g REAL,
          sugar_g_100g REAL,
          sodium_mg_100g REAL,
          sat_fat_g_100g REAL,
          trans_fat_g_100g REAL,
          cholesterol_mg_100g REAL,
          micros_json TEXT,
          allergens_json TEXT,
          source_url TEXT,
          license TEXT,
          confidence REAL,
          baseline_oil_g_per_100g REAL NOT NULL DEFAULT 0,
          oil_basis TEXT NOT NULL DEFAULT 'unknown',
          updated_at TEXT
        );
        CREATE TABLE food_aliases (
          food_id TEXT NOT NULL,
          alias TEXT NOT NULL,
          lang TEXT,
          script TEXT,
          source TEXT
        );
        CREATE TABLE food_portions (
          id TEXT PRIMARY KEY,
          food_id TEXT NOT NULL,
          unit TEXT NOT NULL,
          grams REAL,
          ml REAL,
          description TEXT,
          source TEXT
        );
        CREATE TABLE recipes (
          id TEXT PRIMARY KEY,
          source TEXT NOT NULL,
          source_id TEXT,
          name TEXT NOT NULL,
          aliases_json TEXT,
          cuisine TEXT,
          region TEXT,
          serving_unit TEXT,
          serving_grams REAL,
          energy_kcal_100g REAL,
          protein_g_100g REAL,
          carb_g_100g REAL,
          fat_g_100g REAL,
          fiber_g_100g REAL,
          sodium_mg_100g REAL,
          baseline_oil_g_per_100g REAL,
          oil_basis TEXT NOT NULL DEFAULT 'included',
          ingredients_json TEXT,
          source_url TEXT,
          license TEXT,
          qa_json TEXT
        );
        CREATE VIRTUAL TABLE foods_fts USING fts5(
          name, brand, aliases_text, content='foods', content_rowid='rowid'
        );
        CREATE TRIGGER foods_ai AFTER INSERT ON foods BEGIN
          INSERT INTO foods_fts(rowid, name, brand, aliases_text)
          VALUES (new.rowid, new.name, new.brand, new.aliases_text);
        END;
        CREATE TRIGGER foods_ad AFTER DELETE ON foods BEGIN
          INSERT INTO foods_fts(foods_fts, rowid, name, brand, aliases_text)
          VALUES ('delete', old.rowid, old.name, old.brand, old.aliases_text);
        END;
        CREATE TRIGGER foods_au AFTER UPDATE ON foods BEGIN
          INSERT INTO foods_fts(foods_fts, rowid, name, brand, aliases_text)
          VALUES ('delete', old.rowid, old.name, old.brand, old.aliases_text);
          INSERT INTO foods_fts(rowid, name, brand, aliases_text)
          VALUES (new.rowid, new.name, new.brand, new.aliases_text);
        END;
        CREATE TABLE manifest (key TEXT PRIMARY KEY, value TEXT);
        """
    )
    recipes = [
        (
            "recipe:dal_tadka",
            "gramlens_curated",
            "dal-tadka-1",
            "Dal tadka",
            '["dal", "dhal", "dal fry"]',
            "Indian",
            "North",
            "katori",
            180.0,
            116.0,
            5.5,
            14.0,
            4.2,
            3.5,
            250.0,
            3.0,
            "included",
        ),
        (
            "recipe:cooked_rice",
            "gramlens_curated",
            "rice-1",
            "Cooked rice",
            '["rice", "chawal", "steamed rice"]',
            "Indian",
            "North",
            "katori",
            150.0,
            130.0,
            2.7,
            28.0,
            0.4,
            0.6,
            2.0,
            1.0,
            "included",
        ),
        (
            "recipe:roti",
            "gramlens_curated",
            "roti-1",
            "Roti",
            '["chapati", "phulka"]',
            "Indian",
            "North",
            "piece",
            45.0,
            297.0,
            8.0,
            50.0,
            7.0,
            4.0,
            300.0,
            2.0,
            "included",
        ),
        (
            "recipe:paneer_butter_masala",
            "gramlens_curated",
            "paneer-1",
            "Paneer butter masala",
            '["paneer curry"]',
            "Indian",
            "North",
            "katori",
            180.0,
            180.0,
            6.0,
            8.0,
            14.0,
            1.5,
            400.0,
            5.0,
            "included",
        ),
    ]
    conn.executemany(
        "INSERT INTO recipes(id, source, source_id, name, aliases_json, cuisine, region, "
        "serving_unit, serving_grams, energy_kcal_100g, protein_g_100g, carb_g_100g, "
        "fat_g_100g, fiber_g_100g, sodium_mg_100g, baseline_oil_g_per_100g, oil_basis) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        recipes,
    )
    foods = [
        (
            "food:curd",
            "usda",
            "curd-1",
            "Curd, plain",
            None,
            "curd,yogurt,dahi",
            "dairy",
            100.0,
            1.03,
            "cooked",
            None,
            98.0,
            3.5,
            4.5,
            4.3,
            0.0,
            4.5,
            45.0,
            2.7,
            0.2,
            0.95,
            0.0,
            "none",
        ),
        (
            "food:paneer",
            "usda",
            "paneer-1",
            "Paneer, full fat",
            None,
            "paneer,cottage cheese",
            "dairy",
            50.0,
            1.02,
            "raw",
            None,
            265.0,
            18.0,
            3.0,
            20.0,
            0.0,
            3.0,
            20.0,
            13.0,
            0.8,
            0.9,
            0.0,
            "none",
        ),
        (
            "food:banana",
            "usda",
            "banana-1",
            "Banana, raw",
            None,
            "banana,kela",
            "fruit",
            118.0,
            0.94,
            "raw",
            "raw",
            89.0,
            1.1,
            22.8,
            0.3,
            2.6,
            12.2,
            1.0,
            0.1,
            0.0,
            0.95,
            0.0,
            "none",
        ),
        (
            "food:bread",
            "usda",
            "bread-1",
            "Whole-wheat bread",
            None,
            "bread | whole wheat bread | toast | brown bread",
            "bread",
            30.0,
            0.4,
            "cooked",
            "baked",
            250.0,
            10.0,
            45.0,
            4.0,
            6.0,
            2.0,
            300.0,
            1.0,
            0.0,
            0.95,
            0.0,
            "none",
        ),
        (
            "food:egg",
            "gramlens_curated",
            "egg-1",
            "Boiled egg",
            None,
            "egg | eggs | boiled egg | whole egg",
            "egg",
            50.0,
            1.0,
            "cooked",
            "boiled",
            155.0,
            13.0,
            1.1,
            10.6,
            0.0,
            1.1,
            124.0,
            3.3,
            0.0,
            0.95,
            0.0,
            "none",
        ),
    ]
    conn.executemany(
        "INSERT INTO foods(id, source, source_id, name, brand, aliases_text, category, "
        "serving_size_g, density_g_ml, state, preparation, energy_kcal_100g, protein_g_100g, "
        "carb_g_100g, fat_g_100g, fiber_g_100g, sugar_g_100g, sodium_mg_100g, "
        "sat_fat_g_100g, trans_fat_g_100g, confidence, baseline_oil_g_per_100g, oil_basis) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        foods,
    )
    conn.executemany(
        "INSERT INTO food_aliases(food_id, alias) VALUES(?, ?)",
        [
            ("food:curd", "dahi"),
            ("food:curd", "yogurt"),
            ("food:paneer", "cottage cheese"),
            ("food:banana", "kela"),
            ("food:bread", "bread"),
            ("food:bread", "whole wheat bread"),
            ("food:bread", "toast"),
            ("food:egg", "egg"),
            ("food:egg", "eggs"),
            ("food:egg", "boiled egg"),
        ],
    )
    conn.execute("INSERT INTO manifest(key, value) VALUES('version', 'test-db-1')")
    conn.commit()
    conn.close()
    return path


def write_env(tmp_path: Path, extra: dict[str, str] | None = None) -> Path:
    return _write_env(tmp_path / ".env", tmp_path, extra)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    build_nutrition_db(tmp_path / "data" / "nutrition.db")
    env = write_env(tmp_path)
    return Settings(_env_file=env)


@pytest.fixture
def webapp(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(webapp):
    with TestClient(webapp) as test_client:
        yield test_client


def login(client: TestClient, password: str = TEST_PASSWORD) -> str:
    csrf = client.get("/api/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/auth/login", json={"password": password}, headers={"X-CSRF-Token": csrf}
    )
    assert response.status_code == 200, response.text
    return client.get("/api/auth/me").json()["csrf_token"]


def png_image(color: tuple[int, int, int] = (220, 180, 120)) -> bytes:
    image = Image.new("RGB", (160, 120), color)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def jwt_like_hash() -> str:
    return "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$" + "a" * 43
