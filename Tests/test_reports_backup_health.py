import sqlite3
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from Modules import db_backup, system_health
from Modules.report_builder import build_facility_report, build_situation_report
from Tests.helpers import TempDbTestCase


class PdfReports(unittest.TestCase):
    def test_situation_report_builds_with_missing_values(self):
        pdf = build_situation_report({
            "generated_at": "now", "data_notes": [("amber", "Old data", "text")],
            "counts": {"total": 70, "operational": None, "disrupted": 0, "unknown": 46, "elevated": 39, "hi_alerts": 0},
            "official_alerts": None, "alerts": pd.DataFrame(), "parish_forecast": pd.DataFrame(),
            "disrupted": pd.DataFrame(), "top_exposure": pd.DataFrame()})
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_facility_report_survives_na_and_odd_characters(self):
        pdf = build_facility_report({
            "generated_at": "now",
            "facility": {"facility_name": "Substation ≥ 5 – “test”", "ares_asset_id": "ARES-JAM-001", "latitude": pd.NA,
                         "operational_status": "Unknown", "status_freshness": "No status", "parish": pd.NA},
            "exposure": {"combined_exposure": pd.NA}, "vulnerability": {}, "live": {}, "alerts": None, "storms": None, "ai": None})
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_facility_report_includes_an_ai_assessment(self):
        pdf = build_facility_report({
            "facility": {"facility_name": "X", "ares_asset_id": "A"}, "live": {},
            "ai": {"mode": "AI", "assessment": {"assessment_summary": "s", "missing_information": ["drainage"],
                                                "evidence_observed": [{"category": "c", "finding": "f"}]}}})
        self.assertTrue(pdf.startswith(b"%PDF"))


class Backups(unittest.TestCase):
    def make_db(self, folder):
        path = Path(folder) / "ares_environmental.db"
        con = sqlite3.connect(path); con.execute("CREATE TABLE t (x INTEGER)"); con.execute("INSERT INTO t VALUES (7)")
        con.commit(); con.close()
        return path

    def test_backup_is_a_usable_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self.make_db(tmp)
            copy = db_backup.backup_database("test run", db_path=db)
            self.assertEqual(sqlite3.connect(copy).execute("SELECT x FROM t").fetchone()[0], 7)
            self.assertIn("test-run", copy.name)

    def test_old_backups_are_pruned(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self.make_db(tmp)
            for i in range(5):
                db_backup.backup_database(f"n{i}", keep=3, db_path=db)
            self.assertEqual(len(db_backup.list_backups(db_path=db)), 3)

    def test_daily_backup_runs_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self.make_db(tmp)
            self.assertIsNotNone(db_backup.ensure_daily_backup(db_path=db))
            self.assertIsNone(db_backup.ensure_daily_backup(db_path=db))

    def test_missing_database_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                db_backup.backup_database(db_path=Path(tmp) / "nope.db")


class Health(TempDbTestCase):
    def test_heartbeat_round_trip_and_update(self):
        system_health.record_heartbeat("monitor", "ok", "first")
        system_health.record_heartbeat("monitor", "error", "second")
        beat = system_health.get_heartbeats()["monitor"]
        self.assertEqual((beat["status"], beat["detail"]), ("error", "second"))
        self.assertLess(beat["age_hours"], 0.1)

    def test_table_counts_and_integrity(self):
        counts = dict(system_health.table_counts())
        self.assertIn("managed_alerts", counts)
        self.assertEqual(system_health.integrity_check(), "ok")

    def test_package_versions_report_python(self):
        self.assertIn("Python", system_health.package_versions())


if __name__ == "__main__":
    unittest.main()
