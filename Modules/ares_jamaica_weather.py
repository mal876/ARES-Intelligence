"""Jamaica-wide parish weather for ARES Intelligence.

Weather points are representative parish-town locations, not parish-wide
averages or station observations. Open-Meteo forecast values are model-based.
Historical ERA5 values are reanalysis estimates and require attribution.
"""
from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request

from Modules.net import open_url

# Parish administrative/reference-town points. These are intentionally separate
# from the ARES infrastructure inventory so weather coverage is national.
PARISHES = [
    {"parish": "Kingston", "reference": "Kingston", "latitude": 17.9714, "longitude": -76.7936},
    {"parish": "St. Andrew", "reference": "Half Way Tree", "latitude": 18.0111, "longitude": -76.7997},
    {"parish": "St. Thomas", "reference": "Morant Bay", "latitude": 17.8815, "longitude": -76.4093},
    {"parish": "Portland", "reference": "Port Antonio", "latitude": 18.1760, "longitude": -76.4509},
    {"parish": "St. Mary", "reference": "Port Maria", "latitude": 18.3683, "longitude": -76.8894},
    {"parish": "St. Ann", "reference": "St. Ann's Bay", "latitude": 18.4350, "longitude": -77.2010},
    {"parish": "Trelawny", "reference": "Falmouth", "latitude": 18.4936, "longitude": -77.6550},
    {"parish": "St. James", "reference": "Montego Bay", "latitude": 18.4762, "longitude": -77.9217},
    {"parish": "Hanover", "reference": "Lucea", "latitude": 18.4510, "longitude": -78.1730},
    {"parish": "Westmoreland", "reference": "Savanna-la-Mar", "latitude": 18.2180, "longitude": -78.1330},
    {"parish": "St. Elizabeth", "reference": "Black River", "latitude": 18.0260, "longitude": -77.8480},
    {"parish": "Manchester", "reference": "Mandeville", "latitude": 18.0410, "longitude": -77.5070},
    {"parish": "Clarendon", "reference": "May Pen", "latitude": 17.9690, "longitude": -77.2450},
    {"parish": "St. Catherine", "reference": "Spanish Town", "latitude": 17.9910, "longitude": -76.9570},
]

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog", 51: "Light drizzle", 53: "Moderate drizzle",
    55: "Dense drizzle", 56: "Light freezing drizzle", 57: "Dense freezing drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain", 66: "Light freezing rain",
    67: "Heavy freezing rain", 71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Slight rain showers", 81: "Moderate rain showers",
    82: "Violent rain showers", 85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail",
}

_cache = {}
FAILURE_TTL_SECONDS = 60   # a failed fetch is retried after a minute, not after the normal cache time


def _get_json(url: str, timeout: int = 22):
    request = Request(url, headers={"User-Agent": "ARES-Intelligence/1.0 weather-dashboard"})
    with open_url(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"Weather provider returned HTTP {response.status}")
        return json.loads(response.read().decode("utf-8"))


def _cached(key, ttl_seconds, loader):
    now = time.time()
    item = _cache.get(key)
    if item and now - item[0] < item[2]:
        return item[1]
    value = loader()
    failed = isinstance(value, dict) and value.get("status") not in (None, "ok", "partial")
    _cache[key] = (now, value, min(ttl_seconds, FAILURE_TTL_SECONDS) if failed else ttl_seconds)
    return value


def weather_description(code):
    try:
        return WMO_CODES.get(int(code), "Weather description unavailable")
    except (TypeError, ValueError):
        return "Weather description unavailable"


def _normalise_multi_response(payload, count):
    # Open-Meteo multi-location requests normally return a list. Keep a
    # defensive path for single-location object responses.
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and count == 1:
        return [payload]
    raise RuntimeError("Unexpected multi-location response from weather provider")


def fetch_jamaica_weather(forecast_days: int = 7, cache_minutes: int = 15):
    """Fetch current, hourly and daily forecast for all 14 parish reference points."""
    forecast_days = max(1, min(int(forecast_days), 16))
    cache_key = ("jamaica_forecast", forecast_days)

    def load():
        lats = ",".join(f"{p['latitude']:.4f}" for p in PARISHES)
        lons = ",".join(f"{p['longitude']:.4f}" for p in PARISHES)
        params = {
            "latitude": lats,
            "longitude": lons,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,rain,showers,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m,surface_pressure",
            "hourly": "temperature_2m,precipitation_probability,precipitation,rain,weather_code,wind_speed_10m,wind_gusts_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max",
            "forecast_days": str(forecast_days),
            "timezone": "America/Jamaica",
            "wind_speed_unit": "kmh",
        }
        url = "https://api.open-meteo.com/v1/forecast?" + urlencode(params)
        try:
            raw = _normalise_multi_response(_get_json(url), len(PARISHES))
            if len(raw) != len(PARISHES):
                raise RuntimeError(f"Provider returned {len(raw)} locations; expected 14")
            parish_data = {}
            errors = []
            for reference, item in zip(PARISHES, raw):
                name = reference["parish"]
                if item.get("error"):
                    errors.append(f"{name}: {item.get('reason', 'provider error')}")
                    continue
                current = item.get("current") or {}
                daily = item.get("daily") or {}
                hourly = item.get("hourly") or {}
                parish_data[name] = {
                    **reference,
                    "current": current,
                    "current_description": weather_description(current.get("weather_code")),
                    "daily": daily,
                    "hourly": hourly,
                    "timezone": item.get("timezone", "America/Jamaica"),
                }
            status = "ok" if len(parish_data) == 14 else ("partial" if parish_data else "error")
            return {
                "status": status,
                "provider": "Open-Meteo Forecast API",
                "fetched_at_jamaica": datetime.now(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d %H:%M:%S"),
                "forecast_days": forecast_days,
                "parish_count": len(parish_data),
                "parishes": parish_data,
                "errors": errors,
                "attribution": "Weather forecast data © Open-Meteo (CC BY 4.0).",
                "limitations": "Model-based forecast at representative parish-town locations; not live station or parish-wide average data.",
            }
        except Exception as exc:
            return {
                "status": "error", "provider": "Open-Meteo Forecast API",
                "fetched_at_jamaica": datetime.now(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d %H:%M:%S"),
                "forecast_days": forecast_days, "parish_count": 0, "parishes": {},
                "errors": [str(exc)],
                "attribution": "Weather forecast data © Open-Meteo (CC BY 4.0).",
                "limitations": "Model-based forecast at representative parish-town locations; not live station or parish-wide average data.",
            }

    return _cached(cache_key, max(1, int(cache_minutes)) * 60, load)


def fetch_parish_historical_weather(parish: str, start_date: str, end_date: str, cache_hours: int = 24):
    """Fetch ERA5 daily historical weather for a parish reference location."""
    point = next((p for p in PARISHES if p["parish"] == parish), None)
    if point is None:
        raise ValueError("Select one of the 14 Jamaica parishes")
    start = date.fromisoformat(str(start_date))
    end = date.fromisoformat(str(end_date))
    if end < start:
        raise ValueError("End date must be on or after start date")
    if end > date.today() - timedelta(days=5):
        raise ValueError("Historical reanalysis usually has a several-day delay; choose an end date at least five days before today")
    key = ("parish_archive", parish, start.isoformat(), end.isoformat())

    def load():
        params = {
            "latitude": str(point["latitude"]),
            "longitude": str(point["longitude"]),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": "weather_code,temperature_2m_mean,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max,wind_gusts_10m_max",
            "timezone": "America/Jamaica",
            "wind_speed_unit": "kmh",
        }
        url = "https://archive-api.open-meteo.com/v1/archive?" + urlencode(params)
        data = _get_json(url)
        return {
            "parish": parish, "reference": point["reference"],
            "daily": data.get("daily", {}),
            "provider": "Open-Meteo Historical Weather API (ERA5 reanalysis)",
            "attribution": "Historical weather data © Open-Meteo (CC BY 4.0).",
            "limitations": "ERA5 reanalysis estimate at a representative parish-town location, not a local station record.",
        }

    return _cached(key, max(1, int(cache_hours)) * 3600, load)


def _xml_local_name(tag):
    return tag.rsplit("}", 1)[-1].split(":")[-1].lower()


def _xml_child_text(element, name):
    for child in element.iter():
        if _xml_local_name(child.tag) == name.lower() and child.text and child.text.strip():
            return child.text.strip()
    return None


def _parse_cap_alert(alert_element):
    info_nodes = [node for node in alert_element.iter() if _xml_local_name(node.tag) == "info"]
    info = info_nodes[0] if info_nodes else alert_element
    areas = []
    for area in info.iter():
        if _xml_local_name(area.tag) == "area":
            description = _xml_child_text(area, "areaDesc")
            if description:
                areas.append(description)
    expires = _xml_child_text(info, "expires")
    expires_dt = None
    if expires:
        try:
            expires_dt = datetime.fromisoformat(expires.replace("Z", "+00:00"))
            if expires_dt.tzinfo is None:
                expires_dt = expires_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            expires_dt = None
    now = datetime.now(timezone.utc)
    msg_type = _xml_child_text(alert_element, "msgType") or "Alert"
    status = _xml_child_text(alert_element, "status") or "Unknown"
    scope = _xml_child_text(alert_element, "scope") or "Public"
    if (msg_type.lower() == "cancel"
            or status.lower() not in {"actual", "unknown"}
            or scope.lower() != "public"):
        return None
    if expires_dt and expires_dt < now:
        return None
    return {
        "identifier": _xml_child_text(alert_element, "identifier"),
        "sender": _xml_child_text(alert_element, "sender"),
        "sent": _xml_child_text(alert_element, "sent"),
        "message_type": msg_type,
        "status": status,
        "scope": scope,
        "event": _xml_child_text(info, "event") or "Weather alert",
        "headline": _xml_child_text(info, "headline"),
        "severity": _xml_child_text(info, "severity") or "Unknown",
        "urgency": _xml_child_text(info, "urgency") or "Unknown",
        "certainty": _xml_child_text(info, "certainty") or "Unknown",
        "effective": _xml_child_text(info, "effective"),
        "onset": _xml_child_text(info, "onset"),
        "expires": expires,
        "areas": areas,
        "description": _xml_child_text(info, "description"),
        "instruction": _xml_child_text(info, "instruction"),
        "web": _xml_child_text(info, "web"),
    }


def official_alerts_status():
    """Read Jamaica Met Service's WMO-registered CAP feed; never equate failure with no alerts."""
    feed_url = "https://alert.metservice.gov.jm/capfeed.php"

    def load():
        try:
            request = Request(feed_url, headers={
                "User-Agent": "ARES-Intelligence/1.0 weather-alerts",
                "Accept": "application/atom+xml, application/xml, text/xml, */*",
            })
            with open_url(request, timeout=20) as response:
                xml_text = response.read().decode("utf-8", errors="replace")
            root = ET.fromstring(xml_text)
            candidates = []
            if _xml_local_name(root.tag) == "alert":
                candidates = [root]
            else:
                candidates = [node for node in root.iter()
                              if _xml_local_name(node.tag) == "alert"
                              and any(_xml_local_name(child.tag) == "info" for child in node)]

            # Some CAP feeds are syndication feeds containing links to individual CAP messages.
            if not candidates:
                links = []
                for node in root.iter():
                    if _xml_local_name(node.tag) == "link":
                        href = node.attrib.get("href") or node.attrib.get("url") or (node.text.strip() if node.text else None)
                        if href:
                            full_url = urljoin(feed_url, href)
                            host = (urlparse(full_url).hostname or "").lower()
                            if host == "alert.metservice.gov.jm" or host.endswith(".metservice.gov.jm"):
                                links.append(full_url)
                for link in links[:30]:
                    try:
                        linked_request = Request(link, headers={"User-Agent": "ARES-Intelligence/1.0 weather-alerts"})
                        with open_url(linked_request, timeout=12) as response:
                            linked_xml = response.read().decode("utf-8", errors="replace")
                        linked_root = ET.fromstring(linked_xml)
                        if _xml_local_name(linked_root.tag) == "alert":
                            candidates.append(linked_root)
                    except Exception:
                        continue

            alerts = []
            seen = set()
            for element in candidates:
                parsed = _parse_cap_alert(element)
                if not parsed:
                    continue
                identity = parsed.get("identifier") or (parsed.get("headline"), parsed.get("sent"))
                if identity in seen:
                    continue
                seen.add(identity)
                alerts.append(parsed)

            severity_rank = {"extreme": 0, "severe": 1, "moderate": 2, "minor": 3, "unknown": 4}
            alerts.sort(key=lambda item: severity_rank.get(str(item.get("severity", "unknown")).lower(), 4))
            return {
                "status": "ok",
                "alerts": alerts,
                "message": (
                    f"{len(alerts)} current official CAP alert(s) returned by Jamaica Meteorological Service."
                    if alerts else
                    "No current alert items were present in the official CAP feed at the time of retrieval. Check SmartAlert for the latest updates."
                ),
                "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "feed_url": feed_url,
                "sources": [{"name": "Jamaica Meteorological Service SmartAlert", "url": "https://alert.metservice.gov.jm/"}],
                "attribution": "Official CAP alerts from Jamaica Meteorological Service; displayed as issued by the authority.",
            }
        except Exception as exc:
            return {
                "status": "error", "alerts": [],
                "message": f"Could not retrieve the official alert feed ({exc}). This does not mean there are no active warnings.",
                "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "feed_url": feed_url,
                "sources": [{"name": "Jamaica Meteorological Service SmartAlert", "url": "https://alert.metservice.gov.jm/"}],
                "attribution": "Official alert feed retrieval failed; consult SmartAlert directly.",
            }

    return _cached(("official_cap_alerts",), 600, load)


def clear_weather_cache():
    _cache.clear()
