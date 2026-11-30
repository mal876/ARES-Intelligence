
"""
ARES Intelligence - Unified Intelligence Service

Attempts AI-generated intelligence first.
If all configured AI models fail, returns a clearly
labelled rule-based evidence assessment.
"""

from Modules.ares_ai_engine import (
    generate_ai_assessment,
    ARESAIError,
)

from Modules.ares_fallback_engine import (
    generate_fallback_assessment,
)


def generate_facility_intelligence(evidence):
    """
    Generate facility intelligence using AI with a
    deterministic fallback when AI is unavailable.
    """

    if not isinstance(evidence, dict) or not evidence:
        raise ValueError(
            "A valid ARES evidence package is required."
        )

    try:
        ai_result = generate_ai_assessment(evidence)

        return {
            "service": "ARES Unified Intelligence Service",
            "mode": "AI",
            "ai_available": True,
            "fallback_used": False,
            "fallback_reason": None,
            "assessment": ai_result.get("assessment"),
            "provider": ai_result.get("provider"),
            "model": ai_result.get("model"),
        }

    except ARESAIError as ai_error:
        fallback_result = generate_fallback_assessment(
            evidence
        )

        return {
            "service": "ARES Unified Intelligence Service",
            "mode": "RULE_BASED_FALLBACK",
            "ai_available": False,
            "fallback_used": True,
            "fallback_reason": str(ai_error),
            "assessment": fallback_result,
            "provider": None,
            "model": None,
        }
