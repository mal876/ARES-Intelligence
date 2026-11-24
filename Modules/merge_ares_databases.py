
import sqlite3
import shutil
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "Data" / "processed"

MAIN_DB = DATA_DIR / "ares_environmental.db"
STORM_DB = DATA_DIR / "ares_storm_intelligence.db"

if not MAIN_DB.exists() or not STORM_DB.exists():
    raise FileNotFoundError(
        f"Database missing. Main: {MAIN_DB.exists()}, "
        f"Storm: {STORM_DB.exists()}"
    )

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
BACKUP_DIR = DATA_DIR / "backups"
BACKUP_DIR.mkdir(exist_ok=True)

main_backup = BACKUP_DIR / f"ares_environmental_{timestamp}.db"
storm_backup = BACKUP_DIR / f"ares_storm_intelligence_{timestamp}.db"

shutil.copy2(MAIN_DB, main_backup)
shutil.copy2(STORM_DB, storm_backup)

print("Backups created:")
print(main_backup)
print(storm_backup)

with sqlite3.connect(MAIN_DB) as main:
    main.execute("PRAGMA foreign_keys = ON")

    main.execute("ATTACH DATABASE ? AS storm", (str(STORM_DB),))

    main_tables = {
        row[0] for row in main.execute("""
            SELECT name FROM main.sqlite_master
            WHERE type = 'table'
        """)
    }

    storm_tables = [
        row[0] for row in main.execute("""
            SELECT name FROM storm.sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """)
    ]

    print("\nStorm tables:")
    for table in storm_tables:
        print("-", table)

    conflicts = main_tables.intersection(storm_tables)

    if conflicts:
        raise RuntimeError(
            "Table name conflicts require explicit review; "
            "nothing has been merged: " + ", ".join(sorted(conflicts))
        )

    try:
        main.execute("BEGIN")

        for table in storm_tables:
            schema_row = main.execute("""
                SELECT sql
                FROM storm.sqlite_master
                WHERE type = 'table' AND name = ?
            """, (table,)).fetchone()

            schema = schema_row[0]

            # Recreate the source table definition in the main database.
            main.execute(schema)

            columns = [
                row[1] for row in main.execute(
                    f'PRAGMA storm.table_info("{table}")'
                )
            ]

            column_list = ", ".join(
                '"' + column.replace('"', '""') + '"'
                for column in columns
            )

            main.execute(f"""
                INSERT INTO main."{table}" ({column_list})
                SELECT {column_list}
                FROM storm."{table}"
            """)

            count = main.execute(
                f'SELECT COUNT(*) FROM main."{table}"'
            ).fetchone()[0]

            print(f"Merged {table}: {count} rows")

        # Copy indexes and triggers after tables and records.
        objects = main.execute("""
            SELECT type, name, sql
            FROM storm.sqlite_master
            WHERE type IN ('index', 'trigger')
            AND sql IS NOT NULL
            AND name NOT LIKE 'sqlite_autoindex_%'
            ORDER BY type, name
        """).fetchall()

        for object_type, name, sql in objects:
        # Rebuild the index/trigger SQL for the main database.
            sql = sql.replace(
                f'CREATE INDEX {name}',
                f'CREATE INDEX IF NOT EXISTS "{name}"'
            ).replace(
                f'CREATE UNIQUE INDEX {name}',
                f'CREATE UNIQUE INDEX IF NOT EXISTS "{name}"'
            )
            main.execute(sql)

        main.commit()

    except Exception:
        main.rollback()
        raise

    finally:
        main.execute("DETACH DATABASE storm")

    integrity = main.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    print("\nDATABASE INTEGRITY:", integrity)

    if integrity != "ok":
        raise RuntimeError("Database integrity check failed.")

print("\nMERGE COMPLETE")
print("Master database:", MAIN_DB)
print("Original storm database preserved:", STORM_DB)
