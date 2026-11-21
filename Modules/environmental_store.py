
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


DATABASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "ares_environmental.db"
)


def get_connection():
    """Create the database directory and return a connection."""

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    return sqlite3.connect(DATABASE_PATH)


def initialise_database():
    """Create the environmental observations table."""

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS environmental_observations (
                facility_id TEXT NOT NULL,
                date TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                temperature_c REAL,
                relative_humidity_percent REAL,
                wind_speed_m_s REAL,
                precipitation_mm_day REAL,
                data_source TEXT NOT NULL,
                retrieved_at_utc TEXT NOT NULL,
                PRIMARY KEY (facility_id, date, data_source)
            )
        """)

        connection.commit()


def save_environmental_data(df):
    """
    Save environmental observations.

    Existing observations for the same facility, date and
    source are updated rather than duplicated.
    """

    if df.empty:
        return 0

    required_columns = [
        "facility_id",
        "date",
        "latitude",
        "longitude",
        "temperature_c",
        "relative_humidity_percent",
        "wind_speed_m_s",
        "precipitation_mm_day",
    ]

    missing = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Environmental data missing columns: {missing}"
        )

    data = df.copy()

    data["date"] = pd.to_datetime(
        data["date"],
        errors="coerce",
    ).dt.strftime("%Y-%m-%d")

    data["data_source"] = "NASA POWER"

    data["retrieved_at_utc"] = (
        datetime.now(timezone.utc).isoformat()
    )

    data = data.dropna(
        subset=["facility_id", "date", "latitude", "longitude"]
    )

    columns = [
        "facility_id",
        "date",
        "latitude",
        "longitude",
        "temperature_c",
        "relative_humidity_percent",
        "wind_speed_m_s",
        "precipitation_mm_day",
        "data_source",
        "retrieved_at_utc",
    ]

    records = [
        tuple(row)
        for row in data[columns].itertuples(
            index=False,
            name=None,
        )
    ]

    initialise_database()

    with get_connection() as connection:

        connection.executemany("""
            INSERT OR REPLACE INTO environmental_observations (
                facility_id,
                date,
                latitude,
                longitude,
                temperature_c,
                relative_humidity_percent,
                wind_speed_m_s,
                precipitation_mm_day,
                data_source,
                retrieved_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, records)

        connection.commit()

    return len(records)


def load_environmental_data(facility_id=None):
    """Load saved environmental observations."""

    initialise_database()

    query = """
        SELECT *
        FROM environmental_observations
    """

    with get_connection() as connection:

        if facility_id is not None:

            result = pd.read_sql_query(
                query + " WHERE facility_id = ? ORDER BY date DESC",
                connection,
                params=(facility_id,),
            )

        else:

            result = pd.read_sql_query(
                query + " ORDER BY facility_id, date DESC",
                connection,
            )

    return result


if __name__ == "__main__":

    print("ARES ENVIRONMENTAL DATABASE")
    print("=" * 45)

    initialise_database()

    print("Database initialised successfully.")
    print(f"Database location: {DATABASE_PATH}")

    observations = load_environmental_data()

    print(f"Saved observations: {len(observations)}")

    print("Database test successful.")
