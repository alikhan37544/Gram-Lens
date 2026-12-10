# Public grounding data

Three files build the shipped nutrition database:

- `indian_staples.json` (v2026.12.10) — home-cooked Indian baseline:
  **16 ingredients/plain foods and 24 composite dishes**, plus their search
  aliases. Composite values are GramLens home-recipe estimates.
- `usda_core.json` — **98 hand-selected USDA FoodData Central SR Legacy**
  foods used for common meals and public-dataset validation. Values are
  unmodified USDA per-100 g rows; display names, aliases, and confidence are
  ours.
- `usda_broad.json.gz` — a generated **12,849-food USDA SR Legacy + FNDDS**
  snapshot with generated search aliases. The 98 core rows are intentionally
  excluded so their curated aliases and ordering stay authoritative. The file
  is gzipped for repository size and read directly by the builder.

The resulting DB has **12,987 foods** (12,963 plain foods + 24 recipe mirrors),
**24 recipes**, **83k aliases**, and **30k portions** in the current build.
USDA rows are CC0; the generated snapshot is a derived artifact, not a USDA
distribution.

## What it is

- Per-100 g energy, protein, carbohydrate, fat, fiber, sugar, sodium, density,
  household portions, aliases, and oil metadata.
- Generic rows are USDA FoodData Central values (CC0), with FDC provenance.
  FNDDS mixed dishes are as-eaten values; `oil_basis=included` prevents Stage 3
  from adding a second standard oil delta. Raw, boiled, steamed, and plain
  cooked foods are `oil_basis=none`; fried/roasted/baked/grilled foods are
  `included` because their published fat already reflects cooking.
- Composite Indian dishes are rounded home-recipe estimates, not INDB, IFCT, or
  recipe-book data. No rows from those sources are copied here.
- Foods carry `serving_size_g` (the `foods` DB column) plus a mirrored
  `serving_grams` for the shared JSON contract; recipes use `serving_grams`.
- License: CC0-1.0 for the curated files; the broad file is USDA-derived
  (CC0). Code is MIT; see `LICENSE` and `NOTICE`.

## Matching metadata

- `aliases` are search metadata, never a claim about the food. USDA's
  comma-structured names are expanded into a head noun plus qualifier
  (`Bread, whole-wheat` → `whole wheat bread`, `bread whole wheat`).
- Aliases containing commas are stored in the DB with ` | ` separators so a
  comma inside a USDA name is not mistaken for an alias boundary.
- The runtime matcher adds a small food ontology (for example
  brinjal/aubergine/eggplant, curd/yogurt, chana/chickpea) and picks the
  closest local record when there is no exact name. Low-confidence and
  category-fallback choices are flagged for review; they are never silently
  presented as exact.

## Oil semantics

- `oil_basis=included`: the per-100 g macros already contain the baseline oil
  (`baseline_oil_g_per_100g`). Stage 3 adds only a positive delta over that
  baseline.
- `oil_basis=none`: no oil is included; a selected oil level adds the full
  target.
- `oil_basis=unknown`: use the target but flag the estimate.

Food rows in `docs/DB.md` have no oil columns; plain foods are `oil_basis=none`
with a zero baseline. Pure fats (ghee, mustard oil) are `oil_basis=included`
with a 100 g/100 g baseline so Stage 3 cannot add oil twice. Recipe oil fields
are persisted in the `recipes` table.

## Build and QA

```bash
# Builds from all three public files.
uv run python scripts/build_nutrition_db.py
```

The build validates unique IDs, required macros, plausible ranges, duplicate
names, serving/portion consistency, oil-basis values, and `4P+4C+9F` against
declared energy. The energy identity is checked as a percentage for normal
foods, with a 12 kcal absolute allowance so low-energy, high-fiber vegetables
are not rejected for a few kcal of fiber/rounding. It writes `data/nutrition.db`
(gitignored).

## Regenerating the broad snapshot

The source CSVs are USDA public downloads and are **not committed**. From the
extracted snapshots:

```bash
uv run python scripts/import_usda.py \
  --csv-dir /path/to/FoodData_Central_sr_legacy_food_csv_2018-04 \
  --data-type sr_legacy --out /tmp/usda_sr.json --snapshot 2018-04

uv run python scripts/import_usda.py \
  --csv-dir /path/to/FoodData_Central_survey_food_csv_2024-10-31 \
  --data-type survey_fndds --out /tmp/usda_survey.json --snapshot 2024-10-31

uv run python scripts/merge_usda_broad.py \
  --sr-json /tmp/usda_sr.json --survey-json /tmp/usda_survey.json
```

`merge_usda_broad.py` excludes the curated core IDs and writes a deterministic
gzip file. Review the generated aliases, rebuild `data/nutrition.db`, and run
`uv run pytest` plus the offline Nutrition5k coverage check before publishing a
new snapshot.

Do not put INDB/IFCT into this directory. Do not commit downloaded USDA CSVs.
