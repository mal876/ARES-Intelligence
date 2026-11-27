
from pathlib import Path
import pandas as pd

INPUT_FILE = Path(
    "Data/processed/ares_storm_exposure_results.csv"
)

OUTPUT_FILE = Path(
    "Data/processed/ares_facility_storm_summary.csv"
)


def main():
    if not INPUT_FILE.exists():
        print(f"Input file not found: {INPUT_FILE}")
        return

    df = pd.read_csv(INPUT_FILE)

    required = {
        "ares_asset_id",
        "facility_name",
        "storm_id",
        "closest_approach_km",
        "closest_approach_time_utc",
        "wind_at_closest_approach_kt",
    }

    missing = required - set(df.columns)

    if missing:
        print("Missing required columns:")
        print(", ".join(sorted(missing)))
        return

    summary_rows = []

    for asset_id, group in df.groupby("ares_asset_id"):
        group = group.copy()

        closest_row = group.loc[
            group["closest_approach_km"].idxmin()
        ]

        closest_km = float(
            closest_row["closest_approach_km"]
        )

        if closest_km <= 50:
            proximity = "Very close historical track"
        elif closest_km <= 100:
            proximity = "Close historical track"
        elif closest_km <= 250:
            proximity = "Regional historical track"
        else:
            proximity = "No track within 250 km"

        row = {
            "ares_asset_id": asset_id,
            "facility_name": group["facility_name"].iloc[0],
            "sector": group["sector"].iloc[0],
            "parish": group["parish"].iloc[0],
            "historical_storm_count": group["storm_id"].nunique(),
            "closest_storm_id": closest_row["storm_id"],
            "closest_approach_km": closest_km,
            "closest_approach_time_utc":
                closest_row["closest_approach_time_utc"],
            "wind_at_closest_approach_kt":
                closest_row["wind_at_closest_approach_kt"],
            "historical_track_proximity": proximity,
        }

        for radius in [50, 100, 250]:
            within = group[
                group["closest_approach_km"] <= radius
            ]

            row[f"storms_within_{radius}km"] = (
                within["storm_id"].nunique()
            )

            wind_column = (
                f"max_wind_within_{radius}km_kt"
            )

            if wind_column in group.columns:
                winds = pd.to_numeric(
                    within[wind_column],
                    errors="coerce"
                ).dropna()

                row[f"max_track_wind_within_{radius}km_kt"] = (
                    winds.max() if not winds.empty else None
                )

        summary_rows.append(row)

    summary = pd.DataFrame(summary_rows)

    summary = summary.sort_values(
        "closest_approach_km"
    )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    summary.to_csv(OUTPUT_FILE, index=False)

    print("\nARES FACILITY STORM EXPOSURE SUMMARY")
    print("=" * 65)
    print(f"Facilities summarized: {len(summary)}")
    print(f"Output: {OUTPUT_FILE}")

    print("\nSTORMS WITHIN HISTORICAL DISTANCE BANDS")
    print("-" * 65)

    for radius in [50, 100, 250]:
        column = f"storms_within_{radius}km"

        print(
            f"Facilities with at least one storm within "
            f"{radius} km: "
            f"{(summary[column] > 0).sum()}"
        )

    print("\nCLOSEST HISTORICAL TRACKS")
    print("-" * 65)

    print(
        summary[
            [
                "facility_name",
                "closest_storm_id",
                "closest_approach_km",
                "storms_within_50km",
                "storms_within_100km",
                "storms_within_250km",
                "historical_track_proximity",
            ]
        ].head(15).to_string(index=False)
    )


if __name__ == "__main__":
    main()
