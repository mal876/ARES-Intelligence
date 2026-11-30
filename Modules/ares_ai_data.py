
import json
import sqlite3
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "Data" / "processed" / "ares_environmental.db"
STORM_FEATURES_PATH = (
    ROOT / "Data" / "processed" / "ares_historical_storm_features.csv"
)


class ARESDataError(Exception):
    """Raised when ARES facility evidence cannot be retrieved."""


def _records_to_dicts(df):
    """Convert a DataFrame into JSON-compatible records."""
    if df is None or df.empty:
        return []

    return json.loads(
        df.to_json(orient="records", date_format="iso")
    )


def get_facility_ai_evidence(ares_asset_id):
    """
    Retrieve existing ARES evidence for one master facility.

    Legacy elevation and drainage IDs are resolved through the
    reviewed JAM_REGISTER crosswalk.

    This function retrieves evidence only. It does not calculate
    a new risk score or create an official warning.
    """

    if not ares_asset_id:
        raise ARESDataError("A facility ID is required.")

    if not DB_PATH.exists():
        raise ARESDataError(f"ARES database not found: {DB_PATH}")

    with sqlite3.connect(DB_PATH) as conn:

        # 1. Master facility record
        facility_df = pd.read_sql_query(
            """
            SELECT *
            FROM master_assets
            WHERE ares_asset_id = ?
            LIMIT 1
            """,
            conn,
            params=(ares_asset_id,),
        )

        if facility_df.empty:
            raise ARESDataError(
                f"Facility not found: {ares_asset_id}"
            )

        facility = _records_to_dicts(facility_df)[0]

        # 2. Resolve the reviewed legacy Jamaica Register ID.
        crosswalk_df = pd.read_sql_query(
            """
            SELECT source_asset_id
            FROM asset_id_crosswalk
            WHERE ares_asset_id = ?
              AND source_dataset = 'JAM_REGISTER'
            LIMIT 1
            """,
            conn,
            params=(ares_asset_id,),
        )

        legacy_asset_id = None

        if not crosswalk_df.empty:
            legacy_asset_id = crosswalk_df.iloc[0]["source_asset_id"]

        # Environmental observations use ARES master IDs.
        environmental_df = pd.read_sql_query(
            """
            SELECT *
            FROM environmental_observations
            WHERE facility_id = ?
            ORDER BY date DESC
            LIMIT 10
            """,
            conn,
            params=(ares_asset_id,),
        )

        # 3. Elevation evidence uses the legacy ID where available.
        elevation_id = legacy_asset_id or ares_asset_id

        elevation_df = pd.read_sql_query(
            """
            SELECT *
            FROM facility_elevations
            WHERE facility_id = ?
            ORDER BY elevation_retrieved_at_utc DESC
            LIMIT 1
            """,
            conn,
            params=(elevation_id,),
        )

        # 4. Drainage assessment uses the same legacy ID.
        drainage_df = pd.read_sql_query(
            """
            SELECT *
            FROM facility_drainage
            WHERE facility_id = ?
            ORDER BY assessed_at_utc DESC
            LIMIT 1
            """,
            conn,
            params=(elevation_id,),
        )

        # 5. Managed alerts retain their recorded status.
        alerts_df = pd.read_sql_query(
            """
            SELECT *
            FROM managed_alerts
            WHERE ares_asset_id = ?
            ORDER BY assessment_date DESC, created_at_utc DESC
            LIMIT 10
            """,
            conn,
            params=(ares_asset_id,),
        )

    # 6. Historical storm features from the existing assessment file.
    storm_features = []

    if STORM_FEATURES_PATH.exists():
        storm_df = pd.read_csv(STORM_FEATURES_PATH)

        matching_storms = storm_df[
            storm_df["ares_asset_id"].astype(str)
            == str(ares_asset_id)
        ]

        storm_features = _records_to_dicts(matching_storms)

    # Explicitly identify evidence status.
    elevation_status = (
        "Available" if not elevation_df.empty else "Not available"
    )

    drainage_status = "Not available"

    if not drainage_df.empty:
        drainage_value = str(
            drainage_df.iloc[0].get("drainage_condition", "")
        ).strip()

        if drainage_value.lower() == "unknown":
            drainage_status = "Record available; condition unknown"
        else:
            drainage_status = "Assessment record available"

    # Assemble a clearly labelled evidence package.
    evidence = {
        "facility": facility,
        "identity_mapping": {
            "ares_asset_id": ares_asset_id,
            "jam_register_asset_id": legacy_asset_id,
            "mapping_source": (
                "asset_id_crosswalk / JAM_REGISTER"
                if legacy_asset_id
                else "No JAM_REGISTER mapping found"
            ),
        },
        "environmental_observations": _records_to_dicts(
            environmental_df
        ),
        "elevation_evidence": _records_to_dicts(elevation_df),
        "elevation_evidence_status": elevation_status,
        "drainage_assessment": _records_to_dicts(drainage_df),
        "drainage_evidence_status": drainage_status,
        "managed_alerts": _records_to_dicts(alerts_df),
        "historical_storm_features": storm_features,
        "evidence_notes": [
            "Environmental observations are historical retrieved records, "
            "not necessarily live conditions.",
            "Elevation and drainage records are retrieved through the "
            "JAM_REGISTER crosswalk where available.",
            "A drainage condition of Unknown means an assessment record "
            "exists but the condition has not been established.",
            "Historical storm-track proximity does not establish facility "
            "damage or operational disruption.",
            "Storm track wind is not a direct measurement of wind at the "
            "facility.",
            "Managed alert status is an ARES workflow status, not proof "
            "that an official warning was issued.",
            "Missing evidence must be identified rather than inferred.",
        ],
    }

    return evidence


if __name__ == "__main__":
    test_id = "ARES-JAM-001"

    result = get_facility_ai_evidence(test_id)

    print(f"\nFacility: {result['facility']['facility_name']}")
    print(f"Identity mapping: {result['identity_mapping']}")
    print(
        f"Environmental observations: "
        f"{len(result['environmental_observations'])}"
    )
    print(
        f"Elevation records: "
        f"{len(result['elevation_evidence'])}"
    )
    print(
        f"Elevation status: "
        f"{result['elevation_evidence_status']}"
    )
    print(
        f"Drainage records: "
        f"{len(result['drainage_assessment'])}"
    )
    print(
        f"Drainage status: "
        f"{result['drainage_evidence_status']}"
    )
    print(f"Managed alerts: {len(result['managed_alerts'])}")
    print(
        f"Historical storm feature records: "
        f"{len(result['historical_storm_features'])}"
    )

    print("\nEvidence retrieval successful.")
