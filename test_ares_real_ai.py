
import json

from Modules.ares_ai_data import get_facility_ai_evidence
from Modules.ares_ai_engine import generate_ai_assessment


FACILITY_ID = "ARES-JAM-001"


def main():
    print("Retrieving real ARES facility evidence...")

    evidence = get_facility_ai_evidence(FACILITY_ID)

    print("Sending evidence to Gemini...")

    result = generate_ai_assessment(evidence)

    print("\n" + "=" * 65)
    print("ARES AI FACILITY INTELLIGENCE ASSESSMENT")
    print("=" * 65)

    print(f"Provider: {result['provider']}")
    print(f"Model: {result['model']}")

    print("\nAI ASSESSMENT:")
    print(json.dumps(
        result["assessment"],
        indent=4,
        ensure_ascii=False
    ))


if __name__ == "__main__":
    main()
