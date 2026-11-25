from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Modules.operational_status import (
    get_connection,
    initialise_status_engine,
    record_status_evidence,
)


def import_existing_proposals() -> None:
    initialise_status_engine()

    with get_connection() as con:
        proposals = con.execute("""
            SELECT
                proposal_id,
                ares_asset_id,
                source_dataset,
                source_asset_id,
                source_name,
                source_document,
                evidence_date,
                source_reported_status,
                proposed_status,
                review_notes,
                review_state
            FROM operational_status_proposals
            ORDER BY proposal_id
        """).fetchall()

    print(f"Existing proposals found: {len(proposals)}")

    imported = 0
    duplicates = 0
    linked = 0
    unmatched = 0
    errors = 0

    for proposal in proposals:
        try:
            result = record_status_evidence(
                ares_asset_id=proposal["ares_asset_id"],
                source_dataset=proposal["source_dataset"],
                source_asset_id=proposal["source_asset_id"],
                source_name=(
                    proposal["source_name"]
                    or proposal["source_dataset"]
                    or "Existing ARES source record"
                ),
                source_document=proposal["source_document"],
                evidence_date=proposal["evidence_date"],
                source_reported_status=(
                    proposal["source_reported_status"] or "Not specified"
                ),
                proposed_status=proposal["proposed_status"],
                evidence_summary=proposal["review_notes"],
            )

            if result["evidence_recorded"]:
                imported += 1

            if result["duplicate_evidence"]:
                duplicates += 1

            if result.get("proposal_id") == proposal["proposal_id"]:
                linked += 1

            if result.get("processing_state") in {
                "Unmatched",
                "Match review required",
            }:
                unmatched += 1

            print(
                f"Proposal {proposal['proposal_id']}: "
                f"{result.get('processing_state')} "
                f"(evidence ID: {result.get('evidence_id', 'existing')})"
            )

        except Exception as exc:
            errors += 1
            print(f"ERROR on proposal {proposal['proposal_id']}: {exc}")

    print("\nIMPORT SUMMARY")
    print("------------------------------")
    print(f"Evidence records added: {imported}")
    print(f"Duplicate records skipped: {duplicates}")
    print(f"Existing proposals linked: {linked}")
    print(f"Unmatched / identity review: {unmatched}")
    print(f"Errors: {errors}")

    with get_connection() as con:
        evidence_total = con.execute("""
            SELECT COUNT(*) FROM operational_status_evidence
        """).fetchone()[0]

        states = con.execute("""
            SELECT review_state, COUNT(*) AS total
            FROM operational_status_proposals
            GROUP BY review_state
        """).fetchall()

    print(f"\nTotal evidence records now: {evidence_total}")
    print("Proposal decisions:")
    for row in states:
        print(f"  {row['review_state']}: {row['total']}")


if __name__ == "__main__":
    import_existing_proposals()
