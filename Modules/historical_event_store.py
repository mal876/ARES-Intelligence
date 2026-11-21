
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "ares_environmental.db"
)


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)


def initialise_event_table():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS historical_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_name TEXT NOT NULL,
                event_year INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                event_date TEXT,
                report_status TEXT NOT NULL DEFAULT 'Not reviewed',
                primary_source TEXT,
                source_url TEXT,
                research_notes TEXT,
                created_at_utc TEXT NOT NULL,
                UNIQUE(event_name, event_year)
            )
        """)
        conn.commit()


def add_historical_event(
    event_name,
    event_year,
    event_type,
    event_date=None,
    primary_source=None,
    source_url=None,
    research_notes=None
):
    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO historical_events (
                event_name,
                event_year,
                event_type,
                event_date,
                primary_source,
                source_url,
                research_notes,
                created_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            event_name,
            event_year,
            event_type,
            event_date,
            primary_source,
            source_url,
            research_notes,
            created_at
        ))
        conn.commit()


def load_historical_events():
    import pandas as pd

    with get_connection() as conn:
        return pd.read_sql_query("""
            SELECT *
            FROM historical_events
            ORDER BY event_year, event_name
        """, conn)




def update_event_research_status(
    event_name,
    event_year,
    report_status,
    primary_source=None,
    source_url=None,
    research_notes=None
):
    valid_statuses = [
        "Not reviewed",
        "Source located",
        "Report reviewed",
        "Data extracted",
        "No report found"
    ]

    if report_status not in valid_statuses:
        raise ValueError(
            f"Invalid report status. Choose from: {valid_statuses}"
        )

    with get_connection() as conn:
        conn.execute("""
            UPDATE historical_events
            SET report_status = ?,
                primary_source = COALESCE(?, primary_source),
                source_url = COALESCE(?, source_url),
                research_notes = COALESCE(?, research_notes)
            WHERE event_name = ? AND event_year = ?
        """, (
            report_status,
            primary_source,
            source_url,
            research_notes,
            event_name,
            event_year
        ))
        conn.commit()



if __name__ == "__main__":
    initialise_event_table()

    initial_events = [
        ("Hurricane Gilbert", 1988, "Hurricane", "1988-09-12"),
        ("Hurricane Michelle", 2001, "Hurricane", None),
        ("Hurricane Ivan", 2004, "Hurricane", "2004-09-10"),
        ("Hurricane Dennis", 2005, "Hurricane", "2005-07-07"),
        ("Hurricane Emily", 2005, "Hurricane", "2005-07-16"),
        ("Hurricane Wilma", 2005, "Hurricane", None),
        ("Hurricane Dean", 2007, "Hurricane", "2007-08-19"),
        ("Tropical Storm Gustav", 2008, "Tropical Storm", "2008-08-28"),
        ("Tropical Storm Nicole", 2010, "Tropical Storm", "2010-09-29"),
        ("Hurricane Sandy", 2012, "Hurricane", "2012-10-24"),
        ("Hurricane Beryl", 2024, "Hurricane", "2024-07-03"),
        ("Hurricane Melissa", 2025, "Hurricane", "2025-10-28"),
    ]

    for name, year, event_type, event_date in initial_events:
        add_historical_event(
            event_name=name,
            event_year=year,
            event_type=event_type,
            event_date=event_date
        )

    events = load_historical_events()

    print("ARES HISTORICAL EVENT REGISTER")
    print("EVENTS REGISTERED:", len(events))
    print(events[["event_name", "event_year", "event_type"]].to_string(index=False))
