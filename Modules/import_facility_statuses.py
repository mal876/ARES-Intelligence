
from pathlib import Path
import pandas as pd

from Modules.data_loader import update_facility_statuses

PROJECT_ROOT = Path(__file__).resolve().parent.parent

IMPORT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "facility_status_updates.csv"
)

REQUIRED_COLUMNS = [
    "facility_id",
    "status",
    "evidence_source",
    "verified_date",
]


def run_import():
    if not IMPORT_FILE.exists():
        raise FileNotFoundError(
            f"Status evidence file not found: {IMPORT_FILE}"
        )

    updates_df = pd.read_csv(IMPORT_FILE)

    missing = [
        column for column in REQUIRED_COLUMNS
        if column not in updates_df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing columns: {missing}"
        )

    updates_df = updates_df.dropna(
        subset=REQUIRED_COLUMNS
    )

    updates = updates_df.to_dict("records")

    if not updates:
        print("No verified status updates to import.")
        return

    result = update_facility_statuses(updates)

    print(f"Successfully updated {len(result)} facilities.")
    print(
        result[
            [
                "facility_id",
                "facility_name",
                "operational_status",
                "last_verified",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    run_import()
