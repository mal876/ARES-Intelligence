
import pandas as pd


def explain_facility_assessment(row):
    """
    Generate a transparent, evidence-based explanation
    for an integrated ARES facility assessment.
    """

    explanations = []

    # Environmental exposure
    exposure = row.get("combined_exposure")

    if pd.notna(exposure):
        explanations.append(
            f"Environmental exposure is classified as {exposure}."
        )
    else:
        explanations.append(
            "Environmental exposure could not be assessed."
        )

    # Main environmental driver
    driver = row.get("main_exposure_driver")

    if pd.notna(driver) and driver not in ("Unknown", "None"):
        explanations.append(
            f"The main environmental exposure driver is {driver}."
        )

    # Rainfall evidence
    rainfall = row.get("rainfall_7day_mm")

    if pd.notna(rainfall):
        explanations.append(
            f"Seven-day accumulated rainfall is {rainfall:.2f} mm."
        )

    # Wind evidence
    wind = row.get("wind_7day_max_m_s")

    if pd.notna(wind):
        explanations.append(
            f"Maximum seven-day wind speed is {wind:.2f} m/s."
        )

    # Infrastructure vulnerability
    vulnerability = row.get("vulnerability_class")

    if pd.notna(vulnerability):
        explanations.append(
            f"Infrastructure vulnerability assessment: {vulnerability}."
        )
    else:
        explanations.append(
            "Infrastructure vulnerability has not been assessed."
        )

    # Evidence completeness
    evidence = row.get("vulnerability_evidence_status")

    if pd.notna(evidence) and evidence != "Complete":
        explanations.append(
            f"Vulnerability evidence is incomplete ({evidence})."
        )

    # Operational status
    operational_status = row.get("operational_status")

    if pd.notna(operational_status):
        explanations.append(
            f"Recorded operational status: {operational_status}."
        )

    # Combined assessment limitation
    risk_score = row.get("combined_risk_score")

    if pd.isna(risk_score):
        explanations.append(
            "No combined risk score has been generated because "
            "the available evidence does not yet support a "
            "complete integrated risk assessment."
        )

    return " ".join(explanations)


def add_assessment_explanations(assessments):
    """
    Add an explanation to every integrated facility assessment.
    """

    if assessments is None or assessments.empty:
        return assessments.copy() if assessments is not None else pd.DataFrame()

    results = assessments.copy()

    results["assessment_explanation"] = results.apply(
        explain_facility_assessment,
        axis=1,
    )

    return results
