# Environment & Provider Contract

**Status:** handoff document · updated 2026-12-06  
**Scope:** single-user MVP · Android Chrome PWA · DeepInfra primary · MiMo + OpenCode Go fallbacks  
**Rule:** this file is the source of truth for env names and provider behavior. If code disagrees, fix the code.

---

## 0. Security first — rotate the keys

Real DeepInfra, MiMo Token Plan, and OpenCode Go keys are currently present in the local `.env`. `.env` is gitignored, but the keys have been read by agent/tool transcripts. Treat all three as exposed.

1. Revoke/rotate each key in its provider dashboard.
2. Put the new values only in `.env` (local) or Fly secrets (production).
3. Never print keys in chat, logs, screenshots, issues, or commits.
4. Never put keys in `NEXT_PUBLIC_*` variables or client bundles.
5. If a key leaks, rotate first; do not wait to clean logs.

`.gitignore` must keep:

```gitignore
.env
.env.*
!.env.example
```

---

## 1. Provider matrix

| Role | Provider | Base URL | Model ID | Auth env | Notes |
|---|---|---|---|---|---|
| Primary | **DeepInfra** | `https://api.deepinfra.com/v1/openai` | `deepseek-ai/DeepSeek-V4.1-Flash-1017` | `DEEPINFRA_API_KEY` | OpenAI-compatible Chat Completions; vision; JSON Schema; `reasoning_effort="none"`; prompt caching; ZDR default for directly hosted inference; **no `detail`**; max 20MB/image |
| Fallback 1 | **MiMo Token Plan (SG)** | `https://token-plan-sgp.xiaomimimo.com/v1` | `mimo-v2.6-flash` | `MIMO_API_KEY` | OpenAI-compatible; vision; JSON Schema; `reasoning_effort="none"`; one 1024×768 image = 768 image tokens; credit-based; coding-tool terms; fallback/A-B only. **`mimo-2.6-flash` is rejected.** |
| Fallback 2 | **OpenCode Go** | `https://opencode.ai/inference/go/openai/v1` | `deepseek-v4.1-flash` | `OPENCODE_GO_API_KEY` | OpenAI-compatible; vision; JSON Schema; `reasoning_effort="none"`; one 1024×768 image = 518 prompt tokens; Go subscription allowance; **DeepSeek model ONLY**; send `x-opencode-session` + `gramlens/...` UA; personal low-volume fallback only |
| Optional, disabled | **DeepSeek official** | `https://api.deepseek.com` | `deepseek-flash` | `DEEPSEEK_API_KEY` | Different API (Responses) and different privacy/retention terms. Do not enable without explicit consent. |
| Search | **None for MVP** | — | — | — | `SEARCH_PROVIDER=none`. DeepInfra/MiMo/Go are not search providers. Add a separate search provider later. |

### Verified smoke tests (2026-12-06)

- **DeepInfra:** 2×1024×768 PNG + strict JSON Schema + `reasoning_effort="none"` → correct OCR JSON, **1,016 prompt / 34 completion tokens**, ~**$0.0001096** at promo pricing.
- **MiMo:** `mimo-v2.6-flash` + 1024×768 image + strict JSON Schema + `reasoning_effort="none"` → correct OCR JSON, **797 prompt (768 image) / 19 completion** tokens. `mimo-2.6-flash` → HTTP 400 “Unsupported model”.
- **OpenCode Go:** `deepseek-v4.1-flash` + 1024×768 image + strict JSON Schema + `reasoning_effort="none"` → correct OCR JSON, **518 prompt / 13 completion tokens**, billed to Go allowance.

---

## 2. Canonical `.env.example`

Keep this file in sync with code. Do not add a provider without adding its block and validation here.

```dotenv
# --- App ---
APP_ENV=development
APP_NAME=GramLens
APP_BASE_URL=http://localhost:3000
API_BASE_URL=http://localhost:8000
TIMEZONE=Asia/Kolkata
LOG_LEVEL=INFO

# --- Auth (single-user) ---
APP_PASSWORD=replace_me_with_a_long_password
APP_PASSWORD_HASH=
SESSION_SECRET=replace_me_with_32_byte_random_hex
SESSION_COOKIE_NAME=gramlens_session
TOTP_SECRET=
RUN_JOBS_INLINE=false
ALLOW_DEMO=true

# --- Database / storage ---
DATA_DIR=./data
DATABASE_URL=sqlite:///./data/app.db
NUTRITION_DB_PATH=./data/nutrition.db
PHOTO_STORAGE_DIR=./data/photos
PHOTO_RETENTION_DAYS=90

# --- Upload limits ---
MAX_PHOTOS_PER_MEAL=4
MAX_PHOTOS_SCALE_MODE=8
MAX_UPLOAD_MB=10
LABEL_MAX_EDGE=1280
IMAGE_MAX_EDGE=1024
IMAGE_QUALITY=0.8

# --- VLM routing ---
# deepinfra (primary) | mimo | opencode_go | mock (dev/test only)
VLM_PROVIDER=deepinfra
VLM_FALLBACK_CHAIN=none
ALLOW_FALLBACKS=false
ALLOW_OPENCODE_GO=false
VLM_REASONING_EFFORT=none
VLM_MAX_OUTPUT_TOKENS=1600
VLM_TEMPERATURE=0.2
VLM_TIMEOUT_SECONDS=12
VLM_MAX_RETRIES=1
VLM_TOTAL_TIMEOUT_SECONDS=30

# --- DeepInfra (primary) ---
DEEPINFRA_API_KEY=replace_me
DEEPINFRA_BASE_URL=https://api.deepinfra.com/v1/openai
DEEPINFRA_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017
DEEPINFRA_SERVICE_TIER=standard
DEEPINFRA_PROMPT_CACHE_KEY=gramlens-stage1-v1
DEEPINFRA_TIMEOUT_SECONDS=12
DEEPINFRA_PRICE_INPUT_PER_M=0.098
DEEPINFRA_PRICE_OUTPUT_PER_M=0.294
DEEPINFRA_PRICE_CACHED_PER_M=0.003

# --- MiMo Token Plan (fallback 1) ---
# Credit-based and intended for coding tools; personal fallback/A-B only.
MIMO_API_KEY=replace_me
MIMO_BASE_URL=https://token-plan-sgp.xiaomimimo.com/v1
MIMO_MODEL=mimo-v2.6-flash
MIMO_REASONING_EFFORT=none
MIMO_TIMEOUT_SECONDS=8

# --- OpenCode Go (fallback 2; DeepSeek only) ---
# Go is a coding-agent subscription; personal low-volume fallback only.
OPENCODE_GO_API_KEY=replace_me
OPENCODE_GO_BASE_URL=https://opencode.ai/inference/go/openai/v1
OPENCODE_GO_MODEL=deepseek-v4.1-flash
OPENCODE_GO_REASONING_EFFORT=none
OPENCODE_GO_USER_AGENT=gramlens/0.1
OPENCODE_GO_TIMEOUT_SECONDS=8

# --- Optional official DeepSeek (disabled by default) ---
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_REASONING_EFFORT=none

# --- Web grounding (off for MVP) ---
SEARCH_PROVIDER=none
SEARCH_BASE_URL=https://api.deepseek.com/v1/tools/search
FETCH_BASE_URL=https://api.deepseek.com/v1/tools/fetch
SEARCH_API_KEY=
MAX_WEB_LOOKUPS_PER_MEAL=2
MAX_FETCHES_PER_LOOKUP=1

# --- Cost caps ---
DAILY_COST_CAP_USD=0.50
MONTHLY_COST_CAP_USD=10.00
MAX_COST_PER_MEAL_USD=0.005

# --- Optional R2 backup ---
R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET=gramlens-backup
R2_ENDPOINT=

# --- Observability ---
SENTRY_DSN=

# --- Web (Next.js; later copy to apps/web/.env.local) ---
NEXT_PUBLIC_API_BASE_URL=/api
NEXT_PUBLIC_APP_NAME=GramLens
```

**Template vs personal `.env`:** the committed template keeps fallbacks off. The owner’s personal `.env` may enable `mimo,opencode_go`; do not copy that into a shared/deployed instance without the consent screen and both allow flags. `SEARCH_PROVIDER=none` is the default.

### Environment differences

- Local DB: `sqlite:///./data/app.db`. Fly: `sqlite:////data/app.db` (absolute volume path).
- Local web calls `/api` via the Next.js rewrite; production is same-origin, so `NEXT_PUBLIC_API_BASE_URL` stays `/api` (do not hardcode a host).
- `LABEL_MAX_EDGE=1280` only for scale/label crops; overview images stay 1024px.
- `MAX_PHOTOS_SCALE_MODE=8` is only for the scale-first flow; the normal cap is 4.

### Env split when the monorepo exists

| File | Contains | Never contains |
|---|---|---|
| Root `.env` | local scripts/spikes only | production secrets |
| `apps/api/.env` | DeepInfra/MiMo/Go keys, auth secrets, DB paths | `NEXT_PUBLIC_*` |
| `apps/web/.env.local` | `NEXT_PUBLIC_*` only | any provider key |
| Fly secrets | production keys | committed files |
| Vercel env | `NEXT_PUBLIC_*` (public) | provider keys |

---

## 3. Provider contracts

All three providers use the OpenAI-compatible Chat Completions shape. Do **not** build one adapter per provider; build one `OpenAICompatibleClient` and a provider registry.

### 3.1 Common request rules

```json
{
  "model": "<provider model>",
  "messages": [
    {"role": "system", "content": "<static cached prefix + JSON schema rules>"},
    {"role": "user", "content": [
      {"type": "text", "text": "<dynamic task + kitchenware + note>"},
      {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}},
      {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}}
    ]}
  ],
  "reasoning_effort": "none",
  "max_tokens": 1200,
  "temperature": 0.2,
  "response_format": {
    "type": "json_schema",
    "json_schema": {
      "name": "stage1_perception",
      "strict": true,
      "schema": { "...": "Pydantic-generated JSON Schema" }
    }
  }
}
```

The example uses a 1,200-token default; the hard cap is 1,600. Stage 1 JSON must fit well below that.

Rules:

- **Never send `detail`.** DeepInfra documents it as unsupported; MiMo and Go are not guaranteed to support it.
- Set `max_tokens` explicitly. DeepInfra defaults to 65,536 if omitted; that is a cost/latency footgun.
- Use `reasoning_effort: "none"` for Stage 1/2. Verified on all three.
- Images: 1024px long edge; JPEG/PNG/WebP; ≤20MB each; base64 data URL or public URL. Crop scale/label so text fills the frame.
- Static system prompt + schema + rules first; dynamic content after. Keep the prefix byte-stable.
- Validate the response with Pydantic; one repair attempt with the validation error; no loops.
- Do not send web page text to the perception call. Web grounding is off.

### 3.2 Provider adapter interface

One interface, three implementations. Do not fork stage logic per provider.

```python
class VLMProvider(Protocol):
    id: str
    model: str
    async def complete_json(
        self,
        *,
        system: str,
        user_text: str,
        images: list[bytes],
        schema: dict,
        max_tokens: int,
        reasoning_effort: str = "none",
        session_id: str | None = None,
    ) -> LLMResult: ...

@dataclass
class LLMResult:
    text: str
    parsed: dict | None
    provider: str
    model: str
    attempt: int
    latency_ms: int
    usage: dict          # prompt/completion/cached/image tokens
    cost_usd: float | None
    allowance_usd: float | None
    billing_source: str | None   # go | balance | free | byok
    raw: dict
    error: str | None
```

The registry reads env, validates model IDs, and builds the ordered chain `[deepinfra, mimo, opencode_go]`. Each adapter owns only transport/headers/model-ID quirks; prompts, schemas, validation, retries, and math stay in the stage layer.

### 3.3 DeepInfra (primary)

- Base: `https://api.deepinfra.com/v1/openai`
- Model: `deepseek-ai/DeepSeek-V4.1-Flash-1017`
- `service_tier`: `standard` for user requests; `flex` only for batch/evals (0.8×, may wait).
- Prompt caching: automatic; optional `prompt_cache_key` (e.g. `gramlens-stage1-v1`); read `usage.prompt_tokens_details.cached_tokens`.
- Pricing: promo **$0.098/M input, $0.294/M output, $0.003/M cached**; list **$0.20/$0.60/$0.006**. Plan at list.
- Privacy: zero retention by default for ordinary directly hosted inference; no training on API data; US-based data centers; confirm processing boundary; batch/cache/support exceptions. Still a third-party processor.

### 3.4 MiMo Token Plan (fallback 1)

- Base: `https://token-plan-sgp.xiaomimimo.com/v1`
- Model: `mimo-v2.6-flash` — **not** `mimo-2.6-flash` (HTTP 400).
- Vision + JSON Schema + `reasoning_effort="none"` verified; 1024×768 image = 768 image tokens.
- Prompt caching observed (`cached_tokens` on repeat).
- Token Plan is credit-based; terms/credit multipliers are intended for coding tools. Use as personal fallback/A-B only; do not build public traffic on it.

### 3.5 OpenCode Go (fallback 2 — DeepSeek only)

- Base: `https://opencode.ai/inference/go/openai/v1`
- Model: `deepseek-v4.1-flash` — **only this model**. Reject any other `OPENCODE_GO_MODEL`.
- Headers:
  - `Authorization: Bearer $OPENCODE_GO_API_KEY`
  - `x-opencode-session: <stable per conversation/analysis>` — reuse the same value across retries of one meal; do not generate a new value per photo. Required for good routing/cache behavior.
  - `User-Agent: gramlens/<version>` (do not use a generic SDK UA)
- Go is a coding-agent subscription. The docs say traffic is monitored for abuse and clients should send typical coding-agent traffic. Use only as a personal, low-volume fallback; never as a public app backend.
- Billing: `usage.opencode.billing_source="go"`, `usage.opencode.allowance`; Go base plan is $10/month; the model list shows a $100 DeepSeek usage allowance. Log it.
- Privacy: Go model list reports DeepSeek `training: false`, `zdr: true`; the Go page says the DeepSeek ZDR agreement is renewed monthly through 2026-12-31. Verify current terms before relying on it.
- Model list: `GET https://opencode.ai/inference/go/v1/models` (Bearer key) — use it once at startup to assert `deepseek-v4.1-flash` is present.

### 3.6 Optional official DeepSeek (disabled)

- Base: `https://api.deepseek.com`
- Model: `deepseek-flash`
- Uses Responses API + `text.format.json_schema`, not the OpenAI-compatible shape.
- Different privacy/retention terms; only enable with explicit user consent. Not part of the default chain.

---

## 4. Fallback algorithm

```text
deadline = now + VLM_TOTAL_TIMEOUT_SECONDS (30s)
call DeepInfra with DEEPINFRA_TIMEOUT_SECONDS (12s)
  retry once on 429/5xx/timeout/invalid JSON after one repair
if success: return
if retryable failure AND ALLOW_FALLBACKS=true:
  call MiMo (8s) if in chain
  if success: return
  call OpenCode Go (8s, deepseek-v4.1-flash only) if in chain AND ALLOW_OPENCODE_GO=true
  if success: return
return partial draft + error; keep photos and allow manual entry
```

Rules:

- Do **not** fall back on content refusal or user-correctable schema errors; ask for a retake or fix the input.
- `VLM_MAX_RETRIES=1` means **one retry of the primary**, not one retry per fallback. Each fallback gets one attempt; no cross-provider loops.
- `VLM_TEMPERATURE=0.2` is the app default; **eval runs use 0** and report variance. Do not compare models at different temperatures.
- The overall deadline is 30s. If it expires, cancel remaining attempts and return a partial draft. Never let one hung provider consume the whole budget.
- If `ALLOW_FALLBACKS=false` or the chain is empty/`none`, return the partial draft rather than crashing.
- Log `provider`, `model`, `attempt`, `latency_ms`, `usage`, `cost/allowance`, `error`.
- Alert if the fallback rate exceeds 5% over a day; it means the primary is unhealthy.

---

## 5. Config validation (startup)

Fail fast only for the selected/required path. Allow optional paths to be absent.

| Condition | Action |
|---|---|
| `VLM_PROVIDER=deepinfra` and `DEEPINFRA_API_KEY` blank | **Fail** |
| `VLM_FALLBACK_CHAIN` contains `mimo` and `MIMO_API_KEY` blank/`replace_me` | **Fail** (or remove `mimo` from chain explicitly) |
| `VLM_FALLBACK_CHAIN` contains `opencode_go` and `OPENCODE_GO_API_KEY` blank/`replace_me` | **Fail** (or remove it) |
| `VLM_FALLBACK_CHAIN` is non-empty and `ALLOW_FALLBACKS=false` | **Fail** |
| chain contains `opencode_go` and `ALLOW_OPENCODE_GO=false` | **Fail** |
| `DEEPINFRA_MODEL` != `deepseek-ai/DeepSeek-V4.1-Flash-1017` | **Fail** |
| `MIMO_MODEL` != `mimo-v2.6-flash` | **Fail** |
| `OPENCODE_GO_MODEL` != `deepseek-v4.1-flash` | **Fail** |
| `SEARCH_PROVIDER=deepseek` and both search/DeepSeek keys blank | **Fail** |
| `SEARCH_PROVIDER=none` | OK |
| `VLM_FALLBACK_CHAIN=none` or empty | OK |
| `VLM_MAX_OUTPUT_TOKENS` unset/0 | **Fail** (avoid 65,536 default); target 1,600 |
| `APP_ENV=production` and `APP_PASSWORD_HASH` blank | **Fail** |
| `APP_ENV=production` and `SESSION_SECRET` is a placeholder | **Fail** |
| A key for a **selected/required** provider equals `replace_me`/`CHANGE_ME` | **Fail** (unused fallback placeholders are allowed) |
| `DAILY_COST_CAP_USD` / `MONTHLY_COST_CAP_USD` / `MAX_COST_PER_MEAL_USD` missing/non-numeric | **Fail** |
| `VLM_TOTAL_TIMEOUT_SECONDS` > 30 or missing | **Warn/Fail** (latency budget) |

Also assert:

- `VLM_REASONING_EFFORT` is `none` (or explicitly documented override).
- `IMAGE_MAX_EDGE` ≤ 1280 and `MAX_UPLOAD_MB` ≤ 20.
- No `NEXT_PUBLIC_*` value contains a key.

---

## 6. Privacy / retention summary

| Provider | Training | Retention | Region | Caveat |
|---|---|---|---|---|
| DeepInfra | No training on API data | ZDR by default for ordinary directly hosted inference | US | Batch/cache/support exceptions; still a processor |
| MiMo Token Plan | Verify current Token Plan terms | Credit-based; verify | Singapore endpoint; verify processing region/terms | Coding-tool terms; not a public backend |
| OpenCode Go (DeepSeek) | Go listing: `training: false` | Go listing: `zdr: true`; DeepSeek ZDR agreement renewed monthly through 2026-12-31 | Go workspace privacy settings; DeepSeek requires the Global region option | Coding-agent traffic; not a public backend |
| DeepSeek official | Different terms; policy lists training purpose | No documented ZDR | China | Disabled by default |

Consent copy must name the provider actually used, and must not claim “zero retention” without the exceptions. If a fallback is used, the request may go to a different provider; disclose that in the privacy policy. Re-verify provider terms and ZDR dates quarterly; the Go DeepSeek ZDR agreement is dated through 2026-12-31.

---

## 7. Security checklist

- [ ] Rotate all three exposed keys.
- [ ] `.env` is mode `600`, gitignored; `.env.example` has placeholders only.
- [ ] Add `gitleaks`/`trufflehog` to CI + pre-commit; run before the initial commit.
- [ ] `.dockerignore` excludes `.env`, `.git`, `data/private`, `data/photos`, `evals/gold`.
- [ ] Production keys only in Fly/Vercel secrets, never in the repo.
- [ ] Redact `Authorization`, `x-api-key`, and key-like strings from logs/Sentry.
- [ ] Validate upload magic bytes, max 4 photos (8 in scale-first mode), max 10MB, max dimensions; re-encode server-side.
- [ ] Strip EXIF GPS; keep orientation/focal length only if useful.
- [ ] Prompt-injection defense: notes/OCR/web are untrusted; no tools in extraction calls; schema validation.
- [ ] Auth: Argon2 + HTTP-only Secure SameSite=Lax cookie; optional TOTP; login rate limit; CSRF token.
- [ ] CORS restricted to the app origin; CSP/HSTS; no third-party scripts.
- [ ] Daily cost cap; per-meal cap; fallback-rate alert.
- [ ] Backup: Litestream for `app.db` + weekly restore drill; export/delete tested across DB, photo volume, and backup expiry.
- [ ] Dependency scans (`pip-audit`, `npm audit`), lockfiles, Dependabot.
- [ ] Structured logs: `request_id, meal_id, stage, provider, model, attempt, latency_ms, prompt_tokens, cached_tokens, output_tokens, cost_usd, allowance_usd, error_code`; **no prompts, OCR, notes, photos, or keys**; 30-day retention; owner-only access.
- [ ] Sentry: `send_default_pii=False`, request bodies disabled, `before_send` scrubs notes/OCR/keys.
- [ ] Alerts: fallback rate >5%, job failure rate, backup failure, cost cap hit.

---

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| HTTP 400 “Unsupported model” | Wrong MiMo ID | Use `mimo-v2.6-flash`, not `mimo-2.6-flash` |
| HTTP 401 | Bad/rotated key | Rotate and update `.env`/Fly secret |
| HTTP 403 from OpenCode Go | No Go subscription / entitlement | Check the Go console; do not use Go for public traffic |
| HTTP 429 | Rate limit / Go allowance | Backoff; check fallback chain; log provider |
| Images ignored | Wrong content shape | Use OpenAI `image_url` parts; base64 or public URL |
| `detail` error | Sent unsupported parameter | Remove `detail` |
| JSON truncated | `max_tokens` too low | Raise to 1,200–1,600; validate `finish_reason` |
| Huge bill | `max_tokens` unset | Set it explicitly; cap images; monitor usage |
| Fallback loops | Chain implementation bug | One attempt per provider; no cycles |

---

## 9. Local commands (once code exists)

```bash
cp .env.example .env
# paste keys into .env; never commit it
python -m app.config_check
pytest
uvicorn app.main:app --reload
```

Provider health checks (do not print keys):

```bash
# DeepInfra model exists
curl -s https://api.deepinfra.com/v1/openai/models \
  -H "Authorization: Bearer $DEEPINFRA_API_KEY" | jq -r '.data[].id' | grep DeepSeek-V4.1-Flash-1017

# MiMo model exists
curl -s https://token-plan-sgp.xiaomimimo.com/v1/models \
  -H "Authorization: Bearer $MIMO_API_KEY" | jq -r '.data[].id' | grep mimo-v2.6-flash

# OpenCode Go model exists (and only DeepSeek is allowed by our adapter)
curl -s https://opencode.ai/inference/go/v1/models \
  -H "Authorization: Bearer $OPENCODE_GO_API_KEY" | jq -r '.data[].id' | grep deepseek-v4.1-flash
```

---

## 10. Do not do this

- Do not commit `.env` or any real key.
- Do not add `detail` to image parts.
- Do not use `mimo-2.6-flash`; it does not exist.
- Do not route OpenCode Go to any model other than `deepseek-v4.1-flash`.
- Do not make MiMo Token Plan or OpenCode Go the primary/public backend.
- Do not enable official DeepSeek fallback/search without a privacy disclosure.
- Do not leave `max_tokens` unset.
- Do not send 4 full-resolution originals to the VLM; crop and compress.
- Do not log prompts containing personal notes or raw OCR by default.
- Do not treat provider ZDR claims as a substitute for consent/DPA.
