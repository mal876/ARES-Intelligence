import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "Data" / "processed" / "ares_environmental.db"

APPROVED = {
    "JAM-012": ("ELC-007", "Provisional match approved; Dataset A describes two power barges."),
    "JAM-017": ("ELC-015", "Provisional match approved; coordinate difference requires verification."),
    "JAM-021": ("ELC-011", "Provisional match approved; coordinate difference requires verification."),
    "JAM-031": ("ELC-014", "Provisional match approved; coordinate difference requires verification."),
    "JAM-032": ("WAT-008", "Provisional match approved; Dataset A includes plant and pump."),
    "JAM-038": ("WAT-005", "Provisional match approved; parish/border description retained for review."),
}

INVESTIGATE = {
    "JAM-004": "Investigate asset boundary: substation/grid hub versus combined power station and substation.",
    "JAM-009": "Investigate combined record: Mona Reservoir and Hope Treatment Plant. Review WAT-001 and WAT-004 separately.",
    "JAM-046": "Investigate asset boundary: single Martha Brae plant versus combined Plant No. 1 and No. 2.",
}


def main():
    if not DB.exists():
        raise FileNotFoundError(f"Database not found: {DB}")

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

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
                f"Unexpected crosswalk schema. Found columns: {sorted(columns)}"
            )

        updated = 0

        for jam_id, (dataset_id, note) in APPROVED.items():
            result = conn.execute("""
                UPDATE source_asset_crosswalk
                SET match_status = 'Candidate',
                    match_notes = COALESCE(match_notes, '') || ' | ' || ?
                WHERE source_a_asset_id = ?
                  AND source_b_asset_id = ?
                  AND match_status = 'Review'
            """, (note, jam_id, dataset_id))
            updated += result.rowcount

        for jam_id, note in INVESTIGATE.items():
            conn.execute("""
                UPDATE source_asset_crosswalk
                SET match_notes = COALESCE(match_notes, '') || ' | ' || ?
                WHERE source_a_asset_id = ?
                  AND match_status = 'Review'
            """, (note, jam_id))

        conn.commit()

        counts = conn.execute("""
            SELECT match_status, COUNT(*) AS total
            FROM source_asset_crosswalk
            GROUP BY match_status
            ORDER BY match_status
        """).fetchall()

    print("ASSET CROSSWALK DECISIONS APPLIED")
    print("Approved provisionally:", updated)
    print("Still flagged for investigation:", len(INVESTIGATE))
    print("Current crosswalk totals:")
    for row in counts:
        print(f"  {row['match_status']}: {row['total']}")


if __name__ == "__main__":
    main()
