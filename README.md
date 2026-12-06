# GramLens

Personal-first, scale-aware, grounded AI calorie and macro tracker for Indian home-cooked meals.

**Status:** planning. No application code yet.

## Read this first

- **[`docs/GRAMLENS_PLAN.md`](docs/GRAMLENS_PLAN.md)** — the research-grounded MVP plan: architecture, schemas, data model, accuracy gates, cost model, roadmap, edge cases.
- **[`docs/HANDOFF.md`](docs/HANDOFF.md)** — current repo state, verified provider facts, cleanup checklist, and next tasks for a new coding agent.
- **[`docs/BUILD.md`](docs/BUILD.md)** — implementation contract used to build the Phase 1 scaffold.
- **[`docs/DATASET.md`](docs/DATASET.md)** — golden-dataset contract: tiers, weighing protocol, QA, two-table rule.
- **[`docs/DATASETS.md`](docs/DATASETS.md)** — verified public dataset decision (Nutrition5k/WED/USDA) and licensing.
- **[`AGENTS.md`](AGENTS.md)** — provider contract and guardrails for any AI coding agent working in this repo.
- **[`docs/ENV.md`](docs/ENV.md)** — environment matrix, provider contracts, defaults, validation, and security notes.
- **[`docs/API.md`](docs/API.md)** — endpoint, error, idempotency, export/deletion contract.
- **[`docs/EVAL.md`](docs/EVAL.md)** — gold-set protocol, metrics, CIs, regression gate.
- **[`docs/DB.md`](docs/DB.md)** — canonical SQLite DDL and migration rules.
- **[`docs/OPEN_QUESTIONS.md`](docs/OPEN_QUESTIONS.md)** — single owner/status table.
- **[`docs/RUNBOOK.md`](docs/RUNBOOK.md)** — deploy, migrate, backup, key rotation, outage, deletion.
- **[`docs/PRIVACY.md`](docs/PRIVACY.md)**, **[`docs/TERMS.md`](docs/TERMS.md)**, **[`docs/MEDICAL_DISCLAIMER.md`](docs/MEDICAL_DISCLAIMER.md)**, **[`docs/ED_GUARDRAILS.md`](docs/ED_GUARDRAILS.md)** — draft legal/safety copy.
- **[`docs/DECISIONS.md`](docs/DECISIONS.md)** — ADRs and locked decisions.

## Provider

Primary VLM: **DeepInfra** — `deepseek-ai/DeepSeek-V4.1-Flash-1017` via OpenAI-compatible Chat Completions.

- Vision + JSON Schema + `reasoning_effort="none"` verified with a smoke test (2×1024×768 images, 1,016 prompt tokens, 34 output tokens, ~$0.00011 at promo pricing).
- DeepInfra does **not** support the `detail` image parameter; do not send it.
- DeepInfra has no built-in web search/fetch for this model. Tier 3 web grounding is **off by default**.
- Optional fallback chain (opt-in, default `none`): **MiMo Token Plan** (`mimo-v2.6-flash`) → **OpenCode Go** (`deepseek-v4.1-flash` only). Both are personal fallback/A-B paths; OpenCode Go is a coding-agent subscription, not a public app backend. Enable only after consenting to the routing and setting `ALLOW_FALLBACKS=true` / `ALLOW_OPENCODE_GO=true`.
- Official DeepSeek fallback/search is **disabled by default**; it requires a separate key and has different privacy terms.

DeepInfra states zero data retention by default for ordinary directly hosted inference and does not train on API data, subject to its terms/exceptions. Treat it as a third-party processor; consent and data-processing disclosures still apply.

## Security notice

The local `.env` currently contains real DeepInfra, MiMo Token Plan, and OpenCode Go keys. It is gitignored, but the keys have been read by agent/tool transcripts. **Rotate all three in their dashboards before continuing**, then paste the new values into `.env`. Never commit `.env` or print the keys.

## Local setup (once code exists)

```bash
cp .env.example .env
chmod 600 .env
# set DEEPINFRA_API_KEY, APP_PASSWORD_HASH, SESSION_SECRET
# leave VLM_FALLBACK_CHAIN=none, ALLOW_FALLBACKS=false, SEARCH_PROVIDER=none
# add MIMO_API_KEY / OPENCODE_GO_API_KEY only if you opt into fallbacks
# set DATABASE_URL (local: sqlite:///./data/app.db; Fly: sqlite:////data/app.db)
# keep DAILY_COST_CAP_USD=0.50 and MONTHLY_COST_CAP_USD=10.00
```

Generate auth material:

```bash
openssl rand -hex 32   # SESSION_SECRET
python -c "from argon2 import PasswordHasher; print(PasswordHasher().hash('your-password'))"
```

Next step after review: rotate all three keys, confirm `docs/OPEN_QUESTIONS.md`, then run the Phase 0 benchmark spike.
