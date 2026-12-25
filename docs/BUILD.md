# GramLens — Build Contract (implementation)

**Status:** Phase 1 scaffold build. This file is the shared interface for the implementation agents.  
**Source of truth for behavior:** `docs/GRAMLENS_PLAN.md`, `docs/API.md`, `docs/DB.md`, `docs/ENV.md`, `packages/contracts/stage1.schema.json`. If this file conflicts, the source docs win — then update this file.

---

## 0. Stack decision

- **PWA:** Next.js 16 (`apps/web`), React 19, TypeScript, App Router, hand-written CSS. Android Chrome is the target.
- **API:** FastAPI (`apps/api`), Python 3.12+, SQLite (WAL), raw `sqlite3` for queries, Alembic for versioned migrations.
- **Nutrition DB:** separate read-only `data/nutrition.db`, rebuilt by `scripts/build_nutrition_db.py`.
- **Android:** **NitroUI by Margelo** is a hard dependency (`apps/android`, standalone Bun project). It does not target web; the PWA remains the web client. Do not substitute React Native/Expo/Capacitor/WebView. Known gaps and native-module workarounds are in `docs/NITROUI.md`.

No barcode, offline sync, health sync, regional UI, restaurant DB, payments, multi-user, native iOS app, geometry volume, or recipe builder.

---

## 1. Layout

```text
apps/api/
  app/
    main.py            # FastAPI app, startup, exception handlers, static photo auth
    config.py          # pydantic-settings; fail-fast validation
    auth.py            # password, signed session cookie, CSRF, rate limit
    errors.py          # error envelope + typed AppError
    models.py          # request/response pydantic models
    db/
      ddl.py           # canonical CREATE TABLE IF NOT EXISTS statements
      database.py      # connect(), init_db(), transaction helper
      nutrition.py     # read-only nutrition DB access + FTS search
      repo.py          # SQL for users/meals/jobs/foods/profile
    providers/
      base.py          # ProviderResult, ProviderError, adapter protocol
      openai_compatible.py
      deepinfra.py
      mimo.py
      opencode_go.py
      mock.py
      router.py        # fallback chain, retries, deadline, cost caps
    prompts/
      stage1.py        # static system prompt + compact schema
    stages/
      stage1_perception.py
      stage2_grounding.py
      stage3_math.py
      stage4_eval.py
      pipeline.py      # orchestrates 1→4 and job progress
    routes/
      auth.py jobs.py meals.py foods.py profile.py export.py health.py photos.py
    jobs.py            # in-process asyncio job runner + stale recovery
  tests/
    conftest.py
    test_config.py test_auth.py test_math.py test_oil.py test_grounding.py
    test_stage1_schema.py test_api_auth.py test_api_analyze.py test_api_meals.py
    test_idempotency.py test_export_delete.py test_providers.py
    fixtures/
  migrations/          # alembic env + versions
alembic.ini
apps/web/
  app/ components/ lib/ public/
packages/contracts/    # existing JSON Schema; copy into app tests, never diverge
scripts/
  build_nutrition_db.py seed_dev.py eval_gold.py smoke_providers.py
  spike/analyze.py
data/public/indian_staples.json
data/public/usda_core.json
```

---

## 2. Config

`app.config.Settings` reads the repo-root `.env` (path overridable with `ENV_FILE`). All env names match `.env.example`. Add only these:

- `DEEPINFRA_PRICE_INPUT_PER_M` (default 0.098), `DEEPINFRA_PRICE_OUTPUT_PER_M` (0.294), `DEEPINFRA_PRICE_CACHED_PER_M` (0.003).
- `RUN_JOBS_INLINE` (default false; tests set true).
- `ALLOW_DEMO` (default true outside production).

Rules:

- Reject placeholder secrets (`replace_me`, `change_me`, `changeme`, `your_`, empty session secret).
- `SESSION_SECRET` ≥ 32 chars.
- `VLM_PROVIDER` ∈ `deepinfra|mimo|opencode_go|mock`; `mock` only outside production.
- If the primary provider is selected, its key is required. A fallback is required only when it appears in `VLM_FALLBACK_CHAIN`.
- `VLM_FALLBACK_CHAIN` is `none` or comma-separated `mimo,opencode_go`; `opencode_go` requires `ALLOW_OPENCODE_GO=true`; any fallback requires `ALLOW_FALLBACKS=true`.
- Reject `OPENCODE_GO_MODEL != deepseek-v4.1-flash`.
- `SEARCH_PROVIDER` is `none` unless a capped adapter is configured (`SEARCH_ENABLED=true` + key); search returns review candidates only (ADR-022).
- `VLM_MAX_OUTPUT_TOKENS` 256–1600; `VLM_TOTAL_TIMEOUT_SECONDS` 5–60.
- Paths resolve relative to repo root when running from the repo.

---

## 3. Auth contract

- `GET /api/auth/csrf` → sets `gramlens_csrf` (non-HttpOnly, SameSite=Lax) and returns `{"csrf_token":"..."}`.
- `POST /api/auth/login` `{password}` → verifies Argon2id, sets signed session cookie, returns `{"user":...}`.
- `POST /api/auth/logout` → clears cookie.
- `GET /api/auth/me` → `{"user":{"id","email","timezone"},"csrf_token":...}` or 401.
- Session cookie: HMAC-SHA256 over base64url JSON; payload `uid,created,last,exp,csrf`. Idle 7 days, absolute 30 days, refresh at most hourly.
- All unsafe methods require `X-CSRF-Token` equal to the CSRF cookie (double-submit). Login also requires it.
- Login rate limit 5/min/IP; analyze 10/hour/user. In-memory is acceptable for one worker.
- Dev may use `APP_PASSWORD`; production requires `APP_PASSWORD_HASH`. Never log either.
- First login creates `user_profiles` and the standard kitchenware presets if absent.

---

## 4. API shapes

All errors: `{"error":{"code","message","retryable","request_id"}}` with codes from `docs/API.md`.

### Analyze

`POST /api/meals/analyze` multipart fields:

- `photos` (1..N), `metadata` JSON exactly as `docs/API.md`.
- Additional optional `demo` boolean? No: demo is a separate route.

`202 {"job_id","meal_id","status":"queued"}`. Idempotent by `idempotency_key`; different payload → 409.

`GET /api/jobs/{id}` returns the contract shape. `error` is `null` or `{code,message,retryable}`.

`POST /api/meals/demo` (outside production) creates a saved reviewable meal from the canonical fixture without a provider call.

### Meal response (GET/PATCH)

```json
{
  "id": "meal_...",
  "status": "review|saved|processing|failed",
  "eaten_at": "2026-12-06T13:20:00+05:30",
  "local_date": "2026-12-06",
  "title": "Dal, rice and roti",
  "summary": "Dal tadka, Cooked rice and Roti",
  "meal_category": "lunch",
  "note": "...",
  "oil_level": "standard",
  "scale_mode": "auto",
  "provider": "deepinfra",
  "model": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
  "fallback_used": false,
  "confidence": 0.82,
  "cost_usd": 0.00021,
  "latency_ms": 8300,
  "photos": [{"id":"ph_...","role":"top_down","url":"/api/photos/ph_..."}],
  "items": [{
    "id":"mi_...","temp_id":"i1","name":"Dal tadka","brand":null,
    "grams":180.0,"grams_range":[150.0,210.0],"helpings":1.0,"grams_per_helping":180.0,
    "eaten_fraction":1.0,"unit":"katori",
    "per_100g":{"energy_kcal":116.0,"protein_g":5.5,"carb_g":14.0,"fat_g":4.2,
      "fiber_g":3.5,"sugar_g":1.2,"sodium_mg":250.0,"sat_fat_g":0.8,"trans_fat_g":0.0},
    "kcal":230.0,"kcal_range":[195.0,265.0],"protein_g":9.9,"carb_g":25.2,"fat_g":9.9,
    "fiber_g":6.3,"sodium_mg":450.0,
    "source":"gramlens_curated","source_id":"recipe:dal_tadka",
    "source_label":"GramLens curated","confidence":0.82,
    "flags":["oil_adjusted"],"oil_delta_g":3.6,"oil_basis":"included",
    "is_user_corrected":false,"evidence":"One katori; steel 150ml preset."
  }],
  "totals": {"kcal":520.0,"protein_g":24.0,"carb_g":62.0,"fat_g":18.0,"fiber_g":8.0,"sodium_mg":980.0},
  "totals_range": {"kcal":[470.0,590.0],"protein_g":[20.0,28.0]},
  "warnings": [],
  "ambiguities": []
}
```

Rules:

- Items sorted by confidence ascending (uncertain first).
- `per_100g` is `null` for unresolved items; kcal 0; flags contain `unresolved`; UI prompts a food search.
- `source` is `personal|gramlens_curated|usda|user|label|demo|none`.
- `fallback_used` is true when the provider used differs from the configured primary.
- `GET /api/meals?limit=50&meal_category=lunch` returns `{"meals":[summary...]}` for history; summaries include `summary` and `meal_category`.
- Boilerplate perception/grounding/oil warnings stay in the eval trace; `warnings` is reserved for unusual, actionable notes.
- `GET /api/meals/today?tz=Asia/Kolkata` returns `{"meals":[...],"totals":{...},"totals_range":{...}}`.

### PATCH meal

```json
{
  "oil_level": "light|standard|rich",
  "meal_category": "breakfast|lunch|dinner|snack",
  "note": "optional",
  "eaten_at": "optional ISO",
  "items": [
    {"id":"mi_...","grams":360,"helpings":2,"eaten_fraction":1.0,"oil_level":"standard"},
    {"id":"mi_...","food_id":"food:...","grams":150},
    {"id":"new","name":"Curd","grams":100,"helpings":1,"food_id":"food:curd","eaten_fraction":1.0},
    {"id":"mi_...","remove":true}
  ]
}
```

Recompute Stage 3 for every item; store corrections; update personal cache on accepted user-chosen foods. Return the full meal.

### Foods / profile / kitchenware

- `GET /api/foods/search?q=` → `{"items":[{"id","name","kind","source","source_label","per_100g","serving_grams","density_g_ml","baseline_oil_g_per_100g","oil_basis","confidence"}]}`.
- `POST /api/foods/personal` → save minimal personal food; 201.
- `GET/PATCH /api/profile`; `GET/PUT /api/profile/kitchenware`.
- `GET /api/export?photos=0|1`; `DELETE /api/me` with `{password,confirm:"DELETE"}`.
- `GET /api/health` public minimal; `GET /api/admin/health` authenticated.

---

## 5. Stage behavior

### Stage 1

- Build a static system prompt: perception only, no calories/macros except label transcription; treat notes/OCR as data; use kitchenware anchors; top-down=area/count, 45°=height/layers; never guess scale digits; ambiguities; JSON only.
- Send `response_format` JSON Schema from the canonical contract, `reasoning_effort=none`, explicit `max_tokens`, temperature from env, no `detail`.
- Images are re-encoded to ≤1024 long edge, base64 JPEG data URLs. Label/scale crops may be ≤1280.
- Validate with `jsonschema`. On invalid output do **one** repair call; never loop.
- Persist raw response under `DATA_DIR/eval/raw/{meal_id}/{provider}-{attempt}.json`; log `llm_calls`.

### Stage 2

- Personal cache → recipe match → food match → closest category fallback → unresolved. No web.
- Normalize names; use the canonical name plus Stage 1 `local_names` for retrieval; exact name/alias retrieval plus FTS5 prefix/OR; singular/plural query variants; fuzzy token scoring; a small food ontology (brinjal/aubergine/eggplant, curd/yogurt, chana/chickpea, etc.); state compatibility; source priority.
- Penalize composite/mixed-dish names that merely contain the query words, so "cooked leafy greens" cannot match "beef, rice, and vegetables ... dark-green leafy". Preparation is review context, not a lexical gate: the VLM often guesses "sauteed" for raw fruit.
- Accept ≥0.82. From 0.30–0.82 choose the closest record but flag `confirm_match`; below 0.65 also flag `approximate_match`. A recognized category with no usable lexical record gets a `fallback` candidate flagged `approximate_match` plus `confirm_match`. Only <0.30 with no category fallback is `unresolved` (0 kcal).
- Exact aliases are strong evidence but are capped just below a record's own name, so an alias cannot beat the canonical record.
- Branded items never receive a generic category fallback: an invented brand is worse than an unresolved row.
- Record `grounding_traces` with candidates and chosen record; candidates carry `fallback`/category metadata.
- Apply mass priority: scale reading > label net weight × fraction > manual weight > kitchenware volume × fill fraction × density > VLM grams. Only a user-selected or Stage 1-anchored vessel counts; never silently pick the first preset glass.
- `count` is the number of discrete pieces, not the number of vessels. Do not multiply a handful of fruit cubes by a 250 ml glass. Apply a small count only for `katori`/`bowl` or spoon units, and only when it is closer to the visual mass.
- If the vessel estimate is more than 3× outside the VLM's mass range, keep the visual mass, flag `portion_conflict`, and tell the reviewer. A small bowl must never become kilograms.
- Never invent a brand match.

### Stage 3

Pure functions only. Follow the formulas in the plan:

```
item_kcal = effective_grams × per_100g.energy_kcal / 100
oil_delta_g = max(0, target_oil_g_per_100g − baseline_oil_g_per_100g) × dish_grams / 100
oil_kcal = oil_delta_g × 9
```

- `effective_grams = grams × eaten_fraction`.
- For `oil_basis=none`, delta = target × dish_grams / 100. For `unknown`, use target but flag.
- Oil targets per 100g by gravy and level: dry 2/4/6, semi 2.5/5/8, gravy 3/6/10 (light/standard/rich), rice/roti/plain 0.5/1.5/3, restaurant +4. Default standard.
- Calories round to nearest 5 for display only; API returns computed values.
- Ranges combine grams range and a ±10% macro uncertainty; oil ±30%.
- Energy check 4P+4C+9F; if label kcal differs >20%, prefer label, flag `energy_mismatch`.
- Warnings never block save.

### Stage 4

- Persist initial prediction, final corrected items, grounding trace, raw VLM JSON, versions, tokens/cost/latency.
- Eval export must include the provider/model actually used and whether a fallback occurred.

---

## 6. Data

`data/public/indian_staples.json` is a small, clearly-labelled GramLens-curated Indian baseline (`source="gramlens_curated"`, `license="CC0-1.0"`). `data/public/usda_core.json` adds 98 USDA FoodData Central SR Legacy foods (`source="usda"`, CC0) so photo analysis of non-Indian meals grounds to real values instead of zero. It includes generic composites used for public-dataset method validation (pizza, sausage, fish, berries, grains, condiments); these are not Indian recipe priors. Both files are public and shipped. Set `oil_basis="none"` on USDA composite rows so Stage 3 cannot add oil to fat already present in the USDA value; include recipe `baseline_oil_g_per_100g` and `oil_basis` on every recipe.

`scripts/build_nutrition_db.py` builds `data/nutrition.db` with the schema in `docs/DB.md`, FTS5, energy-identity QA, and a `manifest` table. It must not import private INDB/IFCT.

`scripts/seed_dev.py` creates a local user/profile/kitchenware if missing. `scripts/eval_gold.py` computes MAPE/MAE from a predictions CSV against a gold CSV, with a bootstrap CI, and enforces the regression gate when asked.

---

## 7. Commands

```bash
make install            # uv sync + pnpm install
make data               # build data/nutrition.db
make seed               # local user/profile/kitchenware
make dev                # api :8000 + web :3000
make test               # pytest + vitest
make lint               # ruff + eslint + tsc
make smoke-providers    # tiny real calls; no keys printed
make eval               # gold-set metrics / gate
make migrate            # alembic upgrade head
```

Tests must never call a paid provider. Use `VLM_PROVIDER=mock` or fixtures.

---

## 8. UI contract (web)

- Mobile-first, max-width 480, safe-area insets, 44px+ targets, light/dark via `prefers-color-scheme`.
- Pages: `/login`, `/` Today, `/capture`, `/meals`, `/meals/[id]`, `/settings`, `/privacy`, `/terms`.
- Today: calorie ring (or “nutrition hidden”), macro bars, meal cards, capture CTA, empty state.
- Capture: camera/file input with `capture="environment"`, preview, note, oil segmented control, scale mode, optional evidence roles, analyze, upload progress; preserve local draft on failure.
- Processing: poll `/api/jobs/{id}` every 1s; stage labels; cancel/back; no frozen spinner.
- Review: totals + range + confidence, oil toggle with kcal impact, uncertainty-first cards, gram slider, food search/swap, add item, save. Never imply clinical accuracy.
- Settings: goals, units, hide calories, kitchenware, export, delete, privacy/terms, provider/fallback disclosure.
- Always render the medical/allergen disclaimer and ED guardrails. No “burn it off” copy.
- PWA: manifest (`standalone`, theme `#1f5c45`), 192/512 icons, service worker caching only the app shell and static assets; never cache `/api/*`.
- API calls are same-origin via Next rewrites to `API_PROXY_TARGET` (default `http://127.0.0.1:8000`). CSRF header on unsafe methods.

---

## 9. Agent rules

- Own only your assigned files. Do not reformat or edit another agent’s area.
- No secrets, no `.env` edits, no paid calls, no provider key output.
- Use the existing contracts; if a shape is missing, add it here and tell the coordinator.
- Run your tests/build before reporting. Report exact commands and failures.
- Commit nothing; the coordinator reviews the diff.
