
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd


DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "ares_environmental.db"
)


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)


def initialise_drainage_table():
    with get_connection() as connection:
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


def initialise_drainage_evidence_table():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS drainage_evidence (
                evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                facility_id TEXT NOT NULL,
                evidence_type TEXT NOT NULL,
                evidence_value TEXT,
                evidence_unit TEXT,
                geographic_scope TEXT NOT NULL DEFAULT 'Unknown',
                scope_description TEXT,
                distance_from_facility_m REAL,
                source_title TEXT,
                source_organisation TEXT,
                source_url TEXT,
                publication_date TEXT,
                evidence_date TEXT,
                evidence_level TEXT NOT NULL DEFAULT 'Unknown',
                confidence TEXT NOT NULL DEFAULT 'Unverified',
                notes TEXT,
                recorded_at_utc TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_drainage_evidence_facility
            ON drainage_evidence (facility_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_drainage_evidence_type
            ON drainage_evidence (evidence_type)
        """)


def initialise_facility_drainage(facilities):
    initialise_drainage_table()

    records = [
        (facility_id, "Unknown")
        for facility_id in facilities["facility_id"].dropna().unique()
    ]

    with get_connection() as connection:
        connection.executemany("""
            INSERT OR IGNORE INTO facility_drainage (
                facility_id,
                drainage_condition
            )
            VALUES (?, ?)
        """, records)


def load_facility_drainage():
    initialise_drainage_table()

    with get_connection() as connection:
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
    allowed_conditions = ["Good", "Fair", "Poor", "Unknown"]
    allowed_confidence = ["High", "Medium", "Low", "Unverified"]

    if drainage_condition not in allowed_conditions:
        raise ValueError("Invalid drainage condition.")

    if drainage_confidence not in allowed_confidence:
        raise ValueError("Invalid drainage confidence.")

    assessed_at = datetime.now(timezone.utc).isoformat()

    initialise_drainage_table()

    with get_connection() as connection:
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


def save_drainage_evidence(
    facility_id,
    evidence_type,
    evidence_value=None,
    evidence_unit=None,
    geographic_scope="Unknown",
    scope_description=None,
    distance_from_facility_m=None,
    source_title=None,
    source_organisation=None,
    source_url=None,
    publication_date=None,
    evidence_date=None,
    evidence_level="Unknown",
    confidence="Unverified",
    notes=None
):
    allowed_types = [
        "Drainage condition",
        "Flood hazard",
        "Flood history",
        "Terrain",
        "Rainfall",
        "Other"
    ]

    allowed_scopes = [
        "Facility",
        "Site",
        "Buffer",
        "Watershed",
        "Parish",
        "National",
        "Regional",
        "Unknown"
    ]

    allowed_levels = [
        "Facility",
        "Parish",
        "National",
        "Regional",
        "Unknown"
    ]

    allowed_confidence = [
        "High",
        "Medium",
        "Low",
        "Unverified"
    ]

    if not facility_id:
        raise ValueError("facility_id is required.")

    if evidence_type not in allowed_types:
        raise ValueError("Invalid evidence type.")

    if geographic_scope not in allowed_scopes:
        raise ValueError("Invalid geographic scope.")

    if evidence_level not in allowed_levels:
        raise ValueError("Invalid evidence level.")

    if confidence not in allowed_confidence:
        raise ValueError("Invalid confidence value.")

    if distance_from_facility_m is not None:
        if distance_from_facility_m < 0:
            raise ValueError("Distance cannot be negative.")

    initialise_drainage_evidence_table()

    recorded_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO drainage_evidence (
                facility_id,
                evidence_type,
                evidence_value,
                evidence_unit,
                geographic_scope,
                scope_description,
                distance_from_facility_m,
                source_title,
                source_organisation,
                source_url,
                publication_date,
                evidence_date,
                evidence_level,
                confidence,
                notes,
                recorded_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            facility_id,
            evidence_type,
            evidence_value,
            evidence_unit,
            geographic_scope,
            scope_description,
            distance_from_facility_m,
            source_title,
            source_organisation,
            source_url,
            publication_date,
            evidence_date,
            evidence_level,
            confidence,
            notes,
            recorded_at
        ))

        return cursor.lastrowid


def load_drainage_evidence(
    facility_id=None,
    evidence_type=None
):
    initialise_drainage_evidence_table()

    query = "SELECT * FROM drainage_evidence WHERE 1=1"
    parameters = []

    if facility_id is not None:
        query += " AND facility_id = ?"
        parameters.append(facility_id)

    if evidence_type is not None:
        query += " AND evidence_type = ?"
        parameters.append(evidence_type)

    query += " ORDER BY facility_id, evidence_type, recorded_at_utc DESC"

    with get_connection() as connection:
        return pd.read_sql_query(query, connection, params=parameters)


if __name__ == "__main__":
    from Modules.data_loader import load_facilities

    facilities = load_facilities()

    initialise_facility_drainage(facilities)
    initialise_drainage_evidence_table()

    drainage = load_facility_drainage()
    evidence = load_drainage_evidence()

    print("\nARES DRAINAGE EVIDENCE REGISTER")
    print("--------------------------------")
    print("FACILITIES:", len(facilities))
    print("DRAINAGE SUMMARIES:", len(drainage))
    print("SOURCED EVIDENCE RECORDS:", len(evidence))

    print("\nDRAINAGE CONDITIONS:")
    print(drainage["drainage_condition"].value_counts().to_string())

    print("\nEVIDENCE BY TYPE:")
    if evidence.empty:
        print("No evidence records collected yet.")
    else:
        print(evidence["evidence_type"].value_counts().to_string())
