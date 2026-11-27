
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    ROOT
    / "Data"
    / "processed"
    / "ares_facility_storm_summary.csv"
)

if not INPUT_FILE.exists():
    raise FileNotFoundError(
        f"Exposure summary not found: {INPUT_FILE}"
    )

df = pd.read_csv(INPUT_FILE)

required_columns = [
    "facility_name",
    "closest_approach_km",
    "wind_at_closest_approach_kt",
    "storms_within_50km",
    "max_track_wind_within_50km_kt",
    "storms_within_100km",
    "max_track_wind_within_100km_kt",
    "storms_within_250km",
    "max_track_wind_within_250km_kt",
]

missing = [
    column
    for column in required_columns
    if column not in df.columns
]

if missing:
    raise ValueError(
        f"Missing required columns: {missing}"
    )


def print_ranking(
    metric,
    title,
    ascending=False,
    limit=15,
):
    if metric not in df.columns:
        print(f"\nSkipping {metric}: column not found.")
        return

    ranked = df.sort_values(
        metric,
        ascending=ascending,
        na_position="last",
    )

    display_columns = [
        "facility_name",
        metric,
    ]

    if metric != "closest_approach_km":
        display_columns.append(
            "closest_approach_km"
        )

    print("\n" + "=" * 75)
    print(title)
    print("=" * 75)

    print(
        ranked[display_columns]
        .head(limit)
        .to_string(index=False)
    )


print("\nARES HISTORICAL STORM EXPOSURE RANKINGS")
print("=" * 75)
print(f"Facilities: {len(df)}")

# Storm-track counts by distance band
print_ranking(
    "storms_within_50km",
    "TOP FACILITIES BY STORMS WITHIN 50 KM",
)

print_ranking(
    "storms_within_100km",
    "TOP FACILITIES BY STORMS WITHIN 100 KM",
)

print_ranking(
    "storms_within_250km",
    "TOP FACILITIES BY STORMS WITHIN 250 KM",
)

# Maximum recorded track wind within each band
print_ranking(
    "max_track_wind_within_50km_kt",
    "HIGHEST TRACK WIND WITHIN 50 KM (KT)",
)

print_ranking(
    "max_track_wind_within_100km_kt",
    "HIGHEST TRACK WIND WITHIN 100 KM (KT)",
)

print_ranking(
    "max_track_wind_within_250km_kt",
    "HIGHEST TRACK WIND WITHIN 250 KM (KT)",
)

# Closest track approach
print_ranking(
    "closest_approach_km",
    "CLOSEST HISTORICAL TRACK APPROACHES",
    ascending=True,
)

# Wind at the closest track approach
print_ranking(
    "wind_at_closest_approach_kt",
    "HIGHEST WIND AT CLOSEST TRACK APPROACH (KT)",
)

# Summary distributions
print("\n" + "=" * 75)
print("EXPOSURE INDICATOR DISTRIBUTIONS")
print("=" * 75)

metrics = [
    "storms_within_50km",
    "storms_within_100km",
    "storms_within_250km",
    "max_track_wind_within_50km_kt",
    "max_track_wind_within_100km_kt",
    "max_track_wind_within_250km_kt",
    "closest_approach_km",
    "wind_at_closest_approach_kt",
]

for metric in metrics:
    print(f"\n{metric}")

    print(
        df[metric]
        .describe()
        .round(2)
        .to_string()
    )

print("\nRanking diagnostic complete.")
