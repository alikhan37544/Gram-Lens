# API Contract (MVP)

Base path: `/api`. Same-origin through the web app; authenticated with an HTTP-only session cookie. All state-changing requests require a CSRF token.

This document is the contract. If code diverges, fix the code.

---

## 1. Auth

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/auth/csrf` | Set the CSRF cookie and return a token |
| `POST` | `/api/auth/login` | `{password}` → session cookie |
| `POST` | `/api/auth/logout` | Clear session |
| `GET` | `/api/auth/me` | Current user/session metadata |

- Argon2id password hash; session cookie `HttpOnly`, `Secure`, `SameSite=Lax`.
- Session idle timeout 7 days; absolute timeout 30 days; rotate on login.
- Logout adds the session `jti` to `revoked_sessions`, so replaying the old cookie returns 401. Legacy cookies without `jti` expire normally.
- Login rate limit 5/min/IP; lockout after repeated failures.
- Reject `APP_PASSWORD`/`SESSION_SECRET` placeholders in every environment.
- TOTP is Phase 3; the MVP has no TOTP routes or fields.

---

## 2. Meals and jobs

### `POST /api/meals/analyze`

`multipart/form-data`:

- `photos[]`: 1–8 images (JPEG/PNG/WebP; ≤10MB each; server re-encodes).
- `metadata`: JSON string with:

```json
{
  "note": "Maa's dal, 1 katori; 2 rotis",
  "eaten_at": "2026-12-06T13:20:00+05:30",
  "photos": [
    {"photo_id": "p1", "role": "top_down"},
    {"photo_id": "p2", "role": "angle_45"},
    {"photo_id": "p3", "role": "scale"},
    {"photo_id": "p4", "role": "label"}
  ],
  "scale_mode": "auto|cumulative|direct|manual|none",
  "oil_level": "light|standard|rich",
  "manual_weights": [{"temp_id_or_hint": "dal", "grams": 180}],
  "kitchenware_ids": ["plate_white_26", "katori_steel_150"],
  "idempotency_key": "uuid"
}
```

Response `202`:

```json
{"job_id":"job_...","meal_id":"meal_...","status":"queued"}
```

- `idempotency_key` is unique per user. A repeat returns the same job/meal (HTTP 200) rather than creating a second meal.
- If the key is reused with a different payload, return `409 idempotency_conflict`.
- Save photos before enqueueing; include a thumbnail path.
- `oil_level` is optional; when omitted, the profile default is used. It is a capture-time starting value; review corrections still use `PATCH`.
- Max 8 photos only for scale mode; otherwise max 4.

### `POST /api/meals/demo`

Non-production convenience: creates a reviewable meal from the canonical fixture without a provider call. Disabled when `APP_ENV=production` or `ALLOW_DEMO=false`. Returns `201` with the meal.

### `GET /api/meals?limit=50&offset=0`

Recent meals for the authenticated user, newest first. Summaries include id/status/time/title/totals, `item_count`, `totals_range`, and thumbnail. `has_more` is true when another page exists; pass `offset` to load older meals.

### `POST /api/meals/{meal_id}/repeat`

Copies a meal’s items into a new meal, stamped now (or an optional ISO-8601 `eaten_at`). A saved source produces a saved copy (one-tap re-log); a draft source produces a review draft. Photos stay with the original meal; no provider call or eval record is created. Returns `201` with the new meal. Rejects processing/failed/empty meals with `400`.

### `POST /api/meals/{meal_id}/reanalyze`

Re-runs the pipeline for an existing meal using its stored photos. Returns `202` with a new job; same ownership and cost-cap rules. Used for a failed/partial draft.

### `GET /api/jobs/{job_id}`

```json
{
  "job_id":"job_...",
  "meal_id":"meal_...",
  "status":"processing|done|failed",
  "stage":"uploaded|perceiving|grounding|calculating|done",
  "progress":0.6,
  "provider":"deepinfra|mimo|opencode_go|null",
  "attempt":1,
  "message":"Matching 3 items…",
  "error":null
}
```

- Poll every 1s; stop on `done`/`failed`.
- Job fields in DB: `idempotency_key`, `attempts`, `heartbeat_at`, `provider`, `cost_usd`, `allowance_usd`, `error`.
- One Uvicorn worker or an external queue; Fly `min_machines_running=1`, `auto_stop_machines=false`.
- Stale threshold: 60s without heartbeat → `failed` with a retryable error; do not mark a running job failed at 5 minutes.
- Overall deadline 30s; per-provider timeouts 12s/8s/8s.

### `GET /api/meals/{meal_id}`

Returns the saved/draft meal, item cards, totals, ranges, confidence, and provider used. Raw VLM JSON and grounding traces are stored server-side for eval and are not exposed by this endpoint.

### `PATCH /api/meals/{meal_id}`

Body: final `items[]`, `oil_level`, `note`, `kitchenware_overrides`, `eaten_at`. Stores `user_corrected_items_json`, computes the diff, updates personal cache, and returns the saved meal. Returns `409 conflict` while the meal is still processing, so edits cannot be overwritten by the pipeline.

### `GET /api/meals/today?tz=Asia/Kolkata`

Returns meals for the user’s local day plus totals/ranges. Draft, processing, and failed meals are listed so they can be finished, but only `saved` meals contribute to `totals`/`totals_range`; an unsaved draft cannot move the day’s budget.

### `DELETE /api/meals/{meal_id}`

Hard delete. Removes `meal_photos`, `meal_items`, `llm_calls`, `grounding_traces`, `corrections`, `jobs`, the meal row, the photo files, and the raw eval response. No automated backup exists in Phase 1; export first if the data matters. Personal-cache entries are not deleted unless the user removes them separately.

---

## 3. Foods, kitchenware, profile

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/foods/search?q=` | Local DB + personal foods; top 10 with source/confidence |
| `POST` | `/api/foods/personal` | Save a minimal personal food (name, per-100g, portion presets). **Not a recipe builder.** |
| `GET` | `/api/profile/kitchenware` | Read kitchenware profile |
| `PUT` | `/api/profile/kitchenware` | Replace/version kitchenware profile |
| `GET` | `/api/profile` | Goals, units, oil default, privacy |
| `PATCH` | `/api/profile` | Update profile |

Recipe builder is post-MVP. A personal food may store a free-text recipe note, but no ingredient-level builder in the MVP.

---

## 4. Export, deletion, health

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/export` | JSON manifest + CSV totals; optional ZIP with photos |
| `DELETE` | `/api/me` | Delete account/data; requires password + confirmation |
| `GET` | `/api/health` | Public: `{"status":"ok"}` only |
| `GET` | `/api/admin/health` | Auth admin: DB, nutrition DB, disk, provider config (redacted) |

Export must include: profile, kitchenware, meals, items, corrections, personal foods, and (optionally) photos. Deletion must cover app DB, photos, personal cache, and backup expiry policy.

---

## 5. Error model

```json
{"error":{"code":"provider_timeout","message":"Primary timed out.","retryable":true,"provider":"deepinfra","request_id":"..."}}
```

| HTTP | Code | Retryable | Meaning |
|---:|---|---|---|
| 400 | `bad_request` | no | Malformed input |
| 401 | `unauthorized` | no | Missing/expired session |
| 403 | `forbidden` | no | CSRF/admin |
| 404 | `not_found` | no | Meal/job/food |
| 409 | `idempotency_conflict` | no | Same key, different payload |
| 413 | `payload_too_large` | no | Photo/body limit |
| 422 | `schema_invalid` | no | Model output failed validation after repair |
| 429 | `rate_limited` | yes | Backoff + retry |
| 500 | `internal_error` | maybe | Log request_id |
| 502 | `provider_error` | yes | Provider 5xx/bad response |
| 504 | `provider_timeout` | yes | Per-provider/overall deadline |

Never expose raw provider errors, keys, prompts, or stack traces to the client.

---

## 6. Rate limits and cost caps

- Analyze: 10/hour/user; login 5/min/IP.
- `DAILY_COST_CAP_USD=0.50`; `MONTHLY_COST_CAP_USD=10.00`; `MAX_COST_PER_MEAL_USD=0.005`.
- If the monthly cap is hit, switch to local-only (no web; no fallback) and tell the user; do not silently fail.
- Log `cost_usd`, `allowance_usd`, `provider`, `model`, `attempt` on every call.

---

## 7. Privacy surfaces

- `/api/health` is minimal; detailed health is admin-only.
- Do not log raw prompts or photos by default.
