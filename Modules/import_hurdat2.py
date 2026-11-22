import csv
import math
from pathlib import Path

import pandas as pd

from Modules.storm_intelligence_store import (
    initialise_storm_intelligence_database,
    save_storm_event,
    save_storm_track_points,
    get_storm_database_summary,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

HURDAT2_PATH = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "hurdat2=1851=2025-092326.txt"
)

REPORT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "jamaica_storm_relevance.csv"
)

SOURCE_TITLE = "Atlantic Hurricane Database (HURDAT2)"
SOURCE_ORGANISATION = "NOAA National Hurricane Center"
SOURCE_URL = "https://www.nhc.noaa.gov/data/#hurdat"

# Initial screening threshold. This is a research filter,
# not a definition of whether a storm affected Jamaica.
JAMAICA_SCREENING_DISTANCE_KM = 200

# Approximate reference locations along Jamaica's coastline.
# These are used for broad screening, not precise coastline analysis.
JAMAICA_REFERENCE_POINTS = [
    (18.476, -77.920),  # Montego Bay area
    (18.268, -78.350),  # Negril area
    (17.971, -76.793),  # Kingston area
    (17.910, -76.180),  # Morant Point area
]


def parse_coordinate(value, hemisphere):
    """Convert HURDAT2 coordinates such as 176N or 0768W."""

    value = str(value).strip().upper()

    if not value:
        return None

    try:
        coordinate = float(value) / 10
    except ValueError:
        return None

    if hemisphere == "S" or hemisphere == "W":
        coordinate *= -1

    return coordinate


def parse_optional_number(value):
    """Convert valid HURDAT2 numeric values; ignore missing values."""

    try:
        number = float(str(value).strip())

        if number < 0:
            return None

        return number

    except (ValueError, TypeError):
        return None


def haversine_km(lat1, lon1, lat2, lon2):
    """Calculate great-circle distance between two coordinates."""

    earth_radius_km = 6371.0

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return (
        2
        * earth_radius_km
        * math.asin(math.sqrt(a))
    )


def distance_to_jamaica(latitude, longitude):
    """Return distance to the nearest Jamaica reference location."""

    distances = [
        haversine_km(
            latitude,
            longitude,
            reference_lat,
            reference_lon,
        )
        for reference_lat, reference_lon
        in JAMAICA_REFERENCE_POINTS
    ]

    return min(distances)


def parse_hurdat2_file(file_path):
    """Parse all storm events and track points from HURDAT2."""

    storms = []
    current_storm = None

    with open(
        file_path,
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.reader(file)

        for row in reader:
            row = [value.strip() for value in row]

            if not row or not row[0]:
                continue

            # HURDAT2 storm header:
            # AL081988, GILBERT, 35
            is_header = (
                len(row) >= 3
                and row[0].startswith("AL")
                and len(row[0]) == 8
                and row[2].isdigit()
            )

            if is_header:

                if current_storm is not None:
                    storms.append(current_storm)

                current_storm = {
                    "storm_id": row[0],
                    "storm_name": row[1].title(),
                    "season": int(row[0][-4:]),
                    "track_points": [],
                }

                continue

            if current_storm is None:
                continue

            # HURDAT2 track row:
            # date,time,record,status,lat,lon,wind,pressure
            if len(row) < 8:
                continue

            try:
                date_value = row[0]
                time_value = row[1]

                if len(date_value) != 8:
                    continue

                year = int(date_value[0:4])
                month = int(date_value[4:6])
                day = int(date_value[6:8])

                hour = int(time_value[0:2])
                minute = int(time_value[2:4])

                timestamp = (
                    f"{year:04d}-{month:02d}-{day:02d}"
                    f"T{hour:02d}:{minute:02d}:00"
                )

                latitude = parse_coordinate(
                    row[4][:-1],
                    row[4][-1],
                )

                longitude = parse_coordinate(
                    row[5][:-1],
                    row[5][-1],
                )

                if latitude is None or longitude is None:
                    continue

                wind = parse_optional_number(row[6])
                pressure = parse_optional_number(row[7])

                wind_kmh = (
                    round(wind * 1.852, 1)
                    if wind is not None
                    else None
                )

                point = {
                    "storm_id": current_storm["storm_id"],
                    "observation_time_utc": timestamp,
                    "latitude": latitude,
                    "longitude": longitude,
                    "classification": row[3] or None,
                    "maximum_sustained_wind_kt": wind,
                    "maximum_sustained_wind_kmh": wind_kmh,
                    "central_pressure_hpa": pressure,
                    "source_title": SOURCE_TITLE,
                    "source_organisation": SOURCE_ORGANISATION,
                    "source_url": SOURCE_URL,
                    "confidence": "High",
                    "notes": (
                        f"HURDAT2 record identifier: {row[2] or 'Standard'}."
                        " Best-track estimate, not a continuous observation."
                    ),
                }

                current_storm["track_points"].append(point)

            except (ValueError, IndexError):
                continue

        if current_storm is not None:
            storms.append(current_storm)

    return storms


def prepare_storm_event(storm):
    """Create the database event record for one parsed storm."""

    points = storm["track_points"]

    winds = [
        point["maximum_sustained_wind_kt"]
        for point in points
        if point["maximum_sustained_wind_kt"] is not None
    ]

    pressures = [
        point["central_pressure_hpa"]
        for point in points
        if point["central_pressure_hpa"] is not None
    ]

    dates = [
        point["observation_time_utc"]
        for point in points
    ]

    strongest_point = (
        max(
            (
                point for point in points
                if point["maximum_sustained_wind_kt"] is not None
            ),
            key=lambda point: point["maximum_sustained_wind_kt"],
            default=None,
        )
    )

    storm_type = (
        strongest_point["classification"]
        if strongest_point
        else "Unknown"
    )

    return {
        "storm_id": storm["storm_id"],
        "storm_name": storm["storm_name"],
        "season": storm["season"],
        "basin": "North Atlantic",
        "storm_type": storm_type,
        "start_date": min(dates) if dates else None,
        "end_date": max(dates) if dates else None,
        "minimum_pressure_hpa": min(pressures) if pressures else None,
        "maximum_sustained_wind_kt": max(winds) if winds else None,
        "maximum_sustained_wind_kmh": (
            round(max(winds) * 1.852, 1)
            if winds else None
        ),
        "source_title": SOURCE_TITLE,
        "source_organisation": SOURCE_ORGANISATION,
        "source_url": SOURCE_URL,
        "research_status": "Track imported",
        "confidence": "High",
        "notes": (
            "Imported from NOAA HURDAT2. "
            "Track positions and intensity are best-track estimates. "
            "Jamaica relevance is assessed separately."
        ),
    }


def assess_jamaica_proximity(storm):
    """Find the closest sampled track point to Jamaica."""

    points = storm["track_points"]

    if not points:
        return None

    closest = None
    minimum_distance = float("inf")

    for point in points:

        distance = distance_to_jamaica(
            point["latitude"],
            point["longitude"],
        )

        if distance < minimum_distance:
            minimum_distance = distance

            closest = {
                "storm_id": storm["storm_id"],
                "storm_name": storm["storm_name"],
                "season": storm["season"],
                "closest_distance_km": round(distance, 2),
                "closest_track_time_utc": (
                    point["observation_time_utc"]
                ),
                "closest_track_latitude": point["latitude"],
                "closest_track_longitude": point["longitude"],
                "closest_track_wind_kt": (
                    point["maximum_sustained_wind_kt"]
                ),
                "closest_track_pressure_hpa": (
                    point["central_pressure_hpa"]
                ),
                "screening_distance_km": (
                    JAMAICA_SCREENING_DISTANCE_KM
                ),
                "jamaica_relevant": (
                    distance <= JAMAICA_SCREENING_DISTANCE_KM
                ),
                "assessment_method": (
                    "Nearest sampled HURDAT2 track point to "
                    "approximate Jamaica reference locations"
                ),
            }

    return closest


def run_bulk_import():
    """Import all Atlantic storms and generate Jamaica screening report."""

    if not HURDAT2_PATH.exists():
        raise FileNotFoundError(
            f"HURDAT2 file not found: {HURDAT2_PATH}"
        )

    initialise_storm_intelligence_database()

    print("Reading HURDAT2 archive...")

    storms = parse_hurdat2_file(HURDAT2_PATH)

    if not storms:
        raise ValueError(
            "No storms were parsed. Check the HURDAT2 file."
        )

    print(f"Storms found in archive: {len(storms)}")

    total_track_points = 0
    proximity_results = []

    for index, storm in enumerate(storms, start=1):

        event = prepare_storm_event(storm)

        save_storm_event(event)

        points = pd.DataFrame(storm["track_points"])

        imported_points = save_storm_track_points(points)

        total_track_points += imported_points

        proximity = assess_jamaica_proximity(storm)

        if proximity is not None:
            proximity_results.append(proximity)

        if index % 100 == 0 or index == len(storms):
            print(
                f"Processed {index}/{len(storms)} storms..."
            )

    REPORT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    report = pd.DataFrame(proximity_results)

    report = report.sort_values(
        "closest_distance_km"
    )

    report.to_csv(
        REPORT_PATH,
        index=False,
    )

    relevant = report[
        report["jamaica_relevant"]
    ]

    summary = get_storm_database_summary()

    print("\nBULK IMPORT COMPLETED")
    print("--------------------")
    print(f"Storms processed: {len(storms)}")
    print(f"Track points processed: {total_track_points}")
    print(f"Storms within screening distance: {len(relevant)}")
    print(f"Database summary: {summary}")
    print(f"Jamaica relevance report: {REPORT_PATH}")

    print("\nClosest storms to Jamaica:")

    print(
        report[
            [
                "storm_id",
                "storm_name",
                "season",
                "closest_distance_km",
                "jamaica_relevant",
            ]
        ].head(15).to_string(index=False)
    )

    # Confirm that Gilbert remains in the database.
    gilbert = report[
        report["storm_id"] == "AL081988"
    ]

    if gilbert.empty:
        print("\nWARNING: Gilbert was not found in the parsed archive.")
    else:
        print("\nGilbert verification:")
        print(
            gilbert[
                [
                    "storm_name",
                    "closest_distance_km",
                    "closest_track_time_utc",
                    "jamaica_relevant",
                ]
            ].to_string(index=False)
        )


if __name__ == "__main__":
    run_bulk_import()
