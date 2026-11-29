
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

    Supports both:
        facility_id
        ares_asset_id

    Returns:
        environmental_data: Combined observations.
        failures: Facilities whose retrieval failed.
    """

    # Work on a copy so the master asset register is not modified
    facilities = facilities.copy()

    # Map the ARES master asset ID to the environmental service ID
    if "facility_id" not in facilities.columns:
        if "ares_asset_id" in facilities.columns:
            facilities["facility_id"] = facilities["ares_asset_id"]
        else:
            raise ValueError(
                "Facility data requires facility_id "
                "or ares_asset_id."
            )

    # Validate required columns
    required_columns = [
        "facility_id",
        "latitude",
        "longitude",
    ]

    missing = [
        column
        for column in required_columns
        if column not in facilities.columns
    ]

    if missing:
        raise ValueError(
            f"Facility data is missing columns: {missing}"
        )

    # Convert coordinates to numeric values
    facilities["latitude"] = pd.to_numeric(
        facilities["latitude"],
        errors="coerce",
    )

    facilities["longitude"] = pd.to_numeric(
        facilities["longitude"],
        errors="coerce",
    )

    # Separate facilities with valid and invalid coordinates
    valid = facilities.dropna(
        subset=["latitude", "longitude"]
    ).copy()

    invalid = facilities[
        facilities["latitude"].isna()
        | facilities["longitude"].isna()
    ].copy()

    results = []
    failures = []
    coordinate_cache = {}

    # Retrieve environmental data
    for _, facility in valid.iterrows():

        facility_id = facility["facility_id"]
        latitude = float(facility["latitude"])
        longitude = float(facility["longitude"])

        coordinate_key = (
            latitude,
            longitude,
        )

        try:

            # Request data once for each unique coordinate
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

            # Attach facility information to observations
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

    # Record facilities with missing or invalid coordinates
    for _, facility in invalid.iterrows():

        failures.append({
            "facility_id": facility["facility_id"],
            "latitude": facility["latitude"],
            "longitude": facility["longitude"],
            "error": "Missing or invalid coordinates",
        })

    # Combine retrieved observations
    if results:
        environmental_data = pd.concat(
            results,
            ignore_index=True,
        )
    else:
        environmental_data = pd.DataFrame()

    failures_df = pd.DataFrame(
        failures,
        columns=[
            "facility_id",
            "latitude",
            "longitude",
            "error",
        ],
    )

    return environmental_data, failures_df


def update_environmental_database(
    facilities,
    lookback_days=14,
    request_delay=1.0,
):
    """
    Retrieve environmental data and save it to SQLite.

    Returns:
        summary: Update statistics.
        environmental_data: Retrieved observations.
        failures: Facilities whose retrieval failed.
    """

    environmental_data, failures = (
        get_facility_environmental_data(
            facilities=facilities,
            lookback_days=lookback_days,
            request_delay=request_delay,
        )
    )

    saved_records = 0

    # Save retrieved observations
    if not environmental_data.empty:

        saved_records = save_environmental_data(
            environmental_data
        )

        # Handle stores that return None after saving
        if saved_records is None:
            saved_records = len(environmental_data)

    summary = {
        "facilities_requested": len(facilities),
        "observations_retrieved": len(environmental_data),
        "records_saved": saved_records,
        "facilities_failed": len(failures),
    }

    return summary, environmental_data, failures


if __name__ == "__main__":

    from Modules.master_asset_store import load_master_assets
    from Modules.environmental_store import load_environmental_data

    print("=" * 55)
    print("ARES — ENVIRONMENTAL DATABASE UPDATE")
    print("=" * 55)

    facilities = load_master_assets()

    # Test with three facilities first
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
