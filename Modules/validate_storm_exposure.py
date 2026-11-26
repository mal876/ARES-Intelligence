
from pathlib import Path
import pandas as pd

FILE = Path("Data/processed/ares_storm_exposure_results.csv")


def main():
    if not FILE.exists():
        print("Exposure results file not found.")
        return

    df = pd.read_csv(FILE)

    print("\nARES STORM EXPOSURE VALIDATION")
    print("=" * 60)

    print(f"Total rows: {len(df):,}")
    print(f"Facilities: {df['ares_asset_id'].nunique()}")
    print(f"Storms: {df['storm_id'].nunique()}")

    print("\nMISSING VALUES")
    print("-" * 60)

    for column in [
        "closest_approach_km",
        "closest_approach_time_utc",
        "wind_at_closest_approach_kt",
        "max_wind_within_50km_kt",
        "max_wind_within_100km_kt",
        "max_wind_within_250km_kt",
    ]:
        if column in df.columns:
            print(f"{column}: {df[column].isna().sum():,}")

    print("\nDISTANCE CHECKS")
    print("-" * 60)
    print("Negative distances:", (df["closest_approach_km"] < 0).sum())
    print("Distances over 2,000 km:",
          (df["closest_approach_km"] > 2000).sum())

    print("\nWIND CHECKS")
    print("-" * 60)
    wind = df["wind_at_closest_approach_kt"]
    print("Negative wind values:", (wind < 0).sum())
    print("Maximum wind (kt):", wind.max())
    print("Median wind (kt):", wind.median())

    print("\nCLOSEST APPROACH SUMMARY")
    print("-" * 60)
    print(df["closest_approach_km"].describe().round(2))

    print("\nTOP 10 CLOSEST FACILITY-STORM PAIRS")
    print("-" * 60)

    columns = [
        "facility_name",
        "storm_id",
        "closest_approach_km",
        "wind_at_closest_approach_kt",
        "closest_approach_time_utc",
    ]

    print(
        df.nsmallest(10, "closest_approach_km")[columns]
        .to_string(index=False)
    )

    print("\nVALIDATION COMPLETE")


if __name__ == "__main__":
    main()
