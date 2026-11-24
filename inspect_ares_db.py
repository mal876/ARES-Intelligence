
import sqlite3
from pathlib import Path

db_path = Path("Data/processed/ares_environmental.db")

with sqlite3.connect(db_path) as conn:
    conn.row_factory = sqlite3.Row

    checks = {
        "MASTER ASSET ID SAMPLES": """
            SELECT ares_asset_id, facility_name, sector, parish
            FROM master_assets
            ORDER BY ares_asset_id
            LIMIT 12
        """,
        "ASSET CROSSWALK SAMPLES": """
            SELECT ares_asset_id, source_dataset, source_asset_id,
                   match_method, match_confidence, notes
            FROM asset_id_crosswalk
            ORDER BY crosswalk_id
            LIMIT 15
        """,
        "SOURCE CROSSWALK STATUS COUNTS": """
            SELECT match_status, COUNT(*) AS total
            FROM source_asset_crosswalk
            GROUP BY match_status
            ORDER BY match_status
        """,
        "ENVIRONMENTAL FACILITY IDS": """
            SELECT facility_id, COUNT(*) AS observations
            FROM environmental_observations
            GROUP BY facility_id
            ORDER BY facility_id
            LIMIT 15
        """,
        "ELEVATION FACILITY IDS": """
            SELECT facility_id FROM facility_elevations
            ORDER BY facility_id LIMIT 15
        """,
        "DRAINAGE FACILITY IDS": """
            SELECT facility_id FROM facility_drainage
            ORDER BY facility_id LIMIT 15
        """,
        "DRAINAGE EVIDENCE FACILITY IDS": """
            SELECT facility_id, COUNT(*) AS records
            FROM drainage_evidence
            GROUP BY facility_id
            ORDER BY facility_id LIMIT 15
        """,
        "HISTORICAL EVENT SAMPLES": """
            SELECT event_id, event_name, event_year, report_status
            FROM historical_events
            ORDER BY event_year
        """,
        "HISTORICAL DAMAGE EVENT GROUPS": """
            SELECT event_name, event_year, COUNT(*) AS records
            FROM historical_damage
            GROUP BY event_name, event_year
            ORDER BY event_year
        """,
    }

    for heading, query in checks.items():
        print(f"\n{'=' * 65}\n{heading}\n{'=' * 65}")
        rows = conn.execute(query).fetchall()

        if not rows:
            print("No records")
        else:
            for row in rows:
                print(" | ".join(str(value) for value in row))

    print("\n" + "=" * 65)
    print("DATABASE CONSTRAINTS")
    print("=" * 65)

    for table in [
        "master_assets",
        "asset_id_crosswalk",
        "source_asset_crosswalk",
        "environmental_observations",
        "historical_damage",
    ]:
        print(f"\n{table}:")
        row = conn.execute("""
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
        """, (table,)).fetchone()

        print(row["sql"] if row else "Table not found")
