
from pathlib import Path

import pandas as pd

from Modules.storm_intelligence_store import (
    initialise_storm_intelligence_database,
    load_storm_events,
    load_storm_hazard_observations,
    save_storm_hazard_observations,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

TEMPLATE_PATH = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "historical_hazard_evidence_template.csv"
)

STORM_ID = "AL081988"

ALLOWED_HAZARDS = {
    "Wind",
    "Rainfall",
    "Storm Surge",
    "Coastal Flooding",
    "River Flooding",
    "Surface Flooding",
    "Landslide",
    "Other",
}

ALLOWED_CONFIDENCE = {
    "High",
    "Medium",
    "Low",
    "Unverified",
}

COLUMNS = [
    "storm_id",
    "observation_time_utc",
    "hazard_type",
    "latitude",
    "longitude",
    "geographic_scope",
    "location_description",
    "observation_value",
    "observation_unit",
    "observation_method",
    "source_title",
    "source_organisation",
    "source_url",
    "confidence",
    "notes",
]


def create_evidence_template():
    """Create a blank CSV template for manually verified evidence."""

    TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)

    if TEMPLATE_PATH.exists():
        print(f"Template already exists: {TEMPLATE_PATH}")
        return TEMPLATE_PATH

    template = pd.DataFrame(columns=COLUMNS)

    template.to_csv(TEMPLATE_PATH, index=False)

    print("Historical hazard evidence template created.")
    print(TEMPLATE_PATH)

    return TEMPLATE_PATH


def validate_observations(observations):
    """Validate source attribution and evidence fields."""

    observations = observations.copy()

    missing_columns = [
        column
        for column in COLUMNS
        if column not in observations.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing CSV columns: {missing_columns}"
        )

    observations = observations[COLUMNS]

    required_fields = [
        "storm_id",
        "hazard_type",
        "source_title",
        "source_organisation",
        "source_url",
    ]

    for field in required_fields:
        missing = (
            observations[field].isna()
            | observations[field].astype(str).str.strip().eq("")
        )

        if missing.any():
            raise ValueError(
                f"Missing required values in: {field}"
            )

    observations["storm_id"] = (
        observations["storm_id"].astype(str).str.strip()
    )

    if not observations["storm_id"].eq(STORM_ID).all():
        raise ValueError(
            f"This importer is configured for Gilbert ({STORM_ID}) only."
        )

    observations["hazard_type"] = (
        observations["hazard_type"].astype(str).str.strip()
    )

    invalid_hazards = (
        set(observations["hazard_type"].dropna())
        - ALLOWED_HAZARDS
    )

    if invalid_hazards:
        raise ValueError(
            f"Unsupported hazard types: {sorted(invalid_hazards)}"
        )

    observations["confidence"] = (
        observations["confidence"]
        .fillna("Unverified")
        .astype(str)
        .str.strip()
    )

    invalid_confidence = (
        set(observations["confidence"])
        - ALLOWED_CONFIDENCE
    )

    if invalid_confidence:
        raise ValueError(
            f"Unsupported confidence values: {sorted(invalid_confidence)}"
        )

    for column in ["latitude", "longitude", "observation_value"]:
        observations[column] = pd.to_numeric(
            observations[column],
            errors="coerce",
        )

    if observations["latitude"].notna().any():
        invalid = ~observations["latitude"].between(-90, 90)
        if invalid.any():
            raise ValueError("Latitude must be between -90 and 90.")

    if observations["longitude"].notna().any():
        invalid = ~observations["longitude"].between(-180, 180)
        if invalid.any():
            raise ValueError("Longitude must be between -180 and 180.")

    observations["observation_time_utc"] = (
        observations["observation_time_utc"]
        .replace("", pd.NA)
    )

    return observations


def remove_existing_observations(observations):
    """Prevent exact duplicate evidence records from being appended."""

    existing = load_storm_hazard_observations(STORM_ID)

    if existing.empty:
        return observations

    comparison_fields = [
        "storm_id",
        "observation_time_utc",
        "hazard_type",
        "latitude",
        "longitude",
        "geographic_scope",
        "location_description",
        "observation_value",
        "observation_unit",
        "observation_method",
        "source_title",
        "source_organisation",
        "source_url",
    ]

    def normalise(value):
        if pd.isna(value):
            return None
        if isinstance(value, str):
            return value.strip()
        return value

    existing_keys = {
        tuple(normalise(row[field]) for field in comparison_fields)
        for _, row in existing.iterrows()
    }

    keep = []

    for _, row in observations.iterrows():
        key = tuple(
            normalise(row[field])
            for field in comparison_fields
        )

        keep.append(key not in existing_keys)
        existing_keys.add(key)

    return observations.loc[keep].copy()


def import_historical_hazards(csv_path=TEMPLATE_PATH):
    """Validate and import curated historical hazard evidence."""

    initialise_storm_intelligence_database()

    events = load_storm_events()

    if events.empty or not events["storm_id"].eq(STORM_ID).any():
        raise ValueError(
            f"Storm {STORM_ID} was not found in the storm database."
        )

    csv_path = Path(csv_path)

    if not csv_path.exists():
        raise FileNotFoundError(
            f"Evidence CSV not found: {csv_path}"
        )

    observations = pd.read_csv(csv_path)

    if observations.empty:
        print("No hazard observations found in the CSV.")
        return 0

    observations = validate_observations(observations)

    original_count = len(observations)

    observations = remove_existing_observations(observations)

    duplicate_count = original_count - len(observations)

    if observations.empty:
        print("No new observations to import.")
        print(f"Duplicates skipped: {duplicate_count}")
        return 0

    imported = save_storm_hazard_observations(observations)

    print("Historical hazard evidence import completed.")
    print(f"Storm: Gilbert ({STORM_ID})")
    print(f"New observations imported: {imported}")
    print(f"Duplicates skipped: {duplicate_count}")

    return imported


if __name__ == "__main__":
    create_evidence_template()

    print()
    print(
        "Add verified evidence to the CSV, then run this module again."
    )
