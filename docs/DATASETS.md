# Dataset Decision (verified 2026-12-06)

**Question:** which public datasets can validate GramLens’s photo → portion → calorie pipeline, and which cannot?

**Bottom line:** no public dataset combines **Indian home-cooked mixed meals + weighed portions + documented nutrition**. Use **Nutrition5k** for end-to-end method accuracy/regression, **Indian Thali WED** only for Indian portion *weights* after permission, and a **private weighed Indian gold set** for the actual product claim. Do not claim Indian home-cooked calorie accuracy from public data.

---

## 1. What we will use

| Use | Dataset | Why | License / access |
|---|---|---|---|
| **Pipeline accuracy + regression** | **Nutrition5k** (Google, CVPR 2021) | 5,006 plates, per-ingredient measured mass, calories/macros from USDA FNDB, official split, 3,490 overhead RGB-D dishes | **CC BY 4.0**; 194.8 GB full tar, but **3.18 GB overhead-only**, first 100 dishes **89 MB** |
| **Independent external validity** | **ACETADA** (IEEE BHI 2025) | 806 real smartphone meals (before/after), 0.1 g weights, **AUSNUT 2011–13** — independent of USDA | **CC BY-NC 4.0**, 4.94 GB, direct download |
| **Cross-cuisine mixed meals** | **DFood-TJ** (Sci Data 2026) | 3,280 Chinese hospital-meal images, per-food weights, 101 types | **CC0 1.0**, 26.2 GB, login; labels derived from Mint Health/Aqua-Calc |
| **Indian portion/weight sanity** | **Indian Thali WED** (IIIT-H, ICVGIP 2025) | 267 plates / 1,394 images / 41 Indian dishes, each dish weighed ±1 g, 4–5 views | **Weights only; written permission required**; dataset license unstated; host unreachable 2026-12-06 |
| **Small weighed-item smoke/regression** | **VLM Food Benchmark** (Nutrients 2026) | 200 images / 870 weighed items; clean, direct, published VLM baselines | **Data CC BY 4.0**, code MIT; GitHub; 19.7 MB |
| **Nutrition lookup / ground-truth math** | **USDA FoodData Central / FNDDS** | Per-100 g composition, FDC IDs, standard portions, public domain | **CC0 1.0** |
| **Indian recipe priors (private)** | **INDB / IFCT 2017** | Indian composition/recipes; private cross-check table | **Private/personal use only; never commit or redistribute** |

### Nutrition5k — how to use it honestly

- It validates the *pipeline* (portion → energy math → totals) on **US cafeteria plates**, not Indian food.
- Its calories are **derived** from measured ingredient mass × USDA values, not chemically measured. Report “error against Nutrition5k labels,” not “calorie truth.”
- Use the official split; incremental scans of one plate must stay in one split.
- Do not use the Hugging Face/Kaggle repackages for a headline claim; they are subsets/resized/re-derived.
- Disk: **194.8 GB** full tar (181.4 GiB), but **98.4% of that is side-angle video**. Download the **3.18 GB overhead-only set** instead; the first 100 depth-test dishes are **89 MB**. Full tar is only needed for the side-angle ablation.
- Cafe2 has zeroed calorie labels and is not in an official split; do not concatenate it. Two cafe1 dishes have corrupt ingredient sums (`dish_1551567573`, `dish_1551382179`); exclude them from the clean-test variant and publish the exclusion list.
- The first 100-dish loader: `metadata/dish_metadata_cafe1.csv` + `ingredients_metadata.csv` + `dish_ids/splits/depth_test_ids.txt`; verify metadata SHA-256 `881df31f…a960`.

```bash
mkdir -p /tmp/n5k && cd /tmp/n5k
curl -O https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/metadata/dish_metadata_cafe1.csv
curl -O https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/metadata/ingredients_metadata.csv
curl -O https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/dish_ids/splits/depth_test_ids.txt
sha256sum dish_metadata_cafe1.csv   # 881df31f27c2343d0ce219964527e0796f6ddadd60701ce6840fa801e8c2a960
```

### Indian Thali WED — weights only

- Genuine ±1 g weights for 41 Indian dishes — the only public Indian weighed set found.
- Its calorie labels are compiled from consumer apps (ClearCals, MyNetDiary, Nutritionix, SnapCalorie, FatSecret, Slurrp, SitaraFoods) and scored against the same table; **circular**.
- Dataset license is unstated; README shows MIT but there is no `LICENSE` file, and the clarifying issue was unanswered as of 2026-12-06. Treat as **all rights reserved** until written permission.
- Use: per-dish **weight** MAE, portion regression. Re-derive calories with a documented table if needed, and label it “weight-driven calorie estimate.”
- Access was broken on 2026-12-06 (host did not resolve). Use the archived project page and contact the authors.

### ACETADA — independent external validity

- 806 real meals, before + after smartphone images, 152 adults; foods weighed to **0.1 g**, dietitian-verified, nutrition from **AUSNUT 2011–13**.
- This is the cleanest independent nutrition check we found: it is not USDA-derived, and it has real phone photos and leftovers.
- **CC BY-NC 4.0**; 4.94 GB direct download. Report served-mass and consumed-mass metrics separately (the before image is an upper bound on intake).
- Australian menu, so still not Indian; use it to test whether the method generalizes across composition tables and real photos.

### VLM Food Benchmark — clean small smoke set

- 200 images, 870 weighed items, 314 descriptions; Italian canteen/home food; no calories.
- Directly downloadable, CC BY 4.0, 19.7 MB, with model outputs/baselines.
- Good for “does item-level weight regression work at all?”; too small and not Indian for a headline metric.

---

## 1b. Global-first run order

1. **Half-day correctness pass (89 MB):** Nutrition5k metadata + first 100 depth-test dishes; verify loader, mass sums, energy sums, and official metric script. No model calls.
2. **Primary benchmark (3.18 GB):** all overhead RGB-D dishes; official depth split (2,758 train / 507 test); report calorie/mass/macro MAE/MAPE with 95% CIs, plus a cleaned-test variant excluding the known corrupt dishes.
3. **External validity (4.94 GB):** ACETADA; report served vs consumed separately.
4. **Cross-cuisine (26.2 GB, login):** DFood-TJ F-Nutr; patient-disjoint split.
5. **Weight-only smoke (19.7 MB):** VLM Food Benchmark; isolate portion error from composition error.
6. **Indian product claim:** only the private weighed 30–50 meal set supports it.

Do not start with the 194 GB tar. Do not mix NC datasets into commercial redistribution.

---

## 2. What we will not use for calorie claims

| Dataset | Why not |
|---|---|
| **WED calorie labels** | Derived from an undocumented consumer-app table and scored against itself; license unresolved |
| **Khana / KhanaKhazana** | Indian recognition only; no weights/nutrition; dataset license unstated |
| **IndianFoodNet / IndianFood10/61 / Kaggle Indian sets** | Classification/detection; scraped images; no reliable redistribution rights |
| **MetaFood3D** | Single 3D objects, not meals; CC BY-NC 4.0; request gate |
| **SimpleFood45** | Lab single items/pairs; CC BY-NC-ND; no Indian; smoke only |
| **SNAPMe** | Self-reported ASA24 records, not weighed; realism check only |
| **UNIMIB2016** | Segmentation/recognition only; no weights/nutrition; image zip 404 on 2026-12-06 |
| **Foodkit / VolE** | 21 single objects, volume/mass only, no nutrition, no data license |
| **ECUSTFD** | 19 single foods, coarse energy, no explicit data license |
| **RecipeDB / Recipe1M+** | Recipe-level estimates, no weighed portions; NC/SA or research access |
| **INDB / IFCT public redistribution** | NIN copyright; private/personal use only |
| **Nutrition5k HF/Kaggle mirrors** | Unofficial; subset/resized/re-derived; use official GCS |
| **“foodvision-bench”** | Unverified repo claiming South Asian weighed meals; no DOI/authors/peer review |

---

## 2b. Global composition tables

| Table | Coverage | License | Use |
|---|---|---|---|
| **USDA FDC / FNDDS 2021–23** | US; 5,432 foods, 22,193 portions | **CC0 1.0** | Default lookup; attribution requested |
| **Canada CNF 2026** | ~6,000 foods | OGL–Canada | Cross-table check; attribution |
| **UK CoFID** | ~3,000 foods | OGL v3.0 | Cross-table check; attribution |
| **France Ciqual 2020** | ~3,000 foods | Licence Ouverte / Etalab | Cross-table check; attribution |
| **Australia AFCD R3** | 1,588 foods | CC BY 3.0 AU vs CC BY-SA DUA conflict | Treat as share-alike; read DUA |
| **Japan FCT 2020/2023** | 2,478 foods | Free use with citation; no CC deed | Verify before redistribution |
| **China FCT** | ~4,700 entries | Copyrighted book | Do not scrape/redistribute |
| **FAO/INFOODS** | Regional tables | Mostly non-commercial | Check each cover page |
| **India INDB / IFCT** | Indian foods | Private/personal use only | Never commit |

**Circularity check:** Nutrition5k and SimpleFood45 use USDA-lineage labels (not independent if inference also uses USDA). ACETADA (AUSNUT), DFood-TJ (Mint Health), and NutritionVerse-Real (Canada CNF) give independent-table checks. Do not report a “calorie accuracy” number without saying which table produced the ground truth.

---

## 3. Licensing rules

- Public repo: **code + USDA-derived/curated public data only**.
- Private: `data/private/` (gitignored) for INDB/IFCT, WED, owner photos, gold set.
- Do not vendor WED/Khana/MetaFood3D/RecipeDB/INDB/IFCT values or images.
- Record URL, DOI, license, access date, and whether used privately or shipped for every external dataset.
- Nutrition5k CC BY 4.0 requires attribution and indication of changes if redistributed; we will cite/link, not vendor 194 GB.
- This is research, not legal advice; get written permission for anything beyond the clear cases.

---

## 4. The actual golden set

Public data cannot answer “how accurate is GramLens on *my* home-cooked Indian meals?” Only a private weighed set can.

Minimum viable protocol (full detail in `docs/DATASET.md`):

1. **30–50 meals**, 4–7 components each, 15–20 dish families, 2+ repetitions.
2. Weigh served grams and leftovers on a 1 g scale; weigh added oil/ghee explicitly.
3. Weigh raw ingredients + cooked yield for home recipes; compute per-100 g of the cooked dish.
4. Compute ground truth twice: **USDA FDC** and **IFCT 2017** (private). Evaluate against the table *not* used at inference; report the spread.
5. Freeze a 10-meal held-out split before tuning.
6. Report “calorie MAPE vs weighed components × [table], n=…”, with 95% bootstrap CI — never a bare accuracy %.
7. Keep photos private, EXIF-stripped in derived copies; 10% of meals restaurant/dhaba, 90% home.

Until that exists, the product may say “estimates with ranges,” not “validated Indian calorie accuracy.”

---

## 5. Current private visual set

The owner’s 29 photos are a **visual sample set**, not gold:

- 17 meal sessions; 9 with a single served portion, 7 tagged clean home-cooked single portions.
- Used for dish ID, multi-angle behavior, UI smoke, and failure taxonomy.
- Not used for calorie MAPE/MAE; portions are estimated, not weighed.
- Privacy-cropped; receipts/feet/legs removed, residual-person images marked `third_party_ok=false`.
- Manifest: `data/private/visual_samples/manifest.json` (gitignored), checked by `scripts/check_repo.py`.

---

## 6. Sources

Primary sources are listed in the research reports:

- `/tmp/opencode/gramlens_samples/dataset_research_global.md` (376 lines, 41 citations)
- `/tmp/opencode/gramlens_samples/dataset_research_india.md` (383 lines, 27 citations)

Key links:

- Nutrition5k: <https://github.com/google-research-datasets/Nutrition5k> · <https://arxiv.org/abs/2103.03375> · <https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset.tar.gz>
- Indian Thali: <https://github.com/yasharora102/Indian_Thali_ICVGIP2025> · archived project page <https://web.archive.org/web/20260814123421/https://cvit.iiit.ac.in/research/projects/cvit-projects/indian_thali>
- VLM Food Benchmark: <https://github.com/Metabolic-Intelligence-Lab/vlm-food-benchmark> · <https://doi.org/10.3390/nu18213582>
- USDA FDC: <https://fdc.nal.usda.gov/>
- DFood-TJ (fallback mixed-meal benchmark): <https://doi.org/10.57760/sciencedb.28012> · <https://doi.org/10.1038/s41597-026-07334-9>
- MetaFood3D: <https://arxiv.org/abs/2409.01966>
