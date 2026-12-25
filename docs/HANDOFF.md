# GramLens — Handoff

**Updated:** 2026-12-10
**Status:** Phase 1 vertical slice implemented, hardened, and deployed at **https://gramlens.fly.dev** (Fly.io, one suspend-on-idle machine, SQLite/photos on an encrypted volume). The grounding DB now carries **12,987 foods** (USDA core + broad SR Legacy/FNDDS snapshot + curated Indian dishes) and the matcher chooses the closest local record instead of dropping a food when the name is not exact. The NitroUI Android client builds debug and unsigned release APKs and its release flow was exercised on an emulator. The live DeepInfra benchmark is complete: 100-dish canary plus the full 507-dish Nutrition5k split, with 0 provider failures and 0.4% unresolved items; see `docs/BENCHMARK.md` and `docs/EVAL.md`. There is still no weighed Indian gold set, so no Indian calorie-accuracy claim is made.
**Owner:** owner-operated; invite-only testers since ADR-021.

Read in this order:

1. `docs/GRAMLENS_PLAN.md` — full research-grounded plan.
2. `docs/HANDOFF.md` — this file.
3. `AGENTS.md` — provider contract + coding guardrails.
4. `docs/BUILD.md` — implementation contract for the scaffold.
5. `docs/ENV.md` — env matrix, provider details, validation, security.
6. `docs/API.md` + `packages/contracts/stage1.schema.json` + `docs/DB.md` — executable contracts.
7. `docs/EVAL.md` + `docs/DATASET.md` + `docs/DATASETS.md` — gold set, metrics, verified public data.
8. `docs/DECISIONS.md` — ADRs and locked decisions.

---

## 0a. Helpings, meal categories, verbal summary, multi-photo polish (2026-12-25)

- **Allowlist:** `soniarani20985@gmail.com` added alongside the owner in
  `secrets/google-allowed-emails.txt`, local `.env`, **Fly secret
  `GOOGLE_ALLOWED_EMAILS`** (machine restarted, `/api/health` verified), and
  **Google Auth Platform → Audience → Test users** (2 test users / 100 cap,
  verified via Playwright). `scripts/add_tester.sh` now uses `fly secrets set
  --detach` because the non-detached call hung on the machine health wait.
  Google OAuth consent remains in Testing mode; any future tester needs both
  places.
- **API schema v4 (`0004_portions_categories`, ADR-024):**
  `meals.meal_category` (`breakfast|lunch|dinner|snack`, inferred from local
  `eaten_at`, overridable in analyze/PATCH/repeat, filterable in `GET /api/meals`)
  and `meal_items.helpings` (default 1; `grams` is the total across helpings,
  `grams_per_helping` derived; PATCH `helpings` without `grams` scales grams and
  range). All existing meals were backfilled from local time; existing items get
  `helpings=1`. Fresh DBs stamp schema 4. **Production is migrated and live**
  (2026-12-25): volume DB backed up to
  `/data/app.db.bak-2026-12-25-pre-v4` + a Fly volume snapshot before deploy;
  image `gramlens:deployment-01MAQ09MESQ2XHBSJXRWCQZP6M` (machine
  `48e4d55f437668`, version 20) ran Alembic `0003_device_auth ->
  0004_portions_categories` in `start_container.sh` and started cleanly.
  Verified live: `schema_version=4`, `alembic_version=0004_portions_categories`,
  `meal_category`/`helpings` columns present, 8 existing meals backfilled
  (3 lunch / 3 dinner / 2 breakfast), 26 items `helpings=1`,
  `PRAGMA integrity_check=ok`, `/api/health` ok, Google login as owner worked,
  and Meals history showed categories, summaries, and type filters.
- **Verbal summary + quieter results:** meal responses include deterministic
  `summary` built from item names/helpings (no LLM call). Public `warnings` are
  filtered of boilerplate guesses while raw warnings remain in
  `initial_prediction_json`; UI replaces stacked yellow notices with one summary
  sentence (read-aloud on web), editable meal-category chips, and a single quiet
  unresolved line. Copy across capture/review/today/history/Android was
  simplified; privacy/disclaimer/ED guardrails are intact.
- **Multi-photo capture:** web capture uses one photo strip (main photo + compact
  list with per-photo role, "Make main", remove) and one role selector before
  adding more photos; "Another plate" role is explicit for second helpings;
  details/category now come before Analyze. Stage 1 prompt `s1.v2` returns one
  item per dish with grams for one helping and notes separate helpings in
  evidence (extra helpings are applied in review); prompt cache key default
  moved to `gramlens-stage1-v2`. No 8-photo cap changes.
- **Phone/Android parity:** category chips on capture/review, helpings controls
  and summary on review/today (see `apps/android` diff). Android stays on
  bundled `nitro-ui` 0.4.0 (upgrade check: current). Signed release
  **1.1.0** (versionCode 2) is published as
  [android-v1.1.0](https://github.com/alikhan37544/Gram-Lens/releases/tag/android-v1.1.0)
  with `gramlens-1.1.0.apk` and its SHA-256.
- **Review fixes:** UTC `eaten_at` inputs are converted to the account timezone
  before category inference (API, PATCH, repeat, migration backfill); a
  proportional `helpings` + `grams` PATCH scales the original evidence range
  instead of narrowing it to ±10% (clients now send only `helpings` for chip
  changes); removing the main photo clears hidden evidence; clients only send an
  explicit category after the user taps a chip; Stage 1 prompt returns grams
  for one helping (no double count with the chip); 0004 backfill is retry-safe;
  the `0001_initial` migration no longer creates the schema-2 `google_sub` index
  before 0002 adds the column (schema-1 DBs now upgrade cleanly); warning
  filtering matches boilerplate templates instead of hiding genuine conflicts;
  docs/ENV photo cap corrected to 8.
- **Verification:** API **197 passed**, web vitest **28 passed**, ruff/eslint/
  tsc/`next build` clean, Android `tsc` + debug APK build (`BUILD SUCCESSFUL`),
  `check_repo` clean, `eval_gold.py` self-test 22/22, `eval_n5k.py --self-test`
  OK. Migrations tested from schema 1, schema 3 (including UTC backfill), and
  fresh to schema 4; local `data/app.db` migrated to v4. Local Playwright smoke:
  login → 2-photo capture (photo strip/role select) → review verbal summary,
  category, `2 helpings` (totals update) → save → Today. Independent verifier
  subagent passed the full rerun (24/24 API smoke checks); a critical review
  subagent's P1 findings were fixed before this run. No live provider call was
  made in this pass, so the s1.v2 prompt change is covered only by deterministic
  tests/offline harness; no Indian accuracy claim.

---

## 0. Live Google sign-in verified (2026-12-16)

- **Production** https://gramlens.fly.dev runs image
  `gramlens:multiuser-20261216b` (machine `48e4d55f437668`, volume
  `vol_4m3qxnzkoqw2jg6v`; DB backup `/data/app.db.bak-2026-12-16`; schema
  migrated v1 → v3 in a one-off machine). Fly **MCP** is read-only
  (`fly:organizations:read`); deploys used the saved `secrets/fly.token` with
  `~/.fly/bin/flyctl`.
- **Google OAuth client** created via Playwright in project
  `gen-lang-client-0097118563` ("Generative Language Client"): name `GramLens Web`,
  JS origin + redirect URI `https://gramlens.fly.dev/api/auth/google/callback`.
  Consent screen is External/**Testing** with 1 test user
  (`alikhan37544@gmail.com`). Client JSON: gitignored
  `secrets/google-oauth-client.json` (mode 600).
- **Fly secrets**: `AUTH_MODE=both`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`,
  `GOOGLE_ALLOWED_EMAILS=alikhan37544@gmail.com`,
  `OWNER_EMAIL=alikhan37544@gmail.com`. `/api/auth/config` →
  `google_enabled:true`. `OWNER_EMAIL` claims the legacy `user_local` row so the
  owner's existing meals stay on the Google account.
- **Verified E2E** in Playwright: `/login` → Continue with Google → account →
  consent → `/` with session `user_local`, role `owner`,
  `auth_provider=google`.
- **Adding testers:** `scripts/add_tester.sh email...` updates
  `GOOGLE_ALLOWED_EMAILS` (source of truth
  `secrets/google-allowed-emails.txt`). While the app is in Testing, each tester
  must ALSO be added under Google Auth Platform → Audience → Test users (cap
  100). Publishing was still disabled on Branding completeness; not pursued.
- **Multi-photo** (web + API, same deploy): 8 photos in every mode, repeated
  roles accepted, PWA multi-select + repeatable camera capture. Android native
  picker is still single-select.

---

## 0b. Multi-select photos (2026-12-16)

- PWA capture: gallery inputs are `multiple`; a multi-selection makes the first
  photo top-down and the rest `other` evidence (each tile has a role select and
  "Make top-down"). Evidence has a role picker + separate **Take photo**
  (repeatable one-per-tap camera) and **Upload photos** (multi-select gallery).
  Roles may repeat; the old one-per-role disable is gone.
- Limits raised to **8 photos per meal in every mode** (`MAX_PHOTOS_PER_MEAL=8`,
  `MAX_PHOTOS_SCALE_MODE=8`); the Stage 1 contract already caps output at 8, and
  the 19-dish result in `docs/BENCHMARK.md` B.1 found no gain from extra angles.
  UI mirrors the cap (`maxPhotosForScaleMode()` in `apps/web/lib/image.ts`).
- Android capture is still single-pick (2+ roles; `CaptureDraft` already stores
  a role list, so only the native multi-picker is missing).

---

## 0c. Android parity + device-link sign-in (2026-12-14)

**Owner decision:** ADR-023 (device-link sign-in) extends ADR-021 to Android.

**Shipped**

- **Android multi-photo.** `CaptureDraft.photos` is now a role list
  (`top_down | angle_45 | scale | label`), not `topPhoto/anglePhoto`. Capture
  offers 45°/scale/label chips with replace + remove, and the upload sends each
  photo with its role (`apps/android/src/lib/captureDraft.ts`,
  `screens/CaptureScreen.tsx`, `api/client.ts`). Up to 4 photos; the server cap
  is unchanged.
- **Android Google sign-in without deep links.** The SDK has no cookie jar and
  no deep-link handling, so the app uses a device code: `POST
  /api/auth/device/start` → `Linking.openURL('/link?code=…')` → user approves in
  the browser with Google → app polls and adopts the session. Endpoints +
  `device_auth_codes` (schema 3) in `apps/api`; `/link` page in the PWA; login
  screen shows the code, "open browser again", and cancel. Owner password stays
  as the fallback.
- **Benchmark harness can run the 2-photo arm.** `scripts/eval_n5k.py` gained
  `--side-dir` (opens the `angle_45` arm) and `--arm` (label in the output JSON).
  First run: 19 dishes, 1 vs 2 photos → **no accuracy benefit** (MdAPE 36.2% →
  35.6%, ±25% hit rate 36.8% → 26.3%, cost +30%). Details in
  `docs/BENCHMARK.md` B.1. Keep one top-down as the default.

**Verified:** API tests **177 passed** (8 new device-link), web vitest 24,
ruff/eslint/tsc/`next build` clean, Android `tsc` clean, and the debug APK
builds (`BUILD SUCCESSFUL`, 27 s). Not verified: the browser hand-off on a real
device (no device/emulator on this machine).

**Still owner-only:** Google Cloud OAuth client + Fly secrets; `flyctl` is not
installed here, so the production migration and deploy must be run by the owner
(`docs/RUNBOOK.md §2`).

---

## 0b. Multi-user, scopes, and web lookup (2026-12-11)

**Owner decision:** ADR-021 (invite-only Google sign-in, `owner`/`member`/`viewer`
scopes, per-user quotas) and ADR-022 (capped Brave search, review candidates
only). Both were previously out of MVP scope.

**Shipped**

- `users` schema v2: `role`, `status`, `auth_provider`, `google_sub`,
  `last_login_at`. Migration `0002_multiuser` promotes the existing account to
  `owner` and is non-destructive.
- `AUTH_MODE=password|google|both`; Google authorization-code flow with a
  signed-in-cookie `state`, server-side code exchange, and identity from
  Google's userinfo endpoint. Allowlisted email → existing account is **linked**,
  never duplicated.
- `GET /api/auth/config`, `GET /api/auth/google/start`,
  `GET /api/auth/google/callback`; owner-only `GET/PATCH /api/users`.
- Read-only `viewer` scope enforced once in `require_user` (non-GET → 403);
  `status=disabled` refuses the session without deleting data.
- Per-user fairness guards: `PER_USER_DAILY_MEALS`,
  `PER_USER_DAILY_COST_CAP_USD`, checked next to the global caps.
- Web lookup: `GET /api/foods/web-status`, `POST /api/foods/web-lookup`
  (Brave, cap + 6/hour/account), and `personal_foods.source_url` so an accepted
  value keeps its provenance. Only explicit “per 100 g” snippets yield numbers.
  The review search sheet shows candidates with the source domain and requires a
  tap to apply.
- Web login page: “Continue with Google” + owner password, both driven by
  `GET /api/auth/config`.
- Tests: `test_api_google_auth.py` (14) and `test_search.py` (6); full API suite
  **169 passed**, web vitest 24, ruff/eslint/typecheck/build clean.

**Not done / needs the owner**

- Google Cloud OAuth client + redirect URI
  (`{API_BASE_URL}/api/auth/google/callback`) and Fly secrets
  (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_ALLOWED_EMAILS`).
  **The app cannot use Google sign-in until these exist.**
- Android still signs in with the owner password and has no Google flow; the
  Google redirect needs a Custom Tab + deep-link return (NitroUI has no cookie
  jar). Documented in `docs/NITROUI.md`.
- Brave API key is not configured; `SEARCH_PROVIDER=none` / `SEARCH_ENABLED=false`
  is the shipped default.
- No new accuracy claim: multi-photo roles are unchanged and the 1-vs-2-image
  benchmark arm still has not been run (see `docs/BENCHMARK.md` Part B).

---

## 0. Latest improvement pass (2026-12-06)

**Accuracy**

- Fixed the largest measured error: `oil_basis="none"` foods (milk, chai, curd, egg, potato) no longer receive a phantom 5 g/100 g oil delta. `included` recipes add oil only at **Rich**; **Standard/Light** keep the recipe baseline.
- Persisted the oil baseline and gravy category inside `per_100g_json`, so repeat + any later PATCH no longer inflates oil (rich repeat regression test).
- Corrected seed data: curd 61 kcal, chai 42 kcal, milk 3.5%, roti baseline 7 g, dal without tadka 82 kcal/0.5 g fat, biryani 200 kcal, dosa/sambar oil categories, rice/paneer/potato portions. Dataset provenance now states the USDA SR Legacy rows honestly.
- Grounding: ready-to-eat states (`fresh`, `liquid`) are no longer penalised against `cooked`; exact milk/paneer/dal matches win. `1 katori` resolves to the 150 ml katori, not the 300 ml bowl. One manual weight can no longer be reused for two items.

**Product**

- Today uses a horizontal range band (no “over goal” verdict) and invents no goal. A time-aware “Yesterday’s lunch / Your last dinner” suggestion logs a saved meal in one tap.
- Capture is camera-first with the Analyze action directly below the photo; oil/scale/kitchenware moved behind **Portion help** or into review. Review has a sticky “Looks right — save” and saved meals show “Log this again”.
- Pause now gates Today, History, and Review (Capture/Settings stay available). Hidden calories fail closed and also cover food search. The service worker no longer caches authenticated HTML and clears on logout.
- History pages with “Load older meals”; meal summaries now include range/item count, removing the per-meal refetch loop.

**Android**

- Capture draft survives tab switches; photo preview uses NitroUI `ImageFactory`; upload retries pin `eaten_at` and recover from `idempotency_conflict`; server URL changes probe `/api/health`; 401/403 recovery; read-only processing state; repeat action; per-item oil override removed (oil is dish-level).

**Deployment (2026-12-06; DeepInfra key rotated 2026-12-10):** one Fly app `gramlens` in the personal org, region `sin`, 512 MB machine with `auto_stop_machines="suspend"`, 1 GB encrypted volume, three Fly secrets (`APP_PASSWORD_HASH`, `SESSION_SECRET`, `DEEPINFRA_API_KEY`). The exposed DeepInfra key was replaced on 2026-12-10; MiMo and OpenCode Go keys still need rotation before use. Image `deployment-01M9F6HV0BTJ1C1EESV0GTKY36` (machine version 14) was deployed on 2026-12-10 with the new key, timeout changes, and beetroot/produce matching; a live one-plate DeepInfra smoke returned 200, grounded two items, and its test meal was deleted. Health, login, DB version and food search were re-checked after the final deploy. Next.js standalone and Uvicorn share one container; Fly exposes only port 3000. Live checks passed: HTTPS/HSTS/CSP, login, Today, review, repeat, export, hard delete, logout revocation, and an Android-browser (Playwright) session. Health: `GET /api/health`.

**Verified:** `uv run pytest` (148), web vitest (24), ruff/eslint/typecheck/web build, repo scan, Fly remote image build + deploy. A 100-dish Nutrition5k harness dry run with the mock provider passed 100/100 (no upload, job, or metric failures). Offline grounding over the full 507-dish Nutrition5k depth-test split matched **99.6% of label calories** (0.4% unresolved, mostly herbs/bok choy/`deprecated`); this is groundability, not match correctness. Android `tsc` + debug/release APK builds and an Android 36 emulator run against the production API: sign-in, Today, a real Nutrition5k photo, analysis, review (245 kcal, range 155–370). Live provider calls: the five-plate Nutrition5k smoke, one reanalysis, three owner-photo checks, and the 100/507-dish benchmark (about $0.34 total).

**Android releases:** [android-v1.1.0](https://github.com/alikhan37544/Gram-Lens/releases/tag/android-v1.1.0) (`app.gramlens` 1.1.0, versionCode 2: Google device-link sign-in, multi-photo roles, meal categories, helpings, verbal summary, simplified review) supersedes [android-v1.0.0](https://github.com/alikhan37544/Gram-Lens/releases/tag/android-v1.0.0). Signed with the release key stored only in gitignored `secrets/gramlens-release.jks` / `secrets/android-signing.env`. Hosted API is the default. Updates must use the same key.

**Current limits (personal use):** Fly Free one 512 MB machine + 1 GB encrypted volume, suspend on idle; worst case ~$4.83/mo before egress, well under the $5 allowance. DeepInfra app caps: $0.10/day, $1.00/month, $0.01/meal. Photo disk: ~900 MB free (roughly 4,000+ compressed photos). GitHub release asset 56 MB. No managed Postgres, dedicated IP, or second machine.

**Food coverage + match pass (2026-12-10):** added a generated **12,849-row USDA SR Legacy + FNDDS** snapshot (`data/public/usda_broad.json.gz`, 1.1 MB gzip, CC0) with search aliases; excluded the 98 curated core IDs. Added curated brewed tea/coffee, cola, aloo paratha, pav bhaji, momos, pakora, and khichdi. `data/nutrition.db` is now **12,987 foods** (12,963 plain foods + 24 recipe mirrors), 24 recipes, 83,444 aliases, 30,067 portions. Grounding now uses exact name/alias retrieval, a small food ontology, typo-tolerant scoring, and a flagged category fallback. The old “<0.65 = unresolved” cliff is gone: 0.30–0.82 chooses the closest record with `confirm_match` (and `approximate_match` below 0.65); only truly unrecognizable inputs stay at 0. Offline 507-dish Nutrition5k coverage is **99.6% of label calories matched / 0.4% unresolved**. Tests now cover bread/eggs, category fallback, qualifier-alias safety, and the broad snapshot.

**Live provider benchmark (2026-12-10):** the exposed DeepInfra key was replaced; the new key is in the Fly secret and the gitignored local env only. The 100-dish canary was **99/100 clean** at 37.6% MdAPE and 96.0 kcal MAE; the full 507-dish depth-test run was **506/507 clean** (1 dataset exclusion, 0 provider failures, 0 retries) at **32.8% MdAPE**, **102.9 kcal MAE**, **0.4% unresolved**, **$0.00054/meal**, in 82 minutes. Full metrics and the error gallery are in `docs/BENCHMARK.md` and `docs/EVAL.md`. The benchmark also found and fixed the 2,835 g cantaloupe vessel bug, the raw-fruit preparation inversion, alias-fragment composite matches, and the 12 s timeout cliff (now 20 s/45 s).

**Benchmark runbook (local only):**

```bash
# 1. Put the current key in a throwaway local env (never commit it).
#    /tmp/opencode/bench.env is already seeded with the rotated key and a
#    throwaway data dir; do not point this at production.

# 2. Start a local API on a spare port (production stays untouched).
ENV_FILE=/tmp/opencode/bench.env uv run uvicorn app.main:app \
  --app-dir apps/api --host 127.0.0.1 --port 8010

# 3. Run the first 100 official depth-test dishes.
uv run python scripts/eval_n5k.py \
  --base-url http://127.0.0.1:8010 \
  --images-dir /tmp/opencode/n5k_images/overhead \
  --metadata /tmp/opencode/n5k/dish_metadata_cafe1.csv \
  --ids /tmp/opencode/n5k/depth_test_ids.txt \
  --nutrition-db data/nutrition.db \
  --env-file /tmp/opencode/bench.env \
  --limit 100 --out /tmp/opencode/n5k100_results.json
```

The metadata/IDs are re-downloadable from the official GCS bucket if `/tmp` is cleared:

```bash
mkdir -p /tmp/opencode/n5k
curl -o /tmp/opencode/n5k/dish_metadata_cafe1.csv \
  https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/metadata/dish_metadata_cafe1.csv
curl -o /tmp/opencode/n5k/depth_test_ids.txt \
  https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/dish_ids/splits/depth_test_ids.txt
```

All 507 RGB images live in `/tmp/opencode/n5k_images/overhead` (194 MB); the metadata SHA-256 is `881df31f…a960`. The harness reports calorie MAPE/MAE with bootstrap CIs, mass MAPE, macro MAE, range coverage, unresolved items, attempts>1, cost, and wall/p50/p95 latency. It is a local-only harness; do not point it at the production app.

**Still open:** weighed Indian gold set; off-box backup/restore rehearsal; production signing; cost ledger independent of deleted meals; cumulative scale sequences and edible-portion conversion.

---

## 1. Current repo contents

```text
Gram-Lens/
├── .env                     # local, gitignored, mode 600; real provider keys (rotate!)
├── .env.example             # template; fallbacks off by default
├── apps/
│   ├── api/                 # FastAPI, SQLite, Alembic, tests
│   ├── web/                 # Next.js PWA
│   └── android/             # NitroUI Android client
├── packages/contracts/      # Stage 1 JSON Schema + example
├── data/
│   ├── public/              # curated seed (approximate; replace with USDA/measured)
│   └── private/             # gitignored: owner photos, INDB/IFCT, gold
├── evals/                   # gold schema/example; real gold gitignored
├── scripts/                 # data build, eval, seed, provider smoke, spike
├── docs/
├── Makefile, pyproject.toml, package.json, lockfiles
├── Dockerfile, fly.toml, .github/workflows/ci.yml
└── README.md, AGENTS.md, LICENSE, NOTICE
```

**Verified locally:** API pytest, web vitest/typecheck/lint/build, Android `tsc` + debug and unsigned release APK builds, `make data`, `make eval`, and the local smoke flow (login → demo meal → today). The Pixel 8 Pro (Android 16) ran the signed test release, logged in, and showed Today; the PWA login page also loaded over the LAN. The production image was built remotely by Fly and deployed; `docker build` itself is still unverified locally because this machine has no Docker daemon.

**Not verified here:** Android install/run on the owner’s phone (not requested), a volume-snapshot restore, and a full provider benchmark. Live provider calls: only the five-plate smoke and one reanalysis.

**Git state:** `main` has small, logical commits and is pushed to `origin`. The old monolithic checkpoint is preserved on `backup/monolithic-411c507` and tag `checkpoint/2026-12-06`. `.env`, `Photo-Samples/`, `data/private/`, and `*.db` are gitignored; a secret scan ran before the first push.

---

## 2. Verified provider facts (2026-12-06)

### DeepInfra — primary

- Base URL: `https://api.deepinfra.com/v1/openai`
- Model: `deepseek-ai/DeepSeek-V4.1-Flash-1017`
- OpenAI-compatible Chat Completions; vision; JSON Schema; `reasoning_effort="none"`; prompt caching.
- **No `detail` parameter.**
- Images: JPEG/PNG/WebP, ≤20MB, base64 or URL.
- Pricing: promo $0.098/$0.294/$0.003 per 1M; list $0.20/$0.60/$0.006.
- Privacy: ZDR default for ordinary directly hosted inference; no training on API data; US-based data centers; confirm processing boundary; exceptions for batch/cache/support.
- Smoke test: 2×1024×768 images + JSON Schema → correct OCR JSON, **1,016 prompt / 34 completion tokens**, ~**$0.0001096** promo.

### MiMo Token Plan — fallback 1

- Base URL: `https://token-plan-sgp.xiaomimimo.com/v1`
- Model: **`mimo-v2.6-flash`** (NOT `mimo-2.6-flash`; that returns HTTP 400).
- Vision + JSON Schema + `reasoning_effort="none"` verified; 1024×768 = **768 image tokens**.
- Prompt caching observed.
- Credit-based/coding-tool terms; personal fallback/A-B only, not a public backend.
- Smoke test: **797 prompt / 19 completion tokens**, correct OCR JSON.

### OpenCode Go — fallback 2 (DeepSeek only)

- Base URL: `https://opencode.ai/inference/go/openai/v1`
- Model: **`deepseek-v4.1-flash`** — only this model. Reject any other Go model.
- Headers: `Authorization: Bearer ...`, stable `x-opencode-session`, `User-Agent: gramlens/<version>`.
- Vision + JSON Schema + `reasoning_effort="none"` verified; 1024×768 = **518 prompt / 13 completion tokens**.
- Billed against Go allowance (`usage.opencode.billing_source="go"`, `usage.opencode.allowance`).
- Go is a coding-agent subscription; traffic is monitored for abuse. Personal low-volume fallback only; not a public app backend.
- Go model list reports DeepSeek `training: false`, `zdr: true`; ZDR agreement renewed monthly through 2026-12-31 (verify current terms).

### Search

- **Search:** `SEARCH_PROVIDER=none` by default. ADR-022 allows a capped provider (Brave) that returns review candidates only; it never auto-grounds and stays off without `SEARCH_ENABLED=true`.
- Add a separate search provider later only for branded/restaurant items; cap it.

---

## 3. Known mess / cleanup checklist

1. **Rotate all three keys.** DeepInfra, MiMo, and OpenCode Go keys are in `.env` and have been read by agent/tool transcripts. Revoke/rotate them; put new values only in `.env`. Never print them.
2. **Fallback is opt-in.** The committed template uses `VLM_FALLBACK_CHAIN=none`, `ALLOW_FALLBACKS=false`, `ALLOW_OPENCODE_GO=false`. The owner's personal `.env` currently enables `mimo,opencode_go`; that is an explicit owner-only choice. Any shared/deployed instance must default to none and show the consent screen. Do not leave old single-fallback/search placeholders; only `VLM_FALLBACK_CHAIN` and `SEARCH_PROVIDER` are canonical.
3. **Remove old unverified claims.** Tax and personal payment/card advice have been removed from `docs/ENV.md`; do not reintroduce them. Keep provider/privacy claims tied to official documentation.
4. **Split envs when scaffolding.** Root `.env` for scripts; `apps/api/.env` for server secrets; `apps/web/.env.local` for `NEXT_PUBLIC_*` only.
5. **Add config validation.** Allow empty fallback chain and `SEARCH_PROVIDER=none`; fail only when a selected provider lacks its key. Reject `OPENCODE_GO_MODEL != deepseek-v4.1-flash`.
6. **Pin provider contracts.** No `detail`; JSON Schema; `reasoning_effort="none"`; `max_tokens` explicit; 1024px images; 20MB max.
7. **Add tests before UI.** Provider smoke tests, schema validation, scale/label parsers, math invariants, matcher QA.

---

## 4. What the MVP must do

- Android Chrome PWA; owner + invited testers (ADR-021).
- 1 top-down photo default; 45° on demand/accuracy mode; optional scale/label close-up.
- Optional second photo: 45° when needed/accuracy mode; optional scale LCD or label close-up.
- Optional manual weight; sanity-check against visual/label; never block.
- Kitchenware presets (plate/katori/bowl/roti/glass/spoon) with saved overrides.
- Indian recipe/preset grounding; private INDB/IFCT optional; USDA + curated staples baseline.
- Oil/richness as an **extra delta** over recipe baseline; no double counting.
- Review cards with portion chips, gram sliders, confidence; “Looks right” saves.
- Eval store: raw photos, raw VLM JSON, grounding trace, initial prediction, final correction, versions, tokens/cost/latency.
- Deploy, backups, export/delete, privacy/terms, medical/allergen disclaimer, ED guardrails (Phase 1 exit).

**Out of MVP:** barcode, offline sync, health sync, Hindi/regional UI, restaurant menu DB, payments, native iOS app, geometry volume, ingredient-level recipe builder. Multi-user accounts and capped search were lifted by ADR-021/ADR-022. The Android NitroUI client is in scope.

---

## 5. Phase 1 scaffold (implemented)

The runnable vertical slice now exists. The original checklist is retained as the contract it was built against:

- `pyproject.toml` (uv), `package.json`/`pnpm-lock.yaml`, `Makefile` with `dev/test/lint/eval/smoke-providers`.
- `apps/api/app/{main,config,auth}.py`, `routes/`, `stages/`, `providers/`, `db/`, `prompts/`, migrations.
- `apps/api/providers/base.py` + one OpenAI-compatible adapter; mock provider for tests.
- `packages/contracts/stage1.schema.json` (already present) + `tests/contract/` generated-schema equality test.
- `tests/fixtures/providers/*.json` recorded responses; no paid calls in tests.
- `make smoke-providers` that lists models and runs one tiny JSON/vision request per configured provider, printing no keys.
- CI: lint, typecheck, unit/property tests, contract tests, secret scan, dependency scan.
- A first end-to-end test: fixture photos + mocked provider → Stage 1 → Stage 2 → Stage 3 → saved meal.

Do not build the PWA until this slice runs.

---

## 6. Next tasks in order

### Phase 0 — provider + accuracy spike (3–5 days)

1. Rotate keys; verify each provider with a tiny JSON/vision smoke test; record usage. No paid loops.
2. Validate `packages/contracts/stage1.schema.json` against `examples/stage1.example.json`; use it for all provider calls.
3. Build `scripts/spike/analyze.py` (throwaway): images + note → provider → parsed JSON + cost/allowance.
4. Build `scripts/spike/ocr.py`: 20 scale crops (seven-seg + VLM) and 10 label crops (VLM/OCR).
5. Build `scripts/spike/eval.py`: predictions vs gold CSV; calculate MAPE/MAE/CIs.
6. Capture 10–20 benchmark meals; weigh where practical; record recipe/portion data for unweighed meals.
7. Run 1 vs 2 images × 2 prompts × DeepInfra/MiMo; OpenCode Go as fallback check only.
8. Measure prompt/output tokens and latency for 1/2/3/4 images on each provider.
9. Decide primary model, image default, prompt version, and whether fallbacks stay enabled; no hybrid in Phase 0.

**Exit:** `docs/BENCHMARK.md` with numbers + a clear decision. The UI was built ahead of this gate at the owner's request; the benchmark is still pending.

### Phase 1 — core MVP (implemented slice)

- Monorepo scaffold; FastAPI + Next.js PWA; SQLite; auth; provider adapter + contract tests.
- USDA + curated Indian staples; matcher v1; private INDB/IFCT if available.
- Stage 1/2/3 + async jobs/progress (idempotency, heartbeat, 30s deadline).
- Capture/review/save; 1-photo default; kitchenware presets; manual weight first, scale OCR if time; oil toggle.
- Privacy/terms/medical/allergen disclaimer + ED guardrails; export/delete + deletion tests.
- Eval logging; deploy; backups.

**Status:** scaffold, auth, pipeline, mock/real adapters, PWA, NitroUI Android client, export/delete, and tests are implemented. **Still pending:** 10 real provider-backed meals, live provider smoke, deployment/backups, and the weighed gold set.

**Exit:** 10 real meals end-to-end; <15s review; no hard failures; cost <$0.0015/meal list; export/delete verified.

### Phase 1.5 — invite-only testers (implemented 2026-12-11)

- Google sign-in with an email allowlist; existing-email linking; owner password fallback.
- Scopes (`owner`/`member`/`viewer`) and per-account disable.
- Per-user daily meal/cost quotas next to the global caps.
- Capped search as review candidates only (`SEARCH_ENABLED=false` by default).
- **Exit:** owner creates the Google OAuth client, sets the Fly secrets, and one real invitee signs in on the PWA; Android stays on the password path.

### Phase 2 — accuracy/UX hardening (3–4 weeks)

- Matcher v2 + preparation compatibility + aliases.
- Recipe/portion presets; fill-fraction/density table; confidence ranges.
- Label OCR + validation; scale sanity checks; evidence fusion.
- 30–50 meal gold set with 10 held out; metrics + CIs; prompt/model tuning; error taxonomy.
- Personal cache/correction learning.

**Exit:** meet accuracy gates in plan §5.3; hold-out MAPE within target; wrong-match rate <5% on a 20-meal review sample; two weeks of daily use.

### Phase 3 — polish/reliability (1–2 weeks)

- Optional TOTP; retention/backup-expiry hardening.
- Backups + restore drill; monitoring/alerts; cost dashboard.
- Accessibility, dark mode, large touch targets, device matrix.
- Documentation/runbook; onboarding.

---

## 7. Next tasks

1. **Android hardening** — test on a physical device, add a CameraX/guide-overlay path, and decide on Keystore-backed session storage.
2. **Live provider smoke** — one tiny DeepInfra/MiMo/Go call after key rotation; never print keys.
3. **Real 10-meal pass** — run the PWA on real home-cooked meals, fix review/capture friction, record latency/cost.
4. **Weighed gold set** — start the 30–50 meal protocol in `docs/DATASET.md`; no accuracy claim before it exists.
5. **Deploy + backup** — Fly API/volume, Vercel or same-origin web, Litestream/restore drill, export/delete verification.

The obsolete "file map to create" section was removed after the scaffold landed; the actual tree is in §1.

---

## 8. Env checklist

Required for the default path (no fallbacks, no search):

```dotenv
APP_ENV=development
APP_PASSWORD_HASH=...
SESSION_SECRET=...
AUTH_MODE=both
GOOGLE_CLIENT_ID=...            # Google Cloud OAuth client
GOOGLE_CLIENT_SECRET=...
GOOGLE_ALLOWED_EMAILS=tester1@example.com,tester2@example.com
GOOGLE_ALLOW_SIGNUP=false
OWNER_EMAIL=...
DATABASE_URL=sqlite:///./data/app.db   # Fly: sqlite:////data/app.db
DATA_DIR=./data
VLM_PROVIDER=deepinfra
DEEPINFRA_API_KEY=...
DEEPINFRA_BASE_URL=https://api.deepinfra.com/v1/openai
DEEPINFRA_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017
VLM_REASONING_EFFORT=none
VLM_MAX_OUTPUT_TOKENS=1600
VLM_MAX_RETRIES=1
VLM_FALLBACK_CHAIN=none
ALLOW_FALLBACKS=false
ALLOW_OPENCODE_GO=false
SEARCH_PROVIDER=none
SEARCH_ENABLED=false
DAILY_COST_CAP_USD=0.50
MONTHLY_COST_CAP_USD=10.00
MAX_COST_PER_MEAL_USD=0.005
PER_USER_DAILY_MEALS=12
PER_USER_DAILY_COST_CAP_USD=0.05
VLM_TOTAL_TIMEOUT_SECONDS=30
```

Optional fallback additions (only after consent):

```dotenv
VLM_FALLBACK_CHAIN=mimo,opencode_go
ALLOW_FALLBACKS=true
ALLOW_OPENCODE_GO=true
MIMO_API_KEY=...
MIMO_BASE_URL=https://token-plan-sgp.xiaomimimo.com/v1
MIMO_MODEL=mimo-v2.6-flash
OPENCODE_GO_API_KEY=...
OPENCODE_GO_BASE_URL=https://opencode.ai/inference/go/openai/v1
OPENCODE_GO_MODEL=deepseek-v4.1-flash
OPENCODE_GO_USER_AGENT=gramlens/0.1
```

Full matrix, validation, and troubleshooting: `docs/ENV.md`.

---

## 9. Open questions for the owner

**Single source:** `docs/OPEN_QUESTIONS.md`. Still open: DeepInfra monthly cap; rotate any provider key that appears in a transcript; hosting/domain; private/personal INDB/IFCT; gold-set availability; kitchenware measurements. Export/delete are implemented. Fallbacks are enabled in the owner’s local `.env` only. Keep `SEARCH_PROVIDER=none` unless a search key/cap is added.

---

## 10. Do not do this

- Do not commit `.env` or keys.
- Do not send `detail` to any provider.
- Do not use `mimo-2.6-flash`.
- Do not route OpenCode Go to any model except `deepseek-v4.1-flash`.
- Do not make MiMo/Go the primary or public backend.
- Do not add web search without a key, cap, and privacy disclosure.
- Do not leave `max_tokens` unset.
- Do not add MVP scope from the “out” list.
- Do not change accuracy behavior without the gold-set regression gate.

**Next gate:** Phase 0. No production UI until the benchmark report exists.
