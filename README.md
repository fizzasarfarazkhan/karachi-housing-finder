# Take-Home Exercise: Karachi Housing Finder (Week 2 Portfolio Project)

## Problem Statement
> A Karachi property portal receives raw housing listings (`data/raw/listings_raw.csv`) with inconsistent neighborhood spellings (`" dha phase 6 "`, `"DHA-6"`, `"gulshan"`), a duplicate listing (`H101`), broken prices (`-2.5` Cr and a `999.0` Cr typo), and blank `year_built` fields.
>
> Homebuyers want a clean web app where they can pick their preferred **Bedrooms, Sq Ft, and Budget (PKR Crore)** and instantly see the closest matching homes, compare honest neighborhood and bedroom price charts, and inspect which neighborhoods currently have zero listings.

---

## Data Dictionary (`data/raw/` — Keep Untouched!)
- **`areas.csv` (6 rows):** `area_id`, `area_name`, `zone` (includes `A06 Bahria Town`, which intentionally has **0** listings).
- **`listings_raw.csv` (23 rows -> 20 clean homes):** `listing_id`, `title`, `area_raw` (messy casing/spaces/aliases), `bedrooms`, `baths`, `sqft`, `price_crore` (contains `-2.5` and `999.0`), `year_built` (4 blank cells — optional, do **NOT** drop!).

---

## Step-by-Step Build Order

### Task 1: Repeatable ETL Pipeline (`housing_service.py` -> `run_housing_etl`)
1. Remove exact duplicate `listing_id` rows (`1` duplicate `H101`).
2. Clean `area_raw` using `.str.strip().str.lower().map(AREA_MAP)` and attach `area_id` from `areas_df`.
3. Drop impossible negative/zero prices (`price_crore <= 0`) and extreme outliers above `Q3 + 1.5 * IQR` (`999.0` Cr).
4. **Avoid silent data loss:** keep all 4 rows with blank `year_built` (do NOT call blind `clean.dropna()`).
5. Save clean `areas` and `listings` tables into `data/cleaned/karachi_housing.db` with `if_exists="replace"`, and write `data/cleaned/quality_report.json`.

### Task 2: SQLite Joins & `HAVING` (`housing_service.py`)
1. `query_all_listings(db_path)`: `INNER JOIN listings` + `areas` on `area_id`.
2. `query_area_summary(db_path, min_listings)`: `INNER JOIN` + `GROUP BY a.area_name, a.zone` + parameterized `HAVING COUNT(l.listing_id) >= ?`.
3. `query_empty_areas(db_path)`: `LEFT JOIN` + `WHERE l.listing_id IS NULL` (must return `Bahria Town`).

### Task 3: Closest Home Matcher (`housing_service.py` -> `find_similar_homes`)
1. Min-max scale `[bedrooms, sqft, price_crore]` onto a `0.0` to `1.0` ruler so Sq Ft (`1800`) does not drown out Bedrooms (`3`).
2. Scale the buyer's target `[target_bedrooms, target_sqft, target_price_crore]` using the exact same `col_min` and `safe_span`.
3. Compute **Euclidean distance** (`np.linalg.norm(home_vec - target_vec)`), convert to a `0..100%` `match_pct`, and return the Top `top_n` closest homes.
   - *Why Euclidean distance instead of cosine similarity here?* Cosine ignores size/scale, so a `2 bed, 1000 sqft, 1.5 Cr` flat and a `4 bed, 2000 sqft, 3.0 Cr` house would score 100% identical!

### Task 4: Honest Charts & "How to Read" Captions (`app.py`)
1. Add **Bar Chart 1** (Median Price by Neighborhood, y-axis starting at `0`, value labels on bars).
2. Add **Bar Chart 2** (Median Price by Bedrooms: `2 Bed`, `3 Bed`, `4 Bed`, `5 Bed`, y-axis starting at `0`).
3. Add **Scatter Plot 3** (`sqft` vs `price_crore`, colored by `area_name`, legend titled `"Neighborhood"`).
4. Add a short plain-English **"How to read"** explanation below every chart.

---

## Quick Start & Verification
```bash
# 1. Activate your Week 2 virtual environment
source week2/.venv/bin/activate

# 2. Run automated tests (all 3 should turn green once Tasks 1-3 are complete!)
pytest -v week2/day2/04_takehome_karachi_housing/tests/test_housing.py

# 3. Launch your Streamlit app
streamlit run week2/day2/04_takehome_karachi_housing/app.py
```

## Optional Stretch Ideas (For Your GitHub Portfolio)
- Add a **Price per Sq Ft** derived column (`price_crore * 10_000_000 / sqft`) to the comparison table.
- Reuse this exact cleaned SQLite database next weekend in **Module 3** to train a Linear Regression model predicting Karachi home prices!
