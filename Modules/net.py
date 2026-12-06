"""
ARES Intelligence - network helpers.

Windows (and urllib / requests) quietly use the system proxy settings. If those
point at a proxy that is no longer running (for example a stopped VPN or
debugging tool), every request fails with "WinError 10061: the target machine
actively refused it" even though the internet is fine.

Set ARES_NO_PROXY=1 to make ARES ignore proxy settings for its own weather,
alert, NASA and elevation requests. Run `python check_connection.py` to find
out whether this is your problem.
"""

from __future__ import annotations

import os
from urllib.request import ProxyHandler, build_opener, urlopen


def no_proxy() -> bool:
    return os.getenv("ARES_NO_PROXY", "").strip().lower() in {"1", "true", "yes", "on"}


def open_url(request, timeout):
    """urllib open that can bypass proxy settings. Use as a context manager."""
    if no_proxy():
        return build_opener(ProxyHandler({})).open(request, timeout=timeout)
    return urlopen(request, timeout=timeout)


def requests_get(url, **kwargs):
    """requests.get that can bypass proxy settings."""
    import requests

    if no_proxy():
        with requests.Session() as session:
            session.trust_env = False
            return session.get(url, **kwargs)
    return requests.get(url, **kwargs)
