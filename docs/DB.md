# Database Contract (SQLite)

Two databases:

- `app.db` — user data, meals, traces, personal cache, jobs.
- `nutrition.db` — read-only food/recipe DB built offline.

Use `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=5000;`.

IDs are UUID strings unless noted. Timestamps are ISO-8601 UTC text. JSON columns are TEXT with `json_valid()` checks where practical.

---

## app.db

```sql
CREATE TABLE app_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
-- schema_version, owner_deleted

CREATE TABLE users (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE,
  -- Empty string for OAuth-only accounts; verify_password rejects empty input.
  password_hash TEXT NOT NULL,
  timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
  role TEXT NOT NULL DEFAULT 'member',      -- owner | member | viewer
  status TEXT NOT NULL DEFAULT 'active',    -- active | disabled
  auth_provider TEXT NOT NULL DEFAULT 'password',  -- password | google
  google_sub TEXT,                          -- Google subject, unique when set
  created_at TEXT NOT NULL,
  last_login_at TEXT
);
CREATE UNIQUE INDEX idx_users_google_sub ON users(google_sub) WHERE google_sub IS NOT NULL;

CREATE TABLE revoked_sessions (
  jti TEXT PRIMARY KEY,
  expires_at INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE user_profiles (
  user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  goals_json TEXT NOT NULL DEFAULT '{}',
  units TEXT NOT NULL DEFAULT 'metric',
  oil_default TEXT NOT NULL DEFAULT 'standard',
  dietary_json TEXT NOT NULL DEFAULT '{}',
  privacy_json TEXT NOT NULL DEFAULT '{}',
  hide_calories INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE kitchenware (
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
);
CREATE INDEX idx_kitchenware_user ON kitchenware(user_id);

CREATE TABLE meals (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  eaten_at TEXT NOT NULL,
  local_date TEXT NOT NULL,
  title TEXT,
  meal_category TEXT NOT NULL DEFAULT 'snack', -- breakfast | lunch | dinner | snack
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
);
CREATE INDEX idx_meals_user_date ON meals(user_id, local_date);
CREATE INDEX idx_meals_deleted ON meals(deleted_at);

CREATE TABLE meal_photos (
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
);
CREATE INDEX idx_photos_meal ON meal_photos(meal_id);

CREATE TABLE meal_items (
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
  helpings REAL NOT NULL DEFAULT 1.0,      -- helpings represented by total grams
  eaten_fraction REAL NOT NULL DEFAULT 1.0,
  evidence TEXT,
  confidence REAL,
  oil_delta_g REAL NOT NULL DEFAULT 0,
  oil_basis TEXT NOT NULL DEFAULT 'unknown',
  cooking_method TEXT,
  state TEXT,
  is_user_corrected INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX idx_items_meal ON meal_items(meal_id);

CREATE TABLE llm_calls (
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
);
CREATE INDEX idx_llm_meal ON llm_calls(meal_id);

CREATE TABLE grounding_traces (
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
);
CREATE INDEX idx_grounding_meal ON grounding_traces(meal_id);

CREATE TABLE device_auth_codes (
  device_code_hash TEXT PRIMARY KEY,   -- sha256(secret device code); never the raw code
  user_code TEXT NOT NULL UNIQUE,      -- 8 chars, human-typed, single use
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE,  -- set on approval
  status TEXT NOT NULL DEFAULT 'pending',  -- pending | approved
  created_at TEXT NOT NULL,
  expires_at INTEGER NOT NULL,         -- epoch seconds
  approved_at TEXT
);
CREATE INDEX idx_device_auth_user_code ON device_auth_codes(user_code);

CREATE TABLE personal_foods (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  normalized_name TEXT NOT NULL,
  display_name TEXT NOT NULL,
  brand TEXT,
  per_100g_json TEXT NOT NULL,
  portion_json TEXT,
  source TEXT NOT NULL,          -- user | web
  source_url TEXT,               -- set when source='web' (ADR-022)
  use_count INTEGER NOT NULL DEFAULT 0,
  last_used_at TEXT,
  updated_at TEXT NOT NULL,
  UNIQUE(user_id, normalized_name, brand)
);

CREATE TABLE food_aliases (
  id TEXT PRIMARY KEY,
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
  alias TEXT NOT NULL,
  food_id TEXT NOT NULL,
  source TEXT NOT NULL,
  UNIQUE(user_id, alias, food_id)
);

CREATE TABLE corrections (
  id TEXT PRIMARY KEY,
  meal_id TEXT NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
  item_id TEXT,
  field TEXT NOT NULL,
  old_value TEXT,
  new_value TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX idx_corrections_meal ON corrections(meal_id);

CREATE TABLE jobs (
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
);
CREATE INDEX idx_jobs_status ON jobs(status);
```

All child tables cascade from `meals`. Soft-deleted meals are filtered by `deleted_at IS NULL`; a purge job removes photos/files and expires backups per policy.

---

## nutrition.db (read-only)

```sql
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
CREATE INDEX idx_foods_name ON foods(name);
CREATE INDEX idx_foods_brand ON foods(brand);
CREATE INDEX idx_foods_source ON foods(source, source_id);

-- aliases_text is a " | " separated list, not a comma list: USDA names such as
-- "Bread, whole-wheat" contain commas. food_aliases holds the expanded rows used
-- by exact-alias retrieval.

CREATE TABLE food_aliases (
  food_id TEXT NOT NULL REFERENCES foods(id) ON DELETE CASCADE,
  alias TEXT NOT NULL,
  lang TEXT,
  script TEXT,
  source TEXT
);
CREATE INDEX idx_food_aliases_alias ON food_aliases(alias);

CREATE TABLE food_portions (
  id TEXT PRIMARY KEY,
  food_id TEXT NOT NULL REFERENCES foods(id) ON DELETE CASCADE,
  unit TEXT NOT NULL,
  grams REAL,
  ml REAL,
  description TEXT,
  source TEXT
);
CREATE INDEX idx_portions_food ON food_portions(food_id);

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
CREATE INDEX idx_recipes_name ON recipes(name);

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
```

Core macros are numeric columns for sorting/scoring; JSON is for micronutrients/trace. `nutrition.db` is rebuilt from the data pipeline; `manifest` records source snapshots/checksums.

---

## Migrations

- Use Alembic; `alembic_version` is managed by the tool, not hand-written.
- `make migrate` applies migrations; the app also records `app_meta.schema_version` and refuses to start on a version mismatch.
- **Schema 4 (`0004_portions_categories`, ADR-024):** adds `meals.meal_category` (backfilled from each meal's local `eaten_at` time) and `meal_items.helpings` (default 1). Additive only.
- **Schema 3 (`0003_device_auth`, ADR-023):** adds `device_auth_codes` for Android device-link sign-in. Additive only; no data rewrite.
- **Schema 2 (`0002_multiuser`, ADR-021):** adds `users.role`, `users.status`, `users.auth_provider`, `users.google_sub`, `users.last_login_at`, `personal_foods.source_url`, and promotes the pre-existing account to `owner`. The upgrade path is `ALTER TABLE` + a guarded `ADD COLUMN`; there is no destructive rewrite of `users`.
- Back up `app.db` before destructive migrations; test on a copy.
- Never run ad hoc SQL on production.
