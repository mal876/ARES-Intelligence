import sqlite3
from pathlib import Path
from datetime import datetime, timezone


DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "Data"
    / "processed"
    / "ares_environmental.db"
)


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)


def initialise_master_asset_tables():
    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS master_assets (
                ares_asset_id TEXT PRIMARY KEY,
                facility_name TEXT NOT NULL,
                sector TEXT,
                facility_type TEXT,
                operator TEXT,
                parish TEXT,
                latitude REAL,
                longitude REAL,
                capacity TEXT,
                operational_status TEXT DEFAULT 'Unknown',
                criticality TEXT,
                coordinate_confidence TEXT,
                last_verified TEXT,
                source_reference TEXT,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS asset_id_crosswalk (
                crosswalk_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ares_asset_id TEXT NOT NULL,
                source_dataset TEXT NOT NULL,
                source_asset_id TEXT NOT NULL,
                match_method TEXT DEFAULT 'Unreviewed',
                match_confidence TEXT DEFAULT 'Unverified',
                notes TEXT,
                FOREIGN KEY (ares_asset_id)
                    REFERENCES master_assets (ares_asset_id),
                UNIQUE (
                    source_dataset,
                    source_asset_id
                )
            )
        """)

        conn.commit()


def load_master_assets():
    import pandas as pd

    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM master_assets
            ORDER BY ares_asset_id
            """,
            conn
        )


def load_asset_crosswalk():
    import pandas as pd

    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM asset_id_crosswalk
            ORDER BY ares_asset_id
            """,
            conn
        )


if __name__ == "__main__":
    initialise_master_asset_tables()

    assets = load_master_assets()
    crosswalk = load_asset_crosswalk()

    print("ARES MASTER ASSET REGISTER")
    print("Database:", DB_PATH)
    print("Master assets:", len(assets))
    print("Source ID links:", len(crosswalk))
    print("INITIALISATION COMPLETE")