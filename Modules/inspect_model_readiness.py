
import sqlite3
from pathlib import Path

DB_PATH = Path("Data/processed/ares_environmental.db")


def main():
    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    connection = sqlite3.connect(
        f"file:{DB_PATH.resolve().as_posix()}?mode=ro",
        uri=True
    )

    try:
        tables = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()

        print("\nARES AI & MODEL READINESS")
        print("=" * 65)

        for (table,) in tables:
            columns = connection.execute(
                f'PRAGMA table_info("{table}")'
            ).fetchall()

            count = connection.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]

            print(f"\nTABLE: {table}")
            print(f"RECORDS: {count}")
            print("COLUMNS:")

            for column in columns:
                name = column[1]
                data_type = column[2] or "UNSPECIFIED"
                print(f"  - {name} ({data_type})")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
