# Gold Set

Private, personal-use benchmark data. **Do not commit photos or personal notes.**

- `manifest.csv` — one row per meal component; schema in `manifest.schema.json`.
- `photos/` — private photos; gitignored.
- `example.csv` — synthetic example only.

Rules:

- Weigh components where practical; mark `weighed=false` otherwise.
- Record oil/ghee in grams or teaspoons; convert to grams.
- Use a held-out split (10 meals) that is never tuned on.
- Ground truth = weighed grams × per-100g values; validate energy identity.
- Keep a backup outside the repo; losing this data loses the benchmark.
