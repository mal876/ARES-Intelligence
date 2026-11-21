
import sqlite3
from pathlib import Path
import pandas as pd


DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "ares_environmental.db"
)


def initialise_drainage_table():

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS facility_drainage (
                facility_id TEXT PRIMARY KEY,
                drainage_condition TEXT NOT NULL DEFAULT 'Unknown',
                drainage_source TEXT,
                drainage_confidence TEXT,
                assessment_notes TEXT,
                assessed_at_utc TEXT
            )
        """)


def initialise_facility_drainage(facilities):

    initialise_drainage_table()

    records = [
        (facility_id, "Unknown")
        for facility_id in facilities["facility_id"].dropna().unique()
    ]

    with sqlite3.connect(DB_PATH) as connection:

        connection.executemany("""
            INSERT OR IGNORE INTO facility_drainage (
                facility_id,
                drainage_condition
            )
            VALUES (?, ?)
        """, records)


def load_facility_drainage():

    initialise_drainage_table()

    with sqlite3.connect(DB_PATH) as connection:

        return pd.read_sql_query("""
            SELECT *
            FROM facility_drainage
            ORDER BY facility_id
        """, connection)


def update_facility_drainage(
    facility_id,
    drainage_condition,
    drainage_source,
    drainage_confidence,
    assessment_notes=""
):

    allowed_conditions = [
        "Good",
        "Fair",
        "Poor",
        "Unknown"
    ]

    allowed_confidence = [
        "High",
        "Medium",
        "Low",
        "Unverified"
    ]

    if drainage_condition not in allowed_conditions:
        raise ValueError("Invalid drainage condition.")

    if drainage_confidence not in allowed_confidence:
        raise ValueError("Invalid drainage confidence.")

    from datetime import datetime, timezone

    assessed_at = datetime.now(timezone.utc).isoformat()

    initialise_drainage_table()

    with sqlite3.connect(DB_PATH) as connection:

        connection.execute("""
            INSERT OR REPLACE INTO facility_drainage (
                facility_id,
                drainage_condition,
                drainage_source,
                drainage_confidence,
                assessment_notes,
                assessed_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            facility_id,
            drainage_condition,
            drainage_source,
            drainage_confidence,
            assessment_notes,
            assessed_at
        ))


if __name__ == "__main__":

    from Modules.data_loader import load_facilities

    facilities = load_facilities()

    initialise_facility_drainage(facilities)

    drainage = load_facility_drainage()

    print("\nARES DRAINAGE EVIDENCE REGISTER")
    print("--------------------------------")

    print("FACILITIES IN REGISTER:", len(facilities))
    print("DRAINAGE RECORDS:", len(drainage))

    print("\nDRAINAGE CONDITIONS:")

    print(
        drainage["drainage_condition"]
        .value_counts()
        .to_string()
    )

    print("\nSAMPLE RECORDS:")

    print(
        drainage.head(10).to_string(index=False)
    )
