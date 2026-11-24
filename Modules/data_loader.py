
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
                ma.capacity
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

    return df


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


def update_facility_statuses(updates):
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
                SELECT ma.ares_asset_id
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

            updated_rows.append((row[0][0], item))

        for ares_asset_id, item in updated_rows:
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
