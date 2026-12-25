"""Canonical SQLite DDL for the app database.

Keep this file in lockstep with `docs/DB.md`. `jobs.payload_hash` is the one
addition required by the build contract for idempotency payload comparison.
"""

from __future__ import annotations

APP_SCHEMA_VERSION = "4"

CREATE_APP_META = """
CREATE TABLE IF NOT EXISTS app_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
)
"""

# `password_hash` stays NOT NULL for a simple, FK-safe migration. OAuth-only
# accounts store an empty string; `verify_password` already rejects empty input,
# so they can never authenticate with a password. `role` is the user *scope*
# (owner | member | viewer); `status` lets the owner disable one tester without
# deleting their data.
CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE,
  password_hash TEXT NOT NULL,
  timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
  role TEXT NOT NULL DEFAULT 'member',
  status TEXT NOT NULL DEFAULT 'active',
  auth_provider TEXT NOT NULL DEFAULT 'password',
  google_sub TEXT,
  created_at TEXT NOT NULL,
  last_login_at TEXT
)
"""

# Partial index: many password-only users have google_sub = NULL, and SQLite
# treats NULLs as distinct in a normal UNIQUE index anyway; the partial form
# keeps the intent explicit.
CREATE_USERS_GOOGLE_SUB_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub "
    "ON users(google_sub) WHERE google_sub IS NOT NULL"
)

CREATE_REVOKED_SESSIONS = """
CREATE TABLE IF NOT EXISTS revoked_sessions (
  jti TEXT PRIMARY KEY,
  expires_at INTEGER NOT NULL,
  created_at TEXT NOT NULL
)
"""

CREATE_USER_PROFILES = """
CREATE TABLE IF NOT EXISTS user_profiles (
  user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  goals_json TEXT NOT NULL DEFAULT '{}',
  units TEXT NOT NULL DEFAULT 'metric',
  oil_default TEXT NOT NULL DEFAULT 'standard',
  dietary_json TEXT NOT NULL DEFAULT '{}',
  privacy_json TEXT NOT NULL DEFAULT '{}',
  hide_calories INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
)
"""

CREATE_KITCHENWARE = """
CREATE TABLE IF NOT EXISTS kitchenware (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  label TEXT NOT NULL,
  type TEXT NOT NULL,
  shape TEXT,
  diameter_cm REAL,
  height_cm REAL,
  volume_ml REAL,
  volume_basis TEXT NOT NULL DEFAULT 'brim_full',
  fill_fraction REAL NOT NULL DEFAULT 0.8,
  tare_weight_g REAL,
  material TEXT,
  color TEXT,
  is_default INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL,
  confidence REAL,
  photo_path TEXT,
  version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
)
"""

CREATE_KITCHENWARE_INDEX = "CREATE INDEX IF NOT EXISTS idx_kitchenware_user ON kitchenware(user_id)"

CREATE_MEALS = """
CREATE TABLE IF NOT EXISTS meals (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  eaten_at TEXT NOT NULL,
  local_date TEXT NOT NULL,
  title TEXT,
  meal_category TEXT NOT NULL DEFAULT 'snack',
  note TEXT,
  status TEXT NOT NULL DEFAULT 'draft',
  scale_mode TEXT NOT NULL DEFAULT 'auto',
  oil_level TEXT NOT NULL DEFAULT 'standard',
  photo_paths_json TEXT NOT NULL DEFAULT '[]',
  capture_meta_json TEXT NOT NULL DEFAULT '{}',
  initial_prediction_json TEXT,
  user_corrected_items_json TEXT,
  totals_json TEXT,
  totals_range_json TEXT,
  prompt_version TEXT,
  provider TEXT,
  model TEXT,
  schema_version TEXT,
  db_version TEXT,
  cost_usd REAL NOT NULL DEFAULT 0,
  allowance_usd REAL,
  latency_ms INTEGER,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  deleted_at TEXT
)
"""

CREATE_MEALS_USER_DATE_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_meals_user_date ON meals(user_id, local_date)"
)
CREATE_MEALS_DELETED_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_meals_deleted ON meals(deleted_at)"
)

CREATE_MEAL_PHOTOS = """
CREATE TABLE IF NOT EXISTS meal_photos (
  id TEXT PRIMARY KEY,
  meal_id TEXT NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
  role TEXT NOT NULL,
  path TEXT NOT NULL,
  thumb_path TEXT,
  width INTEGER,
  height INTEGER,
  captured_at TEXT,
  blur_score REAL,
  exif_json TEXT,
  crop_json TEXT,
  created_at TEXT NOT NULL
)
"""

CREATE_PHOTOS_MEAL_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_photos_meal ON meal_photos(meal_id)"
)

CREATE_MEAL_ITEMS = """
CREATE TABLE IF NOT EXISTS meal_items (
  id TEXT PRIMARY KEY,
  meal_id TEXT NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
  temp_id TEXT NOT NULL,
  name TEXT NOT NULL,
  brand TEXT,
  grams REAL NOT NULL,
  grams_low REAL,
  grams_high REAL,
  unit TEXT,
  per_100g_json TEXT NOT NULL,
  source TEXT NOT NULL,
  source_id TEXT,
  label_id TEXT,
  scale_reading_id TEXT,
  photo_ids_json TEXT NOT NULL DEFAULT '[]',
  helpings REAL NOT NULL DEFAULT 1.0,
  eaten_fraction REAL NOT NULL DEFAULT 1.0,
  evidence TEXT,
  confidence REAL,
  oil_delta_g REAL NOT NULL DEFAULT 0,
  oil_basis TEXT NOT NULL DEFAULT 'unknown',
  cooking_method TEXT,
  state TEXT,
  is_user_corrected INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
)
"""

CREATE_ITEMS_MEAL_INDEX = "CREATE INDEX IF NOT EXISTS idx_items_meal ON meal_items(meal_id)"

CREATE_LLM_CALLS = """
CREATE TABLE IF NOT EXISTS llm_calls (
  id TEXT PRIMARY KEY,
  meal_id TEXT REFERENCES meals(id) ON DELETE CASCADE,
  stage TEXT NOT NULL,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  attempt INTEGER NOT NULL DEFAULT 1,
  billing_source TEXT,
  prompt_version TEXT,
  input_tokens INTEGER,
  cached_tokens INTEGER,
  output_tokens INTEGER,
  cost_usd REAL,
  allowance_usd REAL,
  usage_json TEXT,
  latency_ms INTEGER,
  status TEXT NOT NULL,
  error TEXT,
  raw_response_path TEXT,
  created_at TEXT NOT NULL
)
"""

CREATE_LLM_MEAL_INDEX = "CREATE INDEX IF NOT EXISTS idx_llm_meal ON llm_calls(meal_id)"

CREATE_GROUNDING_TRACES = """
CREATE TABLE IF NOT EXISTS grounding_traces (
  id TEXT PRIMARY KEY,
  meal_id TEXT NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
  item_temp_id TEXT,
  tier TEXT NOT NULL,
  query TEXT,
  candidates_json TEXT,
  chosen_json TEXT,
  source_url TEXT,
  confidence REAL,
  created_at TEXT NOT NULL
)
"""

CREATE_GROUNDING_MEAL_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_grounding_meal ON grounding_traces(meal_id)"
)

CREATE_PERSONAL_FOODS = """
CREATE TABLE IF NOT EXISTS personal_foods (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  normalized_name TEXT NOT NULL,
  display_name TEXT NOT NULL,
  brand TEXT,
  per_100g_json TEXT NOT NULL,
  portion_json TEXT,
  source TEXT NOT NULL,
  source_url TEXT,
  use_count INTEGER NOT NULL DEFAULT 0,
  last_used_at TEXT,
  updated_at TEXT NOT NULL,
  UNIQUE(user_id, normalized_name, brand)
)
"""

CREATE_FOOD_ALIASES = """
CREATE TABLE IF NOT EXISTS food_aliases (
  id TEXT PRIMARY KEY,
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
  alias TEXT NOT NULL,
  food_id TEXT NOT NULL,
  source TEXT NOT NULL,
  UNIQUE(user_id, alias, food_id)
)
"""

CREATE_CORRECTIONS = """
CREATE TABLE IF NOT EXISTS corrections (
  id TEXT PRIMARY KEY,
  meal_id TEXT NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
  item_id TEXT,
  field TEXT NOT NULL,
  old_value TEXT,
  new_value TEXT,
  created_at TEXT NOT NULL
)
"""

CREATE_CORRECTIONS_MEAL_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_corrections_meal ON corrections(meal_id)"
)

# Device-link sign-in (ADR-023): the Android client has no cookie jar and no
# deep links, so it opens a browser, the user approves a short code, and the
# app polls for a session. Only the hash of the secret device code is stored;
# the short user code is human-typed and single-use.
CREATE_DEVICE_AUTH_CODES = """
CREATE TABLE IF NOT EXISTS device_auth_codes (
  device_code_hash TEXT PRIMARY KEY,
  user_code TEXT NOT NULL UNIQUE,
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT NOT NULL,
  expires_at INTEGER NOT NULL,
  approved_at TEXT
)
"""

CREATE_DEVICE_AUTH_USER_CODE_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_device_auth_user_code ON device_auth_codes(user_code)"
)

CREATE_JOBS = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  meal_id TEXT NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
  idempotency_key TEXT NOT NULL,
  payload_hash TEXT,
  status TEXT NOT NULL,
  stage TEXT,
  progress REAL NOT NULL DEFAULT 0,
  attempts INTEGER NOT NULL DEFAULT 0,
  heartbeat_at TEXT,
  provider TEXT,
  cost_usd REAL NOT NULL DEFAULT 0,
  allowance_usd REAL,
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(idempotency_key)
)
"""

CREATE_JOBS_STATUS_INDEX = "CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)"

DDL_STATEMENTS: list[str] = [
    CREATE_APP_META,
    CREATE_USERS,
    CREATE_USERS_GOOGLE_SUB_INDEX,
    CREATE_REVOKED_SESSIONS,
    CREATE_USER_PROFILES,
    CREATE_KITCHENWARE,
    CREATE_KITCHENWARE_INDEX,
    CREATE_MEALS,
    CREATE_MEALS_USER_DATE_INDEX,
    CREATE_MEALS_DELETED_INDEX,
    CREATE_MEAL_PHOTOS,
    CREATE_PHOTOS_MEAL_INDEX,
    CREATE_MEAL_ITEMS,
    CREATE_ITEMS_MEAL_INDEX,
    CREATE_LLM_CALLS,
    CREATE_LLM_MEAL_INDEX,
    CREATE_GROUNDING_TRACES,
    CREATE_GROUNDING_MEAL_INDEX,
    CREATE_PERSONAL_FOODS,
    CREATE_FOOD_ALIASES,
    CREATE_CORRECTIONS,
    CREATE_CORRECTIONS_MEAL_INDEX,
    CREATE_DEVICE_AUTH_CODES,
    CREATE_DEVICE_AUTH_USER_CODE_INDEX,
    CREATE_JOBS,
    CREATE_JOBS_STATUS_INDEX,
]

DROP_STATEMENTS: list[str] = [
    "DROP TABLE IF EXISTS device_auth_codes",
    "DROP TABLE IF EXISTS jobs",
    "DROP TABLE IF EXISTS corrections",    "DROP TABLE IF EXISTS food_aliases",
    "DROP TABLE IF EXISTS personal_foods",
    "DROP TABLE IF EXISTS grounding_traces",
    "DROP TABLE IF EXISTS llm_calls",
    "DROP TABLE IF EXISTS meal_items",
    "DROP TABLE IF EXISTS meal_photos",
    "DROP TABLE IF EXISTS meals",
    "DROP TABLE IF EXISTS kitchenware",
    "DROP TABLE IF EXISTS user_profiles",
    "DROP TABLE IF EXISTS users",
    "DROP TABLE IF EXISTS app_meta",
]
