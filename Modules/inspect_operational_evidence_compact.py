
from pathlib import Path
import sqlite3

DB_PATH = Path("Data/processed/ares_environmental.db")

FIELDS = {
    "operational_status_evidence": [
        "evidence_id", "ares_asset_id", "proposal_id",
        "source_name", "source_url", "evidence_date",
        "status", "evidence_summary", "notes"
    ],
    "operational_status_proposals": [
        "proposal_id", "ares_asset_id", "source_name",
        "proposed_status", "evidence_date",
        "evidence_summary", "notes"
    ],
}

def main():
    db = DB_PATH.resolve()
    connection = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row

    try:
        for table, wanted_fields in FIELDS.items():
            print(f"\n{'=' * 60}\n{table}\n{'=' * 60}")

            columns = {
                row["name"]
                for row in connection.execute(
                    f'PRAGMA table_info("{table}")'
                )
            }

            selected = [f for f in wanted_fields if f in columns]

            if not selected:
                print("No matching columns found.")
                continue

            sql = (
                f'SELECT {", ".join(chr(34) + f + chr(34) for f in selected)} '
                f'FROM "{table}"'
            )

            rows = connection.execute(sql).fetchall()
            print(f"Records: {len(rows)}")

            for row in rows:
                print("\n" + " | ".join(
                    f"{key}={str(row[key])[:180]}"
                    for key in selected
                ))

    finally:
        connection.close()

if __name__ == "__main__":
    main()
