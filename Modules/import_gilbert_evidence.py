
from Modules.historical_damage_store import (
    initialise_historical_damage_table,
    save_historical_damage,
    load_historical_damage,
)


EVENT_NAME = "Gilbert"
EVENT_YEAR = 1988
EVENT_DATE = "1988-09-12"

SOURCE_TITLE = (
    "Jamaica - Emergency Reconstruction Import Loan, "
    "Technical Annex"
)

SOURCE_URL = (
    "https://documents.worldbank.org/"
)



RECORDS = [
    {
        "sector": "Electricity",
        "asset_type": "Electricity distribution network",
        "damage_description": (
            "Hurricane damage uprooted electricity poles and "
            "trees and debris brought down distribution lines."
        ),
        "service_disruption": (
            "Electricity distribution services were disrupted."
        ),
        "evidence_level": "National",
        "confidence": "Medium",
        "source_page": "Page to verify",
        "notes": (
            "National-level historical finding. "
            "Not attributed to an individual facility."
        ),
    },
    {
        "sector": "Telecommunications",
        "asset_type": "Telecommunications network",
        "damage_description": (
            "Damage to telecommunications poles and lines."
        ),
        "service_disruption": (
            "Telecommunications services were disrupted."
        ),
        "evidence_level": "National",
        "confidence": "Medium",
        "source_page": "Page to verify",
        "notes": (
            "National-level historical finding. "
            "Specific locations and quantities require verification."
        ),
    },
    {
        "sector": "Water",
        "asset_type": "Water supply infrastructure",
        "damage_description": (
            "Landslides damaged pipelines."
        ),
        "service_disruption": (
            "Water supply was disrupted by electricity outages "
            "and landslide-damaged pipelines."
        ),
        "evidence_level": "National",
        "confidence": "Medium",
        "source_page": "Page to verify",
        "notes": (
            "Records both physical pipeline damage and "
            "the wider water supply disruption."
        ),
    },
    {
        "sector": "Other",
        "asset_type": "Other",
        "damage_description": (
            "Other."
        ),
        "service_disruption": None,
        "evidence_level": "National",
        "confidence": "Medium",
        "source_page": "Page to verify",
        "notes": (
            "No individual health facility identified in this record."
        ),
    },
    {
        "sector": "Other",
        "asset_type": "Schools",
        "damage_description": (
            "The report documents damage to schools, "
            "including schools used as emergency shelters."
        ),
        "service_disruption": None,
        "evidence_level": "National",
        "confidence": "Medium",
        "source_page": "Page to verify",
        "notes": (
            "Education infrastructure is classified as Other "
            "because the current database has no Education sector."
        ),
    },
    {
        "sector": "Transport",
        "asset_type": "Road network",
        "damage_description": (
            "Roads required urgent clearing following the hurricane."
        ),
        "service_disruption": (
            "Road access was affected by debris and obstruction."
        ),
        "evidence_level": "National",
        "confidence": "Medium",
        "source_page": "Page to verify",
        "notes": (
            "The report describes road clearing requirements. "
            "This record does not claim widespread structural "
            "road destruction."
        ),
    },
    {
        "sector": "Other",
        "asset_type": "Drainage and gullies",
        "damage_description": (
            "Drainage channels and gullies were blocked."
        ),
        "service_disruption": None,
        "evidence_level": "National",
        "confidence": "Medium",
        "source_page": "Page to verify",
        "notes": (
            "Environmental and drainage impact. "
            "Specific drainage assets were not identified."
        ),
    },
]


def main():
    initialise_historical_damage_table()

    print("Importing Gilbert historical evidence...")

    inserted_or_existing = 0

    for item in RECORDS:
        record = {
            "event_name": EVENT_NAME,
            "event_year": EVENT_YEAR,
            "event_date": EVENT_DATE,
            "parish": None,
            "sector": item["sector"],
            "asset_type": item["asset_type"],
            "facility_name": None,
            "damage_description": item["damage_description"],
            "quantity": None,
            "quantity_unit": None,
            "damage_value": None,
            "currency": None,
            "service_disruption": item["service_disruption"],
            "restoration_days": None,
            "evidence_level": item["evidence_level"],
            "source_title": SOURCE_TITLE,
            "source_url": SOURCE_URL,
            "source_page": item["source_page"],
            "confidence": item["confidence"],
            "notes": item["notes"],
        }

        save_historical_damage(record)
        inserted_or_existing += 1

    results = load_historical_damage(event_name=EVENT_NAME)

    print("\nGILBERT EVIDENCE IMPORT FINISHED")
    print("--------------------------------")
    print("Records submitted:", inserted_or_existing)
    print("Gilbert records in database:", len(results))

    if not results.empty:
        print("\nEvidence by sector:")
        print(
            results.groupby("sector")
            .size()
            .to_string()
        )

        print("\nReview these records:")
        print(
            results[
                [
                    "sector",
                    "asset_type",
                    "evidence_level",
                    "confidence",
                    "source_page",
                ]
            ].to_string(index=False)
        )


if __name__ == "__main__":
    main()
