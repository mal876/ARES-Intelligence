
import sqlite3
from pathlib import Path

import pandas as pd

from Modules.exposure_assessment import assess_facility_exposure
from Modules.infrastructure_vulnerability import (
    assess_infrastructure_vulnerability,
)


DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "Data"
    / "processed"
    / "ares_environmental.db"
)


def load_historical_context():
    """Load documented historical damage records from the master database."""

    if not DB_PATH.exists():
        return pd.DataFrame(
            columns=[
                "event_name",
                "event_year",
                "parish",
                "sector",
                "evidence_level",
                "confidence",
            ]
        )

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
    """Attach matching historical records without changing risk scores."""

    integrated = integrated.copy()

    integrated["historical_evidence_count"] = 0
    integrated["historical_events"] = "None recorded"
    integrated["historical_context_status"] = "No matching records"

    if integrated.empty:
        return integrated

    history = load_historical_context()

    if history.empty:
        return integrated

    for index, facility in integrated.iterrows():
        sector = facility.get("sector")
        parish = facility.get("parish")

        if pd.isna(sector):
            continue

        matches = history[
            history["sector"].astype(str).str.strip()
            == str(sector).strip()
        ]

        # Include national records and records for this parish.
        if pd.notna(parish):
            matches = matches[
                matches["parish"].isna()
                | (
                    matches["parish"].astype(str).str.strip()
                    == str(parish).strip()
                )
            ]
        else:
            matches = matches[matches["parish"].isna()]

        if matches.empty:
            continue

        events = (
            matches[["event_name", "event_year"]]
            .drop_duplicates()
        )

        event_names = []

        for row in events.itertuples(index=False):
            if pd.notna(row.event_year):
                event_names.append(
                    f"{row.event_name} ({int(row.event_year)})"
                )
            else:
                event_names.append(str(row.event_name))

        integrated.at[index, "historical_evidence_count"] = len(matches)
        integrated.at[index, "historical_events"] = ", ".join(event_names)
        integrated.at[index, "historical_context_status"] = (
            "Historical sector/parish context available"
        )

    return integrated


def _empty_assessment(columns=None):
    """Create a safe empty assessment with a facility identifier."""

    if columns is None:
        columns = []

    if "facility_id" not in columns:
        columns = ["facility_id", *columns]

    return pd.DataFrame(columns=columns)


def assess_integrated_risk(exposure=None, vulnerability=None):
    """
    Combine exposure, vulnerability and historical context.

    Historical records provide context only.
    No validated combined risk score is currently calculated.
    """

    if exposure is None:
        exposure = assess_facility_exposure()

    if vulnerability is None:
        vulnerability = assess_infrastructure_vulnerability()

    # Handle empty assessment results without breaking the dashboard.
    if exposure is None:
        exposure = _empty_assessment()

    if vulnerability is None:
        vulnerability = _empty_assessment()

    if not isinstance(exposure, pd.DataFrame):
        raise TypeError("Exposure assessment must return a DataFrame.")

    if not isinstance(vulnerability, pd.DataFrame):
        raise TypeError("Vulnerability assessment must return a DataFrame.")

    if exposure.empty and "facility_id" not in exposure.columns:
        exposure = _empty_assessment()

    if vulnerability.empty and "facility_id" not in vulnerability.columns:
        vulnerability = _empty_assessment()

    if "facility_id" not in exposure.columns:
        raise ValueError("Exposure data is missing facility_id.")

    if "facility_id" not in vulnerability.columns:
        raise ValueError("Vulnerability data is missing facility_id.")

    # Remove null identifiers before joining.
    exposure = exposure.dropna(subset=["facility_id"]).copy()
    vulnerability = vulnerability.dropna(subset=["facility_id"]).copy()

    if exposure["facility_id"].duplicated().any():
        raise ValueError(
            "Exposure data contains duplicate facility IDs."
        )

    if vulnerability["facility_id"].duplicated().any():
        raise ValueError(
            "Vulnerability data contains duplicate facility IDs."
        )

    # Merge using the shared JAM-### facility identifiers.
    integrated = exposure.merge(
        vulnerability,
        on="facility_id",
        how="outer",
        suffixes=("_exposure", "_vulnerability"),
        indicator=True,
        validate="one_to_one",
    )

    coverage_map = {
        "both": "Both assessments available",
        "left_only": "Exposure assessment only",
        "right_only": "Vulnerability assessment only",
    }

    integrated["assessment_coverage"] = (
        integrated["_merge"].map(coverage_map)
    )

    def determine_assessment_status(row):
        if row["_merge"] != "both":
            return "Incomplete - assessment missing"

        evidence = row.get("vulnerability_evidence_status")

        if pd.isna(evidence) or evidence != "Complete":
            return (
                "Preliminary - vulnerability evidence incomplete"
            )

        return "Evidence complete - risk methodology required"

    integrated["integrated_assessment_status"] = integrated.apply(
        determine_assessment_status,
        axis=1,
    )

    # Deliberately uncalculated until a validated combined methodology exists.
    integrated["combined_risk_score"] = pd.NA

    integrated["assessment_basis"] = (
        "Environmental exposure and infrastructure vulnerability "
        "are displayed separately. Historical damage records provide "
        "context only. No validated combined risk score is calculated."
    )

    integrated = integrated.drop(columns=["_merge"])

    # Attach historical context without influencing assessment scores.
    integrated = add_historical_context(integrated)

    if "exposure_rank" in integrated.columns:
        integrated = integrated.sort_values(
            "exposure_rank",
            na_position="last",
        )

    return integrated.reset_index(drop=True)


if __name__ == "__main__":
    results = assess_integrated_risk()

    print("\nARES INTEGRATED RISK ASSESSMENT")
    print("--------------------------------")

    print("FACILITIES INTEGRATED:", len(results))

    if results.empty:
        print("No assessment records are currently available.")

    else:
        display_columns = [
            "facility_id",
            "assessment_coverage",
            "integrated_assessment_status",
            "historical_evidence_count",
            "historical_context_status",
        ]

        available_columns = [
            column
            for column in display_columns
            if column in results.columns
        ]

        print("\nASSESSMENT SUMMARY:")
        print(
            results[available_columns]
            .head(15)
            .to_string(index=False)
        )

        print("\nASSESSMENT COVERAGE:")
        print(
            results["assessment_coverage"]
            .value_counts(dropna=False)
            .to_string()
        )

        print("\nINTEGRATED ASSESSMENT STATUS:")
        print(
            results["integrated_assessment_status"]
            .value_counts(dropna=False)
            .to_string()
        )

        print("\nCOMBINED RISK SCORE:")
        print("Not calculated - validated methodology required.")
