
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "Data" / "processed" / "ares_environmental.db"


def main():
    if not DB.exists():
        raise FileNotFoundError(f"Database not found: {DB}")

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        assets = conn.execute("""
            SELECT * FROM master_assets
            ORDER BY ares_asset_id
        """).fetchall()

        links = conn.execute("""
            SELECT * FROM asset_id_crosswalk
        """).fetchall()

        duplicate_names = conn.execute("""
            SELECT LOWER(TRIM(facility_name)) AS name,
                   COUNT(*) AS total
            FROM master_assets
            GROUP BY LOWER(TRIM(facility_name))
            HAVING COUNT(*) > 1
        """).fetchall()

        orphan_links = conn.execute("""
            SELECT c.*
            FROM asset_id_crosswalk c
            LEFT JOIN master_assets m
              ON c.ares_asset_id = m.ares_asset_id
            WHERE m.ares_asset_id IS NULL
        """).fetchall()

    issues = {
        "Missing facility names": [],
        "Missing sectors": [],
        "Missing parishes": [],
        "Missing operators": [],
        "Missing source references": [],
        "Missing coordinates": [],
        "Invalid coordinates": [],
        "Invalid operational statuses": [],
        "Missing coordinate confidence": [],
    }

    valid_statuses = {"Operational", "Degraded", "Offline", "Unknown"}

    for asset in assets:
        asset_id = asset["ares_asset_id"]

        for field, label in [
            ("facility_name", "Missing facility names"),
            ("sector", "Missing sectors"),
            ("parish", "Missing parishes"),
            ("operator", "Missing operators"),
            ("source_reference", "Missing source references"),
            ("coordinate_confidence", "Missing coordinate confidence"),
        ]:
            if not asset[field] or not str(asset[field]).strip():
                issues[label].append(asset_id)

        lat = asset["latitude"]
        lon = asset["longitude"]

        if lat is None or lon is None:
            issues["Missing coordinates"].append(asset_id)
        elif not (-90 <= lat <= 90 and -180 <= lon <= 180):
            issues["Invalid coordinates"].append(asset_id)

        if asset["operational_status"] not in valid_statuses:
            issues["Invalid operational statuses"].append(
                f"{asset_id}: {asset['operational_status']}"
            )

    print("\nARES MASTER ASSET QUALITY REPORT")
    print("=" * 42)
    print("Master assets:", len(assets))
    print("Source links:", len(links))
    print("Duplicate facility names:", len(duplicate_names))
    print("Orphan source links:", len(orphan_links))

    for category, records in issues.items():
        print(f"\n{category}: {len(records)}")
        for record in records:
            print("  -", record)

    if duplicate_names:
        print("\nDUPLICATE NAME DETAILS:")
        for row in duplicate_names:
            print(f"  {row['name']}: {row['total']} records")

    if orphan_links:
        print("\nORPHAN LINK DETAILS:")
        for row in orphan_links:
            print(" ", row["ares_asset_id"], row["source_asset_id"])

    print("\nQUALITY CHECK COMPLETE")
    print("Database records changed: 0")


if __name__ == "__main__":
    main()
