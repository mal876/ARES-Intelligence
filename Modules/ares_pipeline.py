"""
ARES Intelligence - shared alert pipeline.

Used by both the Streamlit dashboard (app.py) and the headless monitor
(ares_monitor.py) so the two can never disagree about what an alert is.
Nothing in this file imports Streamlit.
"""

from __future__ import annotations

import pandas as pd

from Modules.alert_management import (
    DATA_QUALITY_ALERT_TYPES,
    ENGINE_ALERT_TYPES,
    resolve_cleared_alerts,
    sync_generated_alerts,
)
from Modules.live_weather_alerts import LIVE_ALERT_TYPES, OFFICIAL_ALERT_PREFIX

SEVERITY_ORDER = {"Critical": 4, "Warning": 3, "Advisory": 2, "Information": 1}


def canonical_env(environmental, facilities):
    """
    One observation per facility and date.

    The archive holds each facility under two ID schemes (JAM-001 and
    ARES-JAM-001). Left alone, every exposure figure is counted twice and the
    register is joined to the older set of dates. This maps both onto the
    register's facility_id and keeps the most recently retrieved row.
    """
    env_df = environmental.copy() if isinstance(environmental, pd.DataFrame) else pd.DataFrame()
    if env_df.empty or "facility_id" not in env_df:
        return env_df
    mapping = {}
    if {"ares_asset_id", "facility_id"}.issubset(facilities.columns):
        mapping = dict(zip(facilities["ares_asset_id"].astype(str), facilities["facility_id"].astype(str)))
    env_df["facility_id"] = env_df["facility_id"].astype(str).map(lambda v: mapping.get(v, v))
    order = [c for c in ("facility_id", "date", "retrieved_at_utc") if c in env_df.columns]
    env_df = env_df.sort_values(order)
    return env_df.drop_duplicates(["facility_id", "date"], keep="last").reset_index(drop=True)


def split_engine_alerts(engine_alerts_all):
    """(actionable engine alerts, data-quality notices)."""
    if engine_alerts_all is None or engine_alerts_all.empty:
        empty = engine_alerts_all if engine_alerts_all is not None else pd.DataFrame()
        return empty, empty
    is_dq = engine_alerts_all["alert_type"].isin(DATA_QUALITY_ALERT_TYPES)
    return (engine_alerts_all[~is_dq].reset_index(drop=True),
            engine_alerts_all[is_dq].reset_index(drop=True))


def combine_alerts(engine_alerts, live_alerts):
    """Engine and live alerts as one list, most severe first."""
    frames = [d for d in (engine_alerts, live_alerts) if d is not None and not d.empty]
    if not frames:
        return engine_alerts.iloc[0:0].copy() if engine_alerts is not None else pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    if "priority" in combined:
        combined = (combined.assign(_sev=combined["priority"].map(SEVERITY_ORDER).fillna(0))
                    .sort_values("_sev", ascending=False, kind="stable")
                    .drop(columns="_sev").reset_index(drop=True))
    return combined


def sync_alerts_to_store(engine_alerts, forecast_alerts, official_alerts,
                         engine_ok, forecast_ok, official_ok):
    """
    Save generated alerts to the managed alert register and close 'New' alerts
    whose condition has cleared. A feed that failed to refresh is never treated
    as 'all clear': its alerts are left untouched.
    """
    result = {"saved": 0, "closed": 0, "error": None}
    try:
        frames = [d for d in (engine_alerts, forecast_alerts, official_alerts)
                  if d is not None and not d.empty]
        if frames:
            result["saved"] = sync_generated_alerts(pd.concat(frames, ignore_index=True)) or 0
        # Data-quality notices are summarised, not created per facility.
        result["closed"] += resolve_cleared_alerts(
            None, scope_types=DATA_QUALITY_ALERT_TYPES,
            reason="Reclassified: data-quality notices are summarised on the Alerts page.")
        if engine_ok:
            result["closed"] += resolve_cleared_alerts(
                engine_alerts, scope_types=ENGINE_ALERT_TYPES - DATA_QUALITY_ALERT_TYPES)
        if forecast_ok:
            result["closed"] += resolve_cleared_alerts(forecast_alerts, scope_types=LIVE_ALERT_TYPES)
        if official_ok:
            result["closed"] += resolve_cleared_alerts(official_alerts, scope_prefixes=(OFFICIAL_ALERT_PREFIX,))
    except Exception as exc:
        result["error"] = str(exc)
    return result
