import sqlite3
import shutil
from pathlib import Path
from datetime import datetime

root = Path(__file__).resolve().parent
db = root / "Data" / "processed" / "ares_environmental.db"
table = "operational_status_review_queue"

notes = {
"ARES-JAM-001": "Dataset A ELC-008 WKPP: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-002": "Dataset A ELC-009 JPPC: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-003": "Dataset A ELC-010 Rockfort: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-004": "Dataset A ELC-005: component boundary review. Source combines Hunts Bay Power Station and Substation; ARES record is substation/grid hub.",
"ARES-JAM-006": "Dataset A WAT-003 Constant Spring WTP: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-008": "Dataset A WAT-002 Hermitage Dam: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-011": "Dataset A ELC-001 SJPC: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-012": "Dataset A ELC-007 Doctor Bird I & II: verify whether ARES boundary covers both barges or a component. Source coordinates unpublished.",
"ARES-JAM-014": "Dataset A WAT-010 Soapberry: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-015": "Dataset A TEL-001 Digicel Caymanas: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-016": "Dataset A ELC-003 Jamalco CHP: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-017": "Dataset A ELC-015 Content Solar: source point 17.9462,-77.3097; ARES point 17.92556,-77.28306; approx 3.63 km separation. Verify location reference.",
"ARES-JAM-021": "Dataset A ELC-011 Wigton: source point 17.9132,-77.5356; ARES point 17.90889,-77.55861; approx 2.48 km separation. Verify location reference.",
"ARES-JAM-026": "Dataset A ELC-012 BMR Wind Farm: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-027": "Dataset A ELC-016 Maggotty Hydro: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-028": "Dataset A ELC-013 Munro Wind Farm: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-031": "Dataset A ELC-014 Paradise Park: source point 18.2269,-78.1023; ARES point 18.23861,-78.08194; approx 2.51 km separation. Verify location reference and current condition.",
"ARES-JAM-032": "Dataset A WAT-008 Roaring River: verify plant and pumping-station component boundary. Source coordinates unpublished.",
"ARES-JAM-036": "Dataset A WAT-007 Logwood WTP: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-038": "Dataset A WAT-005 Great River WTP: source describes St. James/Hanover border; verify exact location/parish boundary.",
"ARES-JAM-041": "Dataset A ELC-004 Bogue Power Station: name/parish alignment; source coordinates unpublished. Retain provisional.",
"ARES-JAM-046": "Dataset A WAT-006 Martha Brae WTP No. 1 & 2: verify whether ARES record covers both plants or one component."
}

if not db.exists():
    raise SystemExit(f"Database not found: {db}")

backup = db.with_name(
    f"{db.stem}_before_datasetA_notes_{datetime.now():%Y%m%d_%H%M%S}{db.suffix}"
)
shutil.copy2(db, backup)
print("Backup created:", backup)

con = sqlite3.connect(db)
try:
    cols = [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]
    if not cols:
        raise RuntimeError(f"Missing table: {table}")
    if "ares_asset_id" not in cols:
        raise RuntimeError(f"Missing ares_asset_id column. Found: {cols}")

    if "source_comparison_notes" not in cols:
        con.execute(
            f'ALTER TABLE "{table}" ADD COLUMN source_comparison_notes TEXT'
        )

    rows = dict(con.execute(
        f'SELECT ares_asset_id, source_comparison_notes FROM "{table}"'
    ).fetchall())

    missing = sorted(set(notes) - set(rows))
    if missing:
        raise RuntimeError("Missing queue records: " + ", ".join(missing))

    marker = "DATASET A SOURCE COMPARISON:"
    for asset_id, note in notes.items():
        old = (rows.get(asset_id) or "").split(marker)[0].strip()
        value = (old + "\n\n" if old else "") + marker + "\n" + note
        con.execute(
            f'UPDATE "{table}" SET source_comparison_notes=? WHERE ares_asset_id=?',
            (value, asset_id)
        )

    con.commit()
    count = con.execute(
        f'SELECT COUNT(*) FROM "{table}" WHERE source_comparison_notes LIKE ?',
        (f"%{marker}%",)
    ).fetchone()[0]
    print(f"SUCCESS: {count} review notes saved. Expected: 22.")
    print("No statuses, proposals, crosswalk confidence, or coordinates changed.")
except Exception:
    con.rollback()
    raise
finally:
    con.close()
