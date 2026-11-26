
from pathlib import Path
import sqlite3

DB_PATH = Path("Data/processed/ares_environmental.db")

TABLES = [
    "operational_status_evidence",
    "operational_status_proposals",
    "operational_status_review_queue",
]

def main():
    db = DB_PATH.resolve()

    if not db.exists():
        raise FileNotFoundError(f"Database not found: {db}")

    connection = sqlite3.connect(
        db.as_uri() + "?mode=ro",
        uri=True
    )
    connection.row_factory = sqlite3.Row

    try:
        for table in TABLES:
            print("\n" + "=" * 75)
            print(f"TABLE: {table}")
            print("=" * 75)

            exists = connection.execute(
                """
                SELECT 1 FROM sqlite_master
                WHERE type = 'table' AND name = ?
                """,
                (table,)
            ).fetchone()

            if not exists:
                print("Table not found.")
                continue

            columns = connection.execute(
                f'PRAGMA table_info("{table}")'
            ).fetchall()

            print("\nCOLUMNS:")
            print(", ".join(row["name"] for row in columns))

            rows = connection.execute(
                f'SELECT * FROM "{table}"'
            ).fetchall()

            print(f"\nRECORD COUNT: {len(rows)}")

            for row in rows:
                print("\n" + "-" * 60)
                for key in row.keys():
                    print(f"{key}: {row[key]}")

    finally:
        connection.close()

if __name__ == "__main__":
    main()
