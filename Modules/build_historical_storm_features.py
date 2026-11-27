
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    ROOT / "Data" / "processed"
    / "ares_facility_storm_summary.csv"
)

OUTPUT_FILE = (
    ROOT / "Data" / "processed"
    / "ares_historical_storm_features.csv"
)

REQUIRED_COLUMNS = [
    "ares_asset_id",
    "facility_name",
    "sector",
    "parish",
    "historical_storm_count",
    "closest_storm_id",
    "closest_approach_km",
    "closest_approach_time_utc",
    "wind_at_closest_approach_kt",
    "historical_track_proximity",
    "storms_within_50km",
    "max_track_wind_within_50km_kt",
    "storms_within_100km",
    "max_track_wind_within_100km_kt",
    "storms_within_250km",
    "max_track_wind_within_250km_kt",
]

# Keep every required input column in the feature dataset.
FEATURE_COLUMNS = REQUIRED_COLUMNS.copy()

NUMERIC_COLUMNS = [
    "historical_storm_count",
    "closest_approach_km",
    "wind_at_closest_approach_kt",
    "storms_within_50km",
    "max_track_wind_within_50km_kt",
    "storms_within_100km",
    "max_track_wind_within_100km_kt",
    "storms_within_250km",
    "max_track_wind_within_250km_kt",
]

COUNT_COLUMNS = [
    "historical_storm_count",
    "storms_within_50km",
    "storms_within_100km",
    "storms_within_250km",
]

WIND_COLUMNS = [
    "wind_at_closest_approach_kt",
    "max_track_wind_within_50km_kt",
    "max_track_wind_within_100km_kt",
    "max_track_wind_within_250km_kt",
]


def main():
    print("\nARES HISTORICAL STORM EXPOSURE MODEL")
    print("=" * 65)

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input summary not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    missing = [
        col for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Input summary is missing columns: {missing}"
        )

    features = df[FEATURE_COLUMNS].copy()

    for col in NUMERIC_COLUMNS:
        features[col] = pd.to_numeric(
            features[col],
            errors="coerce"
        )

    # Evidence availability indicators.
    features["has_closest_approach"] = (
        features["closest_approach_km"].notna()
    )

    features["has_closest_approach_wind"] = (
        features["wind_at_closest_approach_kt"].notna()
    )

    features["has_50km_wind_evidence"] = (
        features["max_track_wind_within_50km_kt"].notna()
    )

    features["has_100km_wind_evidence"] = (
        features["max_track_wind_within_100km_kt"].notna()
    )

    features["has_250km_wind_evidence"] = (
        features["max_track_wind_within_250km_kt"].notna()
    )

    # Check whether the 250 km wind field has any variation.
    regional_wind_unique = (
        features["max_track_wind_within_250km_kt"]
        .nunique(dropna=True)
    )

    features["regional_250km_wind_is_saturated"] = (
        regional_wind_unique <= 1
    )

    # Identity checks.
    missing_asset_ids = int(
        features["ares_asset_id"].isna().sum()
    )

    duplicate_asset_rows = int(
        features["ares_asset_id"].duplicated(
            keep=False
        ).sum()
    )

    # Numerical integrity checks.
    negative_counts = {
        col: int((features[col].dropna() < 0).sum())
        for col in COUNT_COLUMNS
    }

    negative_winds = {
        col: int((features[col].dropna() < 0).sum())
        for col in WIND_COLUMNS
    }

    negative_distances = int(
        (features["closest_approach_km"].dropna() < 0).sum()
    )

    # Data status is a coverage label, not a risk classification.
    features["storm_exposure_data_status"] = "Available"

    features.loc[
        features["closest_approach_km"].isna(),
        "storm_exposure_data_status"
    ] = "Incomplete"

    # Save feature dataset.
    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    features.to_csv(
        OUTPUT_FILE,
        index=False
    )

    # Diagnostic report.
    print(f"Input records: {len(df)}")
    print(f"Feature records: {len(features)}")
    print(
        "Unique asset IDs:",
        features["ares_asset_id"].nunique()
    )
    print("Missing asset IDs:", missing_asset_ids)
    print("Duplicate asset ID rows:", duplicate_asset_rows)
    print("Negative distances:", negative_distances)

    print("\nNEGATIVE COUNT CHECKS")
    for col, count in negative_counts.items():
        print(f"{col}: {count}")

    print("\nNEGATIVE WIND CHECKS")
    for col, count in negative_winds.items():
        print(f"{col}: {count}")

    print("\nFEATURE COVERAGE")
    for col in NUMERIC_COLUMNS:
        available = int(features[col].notna().sum())
        print(f"{col}: {available}/{len(features)}")

    print("\n250 KM WIND FIELD")
    print("Distinct values:", regional_wind_unique)
    print(
        "Saturated:",
        bool(
            features[
                "regional_250km_wind_is_saturated"
            ].all()
        )
    )

    print("\nOUTPUT")
    print(OUTPUT_FILE.relative_to(ROOT))

    print("\nHistorical storm feature build complete.")


if __name__ == "__main__":
    main()
