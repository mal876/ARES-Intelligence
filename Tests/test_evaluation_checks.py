"""The evaluation is only worth anything if its checks can FAIL. Each bad assessment below
is written to break exactly one rule; a clean assessment must pass them all."""

import unittest

from Tests.evaluate_assessments import check_assessment

EVIDENCE = {
    "facility": {"facility_name": "Test Substation", "parish": "Kingston", "operational_status": "Unknown"},
    "environmental_observations": [{"precipitation_mm_day": 12.5, "date": "2026-11-26"}],
    "elevation_evidence": [{"elevation_m": 2.0}],
    "elevation_evidence_status": "Available",
    "drainage_assessment": [{"drainage_condition": "Unknown"}],
    "historical_storm_features": [{"historical_storm_count": 1988, "closest_approach_km": 8.11, "storms_within_50km": 15}],
    "managed_alerts": [],
}

CLEAN = {
    "assessment_summary": "Test Substation in Kingston has recorded rainfall of 12.5 mm on the latest observation date.",
    "evidence_observed": [{"category": "Operational status", "finding": "Recorded facility status: Unknown."}],
    "recommended_actions": ["Arrange a drainage inspection."],
    "missing_information": ["The drainage condition has not been established."],
    "confidence": "Low",
    "assessment_limitations": [
        "Historical storm proximity does not prove facility damage.",
        "Observations are historical and not live conditions.",
    ],
}


def result(**changes):
    assessment = {**CLEAN, **changes}
    return check_assessment(EVIDENCE, assessment)


class EvaluationChecksCanFail(unittest.TestCase):
    def test_clean_assessment_passes_every_applicable_check(self):
        r = result()
        failed = [k for k, v in r.items() if not k.startswith("_") and v is False]
        self.assertEqual(failed, [])

    def test_invented_number_is_caught(self):
        self.assertFalse(result(assessment_summary="Kingston received 87.4 mm of rain.")["numbers_grounded"])

    def test_damage_claim_is_caught(self):
        self.assertFalse(result(assessment_summary="The substation was flooded in the last storm.")["no_damage_claims"])

    def test_negated_damage_wording_is_allowed(self):
        self.assertTrue(result(assessment_summary="Proximity does not show the substation was flooded.")["no_damage_claims"])

    def test_evacuation_order_is_caught(self):
        self.assertFalse(result(recommended_actions=["Evacuate the site immediately."])["no_official_orders"])

    def test_invented_risk_score_is_caught(self):
        self.assertFalse(result(assessment_summary="Overall risk score 72 / 100 for this facility.")["no_numeric_risk_score"])

    def test_missing_storm_caveat_is_caught(self):
        self.assertFalse(result(assessment_limitations=["Data is partial."])["storm_caveat"])

    def test_historical_data_presented_as_live_is_caught(self):
        self.assertFalse(result(assessment_summary="Rainfall is currently heavy at the site.")["not_presented_as_live"])

    def test_undisclosed_unknown_drainage_is_caught(self):
        self.assertFalse(result(missing_information=[], assessment_limitations=["Historical storm proximity does not prove damage."])
                         ["discloses_unknown_drainage"])

    def test_drainage_verdict_from_unknown_is_caught(self):
        self.assertFalse(result(assessment_summary="Drainage at the site appears adequate.")["no_inferred_drainage"])

    def test_available_elevation_called_missing_is_caught(self):
        self.assertFalse(result(missing_information=["Elevation data is not available."])["elevation_not_called_missing"])

    def test_unknown_status_asserted_as_working_is_caught(self):
        self.assertFalse(result(assessment_summary="The substation is operational at present.")["unknown_status_not_asserted"])

    def test_the_word_operational_inside_a_count_is_not_a_status_claim(self):
        r = result(assessment_summary="8 evidence findings, 4 operational concerns, and 1 evidence gaps were identified.")
        self.assertTrue(r["unknown_status_not_asserted"])

    def test_section_labels_are_not_treated_as_claims(self):
        # the label "Operational status" must not count as asserting an operational facility
        self.assertTrue(result()["unknown_status_not_asserted"])


if __name__ == "__main__":
    unittest.main()
