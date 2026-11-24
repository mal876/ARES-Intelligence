import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).resolve().parent.parent / "Data" / "processed" / "ares_environmental.db"

# Preliminary source links only. Candidate does not mean approved merge.
LINKS = [
    ("JAM-001", "ELC-008", "Candidate", "West Kingston Power Partners: name and parish match."),
    ("JAM-002", "ELC-009", "Candidate", "Jamaica Private Power Company: name and parish match."),
    ("JAM-003", "ELC-010", "Candidate", "JPS Rockfort Power Station: name and parish match."),
    ("JAM-004", "ELC-005", "Review", "JAM describes a substation/grid hub; PDF combines power station and substation."),
    ("JAM-006", "WAT-003", "Candidate", "Constant Spring Water Treatment Plant: name and parish match."),
    ("JAM-008", "WAT-002", "Candidate", "Hermitage Dam: name and parish match."),
    ("JAM-009", "WAT-001", "Review", "JAM combines Mona Reservoir and Hope Treatment Plant; PDF separates Mona Reservoir (WAT-001) and Mona WTP (WAT-004)."),
    ("JAM-011", "ELC-001", "Candidate", "South Jamaica Power Centre: name and parish match."),
    ("JAM-012", "ELC-007", "Review", "Doctor Bird name/site match; PDF describes two barges."),
    ("JAM-014", "WAT-010", "Candidate", "Soapberry Wastewater Treatment Plant: name and parish match."),
    ("JAM-015", "TEL-001", "Candidate", "Digicel Caymanas Data Centre: name and parish match."),
    ("JAM-016", "ELC-003", "Candidate", "Jamalco CHP plant: name and parish match."),
    ("JAM-017", "ELC-015", "Review", "Content Solar name/parish match, but supplied coordinates differ from PDF coordinates."),
    ("JAM-021", "ELC-011", "Review", "Wigton name match; supplied coordinates differ from PDF published coordinates."),
    ("JAM-026", "ELC-012", "Candidate", "BMR Jamaica Wind Farm: name and parish match."),
    ("JAM-027", "ELC-016", "Candidate", "Maggotty Hydroelectric Station: name and parish match."),
    ("JAM-028", "ELC-013", "Candidate", "Munro Wind Farm: name and parish match."),
    ("JAM-031", "ELC-014", "Review", "Eight Rivers/Paradise Park identity likely; supplied coordinates differ from PDF coordinates."),
    ("JAM-032", "WAT-008", "Review", "Roaring River NWC plant likely match; PDF describes plant and pump."),
    ("JAM-036", "WAT-007", "Candidate", "Logwood Water Treatment Plant: name and parish match."),
    ("JAM-038", "WAT-005", "Review", "Great River treatment works likely match; parish/border description differs."),
    ("JAM-041", "ELC-004", "Candidate", "Bogue Power Station: name and parish match."),
    ("JAM-046", "WAT-006", "Review", "Martha Brae match likely; PDF combines No. 1 and No. 2 plants."),
]

def main():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS source_asset_crosswalk (
                crosswalk_id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_a_dataset TEXT NOT NULL,
                source_a_asset_id TEXT NOT NULL,
                source_b_dataset TEXT NOT NULL,
                source_b_asset_id TEXT NOT NULL,
                match_status TEXT NOT NULL,
                match_notes TEXT,
                reviewed_by TEXT DEFAULT 'ARES preliminary review',
                created_at_utc TEXT NOT NULL,
                UNIQUE (source_a_dataset, source_a_asset_id, source_b_dataset, source_b_asset_id)
            )
        """)
        rows = [
            ("User 70-facility register", a, "ARES Master Data Package Dataset A", b,
             status, notes, "ARES preliminary review", now)
            for a, b, status, notes in LINKS
        ]
        conn.executemany("""
            INSERT INTO source_asset_crosswalk (
                source_a_dataset, source_a_asset_id, source_b_dataset,
                source_b_asset_id, match_status, match_notes, reviewed_by, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (source_a_dataset, source_a_asset_id, source_b_dataset, source_b_asset_id)
            DO UPDATE SET match_status=excluded.match_status,
                          match_notes=excluded.match_notes,
                          reviewed_by=excluded.reviewed_by
        """, rows)
        counts = conn.execute("""
            SELECT match_status, COUNT(*) FROM source_asset_crosswalk
            GROUP BY match_status ORDER BY match_status
        """).fetchall()
    print("ARES SOURCE ASSET CROSSWALK")
    print("Database:", DB_PATH)
    print("Links processed:", len(LINKS))
    for status, count in counts:
        print(f"{status}: {count}")
    print("No master assets were merged or deleted.")
    print("INITIALISATION COMPLETE")

if __name__ == "__main__":
    main()