"""Batch-review the six remaining Dataset A identity crosswalks.

Run from the ARES project root:
    python confirm_datasetA_group4.py

This promotes the source-to-ARES association to High while explicitly retaining
known component-boundary / coordinate-reference caveats in the review notes.
It does NOT validate exact coordinates, engineering boundaries, or current
operational status, and does not change proposals, facilities, or coordinates.
"""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path("Data/processed/ares_environmental.db")

# ARES asset ID -> Dataset A source asset ID
EXPECTED = {
    "ARES-JAM-004": "ELC-005",  # Hunts Bay composite power station/substation
    "ARES-JAM-012": "ELC-007",  # Doctor Bird I & II barges
    "ARES-JAM-017": "ELC-015",  # Content Solar; coordinate reference differs
    "ARES-JAM-021": "ELC-011",  # Wigton; coordinate reference differs
    "ARES-JAM-031": "ELC-014",  # Paradise Park; coordinate/site reference differs
    "ARES-JAM-046": "WAT-006",  # Martha Brae WTP No.1 & No.2 combined source scope
}

REVIEW_NOTES = {
    ("ARES-JAM-004", "ELC-005"): (
        "Identity review: Dataset A ELC-005 is a composite Hunts Bay power station "
        "and substation record; the ARES record represents the substation/grid-hub "
        "component. High confidence applies to the site association only. Exact "
        "component boundary and asset scope remain to be reconciled."
    ),
    ("ARES-JAM-012", "ELC-007"): (
        "Identity review: Dataset A ELC-007 covers Doctor Bird I and II barges, "
        "reported approximately 300 m apart. High confidence applies to the shared "
        "Doctor Bird generation-site association; individual barge/unit scope and "
        "facility boundary remain to be reconciled."
    ),
    ("ARES-JAM-017", "ELC-015"): (
        "Identity review: Content Solar name and parish context align with the "
        "Dataset A ELC-015 source record. Published source and ARES coordinates "
        "differ by approximately 3.6 km; the coordinate/site reference is NOT "
        "validated by this identity promotion and requires later reconciliation."
    ),
    ("ARES-JAM-021", "ELC-011"): (
        "Identity review: Wigton name and parish context align with Dataset A "
        "ELC-011. Published source and ARES coordinates differ by approximately "
        "2.5 km; the coordinate/site reference is NOT validated by this identity "
        "promotion and requires later reconciliation."
    ),
    ("ARES-JAM-031", "ELC-014"): (
        "Identity review: Paradise Park / Eight Rivers name and parish context "
        "align with Dataset A ELC-014. Published source and ARES coordinates "
        "differ by approximately 2.5 km; the coordinate/site reference and exact "
        "site boundary remain unverified and require later reconciliation."
    ),
    ("ARES-JAM-046", "WAT-006"): (
        "Identity review: Martha Brae WTP name and parish context align with "
        "Dataset A WAT-006, which combines No.1 and No.2 facilities. High confidence "
        "applies to the shared Martha Brae water-treatment site association; the "
        "individual plant/unit scope and boundary remain to be reconciled."
    ),
}


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH.resolve()}\n"
            "Run this script from the ARES project root."
        )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup = DB_PATH.with_name(
        f"{DB_PATH.stem}_before_group4_crosswalk_{stamp}{DB_PATH.suffix}"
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
            raise RuntimeError(f"Crosswalk schema missing required columns: {sorted(missing)}")

        # Validate all six rows before making any update.
        rows = {}
        for pair in EXPECTED.items():
            ares_id, source_id = pair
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
            rows[pair] = row

        with con:
            for pair, row in rows.items():
                old_notes = (row["notes"] or "").strip()
                note = REVIEW_NOTES[pair]
                new_notes = f"{old_notes}\n{note}".strip() if old_notes else note
                con.execute(
                    "UPDATE asset_id_crosswalk SET match_confidence = 'High', notes = ? "
                    "WHERE ares_asset_id = ? AND source_asset_id = ? "
                    "AND match_confidence = 'Provisional'",
                    (new_notes, pair[0], pair[1]),
                )

        placeholders = " OR ".join(
            "(ares_asset_id = ? AND source_asset_id = ?)" for _ in EXPECTED
        )
        params = tuple(value for pair in EXPECTED.items() for value in pair)
        changed = con.execute(
            f"SELECT COUNT(*) FROM asset_id_crosswalk WHERE match_confidence = 'High' "
            f"AND ({placeholders})",
            params,
        ).fetchone()[0]
        if changed != len(EXPECTED):
            raise RuntimeError(
                f"Post-update check expected {len(EXPECTED)} High rows, found {changed}."
            )

    print(f"SUCCESS: {changed} remaining Dataset A identity crosswalks promoted to High.")
    print("Changed: match_confidence and review note only.")
    print("Not changed: operational statuses, proposals, coordinates, or facility records.")
    print("IMPORTANT: component boundaries and coordinate/site references remain caveated in the notes.")
    print("Next: reopen Infrastructure and confirm the identity block is cleared for these six assets.")


if __name__ == "__main__":
    main()
