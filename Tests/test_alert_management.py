import unittest

from Modules import alert_management as am
from Tests.helpers import TempDbTestCase, alert_row, alerts_df


class SyncAndResolve(TempDbTestCase):
    def test_sync_does_not_duplicate(self):
        df = alerts_df(alert_row())
        self.assertEqual(am.sync_generated_alerts(df), 1)
        self.assertEqual(am.sync_generated_alerts(df), 0)
        self.assertEqual(len(am.get_managed_alerts()), 1)

    def test_new_assessment_date_creates_a_new_alert(self):
        am.sync_generated_alerts(alerts_df(alert_row(date="2026-11-26")))
        am.sync_generated_alerts(alerts_df(alert_row(date="2026-11-27")))
        self.assertEqual(len(am.get_managed_alerts()), 2)

    def test_cleared_untouched_alert_is_resolved_and_logged(self):
        am.sync_generated_alerts(alerts_df(alert_row(date="2026-11-26")))
        closed = am.resolve_cleared_alerts(alerts_df(alert_row(date="2026-11-27")), scope_types=am.ENGINE_ALERT_TYPES)
        self.assertEqual(closed, 1)
        old = [a for a in am.get_managed_alerts() if a["assessment_date"] == "2026-11-26"][0]
        self.assertEqual(old["status"], "Resolved")
        self.assertEqual(am.get_alert_history(old["alert_id"])[0]["performed_by"], "ARES System")

    def test_still_active_alert_is_kept(self):
        df = alerts_df(alert_row())
        am.sync_generated_alerts(df)
        self.assertEqual(am.resolve_cleared_alerts(df, scope_types=am.ENGINE_ALERT_TYPES), 0)
        self.assertEqual(am.get_managed_alerts()[0]["status"], "New")

    def test_analyst_worked_alerts_are_never_auto_closed(self):
        am.sync_generated_alerts(alerts_df(alert_row()))
        alert_id = am.get_managed_alerts()[0]["alert_id"]
        am.update_alert(alert_id=alert_id, status="Acknowledged", assigned_to="me", priority="Advisory",
                        notes="looking", performed_by="tester")
        self.assertEqual(am.resolve_cleared_alerts(None, scope_types=am.ENGINE_ALERT_TYPES), 0)
        self.assertEqual(am.get_managed_alerts()[0]["status"], "Acknowledged")

    def test_alerts_outside_scope_are_left_alone(self):
        am.sync_generated_alerts(alerts_df(alert_row(alert_type="Forecast heavy rainfall advisory")))
        self.assertEqual(am.resolve_cleared_alerts(None, scope_types=am.ENGINE_ALERT_TYPES), 0)

    def test_prefix_scope_for_official_alerts(self):
        am.sync_generated_alerts(alerts_df(alert_row(alert_type="Official alert: Flood Watch")))
        self.assertEqual(am.resolve_cleared_alerts(None, scope_prefixes=("Official alert: ",)), 1)

    def test_data_quality_types_are_closed_when_passed_no_active_alerts(self):
        am.sync_generated_alerts(alerts_df(alert_row(alert_type="Infrastructure evidence advisory", priority="Information")))
        self.assertEqual(am.resolve_cleared_alerts(None, scope_types=am.DATA_QUALITY_ALERT_TYPES), 1)


if __name__ == "__main__":
    unittest.main()
