
"""
ARES Intelligence - Rule-Based Fallback Engine

Purpose:
Provide transparent, deterministic facility intelligence
when all configured AI providers are unavailable.

This module does not use generative AI and does not issue
official warnings or calculate an unvalidated risk score.
"""

from datetime import datetime, timezone


ENGINE_NAME = "ARES Rule-Based Intelligence Engine"
ENGINE_VERSION = "1.0"


def _add_finding(collection, category, message, evidence=None):
    """Add a structured finding with its supporting evidence."""
    collection.append({
        "category": category,
        "finding": message,
        "supporting_evidence": evidence or []
    })


def generate_fallback_assessment(evidence):
    """
    Generate a deterministic assessment from retrieved ARES evidence.

    Args:
        evidence: Evidence dictionary from get_facility_ai_evidence().

    Returns:
        Structured rule-based assessment.
    """

    if not isinstance(evidence, dict) or not evidence:
        raise ValueError(
            "A valid ARES evidence package is required."
        )

    facility = evidence.get("facility", {})

    if not isinstance(facility, dict):
        facility = {}

    facility_name = facility.get(
        "facility_name", "Unknown facility"
    )

    observations = evidence.get(
        "environmental_observations", []
    )

    elevation_records = evidence.get(
        "elevation_evidence", []
    )

    drainage_records = evidence.get(
        "drainage_assessment", []
    )

    storm_records = evidence.get(
        "historical_storm_features", []
    )

    alerts = evidence.get("managed_alerts", [])

    findings = []
    concerns = []
    recommendations = []
    missing_information = []

    # --------------------------------------------------------
    # 1. Operational status
    # --------------------------------------------------------

    operational_status = facility.get(
        "operational_status"
    )

    if operational_status:
        _add_finding(
            findings,
            "Operational status",
            f"Recorded facility status: {operational_status}.",
            ["master_assets.operational_status"]
        )
    else:
        missing_information.append(
            "Facility operational status is unavailable."
        )

    # --------------------------------------------------------
    # 2. Environmental observations
    # --------------------------------------------------------

    if observations:
        _add_finding(
            findings,
            "Environmental monitoring",
            (
                f"{len(observations)} historical environmental "
                "observation records were retrieved."
            ),
            ["environmental_observations"]
        )
    else:
        missing_information.append(
            "No environmental observation records were retrieved."
        )

    if observations:
        observation_dates = [
            str(item.get("date"))
            for item in observations
            if item.get("date")
        ]

        if observation_dates:
            _add_finding(
                findings,
                "Observation coverage",
                (
                    "Retrieved observation dates range from "
                    f"{min(observation_dates)} to "
                    f"{max(observation_dates)}."
                ),
                ["environmental_observations.date"]
            )

    # --------------------------------------------------------
    # 3. Elevation
    # --------------------------------------------------------

    if elevation_records:
        elevation = elevation_records[0]
        elevation_m = elevation.get("elevation_m")

        if elevation_m is not None:
            _add_finding(
                findings,
                "Elevation evidence",
                f"Recorded elevation: {elevation_m} metres.",
                ["facility_elevations.elevation_m"]
            )
        else:
            missing_information.append(
                "Elevation record exists, but elevation value is missing."
            )
    else:
        missing_information.append(
            "No elevation record was retrieved."
        )

    # --------------------------------------------------------
    # 4. Drainage
    # --------------------------------------------------------

    if drainage_records:
        drainage = drainage_records[0]
        condition = drainage.get("drainage_condition")

        if condition and str(condition).strip().lower() != "unknown":
            _add_finding(
                findings,
                "Drainage assessment",
                f"Recorded drainage condition: {condition}.",
                ["facility_drainage.drainage_condition"]
            )
        else:
            concerns.append(
                "Drainage condition is recorded as unknown."
            )
            missing_information.append(
                "The actual drainage condition has not been established."
            )
            recommendations.append(
                "Arrange a site-specific drainage inspection."
            )
    else:
        missing_information.append(
            "No drainage assessment record was retrieved."
        )

    # --------------------------------------------------------
    # 5. Historical storm exposure
    # --------------------------------------------------------

    if storm_records:
        storm = storm_records[0]

        storm_count = storm.get("historical_storm_count")
        storms_50km = storm.get("storms_within_50km")
        closest_km = storm.get("closest_approach_km")

        if storm_count is not None:
            _add_finding(
                findings,
                "Historical storm evidence",
                (
                    f"{storm_count} historical storm tracks "
                    "were assessed for this facility."
                ),
                ["ares_historical_storm_features.historical_storm_count"]
            )

        if storms_50km is not None:
            _add_finding(
                findings,
                "Historical track proximity",
                (
                    f"{storms_50km} historical storm tracks "
                    "passed within 50 km."
                ),
                ["ares_historical_storm_features.storms_within_50km"]
            )

        if closest_km is not None:
            _add_finding(
                findings,
                "Closest historical approach",
                (
                    f"The closest recorded storm-track approach "
                    f"was {closest_km} km."
                ),
                ["ares_historical_storm_features.closest_approach_km"]
            )

        concerns.append(
            "Historical storm-track proximity does not establish "
            "facility damage or present-day hazard conditions."
        )
    else:
        missing_information.append(
            "Historical storm exposure features are unavailable."
        )

    # --------------------------------------------------------
    # 6. Managed alerts
    # --------------------------------------------------------

    if alerts:
        _add_finding(
            findings,
            "ARES managed alerts",
            (
                f"{len(alerts)} managed alert records were retrieved. "
                "Their recorded workflow statuses should be reviewed."
            ),
            ["managed_alerts"]
        )

        for alert in alerts:
            status = alert.get("status", "Unknown")
            priority = alert.get("priority", "Unknown")
            alert_type = alert.get("alert_type", "Unspecified")

            if str(status).lower() not in [
                "resolved", "closed"
            ]:
                concerns.append(
                    f"Alert review: {alert_type}; "
                    f"priority {priority}; status {status}."
                )
    else:
        missing_information.append(
            "No managed alert records were retrieved."
        )

    # --------------------------------------------------------
    # 7. Evidence completeness
    # --------------------------------------------------------

    if missing_information:
        recommendations.append(
            "Improve facility evidence completeness before "
            "making stronger vulnerability conclusions."
        )

    if not observations:
        recommendations.append(
            "Restore environmental observation coverage "
            "for this facility."
        )

    # --------------------------------------------------------
    # 8. Final assessment
    # --------------------------------------------------------

    assessment_time = datetime.now(
        timezone.utc
    ).isoformat()

    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "assessment_type": "RULE_BASED_FALLBACK",
        "ai_generated": False,
        "facility_name": facility_name,
        "assessment_timestamp_utc": assessment_time,
        "assessment_summary": (
            f"A rule-based evidence review was completed for "
            f"{facility_name}. "
            f"{len(findings)} evidence findings, "
            f"{len(concerns)} operational concerns, and "
            f"{len(missing_information)} evidence gaps were identified. "
            "This is not an AI-generated assessment or an official "
            "weather warning."
        ),
        "evidence_observed": findings,
        "operational_concerns": concerns,
        "recommended_actions": list(dict.fromkeys(recommendations)),
        "missing_information": missing_information,
        "confidence": "Not assigned",
        "confidence_explanation": (
            "The fallback engine applies deterministic evidence "
            "checks. It does not generate an AI confidence rating."
        ),
        "assessment_limitations": [
            "This assessment is rule-based, not AI-generated.",
            "Historical storm proximity does not prove facility damage.",
            "Historical observations are not necessarily live conditions.",
            "Recorded alerts are ARES workflow records, not official "
            "emergency agency warnings.",
            "No validated numerical risk score is calculated.",
            "Site-specific inspections may be necessary to establish "
            "actual facility vulnerability."
        ]
    }
