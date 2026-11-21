
from pathlib import Path
import pandas as pd # type: ignore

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
    "last_verified"
]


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
