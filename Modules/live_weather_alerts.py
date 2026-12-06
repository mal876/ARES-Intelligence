"""
ARES Intelligence - live weather-driven alerts.

Connects the two live weather feeds to the facility register:

1. Open-Meteo parish forecast  -> "Forecast ..." advisories for every facility
   in a parish whose next-24-hour forecast crosses a screening threshold.
2. Jamaica Met Service CAP feed -> "Official alert: ..." notices for every
   facility in the parishes named by the official alert.

Both functions return DataFrames with exactly the same columns as
Modules.alert_engine.generate_alerts, so they can be concatenated with it and
synced through Modules.alert_management.

Safety rules
------------
* A forecast is not an observation and not an official warning, so forecast
  based alerts are capped at "Warning" - never "Critical".
* Thresholds below are screening assumptions, not validated engineering or
  meteorological standards. Edit them here.
* If a feed cannot be read, NO alerts are produced and the returned summary
  says "unavailable". Callers must not treat that as "no hazard", and must not
  auto-resolve existing alerts of that family.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import re

import pandas as pd

JM_TZ = timezone(timedelta(hours=-5))

ALERT_COLUMNS = [
    "facility_id", "ares_asset_id", "facility_name", "sector", "parish",
    "alert_type", "priority", "status", "main_driver", "assessment_date",
    "message", "explanation",
]

# Alert type names. alert_management uses these to know which alerts belong
# to the live feeds when it closes alerts whose condition has cleared.
FORECAST_RAIN_TYPE = "Forecast heavy rainfall advisory"
FORECAST_WIND_TYPE = "Forecast strong wind advisory"
OFFICIAL_ALERT_PREFIX = "Official alert: "
LIVE_ALERT_TYPES = {FORECAST_RAIN_TYPE, FORECAST_WIND_TYPE}

# (minimum value, priority) - checked from the highest band down.
RAIN_24H_BANDS_MM = [(50.0, "Warning"), (25.0, "Advisory")]
GUST_BANDS_KMH = [(90.0, "Warning"), (60.0, "Advisory")]

CAP_SEVERITY_TO_PRIORITY = {
    "extreme": "Critical",
    "severe": "Warning",
    "moderate": "Advisory",
    "minor": "Information",
}


# ---------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------
def _norm(text) -> str:
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def _band(value, bands):
    if value is None:
        return None
    for minimum, priority in bands:
        if value >= minimum:
            return priority
    return None


def _next_24h_indices(hourly: dict, current: dict):
    """Index range of the next 24 hourly values, starting at the current hour."""
    times = list(hourly.get("time", []))
    start = 0
    current_time = current.get("time")
    if current_time and times:
        target = str(current_time)[:16]
        try:
            start = next(i for i, v in enumerate(times) if str(v)[:16] >= target)
        except StopIteration:
            start = 0
    return start, min(start + 24, len(times))


def _num(values):
    out = []
    for v in values:
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            continue
    return out


def parish_forecast_summary(record: dict) -> dict:
    """Next-24h rain total (mm) and strongest gust (km/h) for one parish record."""
    hourly = record.get("hourly", {}) or {}
    current = record.get("current", {}) or {}
    start, end = _next_24h_indices(hourly, current)
    rain = _num(hourly.get("precipitation", [])[start:end])
    gust = _num(hourly.get("wind_gusts_10m", [])[start:end])
    wind = _num(hourly.get("wind_speed_10m", [])[start:end])
    return {
        "rain_24h_mm": round(sum(rain), 1) if rain else None,
        "max_gust_kmh": round(max(gust), 0) if gust else None,
        "max_wind_kmh": round(max(wind), 0) if wind else None,
        "hours_covered": max(len(rain), len(gust)),
    }


def _row(fac, alert_type, priority, status, driver, date_text, message, explanation):
    return {
        "facility_id": fac.get("facility_id"),
        "ares_asset_id": fac.get("ares_asset_id"),
        "facility_name": fac.get("facility_name"),
        "sector": fac.get("sector"),
        "parish": fac.get("parish"),
        "alert_type": alert_type,
        "priority": priority,
        "status": status,
        "main_driver": driver,
        "assessment_date": date_text,
        "message": message,
        "explanation": explanation,
    }


def _facilities_by_parish(facilities: pd.DataFrame) -> dict:
    groups: dict = {}
    if facilities is None or facilities.empty or "parish" not in facilities:
        return groups
    for _, fac in facilities.iterrows():
        groups.setdefault(_norm(fac.get("parish")), []).append(fac.to_dict())
    return groups


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=ALERT_COLUMNS)


# ---------------------------------------------------------------------
# 1. forecast-driven advisories
# ---------------------------------------------------------------------
def generate_forecast_alerts(facilities: pd.DataFrame, weather: dict, now=None):
    """Return (alerts_df, summary) from the Open-Meteo parish forecast."""
    now = now or datetime.now(JM_TZ)
    today = now.date().isoformat()
    summary = {
        "status": "unavailable",
        "parishes_checked": 0,
        "parishes_with_alerts": [],
        "wettest": None,
        "windiest": None,
        "fetched_at": (weather or {}).get("fetched_at_jamaica"),
        "message": "Live forecast could not be read, so forecast advisories were not refreshed.",
    }
    if not weather or weather.get("status") not in {"ok", "partial"} or not weather.get("parishes"):
        reason = ((weather or {}).get("errors") or [""])[0]
        if reason:
            summary["message"] = f"Live forecast could not be read ({reason}), so forecast advisories were not refreshed."
        return _empty(), summary

    by_parish = _facilities_by_parish(facilities)
    rows = []
    wettest = (0.0, None)
    windiest = (0.0, None)
    flagged = set()

    for parish, record in weather["parishes"].items():
        s = parish_forecast_summary(record)
        summary["parishes_checked"] += 1
        if s["rain_24h_mm"] is not None and s["rain_24h_mm"] >= wettest[0]:
            wettest = (s["rain_24h_mm"], parish)
        if s["max_gust_kmh"] is not None and s["max_gust_kmh"] >= windiest[0]:
            windiest = (s["max_gust_kmh"], parish)

        rain_priority = _band(s["rain_24h_mm"], RAIN_24H_BANDS_MM)
        gust_priority = _band(s["max_gust_kmh"], GUST_BANDS_KMH)

        for fac in by_parish.get(_norm(parish), []):
            name = fac.get("facility_name") or "Unknown facility"
            if rain_priority:
                flagged.add(parish)
                rows.append(_row(
                    fac, FORECAST_RAIN_TYPE, rain_priority, "Requires analyst review",
                    "Forecast rainfall",
                    today,
                    f"Model forecast shows about {s['rain_24h_mm']:.0f} mm of rain in the next 24 hours "
                    f"at the {parish} reference point, where {name} is located.",
                    "Open-Meteo model forecast at a representative parish town - not a station measurement, "
                    "not an official warning, and not confirmation of flooding or damage. "
                    "Check the Jamaica Met Service before acting.",
                ))
            if gust_priority:
                flagged.add(parish)
                rows.append(_row(
                    fac, FORECAST_WIND_TYPE, gust_priority, "Requires analyst review",
                    "Forecast wind gusts",
                    today,
                    f"Model forecast shows gusts up to about {s['max_gust_kmh']:.0f} km/h in the next 24 hours "
                    f"at the {parish} reference point, where {name} is located.",
                    "Open-Meteo model forecast at a representative parish town - not a station measurement, "
                    "not an official warning, and not confirmation of damage.",
                ))

    summary.update({
        "status": "ok",
        "parishes_with_alerts": sorted(flagged),
        "wettest": {"parish": wettest[1], "rain_24h_mm": wettest[0]} if wettest[1] else None,
        "windiest": {"parish": windiest[1], "max_gust_kmh": windiest[0]} if windiest[1] else None,
        "message": (
            f"Forecast checked for {summary['parishes_checked']} parishes; "
            f"{len(flagged)} crossed an advisory threshold."
        ),
    })
    return (pd.DataFrame(rows, columns=ALERT_COLUMNS) if rows else _empty()), summary


# ---------------------------------------------------------------------
# 2. official Jamaica Met Service CAP alerts
# ---------------------------------------------------------------------
# Area wording that means the whole island (compared against the whole area text, never a substring).
WHOLE_ISLAND = {"jamaica", "islandwide", "allparishes", "entireisland", "wholeisland", "allofjamaica", "nationwide"}

# Offshore and marine areas and events. These must never be matched to a land parish: "Portland Bight" is
# a stretch of sea off the south coast, not the parish of Portland, and the Met Service rates its sea
# warnings Extreme, which would otherwise raise Critical alerts for every facility on the island.
MARINE_AREA = re.compile(r"\b(offshore|waters|bight|banks?|cays?|sea|seas|small craft|coastal waters)\b", re.I)
MARINE_EVENT = re.compile(r"\b(at sea|small craft|marine|waves?)\b", re.I)


def _parishes_in_text(areas, all_parish_keys: dict):
    """Land parishes named in a CAP alert's area descriptions; offshore areas are ignored."""
    land = [a for a in (areas or []) if not MARINE_AREA.search(str(a))]
    blob = _norm(" ".join(land))
    return {key for key in all_parish_keys if key and key in blob}


def _alert_targets(cap, all_parish_keys: dict):
    """
    Which facilities an official alert applies to.
    Returns (scope, parish keys, reason): scope is 'national', 'parishes' or 'unmatched'.
    Unmatched alerts (offshore warnings, or no land parish named) create no facility alerts and are reported.
    """
    areas = cap.get("areas") or []
    if MARINE_EVENT.search(str(cap.get("event") or "")):
        return "unmatched", set(), "marine or offshore warning"
    if not areas:
        return "national", set(all_parish_keys), ""
    if {_norm(a) for a in areas} & WHOLE_ISLAND:
        return "national", set(all_parish_keys), ""
    named = _parishes_in_text(areas, all_parish_keys)
    if named:
        return "parishes", named, ""
    if any(MARINE_AREA.search(str(a)) for a in areas):
        return "unmatched", set(), "offshore area"
    return "unmatched", set(), "names no land parish"


def generate_official_alerts(facilities: pd.DataFrame, cap_status: dict, now=None):
    """Return (alerts_df, summary) from the Jamaica Met Service CAP feed."""
    now = now or datetime.now(JM_TZ)
    today = now.date().isoformat()
    summary = {
        "status": "unavailable",
        "official_alert_count": 0,
        "unmatched": [],
        "message": (cap_status or {}).get("message", "Official alert feed unavailable."),
        "fetched_at": (cap_status or {}).get("fetched_at_utc"),
    }
    if not cap_status or cap_status.get("status") != "ok":
        return _empty(), summary

    summary["status"] = "ok"
    alerts = cap_status.get("alerts") or []
    summary["official_alert_count"] = len(alerts)
    if not alerts:
        return _empty(), summary

    by_parish = _facilities_by_parish(facilities)
    rows = []

    for cap in alerts:
        event = cap.get("event") or "Weather alert"
        severity = str(cap.get("severity") or "Unknown")
        priority = CAP_SEVERITY_TO_PRIORITY.get(severity.lower(), "Information")
        scope, targets, reason = _alert_targets(cap, by_parish)
        if scope == "unmatched":
            summary["unmatched"].append({"event": event, "severity": severity, "areas": cap.get("areas") or [], "reason": reason})
            continue
        headline = cap.get("headline") or event
        where = ", ".join(cap.get("areas") or []) or "area not stated in the feed"
        explanation = (
            f"Issued by the Jamaica Meteorological Service (severity {severity}, "
            f"urgency {cap.get('urgency', 'Unknown')}, certainty {cap.get('certainty', 'Unknown')}). "
            f"Expires: {cap.get('expires') or 'not stated'}. "
            f"{(cap.get('instruction') or '').strip()} "
            "Shown as issued by the authority; the facility match is by parish only."
        ).strip()
        for key in targets:
            for fac in by_parish.get(key, []):
                rows.append(_row(
                    fac, f"{OFFICIAL_ALERT_PREFIX}{event}", priority, "Official alert in effect",
                    event, today,
                    f"{headline} - affects {where}.",
                    explanation,
                ))

    if summary["unmatched"]:
        summary["message"] = (f"{len(summary['unmatched'])} official alert(s) name no land parish (for example offshore marine "
                              "warnings), so no facility alert was created for them.")
    return (pd.DataFrame(rows, columns=ALERT_COLUMNS) if rows else _empty()), summary


def generate_live_alerts(facilities, weather, cap_status, now=None):
    """Both live families together: (alerts_df, forecast_summary, official_summary)."""
    f_df, f_sum = generate_forecast_alerts(facilities, weather, now)
    o_df, o_sum = generate_official_alerts(facilities, cap_status, now)
    frames = [d for d in (o_df, f_df) if not d.empty]
    combined = pd.concat(frames, ignore_index=True) if frames else _empty()
    return combined, f_sum, o_sum
