
import time

import pandas as pd

from Modules.nasa_power import get_latest_nasa_power_data
from Modules.environmental_store import save_environmental_data


def get_facility_environmental_data(
    facilities,
    lookback_days=14,
    request_delay=1.0,
):
    """
    Retrieve NASA POWER observations for ARES facilities.

    Facilities with identical coordinates share one API request.

    Returns:
        environmental_data: Combined observations.
        failures: Facilities whose retrieval failed.
    """

    required_columns = [
        "facility_id",
        "latitude",
        "longitude",
    ]

    missing = [
        column for column in required_columns
        if column not in facilities.columns
    ]

    if missing:
        raise ValueError(
            f"Facility data is missing columns: {missing}"
        )

    data = facilities.copy()

    data["latitude"] = pd.to_numeric(
        data["latitude"], errors="coerce"
    )

    data["longitude"] = pd.to_numeric(
        data["longitude"], errors="coerce"
    )

    valid = data.dropna(
        subset=["latitude", "longitude"]
    ).copy()

    invalid = data[
        data["latitude"].isna()
        | data["longitude"].isna()
    ]

    results = []
    failures = []
    coordinate_cache = {}

    for _, facility in valid.iterrows():

        facility_id = facility["facility_id"]
        latitude = float(facility["latitude"])
        longitude = float(facility["longitude"])

        coordinate_key = (latitude, longitude)

        try:

            if coordinate_key not in coordinate_cache:

                if coordinate_cache:
                    time.sleep(request_delay)

                weather = get_latest_nasa_power_data(
                    latitude=latitude,
                    longitude=longitude,
                    lookback_days=lookback_days,
                )

                coordinate_cache[coordinate_key] = weather

            else:
                weather = coordinate_cache[coordinate_key]

            facility_weather = weather.copy()

            facility_weather["facility_id"] = facility_id
            facility_weather["latitude"] = latitude
            facility_weather["longitude"] = longitude

            results.append(facility_weather)

        except Exception as error:

            failures.append({
                "facility_id": facility_id,
                "latitude": latitude,
                "longitude": longitude,
                "error": str(error),
            })

    for _, facility in invalid.iterrows():

        failures.append({
            "facility_id": facility["facility_id"],
            "latitude": facility["latitude"],
            "longitude": facility["longitude"],
            "error": "Missing or invalid coordinates",
        })

    if results:
        environmental_data = pd.concat(
            results,
            ignore_index=True,
        )
    else:
        environmental_data = pd.DataFrame()

    failures_df = pd.DataFrame(failures)

    return environmental_data, failures_df


def update_environmental_database(
    facilities,
    lookback_days=14,
    request_delay=1.0,
):
    """
    Retrieve environmental data and save it to SQLite.

    Returns a summary of the update operation.
    """

    environmental_data, failures = (
        get_facility_environmental_data(
            facilities=facilities,
            lookback_days=lookback_days,
            request_delay=request_delay,
        )
    )

    saved_records = 0

    if not environmental_data.empty:
        saved_records = save_environmental_data(
            environmental_data
        )

    summary = {
        "facilities_requested": len(facilities),
        "observations_retrieved": len(environmental_data),
        "records_saved": saved_records,
        "facilities_failed": len(failures),
    }

    return summary, environmental_data, failures


if __name__ == "__main__":

    from Modules.data_loader import load_facilities
    from Modules.environmental_store import load_environmental_data

    print("=" * 55)
    print("ARES — ENVIRONMENTAL DATABASE UPDATE")
    print("=" * 55)

    facilities = load_facilities()

   
    test_facilities = facilities.head(3)

    print(
        f"\nUpdating environmental data for "
        f"{len(test_facilities)} facilities..."
    )

    summary, observations, failures = (
        update_environmental_database(
            facilities=test_facilities,
            lookback_days=14,
        )
    )

    print("\nUPDATE SUMMARY:")

    for key, value in summary.items():
        print(f"{key}: {value}")

    print("\nSAVED DATABASE RECORDS:")

    saved_data = load_environmental_data()

    print(
        saved_data.head(10).to_string(index=False)
        if not saved_data.empty
        else "No saved observations."
    )

    print("\nFAILED FACILITIES:")

    print(
        failures.to_string(index=False)
        if not failures.empty
        else "None"
    )

    print("\nENVIRONMENTAL DATABASE UPDATE COMPLETE.")

