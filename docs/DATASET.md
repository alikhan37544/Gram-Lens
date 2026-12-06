# Golden Dataset Contract

**Status:** methodology + private visual sample set. No weighed Indian gold set exists yet.  
**Rule:** never call an unweighed photo a calorie ground truth. Unweighed samples are for identification, UX, and sanity checks only.

---

## 1. Three tiers (do not mix them)

| Tier | What it is | What it can prove | Where it lives |
|---|---|---|---|
| **Public method benchmark** | External dataset with measured weights/calories (e.g. Nutrition5k-class) | The pipeline's portion/mass method generalizes beyond our photos | Downloaded outside the repo; manifest only |
| **Private visual sample set** | Owner photos with curated dish IDs, privacy crops, and reference ranges | Identification quality, multi-angle behavior, failure taxonomy, UI smoke tests | `data/private/visual_samples/` (gitignored) |
| **Private weighed gold set** | 30–50 meals with component weights, oil, and plate waste | Calorie MAPE/MAE, macro MAE, regression gates, model/prompt selection | `evals/gold/` (gitignored) |

A public generic dataset cannot validate Indian home-cooked accuracy. A private unweighed photo set cannot validate calorie accuracy. Only Tier 3 supports the accuracy gate.

**No public Indian benchmark with independent calorie ground truth was found (2026-12-06).** The closest, IIIT-H's Indian Thali WED, has genuine ±1 g weights for 267 plates, but its calorie labels are derived from an undisclosed commercial/web lookup table and scored against that same table; its licence is also unresolved. Treat it as weight-only external validation, with written permission — never as a calorie-MAPE benchmark.

**No public dataset, Indian or Western, provides lab-measured calories for plated mixed meals.** Nutrition5k, MetaFood3D, ClinicPlate, DFood-TJ and WED all compute calories as `weighed mass × composition-table value`. A calorie MAPE is therefore agreement with a composition table, not with a calorimeter. It is only meaningful when the ground-truth table is independent of the inference table.

---

## 2. What makes a sample "clean"

1. **One meal = one session.** Group by capture time; never split one meal across train/test. Keep all angles of a meal in the same split.
2. **One served portion.** The photo must show what the eater actually ate, not a shared pot or a table of serving dishes. If only a pot/table is visible, set `calorie_evaluable=false`.
3. **Weighed, not guessed.** `grams` is a scale reading or a label-derived value. `weighed=false` samples are excluded from calorie MAPE.
4. **Oil is explicit.** Record added oil/ghee in grams per dish; distinguish recipe baseline from extra delta. Never add oil twice.
5. **Provenance per per-100g value.** USDA FDC ID, label photo, measured recipe, or private INDB/IFCT. Unknown = low confidence, not a silent guess.
6. **Energy identity checked.** `4P + 4C + 9F` within 20% of stated kcal, or a documented reason.
7. **Privacy clean.** No faces, names, receipts, addresses, screens, or GPS EXIF in any shared/derived image. Originals stay private.
8. **No duplicates or leakage.** Hash every image; dedupe exact and near-duplicates; split by meal, not by image.
9. **Versioned + frozen.** Manifest hash, dataset version, capture date, app/prompt/model versions, and a change log.
10. **Ranges, not false precision.** Small n → report 95% bootstrap CIs and the sample size. Do not quote a single "accuracy %".

---

## 3. Private visual sample set (current)

`data/private/visual_samples/manifest.json` contains 17 meal sessions from 29 owner photos:

- 9 meals have a single served portion and are marked `calorie_evaluable=true`; 8 are shared pots/tables/two-person/pan-only and are not.
- 7 are tagged `eval_tier=clean` (visually evaluable home-cooked single portions): V08, V10, V11, V12, V14, V15, V16.
- 6 are `stress` (restaurant/takeaway/non-Indian/pan-only); 4 are `identification` (shared pots/tables).
- Domains: home Indian, restaurant Indian, restaurant fast food, ambiguous takeaway, non-Indian.
- Curated images are ≤1024px, EXIF-stripped, and privacy-cropped; receipts/feet/legs were cropped and images with residual people are marked `third_party_ok=false`.
- The source `Photo-Samples/` directory is gitignored.

**Important:** even the 7 clean meals have estimated, not weighed, portions. They are **reference samples**, not gold. Use them to check dish ID, multi-angle consistency, and plausibility; do not report calorie MAPE from them. V10/V11 are 14 minutes apart and may be one dinner; keep them in one split if merged.

---

## 4. Private weighed gold-set protocol

Target: **30–50 meals, 10 held out**, captured over normal eating.

For each meal:

1. Put the empty plate/bowl on the scale; tare.
2. Add each component; record grams per component (or weigh the vessel before/after).
3. Record added oil/ghee in grams (weigh the oil bottle or use a measuring spoon and convert).
4. Photograph the plated meal top-down; add 45° if layered/occluded. Add a scale-display crop when used.
5. Record what was left on the plate (`leftover_g`) and the eaten fraction.
6. Record recipe/label source for each component; keep a label close-up if packaged.
7. Freeze the row immediately; do not "fix" weights after seeing model output.
8. Store photos outside git; hash and link them in the private manifest.

Ground-truth calories:

```text
component_kcal = eaten_grams × per_100g.energy_kcal / 100
oil_kcal       = oil_delta_g × 9
meal_kcal      = Σ component_kcal + Σ oil_kcal
```

Validate energy identity; flag outliers. Do not use a VLM to compute ground truth.

**Two-table independence rule:** compute the gold values twice — once with USDA FDC and once with IFCT 2017 (private) — and use the table that was *not* used by the inference path for the primary evaluation, or average them with a stated rule. Report the table-to-table spread as composition uncertainty, separate from model error. Without this, a "calorie MAPE" mostly measures self-consistency with one lookup table.

Split:

- 10 meals held out by session before any prompt/model tuning.
- The remaining meals may be used for development, but report both dev and held-out metrics.
- Never tune on the held-out set; if you do, it is no longer held out.

---

## 5. QA gates before a dataset is called clean

- [ ] Unique meal IDs, unique image hashes, no cross-split reuse.
- [ ] Every `calorie_evaluable` meal has a served-portion image and a weight source.
- [ ] Every component has `grams`, `weighed`, `source`, and `oil_g`.
- [ ] Sum of components equals the recorded meal total (or the difference is explained).
- [ ] Energy identity within 20% (or documented).
- [ ] Plausibility: kcal/100g 0–900; protein/carb/fat 0–100g; oil not negative.
- [ ] No faces/GPS/receipts in shared images.
- [ ] Held-out split frozen and hashed.
- [ ] Metrics include n, MAPE, MAE, median error, within ±20%, bias, and 95% bootstrap CI.
- [ ] No accuracy claim from unweighed samples.

Run `uv run python scripts/check_repo.py` for the private visual manifest checks; the weighed-gold QA belongs in `scripts/eval_gold.py --gate`.

---

## 6. Public dataset use

Public datasets are for method validation and smoke tests, not for tuning Indian dish recognition. Verify the license and ground-truth provenance before use; keep raw downloads outside the repo. The candidate review lives in `docs/DATASETS.md`.
