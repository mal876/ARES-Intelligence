"""Safely promote the reviewed Dataset A identity crosswalk group 3.

Run from the ARES project root:
    python confirm_datasetA_group3.py

Changes only asset_id_crosswalk.match_confidence and appends an identity review
note. Does not change operational status, proposals, coordinates, or facilities.
A timestamped database backup is created first.
"""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path("Data/processed/ares_environmental.db")

# ARES asset ID -> Dataset A source asset ID.
# Great River WTP is a strong name match; parish/location ambiguity is retained
# in the note and does not constitute current operational verification.
EXPECTED = {
    "ARES-JAM-038": "WAT-005",  # Great River WTP, parish boundary context
}

REVIEW_NOTE = (
    "Identity review: Great River WTP name aligns between the ARES register and "
    "Dataset A source record WAT-005. Dataset A places the site in the St James / "
    "Hanover border area; retain parish/location uncertainty for later coordinate "
    "and site-reference review. Identity confidence promoted to High based on "
    "facility-name alignment. This does not verify current operational status, "
    "service, exact facility boundary, or coordinates."
)


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH.resolve()}\n"
            "Run this script from the ARES project root."
        )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup = DB_PATH.with_name(
        f"{DB_PATH.stem}_before_group3_crosswalk_{stamp}{DB_PATH.suffix}"
    )
    shutil.copy2(DB_PATH, backup)
    print(f"Backup created: {backup}")

    with sqlite3.connect(DB_PATH) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        columns = {
            row["name"] for row in con.execute("PRAGMA table_info(asset_id_crosswalk)")
        }
        required = {"ares_asset_id", "source_asset_id", "match_confidence", "notes"}
        missing = required - columns
        if missing:
            raise RuntimeError(
                f"Crosswalk schema missing required columns: {sorted(missing)}"
            )

        rows = {}
        for ares_id, source_id in EXPECTED.items():
            matches = con.execute(
                "SELECT ares_asset_id, source_asset_id, match_confidence, notes "
                "FROM asset_id_crosswalk WHERE ares_asset_id = ? AND source_asset_id = ?",
                (ares_id, source_id),
            ).fetchall()
            if len(matches) != 1:
                raise RuntimeError(
                    f"Expected exactly one crosswalk for {ares_id} -> {source_id}; "
                    f"found {len(matches)}. No rows changed."
                )
            row = matches[0]
            if str(row["match_confidence"]).strip().casefold() != "provisional":
                raise RuntimeError(
                    f"{ares_id} -> {source_id} is {row['match_confidence']!r}, "
                    "not Provisional. No rows changed; inspect current database first."
                )
            rows[(ares_id, source_id)] = row

        with con:
            for (ares_id, source_id), row in rows.items():
                old_notes = (row["notes"] or "").strip()
                new_notes = (
                    f"{old_notes}\n{REVIEW_NOTE}".strip() if old_notes else REVIEW_NOTE
                )
                con.execute(
                    "UPDATE asset_id_crosswalk SET match_confidence = 'High', notes = ? "
                    "WHERE ares_asset_id = ? AND source_asset_id = ? "
                    "AND match_confidence = 'Provisional'",
                    (new_notes, ares_id, source_id),
                )

        changed = con.execute(
            "SELECT COUNT(*) FROM asset_id_crosswalk WHERE match_confidence = 'High' "
            "AND ares_asset_id = ? AND source_asset_id = ?",
            ("ARES-JAM-038", "WAT-005"),
        ).fetchone()[0]
        if changed != len(EXPECTED):
            raise RuntimeError(
                f"Post-update check expected {len(EXPECTED)} High row, found {changed}."
            )

    print(f"SUCCESS: {changed} Dataset A identity crosswalk promoted to High.")
    print("Changed: match_confidence and review note only.")
    print("Not changed: operational statuses, proposals, coordinates, or facility records.")
    print("Still Provisional for later review: Hunts Bay composite; Doctor Bird barges; "
          "Content Solar coordinate difference; Wigton coordinate difference; "
          "Paradise Park coordinate/site-reference difference; Martha Brae combined "
          "No.1/No.2 scope.")
    print("Next: reopen Infrastructure page and confirm the identity block is cleared for Great River WTP.")


if __name__ == "__main__":
    main()
