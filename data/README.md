# Data

## Layout

```text
data/
├── public/       # redistributable curated Indian staples (own recipes/USDA-derived)
├── private/      # INDB/IFCT/local gold (gitignored; never commit)
├── build/        # DuckDB/SQLite ingestion + QA scripts
└── README.md
```

## Rules

- **Public:** USDA-derived or own recipes/measurements only. Include source URL, license, and checksum in the manifest.
- **Private:** INDB/IFCT and any recipe-book-derived values. `data/private/` is gitignored. Do not commit, share, or redistribute.
- **Open Food Facts:** ODbL; keep it in a separate table/file with attribution; do not relicense.
- **User data:** photos/corrections are personal; never commit.

## Commands (planned)

```bash
make seed-usda
make seed-curated
make seed-private     # optional; requires data/private files
make data-qa
```

## QA

- Energy identity (`4P+4C+9F` ±20%).
- Serving consistency (`per-serving ≈ per-100g × serving_g / 100`).
- Plausibility: kcal/100g, per-serving caps, non-negative macros.
- Duplicates: normalized name + brand + source.
- Outliers: **flag, do not silently reject**; only impossible values fail the build.
- Manifest: source snapshots, row counts, checksums.

## Known anomalies

- A poha cutlet entry at 2,325 kcal per cutlet is a unit/serving error; use it as a QA test.
- A poha entry at 295 kcal/100g is not automatically wrong; verify state/preparation before flagging.
