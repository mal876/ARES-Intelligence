import unittest

from Modules.live_weather_alerts import (
    FORECAST_RAIN_TYPE, FORECAST_WIND_TYPE, OFFICIAL_ALERT_PREFIX,
    generate_forecast_alerts, generate_official_alerts, parish_forecast_summary,
)
from Tests.helpers import facilities_df, open_weather


class ForecastAlerts(unittest.TestCase):
    def test_below_thresholds_produces_no_alerts(self):
        df, summary = generate_forecast_alerts(facilities_df(), open_weather(rain_per_hour=0.5, gust=30))
        self.assertTrue(df.empty)
        self.assertEqual(summary["status"], "ok")

    def test_rain_bands(self):
        # 1.1 mm/h x 24 = 26.4 mm -> Advisory ; 2.2 mm/h x 24 = 52.8 mm -> Warning
        advisory, _ = generate_forecast_alerts(facilities_df(), open_weather(rain_per_hour=1.1))
        warning, _ = generate_forecast_alerts(facilities_df(), open_weather(rain_per_hour=2.2))
        self.assertEqual(set(advisory[advisory.alert_type == FORECAST_RAIN_TYPE].priority), {"Advisory"})
        self.assertEqual(set(warning[warning.alert_type == FORECAST_RAIN_TYPE].priority), {"Warning"})

    def test_gust_bands(self):
        advisory, _ = generate_forecast_alerts(facilities_df(), open_weather(gust=65))
        warning, _ = generate_forecast_alerts(facilities_df(), open_weather(gust=95))
        self.assertEqual(set(advisory[advisory.alert_type == FORECAST_WIND_TYPE].priority), {"Advisory"})
        self.assertEqual(set(warning[warning.alert_type == FORECAST_WIND_TYPE].priority), {"Warning"})

    def test_forecast_is_never_critical(self):
        df, _ = generate_forecast_alerts(facilities_df(), open_weather(rain_per_hour=50, gust=200))
        self.assertNotIn("Critical", set(df.priority))

    def test_only_facilities_in_affected_parishes_are_flagged(self):
        df, _ = generate_forecast_alerts(facilities_df(), open_weather(rain_per_hour=3, parishes=("Kingston",)))
        self.assertEqual(set(df.parish), {"Kingston"})

    def test_unavailable_feed_returns_nothing_and_says_so(self):
        df, summary = generate_forecast_alerts(facilities_df(), {"status": "error", "parishes": {}})
        self.assertTrue(df.empty)
        self.assertEqual(summary["status"], "unavailable")

    def test_next_24_hours_only(self):
        weather = open_weather(rain_per_hour=0.0)
        record = weather["parishes"]["Kingston"]
        record["hourly"]["precipitation"] = [0.0] * 24 + [10.0] * 24  # heavy rain only tomorrow
        summary = parish_forecast_summary(record)
        # current time is 10:00, so the window is 10:00 today to 09:00 tomorrow
        self.assertEqual(summary["hours_covered"], 24)
        self.assertEqual(summary["rain_24h_mm"], 100.0)  # 10 tomorrow hours x 10 mm


class OfficialAlerts(unittest.TestCase):
    def cap(self, **overrides):
        alert = {"event": "Flood Watch", "headline": "Flood Watch", "severity": "Moderate", "areas": ["Kingston"],
                 "urgency": "Expected", "certainty": "Likely", "expires": "x", "instruction": ""}
        alert.update(overrides)
        return {"status": "ok", "alerts": [alert]}

    def test_severity_mapping(self):
        for severity, expected in [("Extreme", "Critical"), ("Severe", "Warning"), ("Moderate", "Advisory"),
                                   ("Minor", "Information"), ("Unknown", "Information")]:
            df, _ = generate_official_alerts(facilities_df(), self.cap(severity=severity))
            self.assertEqual(set(df.priority), {expected}, severity)

    def test_matches_named_parish_only(self):
        df, _ = generate_official_alerts(facilities_df(), self.cap(areas=["St. Andrew"]))
        self.assertEqual(set(df.parish), {"St. Andrew"})
        self.assertTrue(df.alert_type.iloc[0].startswith(OFFICIAL_ALERT_PREFIX))

    def test_alert_without_areas_applies_nationwide(self):
        df, _ = generate_official_alerts(facilities_df(), self.cap(areas=[]))
        self.assertEqual(len(df), 3)

    def test_feed_error_is_not_an_all_clear(self):
        df, summary = generate_official_alerts(facilities_df(), {"status": "error", "message": "down"})
        self.assertTrue(df.empty)
        self.assertEqual(summary["status"], "unavailable")

    def test_no_active_alerts(self):
        df, summary = generate_official_alerts(facilities_df(), {"status": "ok", "alerts": []})
        self.assertTrue(df.empty)
        self.assertEqual(summary["status"], "ok")


if __name__ == "__main__":
    unittest.main()
