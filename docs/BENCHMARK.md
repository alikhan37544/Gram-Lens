# Phase 0 — Benchmark Report

**Status:** NOT RUN. The PWA and Android client were built at the owner’s request before this benchmark; the report still gates any model/prompt/accuracy claim.

**Gate:** no accuracy or model-selection claim until this report has real held-out numbers and a decision.

---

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
