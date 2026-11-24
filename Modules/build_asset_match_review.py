
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "Data" / "processed" / "ares_environmental.db"
REGISTER = ROOT / "Data" / "Demo" / "facilities.csv"
OUTPUT = ROOT / "Data" / "processed" / "asset_match_review.csv"


def main():
    if not DB.exists():
        raise FileNotFoundError(f"Database not found: {DB}")

    if not REGISTER.exists():
        raise FileNotFoundError(f"Register not found: {REGISTER}")

    with REGISTER.open("r", newline="", encoding="utf-8-sig") as file:
        register = {
            row["facility_id"]: row
            for row in csv.DictReader(file)
        }

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        tables = {
            row[0] for row in
            conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        if "source_asset_crosswalk" not in tables:
            raise RuntimeError(
                "source_asset_crosswalk table was not found."
            )

        columns = {
            row["name"] for row in
            conn.execute("PRAGMA table_info(source_asset_crosswalk)")
        }

        required = {
            "source_a_asset_id",
            "source_b_asset_id",
            "match_status",
            "match_notes",
        }

        if not required.issubset(columns):
            raise RuntimeError(
                "Crosswalk table columns differ from the expected layout. "
                f"Found: {sorted(columns)}"
            )

        links = conn.execute("""
            SELECT source_a_asset_id,
                   source_b_asset_id,
                   match_notes
            FROM source_asset_crosswalk
            WHERE match_status = 'Review'
            ORDER BY source_a_asset_id
        """).fetchall()

    rows = []

    for link in links:
        jam_id = link["source_a_asset_id"]
        jam = register.get(jam_id, {})

        rows.append({
            "JAM_facility_id": jam_id,
            "JAM_facility_name": jam.get("facility_name", "NOT FOUND"),
            "JAM_sector": jam.get("sector", ""),
            "JAM_parish": jam.get("parish", ""),
            "JAM_latitude": jam.get("latitude", ""),
            "JAM_longitude": jam.get("longitude", ""),
            "Dataset_A_asset_id": link["source_b_asset_id"],
            "review_notes": link["match_notes"] or "",
            "decision": "PENDING",
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    fields = [
        "JAM_facility_id",
        "JAM_facility_name",
        "JAM_sector",
        "JAM_parish",
        "JAM_latitude",
        "JAM_longitude",
        "Dataset_A_asset_id",
        "review_notes",
        "decision",
    ]

    with OUTPUT.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print("ASSET MATCH REVIEW REPORT CREATED")
    print("Review links:", len(rows))
    print("Output:", OUTPUT)
    print("Database records changed: 0")


if __name__ == "__main__":
    main()
