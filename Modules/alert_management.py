
import sqlite3
import json
import uuid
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

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialise_alert_management():
    """Create persistent alert-management tables."""

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS managed_alerts (
                alert_id TEXT PRIMARY KEY,
                alert_fingerprint TEXT NOT NULL UNIQUE,
                facility_id TEXT,
                ares_asset_id TEXT,
                facility_name TEXT,
                alert_type TEXT NOT NULL,
                priority TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'New',
                main_driver TEXT,
                assessment_date TEXT,
                message TEXT,
                explanation TEXT,
                assigned_to TEXT,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                acknowledged_at_utc TEXT,
                resolved_at_utc TEXT
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS alert_management_history (
                history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id TEXT NOT NULL,
                action TEXT NOT NULL,
                previous_value TEXT,
                new_value TEXT,
                notes TEXT,
                performed_by TEXT,
                created_at_utc TEXT NOT NULL,
                FOREIGN KEY (alert_id)
                    REFERENCES managed_alerts(alert_id)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_managed_alerts_status
            ON managed_alerts(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_managed_alerts_facility
            ON managed_alerts(ares_asset_id)
        """)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _clean(value):
    if value is None:
        return None

    try:
        import pandas as pd

        if pd.isna(value):
            return None
    except (ImportError, TypeError, ValueError):
        pass

    return str(value)


def _fingerprint(alert):
    """Stable identity for an alert across refreshes."""

    identity = [
        _clean(alert.get("ares_asset_id"))
        or _clean(alert.get("facility_id")),
        _clean(alert.get("alert_type")),
        _clean(alert.get("assessment_date")),
    ]

    return "|".join(identity)


def sync_generated_alerts(alerts):
    """
    Insert new generated alerts while preserving existing
    analyst-managed statuses and investigation records.
    """

    initialise_alert_management()

    if alerts is None or alerts.empty:
        return 0

    inserted = 0

    with get_connection() as connection:

        for _, row in alerts.iterrows():

            alert = row.to_dict()
            fingerprint = _fingerprint(alert)

            existing = connection.execute(
                """
                SELECT alert_id
                FROM managed_alerts
                WHERE alert_fingerprint = ?
                """,
                (fingerprint,),
            ).fetchone()

            if existing:
                continue

            now = _now()
            alert_id = str(uuid.uuid4())

            connection.execute(
                """
                INSERT INTO managed_alerts (
                    alert_id,
                    alert_fingerprint,
                    facility_id,
                    ares_asset_id,
                    facility_name,
                    alert_type,
                    priority,
                    status,
                    main_driver,
                    assessment_date,
                    message,
                    explanation,
                    created_at_utc,
                    updated_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'New',
                        ?, ?, ?, ?, ?, ?)
                """,
                (
                    alert_id,
                    fingerprint,
                    _clean(alert.get("facility_id")),
                    _clean(alert.get("ares_asset_id")),
                    _clean(alert.get("facility_name")),
                    _clean(alert.get("alert_type")),
                    _clean(alert.get("priority")),
                    _clean(alert.get("main_driver")),
                    _clean(alert.get("assessment_date")),
                    _clean(alert.get("message")),
                    _clean(alert.get("explanation")),
                    now,
                    now,
                ),
            )

            connection.execute(
                """
                INSERT INTO alert_management_history (
                    alert_id,
                    action,
                    new_value,
                    notes,
                    performed_by,
                    created_at_utc
                )
                VALUES (?, 'Created', 'New',
                        'Generated by ARES alert engine',
                        'ARES System', ?)
                """,
                (alert_id, now),
            )

            inserted += 1

    return inserted


def get_managed_alerts(status=None):
    initialise_alert_management()

    query = "SELECT * FROM managed_alerts"
    params = []

    if status and status != "All":
        query += " WHERE status = ?"
        params.append(status)

    query += """
        ORDER BY
        CASE priority
            WHEN 'Critical' THEN 4
            WHEN 'Warning' THEN 3
            WHEN 'Advisory' THEN 2
            ELSE 1
        END DESC,
        created_at_utc DESC
    """

    with get_connection() as connection:
        rows = connection.execute(
            query, params
        ).fetchall()

    return [dict(row) for row in rows]


def update_alert(
    alert_id,
    status=None,
    assigned_to=None,
    priority=None,
    notes=None,
    performed_by="ARES Analyst",
):
    """Update an alert and preserve an audit record."""

    initialise_alert_management()

    allowed_statuses = {
        "New",
        "Acknowledged",
        "Under Investigation",
        "Resolved",
    }

    if status is not None and status not in allowed_statuses:
        raise ValueError("Invalid alert status.")

    now = _now()

    with get_connection() as connection:

        current = connection.execute(
            """
            SELECT * FROM managed_alerts
            WHERE alert_id = ?
            """,
            (alert_id,),
        ).fetchone()

        if current is None:
            raise ValueError("Alert not found.")

        changes = {}

        if status is not None and status != current["status"]:
            changes["status"] = status

        if assigned_to is not None:
            assigned_to = assigned_to.strip() or None

            if assigned_to != current["assigned_to"]:
                changes["assigned_to"] = assigned_to

        if priority is not None:
            if priority not in {
                "Information",
                "Advisory",
                "Warning",
                "Critical",
            }:
                raise ValueError("Invalid alert priority.")

            if priority != current["priority"]:
                changes["priority"] = priority

        for field, new_value in changes.items():

            old_value = current[field]

            connection.execute(
                f"""
                UPDATE managed_alerts
                SET {field} = ?,
                    updated_at_utc = ?
                WHERE alert_id = ?
                """,
                (new_value, now, alert_id),
            )

            connection.execute(
                """
                INSERT INTO alert_management_history (
                    alert_id,
                    action,
                    previous_value,
                    new_value,
                    notes,
                    performed_by,
                    created_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    alert_id,
                    field,
                    _clean(old_value),
                    _clean(new_value),
                    notes,
                    performed_by,
                    now,
                ),
            )

        if status == "Acknowledged" and current["acknowledged_at_utc"] is None:
            connection.execute(
                """
                UPDATE managed_alerts
                SET acknowledged_at_utc = ?
                WHERE alert_id = ?
                """,
                (now, alert_id),
            )

        if status == "Resolved":
            connection.execute(
                """
                UPDATE managed_alerts
                SET resolved_at_utc = ?
                WHERE alert_id = ?
                """,
                (now, alert_id),
            )

        if notes and not changes:
            connection.execute(
                """
                INSERT INTO alert_management_history (
                    alert_id,
                    action,
                    notes,
                    performed_by,
                    created_at_utc
                )
                VALUES (?, 'Investigation note', ?, ?, ?)
                """,
                (alert_id, notes, performed_by, now),
            )

        connection.execute(
            """
            UPDATE managed_alerts
            SET updated_at_utc = ?
            WHERE alert_id = ?
            """,
            (now, alert_id),
        )


def get_alert_history(alert_id):
    initialise_alert_management()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM alert_management_history
            WHERE alert_id = ?
            ORDER BY created_at_utc DESC
            """,
            (alert_id,),
        ).fetchall()

    return [dict(row) for row in rows]


# Alert types that describe the state of the data rather than a hazard or an
# operational event. They are summarised on the Alerts page instead of being
# created as one managed alert per facility.
DATA_QUALITY_ALERT_TYPES = {
    "Infrastructure evidence advisory",
    "Environmental data-quality advisory",
}

# Every alert type the NASA POWER based alert engine can produce.
ENGINE_ALERT_TYPES = DATA_QUALITY_ALERT_TYPES | {
    "Heavy rainfall exposure advisory",
    "Wind exposure advisory",
    "Facility environmental exposure advisory",
    "Critical infrastructure disruption advisory",
}


def resolve_cleared_alerts(
    active_alerts,
    scope_types=(),
    scope_prefixes=(),
    reason="Condition no longer present in the latest ARES assessment.",
    performed_by="ARES System",
):
    """
    Close alerts whose condition has cleared.

    Only alerts that are still 'New' (nobody has acknowledged or started
    investigating them) and whose type is in scope are closed. An alert an
    analyst has acknowledged or is investigating is never closed automatically.

    active_alerts: DataFrame of the alerts that ARE currently generated for
    this scope. Any in-scope 'New' alert that is not in it is resolved.
    Callers must NOT call this for a feed that failed to refresh, otherwise an
    outage would look like 'all clear'.
    """

    initialise_alert_management()

    active = set()

    if active_alerts is not None and not active_alerts.empty:
        for _, row in active_alerts.iterrows():
            active.add(_fingerprint(row.to_dict()))

    scope_types = set(scope_types)
    scope_prefixes = tuple(scope_prefixes)
    now = _now()
    closed = 0

    with get_connection() as connection:

        candidates = connection.execute(
            """
            SELECT alert_id, alert_fingerprint, alert_type
            FROM managed_alerts
            WHERE status = 'New'
            """
        ).fetchall()

        for row in candidates:

            alert_type = row["alert_type"] or ""
            in_scope = (
                alert_type in scope_types
                or (scope_prefixes and alert_type.startswith(scope_prefixes))
            )

            if not in_scope or row["alert_fingerprint"] in active:
                continue

            connection.execute(
                """
                UPDATE managed_alerts
                SET status = 'Resolved',
                    resolved_at_utc = ?,
                    updated_at_utc = ?
                WHERE alert_id = ?
                """,
                (now, now, row["alert_id"]),
            )

            connection.execute(
                """
                INSERT INTO alert_management_history (
                    alert_id, action, previous_value, new_value,
                    notes, performed_by, created_at_utc
                )
                VALUES (?, 'status', 'New', 'Resolved', ?, ?, ?)
                """,
                (row["alert_id"], reason, performed_by, now),
            )

            closed += 1

    return closed
