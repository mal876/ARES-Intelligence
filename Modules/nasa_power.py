from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests

from Modules.net import requests_get


NASA_POWER_URL = (
    "https://power.larc.nasa.gov/api/temporal/daily/point"
)

PARAMETERS = [
    "T2M",
    "RH2M",
    "WS10M",
    "PRECTOTCORR",
]

COLUMN_NAMES = {
    "T2M": "temperature_c",
    "RH2M": "relative_humidity_percent",
    "WS10M": "wind_speed_m_s",
    "PRECTOTCORR": "precipitation_mm_day",
}


def fetch_nasa_power_daily(
    latitude,
    longitude,
    start_date=None,
    end_date=None,
    lookback_days=14,
):
    """
    Retrieve daily meteorological observations from NASA POWER.

    Records both:
    - Observation dates: when measurements occurred.
    - Retrieval timestamp: when ARES downloaded the data.
    - Latest available date: latest usable observation returned.

    Returns:
        DataFrame containing daily environmental observations.
    """

    latitude = float(latitude)
    longitude = float(longitude)

    if not -90 <= latitude <= 90:
        raise ValueError("Latitude must be between -90 and 90.")

    if not -180 <= longitude <= 180:
        raise ValueError("Longitude must be between -180 and 180.")

    # Determine requested date range
    if start_date is None and end_date is None:

        if lookback_days < 1:
            raise ValueError("lookback_days must be at least 1.")

        end = date.today()
        start = end - timedelta(days=lookback_days)

    elif start_date is not None and end_date is not None:

        try:
            start = datetime.strptime(
                start_date, "%Y-%m-%d"
            ).date()

            end = datetime.strptime(
                end_date, "%Y-%m-%d"
            ).date()

        except ValueError as error:
            raise ValueError(
                "Dates must use YYYY-MM-DD format."
            ) from error

    else:
        raise ValueError(
            "Provide both start_date and end_date, "
            "or leave both empty."
        )

    if start > end:
        raise ValueError("Start date cannot be after end date.")

    if end > date.today():
        raise ValueError("End date cannot be in the future.")

    # Prepare NASA POWER request
    params = {
        "parameters": ",".join(PARAMETERS),
        "community": "RE",
        "longitude": longitude,
        "latitude": latitude,
        "start": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
        "time-standard": "UTC",
    }

    # Record actual retrieval time
    retrieved_at_utc = datetime.now(
        timezone.utc
    ).isoformat()

    try:
        response = requests_get(
            NASA_POWER_URL,
            params=params,
            timeout=60,
        )

        response.raise_for_status()
        payload = response.json()

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"NASA POWER connection failed: {error}"
        ) from error

    except ValueError as error:
        raise RuntimeError(
            "NASA POWER returned an invalid JSON response."
        ) from error

    # Extract observations
    try:
        parameter_data = payload["properties"]["parameter"]

    except (KeyError, TypeError) as error:
        raise RuntimeError(
            "Unexpected NASA POWER response structure."
        ) from error

    if not parameter_data:
        raise RuntimeError(
            "NASA POWER returned no observations."
        )

    df = pd.DataFrame(parameter_data)

    if df.empty:
        raise RuntimeError(
            "NASA POWER returned an empty dataset."
        )

    df.index.name = "date"
    df = df.reset_index()

    # Convert observation dates
    df["date"] = pd.to_datetime(
        df["date"],
        format="%Y%m%d",
        errors="coerce",
    )

    df = df.dropna(subset=["date"]).copy()

    # Convert environmental measurements
    for parameter in PARAMETERS:

        if parameter not in df.columns:
            raise RuntimeError(
                f"NASA POWER response is missing {parameter}."
            )

        df[parameter] = pd.to_numeric(
            df[parameter],
            errors="coerce",
        )

        # NASA POWER missing-value indicator
        df[parameter] = df[parameter].replace(
            -999,
            float("nan"),
        )

    # Remove dates where every requested parameter is missing
    df = df.dropna(
        subset=PARAMETERS,
        how="all",
    ).copy()

    if df.empty:
        raise RuntimeError(
            "NASA POWER returned no usable observations "
            "for the requested date range."
        )

    # Sort observations chronologically
    df = df.sort_values("date").reset_index(drop=True)

    # Rename environmental variables
    df = df.rename(columns=COLUMN_NAMES)

    # Determine actual observation coverage
    latest_available_date = (
        df["date"].max().strftime("%Y-%m-%d")
    )

    earliest_available_date = (
        df["date"].min().strftime("%Y-%m-%d")
    )

    # Store retrieval and observation metadata
    df.attrs["source"] = "NASA POWER"
    df.attrs["latitude"] = latitude
    df.attrs["longitude"] = longitude

    df.attrs["requested_start"] = start.isoformat()
    df.attrs["requested_end"] = end.isoformat()

    df.attrs["retrieved_at_utc"] = retrieved_at_utc

    df.attrs["latest_available_date"] = (
        latest_available_date
    )

    df.attrs["earliest_available_date"] = (
        earliest_available_date
    )

    df.attrs["observation_count"] = len(df)

    return df


def get_latest_nasa_power_data(
    latitude,
    longitude,
    lookback_days=14,
):
    """
    Retrieve the latest available NASA POWER observations
    within the requested rolling date window.
    """

    return fetch_nasa_power_daily(
        latitude=latitude,
        longitude=longitude,
        lookback_days=lookback_days,
    )


if __name__ == "__main__":

    print("=" * 55)
    print("ARES — NASA POWER DATA CONNECTION")
    print("=" * 55)

    print("\nRequesting latest available observations...")

    try:

        weather = get_latest_nasa_power_data(
            latitude=18.0179,
            longitude=-76.8099,
        )

        print("\nOBSERVATION COVERAGE:")
        print(
            "Earliest:",
            weather.attrs["earliest_available_date"],
        )
        print(
            "Latest:",
            weather.attrs["latest_available_date"],
        )

        print("\nRETRIEVAL TIME:")
        print(weather.attrs["retrieved_at_utc"])

        print("\nDATA SOURCE:")
        print(weather.attrs["source"])

        print("\nRECORDS RETRIEVED:")
        print(len(weather))

        print("\nOBSERVATIONS:")
        print(weather.to_string(index=False))

        print("\nCONNECTION SUCCESSFUL.")

    except Exception as error:

        print("\nNASA POWER RETRIEVAL FAILED:")
        print(error)
