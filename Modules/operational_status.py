from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "Data" / "processed" / "ares_environmental.db"

VALID_STATUSES = {"Operational", "Degraded", "Offline", "Unknown"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"ARES master database not found: {DB_PATH}")

    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def initialise_status_engine() -> None:
    """Create the evidence-history table if it does not already exist."""

    with get_connection() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS operational_status_evidence (
                evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ares_asset_id TEXT NOT NULL,
                source_dataset TEXT NOT NULL,
                source_asset_id TEXT,
                source_name TEXT NOT NULL,
                source_document TEXT,
                source_url TEXT,
                evidence_date TEXT,
                retrieved_at_utc TEXT NOT NULL,
                source_reported_status TEXT NOT NULL,
                proposed_status TEXT NOT NULL
                    CHECK (proposed_status IN
                        ('Operational', 'Degraded', 'Offline', 'Unknown')),
                evidence_summary TEXT,
                evidence_hash TEXT NOT NULL,
                match_method TEXT,
                match_confidence TEXT,
                proposal_id INTEGER,
                processing_state TEXT NOT NULL DEFAULT 'Recorded',
                created_at_utc TEXT NOT NULL,
                UNIQUE (ares_asset_id, source_dataset, evidence_hash)
            )
        """)

        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_status_evidence_asset
            ON operational_status_evidence (ares_asset_id)
        """)

        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_status_evidence_date
            ON operational_status_evidence (evidence_date)
        """)


def _evidence_hash(
    ares_asset_id: str,
    source_dataset: str,
    source_asset_id: Optional[str],
    source_reported_status: str,
    evidence_date: Optional[str],
    evidence_summary: Optional[str],
) -> str:
    """Create a repeatable identifier for the same evidence observation."""

    components = [
        ares_asset_id.strip(),
        source_dataset.strip(),
        (source_asset_id or "").strip(),
        source_reported_status.strip(),
        (evidence_date or "").strip(),
        (evidence_summary or "").strip(),
    ]

    raw = "|".join(components)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def record_status_evidence(
    *,
    ares_asset_id: str,
    source_dataset: str,
    source_name: str,
    source_reported_status: str,
    proposed_status: str,
    source_asset_id: Optional[str] = None,
    source_document: Optional[str] = None,
    source_url: Optional[str] = None,
    evidence_date: Optional[str] = None,
    evidence_summary: Optional[str] = None,
) -> dict:
    """
    Record source evidence and link it to an existing proposal or,
    when the asset match is sufficiently strong, create a new proposal.

    This function never updates master_assets.operational_status.
    """

    ares_asset_id = ares_asset_id.strip()
    source_dataset = source_dataset.strip()
    source_name = source_name.strip()
    source_reported_status = source_reported_status.strip()
    proposed_status = proposed_status.strip()

    if not ares_asset_id or not source_dataset or not source_name:
        raise ValueError(
            "Asset ID, source dataset and source name are required."
        )

    if proposed_status not in VALID_STATUSES:
        raise ValueError(
            f"Invalid proposed status: {proposed_status}. "
            f"Allowed values: {sorted(VALID_STATUSES)}"
        )

    if not source_reported_status:
        raise ValueError("The source-reported status must be recorded.")

    retrieved_at = utc_now()

    evidence_hash = _evidence_hash(
        ares_asset_id,
        source_dataset,
        source_asset_id,
        source_reported_status,
        evidence_date,
        evidence_summary,
    )

    result = {
        "evidence_recorded": False,
        "duplicate_evidence": False,
        "proposal_created": False,
        "proposal_id": None,
        "match_confidence": None,
        "processing_state": None,
    }

    with get_connection() as con:
        asset = con.execute("""
            SELECT ares_asset_id
            FROM master_assets
            WHERE ares_asset_id = ?
        """, (ares_asset_id,)).fetchone()

        if asset is None:
            raise ValueError(f"Unknown ARES asset ID: {ares_asset_id}")

        crosswalk = None

        if source_asset_id:
            crosswalk = con.execute("""
                SELECT match_method, match_confidence
                FROM asset_id_crosswalk
                WHERE ares_asset_id = ?
                  AND source_dataset = ?
                  AND source_asset_id = ?
            """, (
                ares_asset_id,
                source_dataset,
                source_asset_id,
            )).fetchone()

        if source_asset_id and crosswalk is None:
            processing_state = "Unmatched"
            match_method = "No matching crosswalk"
            match_confidence = "Unverified"

        elif crosswalk is None:
            processing_state = "Unmatched"
            match_method = "No source asset ID supplied"
            match_confidence = "Unverified"

        else:
            match_method = crosswalk["match_method"] or "Unreviewed"
            match_confidence = crosswalk["match_confidence"] or "Unverified"

            if match_confidence.lower() in {"high", "confirmed"}:
                processing_state = "Pending review"
            else:
                processing_state = "Match review required"

        result["match_confidence"] = match_confidence

        cursor = con.execute("""
            INSERT OR IGNORE INTO operational_status_evidence (
                ares_asset_id,
                source_dataset,
                source_asset_id,
                source_name,
                source_document,
                source_url,
                evidence_date,
                retrieved_at_utc,
                source_reported_status,
                proposed_status,
                evidence_summary,
                evidence_hash,
                match_method,
                match_confidence,
                processing_state,
                created_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ares_asset_id,
            source_dataset,
            source_asset_id,
            source_name,
            source_document,
            source_url,
            evidence_date,
            retrieved_at,
            source_reported_status,
            proposed_status,
            evidence_summary,
            evidence_hash,
            match_method,
            match_confidence,
            processing_state,
            retrieved_at,
        ))

        if cursor.rowcount == 0:
            result["duplicate_evidence"] = True

            existing = con.execute("""
                SELECT evidence_id, proposal_id, processing_state
                FROM operational_status_evidence
                WHERE ares_asset_id = ?
                  AND source_dataset = ?
                  AND evidence_hash = ?
            """, (
                ares_asset_id,
                source_dataset,
                evidence_hash,
            )).fetchone()

            if existing:
                result["evidence_id"] = existing["evidence_id"]
                result["proposal_id"] = existing["proposal_id"]
                result["processing_state"] = existing["processing_state"]

            return result

        evidence_id = cursor.lastrowid
        result["evidence_recorded"] = True
        result["evidence_id"] = evidence_id

        # First check whether this source record already has a proposal.
        # Existing approved or pending decisions must never be overwritten.
        existing_proposal = None

        if source_asset_id:
            existing_proposal = con.execute("""
                SELECT proposal_id, review_state
                FROM operational_status_proposals
                WHERE ares_asset_id = ?
                  AND source_dataset = ?
                  AND source_asset_id = ?
            """, (
                ares_asset_id,
                source_dataset,
                source_asset_id,
            )).fetchone()

        # Link evidence to the existing proposal, even if its crosswalk
        # is provisional. Do not change the proposal's review decision.
        if existing_proposal:
            proposal_id = existing_proposal["proposal_id"]

            con.execute("""
                UPDATE operational_status_evidence
                SET proposal_id = ?,
                    processing_state = 'Existing proposal retained'
                WHERE evidence_id = ?
            """, (proposal_id, evidence_id))

            result["proposal_id"] = proposal_id
            result["processing_state"] = "Existing proposal retained"
            result["existing_review_state"] = existing_proposal["review_state"]

            return result

        # For a genuinely new proposal, require a strong asset match.
        # Provisional and unverified matches remain recorded evidence only.
        if processing_state in {"Match review required", "Unmatched"}:
            result["processing_state"] = processing_state
            return result

        proposal_cursor = con.execute("""
            INSERT INTO operational_status_proposals (
                ares_asset_id,
                source_dataset,
                source_asset_id,
                source_name,
                source_document,
                evidence_date,
                source_reported_status,
                proposed_status,
                match_confidence,
                match_method,
                review_state,
                review_notes,
                created_at_utc,
                updated_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?)
        """, (
            ares_asset_id,
            source_dataset,
            source_asset_id,
            source_name,
            source_document,
            evidence_date,
            source_reported_status,
            proposed_status,
            match_confidence,
            match_method,
            "Generated from recorded source evidence. "
            "Master status unchanged pending review.",
            retrieved_at,
            retrieved_at,
        ))

        proposal_id = proposal_cursor.lastrowid

        con.execute("""
            UPDATE operational_status_evidence
            SET proposal_id = ?,
                processing_state = 'Proposal created'
            WHERE evidence_id = ?
        """, (proposal_id, evidence_id))

        result["proposal_created"] = True
        result["proposal_id"] = proposal_id
        result["processing_state"] = "Proposal created"

    return result


def get_status_evidence_summary() -> dict:
    """Return a compact summary of evidence and proposal processing."""

    initialise_status_engine()

    with get_connection() as con:
        evidence_count = con.execute("""
            SELECT COUNT(*) FROM operational_status_evidence
        """).fetchone()[0]

        state_rows = con.execute("""
            SELECT processing_state, COUNT(*) AS total
            FROM operational_status_evidence
            GROUP BY processing_state
            ORDER BY processing_state
        """).fetchall()

        proposal_rows = con.execute("""
            SELECT review_state, COUNT(*) AS total
            FROM operational_status_proposals
            GROUP BY review_state
            ORDER BY review_state
        """).fetchall()

    return {
        "evidence_records": evidence_count,
        "evidence_states": {
            row["processing_state"]: row["total"] for row in state_rows
        },
        "proposal_states": {
            row["review_state"]: row["total"] for row in proposal_rows
        },
    }


if __name__ == "__main__":
    initialise_status_engine()
    print("ARES operational status engine initialised.")
    print(get_status_evidence_summary())
