
from pathlib import Path
from datetime import date

import pandas as pd

DATA_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "demo"
    / "facilities.csv"
)

REQUIRED_COLUMNS = [
    "facility_id",
    "facility_name",
    "sector",
    "facility_type",
    "operator",
    "parish",
    "latitude",
    "longitude",
    "operational_status",
    "criticality",
    "source_reference",
    "coordinate_confidence",
    "last_verified",
]

VALID_STATUSES = {
    "Operational",
    "Degraded",
    "Offline",
    "Unknown",
}


def load_facilities():
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Facility register not found: {DATA_PATH}"
        )

    df = pd.read_csv(DATA_PATH)

    missing = [
        column for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    if "operational_status_source" not in df.columns:
        df["operational_status_source"] = pd.Series(
            pd.NA, index=df.index, dtype="string"
        )

    df["operational_status"] = (
        df["operational_status"].astype("string")
    )
    df["last_verified"] = df["last_verified"].astype("string")
    df["operational_status_source"] = (
        df["operational_status_source"].astype("string")
    )

    df["latitude"] = pd.to_numeric(
        df["latitude"], errors="coerce"
    )
    df["longitude"] = pd.to_numeric(
        df["longitude"], errors="coerce"
    )

    return df


def filter_by_sector(df, sector):
    if sector == "All":
        return df.copy()

    return df[df["sector"] == sector].copy()


def _validate_update(update):
    required = {
        "facility_id",
        "status",
        "evidence_source",
    }

    missing = required - set(update)

    if missing:
        raise ValueError(
            f"Update is missing fields: {sorted(missing)}"
        )

    facility_id = str(update["facility_id"]).strip()
    status = str(update["status"]).strip()
    evidence_source = str(
        update["evidence_source"] or ""
    ).strip()

    if status not in VALID_STATUSES:
        raise ValueError(
            f"Invalid status for {facility_id}: {status}"
        )

    if status != "Unknown" and not evidence_source:
        raise ValueError(
            f"Evidence source required for {facility_id}"
        )

    verified_date = update.get("verified_date")

    if verified_date is None:
        verified_date = date.today().isoformat()

    verified_date = pd.to_datetime(
        verified_date, errors="raise"
    ).date().isoformat()

    return {
        "facility_id": facility_id,
        "status": status,
        "evidence_source": evidence_source,
        "verified_date": verified_date,
    }


def update_facility_statuses(updates):
    """
    Apply multiple evidence-backed status updates.
    Saves the facility register once after validation.
    """

    if not updates:
        raise ValueError("No facility updates supplied.")

    validated = [_validate_update(item) for item in updates]

    ids = [item["facility_id"] for item in validated]

    if len(ids) != len(set(ids)):
        raise ValueError(
            "A batch cannot contain duplicate facility IDs."
        )

    df = load_facilities()

    for update in validated:
        matches = df["facility_id"] == update["facility_id"]

        if not matches.any():
            raise ValueError(
                f"Facility not found: {update['facility_id']}"
            )

        if matches.sum() > 1:
            raise ValueError(
                f"Duplicate facility ID: {update['facility_id']}"
            )

    for update in validated:
        matches = df["facility_id"] == update["facility_id"]

        df.loc[matches, "operational_status"] = update["status"]
        df.loc[matches, "operational_status_source"] = (
            update["evidence_source"]
        )
        df.loc[matches, "last_verified"] = (
            update["verified_date"]
        )

    df.to_csv(DATA_PATH, index=False)

    return df[df["facility_id"].isin(ids)].copy()


def update_facility_status(
    facility_id,
    status,
    evidence_source,
    verified_date=None,
):
    """
    Update one facility using documented evidence.
    """

    update = {
        "facility_id": facility_id,
        "status": status,
        "evidence_source": evidence_source,
        "verified_date": verified_date,
    }

    result = update_facility_statuses([update])

    return result.iloc[0]
