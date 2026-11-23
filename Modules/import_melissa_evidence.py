
from Modules.historical_damage_store import (
    initialise_historical_damage_table,
    save_historical_damage,
)

SOURCE_TITLE = "Statement to Parliament on the Aftermath of Hurricane Melissa"
SOURCE_URL = "https://opm.gov.jm/statement-to-parliament-on-the-aftermath-of-hurricane-melissa/"

records = [
    {
        "sector": "Transport",
        "asset_type": "National road network",
        "damage_description": "151 roads were impacted by landslides, fallen trees, flooding, scoured pavements and breakaways; 134 were blocked at peak.",
    },
    {
        "sector": "Water",
        "asset_type": "Water supply infrastructure",
        "damage_description": "More than 631 water systems were initially affected by power outages, blocked intakes, turbidity, landslides and damage to electromechanical systems.",
    },
    {
        "sector": "Electricity",
        "asset_type": "Electricity infrastructure",
        "damage_description": "Electricity infrastructure sustained widespread physical damage requiring restoration and repairs.",
    },
    {
        "sector": "Telecommunications",
        "asset_type": "Telecommunications services",
        "damage_description": "Telecommunications restoration was required; additional spectrum was allocated to carriers to accelerate recovery.",
    },
    {
        "sector": "Other",
        "asset_type": "Health facilities",
        "damage_description": "Black River Hospital suffered catastrophic roof loss, structural failure and complete utility disruption. Seventy-one patients were evacuated.",
    },
    {
        "sector": "Transport",
        "asset_type": "Public transport depot",
        "facility_name": "Montego Bay JUTC Depot",
        "damage_description": "The depot sustained significant infrastructure damage; four buses were severely damaged and fuel dispensing was halted.",
    },
]

initialise_historical_damage_table()

for item in records:
    save_historical_damage({
        "event_name": "Melissa",
        "event_year": 2025,
        "event_date": "2025-10-28",
        "parish": None,
        "sector": item["sector"],
        "asset_type": item["asset_type"],
        "facility_name": item.get("facility_name"),
        "damage_description": item["damage_description"],
        "evidence_level": "National",
        "source_title": SOURCE_TITLE,
        "source_url": SOURCE_URL,
        "source_page": None,
        "confidence": "Medium",
        "notes": "Based on the Prime Minister's parliamentary statement of November 4, 2025.",
    })

print("Melissa evidence records processed:", len(records))
