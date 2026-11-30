
from unittest.mock import patch
from Modules.ares_ai_data import get_facility_ai_evidence
from Modules.ares_ai_engine import ARESAIError
from Modules.ares_intelligence_service import generate_facility_intelligence


evidence = get_facility_ai_evidence("ARES-JAM-001")

# Simulate all configured AI models failing.
with patch(
    "Modules.ares_intelligence_service.generate_ai_assessment",
    side_effect=ARESAIError("Simulated total AI outage")
):
    result = generate_facility_intelligence(evidence)

print("AUTOMATIC FALLBACK TEST")
print("Mode:", result["mode"])
print("AI available:", result["ai_available"])
print("Fallback used:", result["fallback_used"])
print("Fallback reason:", result["fallback_reason"])
print("Assessment type:", result["assessment"]["assessment_type"])

assert result["mode"] == "RULE_BASED_FALLBACK"
assert result["ai_available"] is False
assert result["fallback_used"] is True
assert result["assessment"]["ai_generated"] is False

print("\nAUTOMATIC FALLBACK TEST PASSED")

