
import pandas as pd

from Modules.exposure_assessment import assess_facility_exposure
from Modules.infrastructure_vulnerability import (
    assess_infrastructure_vulnerability,
)


def assess_integrated_risk(exposure=None, vulnerability=None):
    """
    Join environmental exposure and infrastructure vulnerability
    assessments by facility_id.

    This initial version does not calculate a combined risk score.
    It preserves incomplete evidence and identifies where further
    assessment is required.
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

    # Preserve all facilities, including unmatched records.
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
        "are displayed separately. No validated combined risk score "
        "has been calculated."
    )

    integrated = integrated.drop(columns=["_merge"])

    if "exposure_rank" in integrated.columns:
        integrated = integrated.sort_values(
            "exposure_rank",
            na_position="last",
        )

    return integrated.reset_index(drop=True)
