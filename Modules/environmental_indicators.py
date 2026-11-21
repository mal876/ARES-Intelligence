
import pandas as pd

from Modules.environmental_store import load_environmental_data


RAINFALL_THRESHOLDS = {
    "low": 10.0,
    "moderate": 25.0,
    "high": 50.0,
    "very_high": 100.0
}

WIND_THRESHOLDS = {
    "low": 5.0,
    "moderate": 10.0,
    "high": 15.0,
    "very_high": 20.0
}


def classify_rainfall(value):
    if pd.isna(value):
        return "Unknown"
    elif value < RAINFALL_THRESHOLDS["low"]:
        return "Low"
    elif value < RAINFALL_THRESHOLDS["moderate"]:
        return "Moderate"
    elif value < RAINFALL_THRESHOLDS["high"]:
        return "High"
    elif value < RAINFALL_THRESHOLDS["very_high"]:
        return "Very High"
    else:
        return "Extreme"


def classify_wind(value):
    if pd.isna(value):
        return "Unknown"
    elif value < WIND_THRESHOLDS["low"]:
        return "Low"
    elif value < WIND_THRESHOLDS["moderate"]:
        return "Moderate"
    elif value < WIND_THRESHOLDS["high"]:
        return "High"
    elif value < WIND_THRESHOLDS["very_high"]:
        return "Very High"
    else:
        return "Extreme"



def calculate_environmental_indicators(environmental_data=None):

    if environmental_data is None:
        environmental_data = load_environmental_data()

    if environmental_data.empty:
        return pd.DataFrame()

    df = environmental_data.copy()

    required_columns = [
        "facility_id",
        "date",
        "precipitation_mm_day",
        "wind_speed_m_s"
    ]

    missing_columns = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    df["precipitation_mm_day"] = pd.to_numeric(
        df["precipitation_mm_day"], errors="coerce"
    )

    df["wind_speed_m_s"] = pd.to_numeric(
        df["wind_speed_m_s"], errors="coerce"
    )

    df = df.dropna(subset=["facility_id", "date"])

    df = df.sort_values(
        ["facility_id", "date"]
    ).reset_index(drop=True)

   
    grouped = df.groupby("facility_id", group_keys=False)

    df["rainfall_3day_mm"] = grouped[
        "precipitation_mm_day"
    ].transform(
        lambda series: series.rolling(
            window=3, min_periods=3
        ).sum()
    )

    df["rainfall_7day_mm"] = grouped[
        "precipitation_mm_day"
    ].transform(
        lambda series: series.rolling(
            window=7, min_periods=7
        ).sum()
    )

    df["wind_3day_max_m_s"] = grouped[
        "wind_speed_m_s"
    ].transform(
        lambda series: series.rolling(
            window=3, min_periods=3
        ).max()
    )

    df["wind_7day_max_m_s"] = grouped[
        "wind_speed_m_s"
    ].transform(
        lambda series: series.rolling(
            window=7, min_periods=7
        ).max()
    )

    
    df["rainfall_3day_class"] = (
        df["rainfall_3day_mm"].apply(classify_rainfall)
    )

    df["rainfall_7day_class"] = (
        df["rainfall_7day_mm"].apply(classify_rainfall)
    )

    df["wind_3day_class"] = (
        df["wind_3day_max_m_s"].apply(classify_wind)
    )

    df["wind_7day_class"] = (
        df["wind_7day_max_m_s"].apply(classify_wind)
    )

    return df


def get_latest_facility_indicators(environmental_data=None):

    indicators = calculate_environmental_indicators(
        environmental_data
    )

    if indicators.empty:
        return pd.DataFrame()

    latest = (
        indicators.sort_values("date")
        .groupby("facility_id")
        .tail(1)
        .reset_index(drop=True)
    )

    return latest


if __name__ == "__main__":

    indicators = calculate_environmental_indicators()

    print("\nARES ENVIRONMENTAL INDICATORS")
    print("-----------------------------")

    if indicators.empty:
        print("No environmental observations available.")

    else:
        latest = get_latest_facility_indicators(indicators)

        display_columns = [
            "facility_id",
            "date",
            "rainfall_3day_mm",
            "rainfall_7day_mm",
            "wind_3day_max_m_s",
            "wind_7day_max_m_s",
            "rainfall_7day_class",
            "wind_7day_class"
        ]

        print("\nLATEST FACILITY INDICATORS:")
        print(
            latest[display_columns]
            .head(10)
            .round(2)
            .to_string(index=False)
        )

        print("\nFACILITIES ANALYSED:", len(latest))
