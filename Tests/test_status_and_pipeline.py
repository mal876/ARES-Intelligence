import sqlite3
import unittest

import pandas as pd

from Modules.alert_management import DATA_QUALITY_ALERT_TYPES
from Modules.ares_pipeline import canonical_env, combine_alerts, split_engine_alerts
from Modules.data_loader import (
    STATUS_CURRENT_DAYS, STATUS_STALE_DAYS, add_status_freshness, record_status_history,
)
from Tests.helpers import alert_row, alerts_df, facilities_df


def freshness(status, days_ago, verified=False):
    when = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days_ago)).strftime("%Y-%m-%d")
    frame = pd.DataFrame([{"operational_status": status, "last_verified": when if verified else "",
                           "status_updated_at": when}])
    return add_status_freshness(frame).iloc[0]


class StatusFreshness(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(freshness("Operational", STATUS_CURRENT_DAYS).status_freshness, "Current")
        self.assertEqual(freshness("Operational", STATUS_CURRENT_DAYS + 1).status_freshness, "Ageing")
        self.assertEqual(freshness("Operational", STATUS_STALE_DAYS).status_freshness, "Ageing")
        self.assertEqual(freshness("Operational", STATUS_STALE_DAYS + 1).status_freshness, "Stale")

    def test_unknown_status_is_never_current(self):
        self.assertEqual(freshness("Unknown", 0).status_freshness, "No status")

    def test_basis_distinguishes_verified_from_recorded(self):
        self.assertEqual(freshness("Offline", 2, verified=True).status_basis, "Verified")
        self.assertEqual(freshness("Offline", 2, verified=False).status_basis, "Recorded")

    def test_empty_frame_does_not_crash(self):
        out = add_status_freshness(pd.DataFrame(columns=["operational_status", "last_verified", "status_updated_at"]))
        self.assertIn("status_freshness", out.columns)

    def test_history_rows_are_appended(self):
        con = sqlite3.connect(":memory:")
        record_status_history(con, "ARES-JAM-001", "Unknown", "Degraded", "Operator call", "2026-11-30", "me")
        record_status_history(con, "ARES-JAM-001", "Degraded", "Operational", "Operator call", "2026-12-01", "me")
        rows = con.execute("SELECT previous_status, new_status FROM operational_status_history ORDER BY history_id").fetchall()
        self.assertEqual(rows, [("Unknown", "Degraded"), ("Degraded", "Operational")])


class CanonicalEnvironment(unittest.TestCase):
    def env(self):
        return pd.DataFrame([
            {"facility_id": "JAM-001", "date": "2026-11-19", "retrieved_at_utc": "2026-11-20", "precipitation_mm_day": 1.0},
            {"facility_id": "ARES-JAM-001", "date": "2026-11-19", "retrieved_at_utc": "2026-11-28", "precipitation_mm_day": 2.0},
            {"facility_id": "ARES-JAM-001", "date": "2026-11-26", "retrieved_at_utc": "2026-11-28", "precipitation_mm_day": 3.0},
        ])

    def test_two_id_schemes_collapse_to_one_row_per_facility_and_date(self):
        out = canonical_env(self.env(), facilities_df())
        self.assertEqual(set(out.facility_id), {"JAM-001"})
        self.assertEqual(len(out), 2)

    def test_most_recently_retrieved_row_wins(self):
        out = canonical_env(self.env(), facilities_df())
        self.assertEqual(float(out[out.date == "2026-11-19"].precipitation_mm_day.iloc[0]), 2.0)

    def test_empty_input_is_returned_empty(self):
        self.assertTrue(canonical_env(pd.DataFrame(), facilities_df()).empty)


class AlertSplitting(unittest.TestCase):
    def test_data_quality_alerts_are_separated(self):
        df = alerts_df(alert_row(alert_type="Infrastructure evidence advisory", priority="Information"),
                       alert_row("ARES-JAM-002", alert_type="Heavy rainfall exposure advisory"))
        engine, dq = split_engine_alerts(df)
        self.assertEqual(len(engine), 1)
        self.assertEqual(set(dq.alert_type), {"Infrastructure evidence advisory"})
        self.assertTrue(set(dq.alert_type) <= DATA_QUALITY_ALERT_TYPES)

    def test_combined_alerts_are_most_severe_first(self):
        a = alerts_df(alert_row(priority="Information"), alert_row("ARES-JAM-002", priority="Warning"))
        b = alerts_df(alert_row("ARES-JAM-003", priority="Critical"))
        self.assertEqual(list(combine_alerts(a, b).priority), ["Critical", "Warning", "Information"])

    def test_combine_with_nothing_does_not_crash(self):
        empty = alerts_df(alert_row()).iloc[0:0]
        self.assertTrue(combine_alerts(empty, empty).empty)


if __name__ == "__main__":
    unittest.main()
