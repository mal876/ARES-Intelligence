import os
import socket
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock
from urllib.error import URLError

import check_connection as cc
from Modules import ares_jamaica_weather as weather
from Modules import net
from Modules.live_weather_alerts import generate_forecast_alerts
from Tests.helpers import facilities_df


def result(name, dns, system, direct):
    return {"name": name, "host": name.lower(), "dns_ok": dns,
            "system": (system, "detail", "ok" if system else "refused"),
            "direct": (direct, "detail", "ok" if direct else "refused")}


class Classification(unittest.TestCase):
    def test_refused_by_type_and_by_windows_code(self):
        self.assertEqual(cc.classify(URLError(ConnectionRefusedError())), "refused")
        self.assertEqual(cc.classify(URLError(OSError(10061, "No connection could be made because the target machine actively refused it"))), "refused")

    def test_dns_timeout_tls(self):
        self.assertEqual(cc.classify(URLError(socket.gaierror(-2, "Name or service not known"))), "dns")
        self.assertEqual(cc.classify(URLError(TimeoutError("timed out"))), "timeout")
        self.assertEqual(cc.classify(URLError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")), "tls")


class Diagnosis(unittest.TestCase):
    def text(self, results, proxies=None):
        return "\n".join(cc.diagnose(results, proxies or {}))

    def test_everything_reachable(self):
        self.assertIn("Every service is reachable", self.text([result("A", True, True, True), result("B", True, True, True)]))

    def test_proxy_is_blamed_when_only_the_proxy_path_fails(self):
        out = self.text([result("A", True, False, True), result("B", True, False, True)], {"https": "http://127.0.0.1:9"})
        self.assertIn("PROXY PROBLEM", out)
        self.assertIn("ARES_NO_PROXY", out)
        self.assertIn("127.0.0.1:9", out)

    def test_no_internet(self):
        self.assertIn("NO INTERNET", self.text([result("A", False, False, False), result("B", False, False, False)]))

    def test_one_site_down_while_others_work(self):
        out = self.text([result("Alerts", True, False, False), result("Weather", True, True, True)])
        self.assertIn("Other services work", out)
        self.assertNotIn("PROXY PROBLEM", out)
        self.assertNotIn("NO INTERNET", out)


class _Ok(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


class DeadProxy(unittest.TestCase):
    """A system proxy that is not running must break the normal path but not the bypass."""

    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), _Ok)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        dead = {"HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"}
        self.env = mock.patch.dict(os.environ, {**dead, "NO_PROXY": "", "no_proxy": ""}, clear=False)
        self.env.start()
        urllib.request._opener = None   # urllib caches its opener, including proxy settings

    def tearDown(self):
        self.env.stop()
        urllib.request._opener = None
        self.server.shutdown()

    def test_normal_path_fails_with_refused(self):
        ok, _, kind = cc.fetch(self.url)
        self.assertFalse(ok)
        self.assertEqual(kind, "refused")

    def test_bypass_reaches_the_server(self):
        ok, _, _ = cc.fetch(self.url, bypass_proxy=True)
        self.assertTrue(ok)

    def test_ares_no_proxy_switch_fixes_ares_requests(self):
        with self.assertRaises(URLError):
            net.open_url(urllib.request.Request(self.url), 5)
        # a fresh Request is needed: urllib rewrites a Request in place when it goes through a proxy
        with mock.patch.dict(os.environ, {"ARES_NO_PROXY": "1"}):
            with net.open_url(urllib.request.Request(self.url), 5) as response:
                self.assertEqual(response.status, 200)


class NoProxySwitch(unittest.TestCase):
    def test_values(self):
        for value, expected in [("1", True), ("true", True), ("YES", True), ("0", False), ("", False)]:
            with mock.patch.dict(os.environ, {"ARES_NO_PROXY": value}):
                self.assertEqual(net.no_proxy(), expected, value)


class FailuresDoNotStick(unittest.TestCase):
    def setUp(self):
        weather._cache.clear()

    def test_failure_is_retried_after_a_minute_not_after_ten(self):
        calls = []
        def loader():
            calls.append(1)
            return {"status": "error"}
        with mock.patch("time.time", return_value=1000.0):
            weather._cached("k", 600, loader); weather._cached("k", 600, loader)
        self.assertEqual(len(calls), 1)
        with mock.patch("time.time", return_value=1000.0 + weather.FAILURE_TTL_SECONDS + 1):
            weather._cached("k", 600, loader)
        self.assertEqual(len(calls), 2)

    def test_success_is_kept_for_the_full_time(self):
        calls = []
        def loader():
            calls.append(1)
            return {"status": "ok"}
        with mock.patch("time.time", return_value=1000.0):
            weather._cached("k2", 600, loader)
        with mock.patch("time.time", return_value=1000.0 + 300):
            weather._cached("k2", 600, loader)
        self.assertEqual(len(calls), 1)


class UnavailableMessage(unittest.TestCase):
    def test_reason_is_shown(self):
        _, summary = generate_forecast_alerts(facilities_df(), {"status": "error", "parishes": {},
                                                                "errors": ["<urlopen error [WinError 10061] refused>"]})
        self.assertEqual(summary["status"], "unavailable")
        self.assertIn("WinError 10061", summary["message"])


if __name__ == "__main__":
    unittest.main()
