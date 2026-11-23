
import sqlite3
from pathlib import Path

import pandas as pd

from Modules.exposure_assessment import assess_facility_exposure
from Modules.infrastructure_vulnerability import (
    assess_infrastructure_vulnerability,
)


DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "ares_environmental.db"
)


def load_historical_context():
    """Load documented historical damage records."""

    if not DB_PATH.exists():
        return pd.DataFrame()

    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            """
            SELECT
                event_name,
                event_year,
                parish,
                sector,
                evidence_level,
                confidence
            FROM historical_damage
            """,
            conn,
        )


def add_historical_context(integrated):
    """Attach relevant historical records without scoring them."""

    history = load_historical_context()

    integrated["historical_evidence_count"] = 0
    integrated["historical_events"] = "None recorded"
    integrated["historical_context_status"] = "No matching records"

    if history.empty:
        return integrated

    for index, facility in integrated.iterrows():
        sector = facility.get("sector")
        parish = facility.get("parish")

        if pd.isna(sector):
            continue

        matches = history[
            history["sector"] == sector
        ]

        # Include national records and records for this parish.
        if pd.notna(parish):
            matches = matches[
                matches["parish"].isna()
                | (matches["parish"] == parish)
            ]
        else:
            matches = matches[matches["parish"].isna()]

        if matches.empty:
            continue

        events = (
            matches[["event_name", "event_year"]]
            .drop_duplicates()
        )

        event_names = [
            f"{row.event_name} ({int(row.event_year)})"
            for row in events.itertuples(index=False)
        ]

        integrated.at[index, "historical_evidence_count"] = len(matches)
        integrated.at[index, "historical_events"] = ", ".join(event_names)
        integrated.at[index, "historical_context_status"] = (
            "Historical sector/parish context available"
        )

    return integrated


def assess_integrated_risk(exposure=None, vulnerability=None):
    """
    Combine exposure, vulnerability and historical context.

    Historical records provide context only.
    They do not directly increase a facility's risk score.
    """

    if exposure is None:
        exposure = assess_facility_exposure()

    if vulnerability is None:
        vulnerability = assess_infrastructure_vulnerability()

    if "facility_id" not in exposure.columns:
        raise ValueError("Exposure data is missing facility_id.")

    if "facility_id" not in vulnerability.columns:
        raise ValueError("Vulnerability data is missing facility_id.")

    if exposure["facility_id"].duplicated().any():
        raise ValueError("Exposure data contains duplicate facility IDs.")

    if vulnerability["facility_id"].duplicated().any():
        raise ValueError("Vulnerability data contains duplicate facility IDs.")

    integrated = exposure.merge(
        vulnerability,
        on="facility_id",
        how="outer",
        suffixes=("_exposure", "_vulnerability"),
        indicator=True,
        validate="one_to_one",
    )

    integrated["assessment_coverage"] = integrated["_merge"].map({
        "both": "Both assessments available",
        "left_only": "Exposure assessment only",
        "right_only": "Vulnerability assessment only",
    })

    def determine_assessment_status(row):
        if row["_merge"] != "both":
            return "Incomplete - assessment missing"

        evidence = row.get("vulnerability_evidence_status")

        if pd.isna(evidence) or evidence != "Complete":
            return "Preliminary - vulnerability evidence incomplete"

        return "Evidence complete - risk methodology required"

    integrated["integrated_assessment_status"] = integrated.apply(
        determine_assessment_status,
        axis=1,
    )

    integrated["combined_risk_score"] = pd.NA

    integrated["assessment_basis"] = (
        "Environmental exposure and infrastructure vulnerability "
        "are displayed separately. Historical damage records provide "
        "context only. No validated combined risk score is calculated."
    )

    integrated = integrated.drop(columns=["_merge"])

    integrated = add_historical_context(integrated)

    if "exposure_rank" in integrated.columns:
        integrated = integrated.sort_values(
            "exposure_rank",
            na_position="last",
        )

    return integrated.reset_index(drop=True)
