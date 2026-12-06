# Public curated data

`indian_staples.json` is GramLens' small, hand-curated baseline for common
home-cooked Indian foods and dishes. It exists so the scaffold can search,
ground, and do Stage 3 math without private data.

## What it is

- 30 records: 13 ingredients/plain foods (`foods`) and 17 composite dishes
  (`recipes`), with per-100 g energy, protein, carbohydrate, fat, fiber, sugar,
  sodium, density, household portions, aliases, and oil metadata.
- Values are rounded, approximate curations for development and demos. They are
  **not** USDA FoodData Central, INDB, IFCT, or recipe-book data, and no rows
  from those sources are copied here.
- Foods carry `serving_size_g` (the `foods` DB column) plus a mirrored
  `serving_grams` for the shared JSON contract; recipes use `serving_grams`.
- License: CC0-1.0 for this curated file. Code is MIT; see the repo `LICENSE`
  and `NOTICE`.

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
uv run python scripts/build_nutrition_db.py
```

The build validates unique IDs, required macros, plausible ranges, duplicate
names, serving/portion consistency, oil-basis values, and `4P+4C+9F` within 20%
of declared energy. It writes `data/nutrition.db` (gitignored).

## Replacing/expanding

Prefer USDA FoodData Central for generic ingredients and measured household
recipes for composites. `scripts/import_usda.py` converts a local Foundation or
Survey CSV download into a builder-compatible JSON file; it never downloads data
and never commits the source CSVs. Do not put INDB/IFCT into this directory.
