import pandas as pd

from Modules.environmental_indicators import (
    get_latest_facility_indicators
)


# --------------------------------------------------
# ARES EXPOSURE ASSESSMENT CONFIGURATION
# --------------------------------------------------

EXPOSURE_WEIGHTS = {
    "rainfall": 0.60,
    "wind": 0.40
}


def rainfall_exposure_score(value):
    if pd.isna(value):
        return None
    elif value < 10:
        return 10
    elif value < 25:
        return 30
    elif value < 50:
        return 55
    elif value < 100:
        return 75
    else:
        return 100


def wind_exposure_score(value):
    if pd.isna(value):
        return None
    elif value < 5:
        return 10
    elif value < 10:
        return 30
    elif value < 15:
        return 55
    elif value < 20:
        return 75
    else:
        return 100


def classify_exposure(score):
    if pd.isna(score):
        return "Unknown"
    elif score < 20:
        return "Low"
    elif score < 40:
        return "Moderate"
    elif score < 60:
        return "Elevated"
    elif score < 80:
        return "High"
    else:
        return "Very High"



def assess_facility_exposure(indicators=None):

    if indicators is None:
        indicators = get_latest_facility_indicators()

    if indicators.empty:
        return pd.DataFrame(columns=[
            "facility_id",
            "rainfall_7day_mm",
            "wind_7day_max_m_s",
            "rainfall_exposure_score",
            "wind_exposure_score",
            "rainfall_exposure",
            "wind_exposure",
            "combined_exposure_score",
            "combined_exposure",
            "main_exposure_driver",
            "exposure_rank",
        ])

    df = indicators.copy()

    required_columns = [
        "facility_id",
        "rainfall_7day_mm",
        "wind_7day_max_m_s"
    ]

    missing = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

   
    df["rainfall_exposure_score"] = (
        df["rainfall_7day_mm"].apply(
            rainfall_exposure_score
        )
    )

    df["wind_exposure_score"] = (
        df["wind_7day_max_m_s"].apply(
            wind_exposure_score
        )
    )

    df["rainfall_exposure"] = (
        df["rainfall_exposure_score"].apply(
            classify_exposure
        )
    )

    df["wind_exposure"] = (
        df["wind_exposure_score"].apply(
            classify_exposure
        )
    )


    df["combined_exposure_score"] = df[
        ["rainfall_exposure_score", "wind_exposure_score"]
    ].max(axis=1, skipna=True)

    df["combined_exposure"] = (
        df["combined_exposure_score"].apply(
            classify_exposure
        )
    )

    
    def identify_main_driver(row):

        rainfall = row["rainfall_exposure_score"]
        wind = row["wind_exposure_score"]

        if pd.isna(rainfall) and pd.isna(wind):
            return "Insufficient data"

        if pd.isna(wind):
            return "Rainfall"

        if pd.isna(rainfall):
            return "Wind"

        if rainfall > wind:
            return "Rainfall"

        if wind > rainfall:
            return "Wind"

        return "Equal contribution"

    df["main_exposure_driver"] = df.apply(
        identify_main_driver,
        axis=1
    )

    
    df = df.sort_values(
        by=[
            "combined_exposure_score",
            "rainfall_exposure_score",
            "wind_exposure_score"
        ],
        ascending=[False, False, False],
        na_position="last"
    ).reset_index(drop=True)

    df["exposure_rank"] = range(1, len(df) + 1)

    return df



if __name__ == "__main__":

    results = assess_facility_exposure()

    print("\nARES FACILITY EXPOSURE ASSESSMENT")
    print("--------------------------------")

    if results.empty:
        print("No facility exposure data available.")

    else:

        display_columns = [
            "exposure_rank",
            "facility_id",
            "rainfall_7day_mm",
            "wind_7day_max_m_s",
            "rainfall_exposure",
            "wind_exposure",
            "combined_exposure",
            "main_exposure_driver"
        ]

        print("\nTOP 15 FACILITIES:")
        print(
            results[display_columns]
            .head(15)
            .round(2)
            .to_string(index=False)
        )

        print("\nFACILITIES ASSESSED:", len(results))

        print("\nEXPOSURE CATEGORY COUNTS:")
        print(
            results["combined_exposure"]
            .value_counts()
            .to_string()
        )
