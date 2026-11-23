
from Modules.historical_damage_store import (
    get_connection,
    load_historical_damage,
)

SOURCE_URL = (
    "https://documents1.worldbank.org/curated/en/"
    "483831468262544560/pdf/multi-page.pdf"
)

SOURCE_TITLE = (
    "Technical Annex to the Memorandum and Recommendation "
    "of the President on an Emergency Reconstruction "
    "Import Loan to Jamaica"
)

PAGE_BY_ASSET = {
    "Electricity distribution network": "3",
    "Telecommunications network": "3",
    "Water supply infrastructure": "3",
    "Health facilities": "3",
    "Schools": "3",
    "Road network": "3",
    "Drainage and gullies": "4",
}

def main():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT record_id, asset_type
            FROM historical_damage
            WHERE event_name = 'Gilbert'
              AND event_year = 1988
        """).fetchall()

        for record_id, asset_type in rows:
            if asset_type == "Other":
                asset_type = "Health facilities"

            page = PAGE_BY_ASSET.get(asset_type)

            if page is None:
                print("Review asset type:", asset_type)
                continue

            conn.execute("""
                UPDATE historical_damage
                SET source_title = ?,
                    source_url = ?,
                    source_page = ?,
                    asset_type = ?
                WHERE record_id = ?
            """, (
                SOURCE_TITLE,
                SOURCE_URL,
                page,
                asset_type,
                record_id,
            ))

        conn.commit()

    results = load_historical_damage(event_name="Gilbert")

    print("GILBERT SOURCE REFERENCES UPDATED")
    print("----------------------------------")
    print("Records:", len(results))
    print(results[
        ["sector", "asset_type", "source_page", "source_url"]
    ].to_string(index=False))


if __name__ == "__main__":
    main()
