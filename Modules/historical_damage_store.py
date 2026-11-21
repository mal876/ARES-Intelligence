
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "ares_environmental.db"
)

VALID_SECTORS = [
    "Electricity",
    "Water",
    "Telecommunications",
    "Transport",
    "Other",
    "Unknown"
]

VALID_EVIDENCE_LEVELS = [
    "Facility",
    "Parish",
    "National",
    "Regional",
    "Unknown"
]

VALID_CONFIDENCE = [
    "High",
    "Medium",
    "Low",
    "Unverified"
]


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)


def initialise_historical_damage_table():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS historical_damage (
                record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_name TEXT NOT NULL,
                event_year INTEGER NOT NULL,
                event_date TEXT,
                parish TEXT,
                sector TEXT NOT NULL,
                asset_type TEXT,
                facility_name TEXT,
                damage_description TEXT NOT NULL,
                quantity REAL,
                quantity_unit TEXT,
                damage_value REAL,
                currency TEXT,
                service_disruption TEXT,
                restoration_days REAL,
                evidence_level TEXT NOT NULL DEFAULT 'Unknown',
                source_title TEXT NOT NULL,
                source_url TEXT,
                source_page TEXT,
                confidence TEXT NOT NULL DEFAULT 'Unverified',
                notes TEXT,
                created_at_utc TEXT NOT NULL,
                UNIQUE (
                    event_name,
                    event_year,
                    sector,
                    source_title,
                    source_page,
                    damage_description
                )
            )
        """)
        conn.commit()


def save_historical_damage(record):
    required_fields = [
        "event_name",
        "event_year",
        "sector",
        "damage_description",
        "source_title"
    ]

    missing = [
        field for field in required_fields
        if record.get(field) in (None, "")
    ]

    if missing:
        raise ValueError(f"Missing required fields: {missing}")

    if record["sector"] not in VALID_SECTORS:
        raise ValueError("Invalid infrastructure sector")

    evidence_level = record.get("evidence_level", "Unknown")
    confidence = record.get("confidence", "Unverified")

    if evidence_level not in VALID_EVIDENCE_LEVELS:
        raise ValueError("Invalid evidence level")

    if confidence not in VALID_CONFIDENCE:
        raise ValueError("Invalid confidence level")

    created_at = datetime.now(timezone.utc).isoformat()

    fields = [
        "event_name", "event_year", "event_date", "parish",
        "sector", "asset_type", "facility_name",
        "damage_description", "quantity", "quantity_unit",
        "damage_value", "currency", "service_disruption",
        "restoration_days", "evidence_level", "source_title",
        "source_url", "source_page", "confidence", "notes",
        "created_at_utc"
    ]

    values = [
        record.get(field) for field in fields[:-1]
    ] + [created_at]

    placeholders = ", ".join(["?"] * len(fields))
    columns = ", ".join(fields)

    with get_connection() as conn:
        conn.execute(
            f"""
            INSERT OR IGNORE INTO historical_damage
            ({columns})
            VALUES ({placeholders})
            """,
            values
        )
        conn.commit()


def load_historical_damage(event_name=None, sector=None):
    query = "SELECT * FROM historical_damage WHERE 1=1"
    parameters = []

    if event_name:
        query += " AND event_name = ?"
        parameters.append(event_name)

    if sector:
        query += " AND sector = ?"
        parameters.append(sector)

    query += " ORDER BY event_year, event_name, parish"

    import pandas as pd

    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=parameters)


if __name__ == "__main__":
    initialise_historical_damage_table()

    print("ARES HISTORICAL DAMAGE DATABASE")
    print("DATABASE INITIALISED")

    records = load_historical_damage()
    print("EXISTING DAMAGE RECORDS:", len(records))
