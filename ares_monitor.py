"""
ARES Intelligence - headless monitor.

Refreshes the live weather and official alert feeds, updates the alert
register and sends notifications, WITHOUT opening the dashboard. Schedule it so
alerts are raised even when nobody is looking at ARES (see Docs/monitoring.md).

Run from the project folder:

    python ares_monitor.py                  one check
    python ares_monitor.py --loop 30        check every 30 minutes until stopped
    python ares_monitor.py --update-nasa    refresh the NASA POWER archive first
    python ares_monitor.py --no-notify      update alerts but send nothing
"""

from __future__ import annotations

import argparse
import sys
import time
import warnings
from datetime import datetime, timedelta, timezone

warnings.filterwarnings("ignore")

import pandas as pd

from Modules.ares_jamaica_weather import fetch_jamaica_weather, official_alerts_status
from Modules.ares_pipeline import (
    canonical_env,
    combine_alerts,
    split_engine_alerts,
    sync_alerts_to_store,
)
from Modules.alert_engine import generate_alerts
from Modules.data_loader import load_facilities
from Modules.environmental_indicators import get_latest_facility_indicators
from Modules.environmental_store import load_environmental_data
from Modules.exposure_assessment import assess_facility_exposure
from Modules.explanations import add_assessment_explanations
from Modules.infrastructure_vulnerability import assess_infrastructure_vulnerability
from Modules.live_weather_alerts import (
    LIVE_ALERT_TYPES,
    OFFICIAL_ALERT_PREFIX,
    generate_live_alerts,
)
from Modules.db_backup import backup_database, ensure_daily_backup
from Modules.notifications import channel_status, send_pending
from Modules.system_health import record_heartbeat
from Modules.risk_engine import assess_integrated_risk

JM_TZ = timezone(timedelta(hours=-5))


def log(message):
    print(f"[{datetime.now(JM_TZ):%Y-%m-%d %H:%M:%S} UTC-5] {message}", flush=True)


def run_once(update_nasa=False, notify=True):
    try:
        made = ensure_daily_backup()
        if made:
            log(f"Database backed up: {made.name}")
    except Exception as exc:
        log(f"Database backup failed (continuing): {exc}")

    if update_nasa:
        from Modules.environmental_update import run_environmental_update
        try:
            backup_database("pre-nasa-update")
        except Exception as exc:
            log(f"Pre-update backup failed (continuing): {exc}")
        try:
            summary = run_environmental_update(max_age_hours=6)
            log(f"NASA POWER update: {summary.get('updated_facilities', 0)} facilities, "
                f"{summary.get('records_saved', 0)} observations saved")
        except Exception as exc:
            log(f"NASA POWER update failed: {exc}")

    facilities = load_facilities()
    environmental = canonical_env(load_environmental_data(), facilities)
    indicators = get_latest_facility_indicators(environmental)
    exposure = assess_facility_exposure(indicators)
    vulnerability = assess_infrastructure_vulnerability()
    integrated = add_assessment_explanations(assess_integrated_risk(exposure, vulnerability))
    if "ares_asset_id" in integrated.columns and "date" in integrated.columns:
        integrated = (integrated.sort_values("date")
                      .drop_duplicates("ares_asset_id", keep="last").reset_index(drop=True))
    engine_all = generate_alerts(integrated)
    engine_alerts, _dq = split_engine_alerts(engine_all)

    weather = fetch_jamaica_weather(forecast_days=7, cache_minutes=1)
    cap = official_alerts_status()
    live, forecast_summary, official_summary = generate_live_alerts(facilities, weather, cap)

    log(f"Forecast feed: {forecast_summary['status']} - {forecast_summary['message']}")
    log(f"Official feed: {official_summary['status']} - {official_summary['message']}")

    forecast_alerts = live[live["alert_type"].isin(LIVE_ALERT_TYPES)] if not live.empty else live
    official_alerts = (live[live["alert_type"].astype(str).str.startswith(OFFICIAL_ALERT_PREFIX)]
                       if not live.empty else live)

    sync = sync_alerts_to_store(
        engine_alerts, forecast_alerts, official_alerts,
        not integrated.empty, forecast_summary["status"] == "ok", official_summary["status"] == "ok",
    )
    if sync["error"]:
        log(f"Alert register update FAILED: {sync['error']}")
    else:
        log(f"Alert register: {sync['saved']} new alert(s) saved, {sync['closed']} closed as cleared")

    total_actionable = len(combine_alerts(engine_alerts, live))
    log(f"Alerts currently generated: {total_actionable}")

    if not notify:
        log("Notifications skipped (--no-notify)")
        return sync
    if not channel_status()["any"]:
        log("No notification channel configured - nothing sent (see Docs/monitoring.md)")
        return sync
    result = send_pending()
    for channel, n in result["sent"].items():
        log(f"Notification sent on {channel}: {n} alert(s)")
    for channel, reason in result["failed"].items():
        log(f"Notification FAILED on {channel}: {reason}")
    if result["nothing_to_send"]:
        log("No new Warning/Critical alerts to send")
    return sync


def main():
    parser = argparse.ArgumentParser(description="ARES headless monitor")
    parser.add_argument("--loop", type=int, default=0, metavar="MINUTES",
                        help="repeat every N minutes until stopped (Ctrl+C)")
    parser.add_argument("--update-nasa", action="store_true", help="refresh the NASA POWER archive first")
    parser.add_argument("--no-notify", action="store_true", help="update alerts but send nothing")
    args = parser.parse_args()

    while True:
        try:
            sync = run_once(update_nasa=args.update_nasa, notify=not args.no_notify)
            record_heartbeat("monitor", "error" if sync.get("error") else "ok",
                             sync.get("error") or f"{sync.get('saved', 0)} saved, {sync.get('closed', 0)} closed")
        except Exception as exc:
            log(f"Monitor cycle failed: {type(exc).__name__}: {exc}")
            try:
                record_heartbeat("monitor", "error", f"{type(exc).__name__}: {exc}")
            except Exception:
                pass
            if not args.loop:
                sys.exit(1)
        if not args.loop:
            break
        time.sleep(max(1, args.loop) * 60)


if __name__ == "__main__":
    main()
