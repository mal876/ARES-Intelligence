
import pandas as pd

from Modules.risk_engine import assess_integrated_risk
from Modules.explanations import add_assessment_explanations


# --------------------------------------------------
# ARES ALERT CONFIGURATION
# --------------------------------------------------

SEVERITY_LEVELS = {
    "Information": 1,
    "Advisory": 2,
    "Warning": 3,
    "Critical": 4,
}

EXPOSURE_SEVERITY = {
    "Moderate": "Information",
    "Elevated": "Advisory",
    "High": "Warning",
    "Very High": "Critical",
}

MAXIMUM_OBSERVATION_AGE_DAYS = 3


# --------------------------------------------------
# GENERAL HELPERS
# --------------------------------------------------

def _is_missing(value):
    """Safely identify missing values."""
    try:
        return pd.isna(value)
    except (TypeError, ValueError):
        return False


def _normalise_facility_id(value):
    """
    Standardise legacy facility IDs.

    Example:
        JAM-064     -> ARES-JAM-064
        ARES-JAM-064 -> ARES-JAM-064
    """

    if _is_missing(value):
        return None

    value = str(value).strip().upper()

    if value.startswith("JAM-"):
        return f"ARES-{value}"

    return value


def _latest_assessment_per_facility(assessments):
    """
    Retain only the latest assessment record for each
    master facility.

    Historical assessment records remain in the database.
    This function only filters the records used for
    current alert generation.
    """

    data = assessments.copy()

    if data.empty:
        return data

    if "date" not in data.columns:
        raise ValueError(
            "Assessment data must contain a 'date' column "
            "to identify the latest assessment."
        )

    data["_alert_assessment_date"] = pd.to_datetime(
        data["date"],
        errors="coerce",
        utc=True,
    )

    # Prefer the permanent ARES master asset ID.
    # Fall back to facility_id for legacy records.
    if "ares_asset_id" in data.columns:
        master_ids = data["ares_asset_id"]

        if "facility_id" in data.columns:
            master_ids = master_ids.where(
                master_ids.notna(),
                data["facility_id"],
            )
    else:
        master_ids = data["facility_id"]

    data["_alert_facility_key"] = master_ids.apply(
        _normalise_facility_id
    )

    data = data[
        data["_alert_facility_key"].notna()
    ].copy()

    # A facility without a valid assessment date cannot
    # reliably be identified as having the latest record.
    data = data[
        data["_alert_assessment_date"].notna()
    ].copy()

    data = data.sort_values(
        "_alert_assessment_date",
        ascending=False,
    )

    data = data.drop_duplicates(
        subset=["_alert_facility_key"],
        keep="first",
    )

    return data.drop(
        columns=[
            "_alert_assessment_date",
            "_alert_facility_key",
        ],
        errors="ignore",
    ).reset_index(drop=True)


# --------------------------------------------------
# ALERT RECORD BUILDER
# --------------------------------------------------

def _make_alert(
    row,
    alert_type,
    severity,
    status,
    driver,
    message,
    explanation,
):
    """Build a consistent ARES alert record."""

    facility_name = row.get("facility_name")

    if _is_missing(facility_name):
        facility_name = "Unknown facility"

    return {
        "facility_id": row.get("facility_id"),
        "ares_asset_id": row.get("ares_asset_id"),
        "facility_name": facility_name,
        "sector": row.get("sector"),
        "parish": row.get("parish"),
        "alert_type": alert_type,
        "priority": severity,
        "status": status,
        "main_driver": driver,
        "assessment_date": row.get("date"),
        "message": message,
        "explanation": explanation,
    }


# --------------------------------------------------
# DATA FRESHNESS
# --------------------------------------------------

def _check_data_freshness(
    row,
    maximum_age_days=MAXIMUM_OBSERVATION_AGE_DAYS,
):
    """
    Check the age of the latest environmental observation.

    This is an initial ARES operational rule, not an
    official meteorological data-freshness standard.
    """

    observation_date = row.get("date")

    if _is_missing(observation_date):
        return "Unknown"

    observation_date = pd.to_datetime(
        observation_date,
        errors="coerce",
        utc=True,
    )

    if pd.isna(observation_date):
        return "Unknown"

    current_date = pd.Timestamp.now(tz="UTC").normalize()

    age_days = (
        current_date - observation_date.normalize()
    ).days

    if age_days < 0:
        return "Unknown"

    if age_days > maximum_age_days:
        return "Stale"

    return "Current"


# --------------------------------------------------
# MAIN ALERT ENGINE
# --------------------------------------------------

def generate_alerts(assessments=None):
    """
    Generate current ARES environmental and infrastructure
    advisories using the latest assessment per facility.

    Exposure is not confirmed damage.
    Environmental observations are not official warnings.
    Unknown operational status is not treated as disruption.
    """

    if assessments is None:
        assessments = assess_integrated_risk()

    alert_columns = [
        "facility_id",
        "ares_asset_id",
        "facility_name",
        "sector",
        "parish",
        "alert_type",
        "priority",
        "status",
        "main_driver",
        "assessment_date",
        "message",
        "explanation",
    ]

    if assessments is None or assessments.empty:
        return pd.DataFrame(columns=alert_columns)

    # --------------------------------------------------
    # KEEP LATEST ASSESSMENT PER FACILITY
    # --------------------------------------------------

    assessments = _latest_assessment_per_facility(
        assessments
    )

    if assessments.empty:
        return pd.DataFrame(columns=alert_columns)

    # Add assessment explanations after selecting the
    # latest record for each facility.
    assessments = add_assessment_explanations(
        assessments.copy()
    )

    alerts = []

    for _, row in assessments.iterrows():

        facility_name = row.get(
            "facility_name",
            "Unknown facility",
        )

        if _is_missing(facility_name):
            facility_name = "Unknown facility"

        freshness = _check_data_freshness(row)

        # --------------------------------------------------
        # 1. ENVIRONMENTAL DATA-QUALITY ADVISORY
        # --------------------------------------------------

        if freshness == "Stale":

            alerts.append(_make_alert(
                row,
                "Environmental data-quality advisory",
                "Information",
                "Data requires updating",
                "Observation freshness",
                "Latest environmental observation is older "
                "than the configured freshness limit.",
                "This is a data-quality advisory. It does not "
                "indicate that a hazard is occurring.",
            ))

        elif freshness == "Unknown":

            alerts.append(_make_alert(
                row,
                "Environmental data-quality advisory",
                "Information",
                "Observation date unavailable",
                "Observation freshness",
                "Environmental observation date is missing "
                "or cannot be interpreted.",
                "Environmental exposure cannot be considered "
                "current until observation dates are verified.",
            ))

        # --------------------------------------------------
        # 2. HEAVY RAINFALL EXPOSURE ADVISORY
        # --------------------------------------------------

        rainfall = row.get("rainfall_exposure")

        if isinstance(rainfall, str) and rainfall in EXPOSURE_SEVERITY:

            severity = EXPOSURE_SEVERITY[rainfall]

            if freshness != "Current":
                severity = "Information"

            alerts.append(_make_alert(
                row,
                "Heavy rainfall exposure advisory",
                severity,
                "Requires analyst review",
                "Rainfall",
                f"{rainfall} rainfall exposure recorded "
                f"for {facility_name}.",
                "Based on the facility's existing rainfall "
                "exposure classification. This is not a "
                "confirmed flood event or official warning.",
            ))

        # --------------------------------------------------
        # 3. WIND EXPOSURE ADVISORY
        # --------------------------------------------------

        wind = row.get("wind_exposure")

        if isinstance(wind, str) and wind in EXPOSURE_SEVERITY:

            severity = EXPOSURE_SEVERITY[wind]

            if freshness != "Current":
                severity = "Information"

            alerts.append(_make_alert(
                row,
                "Wind exposure advisory",
                severity,
                "Requires analyst review",
                "Wind",
                f"{wind} wind exposure recorded "
                f"for {facility_name}.",
                "Based on the facility's existing wind "
                "exposure classification. This is not an "
                "official tropical cyclone warning.",
            ))

        # --------------------------------------------------
        # 4. FACILITY ENVIRONMENTAL EXPOSURE ADVISORY
        # --------------------------------------------------

        exposure = row.get("combined_exposure")

        if isinstance(exposure, str) and exposure in EXPOSURE_SEVERITY:

            severity = EXPOSURE_SEVERITY[exposure]

            if freshness != "Current":
                severity = "Information"

            driver = row.get("main_exposure_driver")

            alerts.append(_make_alert(
                row,
                "Facility environmental exposure advisory",
                severity,
                "Requires analyst review",
                driver,
                f"{exposure} combined environmental exposure "
                f"identified for {facility_name}.",
                row.get("assessment_explanation")
                or "Based on the existing facility exposure "
                "assessment. This does not confirm damage.",
            ))

        # --------------------------------------------------
        # 5. INFRASTRUCTURE EVIDENCE ADVISORY
        # --------------------------------------------------

        evidence = row.get("vulnerability_evidence_status")

        if _is_missing(evidence) or evidence != "Complete":

            evidence_label = (
                "Unknown"
                if _is_missing(evidence)
                else str(evidence)
            )

            alerts.append(_make_alert(
                row,
                "Infrastructure evidence advisory",
                "Information",
                "Evidence required",
                "Incomplete vulnerability evidence",
                "Infrastructure vulnerability evidence "
                f"requires further assessment: {evidence_label}.",
                "This is a data-completeness advisory, "
                "not a confirmed hazard or disruption.",
            ))

        # --------------------------------------------------
        # 6. CRITICAL INFRASTRUCTURE DISRUPTION ADVISORY
        # --------------------------------------------------

        operational_status = row.get("operational_status")

        if isinstance(operational_status, str):

            status = operational_status.strip().lower()

            if status in ("offline", "degraded"):

                severity = (
                    "Critical"
                    if status == "offline"
                    else "Warning"
                )

                alerts.append(_make_alert(
                    row,
                    "Critical infrastructure disruption advisory",
                    severity,
                    "Recorded operational issue",
                    "Operational status record",
                    f"Recorded operational status is "
                    f"{operational_status}.",
                    "This alert reflects a recorded facility "
                    "status. Verify the record before making "
                    "operational decisions.",
                ))

    result = pd.DataFrame(
        alerts,
        columns=alert_columns,
    )

    if result.empty:
        return result

    result["_severity_order"] = (
        result["priority"]
        .map(SEVERITY_LEVELS)
        .fillna(0)
    )

    result = result.sort_values(
        ["_severity_order", "assessment_date"],
        ascending=[False, False],
    )

    return result.drop(
        columns="_severity_order"
    ).reset_index(drop=True)


# --------------------------------------------------
# MODULE TEST
# --------------------------------------------------

if __name__ == "__main__":

    assessments = assess_integrated_risk()

    alerts = generate_alerts(assessments)

    print("\nARES ALERT ENGINE")
    print("----------------")

    print(
        "Assessment records supplied:",
        len(assessments),
    )

    print(
        "Unique facilities assessed:",
        assessments["ares_asset_id"].nunique()
        if "ares_asset_id" in assessments.columns
        else assessments["facility_id"].nunique(),
    )

    print(
        "Current facility alerts generated:",
        len(alerts),
    )

    if not alerts.empty:

        print("\nALERTS BY CATEGORY:")
        print(
            alerts["alert_type"]
            .value_counts()
            .to_string()
        )

        print("\nALERTS BY PRIORITY:")
        print(
            alerts["priority"]
            .value_counts()
            .to_string()
        )

        print("\nLATEST ASSESSMENT DATES:")
        print(
            alerts["assessment_date"]
            .value_counts()
            .to_string()
        )

        print("\nALERT SAMPLE:")
        print(
            alerts[
                [
                    "ares_asset_id",
                    "facility_name",
                    "alert_type",
                    "priority",
                    "assessment_date",
                ]
            ].head(15).to_string(index=False)
        )
    else:
        print("No alerts currently generated.")
