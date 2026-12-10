# Evaluation Protocol

**Goal:** make accuracy claims falsifiable and prevent regressions. The gold set is the gate; public benchmarks are sanity checks.

---

## 1. Gold set

- **Size:** 30–50 meals minimum for Phase 2; 20 can start Phase 0 but cannot support 20% vs 25% claims.
- **Split:** 10 meals held out before any prompt/model tuning. Never tune on the held-out set.
- **Composition:** home-cooked Indian breakfast/lunch/dinner, thali, dal/rice/roti, sabzi, paneer/chicken curry, poha/idli/dosa, chai, packaged label, restaurant item, leftover meal.
- **Weighing:** weigh each component on a 1g scale where practical; record oil/ghee in grams or teaspoons. Unweighed meals are allowed but marked `weighed=false` and excluded from gram-accuracy claims.
- **Truth:** per-100g values × weighed grams. Compute ground truth twice — USDA FDC and IFCT 2017 (private) — and evaluate primarily against the table **not** used by the inference path, or use a stated averaging rule. Report the table-to-table spread as composition uncertainty. Validate energy identity (`4P+4C+9F` within 20%).
- **Gate fails closed:** `--gate` refuses a run with no `weighed=true` meals and refuses to mix unweighed meals into the gate. Unweighed MAPE may be printed for diagnosis but is never a gate input.
- **Independence is mechanical:** pass a truth DB that was not used to generate predictions. When the gold manifest and truth DB are present, `scripts/eval_gold.py` scores the computed truth even if the predictions CSV carries an `actual_kcal` column. Quoted decimal commas (`1,5`) are read as 1.5; three-digit comma groups are thousands.
- **Manifest:** `evals/gold/manifest.csv` plus a recipe file per home-cooked dish (raw ingredients, cooked yield, oil, table source). The current v1 row contract is `meal_id, date, dish, component, grams, weighed, source, oil_g, notes`; `grams` means **consumed edible grams**. Record served/leftover and table IDs in a v2 manifest when the weighed set starts; do not silently add columns the parser ignores. Photos stay private/gitignored.
- **No circular calorie labels:** never score a prediction against the same lookup table used to generate the prediction. A calorie MAPE is agreement with a composition table, not a calorimeter. State the table and version in every result.
- **Unweighed photos are not gold.** They may test identification, UI, and plausibility only; exclude them from calorie MAPE/MAE.

---

## 2. Runs

- **Temperature:** 0 for eval (not 0.2). 3 seeds only if the provider is nondeterministic; report variance.
- **Images:** 1 vs 2 (top-down vs +45°); scale/label arms separate.
- **Providers:** DeepInfra primary; MiMo and OpenCode Go on the same held-out meals as fallback arms. Do not mix fallback outputs into the primary score.
- **Prompts:** baseline vs evidence-role; do not over-engineer (2026 evidence says prompt complexity is not the lever).
- **Caching:** warm the static prefix before measuring latency/tokens.
- **Cost:** record `prompt_tokens`, `cached_tokens`, `output_tokens`, `cost_usd` or `allowance_usd`, `provider`, `model`, `attempt`.

---

## 3. Metrics

**Primary:** meal calorie **MAPE** on held-out weighed meals. Report mean and 95% bootstrap CI.

**Secondary:**

- Calorie MAE (kcal), median error, within ±10/20/25%, bias.
- Mass MAPE per item and meal.
- Protein/carb/fat/fiber MAE; **fat MAE and oil-delta error** (hidden-fat diagnostic).
- Item top-1/top-3 identification; wrong-match rate; preparation mismatch rate.
- Scale OCR exact match; label cell exact match; character/table accuracy.
- Calibration: predicted confidence vs actual error (ECE or reliability bins).
- Latency p50/p95 on primary-only successful runs; report fallback latency separately. Overall deadline is 30s; fallback rate should stay <5%.
- User effort: edits per meal, time-to-save, abandonment (from logs).

**Do not** use a single “accuracy %” without naming the metric and denominator.

---

## 4. Acceptance gates

| Gate | Target |
|---|---|
| Calorie MAPE, scale + label | ≤20% |
| Calorie MAPE, kitchenware presets | ≤25% |
| Calorie MAPE, VLM only | ≤35% |
| Scale OCR exact, close-up | ≥95% |
| Label kcal/protein/carb/fat exact | ≥90% |
| Item top-1, common Indian dishes | ≥85% |
| Item top-3 | ≥95% |
| Wrong-match rate | <5% |
| p95 latency | <15s |
| Cost/meal, list price | <$0.0015 |

Regression gate: block deploy if held-out calorie MAPE worsens by **>3 absolute points**, scale OCR drops below 95%, or wrong-match rate rises above 5%. Compare against the checked-in baseline JSON, not memory.

---

## 5. Ablations (Phase 0)

1. 1 vs 2 images (does the 45° view help at all?).
2. With vs without kitchenware anchor context.
3. With vs without scale/label evidence.
4. DeepInfra vs MiMo vs OpenCode Go (accuracy, latency, cost/allowance).
5. Oil toggle off/standard/light/heavy vs measured oil.
6. Cropped vs full-frame scale/label OCR.
7. `reasoning_effort=none` vs `low` (cost/accuracy).
8. Prompt baseline vs evidence-role (keep the simpler one unless clearly better).

---

## 6. Public benchmarks (sanity only)

Use public weighed data to confirm the mass/portion method and energy math generalize; it has no Indian coverage and must not be presented as Indian accuracy.

- **Nutrition5k** (CC BY 4.0): start with the first 100 depth-test dishes (89 MB); use the 3.18 GB overhead set, not the 194 GB tar. Official split only. Exclude the known corrupt dishes and report a cleaned-test variant.
- **ACETADA** (CC BY-NC 4.0): 806 phone meals, 0.1 g weights, AUSNUT labels; report served and consumed separately. This is the independent-table check.
- **VLM Food Benchmark** (CC BY 4.0): 200 images / 870 weighed items; weight-only smoke.
- **DFood-TJ** (CC0): cross-cuisine mixed meals; patient-disjoint split.
- **Indian Thali WED**: **weights** only, with written permission; never use its consumer-app calorie labels for MAPE.

Report public-benchmark results separately from the private Indian gold set; name the dataset, split, and ground-truth table in every result.

### 6.1 Five-plate Nutrition5k smoke (2026-12-06)

Five official depth-test dishes, overhead RGB only, empty note, one top-down
photo, real DeepInfra call. Ground truth is the Nutrition5k label (USDA-lineage),
so this is **not** independent calorie accuracy and **not** an Indian claim.

Dishes: `dish_1558635618`, `dish_1565035858`, `dish_1563389626`,
`dish_1562691032`, `dish_1558546663`.

| Dish | Label kcal | Before kcal | Before APE | After kcal | After APE |
|---|---:|---:|---:|---:|---:|
| 1558635618 | 220.3 | 91.0 | 58.7% | 289.7 | 31.5% |
| 1565035858 | 375.2 | 0.0 | 100% | 516.1 | 37.6% |
| 1563389626 | 498.6 | 0.0 | 100% | 39.9 | 92.0% |
| 1562691032 | 419.7 | 0.0 | 100% | 314.5 | 25.1% |
| 1558546663 | 330.7 | 0.0 | 100% | 340.8 | 3.1% |

Before = 30-row Indian seed; after = 56-food USDA core plus matcher
normalization. Unresolved items fell from 21/22 to 0/22. Median APE fell from
100% to 31.5%; 4/5 after-ranges contained the label (the miss is the hidden
chicken plate). The 92% miss is an **evidence** failure: the overhead image
shows grated carrot and tomato, with the chicken underneath; no local food table
can recover an invisible component. Portion error, not composition lookup,
dominates the remaining error. Do not quote this as GramLens accuracy.

### 6.2 Owner real-photo smoke (2026-12-06)

Three privacy-cropped owner photos, empty note, one top-down photo, real DeepInfra
call: roti + brinjal sabzi, rice + dal/chicken, and masala omelette + toast. These
are **not weighed**; use them for grounding/UX failure discovery, never MAPE.

- Before the extra rows: omelette and toast were both unresolved (0 kcal); visible
  cooking oil was unresolved; brinjal sabzi was unresolved.
- After adding cooking oil, omelette, white bread, and baingan sabzi: omelette +
  toast totalled 355.6 kcal (range 230.6–532.1); cooking oil grounded to 70.7 kcal;
  baingan sabzi grounded. Remaining misses were VLM naming/occlusion, not missing
  rows: a duplicate “pan contents” item and a generic “mixed vegetable and meat
  curry” that the user can swap to Chicken curry in review.
- On the Android release client, a real Nutrition5k overhead plate analyzed to
  245 kcal (range 155–370) against a 220.3 kcal label, then reached review with
  4 items. This is a UI/plumbing check, not an accuracy claim.

### 6.3 Nutrition5k 100-dish canary (2026-12-10)

The five-plate run above was a smoke. This is the first **100 official
depth-test dishes** against the real DeepInfra primary with fallbacks disabled,
run on a throwaway local API and data directory.

The first attempt is intentionally retained as a harness lesson: 71 of 100
dishes failed with `ConnectError: Connection refused` because the shell
supervisor killed the local Uvicorn process after five minutes. Those are not
provider failures and are excluded from the model comparison below. The same
run exposed real grounding bugs that are now fixed (ADR-020): piece counts were
multiplied by a default glass volume (2,835 g of cantaloupe), a guessed
"sauteed" preparation pushed raw fruit behind juice/dried records, and a
generated alias fragment let a mixed beef/rice dish beat cooked greens.

Final canary (99/100 clean; one schema-validation failure after repair, one genuinely unrecognizable item):

| Metric | Value |
|---|---:|
| Calorie MAPE | **52.7%** (95% CI 40.0–67.6) |
| Calorie MdAPE | **37.6%** |
| Calorie MAE | **96.0 kcal** (95% CI 77.1–117.7) |
| Bias | −46.6 kcal (under-estimates large plates) |
| Within ±10/20/25% | 12% / 28% / 37% |
| Range coverage | 59% (median range half-width ±53%) |
| Mass MAPE | 43.9% |
| Macro MAE | fat 7.5 g, carb 9.0 g, protein 9.0 g |
| Unresolved items | 1/271 |
| Attempts > 1 | 0 |
| Cost | $0.051 total, $0.00051/meal |
| Wall p50/p95 | 9.1 s / 13.5 s |

The 12-second provider timeout produced three canary timeouts; the primary
timeout is now 20 s and the overall deadline 45 s. A warm-up run on the hardened
matcher was 100/100 clean with 47.2% MAPE; the repeated run above shows normal
VLM run-to-run variation. The one failure was a schema validation after the
single repair attempt, not a timeout.

This is **US cafeteria food with USDA-lineage labels**, error against those
labels, not independent accuracy and not an Indian claim. The under-estimate
bias is consistent with visual portion estimates on large plates; the next gate
is still a weighed Indian gold set.

### 6.4 Broad local DB + matcher coverage (offline, 2026-12-10)

The grounding DB was expanded to **12,987 foods** (12,963 plain foods + 24
recipe mirrors; 24 recipes) by adding a generated USDA SR Legacy + FNDDS
snapshot (`data/public/usda_broad.json.gz`, 12,849 rows after excluding the 98
curated core rows). The matcher was changed from “exact-ish match or zero” to
“closest local record, with the uncertainty visible”: exact names/aliases,
typo-tolerant token scoring, a small food ontology, and a flagged category
fallback.

Offline grounding over **all 507** Nutrition5k depth-test dishes (155 unique
ingredient names, 129,521.8 kcal of label energy):

| Grounding outcome | Calories | Share |
|---|---:|---:|
| Matched to some local record (default) | 128,946.4 | **99.6%** |
| Unresolved (no candidate above the floor) | 549.5 | **0.4%** |

Match-quality classes over ingredient occurrences were: 3,128 high-confidence,
21 medium, 24 low-confidence, and 89 with no candidate. The no-candidate
remainder is almost entirely dried herbs (thyme, oregano), bok choy, and
Nutrition5k's `deprecated` placeholder. This measures **groundability**, not
whether the chosen record is the nutritionally correct one; the medium/low
cases are flagged for review and are not evidence of calorie accuracy.

The same DB now returns sensible defaults for the reported failure mode:
`bread` → White bread / Whole-wheat bread, `whole wheat bread` → Whole-wheat
bread, `eggs` → Boiled egg, `aloo paratha` → Aloo paratha, `pav bhaji` → Pav
bhaji, `momos` → Momos, and `coke` → Cola. This is still **US cafeteria food
with USDA-lineage labels** and remains a method/regression benchmark, not an
Indian home-cooked accuracy claim.

### 6.5 Full 507-dish live run (2026-12-10)

The full official depth-test split was run on the same throwaway local API
after the 100-dish canary passed. Result: **506/507 clean**, **1 excluded**
(Nutrition5k ingredient-mass mismatch), **0 provider failures**, **0 retries**.

| Metric | Value |
|---|---:|
| Calorie MAPE | **56.5%** (95% CI 47.8–65.9) |
| Calorie MdAPE | **32.8%** |
| Calorie MAE | **102.9 kcal** (95% CI 92.5–114.5) |
| Bias | −40.5 kcal |
| Within ±10% / ±20% / ±25% | 14.3% / 32.7% / 38.8% |
| Range coverage | 63.8% |
| Mass MAPE | 40.1% |
| Unresolved items | 5/1,406 (0.4%) |
| Cost | $0.2716 total, $0.00054/meal |
| Wall p50 / p95 | 9.1 s / 14.0 s |

One of the five unresolved items was a missing “beetroot” synonym; it now
resolves to cooked beets, so the 5/1,406 figure is the benchmark-time snapshot.
The 200–400 kcal band is strongest (28.1% MdAPE, 75% range coverage). Plates
above 400 kcal are under-estimated by **189.7 kcal on average** (34.9% MdAPE,
52.3% range coverage). Plates below 200 kcal have a small positive bias but a
79.4% MAPE driven by tiny denominators; report MdAPE/MAE for those. This is a
portion-estimation pattern, not a composition-table error. The full report,
including the by-size breakdown and error gallery, is in `docs/BENCHMARK.md`.

---

## 7. Benchmark report

`docs/BENCHMARK.md` must include:

- Dataset description, split, weighing method, exclusions.
- Per-provider/model/prompt table with the metrics above.
- 95% CIs and sample sizes.
- Failure gallery (wrong match, hidden fat, scale misread, label misparse).
- Cost/latency table.
- Decision: primary model, image strategy, prompt version, fallback chain.
- Limitations: n, selection bias, label accuracy, composition-table bias, contamination risk.
- Claim format: “Calorie MAPE vs weighed components × [USDA FDC / IFCT 2017], n=40 held-out meals” — never a bare “accuracy %”.
