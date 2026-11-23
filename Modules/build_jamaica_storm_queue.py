
from pathlib import Path
import html
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "jamaica_storm_relevance.csv"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "jamaica_storm_research_queue.csv"
)


def normalise_columns(df):
    """Clean column names, including accidental HTML entities."""
    df.columns = [
        html.unescape(str(col))
        .replace("*", "")
        .strip()
        for col in df.columns
    ]
    return df


def proximity_score(distance):
    """Higher score means closer to Jamaica."""
    if pd.isna(distance):
        return None
    if distance <= 25:
        return 5
    if distance <= 50:
        return 4
    if distance <= 100:
        return 3
    if distance <= 150:
        return 2
    return 1


def wind_score(wind):
    """Categorise wind at the closest sampled track point."""
    if pd.isna(wind):
        return None
    if wind < 34:
        return 1
    if wind < 64:
        return 2
    if wind < 83:
        return 3
    if wind < 96:
        return 4
    return 5


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Relevance report not found: {INPUT_FILE}"
        )

    print("Loading Jamaica storm relevance report...")
    df = pd.read_csv(INPUT_FILE)
    df = normalise_columns(df)

    required = [
        "storm_id",
        "storm_name",
        "season",
        "closest_distance_km",
        "closest_track_time_utc",
        "closest_track_wind_kt",
        "jamaica_relevant",
    ]

    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(
            f"Missing required columns: {missing}\n"
            f"Available columns: {list(df.columns)}"
        )


    relevant = df[
        df["jamaica_relevant"]
        .astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes"])
    ].copy()

    relevant["closest_distance_km"] = pd.to_numeric(
        relevant["closest_distance_km"],
        errors="coerce"
    )

    relevant["closest_track_wind_kt"] = pd.to_numeric(
        relevant["closest_track_wind_kt"],
        errors="coerce"
    )

    
    relevant["proximity_score"] = relevant[
        "closest_distance_km"
    ].apply(proximity_score)

    relevant["wind_score"] = relevant[
        "closest_track_wind_kt"
    ].apply(wind_score)

  
    def calculate_priority(row):
        p = row["proximity_score"]
        w = row["wind_score"]

        if pd.isna(p):
            return None

        if pd.isna(w):
            return round((p / 5) * 100, 1)

        return round(((p * 0.60) + (w * 0.40)) / 5 * 100, 1)

    relevant["research_priority_score"] = relevant.apply(
        calculate_priority,
        axis=1
    )

    def priority_label(score):
        if pd.isna(score):
            return "Unranked"
        if score >= 80:
            return "High"
        if score >= 60:
            return "Medium"
        return "Lower"

    relevant["research_priority"] = relevant[
        "research_priority_score"
    ].apply(priority_label)

    
    relevant["impact_evidence_status"] = "Not reviewed"
    relevant["jamaica_impact_verified"] = "Unknown"
    relevant["research_notes"] = ""

   
    relevant = relevant.sort_values(
        by=[
            "research_priority_score",
            "closest_distance_km",
        ],
        ascending=[False, True],
        na_position="last"
    ).reset_index(drop=True)

    relevant.insert(
        0,
        "research_rank",
        range(1, len(relevant) + 1)
    )

    
    preferred_columns = [
        "research_rank",
        "storm_id",
        "storm_name",
        "season",
        "research_priority",
        "research_priority_score",
        "proximity_score",
        "wind_score",
        "closest_distance_km",
        "closest_track_time_utc",
        "closest_track_latitude",
        "closest_track_longitude",
        "closest_track_wind_kt",
        "closest_track_pressure_hpa",
        "screening_distance_km",
        "assessment_method",
        "impact_evidence_status",
        "jamaica_impact_verified",
        "research_notes",
    ]

    output_columns = [
        col for col in preferred_columns
        if col in relevant.columns
    ]

    
    output_columns += [
        col for col in relevant.columns
        if col not in output_columns
    ]

    relevant = relevant[output_columns]

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    relevant.to_csv(OUTPUT_FILE, index=False)

    print("\nJAMAICA STORM RESEARCH QUEUE CREATED")
    print("-----------------------------------")
    print(f"Relevant storms: {len(relevant)}")
    print(f"High priority: {(relevant['research_priority'] == 'High').sum()}")
    print(f"Medium priority: {(relevant['research_priority'] == 'Medium').sum()}")
    print(f"Lower priority: {(relevant['research_priority'] == 'Lower').sum()}")
    print(f"Unranked: {(relevant['research_priority'] == 'Unranked').sum()}")

    print("\nTOP 20 STORMS TO REVIEW")
    print("-----------------------")

    display_columns = [
        "research_rank",
        "storm_id",
        "storm_name",
        "season",
        "research_priority",
        "closest_distance_km",
        "closest_track_wind_kt",
    ]

    print(
        relevant[display_columns]
        .head(20)
        .to_string(index=False)
    )

    print(f"\nSaved research queue: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
