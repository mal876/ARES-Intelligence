import sqlite3
import pandas as pd

DB_PATH = "Data/processed/ares_environmental.db"

tables = [
    "master_assets",
    "environmental_observations",
    "facility_elevations",
    "facility_drainage",
    "drainage_evidence",
    "historical_events",
    "storm_events",
    "storm_hazard_observations",
    "historical_damage",
    "managed_alerts",
    "operational_status_evidence",
]

connection = sqlite3.connect(DB_PATH)

print("\nARES DATA INVENTORY")
print("=" * 65)

for table in tables:
    try:
        count = pd.read_sql_query(
            f'SELECT COUNT(*) AS total FROM "{table}"',
            connection
        ).iloc[0]["total"]

        print(f"\n{table}: {count:,} records")

        if count > 0:
            sample = pd.read_sql_query(
                f'SELECT * FROM "{table}" LIMIT 2',
                connection
            )

            print(sample.to_string(index=False))

    except Exception as error:
        print(f"Could not inspect {table}: {error}")

connection.close()

print("\nDATA INVENTORY COMPLETE")
