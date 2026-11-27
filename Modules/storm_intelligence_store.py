from pathlib import Path
import sqlite3
import pandas as pd


# =========================================================
# DATABASE CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DB_PATH = (
    PROJECT_ROOT
    / "Data"
    / "processed"
    / "ares_environmental.db"
)


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# =========================================================
# DATABASE INITIALISATION
# =========================================================

def initialise_storm_intelligence_database():
    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS storm_events (
                storm_id TEXT PRIMARY KEY,
                storm_name TEXT NOT NULL,
                season INTEGER,
                basin TEXT,
                storm_type TEXT,
                start_date TEXT,
                end_date TEXT,
                minimum_pressure_hpa REAL,
                maximum_sustained_wind_kt REAL,
                maximum_sustained_wind_kmh REAL,
                source_title TEXT,
                source_organisation TEXT,
                source_url TEXT,
                research_status TEXT DEFAULT 'Not reviewed',
                confidence TEXT DEFAULT 'Unverified',
                notes TEXT,
                recorded_at_utc TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS storm_track_points (
                track_point_id INTEGER PRIMARY KEY AUTOINCREMENT,
                storm_id TEXT NOT NULL,
                observation_time_utc TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                classification TEXT,
                maximum_sustained_wind_kt REAL,
                maximum_sustained_wind_kmh REAL,
                central_pressure_hpa REAL,
                movement_direction_degrees REAL,
                movement_speed_kt REAL,
                source_title TEXT,
                source_organisation TEXT,
                source_url TEXT,
                confidence TEXT DEFAULT 'Unverified',
                notes TEXT,
                recorded_at_utc TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (storm_id)
                    REFERENCES storm_events(storm_id),
                UNIQUE (storm_id, observation_time_utc)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS storm_hazard_observations (
                observation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                storm_id TEXT NOT NULL,
                observation_time_utc TEXT,
                hazard_type TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                geographic_scope TEXT,
                location_description TEXT,
                observation_value REAL,
                observation_unit TEXT,
                observation_method TEXT,
                source_title TEXT,
                source_organisation TEXT,
                source_url TEXT,
                confidence TEXT DEFAULT 'Unverified',
                notes TEXT,
                recorded_at_utc TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (storm_id)
                    REFERENCES storm_events(storm_id)
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_track_storm_time
            ON storm_track_points (
                storm_id,
                observation_time_utc
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_hazard_storm_time
            ON storm_hazard_observations (
                storm_id,
                observation_time_utc
            )
        """)

        conn.commit()


# =========================================================
# STORM EVENT MANAGEMENT
# =========================================================

def save_storm_event(storm):
    required = ["storm_id", "storm_name"]

    for field in required:
        if not storm.get(field):
            raise ValueError(f"Missing required field: {field}")

    fields = [
        "storm_id",
        "storm_name",
        "season",
        "basin",
        "storm_type",
        "start_date",
        "end_date",
        "minimum_pressure_hpa",
        "maximum_sustained_wind_kt",
        "maximum_sustained_wind_kmh",
        "source_title",
        "source_organisation",
        "source_url",
        "research_status",
        "confidence",
        "notes",
    ]

    values = [storm.get(field) for field in fields]

    with get_connection() as conn:
        conn.execute(
            f"""
            INSERT INTO storm_events (
                {", ".join(fields)}
            )
            VALUES (
                {", ".join(["?"] * len(fields))}
            )
            ON CONFLICT(storm_id) DO UPDATE SET
                {", ".join(
                    f"{field} = excluded.{field}"
                    for field in fields
                    if field != "storm_id"
                )}
            """,
            values,
        )

        conn.commit()


def load_storm_events():
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM storm_events
            ORDER BY season DESC, storm_name
            """,
            conn,
        )


# =========================================================
# STORM TRACK MANAGEMENT
# =========================================================

def save_storm_track_points(points):
    if points.empty:
        return 0

    required = [
        "storm_id",
        "observation_time_utc",
        "latitude",
        "longitude",
    ]

    for field in required:
        if field not in points.columns:
            raise ValueError(
                f"Track data missing required column: {field}"
            )

    allowed = [
        "storm_id",
        "observation_time_utc",
        "latitude",
        "longitude",
        "classification",
        "maximum_sustained_wind_kt",
        "maximum_sustained_wind_kmh",
        "central_pressure_hpa",
        "movement_direction_degrees",
        "movement_speed_kt",
        "source_title",
        "source_organisation",
        "source_url",
        "confidence",
        "notes",
    ]

    points = points.reindex(columns=allowed)

    records = [
        tuple(
            None if pd.isna(value) else value
            for value in row
        )
        for row in points.itertuples(index=False, name=None)
    ]

    columns = ", ".join(allowed)
    placeholders = ", ".join(["?"] * len(allowed))

    with get_connection() as conn:
        conn.executemany(
            f"""
            INSERT INTO storm_track_points ({columns})
            VALUES ({placeholders})
            ON CONFLICT(storm_id, observation_time_utc)
            DO UPDATE SET
                {", ".join(
                    f"{field} = excluded.{field}"
                    for field in allowed
                    if field not in [
                        "storm_id",
                        "observation_time_utc",
                    ]
                )}
            """,
            records,
        )

        conn.commit()

    return len(records)


def load_storm_track_points(storm_id=None):
    query = """
        SELECT *
        FROM storm_track_points
    """

    params = ()

    if storm_id:
        query += """
            WHERE storm_id = ?
        """
        params = (storm_id,)

    query += """
        ORDER BY observation_time_utc
    """

    with get_connection() as conn:
        return pd.read_sql_query(
            query,
            conn,
            params=params,
        )


# =========================================================
# HAZARD OBSERVATION MANAGEMENT
# =========================================================

def save_storm_hazard_observations(observations):
    if observations.empty:
        return 0

    allowed = [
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

    required = ["storm_id", "hazard_type"]

    for field in required:
        if field not in observations.columns:
            raise ValueError(
                f"Hazard data missing required column: {field}"
            )

    observations = observations.reindex(columns=allowed)

    records = [
        tuple(
            None if pd.isna(value) else value
            for value in row
        )
        for row in observations.itertuples(index=False, name=None)
    ]

    columns = ", ".join(allowed)
    placeholders = ", ".join(["?"] * len(allowed))

    with get_connection() as conn:
        conn.executemany(
            f"""
            INSERT INTO storm_hazard_observations (
                {columns}
            )
            VALUES ({placeholders})
            """,
            records,
        )

        conn.commit()

    return len(records)


def load_storm_hazard_observations(storm_id=None):
    query = """
        SELECT *
        FROM storm_hazard_observations
    """

    params = ()

    if storm_id:
        query += """
            WHERE storm_id = ?
        """
        params = (storm_id,)

    query += """
        ORDER BY observation_time_utc
    """

    with get_connection() as conn:
        return pd.read_sql_query(
            query,
            conn,
            params=params,
        )


# =========================================================
# DATABASE SUMMARY
# =========================================================

def get_storm_database_summary():
    with get_connection() as conn:

        storms = pd.read_sql_query(
            "SELECT COUNT(*) AS total FROM storm_events",
            conn,
        ).iloc[0]["total"]

        track_points = pd.read_sql_query(
            "SELECT COUNT(*) AS total FROM storm_track_points",
            conn,
        ).iloc[0]["total"]

        observations = pd.read_sql_query(
            """
            SELECT COUNT(*) AS total
            FROM storm_hazard_observations
            """,
            conn,
        ).iloc[0]["total"]

    return {
        "storms": int(storms),
        "track_points": int(track_points),
        "hazard_observations": int(observations),
    }


if __name__ == "__main__":
    initialise_storm_intelligence_database()

    print("ARES Storm Intelligence database initialised.")

    print(get_storm_database_summary())

