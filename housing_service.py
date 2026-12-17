
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


AREA_MAP = {
    "dha phase 6": "DHA Phase 6",
    "dha-6": "DHA Phase 6",
    "clifton": "Clifton",
    "pechs": "PECHS",
    "gulshan-e-iqbal": "Gulshan-e-Iqbal",
    "gulshan": "Gulshan-e-Iqbal",
    "north nazimabad": "North Nazimabad",
    "bahria town": "Bahria Town",
}

MATCH_FEATURE_COLS = ["bedrooms", "sqft", "price_crore"]


def run_housing_etl(areas_df, raw_listings_df, db_path):
    """Clean raw housing data, save it to SQLite, and create a quality report."""

    clean_df = raw_listings_df.copy()

    report = {
        "raw_listings": int(len(clean_df))
    }

    # 1. Remove duplicate listings.
    before = len(clean_df)
    clean_df = clean_df.drop_duplicates(
        subset=["listing_id"]
    ).copy()

    report["duplicates_removed"] = int(before - len(clean_df))

    # 2. Standardize neighborhood names.
    clean_df["area_name"] = (
        clean_df["area_raw"]
        .astype(str)
        .str.strip()
        .str.lower()
        .map(AREA_MAP)
    )

    # Match standardized neighborhood names with area IDs.
    area_lookup = dict(
        zip(areas_df["area_name"], areas_df["area_id"])
    )

    clean_df["area_id"] = clean_df["area_name"].map(area_lookup)

    # 3. Remove zero or negative prices.
    before = len(clean_df)

    clean_df = clean_df.loc[
        clean_df["price_crore"] > 0
    ].copy()

    report["negative_prices_dropped"] = int(before - len(clean_df))

    # 4. Remove price outliers using the IQR method.
    q1 = clean_df["price_crore"].quantile(0.25)
    q3 = clean_df["price_crore"].quantile(0.75)

    iqr = q3 - q1
    upper_limit = q3 + (1.5 * iqr)

    before = len(clean_df)

    clean_df = clean_df.loc[
        clean_df["price_crore"] <= upper_limit
    ].copy()

    report["outlier_prices_dropped"] = int(before - len(clean_df))

    # 5. Keep missing year_built values.
    report["missing_year_built_kept"] = int(
        clean_df["year_built"].isna().sum()
    )

    # 6. Keep only the required columns.
    columns = [
        "listing_id",
        "title",
        "area_id",
        "area_name",
        "bedrooms",
        "baths",
        "sqft",
        "price_crore",
        "year_built",
    ]

    clean_df = clean_df[columns].copy()

    report["clean_listings"] = int(len(clean_df))

    # 7. Save cleaned data to SQLite.
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as connection:
        areas_df.to_sql(
            "areas",
            connection,
            if_exists="replace",
            index=False,
        )

        clean_df.to_sql(
            "listings",
            connection,
            if_exists="replace",
            index=False,
        )

    # 8. Save the data quality report.
    report_path = db_path.parent / "quality_report.json"

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    return clean_df, report


def query_all_listings(db_path):
    """Return all cleaned listings with their neighborhood details."""

    query = """
        SELECT
            l.listing_id,
            l.title,
            a.area_name,
            a.zone,
            l.bedrooms,
            l.baths,
            l.sqft,
            l.price_crore,
            l.year_built
        FROM listings AS l
        INNER JOIN areas AS a
            ON l.area_id = a.area_id
        ORDER BY l.listing_id ASC
    """

    with sqlite3.connect(db_path) as connection:
        result = pd.read_sql_query(query, connection)

    return result


def query_area_summary(db_path, min_listings=1):
    """Return neighborhood statistics for areas meeting the minimum count."""

    query = """
        SELECT
            a.area_name,
            a.zone,
            COUNT(l.listing_id) AS listing_count,
            ROUND(AVG(l.price_crore), 2) AS avg_price_crore,
            ROUND(AVG(l.sqft), 0) AS avg_sqft
        FROM listings AS l
        INNER JOIN areas AS a
            ON l.area_id = a.area_id
        GROUP BY a.area_name, a.zone
        HAVING COUNT(l.listing_id) >= ?
        ORDER BY avg_price_crore DESC
    """

    with sqlite3.connect(db_path) as connection:
        result = pd.read_sql_query(
            query,
            connection,
            params=(min_listings,),
        )

    return result


def query_empty_areas(db_path):
    """Return neighborhoods that have no listings."""

    query = """
        SELECT
            a.area_id,
            a.area_name,
            a.zone
        FROM areas AS a
        LEFT JOIN listings AS l
            ON a.area_id = l.area_id
        WHERE l.listing_id IS NULL
        ORDER BY a.area_name ASC
    """

    with sqlite3.connect(db_path) as connection:
        result = pd.read_sql_query(query, connection)

    return result


def find_similar_homes(
    listings_df,
    target_bedrooms,
    target_sqft,
    target_price_crore,
    top_n=5,
):
    """Find homes closest to the buyer's requirements using Euclidean distance."""

    result = listings_df.copy()

    if result.empty:
        result["match_pct"] = pd.Series(dtype=float)
        return result

    # Convert the three matching features into a NumPy matrix.
    feature_matrix = result[MATCH_FEATURE_COLS].to_numpy(dtype=float)

    # Create the buyer's target values in the same order.
    target = np.array(
        [target_bedrooms, target_sqft, target_price_crore],
        dtype=float,
    )

    # Find minimum and maximum values for each feature.
    minimum = feature_matrix.min(axis=0)
    maximum = feature_matrix.max(axis=0)

    # Avoid division by zero when a feature has the same value everywhere.
    span = maximum - minimum
    span[span == 0] = 1.0

    # Scale listings and buyer target using the same minimum and span.
    scaled_matrix = (feature_matrix - minimum) / span
    scaled_target = (target - minimum) / span

    # Calculate Euclidean distance.
    distances = np.linalg.norm(
        scaled_matrix - scaled_target,
        axis=1,
    )

    # Convert distance into a percentage score between 0 and 100.
    max_distance = np.sqrt(len(MATCH_FEATURE_COLS))

    match_scores = np.maximum(
        0,
        1 - distances / max_distance,
    ) * 100

    result["match_pct"] = np.round(match_scores, 1)

    # Return the closest matches first.
    result = result.sort_values(
        by="match_pct",
        ascending=False,
    )

    return result.head(top_n).reset_index(drop=True)
