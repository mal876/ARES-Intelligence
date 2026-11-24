
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path("Data/processed/ares_environmental.db")
SOURCE = "JamaicaARESMasterDataPackage Updated.pdf"
SOURCE_DATASET = "JAMAICA_ARES_PACKAGE"

# These are candidate matches, not verified live operational statuses.
# The source-reported wording is preserved separately from the normalized proposal.
PROPOSALS = [
    ("ARES-JAM-001", "ELC-008", "West Kingston Power Partners", "Active", "Operational", "High", "Name and operator match"),
    ("ARES-JAM-002", "ELC-009", "Jamaica Private Power Company", "Active", "Operational", "High", "Name and operator match"),
    ("ARES-JAM-003", "ELC-010", "JPS Rockfort Power Station", "Active (Slated for retirement)", "Operational", "High", "Retirement note does not establish current outage"),
    ("ARES-JAM-006", "WAT-003", "Constant Spring Water Treatment Plant", "Active", "Operational", "High", "Facility name and location match"),
    ("ARES-JAM-008", "WAT-002", "Hermitage Dam", "Active (Upgrade planned 2026)", "Operational", "High", "Facility name and location match"),
    ("ARES-JAM-011", "ELC-001", "South Jamaica Power Centre", "Active", "Operational", "High", "Facility name match"),
    ("ARES-JAM-012", "ELC-007", "Doctor Bird I & II", "Active", "Operational", "High", "Facility name match"),
    ("ARES-JAM-014", "WAT-010", "Soapberry Wastewater Treatment Plant", "Active", "Operational", "High", "Facility name and location match"),
    ("ARES-JAM-015", "TEL-001", "Digicel Caymanas Data Centre", "Active", "Operational", "High", "Facility name and location match"),
    ("ARES-JAM-016", "ELC-003", "Jamalco Clarendon CHP", "Active", "Operational", "High", "Facility and parish match"),
    ("ARES-JAM-017", "ELC-015", "Content Solar Farm", "Active", "Operational", "High", "Facility name match"),
    ("ARES-JAM-021", "ELC-011", "Wigton Windfarm", "Active (Phase I repowering to solar)", "Operational", "High", "Facility name match; repowering noted"),
    ("ARES-JAM-026", "ELC-012", "BMR Jamaica Wind Farm", "Active", "Operational", "High", "Facility name and parish match"),
    ("ARES-JAM-027", "ELC-016", "Maggotty Hydroelectric Power Station", "Active", "Operational", "High", "Facility name match"),
    ("ARES-JAM-028", "ELC-013", "Munro Wind Farm", "Active", "Operational", "High", "Facility name and parish match"),
    ("ARES-JAM-032", "WAT-008", "Roaring River WTP and pump", "Active listing; feeder rebuild reported in incident record", "Degraded", "Medium", "Power feeder disruption and generator mitigation require current verification"),
    ("ARES-JAM-034", "ELC-019", "Paradise Substation", "Active (Restored 2025-11-26)", "Operational", "High", "Restoration reported; not a live status check"),
    ("ARES-JAM-041", "ELC-004", "Bogue Power Station", "Active", "Operational", "High", "Facility name and parish match"),
    ("ARES-JAM-046", "WAT-006", "Martha Brae WTP No.1 & 2", "Active (Expansion planned 2026)", "Operational", "High", "Facility name and parish match"),
]

def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with sqlite3.connect(DB_PATH) as con:
        con.execute("PRAGMA foreign_keys = ON")

        con.execute("""
            CREATE TABLE IF NOT EXISTS operational_status_proposals (
                proposal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ares_asset_id TEXT NOT NULL,
                source_dataset TEXT NOT NULL,
                source_asset_id TEXT NOT NULL,
                source_name TEXT NOT NULL,
                source_document TEXT NOT NULL,
                document_audit_date TEXT,
                evidence_date TEXT,
                source_reported_status TEXT NOT NULL,
                proposed_status TEXT NOT NULL
                    CHECK (proposed_status IN
                    ('Operational', 'Degraded', 'Offline', 'Unknown')),
                match_confidence TEXT NOT NULL,
                match_method TEXT NOT NULL,
                review_state TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (review_state IN ('Pending', 'Approved', 'Rejected')),
                review_notes TEXT,
                reviewed_by TEXT,
                reviewed_at_utc TEXT,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                UNIQUE (ares_asset_id, source_dataset, source_asset_id),
                FOREIGN KEY (ares_asset_id)
                    REFERENCES master_assets(ares_asset_id)
            )
        """)

        inserted = 0
        skipped = 0

        for item in PROPOSALS:
            (ares_id, source_id, source_name, reported, proposed,
             confidence, notes) = item

            exists = con.execute(
                "SELECT 1 FROM master_assets WHERE ares_asset_id = ?",
                (ares_id,)
            ).fetchone()

            if not exists:
                print(f"SKIPPED - asset not found: {ares_id}")
                skipped += 1
                continue

            cursor = con.execute("""
                INSERT OR IGNORE INTO operational_status_proposals (
                    ares_asset_id, source_dataset, source_asset_id,
                    source_name, source_document, document_audit_date,
                    evidence_date, source_reported_status, proposed_status,
                    match_confidence, match_method, review_state,
                    review_notes, created_at_utc, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 'Pending', ?, ?, ?)
            """, (
                ares_id, SOURCE_DATASET, source_id, source_name,
                SOURCE, "2026-11-23", reported, proposed,
                confidence, "Candidate name/parish match",
                notes, now, now
            ))

            if cursor.rowcount:
                inserted += 1
            else:
                skipped += 1

        con.commit()

        pending = con.execute("""
            SELECT COUNT(*) FROM operational_status_proposals
            WHERE review_state = 'Pending'
        """).fetchone()[0]

        changed_assets = con.execute("""
            SELECT COUNT(*) FROM master_assets
            WHERE operational_status != 'Unknown'
        """).fetchone()[0]

    print("\nARES STATUS PROPOSAL SEED")
    print("-------------------------")
    print(f"New proposals inserted: {inserted}")
    print(f"Skipped (already present or missing asset): {skipped}")
    print(f"Pending proposals in table: {pending}")
    print(f"Master assets with non-Unknown status: {changed_assets}")
    print("\nNo master asset statuses were changed.")

if __name__ == "__main__":
    main()
