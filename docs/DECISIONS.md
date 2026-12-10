# Decisions (ADRs)

**Status:** living document. Any change to these requires an explicit owner decision + a note in `docs/HANDOFF.md`.

---

## ADR-001 — PWA first, native later

**Context:** The daily device is Android Chrome; the app needs camera, upload, review, and quick iteration. App-store distribution is not required for a personal MVP.

**Decision:** Build a Next.js PWA for the web and a native **Android** client with **NitroUI by Margelo**. Use `getUserMedia` with a file-input fallback on the PWA; use the native photo picker on Android. iOS is post-MVP.

**Consequences:** Fast web deploy; native Android access to the camera/photo picker; two clients to keep on the same API contract. NitroUI’s 0.x limits (no Android cookie jar, no camera module) are handled with app-local native modules and documented in `docs/NITROUI.md`.

---

## ADR-002 — FastAPI + SQLite

**Context:** The backend needs Python for nutrition math, OCR/CV, data pipelines, and LLM calls. The dataset is read-heavy and single-user.

**Decision:** FastAPI for the API; SQLite (WAL) for the app DB and read-only nutrition DB; a Python/SQLite build pipeline for offline data and QA. No DuckDB/Postgres/Redis in Phase 1.

**Consequences:** Simple deploy and backup (Litestream); excellent local performance. Revisit if multi-user/concurrent writes become real.

---

## ADR-003 — DeepInfra is the primary VLM

**Context:** DeepInfra hosts the same DeepSeek V4.1 Flash weights at promo $0.098/$0.294 per 1M, with OpenAI-compatible Chat Completions, vision, JSON Schema, `reasoning_effort`, prompt caching, and ZDR by default for directly hosted inference.

**Decision:** Use `deepseek-ai/DeepSeek-V4.1-Flash-1017` via `https://api.deepinfra.com/v1/openai` as the primary. No official DeepSeek key is required.

**Consequences:** Low cost; different privacy/retention terms from official DeepSeek (verify before relying); no `detail` parameter; plan at list price because promo may expire; monitor usage.

---

## ADR-004 — MiMo Token Plan is fallback 1

**Context:** The owner has a Xiaomi MiMo Token Plan SG key and wants MiMo as an alternate.

**Decision:** Use `mimo-v2.6-flash` at `https://token-plan-sgp.xiaomimimo.com/v1` as fallback 1 and for controlled A/B. The model ID is `mimo-v2.6-flash`; `mimo-2.6-flash` is invalid.

**Consequences:** Candidate fallback/A-B; benchmark before relying on it. Token Plan is credit-based and intended for coding tools, so it is personal fallback/A-B only, not a public backend. Vision + JSON Schema + `reasoning_effort="none"` verified.

---

## ADR-005 — OpenCode Go is fallback 2, DeepSeek only

**Context:** The owner has an OpenCode Go key and wants a third fallback, restricted to DeepSeek.

**Decision:** Use `deepseek-v4.1-flash` at `https://opencode.ai/inference/go/openai/v1` as fallback 2 only. Reject every other Go model. Send `x-opencode-session` and a `gramlens/<version>` UA.

**Consequences:** Extra resilience; Go is a coding-agent subscription with abuse monitoring and allowance limits, so it is personal low-volume fallback only, never a public backend. Its DeepSeek listing reports ZDR/no-training; verify terms.

---

## ADR-006 — Web search is off for the MVP

**Context:** The product is home-cooked Indian meals; local recipes/USDA/INDB + label OCR cover the MVP. None of the three VLM providers is a search provider.

**Decision:** `SEARCH_PROVIDER=none`. Do not add a hidden search call. Add a separate search provider later only for branded/restaurant items, with a cap and privacy disclosure.

**Consequences:** Simpler, cheaper, more deterministic. Branded items without labels fall back to local estimates and user correction.

---

## ADR-007 — Indian data is private/personal-use only

**Context:** INDB/IFCT are licensing-sensitive; the INDB README says IFCT must be requested from NIN. Recipe books are copyrighted.

**Decision:** Keep INDB/IFCT in `data/private/` (gitignored). The public repo ships code, schemas, USDA-derived data, and curated public Indian staples. Do not commit/redistribute private data.

**Consequences:** Personal accuracy is high; public sharing requires replacing private data or obtaining a license.

---

## ADR-008 — Two photos as evidence roles, not “more angles”

**Context:** 2026 evidence shows generic multi-angle VLM prompting does not improve calorie accuracy, while human portion estimation benefits from combined angles.

**Decision:** Default to one top-down photo. Add 45° only on occlusion/ambiguity or in accuracy mode; use top-down for area/count and 45° for height/layers. Add optional scale/label close-ups. Treat multi-view geometry as a separate accuracy track, not an MVP promise.

**Consequences:** Minimal user effort; honest accuracy claims; geometry track can be evaluated later without blocking the MVP.

---

## ADR-009 — Scale is optional, manual entry is first-class

**Context:** The owner’s scale is small and often covered by a plate. Scale improves accuracy but cannot be a hard dependency.

**Decision:** Support scale OCR (seven-segment + VLM consensus), manual weight entry, kitchenware tare subtraction, and sanity checks. Never block a meal because the scale is missing/unreadable. Warn when scale and visual/label estimates conflict.

**Consequences:** Lower friction; less precise when unweighed; partial drafts always save.

---

## ADR-010 — Deterministic math, no VLM calorie math

**Context:** VLM calorie estimates plateau at 25–40% error; hidden fat dominates; debugging is impossible if the model does the math.

**Decision:** Stage 1 outputs perception/OCR only. Stage 2 grounds per-100g records. Stage 3 does all math in pure Python, with explicit oil delta, energy validation, and ranges.

**Consequences:** Auditable, testable, cheaper; VLM is used where it is strong (perception/OCR).

---

## ADR-011 — Single-user MVP, but `user_id` from day one

**Context:** Launch is personal; multi-user is not in MVP.

**Decision:** Build single-user password auth for the MVP; TOTP is Phase 3. Put `user_id` on every row and scope queries from day one.

**Consequences:** No migration pain later; minimal auth complexity now.

---

## ADR-012 — No extras in MVP

**Context:** The owner explicitly chose a minimal MVP.

**Decision:** No barcode, offline sync, health-platform sync, Hindi/regional UI, restaurant menu DB, payments, multi-user, native iOS app, or geometry volume in the MVP. The Android NitroUI client is in scope; each other extra is post-MVP and evidence-gated.

**Consequences:** Smaller surface, faster trustworthy core. Add extras only after real usage justifies them.

---

## ADR-013 — Fallback chain semantics

**Context:** We have three providers with different terms, keys, and failure modes.

**Decision:** template `VLM_FALLBACK_CHAIN=none`; personal opt-in `mimo,opencode_go` with `ALLOW_FALLBACKS=true` / `ALLOW_OPENCODE_GO=true`. Retry DeepInfra once on retryable failures; then one attempt each enabled fallback in order. Do not fall back on content refusal or user-correctable schema errors. Log provider/model/attempt/cost/allowance.

**Consequences:** Predictable behavior; no cross-provider loops; partial drafts on total failure.

---

## ADR-014 — Eval store is part of the product

**Context:** Personal corrections are the only scalable ground truth; model/prompt changes need regression testing.

**Decision:** Every meal stores raw photos, raw VLM JSON, grounding trace, initial prediction, final correction, versions, tokens/cost/latency. Gold-set metrics gate releases.

**Consequences:** Privacy/retention controls are mandatory; debugging and model improvement become possible.

---

## ADR-015 — NitroUI is the Android client; Next.js is the web PWA

**Context:** NitroUI by Margelo (launched 2026-12-01) renders React into native iOS/Android views and has no web target. The owner explicitly chose it as the Android client and a hard dependency; the PWA remains the browser client.

**Decision:** Build the web client with Next.js and the Android client with NitroUI. Keep both on the same API contract. Treat NitroUI as 0.x: pin the SDK, document gaps, and use app-local Nitro modules for missing camera/photo-picker and secure input features. Do not substitute React Native/Expo/Capacitor/WebView.

**Consequences:** Two UI codebases and some duplicated API types; native Android camera/photo access; known 0.x gaps (no Android cookie jar, no official camera module, limited TextInput, no shared image cache) documented in `docs/NITROUI.md`. Upstream performance contributions are evidence-gated, not drive-by refactors.

---

## ADR-016 — Lightweight runtime DB access, Alembic for migrations

**Context:** The app is single-user SQLite; the schema is explicit SQL with FTS5, JSON columns, and partial indexes. An ORM adds indirection without solving a real problem.

**Decision:** Use `sqlite3` with parameterized SQL for runtime queries, and Alembic only for versioned schema migrations. The canonical DDL lives in `apps/api/app/db/ddl.py` and is executed by the initial migration and by idempotent dev/test startup.

**Consequences:** Transparent SQL, easy JSON/upsert handling, no ORM session lifecycle. Schema changes require a migration file; startup must not silently drift in production.

---

## ADR-017 — Golden dataset strategy: public method benchmark + private weighed Indian set

**Context:** No public dataset combines Indian home-cooked mixed meals, weighed portions, and independent calorie truth. Nutrition5k is the strongest end-to-end benchmark but is US cafeteria food. The Indian Thali WED has ±1g weights but circular calorie labels and an unresolved license.

**Decision:** Use Nutrition5k (CC BY 4.0) only for pipeline accuracy/regression, WED only for Indian **weight** sanity after written permission, and a private 30–50 meal weighed Indian gold set for any Indian calorie claim. Compute ground truth twice (USDA FDC and IFCT 2017) and evaluate against the table not used at inference. Treat owner photos as a private visual set, never as weighed gold.

**Consequences:** No public Indian calorie-accuracy claim is possible today. The app shows ranges and confidence, and the eval report must name the ground-truth table and sample size. Public repo ships only USDA-derived/curated data; INDB/IFCT/WED stay private.

---

## ADR-014 — Oil is included once, and only Rich adds extra

**Context:** The default "standard" oil level was adding 5 g fat/100 g to plain foods and double-counting recipe oil. A 200 ml glass of milk computed at 214 kcal instead of 124, and a saved dal gained oil again after a repeat + PATCH.

**Decision:** `oil_basis="none"` adds nothing. For `oil_basis="included"`, Standard and Light keep the record's baseline and Rich adds only the extra above that baseline. `unknown` adds the target only when the dish has a gravy signal and is not a drink/raw-food token. The oil baseline and gravy category are persisted in `per_100g_json` so they survive repeat and correction.

**Consequences:** The toggle means "make it richer", not "add generic oil". A user who adds ghee to plain rice should log ghee as an item. Lower phantom calories; fewer double counts; the UI copy must say Rich adds extra.

---

## ADR-015 — Repeating a saved meal is a first-class, no-provider action

**Context:** Most home-cooked meals repeat, and a corrected previous portion is better evidence than a fresh VLM guess.

**Decision:** `POST /api/meals/{id}/repeat` copies items, grams, oil baseline, and per-100g data into a new meal stamped now. A saved source produces a saved copy; a draft source produces a review draft. No photos, provider call, or eval prediction is created. Today suggests the last matching meal slot once, dismissible per session.

**Consequences:** One-tap logging without cost; no new model error; the copy can still be edited. The original remains the evidence record.

---

## ADR-018 — Cover common foods locally; never count a draft in Today

**Context:** On 2026-12-06 a five-plate Nutrition5k smoke test exposed a coverage
failure, not a perception failure. The VLM named apple, cauliflower, corn,
chicken, eggs, broccoli, potatoes and fruit correctly, but the 30-row Indian seed
database resolved only 2 of 22 detected items (9%); four plates totaled 0 kcal.
The same run showed `energy_mismatch` on every high-fiber vegetable, and Today
counted unsaved review drafts in the day’s total.

**Decision:** Ship a curated 56-food USDA FoodData Central SR Legacy core
(`data/public/usda_core.json`, CC0) for common fruit, vegetables, proteins,
grains, dairy, nuts and fats. Normalize parenthetical descriptors, simple
plurals, and cut words (“sliced”, “diced”, “grated”) in matching; add explicit
aliases for common VLM phrasing. Allow an 8 kcal absolute energy-identity gap so
low-energy vegetables are not flagged as bad data. Only `saved` meals contribute
to Today’s totals; drafts remain visible but do not move the budget.

**Consequences:** Grounding replay coverage rose from 9% to 95% (21/22 items).
End-to-end on the same five plates, all items resolved; median calorie APE was
31.5%, and 4/5 predicted ranges contained the Nutrition5k label. This is a
USDA-lineage smoke test, not independent accuracy and not an Indian claim:
portions remain the dominant error, and one plate with chicken hidden under a
salad could not be seen. A follow-up three-photo owner smoke then exposed missing cooking oil, omelette,
white toast, and baingan sabzi; those rows were added. The omelette + toast plate
went from 0 kcal to 355.6 kcal (range 230.6–532.1). This is still not weighed
accuracy. The next gate is still a weighed Indian gold set.

**Follow-up (2026-12-06, Nutrition5k coverage):** the first 100 depth-test
dishes left 30.7% of label calories unmatched; the full 507-dish test left
29.4%. That would have measured missing rows, not perception or portion error.
Added 42 generic USDA rows chosen from the **train** split (pizza, sausage,
fish, berries, grains, condiments), taking the core to 98 foods. Test-set
coverage is now 2.8% unmatched calories, median dish coverage 100%, and 94% of
dishes have >=80% of calories grounded. These rows are method-validation data,
not Indian recipe priors.

---

## ADR-019 — Broad USDA coverage plus a visible closest-match default

**Context:** A user photo of bread and eggs exposed a product failure: the VLM
identified ordinary foods, but the small database did not contain the exact
phrase, so the item became unresolved and counted as 0 kcal until the user
manually searched. The small core was also fragile for common Indian dishes and
US prepared foods.

**Decision:** Ship a deterministic USDA SR Legacy + FNDDS snapshot
(`data/public/usda_broad.json.gz`, 12,849 rows, CC0) alongside the curated core
and Indian dishes, plus generated search aliases. Match with exact names and
aliases first, then typo-tolerant token scoring and a small food ontology. When
no record clears the acceptance threshold, choose the closest local record down
to 0.30 and flag it `confirm_match` (and `approximate_match` below 0.65); use a
category fallback for recognizable foods with no lexical hit. Only <0.30 with no
fallback remains `unresolved` at 0 kcal. Branded items never receive an invented
generic brand.

**Consequences:** The default review draft now contains a plausible local food
instead of an empty row, which is what the user asked for, but low-confidence
rows are explicitly marked and must remain one tap from a swap. Offline
Nutrition5k coverage rose to 99.6% of label calories (0.4% unresolved), which is
a groundability metric, not correctness. The broad snapshot is 1.1 MB gzipped,
the built DB is ~30 MB, and match quality still depends on the quality of the
USDA description and the VLM's item name.

---

## ADR-020 — Honest portion evidence and composite-name ranking

**Context:** The first live 100-dish Nutrition5k canary exposed two grounding
failures that were not provider failures. (1) Stage 1 reported 14 cantaloupe
cubes in a cup; Stage 2 multiplied the piece count by a default 250 ml glass and
returned 2,835 g for a 59 g dish. (2) The VLM's guessed preparation ("sauteed"
for raw fruit, "grilled" for diced chicken) received a large mismatch penalty,
so "Chicken, meatless" and "Watermelon juice" outranked real chicken breast and
raw watermelon. A third issue was aliasing: a generated alias fragment
("dark-green leafy") let "Beef, rice, and vegetables..." outrank "Greens, cooked"
for the query "cooked leafy greens". The final canary also hit three 12-second
provider timeouts.

**Decision:** Treat preparation as review context, not a lexical gate; apply
only a 0.005 tie-break when both sides are known. Penalize identity-changing
substitutes (`meatless`, `imitation`, `mock`) and processed forms (juice, dried,
concentrate, dry mix). Penalize long structured composite names that merely
contain the query words. Add singular/plural retrieval variants. Use kitchenware
only when the user selected it or Stage 1 explicitly anchored to it; never fall
back to the first preset. Never multiply a piece count by a vessel volume; apply
a count only for katori/bowl or spoon units and only when it is closer to the
visual mass. If the vessel estimate is more than 3× outside the visual range,
keep the visual mass and flag `portion_conflict`. Raise the primary provider
timeout to 20 s and the overall deadline to 45 s.

**Consequences:** The interrupted first canary had 29/100 usable dishes (71
local-API connection failures caused by the harness, not the provider), 318%
MAPE, 46.9% MdAPE and 178 kcal MAE. The final canary was 99/100 clean, 52.7%
MAPE, 37.6% MdAPE and 96.0 kcal MAE; the one failure was a schema validation
after repair, and one genuinely unrecognizable side item stayed unresolved at
0 kcal. The full 507-dish split then ran 506/507 clean (one dataset exclusion,
zero provider failures) at 32.8% MdAPE and 102.9 kcal MAE. This is error against
Nutrition5k's USDA-lineage labels, not Indian home-cooked accuracy, and the
negative bias shows that visual portions still under-estimate large plates.
