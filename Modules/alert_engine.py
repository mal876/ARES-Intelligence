
import pandas as pd

from Modules.risk_engine import assess_integrated_risk
from Modules.explanations import add_assessment_explanations


def generate_alerts(assessments=None):
    """
    Generate evidence-based ARES analyst alerts.

    Environmental exposure is not treated as confirmed damage.
    Unknown operational status is not treated as a disruption.
    """

    if assessments is None:
        assessments = assess_integrated_risk()

    assessments = add_assessment_explanations(assessments)

    alerts = []

    for _, row in assessments.iterrows():

        facility_id = row.get("facility_id")
        facility_name = row.get("facility_name", "Unknown facility")
        exposure = row.get("combined_exposure")
        driver = row.get("main_exposure_driver")
        assessment_date = row.get("date")

        # Environmental exposure advisories
        exposure_priorities = {
            "Elevated": "Medium",
            "High": "High",
            "Very High": "High",
        }

        if exposure in exposure_priorities:
            alerts.append({
                "facility_id": facility_id,
                "facility_name": facility_name,
                "alert_type": "Environmental exposure advisory",
                "priority": exposure_priorities[exposure],
                "status": "Requires analyst review",
                "main_driver": driver,
                "assessment_date": assessment_date,
                "message": (
                    f"{exposure} environmental exposure"
                    + (
                        f", primarily driven by {driver.lower()}."
                        if pd.notna(driver)
                        else "."
                    )
                ),
                "explanation": row.get("assessment_explanation"),
            })

        # Incomplete infrastructure evidence
        evidence = row.get("vulnerability_evidence_status")

        if pd.isna(evidence) or evidence != "Complete":
            alerts.append({
                "facility_id": facility_id,
                "facility_name": facility_name,
                "alert_type": "Infrastructure evidence advisory",
                "priority": "Information",
                "status": "Evidence required",
                "main_driver": "Incomplete vulnerability evidence",
                "assessment_date": assessment_date,
                "message": (
                    f"Infrastructure vulnerability evidence requires "
                    f"further assessment: {evidence}."
                ),
                "explanation": (
                    "The facility's infrastructure vulnerability "
                    "has not been fully assessed. This is a data "
                    "completeness advisory, not a confirmed hazard "
                    "or operational disruption."
                ),
            })

        # Operational disruptions: only explicit recorded statuses
        operational_status = row.get("operational_status")

        if isinstance(operational_status, str):
            status = operational_status.strip().lower()

            if status in ("offline", "degraded"):
                alerts.append({
                    "facility_id": facility_id,
                    "facility_name": facility_name,
                    "alert_type": "Operational status advisory",
                    "priority": "High" if status == "offline" else "Medium",
                    "status": "Recorded operational issue",
                    "main_driver": "Operational status record",
                    "assessment_date": assessment_date,
                    "message": (
                        f"Recorded operational status is "
                        f"{operational_status}."
                    ),
                    "explanation": (
                        "This alert reflects the recorded facility "
                        "status. The status record should be verified "
                        "before operational decisions are made."
                    ),
                })

    columns = [
        "facility_id",
        "facility_name",
        "alert_type",
        "priority",
        "status",
        "main_driver",
        "assessment_date",
        "message",
        "explanation",
    ]

    return pd.DataFrame(alerts, columns=columns)
