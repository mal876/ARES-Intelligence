
from pathlib import Path
import sqlite3
from collections import Counter
from datetime import datetime, timezone

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "Data" / "processed" / "ares_environmental.db"

QUEUE_TABLE = "operational_status_review_queue"


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_columns(conn, table):
    return {
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        required_tables = {
            "master_assets",
            "asset_id_crosswalk",
            "operational_status_proposals",
            "operational_status_evidence",
            QUEUE_TABLE,
        }

        existing_tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        missing = required_tables - existing_tables
        if missing:
            raise RuntimeError(
                "Missing required tables: " + ", ".join(sorted(missing))
            )

        queue_columns = get_columns(conn, QUEUE_TABLE)
        required_queue_columns = {
            "ares_asset_id",
            "facility_name",
            "parish",
            "sector",
            "current_status",
            "current_status_source",
            "jam_register_match",
            "dataset_a_match",
            "dataset_a_confidence",
            "dataset_a_match_method",
            "proposal_count",
            "pending_proposals",
            "approved_proposals",
            "rejected_proposals",
            "evidence_count",
            "review_priority",
            "next_action",
            "queue_updated_at_utc",
            "review_stage",
        }

        missing_queue_columns = required_queue_columns - queue_columns
        if missing_queue_columns:
            raise RuntimeError(
                "Queue schema is missing: "
                + ", ".join(sorted(missing_queue_columns))
            )

        conn.execute("BEGIN")

        assets = conn.execute("""
            SELECT
                ares_asset_id,
                facility_name,
                parish,
                sector,
                operational_status,
                operational_status_source
            FROM master_assets
            ORDER BY ares_asset_id
        """).fetchall()

        # Rebuild the queue only. Master assets, proposals and evidence
        # are not modified.
        conn.execute(f"DELETE FROM {QUEUE_TABLE}")

        stage_counts = Counter()
        priority_counts = Counter()
        timestamp = utc_now()

        for asset in assets:
            asset_id = asset["ares_asset_id"]

            crosswalk_rows = conn.execute("""
                SELECT
                    source_dataset,
                    source_asset_id,
                    match_method,
                    match_confidence
                FROM asset_id_crosswalk
                WHERE ares_asset_id = ?
            """, (asset_id,)).fetchall()

            dataset_a_rows = [
                row for row in crosswalk_rows
                if (row["source_dataset"] or "").strip().upper()
                == "DATASET_A"
            ]

            jam_rows = [
                row for row in crosswalk_rows
                if "JAM_REGISTER" in
                (row["source_dataset"] or "").strip().upper()
            ]

            confidence_values = [
                (row["match_confidence"] or "").strip()
                for row in dataset_a_rows
            ]

            confirmed = any(
                value.lower() in {"high", "confirmed"}
                for value in confidence_values
            )

            provisional = bool(dataset_a_rows) and not confirmed

            pending = conn.execute("""
                SELECT COUNT(*)
                FROM operational_status_proposals
                WHERE ares_asset_id = ?
                  AND LOWER(review_state) = 'pending'
            """, (asset_id,)).fetchone()[0]

            approved = conn.execute("""
                SELECT COUNT(*)
                FROM operational_status_proposals
                WHERE ares_asset_id = ?
                  AND LOWER(review_state) = 'approved'
            """, (asset_id,)).fetchone()[0]

            rejected = conn.execute("""
                SELECT COUNT(*)
                FROM operational_status_proposals
                WHERE ares_asset_id = ?
                  AND LOWER(review_state) = 'rejected'
            """, (asset_id,)).fetchone()[0]

            proposal_total = conn.execute("""
                SELECT COUNT(*)
                FROM operational_status_proposals
                WHERE ares_asset_id = ?
            """, (asset_id,)).fetchone()[0]

            evidence_count = conn.execute("""
                SELECT COUNT(*)
                FROM operational_status_evidence
                WHERE ares_asset_id = ?
            """, (asset_id,)).fetchone()[0]

            # Review identity before status proposals.
            if provisional:
                stage = "Identity review"
                priority = "High"
                action = (
                    "Verify the Dataset A identity and crosswalk. "
                    "Do not approve status proposals until identity "
                    "is resolved."
                )

            elif not dataset_a_rows:
                stage = "Source discovery"
                priority = "High"
                action = (
                    "Find suitable source records and establish "
                    "a reliable facility identity match."
                )

            elif pending > 0:
                stage = "Proposal review"
                priority = "Medium"
                action = (
                    "Review source evidence and the pending status "
                    "proposal after identity confirmation."
                )

            elif evidence_count == 0:
                stage = "Status verification"
                priority = "Medium"
                action = (
                    "Obtain current, dated evidence from a suitable source."
                )

            elif approved > 0:
                stage = "Monitoring"
                priority = "Low"
                action = (
                    "Monitor for new evidence and reassess when "
                    "conditions change."
                )

            else:
                stage = "Status verification"
                priority = "Medium"
                action = (
                    "Review available evidence and determine whether "
                    "a status proposal is warranted."
                )

            dataset_a_match = (
                "; ".join(row["source_asset_id"] for row in dataset_a_rows)
                if dataset_a_rows else "No match"
            )

            dataset_a_confidence = (
                "; ".join(sorted(set(confidence_values)))
                if confidence_values else "No match"
            )

            dataset_a_method = (
                "; ".join(sorted({
                    row["match_method"] or "Unspecified"
                    for row in dataset_a_rows
                }))
                if dataset_a_rows else None
            )

            jam_match = (
                "; ".join(row["source_asset_id"] for row in jam_rows)
                if jam_rows else "No match"
            )

            conn.execute(f"""
                INSERT INTO {QUEUE_TABLE} (
                    ares_asset_id,
                    facility_name,
                    parish,
                    sector,
                    current_status,
                    current_status_source,
                    jam_register_match,
                    dataset_a_match,
                    dataset_a_confidence,
                    dataset_a_match_method,
                    proposal_count,
                    pending_proposals,
                    approved_proposals,
                    rejected_proposals,
                    evidence_count,
                    review_priority,
                    next_action,
                    queue_updated_at_utc,
                    review_stage
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, (
                asset_id,
                asset["facility_name"],
                asset["parish"],
                asset["sector"],
                asset["operational_status"],
                asset["operational_status_source"],
                jam_match,
                dataset_a_match,
                dataset_a_confidence,
                dataset_a_method,
                proposal_total,
                pending,
                approved,
                rejected,
                evidence_count,
                priority,
                action,
                timestamp,
                stage,
            ))

            stage_counts[stage] += 1
            priority_counts[priority] += 1

        conn.commit()

        print("\nARES STATUS REVIEW QUEUE REFRESHED")
        print("----------------------------------")
        print(f"Facilities processed: {len(assets)}")

        print("\nREVIEW STAGES")
        for stage, count in sorted(stage_counts.items()):
            print(f"{stage}: {count}")

        print("\nPRIORITIES")
        for priority, count in sorted(priority_counts.items()):
            print(f"{priority}: {count}")

        print("\nIDENTITY REVIEW ITEMS")
        rows = conn.execute(f"""
            SELECT
                ares_asset_id,
                facility_name,
                dataset_a_match,
                dataset_a_confidence,
                pending_proposals,
                approved_proposals
            FROM {QUEUE_TABLE}
            WHERE review_stage = 'Identity review'
            ORDER BY ares_asset_id
        """).fetchall()

        for row in rows:
            print(
                f"{row['ares_asset_id']} | "
                f"{row['facility_name']} | "
                f"Dataset A: {row['dataset_a_match']} | "
                f"Confidence: {row['dataset_a_confidence']} | "
                f"Pending: {row['pending_proposals']} | "
                f"Approved: {row['approved_proposals']}"
            )

        print("\nPROPOSAL TOTALS")
        print(f"Pending: {sum(
            conn.execute(
                f"SELECT pending_proposals FROM {QUEUE_TABLE}"
            ).fetchall()[i][0]
            for i in range(len(assets))
        )}")

        print("\nNo master asset statuses, proposal decisions, or evidence records changed.")

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
