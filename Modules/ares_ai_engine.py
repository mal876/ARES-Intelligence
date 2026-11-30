
import json
import os
from typing import Any

from google import genai
from google.genai import types


# ============================================================
# ARES INTELLIGENCE - AI ENGINE
# Provider: Google Gemini
# Primary: Gemini 3.5 Flash
# Backup: Gemini 3.1 Flash Lite
# ============================================================

DEFAULT_MODEL = "gemini-3.5-flash"

FALLBACK_MODELS = [
    "gemini-3.1-flash-lite",
    "gemini-3.6-flash",
]

REQUEST_TIMEOUT_MS = 30_000
MAX_EVIDENCE_CHARACTERS = 30_000


class ARESAIError(Exception):
    """Raised when the ARES AI engine cannot complete an assessment."""


def get_ai_client():
    """Initialise Gemini with a bounded request timeout."""

    if not os.getenv("GEMINI_API_KEY"):
        raise ARESAIError(
            "GEMINI_API_KEY was not found. "
            "Check your Windows environment variables."
        )

    try:
        return genai.Client(
            http_options=types.HttpOptions(
                timeout=REQUEST_TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(
                    attempts=1
                ),
            )
        )
    except Exception as exc:
        raise ARESAIError(
            f"Could not initialise the AI provider: {exc}"
        ) from exc


def build_intelligence_prompt(evidence: dict) -> str:
    """Build an evidence-grounded ARES intelligence prompt."""

    evidence_json = json.dumps(
        evidence,
        indent=2,
        default=str
    )

    return f"""
You are the ARES Intelligence Analyst.

ARES means Atmospheric Risk & Emergency System.
It is an environmental hazard and critical infrastructure
intelligence platform focused on Jamaica.

Interpret the supplied evidence and produce a careful,
useful intelligence assessment.

IMPORTANT RULES:

1. Use only the evidence supplied.
2. Never invent measurements, events, locations, or incidents.
3. Do not claim a facility is damaged or disrupted unless
   evidence explicitly confirms this.
4. Distinguish measured observations from calculated indicators
   and AI-generated interpretations.
5. Historical storm proximity does not prove historical damage.
6. Do not present historical observations as live conditions.
7. Do not issue official weather warnings or emergency orders.
8. Identify missing information explicitly.
9. Give practical recommendations proportionate to evidence.
10. Do not manufacture numerical risk scores.
11. A record with a condition of "Unknown" means the record
    exists but its condition has not been established.
12. Do not describe available elevation evidence as missing.

Return a valid JSON object with these fields:

{{
  "facility_name": "Name of facility, if supplied",
  "assessment_summary": "Concise intelligence summary",
  "evidence_observed": [
    "Facts directly supported by the supplied evidence"
  ],
  "potential_threats": [
    "Potential threats supported by the evidence"
  ],
  "operational_concerns": [
    "Operational concerns supported by the evidence"
  ],
  "recommended_actions": [
    "Practical recommended actions"
  ],
  "missing_information": [
    "Important evidence that is unavailable"
  ],
  "confidence": "Low, Moderate, or High",
  "confidence_explanation": "Explain evidence limitations",
  "assessment_limitations": [
    "Important limitations of this assessment"
  ]
}}

Confidence must reflect evidence quality and completeness.

ARES EVIDENCE:

{evidence_json}
"""


def validate_assessment(response_text: str) -> dict:
    """Parse and validate the AI response."""

    if not response_text:
        raise ARESAIError("AI provider returned an empty response.")

    try:
        assessment = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise ARESAIError(
            "AI returned a response that was not valid JSON."
        ) from exc

    if not isinstance(assessment, dict):
        raise ARESAIError(
            "AI response was not a JSON object."
        )

    required_fields = [
        "facility_name",
        "assessment_summary",
        "evidence_observed",
        "potential_threats",
        "operational_concerns",
        "recommended_actions",
        "missing_information",
        "confidence",
        "confidence_explanation",
        "assessment_limitations",
    ]

    missing_fields = [
        field for field in required_fields
        if field not in assessment
    ]

    if missing_fields:
        raise ARESAIError(
            "AI response is missing required fields: "
            + ", ".join(missing_fields)
        )

    list_fields = [
        "evidence_observed",
        "potential_threats",
        "operational_concerns",
        "recommended_actions",
        "missing_information",
        "assessment_limitations",
    ]

    for field in list_fields:
        if not isinstance(assessment[field], list):
            raise ARESAIError(
                f"AI response field '{field}' must be a list."
            )

    if assessment["confidence"] not in [
        "Low", "Moderate", "High"
    ]:
        raise ARESAIError(
            "AI returned an invalid confidence classification."
        )

    return assessment


def generate_ai_assessment(
    evidence: dict,
    model: str = DEFAULT_MODEL
) -> dict[str, Any]:
    """
    Generate an AI-assisted intelligence assessment.

    Attempts the requested primary model first, followed by
    configured fallback models.

    Returns the model that successfully completed the assessment.
    """

    if not isinstance(evidence, dict) or not evidence:
        raise ARESAIError(
            "Valid, non-empty evidence must be supplied."
        )

    if not isinstance(model, str) or not model.strip():
        raise ARESAIError("A valid model name is required.")

    evidence_json = json.dumps(evidence, default=str)

    if len(evidence_json) > MAX_EVIDENCE_CHARACTERS:
        raise ARESAIError(
            "Evidence is too large. Supply a smaller "
            "facility-specific evidence package."
        )

    prompt = build_intelligence_prompt(evidence)

    # Avoid trying the same model more than once.
    model_sequence = list(dict.fromkeys(
        [model] + FALLBACK_MODELS
    ))

    try:
        client = get_ai_client()
    except ARESAIError:
        raise

    failures = []

    for attempt_number, selected_model in enumerate(
        model_sequence, start=1
    ):

        print(
            f"ARES AI: Attempt {attempt_number}/"
            f"{len(model_sequence)} using {selected_model}"
        )

        try:
            response = client.models.generate_content(
                model=selected_model,
                contents=prompt,
                config={
                    "response_mime_type": "application/json"
                }
            )

            assessment = validate_assessment(response.text)

            print(
                f"ARES AI: Assessment completed using "
                f"{selected_model}"
            )

            return {
                "provider": "Google Gemini",
                "model": selected_model,
                "primary_model": model,
                "fallback_used": selected_model != model,
                "assessment": assessment,
            }

        except Exception as exc:
            failures.append({
                "model": selected_model,
                "error": str(exc)[:500],
            })

            print(
                f"ARES AI: {selected_model} failed: {exc}"
            )

    failure_summary = "; ".join(
        f"{item['model']}: {item['error']}"
        for item in failures
    )

    raise ARESAIError(
        "All configured Gemini models failed. "
        "ARES evidence remains available, but no AI assessment "
        "was generated. Details: "
        + failure_summary
    )


if __name__ == "__main__":

    sample_evidence = {
        "facility_name": "ARES AI Test Facility",
        "country": "Jamaica",
        "assessment_type": "AI engine functionality test",
        "environmental_observations": {
            "rainfall_mm": 45,
            "observation_period": "Illustrative test data"
        },
        "historical_storm_exposure": {
            "storms_within_50km": 2,
            "note": "Illustrative test data only"
        },
        "operational_status": "Operational",
        "evidence_limitations": [
            "No verified damage records supplied",
            "No live weather observations supplied"
        ]
    }

    print("\nARES AI INTELLIGENCE ENGINE")
    print("=" * 50)

    try:
        result = generate_ai_assessment(sample_evidence)

        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False
        ))

        print("\nARES AI ASSESSMENT GENERATED SUCCESSFULLY.")

    except ARESAIError as exc:
        print(f"\nARES AI ERROR: {exc}")
