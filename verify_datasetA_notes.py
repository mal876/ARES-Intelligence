import sqlite3
from pathlib import Path

db = Path("Data/processed/ares_environmental.db")
con = sqlite3.connect(db)
con.row_factory = sqlite3.Row

try:
    columns = [r["name"] for r in con.execute(
        "PRAGMA table_info(operational_status_review_queue)"
    )]

    if "source_comparison_notes" not in columns:
        print("ERROR: source_comparison_notes column not found.")
    else:
        rows = con.execute("""
            SELECT ares_asset_id, facility_name, source_comparison_notes
            FROM operational_status_review_queue
            ORDER BY ares_asset_id
        """).fetchall()

        saved = [r for r in rows if r["source_comparison_notes"]
                 and r["source_comparison_notes"].strip()]

        print(f"Review queue records: {len(rows)}")
        print(f"Records with comparison notes: {len(saved)}")
        print(f"Records without comparison notes: {len(rows) - len(saved)}")

        for r in saved:
            print(f'{r["ares_asset_id"]} | {r["facility_name"]}')
            print(f'  {r["source_comparison_notes"]}')

finally:
    con.close()
