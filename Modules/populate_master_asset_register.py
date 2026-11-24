import csv
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "Data" / "processed" / "ares_environmental.db"
CSV_PATH = ROOT / "Data" / "Demo" / "facilities.csv"


def to_float(value):
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Facilities CSV not found: {CSV_PATH}")

    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    with CSV_PATH.open("r", newline="", encoding="utf-8-sig") as file:
        facilities = list(csv.DictReader(file))

    if not facilities:
        raise RuntimeError("The facilities CSV contains no records.")

    required = {
        "facility_id", "facility_name", "sector", "facility_type",
        "operator", "parish", "latitude", "longitude",
        "operational_status", "criticality", "source_reference",
        "coordinate_confidence", "last_verified"
    }

    missing = required - set(facilities[0].keys())
    if missing:
        raise RuntimeError(f"CSV is missing columns: {sorted(missing)}")

    ids = [row["facility_id"].strip() for row in facilities]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Duplicate facility IDs found in CSV.")

    now = datetime.now(timezone.utc).isoformat()
    inserted_assets = 0
    inserted_links = 0
    skipped_assets = 0

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON")

        # Confirm the existing master tables are present.
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        if not {"master_assets", "asset_id_crosswalk",
                "source_asset_crosswalk"}.issubset(tables):
            raise RuntimeError("One or more required asset tables are missing.")

        candidate_links = conn.execute("""
            SELECT source_a_asset_id, source_b_asset_id, match_notes
            FROM source_asset_crosswalk
            WHERE match_status = 'Candidate'
        """).fetchall()

        candidate_by_jam = {}
        for jam_id, dataset_id, notes in candidate_links:
            candidate_by_jam.setdefault(jam_id, []).append(
                (dataset_id, notes or "")
            )

        for row in facilities:
            jam_id = row["facility_id"].strip()
            ares_id = f"ARES-{jam_id}"

            cursor = conn.execute("""
                INSERT OR IGNORE INTO master_assets (
                    ares_asset_id, facility_name, sector, facility_type,
                    operator, parish, latitude, longitude,
                    operational_status, criticality,
                    coordinate_confidence, last_verified,
                    source_reference, created_at_utc, updated_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ares_id,
                row["facility_name"].strip(),
                row.get("sector"),
                row.get("facility_type"),
                row.get("operator"),
                row.get("parish"),
                to_float(row.get("latitude")),
                to_float(row.get("longitude")),
                row.get("operational_status") or "Unknown",
                row.get("criticality"),
                row.get("coordinate_confidence"),
                row.get("last_verified"),
                row.get("source_reference"),
                now,
                now
            ))

            if cursor.rowcount == 1:
                inserted_assets += 1
            else:
                skipped_assets += 1

            # Preserve the original JAM identifier.
            cursor = conn.execute("""
                INSERT OR IGNORE INTO asset_id_crosswalk (
                    ares_asset_id, source_dataset, source_asset_id,
                    match_method, match_confidence, notes
                )
                VALUES (?, 'JAM_REGISTER', ?, 'Original source ID',
                        'Source record', ?)
            """, (ares_id, jam_id, "Imported from original facilities register."))

            inserted_links += cursor.rowcount

            # Attach only the provisional Candidate Dataset A links.
            for dataset_id, notes in candidate_by_jam.get(jam_id, []):
                cursor = conn.execute("""
                    INSERT OR IGNORE INTO asset_id_crosswalk (
                        ares_asset_id, source_dataset, source_asset_id,
                        match_method, match_confidence, notes
                    )
                    VALUES (?, 'DATASET_A', ?, 'Reviewed crosswalk',
                            'Provisional', ?)
                """, (ares_id, dataset_id, notes))

                inserted_links += cursor.rowcount

        conn.commit()

        asset_total = conn.execute(
            "SELECT COUNT(*) FROM master_assets"
        ).fetchone()[0]

        link_total = conn.execute(
            "SELECT COUNT(*) FROM asset_id_crosswalk"
        ).fetchone()[0]

    print("ARES MASTER ASSET IMPORT COMPLETE")
    print("Source facilities:", len(facilities))
    print("New master assets:", inserted_assets)
    print("Existing assets skipped:", skipped_assets)
    print("New source links:", inserted_links)
    print("Total master assets:", asset_total)
    print("Total source links:", link_total)
    print("JAM-009 retained without an approved Dataset A link.")
    print("Existing master records were not overwritten or deleted.")


if __name__ == "__main__":
    main()
