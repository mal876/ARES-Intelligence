
import sqlite3
from pathlib import Path
import pandas as pd



DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "ares_environmental.db"
)


def initialise_elevation_table():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS facility_elevations (
                facility_id TEXT PRIMARY KEY,
                latitude REAL,
                longitude REAL,
                elevation_m REAL,
                elevation_source TEXT,
                elevation_resolution_m REAL,
                elevation_retrieved_at_utc TEXT
            )
        """)


def save_facility_elevations(elevations):
    required = [
        "facility_id",
        "latitude",
        "longitude",
        "elevation_m",
        "elevation_source",
        "elevation_resolution_m",
        "elevation_retrieved_at_utc"
    ]

    missing = [
        column for column in required
        if column not in elevations.columns
    ]

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    initialise_elevation_table()

    records = elevations[required].where(
        pd.notna(elevations[required]), None
    ).values.tolist()

    with sqlite3.connect(DB_PATH) as connection:
        connection.executemany("""
            INSERT OR REPLACE INTO facility_elevations (
                facility_id,
                latitude,
                longitude,
                elevation_m,
                elevation_source,
                elevation_resolution_m,
                elevation_retrieved_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, records)


def load_facility_elevations():
    initialise_elevation_table()

    with sqlite3.connect(DB_PATH) as connection:
        return pd.read_sql_query(
            """
            SELECT *
            FROM facility_elevations
            ORDER BY facility_id
            """,
            connection
        )
