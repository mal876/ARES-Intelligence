
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "Data" / "processed" / "ares_environmental.db"


def main():
    if not DB.exists():
        raise FileNotFoundError(DB)

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        # Verify the expected table structure.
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
                f"Unexpected crosswalk structure: {sorted(columns)}"
            )

        # JAM-004: provisional match, with component boundary preserved.
        conn.execute("""
            UPDATE source_asset_crosswalk
            SET match_status = 'Candidate',
                match_notes = COALESCE(match_notes, '') ||
                ' | PROVISIONAL: Hunts Bay site-level relationship accepted. ' ||
                'Keep substation/grid hub distinct from power station component.'
            WHERE source_a_asset_id = 'JAM-004'
              AND source_b_asset_id = 'ELC-005'
        """)

        # JAM-046: provisional match, preserving the two plant components.
        conn.execute("""
            UPDATE source_asset_crosswalk
            SET match_status = 'Candidate',
                match_notes = COALESCE(match_notes, '') ||
                ' | PROVISIONAL: Martha Brae site-level relationship accepted. ' ||
                'Preserve Plant No. 1 and Plant No. 2 as source-described components.'
            WHERE source_a_asset_id = 'JAM-046'
              AND source_b_asset_id = 'WAT-006'
        """)

        # JAM-009: retain review status; do not equate Hope with Mona WTP.
        conn.execute("""
            UPDATE source_asset_crosswalk
            SET match_status = 'Review',
                match_notes = COALESCE(match_notes, '') ||
                ' | UNRESOLVED: JAM record combines Mona Reservoir and Hope ' ||
                'Treatment Plant. WAT-001 is Mona Reservoir; WAT-004 is Mona ' ||
                'Water Treatment Plant. Do not assume Hope equals Mona WTP. ' ||
                'Obtain source evidence before linking or splitting.'
            WHERE source_a_asset_id = 'JAM-009'
              AND source_b_asset_id = 'WAT-001'
        """)

        conn.commit()

        results = conn.execute("""
            SELECT match_status, COUNT(*) AS total
            FROM source_asset_crosswalk
            GROUP BY match_status
            ORDER BY match_status
        """).fetchall()

        print("ASSET BOUNDARY REVIEWS FINALISED")
        for row in results:
            print(f"{row['match_status']}: {row['total']}")

        print("JAM-004: Candidate — provisional")
        print("JAM-046: Candidate — provisional")
        print("JAM-009: Review — unresolved")
        print("No master assets merged or deleted.")


if __name__ == "__main__":
    main()
