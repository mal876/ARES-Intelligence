
from pathlib import Path
from datetime import date

import sqlite3
import pandas as pd

DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "Data"
    / "processed"
    / "ares_environmental.db"
)

CROSSWALK_DATASET = "JAM_REGISTER"

VALID_STATUSES = {
    "Operational",
    "Degraded",
    "Offline",
    "Unknown",
}


# A recorded status older than this is shown as ageing / stale. Operators
# should re-verify before relying on it. Thresholds are an ARES screening rule.
STATUS_CURRENT_DAYS = 14
STATUS_STALE_DAYS = 30


def add_status_freshness(df):
    """
    Add status_as_of, status_basis, status_age_days and status_freshness.

    The date used is last_verified when present, otherwise the time the status
    was recorded in ARES (labelled 'Recorded', not 'Verified').
    """

    df = df.copy()

    if df.empty:
        for column in (
            "status_as_of", "status_basis",
            "status_age_days", "status_freshness",
        ):
            df[column] = pd.NA
        return df

    today = pd.Timestamp.now(tz="UTC").normalize()

    verified_raw = (
        df["last_verified"].astype("object")
        if "last_verified" in df
        else pd.Series([None] * len(df), index=df.index, dtype="object")
    )
    verified = pd.to_datetime(
        verified_raw.mask(verified_raw.astype(str).str.strip() == ""),
        errors="coerce", utc=True
    )

    recorded_raw = (
        df["status_updated_at"]
        if "status_updated_at" in df
        else pd.Series([None] * len(df), index=df.index, dtype="object")
    )
    recorded = pd.to_datetime(
        recorded_raw, errors="coerce", utc=True, format="mixed"
    )

    as_of = verified.fillna(recorded).dt.normalize()
    age = (today - as_of).dt.days

    df["status_as_of"] = as_of.dt.strftime("%Y-%m-%d")
    df["status_basis"] = verified.notna().map(
        {True: "Verified", False: "Recorded"}
    ).where(as_of.notna(), "None")
    df["status_age_days"] = age

    def classify(row_status, row_age):
        if str(row_status) == "Unknown":
            return "No status"
        if pd.isna(row_age):
            return "Undated"
        if row_age <= STATUS_CURRENT_DAYS:
            return "Current"
        if row_age <= STATUS_STALE_DAYS:
            return "Ageing"
        return "Stale"

    df["status_freshness"] = [
        classify(s, a)
        for s, a in zip(df["operational_status"], age)
    ]

    return df


def _ensure_status_history_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS operational_status_history (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            ares_asset_id TEXT NOT NULL,
            previous_status TEXT,
            new_status TEXT NOT NULL,
            evidence_source TEXT,
            verified_date TEXT,
            changed_by TEXT,
            method TEXT,
            changed_at_utc TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_status_history_asset
        ON operational_status_history (ares_asset_id, changed_at_utc)
    """)


def record_status_history(
    conn,
    ares_asset_id,
    previous_status,
    new_status,
    evidence_source=None,
    verified_date=None,
    changed_by=None,
    method="Manual update",
):
    """Append one row to the status history using an open connection."""

    from datetime import datetime, timezone

    _ensure_status_history_table(conn)
    conn.execute(
        """
        INSERT INTO operational_status_history (
            ares_asset_id, previous_status, new_status, evidence_source,
            verified_date, changed_by, method, changed_at_utc
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ares_asset_id,
            None if previous_status is None else str(previous_status),
            str(new_status),
            evidence_source,
            verified_date,
            changed_by,
            method,
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ),
    )


def get_status_history(limit=50):
    """Most recent status changes, newest first, with facility names."""

    with get_connection() as conn:
        _ensure_status_history_table(conn)
        return pd.read_sql_query(
            """
            SELECT
                h.changed_at_utc,
                h.ares_asset_id,
                m.facility_name,
                h.previous_status,
                h.new_status,
                h.method,
                h.changed_by,
                h.verified_date,
                h.evidence_source
            FROM operational_status_history AS h
            LEFT JOIN master_assets AS m
                ON m.ares_asset_id = h.ares_asset_id
            ORDER BY h.history_id DESC
            LIMIT ?
            """,
            conn,
            params=(int(limit),),
        )


def get_connection():
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"ARES master database not found: {DB_PATH}"
        )

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_status_source_column(conn):
    columns = {
        row[1]
        for row in conn.execute(
            "PRAGMA table_info(master_assets)"
        ).fetchall()
    }

    if "operational_status_source" not in columns:
        conn.execute("""
            ALTER TABLE master_assets
            ADD COLUMN operational_status_source TEXT
        """)
        conn.commit()


def load_facilities():
    with get_connection() as conn:
        _ensure_status_source_column(conn)

        df = pd.read_sql_query(
            """
            SELECT
                COALESCE(
                    jam.source_asset_id,
                    ma.ares_asset_id
                ) AS facility_id,
                ma.ares_asset_id,
                ma.facility_name,
                ma.sector,
                ma.facility_type,
                ma.operator,
                ma.parish,
                ma.latitude,
                ma.longitude,
                ma.operational_status,
                ma.operational_status_source,
                ma.criticality,
                ma.source_reference,
                ma.coordinate_confidence,
                ma.last_verified,
                ma.capacity,
                ma.updated_at_utc AS status_updated_at
            FROM master_assets AS ma
            LEFT JOIN asset_id_crosswalk AS jam
                ON jam.ares_asset_id = ma.ares_asset_id
                AND jam.source_dataset = ?
            ORDER BY ma.ares_asset_id
            """,
            conn,
            params=(CROSSWALK_DATASET,)
        )

    for column in (
        "facility_id",
        "ares_asset_id",
        "operational_status",
        "operational_status_source",
        "last_verified",
    ):
        df[column] = df[column].astype("string")

    df["latitude"] = pd.to_numeric(
        df["latitude"], errors="coerce"
    )
    df["longitude"] = pd.to_numeric(
        df["longitude"], errors="coerce"
    )

    return add_status_freshness(df)


def filter_by_sector(df, sector):
    if sector == "All":
        return df.copy()

    return df[df["sector"] == sector].copy()


def _validate_update(update):
    required = {
        "facility_id",
        "status",
        "evidence_source",
    }

    missing = required - set(update)

    if missing:
        raise ValueError(
            f"Update is missing fields: {sorted(missing)}"
        )

    facility_id = str(update["facility_id"]).strip()
    status = str(update["status"]).strip()
    evidence_source = str(
        update["evidence_source"] or ""
    ).strip()

    if status not in VALID_STATUSES:
        raise ValueError(
            f"Invalid status for {facility_id}: {status}"
        )

    if status != "Unknown" and not evidence_source:
        raise ValueError(
            f"Evidence source required for {facility_id}"
        )

    verified_date = update.get("verified_date")

    if verified_date is None:
        verified_date = date.today().isoformat()

    verified_date = pd.to_datetime(
        verified_date, errors="raise"
    ).date().isoformat()

    return {
        "facility_id": facility_id,
        "status": status,
        "evidence_source": evidence_source,
        "verified_date": verified_date,
    }


def update_facility_statuses(updates, changed_by="ARES Analyst"):
    """
    Apply a validated batch of status updates directly to master_assets.
    facility_id may be a JAM_REGISTER ID or an ARES master ID.
    """

    if not updates:
        raise ValueError("No facility updates supplied.")

    validated = [_validate_update(item) for item in updates]
    ids = [item["facility_id"] for item in validated]

    if len(ids) != len(set(ids)):
        raise ValueError(
            "A batch cannot contain duplicate facility IDs."
        )

    updated_rows = []

    with get_connection() as conn:
        _ensure_status_source_column(conn)

        for item in validated:
            row = conn.execute(
                """
                SELECT ma.ares_asset_id, ma.operational_status
                FROM master_assets AS ma
                LEFT JOIN asset_id_crosswalk AS jam
                    ON jam.ares_asset_id = ma.ares_asset_id
                    AND jam.source_dataset = ?
                WHERE ma.ares_asset_id = ?
                   OR jam.source_asset_id = ?
                """,
                (
                    CROSSWALK_DATASET,
                    item["facility_id"],
                    item["facility_id"],
                )
            ).fetchall()

            if len(row) == 0:
                raise ValueError(
                    f"Facility not found: {item['facility_id']}"
                )

            if len(row) > 1:
                raise ValueError(
                    f"Facility ID is ambiguous: {item['facility_id']}"
                )

            updated_rows.append((row[0][0], row[0][1], item))

        for ares_asset_id, old_status, item in updated_rows:
            conn.execute(
                """
                UPDATE master_assets
                SET operational_status = ?,
                    operational_status_source = ?,
                    last_verified = ?,
                    updated_at_utc = CURRENT_TIMESTAMP
                WHERE ares_asset_id = ?
                """,
                (
                    item["status"],
                    item["evidence_source"] or None,
                    item["verified_date"],
                    ares_asset_id,
                )
            )

            record_status_history(
                conn,
                ares_asset_id,
                old_status,
                item["status"],
                evidence_source=item["evidence_source"] or None,
                verified_date=item["verified_date"],
                changed_by=changed_by,
                method="Manual update",
            )

        conn.commit()

    result = load_facilities()
    return result[result["facility_id"].isin(ids)].copy()


def update_facility_status(
    facility_id,
    status,
    evidence_source,
    verified_date=None,
):
    update = {
        "facility_id": facility_id,
        "status": status,
        "evidence_source": evidence_source,
        "verified_date": verified_date,
    }

    result = update_facility_statuses([update])
    return result.iloc[0]
