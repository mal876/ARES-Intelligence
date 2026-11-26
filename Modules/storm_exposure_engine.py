
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


DB_PATH = Path("Data/processed/ares_environmental.db")
OUTPUT_DIR = Path("Data/processed")
OUTPUT_FILE = OUTPUT_DIR / "ares_storm_exposure_results.csv"

EARTH_RADIUS_KM = 6371.0

DISTANCE_THRESHOLDS_KM = [50, 100, 250]


def haversine_km(lat1, lon1, lat2, lon2):
    """Calculate great-circle distances in kilometres."""
    lat1 = np.radians(lat1)
    lon1 = np.radians(lon1)
    lat2 = np.radians(lat2)
    lon2 = np.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        np.sin(dlat / 2) ** 2
        + np.cos(lat1) * np.cos(lat2)
        * np.sin(dlon / 2) ** 2
    )

    return 2 * EARTH_RADIUS_KM * np.arcsin(
        np.sqrt(np.clip(a, 0, 1))
    )


def load_data():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    connection = sqlite3.connect(
        f"file:{DB_PATH.resolve().as_posix()}?mode=ro",
        uri=True
    )

    try:
        facilities = pd.read_sql_query("""
            SELECT
                ares_asset_id,
                facility_name,
                sector,
                facility_type,
                parish,
                latitude,
                longitude
            FROM master_assets
            WHERE latitude IS NOT NULL
              AND longitude IS NOT NULL
        """, connection)

        tracks = pd.read_sql_query("""
            SELECT
                storm_id,
                observation_time_utc,
                latitude,
                longitude,
                maximum_sustained_wind_kt
            FROM storm_track_points
            WHERE latitude IS NOT NULL
              AND longitude IS NOT NULL
        """, connection)

    finally:
        connection.close()

    return facilities, tracks


def analyse_facility(facility, tracks):
    distances = haversine_km(
        float(facility.latitude),
        float(facility.longitude),
        tracks["latitude"].to_numpy(dtype=float),
        tracks["longitude"].to_numpy(dtype=float)
    )

    working = tracks.copy()
    working["distance_km"] = distances

    results = []

    for storm_id, group in working.groupby("storm_id", sort=False):
        closest_index = group["distance_km"].idxmin()
        closest = group.loc[closest_index]

        record = {
            "ares_asset_id": facility.ares_asset_id,
            "facility_name": facility.facility_name,
            "sector": facility.sector,
            "facility_type": facility.facility_type,
            "parish": facility.parish,
            "storm_id": storm_id,
            "closest_approach_km": round(
                float(closest["distance_km"]), 2
            ),
            "closest_approach_time_utc":
                closest["observation_time_utc"],
            "wind_at_closest_approach_kt":
                closest["maximum_sustained_wind_kt"],
        }

        for threshold in DISTANCE_THRESHOLDS_KM:
            nearby = group[
                group["distance_km"] <= threshold
            ]

            record[f"track_points_within_{threshold}km"] = len(nearby)

            if nearby.empty:
                record[f"max_wind_within_{threshold}km_kt"] = np.nan
            else:
                record[f"max_wind_within_{threshold}km_kt"] = (
                    nearby["maximum_sustained_wind_kt"].max()
                )

        results.append(record)

    return results


def main():
    print("\nARES STORM EXPOSURE ENGINE v1")
    print("=" * 65)

    facilities, tracks = load_data()

    print(f"Facilities with coordinates: {len(facilities)}")
    print(f"Storm track points: {len(tracks)}")
    print(f"Unique storms: {tracks['storm_id'].nunique()}")

    if facilities.empty or tracks.empty:
        print("No usable facility or storm-track records found.")
        return

    all_results = []

    for number, facility in enumerate(
        facilities.itertuples(index=False), start=1
    ):
        print(
            f"Processing {number}/{len(facilities)}: "
            f"{facility.facility_name}"
        )

        all_results.extend(
            analyse_facility(facility, tracks)
        )

    results = pd.DataFrame(all_results)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results.to_csv(OUTPUT_FILE, index=False)

    print("\nPROCESSING COMPLETE")
    print("=" * 65)
    print(f"Facility-storm results: {len(results)}")
    print(f"Output: {OUTPUT_FILE}")

    print("\nCLOSEST HISTORICAL STORM APPROACHES")
    print("-" * 65)

    closest = (
        results.sort_values("closest_approach_km")
        .groupby(
            ["ares_asset_id", "facility_name"],
            as_index=False
        )
        .first()
        .sort_values("closest_approach_km")
        .head(15)
    )

    print(
        closest[
            [
                "facility_name",
                "storm_id",
                "closest_approach_km",
                "wind_at_closest_approach_kt",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
