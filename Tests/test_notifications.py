import os
import unittest
from unittest import mock

from Modules import alert_management as am
from Modules import notifications as n
from Tests.helpers import TempDbTestCase, alert_row, alerts_df


class Notifications(TempDbTestCase):
    def setUp(self):
        super().setUp()
        am.sync_generated_alerts(alerts_df(
            alert_row("ARES-JAM-001", "Forecast heavy rainfall advisory", "Warning"),
            alert_row("ARES-JAM-002", "Critical infrastructure disruption advisory", "Critical"),
            alert_row("ARES-JAM-003", "Heavy rainfall exposure advisory", "Advisory"),
            alert_row("ARES-JAM-004", "Wind exposure advisory", "Information"),
        ))

    def test_only_warning_and_critical_new_alerts_are_pending(self):
        pending = n.pending_notifications("email")
        self.assertEqual({a["priority"] for a in pending}, {"Warning", "Critical"})
        self.assertEqual(pending[0]["priority"], "Critical")  # most severe first

    def test_no_channel_configured_sends_nothing(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(n.send_pending()["no_channel"])

    def test_sent_once_per_channel(self):
        calls = []
        with mock.patch.dict(n._SENDERS, {"email": lambda s, b: calls.append(s) or "to@x"}):
            first = n.send_pending(channels=["email"])
            second = n.send_pending(channels=["email"])
        self.assertEqual(first["sent"], {"email": 2})
        self.assertTrue(second["nothing_to_send"])
        self.assertEqual(len(calls), 1)

    def test_failure_is_logged_and_retried(self):
        def boom(subject, body):
            raise ConnectionRefusedError("nope")
        with mock.patch.dict(n._SENDERS, {"email": boom}):
            result = n.send_pending(channels=["email"])
        self.assertIn("email", result["failed"])
        self.assertEqual(len(n.pending_notifications("email")), 2)  # still waiting
        with mock.patch.dict(n._SENDERS, {"email": lambda s, b: "to@x"}):
            self.assertEqual(n.send_pending(channels=["email"])["sent"], {"email": 2})

    def test_channels_are_tracked_independently(self):
        with mock.patch.dict(n._SENDERS, {"email": lambda s, b: "e", "webhook": lambda s, b: "w"}):
            n.send_pending(channels=["email"])
            self.assertEqual(len(n.pending_notifications("webhook")), 2)

    def test_acknowledged_alerts_are_not_sent(self):
        alert_id = [a for a in am.get_managed_alerts() if a["priority"] == "Critical"][0]["alert_id"]
        am.update_alert(alert_id=alert_id, status="Acknowledged", assigned_to="", priority="Critical", notes="", performed_by="t")
        self.assertEqual([a["priority"] for a in n.pending_notifications("email")], ["Warning"])

    def test_message_carries_the_advisory_disclaimer(self):
        text = n._digest(n.pending_notifications("email"))
        self.assertIn("not official warnings", text)
        self.assertIn("Jamaica Meteorological Service", text)

    def test_channel_status_never_exposes_secrets(self):
        env = {"ARES_SMTP_HOST": "h", "ARES_EMAIL_FROM": "a@b", "ARES_EMAIL_TO": "x@y, z@w", "ARES_SMTP_PASSWORD": "secret"}
        with mock.patch.dict(os.environ, env, clear=True):
            status = n.channel_status()
        self.assertTrue(status["email"])
        self.assertEqual(status["email_recipients"], 2)
        self.assertNotIn("secret", str(status))


if __name__ == "__main__":
    unittest.main()
