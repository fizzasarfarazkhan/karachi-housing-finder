"""Automated pytest verification for the Karachi Housing Finder take-home exercise."""

import sys
from pathlib import Path
import pandas as pd

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

from housing_service import (
    find_similar_homes,
    query_all_listings,
    query_area_summary,
    query_empty_areas,
    run_housing_etl,
)

RAW_DIR = APP_DIR / "data" / "raw"


def test_etl_cleans_and_is_repeatable(tmp_path: Path) -> None:
    areas_df = pd.read_csv(RAW_DIR / "areas.csv")
    raw_listings_df = pd.read_csv(RAW_DIR / "listings_raw.csv")
    db_path = tmp_path / "karachi_housing.db"

    # Run twice to confirm repeatability (idempotency)
    clean1, report1 = run_housing_etl(areas_df, raw_listings_df, db_path)
    clean2, report2 = run_housing_etl(areas_df, raw_listings_df, db_path)

    assert len(clean1) == 20
    assert len(clean2) == 20
    assert report1["duplicates_removed"] == 1
    assert report1["negative_prices_dropped"] == 1
    assert report1["outlier_prices_dropped"] == 1
    assert report1["missing_year_built_kept"] == 4
    assert report1 == report2
    assert (tmp_path / "quality_report.json").exists()


def test_sql_joins_and_having(tmp_path: Path) -> None:
    areas_df = pd.read_csv(RAW_DIR / "areas.csv")
    raw_listings_df = pd.read_csv(RAW_DIR / "listings_raw.csv")
    db_path = tmp_path / "karachi_housing.db"
    run_housing_etl(areas_df, raw_listings_df, db_path)

    all_listings = query_all_listings(db_path)
    assert len(all_listings) == 20

    summary = query_area_summary(db_path, min_listings=4)
    assert len(summary) == 5

    empty_areas = query_empty_areas(db_path)
    assert empty_areas["area_name"].tolist() == ["Bahria Town"]


def test_similar_homes_matcher(tmp_path: Path) -> None:
    areas_df = pd.read_csv(RAW_DIR / "areas.csv")
    raw_listings_df = pd.read_csv(RAW_DIR / "listings_raw.csv")
    db_path = tmp_path / "karachi_housing.db"
    run_housing_etl(areas_df, raw_listings_df, db_path)

    all_listings = query_all_listings(db_path)
    matches = find_similar_homes(all_listings, target_bedrooms=3, target_sqft=1800, target_price_crore=3.8, top_n=3)

    assert len(matches) == 3
    # Closest homes to (3 bed, 1800 sqft, 3.8 Cr) should be H108 (3, 1750, 3.9) and H109 (3, 1800, 3.6)
    assert set(matches["listing_id"].head(2)) == {"H108", "H109"}
    assert matches["match_pct"].iloc[0] >= 95.0
