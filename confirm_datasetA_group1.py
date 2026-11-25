"""Safely promote the first 10 reviewed Dataset A asset identity crosswalks.

Run from the ARES project root:
    python confirm_datasetA_group1.py

This changes only asset_id_crosswalk.match_confidence and appends an identity
review note. It does NOT change operational status, proposals, coordinates, or
any other tables. A timestamped database backup is created first.
"""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path("Data/processed/ares_environmental.db")

# ARES asset ID -> Dataset A source asset ID; names/parish are supported by
# JamaicaARESMasterDataPackage Updated.pdf, Dataset A.
EXPECTED = {
    "ARES-JAM-001": "ELC-008",  # WKPP
    "ARES-JAM-002": "ELC-009",  # JPPC
    "ARES-JAM-003": "ELC-010",  # JPS Rockfort
    "ARES-JAM-006": "WAT-003",  # Constant Spring WTP
    "ARES-JAM-008": "WAT-002",  # Hermitage Dam
    "ARES-JAM-011": "ELC-001",  # South Jamaica Power Centre
    "ARES-JAM-014": "WAT-010",  # Soapberry WWTP
    "ARES-JAM-015": "TEL-001",  # Digicel Caymanas Data Centre
    "ARES-JAM-016": "ELC-003",  # Jamalco Clarendon CHP
    "ARES-JAM-041": "ELC-004",  # Bogue Power Station
}

REVIEW_NOTE = (
    "Identity review: Dataset A facility name and parish align with the ARES "
    "register record; source asset ID checked against the reviewed Dataset A "
    "crosswalk. Identity confidence promoted to High. This is not a live "
    "operational-status verification."
)


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH.resolve()}\n"
            "Run this script from the ARES project root."
        )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup = DB_PATH.with_name(f"{DB_PATH.stem}_before_group1_crosswalk_{stamp}{DB_PATH.suffix}")
    shutil.copy2(DB_PATH, backup)
    print(f"Backup created: {backup}")

    with sqlite3.connect(DB_PATH) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        columns = {row["name"] for row in con.execute("PRAGMA table_info(asset_id_crosswalk)")}
        required = {"ares_asset_id", "source_asset_id", "match_confidence", "notes"}
        missing = required - columns
        if missing:
            raise RuntimeError(f"Crosswalk schema missing required columns: {sorted(missing)}")

        # Validate all rows before making any changes.
        rows = {}
        for ares_id, source_id in EXPECTED.items():
            matches = con.execute(
                "SELECT ares_asset_id, source_asset_id, match_confidence, notes "
                "FROM asset_id_crosswalk WHERE ares_asset_id = ? AND source_asset_id = ?",
                (ares_id, source_id),
            ).fetchall()
            if len(matches) != 1:
                raise RuntimeError(
                    f"Expected exactly one crosswalk for {ares_id} -> {source_id}; found {len(matches)}. No rows changed."
                )
            row = matches[0]
            if str(row["match_confidence"]).strip().casefold() != "provisional":
                raise RuntimeError(
                    f"{ares_id} -> {source_id} is {row['match_confidence']!r}, not Provisional. "
                    "No rows changed; inspect current database first."
                )
            rows[(ares_id, source_id)] = row

        # All preconditions passed; update in one transaction.
        with con:
            for (ares_id, source_id), row in rows.items():
                old_notes = (row["notes"] or "").strip()
                if REVIEW_NOTE not in old_notes:
                    new_notes = f"{old_notes}\n{REVIEW_NOTE}".strip() if old_notes else REVIEW_NOTE
                else:
                    new_notes = old_notes
                con.execute(
                    "UPDATE asset_id_crosswalk SET match_confidence = 'High', notes = ? "
                    "WHERE ares_asset_id = ? AND source_asset_id = ? AND match_confidence = 'Provisional'",
                    (new_notes, ares_id, source_id),
                )

        changed = con.execute(
            "SELECT COUNT(*) FROM asset_id_crosswalk WHERE match_confidence = 'High' "
            "AND (" + " OR ".join("(ares_asset_id = ? AND source_asset_id = ?)" for _ in EXPECTED) + ")",
            tuple(value for pair in EXPECTED.items() for value in pair),
        ).fetchone()[0]
        if changed != len(EXPECTED):
            raise RuntimeError(f"Post-update check expected {len(EXPECTED)} High rows, found {changed}.")

    print(f"SUCCESS: {changed} Dataset A identity crosswalks promoted to High.")
    print("Changed: match_confidence and review note only.")
    print("Not changed: operational statuses, proposals, coordinates, or facility records.")
    print("Next: reopen Infrastructure page and confirm these proposals no longer show the provisional-identity block.")


if __name__ == "__main__":
    main()
