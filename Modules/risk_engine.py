
import sqlite3
from pathlib import Path

import pandas as pd

from Modules.exposure_assessment import assess_facility_exposure
from Modules.infrastructure_vulnerability import (
    assess_infrastructure_vulnerability,
)
from Modules.master_asset_store import load_master_assets


DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "Data"
    / "processed"
    / "ares_environmental.db"
)


def normalize_facility_id(value):
    """Convert legacy JAM IDs to the official ARES asset ID format."""

    if pd.isna(value):
        return None

    value = str(value).strip()

    if value.startswith("JAM-"):
        return "ARES-" + value

    return value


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

        events = matches[
            ["event_name", "event_year"]
        ].drop_duplicates()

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


def add_master_asset_details(integrated):
    """Attach authoritative master asset details to every assessment."""

    integrated = integrated.copy()

    if integrated.empty:
        return integrated

    assets = load_master_assets()

    if assets is None or assets.empty:
        raise ValueError("Master asset database contains no facilities.")

    if "ares_asset_id" not in assets.columns:
        raise ValueError("Master assets are missing ares_asset_id.")

    if "facility_id" not in integrated.columns:
        raise ValueError("Integrated assessment is missing facility_id.")

    assets = assets.copy()

    assets["ares_asset_id"] = (
        assets["ares_asset_id"].astype(str).str.strip()
    )

    if assets["ares_asset_id"].duplicated().any():
        raise ValueError("Master asset database contains duplicate asset IDs.")

    integrated["facility_id"] = (
        integrated["facility_id"].astype(str).str.strip()
    )

    # Create matching keys without changing the original facility IDs.
    integrated["_asset_match_id"] = (
        integrated["facility_id"].apply(normalize_facility_id)
    )

    assets["_asset_match_id"] = assets["ares_asset_id"]

    # Bring in the authoritative master asset information.
    integrated = integrated.merge(
        assets.drop(columns=["ares_asset_id"]),
        on="_asset_match_id",
        how="left",
        suffixes=("", "_master"),
        validate="many_to_one",
    )

    # Where exposure data already has a column, fill missing values
    # from the corresponding master asset column.
    for column in assets.columns:
        if column in ("_asset_match_id", "ares_asset_id"):
            continue

        master_column = f"{column}_master"

        if master_column in integrated.columns:
            if column not in integrated.columns:
                integrated[column] = integrated[master_column]
            else:
                integrated[column] = integrated[column].combine_first(
                    integrated[master_column]
                )

            integrated = integrated.drop(columns=[master_column])

    # Always use the official master asset identifier.
    asset_lookup = assets.set_index("_asset_match_id")["ares_asset_id"]

    integrated["ares_asset_id"] = (
        integrated["_asset_match_id"].map(asset_lookup)
    )

    integrated = integrated.drop(columns=["_asset_match_id"])

    return integrated


def assess_integrated_risk(exposure=None, vulnerability=None):
    """
    Combine exposure, vulnerability and historical context.

    Vulnerability is facility-level evidence and does not require
    a matching environmental observation date.

    Historical records provide context only.
    No validated combined risk score is currently calculated.
    """

    if exposure is None:
        exposure = assess_facility_exposure()

    if vulnerability is None:
        vulnerability = assess_infrastructure_vulnerability()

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

    exposure = exposure.dropna(subset=["facility_id"]).copy()
    vulnerability = vulnerability.dropna(subset=["facility_id"]).copy()

    # Normalize IDs in temporary columns for matching.
    exposure["_asset_match_id"] = (
        exposure["facility_id"].apply(normalize_facility_id)
    )

    vulnerability["_asset_match_id"] = (
        vulnerability["facility_id"].apply(normalize_facility_id)
    )

    if exposure.duplicated(
        ["facility_id", "date"]
    ).any() if "date" in exposure.columns else exposure["facility_id"].duplicated().any():
        raise ValueError(
            "Exposure data contains duplicate facility assessment records."
        )

    if vulnerability["_asset_match_id"].duplicated().any():
        raise ValueError(
            "Vulnerability data contains duplicate facility records."
        )

    # Vulnerability is one record per facility.
    # Attach it to every dated exposure record for that facility.
    vulnerability_for_merge = vulnerability.drop(
        columns=["facility_id"],
        errors="ignore",
    )

    integrated = exposure.merge(
        vulnerability_for_merge,
        on="_asset_match_id",
        how="left",
        suffixes=("_exposure", "_vulnerability"),
        indicator=True,
        validate="many_to_one",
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

    integrated = integrated.drop(
        columns=["_merge", "_asset_match_id"]
    )

    # Restore authoritative master asset details.
    integrated = add_master_asset_details(integrated)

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

    print("ASSESSMENT RECORDS:", len(results))

    if results.empty:
        print("No assessment records are currently available.")

    else:
        display_columns = [
            "facility_id",
            "ares_asset_id",
            "facility_name",
            "date",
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

        print("\nMISSING FACILITY NAMES:")
        print(results["facility_name"].isna().sum())

        print("\nUNIQUE MASTER ASSETS:")
        print(results["ares_asset_id"].nunique())

        print("\nCOMBINED RISK SCORE:")
        print("Not calculated - validated methodology required.")
