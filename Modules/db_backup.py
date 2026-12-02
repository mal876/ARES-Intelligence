"""
ARES Intelligence - database backups.

Uses SQLite's own backup API, so a copy is consistent even while the dashboard
or the monitor is writing. Backups go to Data/processed/backups/ (ignored by
git). The newest `keep` copies are kept and older ones are removed.

To restore: close ARES, then copy a backup over
Data/processed/ares_environmental.db.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from Modules import alert_management as _am


def _paths(db_path=None, backup_dir=None):
    db = Path(db_path) if db_path else Path(_am.DB_PATH)
    return db, (Path(backup_dir) if backup_dir else db.parent / "backups")


def backup_database(reason="manual", keep=10, db_path=None, backup_dir=None):
    """Create a consistent copy and prune old ones. Returns the new file's path."""
    db, folder = _paths(db_path, backup_dir)
    if not db.exists():
        raise FileNotFoundError(f"Database not found: {db}")
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", str(reason).lower()).strip("-") or "manual"
    target = folder / f"ares_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{slug}.db"

    source = sqlite3.connect(db)
    try:
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()

    for old in sorted(folder.glob("ares_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)[max(1, int(keep)):]:
        try:
            old.unlink()
        except OSError:
            pass
    return target


def list_backups(db_path=None, backup_dir=None):
    """Backups newest first: name, size_mb, created (UTC text) and age_hours."""
    _, folder = _paths(db_path, backup_dir)
    now = datetime.now(timezone.utc).timestamp()
    rows = []
    for path in sorted(folder.glob("ares_*.db"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.exists() else []:
        stat = path.stat()
        rows.append({
            "name": path.name,
            "size_mb": round(stat.st_size / 1_048_576, 1),
            "created": datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "age_hours": round((now - stat.st_mtime) / 3600, 1),
        })
    return rows


def ensure_daily_backup(max_age_hours=24, keep=10, db_path=None, backup_dir=None):
    """Back up only if the newest backup is older than max_age_hours. Returns the path or None."""
    existing = list_backups(db_path, backup_dir)
    if existing and existing[0]["age_hours"] < max_age_hours:
        return None
    return backup_database("daily", keep=keep, db_path=db_path, backup_dir=backup_dir)
