
import requests

from Modules.net import requests_get
import pandas as pd
from datetime import datetime, timezone


ELEVATION_API_URL = "https://api.open-meteo.com/v1/elevation"


def fetch_facility_elevations(facilities):
    """
    Retrieve preliminary elevation estimates for facility coordinates
    using the Open-Meteo Elevation API and Copernicus GLO-90.
    """

    required_columns = [
        "facility_id",
        "latitude",
        "longitude"
    ]

    missing = [
        column for column in required_columns
        if column not in facilities.columns
    ]

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    locations = facilities[required_columns].copy()

    locations["latitude"] = pd.to_numeric(
        locations["latitude"], errors="coerce"
    )
    locations["longitude"] = pd.to_numeric(
        locations["longitude"], errors="coerce"
    )

    locations = locations.dropna(
        subset=["facility_id", "latitude", "longitude"]
    )

    if locations.empty:
        raise ValueError("No valid facility coordinates found.")

    if not locations["latitude"].between(-90, 90).all():
        raise ValueError("Invalid latitude values found.")

    if not locations["longitude"].between(-180, 180).all():
        raise ValueError("Invalid longitude values found.")

    # Request each unique coordinate once.
    unique_locations = locations.drop_duplicates(
        subset=["latitude", "longitude"]
    ).reset_index(drop=True)

    params = {
        "latitude": ",".join(
            unique_locations["latitude"].astype(str)
        ),
        "longitude": ",".join(
            unique_locations["longitude"].astype(str)
        )
    }

    response = requests_get(
        ELEVATION_API_URL,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    result = response.json()
    elevations = result.get("elevation")

    if elevations is None or len(elevations) != len(unique_locations):
        raise ValueError("Elevation API returned an unexpected response.")

    unique_locations["elevation_m"] = elevations

    # Match elevations back to every facility.
    output = locations.merge(
        unique_locations[
            ["latitude", "longitude", "elevation_m"]
        ],
        on=["latitude", "longitude"],
        how="left"
    )

    output["elevation_source"] = (
        "Open-Meteo Elevation API / Copernicus GLO-90"
    )

    output["elevation_resolution_m"] = 90

    output["elevation_retrieved_at_utc"] = (
        datetime.now(timezone.utc).isoformat()
    )

    return output


if __name__ == "__main__":
    from Modules.data_loader import load_facilities

    facilities = load_facilities()

    elevations = fetch_facility_elevations(facilities)

    print("\nARES FACILITY ELEVATION RETRIEVAL")
    print("--------------------------------")
    print("Facilities returned:", len(elevations))
    print("Facilities with elevation:",
          elevations["elevation_m"].notna().sum())

    print("\nSAMPLE RESULTS:")
    print(elevations.head(10).to_string(index=False))

    print("\nELEVATION SUMMARY:")
    print(elevations["elevation_m"].describe())
