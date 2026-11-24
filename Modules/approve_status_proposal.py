
import sqlite3
import sys
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path("Data/processed/ares_environmental.db")

def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print("Usage: python Modules/approve_status_proposal.py PROPOSAL_ID")
        return

    proposal_id = int(sys.argv[1])
    reviewer = input("Reviewer name or role: ").strip()
    if not reviewer:
        print("A reviewer identity is required. No changes made.")
        return

    with sqlite3.connect(DB_PATH) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")

        proposal = con.execute("""
            SELECT * FROM operational_status_proposals
            WHERE proposal_id = ?
        """, (proposal_id,)).fetchone()

        if proposal is None:
            print("Proposal not found. No changes made.")
            return

        if proposal["review_state"] != "Pending":
            print(f"Proposal is already {proposal['review_state']}. No changes made.")
            return

        print("\nSTATUS PROPOSAL FOR REVIEW")
        print("--------------------------")
        print("Asset:", proposal["ares_asset_id"])
        print("Source asset:", proposal["source_asset_id"])
        print("Source-reported status:", proposal["source_reported_status"])
        print("Proposed status:", proposal["proposed_status"])
        print("Match confidence:", proposal["match_confidence"])
        print("Review notes:", proposal["review_notes"])
        print("Document:", proposal["source_document"])
        print("Document audit date:", proposal["document_audit_date"])
        print("\nThis approves a source-derived status, not a live status check.")

        confirmation = input(
            "\nType APPROVE to accept this proposal, or anything else to cancel: "
        ).strip()

        if confirmation != "APPROVE":
            print("Cancelled. No changes made.")
            return

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        source_label = (
            f"Source-reported: {proposal['source_document']} "
            f"| Dataset asset: {proposal['source_asset_id']} "
            f"| Reviewed by: {reviewer} "
            f"| Review time UTC: {now}"
        )

        with con:
            con.execute("""
                UPDATE master_assets
                SET operational_status = ?,
                    operational_status_source = ?,
                    updated_at_utc = ?
                WHERE ares_asset_id = ?
            """, (
                proposal["proposed_status"],
                source_label,
                now,
                proposal["ares_asset_id"]
            ))

            con.execute("""
                UPDATE operational_status_proposals
                SET review_state = 'Approved',
                    reviewed_by = ?,
                    reviewed_at_utc = ?,
                    updated_at_utc = ?
                WHERE proposal_id = ?
                  AND review_state = 'Pending'
            """, (reviewer, now, now, proposal_id))

        print("\nAPPROVAL RECORDED")
        print("Master asset status updated.")
        print("Last verified was deliberately left unchanged.")
        print("Proposal:", proposal_id)

if __name__ == "__main__":
    main()
