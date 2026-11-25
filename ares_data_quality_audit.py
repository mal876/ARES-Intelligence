from pathlib import Path
import sqlite3

DB = Path('Data/processed/ares_environmental.db')
if not DB.exists():
    raise SystemExit(f'Database not found: {DB.resolve()}\nRun this script from your ARES project root.')

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

print('ARES DATA-QUALITY AUDIT (READ ONLY)')
print(f'Database: {DB.resolve()}')
print('No records will be changed.\n')

cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
tables = [r['name'] for r in cur.fetchall()]

focus = ['master_assets', 'facility_elevations', 'facility_drainage', 'environmental_observations', 'operational_status_review_queue']
ordered = [t for t in focus if t in tables] + [t for t in tables if t not in focus]

for table in ordered:
    safe = table.replace('"', '""')
    cur.execute(f'PRAGMA table_info("{safe}")')
    cols = [r['name'] for r in cur.fetchall()]
    cur.execute(f'SELECT COUNT(*) AS n FROM "{safe}"')
    count = cur.fetchone()['n']
    print(f'[{table}] rows={count}')
    if not cols or count == 0:
        print('  (no columns or no records)')
        continue
    # Report likely data-quality fields, plus identifiers and schema for key facility tables.
    candidates = [c for c in cols if any(k in c.lower() for k in (
        'lat', 'lon', 'long', 'coord', 'elev', 'drain', 'verified', 'verification',
        'source', 'confidence', 'status', 'parish', 'name', 'asset_id', 'facility_id',
        'observed', 'observation', 'date', 'timestamp', 'rain', 'wind', 'temperature'
    ))]
    if table in focus:
        print('  columns: ' + ', '.join(cols))
    for col in candidates:
        colq = '"' + col.replace('"', '""') + '"'
        cur.execute(f'SELECT COUNT(*) AS missing FROM "{safe}" WHERE {colq} IS NULL OR TRIM(CAST({colq} AS TEXT)) = ""')
        missing = cur.fetchone()['missing']
        pct = (missing / count * 100) if count else 0
        print(f'  {col}: missing={missing}/{count} ({pct:.1f}%)')
    print()

conn.close()
print('AUDIT COMPLETE. Read-only; no database changes made.')
