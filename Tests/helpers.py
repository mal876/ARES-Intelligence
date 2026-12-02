"""Shared test helpers: an isolated temporary database and small fixtures."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from Modules import alert_management as am


class TempDbTestCase(unittest.TestCase):
    """Points the alert module (and everything built on it) at a throwaway database."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_path = am.DB_PATH
        am.DB_PATH = Path(self._tmp.name) / "test.db"
        am.initialise_alert_management()

    def tearDown(self):
        am.DB_PATH = self._old_path
        self._tmp.cleanup()


def alert_row(asset="ARES-JAM-001", alert_type="Heavy rainfall exposure advisory", priority="Advisory",
              date="2026-11-26", name="Test Facility"):
    return {
        "facility_id": asset.replace("ARES-", ""), "ares_asset_id": asset, "facility_name": name,
        "sector": "Water", "parish": "Kingston", "alert_type": alert_type, "priority": priority,
        "status": "Requires analyst review", "main_driver": "Rainfall", "assessment_date": date,
        "message": "m", "explanation": "e",
    }


def alerts_df(*rows):
    return pd.DataFrame(list(rows))


def open_weather(rain_per_hour=0.0, gust=20.0, parishes=("Kingston", "St. Andrew")):
    """A weather payload shaped like fetch_jamaica_weather output, flat over 48 hours."""
    hours = [f"2026-11-30T{h:02d}:00" for h in range(24)] + [f"2026-12-01T{h:02d}:00" for h in range(24)]
    record = {
        "reference": "x", "latitude": 18.0, "longitude": -77.0,
        "current": {"time": "2026-11-30T10:00"},
        "hourly": {"time": hours, "precipitation": [rain_per_hour] * 48,
                   "wind_gusts_10m": [gust] * 48, "wind_speed_10m": [gust / 2] * 48},
    }
    return {"status": "ok", "fetched_at_jamaica": "2026-11-30 10:00:00",
            "parishes": {p: dict(record) for p in parishes}}


def facilities_df():
    return pd.DataFrame([
        {"facility_id": "JAM-001", "ares_asset_id": "ARES-JAM-001", "facility_name": "A", "sector": "Water", "parish": "Kingston"},
        {"facility_id": "JAM-002", "ares_asset_id": "ARES-JAM-002", "facility_name": "B", "sector": "Electricity", "parish": "St. Andrew"},
        {"facility_id": "JAM-003", "ares_asset_id": "ARES-JAM-003", "facility_name": "C", "sector": "Telecommunications", "parish": "Portland"},
    ])
