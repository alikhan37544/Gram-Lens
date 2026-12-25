# GramLens — live provider benchmark

**Updated:** 2026-12-10
**Status:** 100-dish canary and full 507-dish depth-test run complete; the weighed Indian gold set (Part B) is **not run**.
**Claim format:** “Error against Nutrition5k labels,” not calorie truth, not
Indian home-cooked accuracy.

# Part A — live Nutrition5k method benchmark (2026-12-10)

## 1. Dataset and protocol

- **Dataset:** Nutrition5k, official `depth_test` split, one overhead RGB image
  per dish. Labels are USDA-lineage values derived from measured ingredient
  mass, not chemically measured calories.
- **Why it is useful:** it exercises the whole loop (upload → Stage 1 → local
  grounding → Stage 3 → review draft) at scale and provides a reproducible
  regression signal.
- **Why it is not an Indian claim:** the food is a US cafeteria, the labels are
  not independent of USDA composition data, and there is no weighed Indian
  home-cooked gold set yet.
- **Harness:** `scripts/eval_n5k.py` against a throwaway local API on
  `127.0.0.1:8010`, with its own SQLite database and photo directory. Production
  was not used.
- **Provider:** DeepInfra primary
  (`deepseek-ai/DeepSeek-V4.1-Flash-1017`), fallbacks disabled, prompt
  `s1.v1`, schema `1.0`, one top-down photo, 20 s provider timeout / 45 s
  overall deadline.
- **Database:** `usda_broad@fdc-sr+fndds-2026-12-10` + curated Indian/US core,
  **12,987 foods**, 24 recipes.
- **Metadata SHA-256:** `881df31f27c2343d0ce219964527e0796f6ddadd60701ce6840fa801e8c2a960`.
- **IDs SHA-256:** `6e43a5334a72bd06fa9c0d4b3bc86e2f57e5342b0b260d3fa003a76f7e39eca2`.

## 2. 100-dish canary

The final canary was **99/100 clean**. One dish failed Stage 1 schema
validation after the single repair attempt; that is a provider-output failure,
not a timeout. One genuinely unrecognizable side item stayed unresolved at
0 kcal. There were no retries (`attempts>1 = 0`).

| Metric | Value |
|---|---:|
| Calorie MAPE | **52.7%** (95% CI 40.0–67.6) |
| Calorie MdAPE | **37.6%** |
| Calorie MAE | **96.0 kcal** (95% CI 77.1–117.7) |
| Bias | −46.6 kcal |
| Within ±10% / ±20% / ±25% | 12.1% / 28.3% / 37.4% |
| Range coverage | 58.6% (median range half-width ±53%) |
| Mass MAPE | 43.9% |
| Macro MAE | fat 7.5 g, carb 9.0 g, protein 9.0 g |
| Unresolved items | 1/271 (0.4%) |
| Cost | $0.0505 total, $0.00051/meal |
| Wall p50 / p95 | 9.1 s / 13.5 s |

A warm-up canary on the hardened matcher was 100/100 clean with 47.2% MAPE,
33.8% MdAPE and 92.8 kcal MAE. The difference between repeats is normal VLM
run-to-run variation; it is not a code regression.

### Error by plate size (100-dish canary)

| Label calories | Dishes | MAPE | MdAPE | MAE | Bias | Range coverage |
|---|---:|---:|---:|---:|---:|---:|
| <200 | 45 | 73.7% | 49.4% | 44.3 kcal | +14.0 kcal | 53.3% |
| 200–400 | 34 | 35.0% | 26.6% | 101.1 kcal | −39.0 kcal | 76.5% |
| >400 | 20 | 35.3% | 41.2% | 203.5 kcal | −195.7 kcal | 40.0% |

The pattern is clear: small plates have large percentage errors but small
absolute errors; large plates are systematically under-estimated. That is a
portion-estimation problem, not a calorie-table problem.

## 3. Full 507-dish run

The full official `depth_test` split completed on the same setup: **506/507
clean**, **1 excluded** (`dish_1556575327`, ingredient-mass mismatch in the
dataset), **0 failed**. There were no provider retries.

| Metric | Value |
|---|---:|
| Calorie MAPE | **56.5%** (95% CI 47.8–65.9) |
| Calorie MdAPE | **32.8%** |
| Calorie MAE | **102.9 kcal** (95% CI 92.5–114.5) |
| Bias | −40.5 kcal |
| Within ±10% / ±20% / ±25% | 14.3% / 32.7% / 38.8% |
| Range coverage | 63.8% |
| Mass MAPE | 40.1% |
| Macro MAE | fat 8.1 g, carb 9.0 g, protein 8.6 g |
| Unresolved items | 5/1,406 (0.4%) |
| Attempts > 1 | 0 |
| Cost | $0.2716 total, $0.00054/meal |
| Wall p50 / p95 | 9.1 s / 14.0 s |
| Total wall time | 82 minutes |

### Error by plate size (full 507)

| Label calories | Dishes | MAPE | MdAPE | MAE | Bias | Range coverage |
|---|---:|---:|---:|---:|---:|---:|
| <200 | 235 | 79.4% | 37.6% | 43.2 kcal | +7.5 kcal | 61.7% |
| 200–400 | 160 | 35.3% | 28.1% | 102.1 kcal | −7.4 kcal | 75.0% |
| >400 | 111 | 38.8% | 34.9% | 230.8 kcal | −189.7 kcal | 52.3% |

The 200–400 kcal band is the strongest (75% range coverage, 28% MdAPE).
The >400 kcal band still under-estimates by ~190 kcal on average; the
<200 kcal band has a small positive bias but MAPE is dominated by tiny
denominators. This is a portion-estimation pattern, not a table lookup error.

### Match quality (full 507)

- **Sources:** 1,197 USDA rows, 207 curated rows, 5 unresolved.
- **Flags:** 512 `confirm_match`, 5 `unresolved`, 1 `energy_mismatch`.
- **Unresolved examples:** “herb garnish”, “saucy cooked food piece
  (unidentified)”, “beetroot, cooked, diced” in a mixed plate, “crumbled pale
  food (unidentified)”, “dark browned food fragment”. These are correctly
  left at 0 kcal with a food-search prompt; they are not silent guesses.
- **No brand inventions** and no generic fallback for a branded item were
  observed in the review drafts.

The 512 `confirm_match` flags (36% of items) are the expected cost of the
closest-match default: the review draft always contains a food, but the user is
told when the name is approximate. The UI shows the flag and keeps the item one
tap from a swap.


## 4. What the canary changed

The first canary was run before the portion and ranking fixes. It exposed:

1. **A vessel-volume bug.** Stage 1 reported 14 cantaloupe cubes in a cup;
   Stage 2 multiplied the piece count by a default 250 ml glass and returned
   2,835 g for a 59 g dish. Kitchenware is now used only when the user selected
   a vessel or Stage 1 explicitly anchored to one, a piece count is never
   blindly multiplied by a vessel, and a >3× disagreement keeps the visual
   mass and flags `portion_conflict`.
2. **A preparation penalty that inverted ranking.** A guessed “sauteed” for raw
   fruit made “Watermelon juice” and “Pineapple, dried” beat the raw fruit, and
   “Chicken, meatless” beat real chicken. Preparation is now review context, not
   a lexical gate; identity-changing substitutes and processed forms are
   penalized instead.
3. **Alias-fragment traps.** A generated alias “dark-green leafy” let “Beef,
   rice, and vegetables…” outrank cooked greens. Long structured composite names
   now receive a penalty when they merely contain the query words, and
   singular/plural retrieval variants catch “blackberry” → “Blackberries, raw”.
4. **Timeouts.** Three canary dishes failed at the old 12 s provider timeout.
   The primary timeout is now 20 s and the overall deadline 45 s; the repeated
   canary had no timeouts.

These changes are recorded in `docs/DECISIONS.md` ADR-020 and guarded by tests
in `apps/api/tests/test_grounding_units.py` and `test_grounding.py`.

## 5. Failure gallery

Representative errors from the canary (all are visible in review; none were
silently zeroed):

- **Cantaloupe:** 120 g visual mass vs 59 g label; VLM named it “orange fruit”
  and the matcher chose Orange. The ambiguity question asked cantaloupe vs
  papaya vs mango. Perception + portion, not a missing row.
- **Chocolate dessert:** in the canary the matcher chose chocolate mousse after
  the dry-mix penalty; the remaining error was the 216 g vessel portion vs a
  93 kcal label. In the full run the same kind of swirled semi-solid still
  grounded to a chocolate dry mix (784 kcal vs 93 label) when the phrasing was
  less specific. That is a wrong-match failure, flagged `confirm_match` and one
  tap from a swap.
- **Pale flaky food (full run):** a generic “cooked flaked food (pale,
  off-white)” grounded to white sugar (232 kcal vs 19 label) with
  `confirm_match` and `approximate_match`. Generic descriptions with no food
  noun are the hardest remaining matcher case.
- **Large cafeteria plates:** 400+ kcal plates were under-estimated by ~196 kcal
  on average. The model sees the area but under-estimates height/density and
  hidden fat.
- **Tiny plates:** a 2.3 kcal “small portion of cooked leafy greens” cannot be
  matched meaningfully; even a correct spinach row over-shoots the label. MAPE
  is dominated by these dishes; use MdAPE/MAE for the headline.
- **Unresolved items (5/1,406):** “herb garnish”, “saucy cooked food piece
  (unidentified)”, “crumbled pale food (unidentified)”, “dark browned food
  fragment”, and a beetroot piece in a mixed plate. The correct behavior is an
  unresolved row with a food-search prompt, not an invented match. The beetroot
  case was a missing “beetroot” synonym and now resolves to cooked beets; the
  5/1,406 figure is the benchmark-time snapshot.

## 6. Cost and latency

The 100-dish canary cost **$0.0505** ($0.00051/meal) and took 16.5 minutes
wall-clock. The full 507-dish run cost **$0.2716** ($0.00054/meal) and took
82 minutes; p50/p95 wall time was 9.1 s / 14.0 s. This is inside the personal
$1/month production cap and the one-off benchmark budget; no production
traffic was used.

## 7. Decision and limits

- **Keep DeepInfra as primary** for this pass. The full 507-dish run had **zero
  provider failures** (one dish was excluded by the dataset QA rule and one
  canary dish hit a schema failure after repair). That is not a reason to
  switch providers.
- **Keep the 20 s timeout.** The latency is acceptable for an asynchronous job
  with a progress screen; 12 s caused avoidable failures.
- **Do not tune the model to Nutrition5k.** The negative bias on large plates
  and the tiny-label MAPE are dataset-specific. A weighed Indian gold set is the
  next accuracy gate.
- **Ranges remain wide and honest.** Median half-width is already ±53%; widening
  further to chase Nutrition5k coverage would make the UI less useful. The
  correct fix is better portion evidence (scale, label, known vessel), not a
  cosmetic interval.
- **No Indian calorie claim.** This report validates plumbing, grounding,
  provider reliability and gross error behavior. It does not validate Indian
  home-cooked calorie accuracy.

---

# Part B — weighed Indian gold set (Phase 0, NOT RUN)

**Status:** the **Indian** gold set is still NOT RUN. The narrow **1 vs 2 photo**
arm now has a first result (B.1 below) on 19 public dishes; it says nothing about
Indian home-cooked accuracy and is not a model-selection decision.

**Gate:** no Indian accuracy or model-selection claim until this report has
real held-out weighed meals and a decision.

## B.1 Two-photo arm — first result (2026-12-14)

**Question:** does adding one 45° evidence frame to the top-down photo improve
calorie error? This is the arm ADR-008 predicted would *not* help a VLM.

**Setup:** 19 depth-test dishes with both an overhead RGB frame and a decodable
side camera. Arm A = overhead only (`top_down`); Arm B = overhead + one
extracted side frame (`angle_45`). Same dishes, same prompt, same model
(DeepInfra `DeepSeek-V4.1-Flash-1017`), temperature as shipped, local API on a
throwaway DB, sequential calls. Cost $0.0217 for 38 meals (~$0.00057/meal).

| Metric | 1 image | 1 + 45° |
|---|---:|---:|
| Clean dishes | 19/19 | 19/19 |
| Calorie MAPE (CI95) | 53.0% (30.7–82.6) | 48.1% (32.2–68.4) |
| Calorie MdAPE | 36.2% | 35.6% |
| Calorie MAE | 101.1 kcal | 85.5 kcal |
| Bias | −21.6 kcal | −38.6 kcal |
| Within ±25% | 36.8% | 26.3% |
| Range coverage | 68.4% | 63.2% |
| Mass MAPE | 41.0% | 37.6% |
| Items detected | 42 | 50 |
| Cost / meal | $0.00050 | $0.00064 |
| Wall p95 | 13.9 s | 16.3 s |
| Per-dish winner | — | closer on **6/19** |

**Reading:** no accuracy benefit. Median error is flat (36.2 → 35.6, inside the
noise at n=19), the mean improved only because two large under-estimates got
bigger corrections, while bias, ±25% hit rate, and range coverage all got worse,
and both cost and latency rose ~25–30%. The second frame added 8 more items,
which is more ways to mis-portion.

**Limits of this result:** n=19; the second view is one arbitrary mid-video
frame from a fixed side camera, not a user-guided 45° shot; the labels are
Nutrition5k/USDA-lineage, not independent. Do not turn this into "multi-photo is
useless" — the honest statements are "no benefit measured here" and "the extra
photo is not free".

**Decision:** keep one top-down as the default. Keep 45°/scale/label as
*user-chosen evidence roles* (a scale or label is exact evidence; a second angle
is not). Do not market multi-photo as more accurate. Re-run on the weighed
Indian set before any claim.

## 1. Fixtures

- [ ] 10–20 real meals captured (scale-first where possible)
- [ ] Raw photos retained off-repo in `data/private/` or an encrypted backup
- [ ] Component weights + oil recorded in the gold manifest
- [ ] 10-meal held-out split never used for tuning
- [ ] Kitchenware dimensions (plate cm, katori ml, tare) measured

## 2. Matrix

For each provider (`deepinfra`, `mimo`; `opencode_go` as fallback check only):

| Axis | Values |
|---|---|
| Images | 1 top-down; 1 + 45°; 1 + scale; 1 + label |
| Prompt | v1 baseline; v1 evidence-role |
| Temperature | 0 for eval |
| Output | canonical `packages/contracts/stage1.schema.json` |

Record tokens (prompt/cached/output), cost/allowance, latency, schema-valid rate, repair rate.

## 3. Results

| Metric | DeepInfra | MiMo | Go (check) | Target |
|---|---:|---:|---:|---:|
| Schema-valid first pass | | | | ≥95% |
| Meal calorie MAPE (held out) | | | | ≤25% with scale/label |
| Calorie MAE | | | | — |
| Within ±20% | | | | — |
| Item top-1 | | | | ≥80% |
| Wrong-match rate | | | | <5% |
| Scale OCR exact | | | | ≥95% |
| p95 latency | | | | <20s |
| Cost/meal | | | | <$0.0015 list |

Include 95% bootstrap CIs; n is small, so report the interval and the sample size.

## 4. Error taxonomy

- [ ] Portion/grams error
- [ ] Wrong food match
- [ ] Hidden oil/fat
- [ ] Missed item / occlusion
- [ ] Label/scale OCR error
- [ ] Schema/repair issue
- [ ] Provider latency/failure

## 5. Decision

- Primary model:
- Default capture:
- Prompt version:
- Fallbacks enabled? (owner consent):
- Known failure modes / next fixes:
- Date + owner sign-off:
