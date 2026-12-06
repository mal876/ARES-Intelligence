
"""
ARES Intelligence - Connection Check v2
=======================================

Run:
    python check_connection.py

Features:
    - DNS resolution diagnostics and timing
    - TCP connectivity tests
    - HTTPS connection tests
    - System proxy vs direct connection comparison
    - HTTP status interpretation
    - Service-specific diagnostic recommendations
    - Graceful handling of unavailable services

Standard library only.
No POST requests. No credentials transmitted.
"""

from __future__ import annotations

import socket
import ssl
import sys
import time

from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import (
    ProxyHandler,
    Request,
    build_opener,
    getproxies,
    urlopen,
)

VERSION = "2.0"
TIMEOUT = 12

TARGETS = [
    (
        "Live forecast (Open-Meteo)",
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=18&longitude=-77&current=temperature_2m",
        "forecast",
    ),
    (
        "Official alerts (Jamaica Met Service)",
        "https://alert.metservice.gov.jm/capfeed.php",
        "alerts",
    ),
    (
        "NASA POWER archive",
        "https://power.larc.nasa.gov/",
        "archive",
    ),
    (
        "Gemini AI (optional)",
        "https://generativelanguage.googleapis.com/",
        "ai",
    ),
]


def elapsed(start):
    return time.perf_counter() - start


def classify(exc):
    """Classify network errors."""

    reason = getattr(exc, "reason", exc)
    message = str(reason).lower()
    errno = getattr(reason, "errno", None)

    if isinstance(reason, ConnectionRefusedError) or errno in (10061, 111):
        return "refused"

    if isinstance(reason, socket.gaierror):
        return "dns"

    if isinstance(reason, (TimeoutError, socket.timeout)) or errno in (10060, 110):
        return "timeout"

    if isinstance(reason, ssl.SSLError):
        return "tls"

    if isinstance(reason, OSError):
        if "refused" in message:
            return "refused"
        if "timed out" in message:
            return "timeout"

    if "certificate" in message or "ssl" in message:
        return "tls"

    if "proxy" in message:
        return "proxy"

    if "name or service not known" in message:
        return "dns"

    return "other"


def resolve_host(host, port):
    """Resolve hostname and measure DNS time."""

    start = time.perf_counter()

    try:
        addresses = socket.getaddrinfo(
            host,
            port,
            type=socket.SOCK_STREAM,
        )

        unique = sorted({
            item[4][0] for item in addresses
        })

        return {
            "ok": True,
            "addresses": unique,
            "time": elapsed(start),
            "error": None,
        }

    except OSError as exc:
        return {
            "ok": False,
            "addresses": [],
            "time": elapsed(start),
            "error": str(exc),
        }


def test_tcp(host, port):
    """Test direct TCP connectivity."""

    start = time.perf_counter()

    try:
        with socket.create_connection(
            (host, port),
            timeout=TIMEOUT,
        ):
            return {
                "ok": True,
                "time": elapsed(start),
                "error": None,
                "kind": "ok",
            }

    except OSError as exc:
        return {
            "ok": False,
            "time": elapsed(start),
            "error": str(exc),
            "kind": classify(exc),
        }


def fetch(url, bypass_proxy=False):
    """Perform an ordinary HTTPS GET."""

    request = Request(
        url,
        headers={
            "User-Agent": "ARES-Intelligence/2.0",
            "Accept": "*/*",
        },
    )

    start = time.perf_counter()

    try:
        if bypass_proxy:
            opener = build_opener(ProxyHandler({}))
            response = opener.open(
                request,
                timeout=TIMEOUT,
            )
        else:
            response = urlopen(
                request,
                timeout=TIMEOUT,
            )

        with response:
            status = response.status

        return {
            "ok": True,
            "status": status,
            "time": elapsed(start),
            "error": None,
            "kind": "ok",
        }

    except HTTPError as exc:
        # HTTP response proves the server was reached.
        return {
            "ok": True,
            "status": exc.code,
            "time": elapsed(start),
            "error": str(exc.reason),
            "kind": "http",
        }

    except (URLError, OSError) as exc:
        return {
            "ok": False,
            "status": None,
            "time": elapsed(start),
            "error": str(getattr(exc, "reason", exc)),
            "kind": classify(exc),
        }


def interpret_http(status, service):
    """Interpret HTTP responses in service context."""

    if status == 200:
        return "HTTP OK"

    if status == 204:
        return "Server reachable; empty response"

    if status in (301, 302, 307, 308):
        return "Redirect response"

    if status == 400:
        return "Bad request / endpoint configuration"

    if status == 401:
        return "Authentication required or API key invalid"

    if status == 403:
        return "Access forbidden / request blocked"

    if status == 404:
        if service == "ai":
            return "Host reachable; root endpoint has no resource"
        return "Endpoint not found"

    if status == 408:
        return "Server request timeout"

    if status == 429:
        return "Rate limit exceeded"

    if status >= 500:
        return "Remote server error"

    if status >= 400:
        return "HTTP client error"

    return "Server responded"


def probe(name, url, service):
    """Run all connection diagnostics for one service."""

    parsed = urlparse(url)
    host = parsed.hostname
    port = parsed.port or (
        443 if parsed.scheme == "https" else 80
    )

    dns = resolve_host(host, port)

    tcp = None
    if dns["ok"]:
        tcp = test_tcp(host, port)

    system = fetch(url, bypass_proxy=False)
    direct = fetch(url, bypass_proxy=True)

    return {
        "name": name,
        "url": url,
        "host": host,
        "service": service,
        "dns": dns,
        "tcp": tcp,
        "system": system,
        "direct": direct,
    }


def print_result(result):
    """Display readable diagnostics."""

    print()
    print("=" * 78)
    print(result["name"])
    print("=" * 78)

    dns = result["dns"]

    print(
        f"DNS resolution      : "
        f"{'PASS' if dns['ok'] else 'FAIL'} "
        f"({dns['time']:.2f}s)"
    )

    if dns["ok"]:
        print("Resolved addresses  :", ", ".join(dns["addresses"]))
    else:
        print("DNS error           :", dns["error"])

    tcp = result["tcp"]

    if tcp:
        print(
            f"Direct TCP          : "
            f"{'PASS' if tcp['ok'] else 'FAIL'} "
            f"({tcp['time']:.2f}s)"
        )

        if not tcp["ok"]:
            print("TCP error           :", tcp["error"])

    for label, test in (
        ("ARES connection", result["system"]),
        ("Direct connection", result["direct"]),
    ):

        if test["ok"]:
            status = test["status"]
            interpretation = interpret_http(
                status,
                result["service"],
            )

            print(
                f"{label:20}: HTTP {status} "
                f"({test['time']:.2f}s) - {interpretation}"
            )

        else:
            print(
                f"{label:20}: FAILED "
                f"({test['time']:.2f}s)"
            )
            print(" " * 22 + test["error"])


def diagnose(results, proxies):
    """Generate actionable conclusions."""

    print()
    print("=" * 78)
    print("ARES DIAGNOSTIC REPORT")
    print("=" * 78)

    working = []
    failed = []
    warnings = []

    for result in results:

        system = result["system"]
        direct = result["direct"]
        service = result["service"]

        if not result["dns"]["ok"]:
            failed.append(
                f"{result['name']}: DNS resolution failed."
            )
            continue

        if not system["ok"] and direct["ok"]:
            warnings.append(
                f"{result['name']}: System proxy connection failed, "
                "but direct connection works."
            )
            continue

        if system["ok"] and direct["ok"]:

            status = system["status"]

            if status == 200:
                working.append(result["name"])

            elif service == "ai" and status == 404:
                working.append(result["name"])
                warnings.append(
                    "Gemini: Network works, but the root URL "
                    "does not validate the API configuration."
                )

            else:
                working.append(result["name"])
                warnings.append(
                    f"{result['name']}: Server reachable, "
                    f"but HTTP {status} needs investigation."
                )

            continue

        if system["ok"] and not direct["ok"]:
            working.append(result["name"])
            warnings.append(
                f"{result['name']}: System connection works, "
                "but direct connection fails. Check network policy."
            )
            continue

        failed.append(
            f"{result['name']}: Both connection methods failed. "
            f"System error: {system['error']}"
        )

    print()
    print(f"Services reachable : {len(working)}/{len(results)}")
    print(f"Services failed    : {len(failed)}")
    print(f"Warnings           : {len(warnings)}")

    if proxies:
        print("\nProxy settings:")
        for key, value in proxies.items():
            print(f"  {key}: {value}")
    else:
        print("\nProxy settings: None detected")

    if working:
        print("\nWORKING SERVICES:")
        for item in working:
            print("  [PASS]", item)

    if warnings:
        print("\nWARNINGS:")
        for item in warnings:
            print("  [WARN]", item)

    if failed:
        print("\nFAILED SERVICES:")
        for item in failed:
            print("  [FAIL]", item)

    print("\nRECOMMENDATIONS:")

    if not working:
        print(
            "  Check your internet connection, DNS configuration, "
            "firewall and security software."
        )

    if any("proxy" in item.lower() for item in warnings):
        print(
            "  Investigate system proxy settings and test ARES "
            "with proxy bypass enabled."
        )

    for result in results:

        if result["service"] == "alerts":
            if not result["system"]["ok"] and not result["direct"]["ok"]:
                print(
                    "  Jamaica Met Service: Keep official alerts "
                    "marked unavailable. Do not interpret a failed "
                    "feed as zero active alerts."
                )

        if result["service"] == "ai":
            status = result["system"]["status"]

            if status == 404:
                print(
                    "  Gemini: Verify the API base URL, model name, "
                    "API version and request endpoint using an "
                    "authenticated API request."
                )

    if len(working) == len(results) and not warnings:
        print("  All tested endpoints returned HTTP 200.")

    print()
    print("=" * 78)

    if failed:
        print("OVERALL STATUS: PARTIAL CONNECTIVITY")
    elif warnings:
        print("OVERALL STATUS: CONNECTED WITH WARNINGS")
    else:
        print("OVERALL STATUS: ALL CHECKS PASSED")

    print("=" * 78)


def main():

    print()
    print("ARES INTELLIGENCE - CONNECTION CHECK")
    print(f"Version: {VERSION}")
    print(f"Python: {sys.version.split()[0]}")
    print(f"Platform: {sys.platform}")

    proxies = getproxies()

    print(
        "Proxy settings:",
        proxies if proxies else "None detected",
    )

    print("Timeout:", TIMEOUT, "seconds")
    print("Testing", len(TARGETS), "services...")

    results = []

    for name, url, service in TARGETS:

        result = probe(name, url, service)
        results.append(result)

        print_result(result)

    diagnose(results, proxies)

    print("\nARES connection check completed.\n")


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        print("\nConnection check cancelled.")

    except Exception as exc:
        print("\nUnexpected diagnostic error:", exc)
        sys.exit(1)
