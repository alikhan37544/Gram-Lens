# Public curated data

Two files build the shipped nutrition database:

- `indian_staples.json` (v2026.12.1) — the small home-cooked Indian baseline:
  13 ingredients/plain foods and 19 composite dishes.
- `usda_core.json` — 98 USDA foods (fruit, vegetables, proteins, grains,
  dairy, nuts, fats, and generic composites used for public-dataset validation),
  selected so photo analysis of non-Indian meals still grounds to real values
  instead of zero. Values are unmodified USDA FoodData Central SR Legacy
  per-100 g rows; display names and aliases are ours.

## What it is

- 111 foods and 19 recipes in total (plus 19 searchable recipe mirrors).
  Per-100 g energy, protein, carbohydrate, fat, fiber, sugar, sodium, density,
  household portions, aliases, and oil metadata.
- Generic ingredient rows are rounded USDA FoodData Central SR Legacy values
  where a public match exists (CC0), with IDs in the dataset provenance.
  Composite dishes are GramLens home-recipe estimates.
- Composite values are rounded home-recipe estimates for development and demos;
  they are not INDB, IFCT, or recipe-book data, and no rows from those sources are
  copied here. Generic rows may be rounded USDA FoodData Central values (CC0).
- Foods carry `serving_size_g` (the `foods` DB column) plus a mirrored
  `serving_grams` for the shared JSON contract; recipes use `serving_grams`.
- License: CC0-1.0 for both curated files. Code is MIT; see the repo `LICENSE`
  and `NOTICE`.
- `usda_core.json` intentionally excludes composite US dishes (pizza, tuna
  salad, caesar salad). Those need recipe-level data, not a generic food row.

## Oil semantics

- `oil_basis=included`: the per-100 g macros already contain the baseline oil
  (`baseline_oil_g_per_100g`). Stage 3 adds only a positive delta over that
  baseline.
- `oil_basis=none`: no oil is included; a selected oil level adds the full
  target.
- `oil_basis=unknown`: use the target but flag the estimate.

Food rows in `docs/DB.md` have no oil columns; plain foods here are
`oil_basis=none` with a zero baseline. Pure fats (ghee, mustard oil) are
`oil_basis=included` with a 100 g/100 g baseline so Stage 3 cannot add oil
twice. Recipe oil fields are persisted in the `recipes` table.

## Build and QA

```bash
# Both public datasets are the default.
uv run python scripts/build_nutrition_db.py
```

The build validates unique IDs, required macros, plausible ranges, duplicate
names, serving/portion consistency, oil-basis values, and `4P+4C+9F` against
declared energy. The energy identity is checked as a percentage for normal
foods, with an 8 kcal absolute allowance so low-energy, high-fiber vegetables
are not rejected for a few kcal of fiber/rounding. It writes `data/nutrition.db`
(gitignored).

## Replacing/expanding

Prefer USDA FoodData Central for generic ingredients and measured household
recipes for composites. `scripts/import_usda.py` converts a local Foundation or
Survey CSV download into a builder-compatible JSON file; it never downloads data
and never commits the source CSVs. Select a small subset with `--fdc-ids` and
curate names/aliases before adding it to `data/public/`. Do not put INDB/IFCT
into this directory.
