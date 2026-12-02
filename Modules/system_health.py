"""
ARES Intelligence - system health helpers.

Heartbeats let the dashboard show when the headless monitor last ran.
Nothing here reads or returns a secret; configuration is reported only as
set / not set.
"""

from __future__ import annotations

import os
import platform
import sqlite3
from datetime import datetime, timezone
from importlib import metadata

from Modules import alert_management as _am

PACKAGES = ["streamlit", "pandas", "numpy", "altair", "folium", "streamlit-folium", "requests", "google-genai", "reportlab"]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ensure(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS system_heartbeat (
            component TEXT PRIMARY KEY,
            last_run_utc TEXT NOT NULL,
            status TEXT NOT NULL,
            detail TEXT
        )
    """)


def record_heartbeat(component, status="ok", detail=""):
    with _am.get_connection() as connection:
        _ensure(connection)
        connection.execute(
            """
            INSERT INTO system_heartbeat (component, last_run_utc, status, detail)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(component) DO UPDATE SET
                last_run_utc = excluded.last_run_utc,
                status = excluded.status,
                detail = excluded.detail
            """,
            (component, _now(), status, (detail or "")[:300]),
        )


def get_heartbeats():
    """{component: {"last_run_utc", "status", "detail", "age_hours"}}"""
    with _am.get_connection() as connection:
        _ensure(connection)
        rows = connection.execute("SELECT * FROM system_heartbeat").fetchall()
    out = {}
    now = datetime.now(timezone.utc)
    for row in rows:
        try:
            age = (now - datetime.fromisoformat(row["last_run_utc"])).total_seconds() / 3600
        except ValueError:
            age = None
        out[row["component"]] = {"last_run_utc": row["last_run_utc"], "status": row["status"],
                                 "detail": row["detail"], "age_hours": age}
    return out


def table_counts():
    """[(table, rows)] for every table in the database, largest first."""
    with _am.get_connection() as connection:
        names = [r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts = [(n, connection.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]) for n in names]
    return sorted(counts, key=lambda x: (-x[1], x[0]))


def integrity_check():
    """Result of SQLite's quick integrity check: 'ok' or a description of the problem."""
    connection = sqlite3.connect(_am.DB_PATH)
    try:
        return "; ".join(str(r[0]) for r in connection.execute("PRAGMA quick_check").fetchall())
    finally:
        connection.close()


def database_size_mb():
    try:
        return round(os.path.getsize(_am.DB_PATH) / 1_048_576, 1)
    except OSError:
        return None


def gemini_configured():
    return bool(os.getenv("GEMINI_API_KEY"))


def package_versions():
    out = {"Python": platform.python_version(), "Platform": platform.system()}
    for name in PACKAGES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = "not installed"
    return out
