# AGENTS.md — GramLens handoff instructions

**Status:** Phase 1 vertical slice implemented (API + PWA); Android NitroUI client builds debug and unsigned release APKs.  
**Owner:** owner-operated, invite-only testers (Google sign-in + scopes, ADR-021).  
**Android:** NitroUI by Margelo is a hard dependency. Do not substitute React Native, Expo, Capacitor, or a WebView. If NitroUI blocks a feature, document the limitation with file/line evidence; do not route around it silently.  
**Read order:** `docs/GRAMLENS_PLAN.md` → `docs/HANDOFF.md` → `AGENTS.md` → `docs/BUILD.md` → `docs/ENV.md` → `docs/API.md` → `docs/DB.md` → `docs/EVAL.md` → `docs/DATASET.md` → `docs/DATASETS.md` → `docs/NITROUI.md` → `packages/contracts/stage1.schema.json` → `docs/DECISIONS.md`.

This file is the contract for any coding agent working in this repo. If a request conflicts with this file, stop and ask the owner.

---

## 1. What we are building

A personal-first, scale-aware, grounded calorie/macro logger for **home-cooked Indian meals**, used primarily on **Android Chrome as a PWA**, with a native Android client built on **NitroUI by Margelo**.

MVP loop:

```text
1 top-down photo by default (45° on demand/accuracy mode)
  + optional scale close-up/manual weight
  + optional label close-up
  → DeepInfra perception (no calorie math)
  → local grounding (personal cache → SQLite → recipes/presets)
  → deterministic Python math + oil delta + ranges
  → confidence-gated review
  → save + eval record
```

**Do not build:** barcode, offline sync, Apple Health/Google Fit, Hindi/regional UI, restaurant menu DB, payments, native **iOS** app, or geometry volume in the MVP.

Multi-user accounts (invite-only Google sign-in + owner/member/viewer scopes) and capped web search were lifted into scope by the owner on 2026-12-11 — see ADR-021 and ADR-022. Everything else in that list still needs an explicit owner decision and an ADR. The Android NitroUI client is explicitly in scope; other native shells are post-MVP and evidence-gated.

---

## 2. Provider contract (critical)

| Role | Provider | Base URL | Model |
|---|---|---|---|
| Primary | DeepInfra | `https://api.deepinfra.com/v1/openai` | `deepseek-ai/DeepSeek-V4.1-Flash-1017` |
| Fallback 1 | MiMo Token Plan | `https://token-plan-sgp.xiaomimimo.com/v1` | `mimo-v2.6-flash` |
| Fallback 2 | OpenCode Go | `https://opencode.ai/inference/go/openai/v1` | `deepseek-v4.1-flash` **only** |

Rules:

- OpenAI-compatible **Chat Completions** only. Do not build a Responses-API dependency.
- Send `reasoning_effort="none"` for Stage 1/2.
- Use `response_format={"type":"json_schema","json_schema":{"name":...,"strict":true,"schema":...}}`.
- Set `max_tokens` explicitly (1,200–1,600). DeepInfra defaults to 65,536 if omitted.
- **Never send `detail`.** DeepInfra documents it as unsupported.
- Images: 1024px long edge; JPEG/PNG/WebP; ≤20MB each; base64 or public URL.
- Static system prompt/schema/rules first; dynamic content after; stable `prompt_cache_key`.
- Validate output with Pydantic; one repair attempt; no loops.
- Fallback is opt-in: template `VLM_FALLBACK_CHAIN=none`; personal opt-in `mimo,opencode_go` with `ALLOW_FALLBACKS=true` / `ALLOW_OPENCODE_GO=true`; one attempt per provider; no cycles.
- OpenCode Go: reject any model other than `deepseek-v4.1-flash`; send `x-opencode-session` and `gramlens/<version>` UA.
- Web grounding is off by default (`SEARCH_PROVIDER=none`). ADR-022 allows a capped search provider that returns **review candidates only**; it must never auto-ground a food or feed Stage 3 math. Do not add a search call silently, and do not enable it without a key, a daily cap, and the privacy disclosure.

Provider details are in `docs/ENV.md`. Do not hardcode keys or provider URLs in prompts.

---

## 3. Secrets and env

- **Never commit `.env`.** `.env` is gitignored; `.env.example` has placeholders only.
- The current `.env` contains real keys that have been exposed in transcripts. **Rotate all three before using them.** Put new values in `.env` only; never print them.
- Production: Fly secrets / Vercel env; never repo files.
- Split envs when scaffolding:
  - root `.env` — local scripts only
  - `apps/api/.env` — server secrets
  - `apps/web/.env.local` — `NEXT_PUBLIC_*` only
- Never put provider keys in `NEXT_PUBLIC_*` or client bundles.
- Google OAuth (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`) and the tester allowlist (`GOOGLE_ALLOWED_EMAILS`) are server env / Fly secrets only. Never widen the allowlist silently; adding a tester is an explicit owner edit.
- Search keys (`SEARCH_API_KEY`) are server env only, and search stays disabled unless `SEARCH_ENABLED=true`.
- Redact `Authorization`, `x-api-key`, and key-like strings from logs/Sentry.

Read `docs/ENV.md` before changing any env var.

---

## 4. Architecture guardrails

- **Stage 1 (VLM):** perception/OCR only. No calories/macros except transcribing a label.
- **Stage 2 (grounding):** personal cache → local SQLite → recipes/presets. Web search is off.
- **Stage 3 (math):** pure Python. `grams × per_100g / 100`, oil delta, energy validation, ranges. No LLM.
- **Stage 4 (eval):** store raw photos, raw VLM JSON, grounding trace, initial prediction, final correction, model/prompt/schema/db versions, tokens/cost/latency.
- Canonical internal unit: grams. Convert at the edges.
- Oil is an **extra delta** over the recipe baseline; never blindly add oil to a recipe that already includes it.
- Scale is optional: OCR or manual entry; sanity-check against visual/label; never block saving.
- Kitchenware presets are standard, user-overridable, versioned, and saved.
- Always show a range when evidence is uncertain; never imply clinical accuracy.
- Keep `user_id` on all rows even though the MVP is single-user.

---

## 5. Data and legal guardrails

- USDA FoodData Central is CC0; use it for generic/raw foods.
- INDB/IFCT are **private/personal-use only**; do not commit them or redistribute them. Keep them in `data/private/` (gitignored). Public curated values must come only from USDA or our own recipes/measurements. See `NOTICE` and `data/README.md`.
- Code is MIT (`LICENSE`); data is not covered by the code license.
- Do not add AGPL dependencies to public code (e.g., `nodef/ifct2017`); keep any such tooling out of the shipped repo.
- Open Food Facts is ODbL; India coverage is thin. Optional later.
- Public repo may ship code, schemas, USDA-derived/curated public data.
- INDB has anomalies (e.g. poha 295 kcal/100g, cutlet 2,325 kcal/serving). QA every import: energy identity, serving consistency, plausibility, duplicates.
- No medical claims. Add a disclaimer; add eating-disorder guardrails (hide calories, no “burn it off” language).
- DPDP readiness: notice, consent, purpose limitation, export/delete, grievance contact.

---

## 6. Accuracy rules

- Accuracy hierarchy: **scale > label > kitchenware preset > plate-anchored VLM > generic VLM.**
- Multi-angle is **evidence roles**, not “more angles = better.” Top-down = area/count; 45° = height/layers; scale/label = exact.
- Generic multi-angle VLM prompting does not improve calories (2026 evidence). Do not market it as magic.
- Hidden fat is the dominant error. Oil/richness must be explicit and double-count-safe.
- Do not add a model/prompt change without running the gold-set eval.
- Regression gate: block deploy if held-out calorie MAPE worsens by >3 absolute points, scale OCR exact drops below 95%, or wrong-match rate exceeds 5%. See `docs/EVAL.md`.
- Never call an unweighed photo "gold" or report calorie MAPE from it. Owner photos are a visual/identification set only.
- Never score a prediction against the same composition table used to generate it. Use an independent USDA/IFCT table and name it in the result.
- Public datasets validate the method, not Indian home-cooked accuracy. Nutrition5k is US cafeteria; WED is Indian canteen weights only. See `docs/DATASETS.md`.

---

## 7. Build/test commands (planned; create these)

```bash
make dev            # api + web
make test           # pytest + vitest
make lint           # ruff + eslint + typecheck
make eval           # gold-set metrics + regression gate
make smoke-providers # model-listing + tiny JSON/vision checks, no secrets printed
```

Until these exist, document every manual command in `docs/HANDOFF.md`.

---

## 8. Definition of done for a task

- Code + tests + docs updated.
- No secrets in diff, logs, fixtures, or screenshots.
- Env changes reflected in `.env.example` and `docs/ENV.md`.
- Provider changes reflected in `docs/ENV.md` + `docs/DECISIONS.md`.
- Eval/regression run for any accuracy-affecting change.
- `git status` reviewed; no accidental `.env`, DB, photo, or private data.
- Handoff note added to `docs/HANDOFF.md` if the next agent needs context.

---

## 9. If you are an AI agent

- Read the plan and handoff docs before coding.
- Do not “fix” the plan by inventing provider behavior; verify with docs or a tiny smoke test.
- Do not make paid API calls in a loop; use the smallest possible smoke test and log cost/allowance.
- Do not rotate/delete keys or change billing; ask the owner.
- Do not remove privacy/disclaimer text to simplify UI.
- Do not add scope from the “post-MVP” list without an explicit request.
- When uncertain, write the question in `docs/HANDOFF.md` under “Open questions” and stop.

## 10. Android / NitroUI

- `apps/android` is a **standalone Bun project**; keep it out of the pnpm workspace.
- NitroUI is a hard dependency. Do not substitute React Native, Expo, Capacitor, or a WebView. If a feature is blocked, document the exact limitation (file/line, version, repro) and stop; do not route around it silently.
- The emulator API base is `http://10.0.2.2:8000/api`; physical devices need a LAN override. Never ship provider keys in the app.
- Preserve the same API contract, guardrails, ranges, and ED/privacy copy as the PWA.
- Upstream contribution work happens in a separate clone under `/tmp` first; no drive-by refactors, no AI-slop docs. Performance claims need a benchmark and a minimal test. Known gaps and the current PR candidate are in `docs/NITROUI.md`.

**Current next gate:** weighed Indian gold set + live provider benchmark. Public data validates the method only; it cannot support an Indian home-cooked calorie claim.
