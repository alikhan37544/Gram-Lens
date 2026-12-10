# GramLens

Personal-first, scale-aware, grounded calorie and macro tracker for home-cooked meals. Android Chrome PWA plus a **NitroUI** native Android client.

**Status:** Phase 1 vertical slice implemented, hardened, and deployed. Live PWA: **https://gramlens.fly.dev** (Fly.io, one suspend-on-idle machine, SQLite + photos on an encrypted volume). FastAPI + SQLite API, Next.js PWA, signed NitroUI Android release APK (GitHub Releases), deterministic nutrition math, and mock/real provider adapters. Today uses an honest energy range band and counts only saved meals; saved meals can be logged again in one tap; pause/hidden-calorie settings cover the whole dashboard. The API (146 tests) and web (24 tests) suites pass; the Android release flow was exercised on an emulator. The nutrition DB now ships 12,987 foods: a curated 98-food USDA core, a generated 12,849-row USDA SR Legacy/FNDDS snapshot, and 16 Indian ingredients plus 24 composite dishes. The matcher picks the closest local record and flags low-confidence matches instead of dropping a food whose name is not exact. No Indian calorie-accuracy claim yet; the weighed gold set is still to be collected.

## Download the Android app

[GramLens Android 1.0.0](https://github.com/alikhan37544/Gram-Lens/releases/tag/android-v1.0.0) is a signed sideload APK. The hosted server is prefilled (`https://gramlens.fly.dev/api`); use **Change server** for a local emulator. Photos are compressed and location-stripped on-device.

## Quick start

```bash
cp .env.example .env
chmod 600 .env
# set APP_PASSWORD, SESSION_SECRET, and DEEPINFRA_API_KEY
make install
make data
make dev            # API :8000, web :3000
```

Open `http://localhost:3000`. The local password is `APP_PASSWORD` in `.env`. The production deployment uses the same password, stored only as an Argon2 hash in Fly secrets. The demo-meal action is hidden unless the web build sets `NEXT_PUBLIC_DEV_TOOLS=1`; use it only for local UI work. `VLM_PROVIDER=mock` exercises the pipeline without a paid call.

```bash
make test            # pytest + vitest
make lint            # ruff + eslint + tsc + repo checks
make eval            # gold-set metrics / regression gate (synthetic self-test today)
make smoke-providers # tiny live checks; never prints keys
make android-typecheck
make android-build   # debug APK; see apps/android/README.md for the toolchain
```

Android toolchain: Bun, JDK 17, Android SDK 36, NDK 29.0.14206865, CMake 3.22.1, Ninja. The app is a standalone Bun project, not a pnpm workspace member. Release builds are signed only when `GRAMLENS_KEYSTORE` and its password/alias env vars are set.

## Architecture

| Layer | Choice |
|---|---|
| Web PWA | Next.js 16, React 19, TypeScript, hand-written CSS |
| API | FastAPI, SQLite (WAL), Alembic migrations, in-process job runner |
| Perception | DeepInfra `deepseek-ai/DeepSeek-V4.1-Flash-1017`; MiMo and OpenCode Go are opt-in fallbacks |
| Nutrition | Read-only SQLite built from curated/USDA data; deterministic Python math |
| Android | **NitroUI by Margelo** (hard dependency), Kotlin/React native views |

Stage 1 is perception/OCR only. Stage 2 grounds food records. Stage 3 does all math in Python, including an explicit dish-level oil delta. Stage 4 stores the eval record. Web search is off for the MVP.

## Accuracy honesty

- No public dataset combines Indian home-cooked meals, weighed portions, and independent calorie truth.
- Nutrition5k (CC BY 4.0) is used only for pipeline/method validation; it is US cafeteria food. The live DeepInfra benchmark is reported in `docs/BENCHMARK.md`: 100-dish canary 99/100 clean; full 507-dish split 506/507 clean, 32.8% calorie MdAPE, 103 kcal MAE, 0.4% unresolved. Error is against Nutrition5k labels, not Indian calorie truth. One plate hid chicken under a salad, which no overhead photo can recover.
- Indian Thali WED has useful ±1 g weights but circular calorie labels and an unresolved license. Weights only, with permission.
- The real gate is a private 30–50 meal weighed Indian set, computed with USDA and IFCT independently. Until then, the app shows ranges and confidence, not clinical accuracy.

See `docs/DATASET.md`, `docs/DATASETS.md`, and `docs/EVAL.md`.

## Security

`.env` is gitignored and mode `600`. The exposed DeepInfra key was rotated on 2026-12-10; the new key is set as a Fly secret and in the gitignored local env only. The MiMo and OpenCode Go keys were also exposed in earlier transcripts and **still need rotation before use**. Never commit `.env`, `secrets/`, `Photo-Samples/`, `data/private/`, gold data, or databases.

The local login guide and a private copy of the env live in **gitignored** `secrets/` (`README.md` has the password; `app.env` is the backup). That folder is also excluded from Docker and repo scans.

## Docs

- [`docs/GRAMLENS_PLAN.md`](docs/GRAMLENS_PLAN.md) — research-grounded MVP plan.
- [`docs/BUILD.md`](docs/BUILD.md) — implementation contract.
- [`docs/API.md`](docs/API.md), [`docs/DB.md`](docs/DB.md) — runtime contracts.
- [`docs/ENV.md`](docs/ENV.md) — environment and provider matrix.
- [`docs/EVAL.md`](docs/EVAL.md), [`docs/DATASET.md`](docs/DATASET.md), [`docs/DATASETS.md`](docs/DATASETS.md) — accuracy and data.
- [`docs/NITROUI.md`](docs/NITROUI.md) — Android client constraints and upstream performance candidate.
- [`docs/HOSTING.md`](docs/HOSTING.md) — free/near-free deployment without the PC.
- [`docs/HANDOFF.md`](docs/HANDOFF.md) — current state and next tasks.
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — ADRs.
- [`docs/PRIVACY.md`](docs/PRIVACY.md), [`docs/TERMS.md`](docs/TERMS.md), [`docs/MEDICAL_DISCLAIMER.md`](docs/MEDICAL_DISCLAIMER.md), [`docs/ED_GUARDRAILS.md`](docs/ED_GUARDRAILS.md) — safety/legal copy.
