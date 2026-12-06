# Predictions

Synthetic, non-personal fixtures for `scripts/eval_gold.py`. **Not gold data.**

- `synthetic_gold.csv` — a tiny component-level manifest in the same shape as
  `evals/gold/manifest.schema.json`. Components intentionally match records in
  `data/public/indian_staples.json`, so `--nutrition-db` can recompute truth.
- `synthetic_predictions.csv` — precomputed `actual_kcal`/macros for the same
  meals, so the evaluator also runs without a nutrition DB. The numbers are
  synthetic; do not treat them as accuracy evidence.

## Try it

```bash
# Precomputed actuals, no DB needed
uv run python scripts/eval_gold.py \
  --predictions evals/predictions/synthetic_predictions.csv \
  --gold evals/predictions/synthetic_gold.csv

# Recompute truth from the curated nutrition DB, then apply the gate
uv run python scripts/build_nutrition_db.py
uv run python scripts/eval_gold.py \
  --predictions evals/predictions/synthetic_predictions.csv \
  --gold evals/predictions/synthetic_gold.csv \
  --nutrition-db data/nutrition.db \
  --gate --evidence preset
```

Real predictions and gold manifests are personal data. Keep them out of git;
`evals/gold/**` is already gitignored except its docs/schema/example.
