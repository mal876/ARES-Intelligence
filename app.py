import html
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import altair as alt
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium
from pathlib import Path

from Modules.alert_management import (
    sync_generated_alerts,
    get_managed_alerts,
    update_alert,
    get_alert_history,
    resolve_cleared_alerts,
    ENGINE_ALERT_TYPES,
    DATA_QUALITY_ALERT_TYPES,
)

from Modules.data_loader import (
    load_facilities,
    update_facility_status,
    get_status_history,
    record_status_history,
    STATUS_CURRENT_DAYS,
    STATUS_STALE_DAYS,
)
from Modules.environmental_store import load_environmental_data
from Modules.environmental_indicators import get_latest_facility_indicators
from Modules.exposure_assessment import (
    assess_facility_exposure,
    rainfall_exposure_score,
    wind_exposure_score,
    classify_exposure,
)
from Modules.infrastructure_vulnerability import assess_infrastructure_vulnerability
from Modules.risk_engine import assess_integrated_risk
from Modules.explanations import add_assessment_explanations
from Modules.alert_engine import generate_alerts
from Modules.storm_intelligence_store import (
    load_storm_events,
    load_storm_track_points,
)
from Modules.ares_ai_data import get_facility_ai_evidence
from Modules.ares_intelligence_service import generate_facility_intelligence
from Modules.ares_jamaica_weather import (
    PARISHES as JAMAICA_PARISHES,
    fetch_jamaica_weather,
    fetch_parish_historical_weather,
    official_alerts_status,
    clear_weather_cache,
    weather_description,
)
from Modules.live_weather_alerts import (
    generate_live_alerts,
    parish_forecast_summary,
    LIVE_ALERT_TYPES,
    OFFICIAL_ALERT_PREFIX,
)
from Modules.environmental_update import run_environmental_update
from Modules.drainage_store import update_facility_drainage, load_facility_drainage
from Modules.alert_engine import MAXIMUM_OBSERVATION_AGE_DAYS
from Modules.ares_pipeline import canonical_env, split_engine_alerts, combine_alerts, sync_alerts_to_store
from Modules.notifications import (
    channel_status,
    configured_channels,
    pending_notifications,
    send_pending,
    send_test,
    get_notification_log,
)
from Modules.report_builder import build_situation_report, build_facility_report
from Modules.db_backup import backup_database, ensure_daily_backup, list_backups
from Modules.system_health import (
    get_heartbeats,
    table_counts,
    integrity_check,
    database_size_mb,
    gemini_configured,
    package_versions,
)

st.set_page_config(
    page_title="ARES Intelligence",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded",
)

JM_TZ = timezone(timedelta(hours=-5))  
ARES_DB = Path("Data/processed/ares_environmental.db")
PARISH_GEOJSON = "Data/jamaica_parishes.geojson"  

# CARTO's free dark tiles now return an "API KEY REQUIRED" watermark, so use key-free basemaps.
# Switch BASEMAP to "osm_dark" if Esri tiles are blocked on your network.
BASEMAP = "esri"
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/{layer}/MapServer/tile/{{z}}/{{y}}/{{x}}"
ESRI_ATTR = "Tiles © Esri — Esri, HERE, Garmin, © OpenStreetMap contributors"

# ---------------------------------------------------------------------
# DESIGN TOKENS
# ---------------------------------------------------------------------
STATUS_COLOR = {"Operational": "#35D399", "Degraded": "#E9B44C", "Offline": "#F07178", "Unknown": "#7F93AA"}
RISK_COLOR = {"Low": "#35D399", "Moderate": "#E9B44C", "Elevated": "#F0914A", "High": "#F07178", "Very High": "#D6455D"}
RAIN_BINS = [(1, "#6F8AA6", "< 1 mm"), (5, "#4FA3E0", "1-5"), (15, "#2F7FE6", "5-15"),
             (30, "#8B6CF0", "15-30"), (float("inf"), "#D05BE0", "30+ mm")]
GREY = "#7F93AA"
MODES = ["All Intelligence", "Weather", "Operations", "Predictive Risk"]
PAGES = ["Overview", "Intelligence Map", "Weather", "Infrastructure", "Risk Assessment",
         "AI Intelligence", "Simulation Centre", "Alerts", "Reports", "System Health"]
NAV_ICONS = [":material/grid_view:", ":material/map:", ":material/cloud:", ":material/apartment:",
             ":material/warning:", ":material/psychology:", ":material/science:",
             ":material/notifications:", ":material/description:", ":material/monitor_heart:"]

ICONS = {
    "building": '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4M10 10h4M10 14h4M10 18h4"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>',
    "warn": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4M12 17h.01"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01"/>',
}


def svg(name, size=16, color="currentColor", sw=1.8):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


FLAG = ('<svg width="26" height="17" viewBox="0 0 24 16" style="border-radius:3px"><rect width="24" height="16" fill="#111"/>'
        '<polygon points="0,0 24,0 12,8" fill="#009B3A"/><polygon points="0,16 24,16 12,8" fill="#009B3A"/>'
        '<path d="M0 0L24 16M24 0L0 16" stroke="#FED100" stroke-width="3"/></svg>')

# ---------------------------------------------------------------------
# ARES VISUAL SYSTEM (CSS)
# ---------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root{--bg:#0A101D;--side:#0B1322;--card:#0F192B;--line:#1A2A41;--text:#E7EFF9;--muted:#8093AA;--dim:#5E7390;
--cyan:#4CC9E0;--green:#35D399;--amber:#E9B44C;--red:#F07178;--purple:#B79CF0;}

/* base */
.stApp,.stApp p,.stApp label,.stApp input,.stApp button,.stApp textarea,.stApp li,
.stApp [data-testid="stMarkdownContainer"],.stApp [data-testid="stMetricValue"]{font-family:'Inter',sans-serif;}
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:var(--bg);color:var(--text);}
[data-testid="stHeader"],[data-testid="stToolbar"],#MainMenu,footer,[data-testid="stDeployButton"],
[data-testid="stAppDeployButton"],[data-testid="stStatusWidget"]{display:none!important;}
.block-container{max-width:none!important;padding:1.1rem 1.7rem 2.5rem 1.7rem!important;}
[data-testid="stMain"] [data-testid="stVerticalBlock"]{gap:.9rem;}
hr{border-color:var(--line);}
.stApp [data-testid="stCaptionContainer"],.stApp .stCaption{color:var(--muted);font-size:11px;}

/* sidebar */
[data-testid="stSidebar"]{background:var(--side)!important;border-right:1px solid var(--line);width:252px!important;min-width:252px!important;max-width:252px!important;}
[data-testid="stSidebarCollapseButton"],[data-testid="stSidebarCollapsedControl"],[data-testid="collapsedControl"]{display:none!important;}
[data-testid="stSidebarContent"]{background:var(--side);}
[data-testid="stSidebarUserContent"]{padding:1.3rem .9rem 1rem .9rem;}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.2rem;}
.logo{display:flex;align-items:center;gap:11px;padding:2px 6px 0;}
.logo-t{font-size:23px;font-weight:800;letter-spacing:1.5px;color:#F2F7FC;line-height:1;}
.logo-s{font-size:8px;letter-spacing:5.2px;color:var(--dim);margin-top:5px;}
.nav-label{font-size:10px;letter-spacing:1.4px;color:var(--dim);font-weight:600;padding:22px 8px 14px;}
[data-testid="stSidebarHeader"]{display:none!important;}
[data-testid="stSidebar"] .stButton,[data-testid="stSidebar"] [data-testid="stButton"],
[data-testid="stSidebar"] .stElementContainer:has(.stButton){position:relative;width:100%!important;}
[data-testid="stSidebar"] .stButton>button{white-space:nowrap;}
[data-testid="stSidebar"] .stButton>button{width:100%;justify-content:flex-start;background:transparent;border:1px solid transparent;
 color:#9DB0C6;font-size:13px;font-weight:500;min-height:42px;padding:.45rem .8rem;border-radius:9px;box-shadow:none;}
[data-testid="stSidebar"] .stButton>button>div{justify-content:flex-start;}
[data-testid="stSidebar"] .stButton>button p{color:inherit!important;font-size:13px;}
[data-testid="stSidebar"] .stButton>button:hover{background:#111F33;color:#EAF6FF;border-color:transparent;}
[data-testid="stSidebar"] .stButton>button[kind="primary"],
[data-testid="stSidebar"] .stButton>button[data-testid="stBaseButton-primary"]{
 background:linear-gradient(90deg,#14384A,#102A3D);border-color:#1F5568;color:#EAF9FF;font-weight:600;box-shadow:inset 3px 0 0 var(--cyan);}
.side-card{background:#0E1B2C;border:1px solid var(--line);border-radius:11px;padding:12px 14px;}
.side-card .a{font-size:10px;font-weight:700;letter-spacing:.5px;color:var(--green);white-space:nowrap;}
.side-card .b{font-size:11px;color:#9DB0C6;margin-top:8px;white-space:nowrap;}
.side-card .c{font-size:10px;color:var(--dim);margin-top:4px;}
.side-help{display:flex;align-items:center;gap:9px;color:#9DB0C6;font-size:12px;padding:16px 8px 8px;border-top:1px solid var(--line);margin-top:16px;white-space:nowrap;}
.side-tag{font-size:10px;color:var(--dim);line-height:1.5;padding:6px 8px;}

/* top bar + page header */
.topbar{display:flex;justify-content:space-between;align-items:center;padding:0 0 14px;border-bottom:1px solid var(--line);margin-bottom:18px;}
.tb-l{display:flex;align-items:center;gap:22px;}
.tb-k{font-size:9px;letter-spacing:1.3px;color:var(--dim);font-weight:600;}
.tb-v{font-size:14px;font-weight:600;color:#EAF1FA;margin-top:3px;}
.env-pill{font-size:10px;font-weight:700;letter-spacing:1px;color:var(--amber);background:#2A2414;border:1px solid #4A3C18;border-radius:7px;padding:7px 14px;}
.tb-r{display:flex;align-items:center;gap:12px;}
.chip{display:flex;align-items:center;gap:9px;background:#0F1A2C;border:1px solid var(--line);border-radius:9px;padding:8px 14px;font-size:13px;color:#D6E2F0;}
.search{display:flex;align-items:center;gap:9px;background:#0F1A2C;border:1px solid var(--line);border-radius:9px;padding:9px 14px;width:270px;color:var(--dim);font-size:12px;}
.search kbd{margin-left:auto;font:10px 'Inter',sans-serif;color:var(--dim);}
.bell{position:relative;color:#9DB0C6;display:flex;padding:0 6px;}
.bell i{position:absolute;top:-2px;right:3px;width:7px;height:7px;border-radius:50%;background:var(--amber);}
.user{display:flex;align-items:center;gap:10px;color:#9DB0C6;}
.user b{display:block;font-size:12px;color:#E7EFF9;font-weight:600;}
.user small{font-size:10px;color:var(--dim);}
.ph{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:6px;}
.ph-t{font-size:28px;font-weight:700;letter-spacing:-.6px;color:#F3F8FD;line-height:1.15;}
.ph-s{font-size:13px;color:var(--muted);margin-top:6px;}
.ph-r{text-align:right;}
.feed{font-size:10px;font-weight:700;letter-spacing:.9px;color:var(--green);background:#0F2A27;border:1px solid #1B4B41;border-radius:7px;padding:6px 11px;}
.ph-d{font-size:12px;color:#B7C5D5;margin-left:14px;}
.ph-n{font-size:10px;color:var(--dim);margin-top:8px;}

/* kpi + cards */
.kpi{background:var(--card);border:1px solid var(--line);border-radius:13px;padding:15px 18px;min-height:112px;box-sizing:border-box;margin-bottom:1rem;}
.kpi-top{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:#A6B7CB;}
.kpi-v{font-size:34px;font-weight:700;letter-spacing:-.8px;color:#F4F8FC;margin-top:8px;line-height:1.1;}
.kpi-s{font-size:11px;margin-top:7px;}
[class*="st-key-card_"]{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px 20px;gap:.85rem!important;}
.ch{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--line);margin:-2px -20px 16px;padding:0 20px 14px;}
.ch-t{font-size:15px;font-weight:600;color:#EAF2FB;}
.ch-s{font-size:11px;color:var(--muted);margin-top:3px;}
.ch-r{font-size:11px;color:var(--muted);}
.lbl{font-size:10px;letter-spacing:1.2px;color:var(--dim);font-weight:600;margin:6px 0 2px;}
.note{background:#0E2230;border-left:3px solid var(--cyan);border-radius:8px;padding:11px 14px;color:#B3C5D8;font-size:12px;line-height:1.6;}
.why{background:#0E2530;border-left:3px solid var(--cyan);border-radius:9px;padding:12px 14px;font-size:12px;line-height:1.6;color:#B9D4DE;}
.why b{display:block;color:#6FD8EE;font-size:13px;margin-bottom:5px;}

/* widgets */
[data-testid="stMain"] .stButton>button,[data-testid="stMain"] .stDownloadButton>button{background:#12303F;color:#BDEEFF;border:1px solid #23576B;border-radius:9px;font-weight:600;min-height:40px;width:100%;}
[data-testid="stMain"] .stButton>button:hover,[data-testid="stMain"] .stDownloadButton>button:hover{background:#18405A;border-color:var(--cyan);color:#fff;}
[data-testid="stMain"] .stButton>button p,[data-testid="stMain"] .stDownloadButton>button p{color:inherit!important;}
[class*="st-key-btn_run"] button{background:var(--cyan)!important;color:#06222C!important;border:0!important;min-height:44px;}
[class*="st-key-btn_run"] button:hover{background:#6FD8EE!important;}
div[data-baseweb="select"]>div,div[data-baseweb="input"],div[data-baseweb="base-input"],[data-testid="stTextInputRootElement"],
[data-testid="stSelectbox"] div[data-baseweb="select"]>div,[data-testid="stTextInput"] input{background:#0C1627!important;background-color:#0C1627!important;border-color:var(--line)!important;border-radius:9px!important;color:var(--text)!important;}
[data-testid="stTextInput"] input::placeholder{color:#5E7390!important;}
[data-testid="stSelectbox"] [data-baseweb="select"] div{background-color:transparent!important;}
[data-testid="stSelectbox"] [data-baseweb="select"]>div{background-color:#0C1627!important;border:1px solid var(--line)!important;min-height:40px;}
[data-testid="stSelectbox"] [data-baseweb="select"] svg{fill:#7F93AA!important;}
[data-testid="stSlider"] [role="slider"]{background-color:#4CC9E0!important;box-shadow:none!important;}
div[data-baseweb="select"] *,div[data-baseweb="input"] input{color:#D6E2F0!important;font-size:13px;}
div[data-baseweb="popover"] ul,div[data-baseweb="popover"] [role="listbox"]{background:#0F1A2C!important;}
.stSelectbox label,.stSlider label,.stTextInput label{color:#9DB0C6!important;font-size:12px;}
[data-testid="stSliderThumbValue"],[data-testid="stSliderTickBarMin"],[data-testid="stSliderTickBarMax"]{color:var(--cyan);font-size:12px;}
[data-testid="stButtonGroup"]{gap:.25rem;}
[data-testid="stButtonGroup"] button{background:transparent;border:1px solid transparent;color:#8FA3BA;border-radius:8px;font-weight:500;font-size:12px;min-height:34px;padding:0 18px;}
[data-testid="stButtonGroup"] button:hover{background:#111F33;color:#E7EFF9;}
[data-testid="stButtonGroup"] button[aria-checked="true"],[data-testid="stButtonGroup"] button[aria-pressed="true"],
[data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"],
[data-testid="stButtonGroup"] button[kind="segmented_controlActive"]{background:#12303F;color:#7EE0F5;border-color:#1F5568;font-weight:600;}
:is(.st-key-ov_mode,.st-key-im_mode,.st-key-tr_win,.st-key-scn_preset) button{background:transparent!important;border:1px solid transparent!important;color:#8FA3BA!important;border-radius:8px!important;font-weight:500;font-size:12px;min-height:34px;padding:0 18px;box-shadow:none!important;}
:is(.st-key-ov_mode,.st-key-im_mode,.st-key-tr_win,.st-key-scn_preset) button p{color:inherit!important;}
:is(.st-key-ov_mode,.st-key-im_mode,.st-key-tr_win,.st-key-scn_preset) button:hover{background:#111F33!important;color:#E7EFF9!important;}
:is(.st-key-ov_mode,.st-key-im_mode,.st-key-tr_win,.st-key-scn_preset) button[aria-checked="true"],
:is(.st-key-ov_mode,.st-key-im_mode,.st-key-tr_win,.st-key-scn_preset) button[aria-pressed="true"],
:is(.st-key-ov_mode,.st-key-im_mode,.st-key-tr_win,.st-key-scn_preset) button[data-testid$="Active"],
:is(.st-key-ov_mode,.st-key-im_mode,.st-key-tr_win,.st-key-scn_preset) button[kind$="Active"]{background:#12303F!important;color:#7EE0F5!important;border-color:#1F5568!important;font-weight:600;}
[data-testid="stDataFrame"],[data-testid="stTable"]{border:1px solid var(--line);border-radius:10px;overflow:hidden;}
[class*="st-key-card_"] iframe{border-radius:10px;border:1px solid var(--line);background:#0B1424;}
[data-testid="stAlert"]{background:#0E2230;border:1px solid var(--line);border-radius:10px;}

/* html tables / lists */
[data-testid="stMarkdownContainer"] table.tbl{width:100%;border-collapse:separate!important;border-spacing:0;border:0!important;font-size:12.5px;margin:0;}
[data-testid="stMarkdownContainer"] table.tbl tr{background:transparent!important;}
[data-testid="stMarkdownContainer"] table.tbl th,[data-testid="stMarkdownContainer"] table.tbl td{border:0!important;background:transparent!important;text-align:left;}
[data-testid="stMarkdownContainer"] table.tbl th{font-size:9px;letter-spacing:1.1px;color:var(--dim);font-weight:600;padding:0 12px 10px 0!important;}
[data-testid="stMarkdownContainer"] table.tbl td{padding:14px 12px 14px 0!important;border-top:1px solid var(--line)!important;color:#D6E2F0;vertical-align:middle;}
[data-testid="stMarkdownContainer"] table.tbl tr:hover td{background:rgba(76,201,224,.04)!important;}
.tbl .rk{color:var(--dim);width:38px;font-variant-numeric:tabular-nums;}
.tbl .nm{font-weight:600;color:#EAF2FB;}
.tbl small{display:block;color:var(--dim);font-size:10.5px;margin-top:3px;}
.bar{height:4px;background:#1A2A41;border-radius:4px;width:96px;margin-top:6px;}
.bar i{display:block;height:4px;border-radius:4px;}
.al{display:flex;gap:11px;padding:11px 0;border-top:1px solid var(--line);}
.al:first-child{border-top:0;padding-top:2px;}
.al .d{width:6px;height:6px;border-radius:50%;margin-top:6px;flex:none;}
.al .p{font-size:9px;font-weight:700;letter-spacing:.8px;}
.al .t{font-size:13px;font-weight:600;color:#EAF2FB;margin-top:2px;}
.al .s{font-size:11px;color:var(--muted);margin-top:2px;}
.tag{display:inline-block;padding:5px 11px;border-radius:6px;font-size:10px;font-weight:600;letter-spacing:.6px;background:#142239;color:#9DB4CF;margin-right:6px;}
.sbox{border-radius:10px;padding:12px 14px;margin:8px 0;}
.sbox b{display:block;font-size:14px;}
.sbox span{font-size:12px;opacity:.75;}
.sc{background:#0B1422;border:1px solid var(--line);border-radius:10px;padding:12px 14px;}
.sc small{font-size:12px;color:var(--muted);}
.sc .n{font-size:30px;font-weight:700;margin-top:4px;line-height:1.1;}
.sc .n em{font-style:normal;font-size:12px;color:var(--dim);font-weight:500;margin-left:5px;}
.kv{display:flex;justify-content:space-between;gap:14px;padding:6px 0;font-size:12px;}
.kv span:first-child{color:var(--muted);}
.kv span:last-child{color:#E7EFF9;text-align:right;}
.wx{display:flex;justify-content:space-between;align-items:center;}
.wx .t{font-size:46px;font-weight:600;letter-spacing:-1.5px;color:#F4F8FC;line-height:1;}
.wx .c{font-size:13px;color:#B7C5D5;margin-top:6px;}
.leg{display:flex;gap:16px;font-size:11px;color:var(--muted);margin-top:2px;}
.leg i{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;}

/* ---- added: pills, dense tables, banners, section headers, form widgets ---- */
.pill{display:inline-block;padding:3px 9px;border-radius:6px;font-size:10px;font-weight:700;letter-spacing:.5px;white-space:nowrap;}
.tbl-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px;padding:8px 14px 2px;background:#0B1422;}
[data-testid="stMarkdownContainer"] table.tbl.dense td{padding:9px 14px 9px 0!important;font-size:12px;}
[data-testid="stMarkdownContainer"] table.tbl.dense th{white-space:nowrap;padding-right:14px!important;}
[data-testid="stMarkdownContainer"] table.tbl td.num{font-variant-numeric:tabular-nums;text-align:right;}
.sh{margin:28px 0 8px;padding-top:18px;border-top:1px solid var(--line);}
.sh-t{font-size:20px;font-weight:700;color:#F3F8FD;letter-spacing:-.3px;}
.sh-s{font-size:12px;color:var(--muted);margin-top:4px;}
.banner{border-radius:10px;padding:11px 14px;font-size:12px;line-height:1.55;margin:2px 0 6px;border:1px solid var(--line);}
.banner b{display:block;font-size:13px;margin-bottom:2px;}
.b-amber{background:#2A2414;border-color:#4A3C18;color:#E9D29A;}
.b-red{background:#2B1A1F;border-color:#5A2A33;color:#F4B4B8;}
.b-green{background:#0F2A27;border-color:#1B4B41;color:#9FE3CB;}
.b-cyan{background:#0E2230;border-color:#1F4A5E;color:#B3C5D8;}
[data-testid="stMetric"]{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 16px;}
[data-testid="stMetricLabel"] p{color:#A6B7CB!important;font-size:12px!important;}
[data-testid="stMetricValue"]{color:#F4F8FC!important;}
[data-testid="stExpander"]{background:var(--card);border:1px solid var(--line)!important;border-radius:12px;}
[data-testid="stExpander"] summary p{color:#D6E2F0!important;font-weight:600;font-size:13px;}
[data-testid="stForm"]{background:transparent;border:1px solid var(--line);border-radius:12px;}
[data-testid="stTextArea"] textarea,[data-testid="stDateInput"] input,[data-testid="stNumberInput"] input{background:#0C1627!important;border-color:var(--line)!important;color:var(--text)!important;border-radius:9px!important;}
[data-testid="stDateInput"] div[data-baseweb="input"]{background:#0C1627!important;}
[data-testid="stFormSubmitButton"] button{background:#12303F;color:#BDEEFF;border:1px solid #23576B;border-radius:9px;font-weight:600;min-height:40px;width:100%;}
[data-testid="stFormSubmitButton"] button:hover{background:#18405A;border-color:var(--cyan);color:#fff;}
[data-testid="stFormSubmitButton"] button p{color:inherit!important;}
[data-testid="stTabs"] button{color:#8FA3BA;}
[data-testid="stTabs"] button[aria-selected="true"]{color:#7EE0F5;}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------
def H(s):
    """Collapse HTML to one line so Markdown never treats indentation as a code block."""
    return "".join(line.strip() for line in s.strip().splitlines())


def esc(x):
    return html.escape(str(x))


def rgba(hex_color, a):
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, hide_index=True, **kw)


def card(key, title, sub="", right=""):
    box = st.container(key=f"card_{key}")
    sub_html = f'<div class="ch-s">{sub}</div>' if sub else ""
    box.markdown(H(f'<div class="ch"><div><div class="ch-t">{title}</div>{sub_html}</div>'
                   f'<div class="ch-r">{right}</div></div>'), unsafe_allow_html=True)
    return box


def kpi(label, value, sub, color, icon):
    return H(f'''<div class="kpi"><div class="kpi-top"><span>{label}</span>{svg(icon, 17, color)}</div>
    <div class="kpi-v">{value}</div><div class="kpi-s" style="color:{color}">● {sub}</div></div>''')


def kpi_row(items):
    for col, (label, value, sub, color, icon) in zip(st.columns(len(items), gap="small"), items):
        col.markdown(kpi(label, value, sub, color, icon), unsafe_allow_html=True)


def page_header(title, sub):
    now = datetime.now(JM_TZ)
    st.markdown(H(f'''<div class="ph"><div><div class="ph-t">{title}</div><div class="ph-s">{sub}</div></div>
    <div class="ph-r"><div><span class="feed">● RESEARCH BUILD</span><span class="ph-d">{now:%d %b %Y} · {now:%H:%M} UTC−5</span></div>
    <div class="ph-n">Research data · verify source data before operational use</div></div></div>'''), unsafe_allow_html=True)


def note(text):
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)


def pick(df, candidates):
    for c in candidates:
        if c in df.columns:
            return c
    return None


def score_color(s):
    return "#F07178" if s >= 75 else "#E9B44C" if s >= 50 else "#4CC9E0"


# ---------------------------------------------------------------------
# SHARED UI HELPERS (keep every page on the same visual system)
# ---------------------------------------------------------------------
PRIORITY_COLOR = {"Critical": "#F07178", "Warning": "#F0914A", "Advisory": "#E9B44C", "Information": "#4CC9E0"}
ALERT_STATE_COLOR = {"New": "#4CC9E0", "Acknowledged": "#E9B44C", "Under Investigation": "#B79CF0", "Resolved": "#35D399"}
FRESH_COLOR = {"Current": "#35D399", "Ageing": "#E9B44C", "Stale": "#F07178", "No status": "#7F93AA", "Undated": "#7F93AA"}
REVIEW_COLOR = {"Approved": "#35D399", "Rejected": "#F07178", "Pending": "#E9B44C"}
HEALTH_COLOR = {"OK": "#35D399", "Attention": "#E9B44C", "Problem": "#F07178", "Info": "#7F93AA"}
PILL_COLORS = {
    "priority": PRIORITY_COLOR,
    "status": {**ALERT_STATE_COLOR, **STATUS_COLOR},
    "operational_status": STATUS_COLOR,
    "previous_status": STATUS_COLOR,
    "new_status": STATUS_COLOR,
    "proposed_status": STATUS_COLOR,
    "current_status": STATUS_COLOR,
    "combined_exposure": RISK_COLOR,
    "baseline_exposure": RISK_COLOR,
    "scenario_exposure": RISK_COLOR,
    "status_freshness": FRESH_COLOR,
    "review_state": REVIEW_COLOR,
    "health": HEALTH_COLOR,
}
ACTIONABLE = {"Advisory", "Warning", "Critical"}
SEVERITY_ORDER = {"Critical": 4, "Warning": 3, "Advisory": 2, "Information": 1}


def pill(text, color):
    return (f'<span class="pill" style="background:{rgba(color, .14)};color:{color};'
            f'border:1px solid {rgba(color, .3)}">{esc(text)}</span>')


def fmt_cell(v):
    if v is None:
        return "—"
    try:
        if pd.isna(v):
            return "—"
    except (TypeError, ValueError):
        pass
    if isinstance(v, pd.Timestamp):
        return v.strftime("%d %b %Y %H:%M") if (v.hour or v.minute) else v.strftime("%d %b %Y")
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, int) or (hasattr(v, "dtype") and getattr(v.dtype, "kind", "") in "iu"):
        return f"{int(v):,}"
    if isinstance(v, float) or (hasattr(v, "dtype") and getattr(v.dtype, "kind", "") == "f"):
        f = float(v)
        return f"{f:,.0f}" if abs(f - round(f)) < 1e-9 else f"{f:,.1f}"
    return str(v)


def html_table(df, columns=None, headers=None, limit=60, num_cols=(), dense=True,
               empty="No records.", truncate=70):
    """Themed table that matches the Priority-facilities style used on the Overview."""
    if df is None or len(df) == 0:
        return f'<div class="note">{esc(empty)}</div>'
    cols = [c for c in (columns or list(df.columns)) if c in df.columns]
    headers = headers or {}
    head = "".join(f'<th>{esc(headers.get(c, c.replace("_", " ")).upper())}</th>' for c in cols)
    body = []
    for _, r in df.head(limit).iterrows():
        tds = []
        for c in cols:
            txt = fmt_cell(r[c])
            colors = PILL_COLORS.get(c)
            if colors and txt in colors:
                tds.append(f"<td>{pill(txt, colors[txt])}</td>")
            else:
                cls = ' class="num"' if c in num_cols else ""
                short = txt if len(txt) <= truncate else txt[:truncate - 1] + "…"
                tds.append(f'<td{cls} title="{esc(txt)}">{esc(short)}</td>')
        body.append("<tr>" + "".join(tds) + "</tr>")
    more = (f'<div class="ch-s" style="padding:8px 0 10px">Showing {min(limit, len(df)):,} of {len(df):,} rows.</div>'
            if len(df) > limit else "")
    return H(f'<div class="tbl-wrap"><table class="tbl{" dense" if dense else ""}"><tr>{head}</tr>'
             f'{"".join(body)}</table>{more}</div>')


def show_table(container, df, **kw):
    container.markdown(html_table(df, **kw), unsafe_allow_html=True)


def kv_block(pairs):
    rows = "".join(f'<div class="kv"><span>{esc(k)}</span><span>{esc(v)}</span></div>'
                   for k, v in pairs if v is not None and str(v) != "" and not (not isinstance(v, str) and pd.isna(v)))
    return H(rows) if rows else ""


def section_header(title, sub=""):
    sub_html = f'<div class="sh-s">{sub}</div>' if sub else ""
    st.markdown(H(f'<div class="sh"><div class="sh-t">{title}</div>{sub_html}</div>'), unsafe_allow_html=True)


def banner(kind, title, text):
    st.markdown(H(f'<div class="banner b-{kind}"><b>{title}</b>{text}</div>'), unsafe_allow_html=True)


def _axis(**kw):
    return alt.Axis(labelColor="#7F93AA", titleColor="#7F93AA", gridColor="#16253A", domain=False,
                    tickColor="#1A2A41", **kw)


def show_chart(chart):
    chart = chart.properties(background="transparent").configure_view(stroke=None)
    try:
        st.altair_chart(chart, width="stretch")
    except TypeError:
        st.altair_chart(chart, use_container_width=True)


def themed_line(df, x, ys, colors=None, height=230, y_title=None):
    d = df[[x] + list(ys)].melt(x, var_name="Series", value_name="Value")
    palette = (colors or ["#4CC9E0", "#B79CF0", "#E9B44C"])[:len(ys)]
    chart = alt.Chart(d).mark_line(strokeWidth=2.2, interpolate="monotone",
                                   point=alt.OverlayMarkDef(size=24)).encode(
        x=alt.X(f"{x}:T", axis=alt.Axis(title=None, labelColor="#7F93AA", grid=False, domain=False,
                                        tickColor="#1A2A41", format="%d %b")),
        y=alt.Y("Value:Q", axis=_axis(title=y_title)),
        color=alt.Color("Series:N", scale=alt.Scale(domain=list(ys), range=palette),
                        legend=alt.Legend(orient="top", labelColor="#B7C5D5", title=None)),
        tooltip=[alt.Tooltip(f"{x}:T", format="%d %b %Y"), "Series:N", alt.Tooltip("Value:Q", format=".1f")],
    ).properties(height=height)
    show_chart(chart)


def themed_bar(df, x, y, color="#2C6E92", height=230, y_title=None, tooltip_title=None):
    chart = alt.Chart(df).mark_bar(color=color, opacity=.85, cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
        x=alt.X(f"{x}:T", axis=alt.Axis(title=None, labelColor="#7F93AA", grid=False, domain=False,
                                        tickColor="#1A2A41", format="%d %b")),
        y=alt.Y(f"{y}:Q", axis=_axis(title=y_title)),
        tooltip=[alt.Tooltip(f"{x}:T", format="%d %b %Y"), alt.Tooltip(f"{y}:Q", title=tooltip_title or y, format=".1f")],
    ).properties(height=height)
    show_chart(chart)


def base_map(location, zoom=8):
    """Dark basemap shared by every map in ARES."""
    m = folium.Map(location=location, zoom_start=zoom, tiles=None, control_scale=True, max_zoom=16)
    css = ".leaflet-container{background:#0B1424!important}"
    if BASEMAP == "osm_dark":
        css += ".leaflet-tile-pane{filter:invert(1) hue-rotate(180deg) brightness(.85) contrast(.9) saturate(.5)}"
        folium.TileLayer(tiles="https://tile.openstreetmap.org/{z}/{x}/{y}.png", attr="© OpenStreetMap contributors",
                         max_zoom=16, name="basemap").add_to(m)
    else:
        folium.TileLayer(tiles=ESRI.format(layer="World_Dark_Gray_Base"), attr=ESRI_ATTR, max_zoom=16, name="basemap").add_to(m)
        folium.TileLayer(tiles=ESRI.format(layer="World_Dark_Gray_Reference"), attr=ESRI_ATTR, max_zoom=16,
                         name="labels").add_to(m)
    m.get_root().header.add_child(folium.Element(f"<style>{css}</style>"))
    return m


def legend_box(title, items):
    rows = "".join(f'<div style="margin-top:4px"><span style="display:inline-block;width:8px;height:8px;border-radius:50%;'
                   f'background:{c};margin-right:7px"></span>{l}</div>' for c, l in items)
    return (f'<div style="position:fixed;bottom:16px;left:14px;z-index:9999;background:rgba(10,18,32,.9);border:1px solid #20334B;'
            f'border-radius:9px;padding:9px 12px;font:11px Inter,Arial,sans-serif;color:#B7C5D5">'
            f'<div style="font-size:9px;letter-spacing:1px;color:#7388A0;font-weight:600">{title.upper()}</div>{rows}</div>')


def alert_family(alert_type):
    t = str(alert_type or "")
    if t.startswith(OFFICIAL_ALERT_PREFIX):
        return "Official (Met Service)"
    if t in LIVE_ALERT_TYPES:
        return "Live forecast"
    if t == "Critical infrastructure disruption advisory":
        return "Operational status"
    return "Stored exposure data"


# ---------------------------------------------------------------------
# DATA
# ---------------------------------------------------------------------
_canonical_env = canonical_env


@st.cache_data(ttl=300, show_spinner=False)
def load_ares_data():
    facilities = load_facilities()
    environmental = _canonical_env(load_environmental_data(), facilities)
    indicators = get_latest_facility_indicators(environmental)
    exposure = assess_facility_exposure(indicators)
    vulnerability = assess_infrastructure_vulnerability()
    integrated = add_assessment_explanations(assess_integrated_risk(exposure, vulnerability))
    if "ares_asset_id" in integrated.columns and "date" in integrated.columns:
        integrated = (integrated.sort_values("date")
                      .drop_duplicates("ares_asset_id", keep="last")
                      .reset_index(drop=True))
    alerts = generate_alerts(integrated)
    return facilities, integrated, alerts, environmental, indicators, exposure, vulnerability, datetime.now(JM_TZ)


@st.cache_data(ttl=300, show_spinner=False)
def sync_alert_store(engine_alerts, forecast_alerts, official_alerts, engine_ok, forecast_ok, official_ok):
    """Save alerts and close cleared ones (shared with ares_monitor.py via Modules.ares_pipeline)."""
    return sync_alerts_to_store(engine_alerts, forecast_alerts, official_alerts, engine_ok, forecast_ok, official_ok)


def load_jamaica_weather(forecast_days=7):
    """Live forecast. Caching lives in the weather module: 15 minutes for a good result, 60 seconds for a failure."""
    return fetch_jamaica_weather(forecast_days=forecast_days, cache_minutes=15)


load_jamaica_weather.clear = clear_weather_cache   # keeps the existing Retry buttons working


@st.cache_data(ttl=86400, show_spinner=False)
def load_parish_weather_history(parish, start_date, end_date):
    return fetch_parish_historical_weather(parish, start_date, end_date, cache_hours=24)


def next_24_hour_slice(hourly, current):
    times = list(hourly.get("time", []))
    start = 0
    current_time = current.get("time")
    if current_time and times:
        # Open-Meteo may represent local timestamps with or without an offset.
        # Compare the local date/hour portion so the next-24h window is stable.
        target = str(current_time)[:16]
        try:
            start = next(i for i, value in enumerate(times) if str(value)[:16] == target)
        except StopIteration:
            try:
                start = next(i for i, value in enumerate(times) if str(value)[:16] >= target)
            except StopIteration:
                start = 0
    end = min(start + 24, len(times))
    return start, end


try:
    (facilities, integrated, engine_alerts_all, environmental, indicators,
     exposure, vulnerability, loaded_at) = load_ares_data()
except Exception as exc:
    st.error(f"ARES could not load its data modules: {exc}")
    st.exception(exc)
    st.stop()

# ---------------------------------------------------------------------
# LIVE FEEDS -> FACILITY ALERTS
# ---------------------------------------------------------------------
weather_live = load_jamaica_weather(7)
cap_status = official_alerts_status()
live_alerts, forecast_summary, official_summary = generate_live_alerts(facilities, weather_live, cap_status)

engine_alerts, dq_alerts = split_engine_alerts(engine_alerts_all)
alerts = combine_alerts(engine_alerts, live_alerts)

forecast_alerts_df = live_alerts[live_alerts["alert_type"].isin(LIVE_ALERT_TYPES)] if not live_alerts.empty else live_alerts
official_alerts_df = (live_alerts[live_alerts["alert_type"].astype(str).str.startswith(OFFICIAL_ALERT_PREFIX)]
                      if not live_alerts.empty else live_alerts)

alert_sync = sync_alert_store(
    engine_alerts, forecast_alerts_df, official_alerts_df,
    not integrated.empty, forecast_summary["status"] == "ok", official_summary["status"] == "ok",
)

n_alerts = int(alerts["priority"].isin(ACTIONABLE).sum()) if "priority" in alerts else 0
n_info = len(alerts) - n_alerts
hi_alerts = int(alerts["priority"].isin({"Warning", "Critical"}).sum()) if "priority" in alerts else 0

dq_counts = dq_alerts["alert_type"].value_counts().to_dict() if not dq_alerts.empty else {}
obs_latest = pd.to_datetime(environmental["date"], errors="coerce").max() if (
    isinstance(environmental, pd.DataFrame) and not environmental.empty and "date" in environmental) else pd.NaT
obs_age_days = (datetime.now(JM_TZ).date() - obs_latest.date()).days if pd.notna(obs_latest) else None


def feed_banners(compact=False):
    """Honest status line for every live data source."""
    if obs_age_days is None:
        banner("amber", "No facility environmental observations stored",
               "Stored exposure scores and exposure alerts cannot be produced. Use the NASA POWER update on the Weather page.")
    elif obs_age_days > MAXIMUM_OBSERVATION_AGE_DAYS:
        banner("amber", f"Facility exposure data is {obs_age_days} days old",
               f"Newest NASA POWER observation: {obs_latest:%d %b %Y}. NASA POWER normally trails real time by a few days, so a "
               "fresh update can still show this. Exposure scores, the Predictive Risk layer and stored-data alerts reflect that "
               "date, not today. Update the archive from the Weather page.")
    if forecast_summary["status"] != "ok":
        banner("amber", "Live forecast unavailable",
               f"{esc(forecast_summary['message'])} This is not an all-clear: check the Jamaica Met Service directly. "
               "To find out why, run <code>python check_connection.py</code>.")
    if official_summary["status"] != "ok":
        banner("amber", "Official alert feed unavailable",
               f"{esc(official_summary['message'])} Check SmartAlert directly. "
               "To find out why, run <code>python check_connection.py</code>.")
    elif not compact and official_summary["official_alert_count"] == 0 and forecast_summary["status"] == "ok":
        banner("green", "Live feeds connected",
               f"{forecast_summary['message']} Official Jamaica Met Service feed: no active alerts returned.")


def live_context_for(parish):
    """Live context for one parish, labelled so it cannot be mistaken for an observation."""
    context = {}
    record = (weather_live.get("parishes") or {}).get(str(parish)) if weather_live else None
    if record and forecast_summary["status"] == "ok":
        s = parish_forecast_summary(record)
        context["live_forecast_context"] = {
            "source": "Open-Meteo model forecast (NOT an observation and NOT an official warning)",
            "retrieved_jamaica_time": weather_live.get("fetched_at_jamaica"),
            "parish": str(parish),
            "reference_location": record.get("reference"),
            "forecast_rain_next_24h_mm": s["rain_24h_mm"],
            "forecast_max_gust_next_24h_kmh": s["max_gust_kmh"],
        }
    else:
        context["live_forecast_context"] = {"status": "Live forecast unavailable when this assessment was generated"}
    if official_summary["status"] == "ok":
        key = str(parish).lower().replace(".", "").replace(" ", "")
        relevant = [
            {"event": a.get("event"), "severity": a.get("severity"), "headline": a.get("headline"),
             "areas": a.get("areas"), "expires": a.get("expires")}
            for a in (cap_status.get("alerts") or [])
            if not a.get("areas") or key in " ".join(a["areas"]).lower().replace(".", "").replace(" ", "")
        ]
        context["official_weather_alerts"] = {
            "source": "Jamaica Meteorological Service CAP feed",
            "active_for_parish": relevant or "None active for this parish",
        }
    else:
        context["official_weather_alerts"] = {
            "status": "Official alert feed unavailable when this assessment was generated; absence of alerts must not be assumed"}
    return context


total = len(facilities)
operational = int((facilities["operational_status"] == "Operational").sum())
degraded = int((facilities["operational_status"] == "Degraded").sum())
offline = int((facilities["operational_status"] == "Offline").sum())
disrupted = degraded + offline
unknown = int((facilities["operational_status"] == "Unknown").sum())
elevated = int(integrated["combined_exposure"].isin(["Elevated", "High", "Very High"]).sum()) if "combined_exposure" in integrated else 0
high_exp = int(integrated["combined_exposure"].isin(["High", "Very High"]).sum()) if "combined_exposure" in integrated else 0
unverified = int((facilities["coordinate_confidence"] == "Unverified").sum()) if "coordinate_confidence" in facilities else 0
n_parishes = int(facilities["parish"].nunique()) if "parish" in facilities else 0


fac = facilities.copy()
if isinstance(exposure, pd.DataFrame) and not exposure.empty and "facility_id" in exposure:
    keep = [c for c in ["combined_exposure", "combined_exposure_score", "main_exposure_driver", "exposure_rank"]
            if c in exposure.columns and c not in fac.columns]
    if keep:
        fac = fac.merge(exposure[["facility_id"] + keep].drop_duplicates("facility_id"), on="facility_id", how="left")
if "combined_exposure_score" in fac:
    raw = pd.to_numeric(fac["combined_exposure_score"], errors="coerce")
    fac["score100"] = raw * (100 if raw.max() <= 1 else 1)
else:
    fac["score100"] = float("nan")

# environmental observations
env = environmental.copy() if isinstance(environmental, pd.DataFrame) else pd.DataFrame()
if not env.empty and "date" in env:
    env["date"] = pd.to_datetime(env["date"], errors="coerce")
rain_latest = {}
if not env.empty and {"facility_id", "precipitation_mm_day"}.issubset(env.columns):
    rain_latest = env.sort_values("date").groupby("facility_id")["precipitation_mm_day"].last().to_dict()

expl_cols = [c for c in integrated.columns if any(k in c.lower() for k in ("explanation", "reason", "rationale", "summary"))]
ranked_ids = list(fac.sort_values("score100", ascending=False)["facility_id"]) if total else []
_top = fac.sort_values("score100", ascending=False).head(1)
priority_id = _top["facility_id"].iloc[0] if len(_top) and pd.notna(_top["score100"].iloc[0]) else None

# session state
st.session_state.setdefault("ares_page", "Overview")
st.session_state.setdefault("sim_rain", 20)
st.session_state.setdefault("sim_wind", 70)


def set_page(name):
    st.session_state.ares_page = name


def apply_preset():
    preset = st.session_state.get("scn_preset")
    if preset == "Moderate":
        st.session_state.ov_rain, st.session_state.ov_wind = 10, 45
    elif preset == "Severe":
        st.session_state.ov_rain, st.session_state.ov_wind = 20, 70


def open_simulation():
    st.session_state.sim_rain = st.session_state.ov_rain
    st.session_state.sim_wind = st.session_state.ov_wind
    st.session_state.sm_rain = st.session_state.ov_rain
    st.session_state.sm_wind = st.session_state.ov_wind
    st.session_state.ares_page = "Simulation Centre"


# ---------------------------------------------------------------------
# SIDEBAR
# ---------------------------------------------------------------------
badge = f"{n_alerts:02d}" if n_alerts < 100 else "99+"
st.markdown(f"""<style>
[data-testid="stSidebar"] [class*="st-key-nav_Alerts"] button::after{{content:"{badge}";position:absolute;right:12px;top:50%;
transform:translateY(-50%);background:#3A2418;color:#F0914A;border:1px solid #5A3A22;border-radius:6px;font-size:10px;font-weight:700;padding:2px 7px;}}
</style>""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown(H(f'''<div class="logo">{svg("target", 30, "#4CC9E0", 1.6)}<div><div class="logo-t">ARES</div>
    <div class="logo-s">INTELLIGENCE</div></div></div><div class="nav-label">COMMAND CENTRE</div>'''), unsafe_allow_html=True)
    for name, icon in zip(PAGES, NAV_ICONS):
        kind = "primary" if st.session_state.ares_page == name else "secondary"
        try:
            st.button(name, key=f"nav_{name}", icon=icon, type=kind, on_click=set_page, args=(name,))
        except TypeError:  
            st.button(name, key=f"nav_{name}", type=kind, on_click=set_page, args=(name,))
    st.markdown('<div style="height:4vh"></div>', unsafe_allow_html=True)
    st.markdown(H(f'''<div class="side-card"><div class="a">● DATA MODULES LOADED</div>
    <div class="b">Last sync {loaded_at:%H:%M:%S} UTC−5</div><div class="c">Research build v0.8</div></div>
    <div class="side-help">{svg("help", 17)}Help &amp; documentation</div>
    <div class="side-tag">Atmospheric Risk &amp;Emergency System</div>'''), unsafe_allow_html=True)

page = st.session_state.ares_page

# ---------------------------------------------------------------------
# TOP BAR
# ---------------------------------------------------------------------
st.markdown(H(f'''<div class="topbar"><div class="tb-l"><div><div class="tb-k">WORKSPACE</div>
<div class="tb-v">National Operations</div></div><span class="env-pill">RESEARCH ENVIRONMENT</span></div>
<div class="tb-r"><div class="chip">{FLAG}Jamaica <span style="color:#5E7390">⌄</span></div>
<div class="search">{svg("search", 15)}Search ARES…<kbd>⌘ K</kbd></div>
<div class="bell">{svg("bell", 20)}<i></i></div>
<div class="user">{svg("user", 22)}<div><b>Duty Analyst</b><small>Research Team</small></div></div></div></div>'''),
            unsafe_allow_html=True)


_flash = st.session_state.pop("ares_flash", None)
if _flash:
    if isinstance(_flash, tuple):
        banner(_flash[0], _flash[1], esc(_flash[2]))
    else:
        banner("green", "Saved", esc(_flash))


# ---------------------------------------------------------------------
# MAP
# ---------------------------------------------------------------------
def marker_color(r, mode):
    if mode == "Weather":
        v = rain_latest.get(r.get("facility_id"))
        if v is None or pd.isna(v):
            return GREY
        return next(col for lim, col, _ in RAIN_BINS if v < lim)
    if mode == "Predictive Risk":
        return RISK_COLOR.get(str(r.get("combined_exposure")), GREY)
    return STATUS_COLOR.get(str(r.get("operational_status")), GREY)


def legend_html(mode):
    if mode == "Weather":
        title, items = "Latest daily rainfall (NASA POWER)", [(c, l) for _, c, l in RAIN_BINS] + [(GREY, "No data")]
    elif mode == "Predictive Risk":
        title, items = "Exposure screening · not a forecast", list(RISK_COLOR.items())
        items = [(c, l) for l, c in items] + [(GREY, "Unscored")]
    else:
        title, items = "Reported status", [(c, l) for l, c in STATUS_COLOR.items()]
    rows = "".join(f'<div style="margin-top:4px"><span style="display:inline-block;width:8px;height:8px;border-radius:50%;'
                   f'background:{c};margin-right:7px"></span>{l}</div>' for c, l in items)
    return (f'<div style="position:fixed;bottom:16px;left:14px;z-index:9999;background:rgba(10,18,32,.9);border:1px solid #20334B;'
            f'border-radius:9px;padding:9px 12px;font:11px Inter,Arial,sans-serif;color:#B7C5D5">'
            f'<div style="font-size:9px;letter-spacing:1px;color:#7388A0;font-weight:600">{title.upper()}</div>{rows}</div>')


def build_map(df, mode, big=False):
    m = base_map([18.1096, -77.2975], 8)
    if os.path.exists(PARISH_GEOJSON):
        try:
            with open(PARISH_GEOJSON, encoding="utf-8") as fh:
                folium.GeoJson(json.load(fh), style_function=lambda f: {
                    "fillColor": "#1B3A4D", "color": "#3A5870", "weight": 1, "fillOpacity": .35}).add_to(m)
        except Exception:
            pass
    for _, r in df.iterrows():
        if pd.isna(r.get("latitude")) or pd.isna(r.get("longitude")):
            continue
        color = marker_color(r, mode)
        loc = [r["latitude"], r["longitude"]]
        popup = (f"<b>{esc(r.get('facility_name'))}</b><br>{esc(r.get('sector'))} · {esc(r.get('parish'))}<br>"
                 f"Status: {esc(r.get('operational_status'))} · {esc(fmt_cell(r.get('status_freshness')))}<br>"
                 f"As of: {esc(fmt_cell(r.get('status_as_of')))} ({esc(fmt_cell(r.get('status_basis')))})<br>"
                 "<i>Candidate record; verification pending.</i>")
        folium.CircleMarker(loc, radius=13, color=color, weight=0, fill=True, fill_color=color, fill_opacity=.16).add_to(m)
        if priority_id is not None and r.get("facility_id") == priority_id:
            folium.CircleMarker(loc, radius=15, color="#E9B44C", weight=1.6, fill=False).add_to(m)
        folium.CircleMarker(loc, radius=6 if big else 5.5, color="#0B1424", weight=1.2, fill=True, fill_color=color,
                            fill_opacity=1, tooltip=str(r.get("facility_name")),
                            popup=folium.Popup(popup, max_width=280)).add_to(m)
    pts = df.dropna(subset=["latitude", "longitude"]) if {"latitude", "longitude"}.issubset(df.columns) else df.iloc[0:0]
    if len(pts):
        m.fit_bounds([[pts["latitude"].min(), pts["longitude"].min()], [pts["latitude"].max(), pts["longitude"].max()]],
                     padding=(30, 30), max_zoom=11)
    m.get_root().html.add_child(folium.Element(legend_html(mode)))
    return m


def map_controls(prefix):
    mode = st.segmented_control("Intelligence layer", MODES, default="All Intelligence",
                                key=f"{prefix}_mode", label_visibility="collapsed") or "All Intelligence"
    c1, c2, c3 = st.columns([2.2, 1.2, 1.2], gap="small")
    q = c1.text_input("Find a facility or town", placeholder="Find a facility, parish or ID", key=f"{prefix}_q",
                      label_visibility="collapsed")
    parishes = ["All parishes"] + sorted(fac["parish"].dropna().astype(str).unique()) if "parish" in fac else ["All parishes"]
    par = c2.selectbox("Parish", parishes, key=f"{prefix}_par", label_visibility="collapsed")
    sec = c3.selectbox("Sector", ["All sectors", "Electricity", "Water", "Telecommunications"],
                       key=f"{prefix}_sec", label_visibility="collapsed")
    df = fac
    if par != "All parishes":
        df = df[df["parish"].astype(str) == par]
    if sec != "All sectors":
        df = df[df["sector"] == sec]
    if q:
        df = df[df.astype(str).apply(lambda s: s.str.contains(q, case=False, na=False)).any(axis=1)]
    return mode, df


# ---------------------------------------------------------------------
# OVERVIEW COMPONENTS
# ---------------------------------------------------------------------
def facility_panel_html(fid):
    r = fac[fac["facility_id"] == fid].iloc[0]
    status = str(r.get("operational_status", "Unknown"))
    col = STATUS_COLOR.get(status, GREY)
    blurb = {"Operational": "Reported operational", "Degraded": "Degraded capacity reported",
             "Offline": "Reported offline", "Unknown": "Status unknown · not assumed to be an outage"}.get(status, "")
    score = r.get("score100")
    has_score = pd.notna(score)
    sc_txt = f"{score:.0f}" if has_score else "—"
    sc_col = score_color(score) if has_score else GREY
    level = r.get("combined_exposure")
    level = str(level) if pd.notna(level) else "Not assessed"
    lv_col = RISK_COLOR.get(level, GREY)

    why = None
    row = integrated[integrated["facility_id"] == fid] if "facility_id" in integrated else pd.DataFrame()
    if not row.empty:
        for c in expl_cols:
            v = row.iloc[0][c]
            if pd.notna(v) and str(v).strip():
                why = str(v)[:360]
                break
    if why is None:
        driver = r.get("main_exposure_driver")
        why = (f"Main exposure driver: {driver}. " if pd.notna(driver) else "") + \
              "Environmental exposure is not evidence of damage or outage."

    facts = [("Main driver", r.get("main_exposure_driver")), ("Parish", r.get("parish")), ("Sector", r.get("sector")),
             ("Coordinates", r.get("coordinate_confidence"))]
    if not row.empty and "integrated_assessment_status" in row:
        facts.append(("Assessment", row.iloc[0]["integrated_assessment_status"]))
    kvs = "".join(f'<div class="kv"><span>{k}</span><span>{esc(v)}</span></div>' for k, v in facts if pd.notna(v))

    return H(f'''<div class="lbl">ASSET / {esc(fid)}</div>
    <div style="font-size:21px;font-weight:700;color:#F3F8FD;line-height:1.25">{esc(r.get("facility_name"))}</div>
    <div style="font-size:13px;color:#8093AA;margin:6px 0 10px">{esc(r.get("parish"))}, Jamaica</div>
    <span class="tag">{esc(str(r.get("sector")).upper())}</span>
    <div class="sbox" style="background:{rgba(col, .13)};border:1px solid {rgba(col, .25)};color:{col}"><b>● {esc(status)}</b><span>{blurb}</span></div>
    <div class="lbl">ENVIRONMENTAL EXPOSURE</div>
    <div style="display:flex;gap:10px">
      <div class="sc" style="flex:1"><small>Exposure score</small><div class="n" style="color:{sc_col}">{sc_txt}<em>/ 100</em></div>
        <div class="bar" style="width:100%;margin-top:9px"><i style="width:{min(max(score, 0), 100) if has_score else 0}%;background:{sc_col}"></i></div></div>
      <div class="sc" style="flex:1"><small>Exposure level</small><div class="n" style="color:{lv_col};font-size:21px;padding-top:8px">{esc(level)}</div></div>
    </div>
    <div class="why" style="margin-top:12px"><b>✦ Why this facility was flagged</b>{esc(why)}</div>
    <div class="lbl" style="margin-top:14px">CONTRIBUTING FACTORS</div>{kvs}
    <div style="font-size:10px;color:#5E7390;margin-top:10px">Advisory only · analyst review required</div>''')


def weather_card_body():
    weather = load_jamaica_weather(7)
    if weather.get("status") not in {"ok", "partial"} or not weather.get("parishes"):
        note("Live parish weather is temporarily unavailable. NASA POWER history remains on the Weather page.")
        if weather.get("errors"):
            st.caption(str(weather["errors"][0]))
        return

    parish_names = [p["parish"] for p in JAMAICA_PARISHES if p["parish"] in weather["parishes"]]
    if not parish_names:
        note("No parish weather locations were returned by the provider.")
        return
    parish = st.selectbox("Parish", parish_names, key="wx_parish", label_visibility="collapsed")
    record = weather["parishes"][parish]
    current = record.get("current", {})

    def val(key, digits=0, suffix=""):
        value = current.get(key)
        try:
            return f"{float(value):.{digits}f}{suffix}" if value is not None else "—"
        except (TypeError, ValueError):
            return "—"

    hourly = record.get("hourly", {})
    rain24 = None
    if hourly.get("precipitation"):
        try:
            h_start, h_end = next_24_hour_slice(hourly, current)
            rain24 = sum(float(x or 0) for x in hourly["precipitation"][h_start:h_end])
        except (TypeError, ValueError):
            rain24 = None
    rain24_text = f"{rain24:.1f} mm" if rain24 is not None else "—"
    condition = record.get("current_description", "Conditions unavailable")
    code = current.get("weather_code")
    icon = "⛈️" if code in (95, 96, 99) else "🌧️" if code in (61, 63, 65, 80, 81, 82) else "🌦️" if code in (51, 53, 55, 2, 3) else "☀️"
    st.markdown(H(f'''<div class="wx"><div><div class="t">{val("temperature_2m", 0, "°C")}</div><div class="c">{esc(condition)}</div></div>
    <div style="font-size:42px">{icon}</div></div>
    <div style="border-top:1px solid #1A2A41;margin-top:12px;padding-top:8px">
    <div class="kv"><span>Rain now</span><span style="color:#4CC9E0;font-weight:700">{val("precipitation", 1, " mm")}</span></div>
    <div class="kv"><span>Next 24h forecast rain</span><span style="font-weight:700">{rain24_text}</span></div>
    <div class="kv"><span>Wind / gust</span><span>{val("wind_speed_10m", 0, " km/h")} / {val("wind_gusts_10m", 0, " km/h")}</span></div>
    <div class="kv"><span>Humidity</span><span>{val("relative_humidity_2m", 0, "%")}</span></div></div>
    <div style="font-size:10px;color:#5E7390;margin-top:6px">Open-Meteo model-based current estimate · {esc(record.get("reference", parish))} reference point · fetched {esc(weather.get("fetched_at_jamaica", ""))} Jamaica time</div>''' ), unsafe_allow_html=True)
    st.caption("Not a live station sensor or a parish-wide average.")


def trends_body(window):
    if env.empty or "date" not in env:
        note("No environmental observations are stored yet.")
        return
    agg = {}
    if "precipitation_mm_day" in env:
        agg["rain"] = ("precipitation_mm_day", "mean")
    if "wind_speed_m_s" in env:
        agg["wind"] = ("wind_speed_m_s", "mean")
    if not agg:
        note("No rainfall or wind columns available.")
        return
    full = env.dropna(subset=["date"]).groupby("date").agg(**agg).reset_index().sort_values("date")
    if "wind" in full:
        full["wind"] = full["wind"] * 3.6
    n = {"7d": 7, "30d": 30, "90d": 90}[window]
    d = full.tail(n)
    layers = []
    base = alt.Chart(d).encode(x=alt.X("date:T", axis=alt.Axis(title=None, labelColor="#7F93AA", grid=False, domain=False, tickColor="#1A2A41", format="%d %b")))
    if "rain" in d:
        layers.append(base.mark_bar(color="#2C6E92", opacity=.8, cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
            y=alt.Y("rain:Q", axis=alt.Axis(title=None, labelColor="#7F93AA", gridColor="#16253A", domain=False, tickColor="#1A2A41")),
            tooltip=[alt.Tooltip("date:T", format="%d %b %Y"), alt.Tooltip("rain:Q", title="Rainfall mm/day", format=".1f")]))
    if "wind" in d:
        layers.append(base.mark_line(color="#B79CF0", strokeWidth=2.2, interpolate="monotone", point=alt.OverlayMarkDef(color="#B79CF0", size=22)).encode(
            y=alt.Y("wind:Q", axis=alt.Axis(title=None, labelColor="#7F93AA", orient="right", grid=False, domain=False, tickColor="#1A2A41")),
            tooltip=[alt.Tooltip("date:T", format="%d %b %Y"), alt.Tooltip("wind:Q", title="Wind km/h", format=".1f")]))
    chart = alt.layer(*layers).resolve_scale(y="independent").properties(height=215, background="transparent").configure_view(stroke=None)
    st.altair_chart(chart, use_container_width=True)
    st.markdown('<div class="leg"><span><i style="background:#2C6E92"></i>Rainfall (mm/day)</span>'
                '<span><i style="background:#B79CF0"></i>Wind (km/h)</span></div>', unsafe_allow_html=True)
    if "rain" in full and len(full) >= 2 * n:
        cur, prev = full["rain"].tail(n).mean(), full["rain"].iloc[-2 * n:-n].mean()
        if prev and prev > 0:
            pct = (cur / prev - 1) * 100
            arrow, word = ("↗", "above") if pct >= 0 else ("↘", "below")
            st.caption(f"{arrow} Mean rainfall is {abs(pct):.0f}% {word} the previous {n}-day period")


def priority_html(limit=6):
    pr = fac.dropna(subset=["score100"]).sort_values("score100", ascending=False).head(limit)
    if pr.empty:
        return '<div class="note">No exposure assessments are available.</div>'
    rows = ""
    for i, (_, r) in enumerate(pr.iterrows(), 1):
        sc = r["score100"]
        c = STATUS_COLOR.get(str(r.get("operational_status")), GREY)
        rows += (f'<tr><td class="rk">{i:02d}</td><td><span class="nm">{esc(r.get("facility_name"))}</span>'
                 f'<small>{esc(r.get("sector"))} · {esc(r.get("parish"))}</small></td>'
                 f'<td style="color:{c}">● {esc(r.get("operational_status"))}</td>'
                 f'<td><b style="color:{score_color(sc)};font-size:14px">{sc:.0f}</b>'
                 f'<div class="bar"><i style="width:{min(sc, 100)}%;background:{score_color(sc)}"></i></div></td></tr>')
    return H(f'<table class="tbl"><tr><th>RANK</th><th>FACILITY</th><th>STATUS</th><th>EXPOSURE</th></tr>{rows}</table>')


def alerts_html(limit=5):
    if alerts.empty or not n_alerts:
        return '<div class="note">No advisories, warnings or critical alerts are currently generated.</div>'
    out = ""
    for _, r in alerts[alerts["priority"].isin(ACTIONABLE)].head(limit).iterrows():
        p = str(r.get("priority"))
        col = PRIORITY_COLOR.get(p, "#4CC9E0")
        title = str(r.get("alert_type") or "Advisory")
        subt = " · ".join(str(x) for x in (r.get("facility_name"), r.get("parish")) if pd.notna(x))
        out += (f'<div class="al"><div class="d" style="background:{col}"></div><div><div class="p" style="color:{col}">{esc(p.upper())}'
                f' · {esc(alert_family(title))}</div><div class="t">{esc(title[:70])}</div><div class="s">{esc(subt[:90])}</div></div></div>')
    return H(out)


# ---------------------------------------------------------------------
# REPORT CONTEXT (what goes into the PDF reports)
# ---------------------------------------------------------------------
def _data_notes():
    notes = []
    if obs_age_days is None:
        notes.append(("amber", "No facility environmental observations stored",
                      "Exposure figures are unavailable."))
    elif obs_age_days > MAXIMUM_OBSERVATION_AGE_DAYS:
        notes.append(("amber", f"Facility exposure data is {obs_age_days} days old",
                      f"Newest NASA POWER observation: {obs_latest:%d %b %Y}. Exposure scores and stored-data alerts reflect "
                      "that date, not today."))
    if forecast_summary["status"] != "ok":
        notes.append(("amber", "Live forecast unavailable",
                      "Forecast-based advisories were not refreshed. This is not an all-clear."))
    else:
        notes.append(("cyan", "Live forecast", forecast_summary["message"]))
    if official_summary["status"] != "ok":
        notes.append(("amber", "Official alert feed unavailable",
                      "Jamaica Met Service alerts could not be read. This is not an all-clear."))
    return notes


def _sitrep_ctx():
    rows = []
    if forecast_summary["status"] == "ok":
        for pname, prec in weather_live["parishes"].items():
            s = parish_forecast_summary(prec)
            hit = (forecast_alerts_df[forecast_alerts_df["parish"].astype(str) == pname]
                   if not forecast_alerts_df.empty else forecast_alerts_df)
            top = max(hit["priority"], key=lambda p: SEVERITY_ORDER.get(p, 0)) if len(hit) else "—"
            rows.append({"parish": pname, "rain_24h_mm": s["rain_24h_mm"], "max_gust_kmh": s["max_gust_kmh"],
                         "facilities_flagged": int(hit["ares_asset_id"].nunique()) if len(hit) else 0,
                         "highest_priority": top})
    parish_forecast = (pd.DataFrame(rows).sort_values(["facilities_flagged", "rain_24h_mm"], ascending=False)
                       if rows else pd.DataFrame())
    return {
        "generated_at": datetime.now(JM_TZ).strftime("%d %b %Y %H:%M UTC-5"),
        "data_notes": _data_notes(),
        "counts": {"total": len(fac), "operational": operational, "disrupted": disrupted, "unknown": unknown,
                   "elevated": elevated, "hi_alerts": hi_alerts},
        "official_alerts": (cap_status.get("alerts") or []) if official_summary["status"] == "ok" else None,
        "alerts": alerts[alerts["priority"].isin(ACTIONABLE)] if "priority" in alerts else alerts,
        "parish_forecast": parish_forecast,
        "disrupted": fac[fac["operational_status"].isin(["Degraded", "Offline"])],
        "top_exposure": fac.sort_values("score100", ascending=False, na_position="last").head(15),
    }


def _facility_ctx(facility_id):
    row = fac[fac["facility_id"] == facility_id].iloc[0]
    asset = row.get("ares_asset_id")
    int_rows = integrated[integrated["ares_asset_id"] == asset] if "ares_asset_id" in integrated else pd.DataFrame()
    ir = int_rows.iloc[0] if not int_rows.empty else {}
    vul_rows = vulnerability[vulnerability["facility_id"] == facility_id] if not vulnerability.empty else pd.DataFrame()
    vr = vul_rows.iloc[0] if not vul_rows.empty else {}

    try:
        managed = pd.DataFrame(get_managed_alerts())
        managed = managed[(managed["ares_asset_id"].astype(str) == str(asset)) & (managed["status"] != "Resolved")]
    except Exception:
        managed = pd.DataFrame()

    storms = pd.DataFrame()
    storm_path = Path("Data/processed/ares_storm_exposure_results.csv")
    if storm_path.exists():
        try:
            results = pd.read_csv(storm_path)
            results = results[results["ares_asset_id"].astype(str) == str(asset)]
            names = load_storm_events()[["storm_id", "storm_name", "season"]].drop_duplicates()
            results = results.merge(names, on="storm_id", how="left").sort_values("closest_approach_km")
            results["storm"] = results["storm_name"].fillna("Unnamed") + " (" + results["season"].astype(str) + ")"
            storms = results.rename(columns={"closest_approach_km": "closest_km", "wind_at_closest_approach_kt": "track_wind_kt",
                                             "track_points_within_50km": "points_50km"})
        except Exception:
            storms = pd.DataFrame()

    ai = None
    if st.session_state.get("ares_ai_result_asset_id") == asset and isinstance(st.session_state.get("ares_ai_result"), dict):
        _r = st.session_state["ares_ai_result"]
        ai = {"mode": _r.get("mode"), "provider": _r.get("provider"), "model": _r.get("model"),
              "assessment": _r.get("assessment") or {}, "generated_at": st.session_state.get("ares_ai_generated_at", "")}

    notes = _data_notes()
    if str(row.get("status_freshness")) in ("Ageing", "Stale"):
        notes.append(("amber", f"Recorded status is {row.get('status_freshness').lower()}",
                      f"Last recorded {fmt_cell(row.get('status_as_of'))}. Re-verify before relying on it."))
    return {
        "generated_at": datetime.now(JM_TZ).strftime("%d %b %Y %H:%M UTC-5"),
        "data_notes": notes,
        "facility": row.to_dict(),
        "exposure": {"combined_exposure": row.get("combined_exposure"), "main_driver": row.get("main_exposure_driver"),
                     "date": str(ir.get("date"))[:10] if len(int_rows) else None,
                     "rainfall_7day_mm": ir.get("rainfall_7day_mm") if len(int_rows) else None,
                     "wind_7day_max_m_s": ir.get("wind_7day_max_m_s") if len(int_rows) else None,
                     "explanation": ir.get("assessment_explanation") if len(int_rows) else None},
        "vulnerability": {"elevation_m": vr.get("elevation_m") if len(vul_rows) else None,
                          "drainage_condition": vr.get("drainage_condition") if len(vul_rows) else None,
                          "flood_history": vr.get("flood_history") if len(vul_rows) else None,
                          "evidence_status": vr.get("vulnerability_evidence_status") if len(vul_rows) else None,
                          "vulnerability_class": vr.get("vulnerability_class") if len(vul_rows) else None},
        "live": live_context_for(row.get("parish")),
        "alerts": managed,
        "storms": storms,
        "ai": ai,
    }


# A consistent copy of the database is taken once a day, the first time ARES runs that day.
if not st.session_state.get("ares_backup_checked"):
    st.session_state["ares_backup_checked"] = True
    try:
        ensure_daily_backup()
    except Exception:
        pass


# =====================================================================
# PAGES
# =====================================================================
if page == "Overview":
    page_header("National Intelligence Overview",
                "Environmental awareness. Infrastructure resilience.")
    feed_banners()
    avail = f"{operational / total * 100:.1f}% reported operational" if total else "No records"
    kpi_row([
        ("Facilities in register", total, f"Across {n_parishes} parishes · {unverified} coordinates unverified", "#4CC9E0", "building"),
        ("Operational", operational, avail, "#35D399", "grid"),
        ("Disrupted", disrupted, f"{degraded} degraded · {offline} offline", "#E9B44C", "warn"),
        ("Elevated exposure", elevated, f"{high_exp} high or very high", "#E9B44C", "warn"),
        ("Active alerts", f"{n_alerts:02d}", f"{hi_alerts} warning/critical · {n_info} information", "#F07178", "bell"),
    ])

    left, right = st.columns([2.45, 1], gap="medium")

    with left:
        box = card("map", "National intelligence map", right="")
        with box:
            mode, map_df = map_controls("ov")
            st_folium(build_map(map_df, mode), use_container_width=True, height=470, key="ares_overview_map", returned_objects=[])
            st.caption(f"{len(map_df)} of {total} candidate facilities · {mode} layer · markers show reported status or screening "
                       "results, not verified live telemetry.")

        c1, c2 = st.columns([1, 1.5], gap="medium")
        with c1:
            box = card("weather", "Parish weather", "Model-based current conditions · Jamaica-wide coverage")
            with box:
                weather_card_body()
        with c2:
            box = card("trends", "Historical environmental trends", "NASA POWER · facility-linked grid cells")
            with box:
                window = st.segmented_control("Window", ["7d", "30d", "90d"], default="30d", key="tr_win",
                                              label_visibility="collapsed") or "30d"
                trends_body(window)

        c3, c4 = st.columns([1.5, 1], gap="medium")
        with c3:
            box = card("priority", "Priority facilities", "Ranked by environmental exposure · not failure probability")
            box.markdown(priority_html(), unsafe_allow_html=True)
        with c4:
            box = card("alerts", "Recent alerts", "Generated advisories · analyst review required", right=f"{n_alerts:02d} active")
            box.markdown(alerts_html(), unsafe_allow_html=True)

    with right:
        box = card("facility", "Facility intelligence", "Select a facility to inspect")
        with box:
            if ranked_ids:
                names = dict(zip(fac["facility_id"], fac["facility_name"]))
                fid = st.selectbox("Facility", ranked_ids, format_func=lambda i: str(names.get(i, i)),
                                   key="fi_sel", label_visibility="collapsed")
                st.markdown(facility_panel_html(fid), unsafe_allow_html=True)
            else:
                note("No facilities in the register.")

        st.session_state.setdefault("ov_rain", st.session_state.sim_rain)
        st.session_state.setdefault("ov_wind", st.session_state.sim_wind)
        box = card("scn", "Scenario simulation", right='<span class="tag" style="margin:0">SANDBOX</span>')
        with box:
            st.segmented_control("Preset", ["Moderate", "Severe"], key="scn_preset", on_change=apply_preset,
                                 label_visibility="collapsed")
            rain = st.slider("Rainfall intensity (mm/h)", 0, 100, key="ov_rain")
            wind = st.slider("Sustained wind (km/h)", 0, 180, key="ov_wind")
            st.button("Run scenario  →", key="btn_run_ov", on_click=open_simulation)
            rb = "High" if rain >= 25 else "Moderate" if rain >= 10 else "Low"
            wb = "High" if wind >= 60 else "Moderate" if wind >= 30 else "Low"
            st.markdown(H(f'''<div class="kv"><span>INPUT BANDS</span><span style="color:#E9B44C">Rain {rb} · Wind {wb}</span></div>
            <div style="font-size:10px;color:#5E7390">No impact is projected: ARES has no validated scenario model yet.</div>'''),
                        unsafe_allow_html=True)

elif page == "Intelligence Map":
    page_header("Intelligence Map", "Geospatial view of candidate critical infrastructure.")
    box = card("bigmap", "National intelligence map", right="")
    with box:
        mode, data = map_controls("im")
        st_folium(build_map(data, mode, big=True), use_container_width=True, height=620, key="ares_full_map", returned_objects=[])
        st.caption(f"{len(data)} candidate records shown · {mode} layer. Facility inventory coordinates are used; "
                   "environmental layers are not spatially interpolated.")
    box = card("maptable", "Facility records", f"{len(data)} filtered records · status age shown so old statuses are visible")
    box.markdown(html_table(
        data,
        columns=["facility_id", "facility_name", "sector", "parish", "operational_status", "status_freshness",
                 "status_as_of", "combined_exposure", "score100", "coordinate_confidence"],
        headers={"facility_id": "ID", "facility_name": "Facility", "operational_status": "Status",
                 "status_freshness": "Status age", "status_as_of": "Status as of",
                 "combined_exposure": "Exposure", "score100": "Score", "coordinate_confidence": "Coordinates"},
        limit=100, num_cols=("score100",)), unsafe_allow_html=True)
    with st.expander("All register columns"):
        show_df(data)

elif page == "Weather":
    page_header("Jamaica-wide Weather Intelligence",
                "Current model-based conditions and forecasts for all 14 parishes, with historical context kept separate.")

    weather = load_jamaica_weather(7)
    if weather.get("status") not in {"ok", "partial"} or not weather.get("parishes"):
        st.warning("Jamaica-wide live weather could not be loaded right now. The historical NASA POWER archive below remains available.")
        if weather.get("errors"):
            st.caption(f"Provider response: {weather['errors'][0]}")
        if st.button("Retry weather data", key="weather_retry"):
            clear_weather_cache()
            load_jamaica_weather.clear()
            st.rerun()
    else:
        parish_records = weather["parishes"]
        summary_rows = []
        all_temps, all_winds, all_gusts, rain24_values = [], [], [], []
        for parish_name, record in parish_records.items():
            current = record.get("current", {})
            hourly = record.get("hourly", {})
            daily = record.get("daily", {})
            try:
                temp = float(current["temperature_2m"])
                all_temps.append(temp)
            except (KeyError, TypeError, ValueError):
                temp = None
            try:
                wind = float(current["wind_speed_10m"])
                all_winds.append(wind)
            except (KeyError, TypeError, ValueError):
                wind = None
            try:
                gust = float(current["wind_gusts_10m"])
                all_gusts.append(gust)
            except (KeyError, TypeError, ValueError):
                gust = None
            rain24 = None
            try:
                h_start, h_end = next_24_hour_slice(hourly, current)
                rain24 = sum(float(x or 0) for x in hourly.get("precipitation", [])[h_start:h_end])
                rain24_values.append((rain24, parish_name))
            except (TypeError, ValueError):
                pass
            forecast_rain = None
            try:
                forecast_rain = max(float(x or 0) for x in daily.get("precipitation_sum", []))
            except (TypeError, ValueError):
                pass
            summary_rows.append({
                "Parish": parish_name,
                "Reference town": record.get("reference", ""),
                "Condition": record.get("current_description", "Unavailable"),
                "Temperature °C": temp,
                "Rain now mm": current.get("precipitation"),
                "Forecast rain next 24h mm": rain24,
                "Forecast max daily rain mm": forecast_rain,
                "Wind km/h": wind,
                "Gust km/h": gust,
                "Humidity %": current.get("relative_humidity_2m"),
            })

        temp_text = f"{min(all_temps):.1f}–{max(all_temps):.1f} °C" if all_temps else "Unavailable"
        wind_text = f"{max(all_winds):.0f} km/h" if all_winds else "Unavailable"
        gust_text = f"{max(all_gusts):.0f} km/h" if all_gusts else "Unavailable"
        wettest = max(rain24_values, default=(None, ""))
        wettest_text = f"{wettest[1]} · {wettest[0]:.1f} mm" if wettest[0] is not None else "Unavailable"
        kpi_row([
            ("Parishes returned", f"{weather.get('parish_count', 0)}/14", "Reference-town coverage", "#4CC9E0", "grid"),
            ("Temperature range", temp_text, "Current model estimate", "#4387F5", "grid"),
            ("Highest current wind", wind_text, f"Highest gust {gust_text}", "#E9B44C", "warn"),
            ("Highest forecast rain", wettest_text, "Next 24 hours · parish point", "#4CC9E0", "grid"),
        ])

        box = card("wx_live_national", "Parish conditions and forecast",
                   "All Jamaica parishes · values are at representative town locations")
        with box:
            st.markdown(html_table(
                pd.DataFrame(summary_rows).sort_values("Forecast rain next 24h mm", ascending=False, na_position="last"),
                limit=14, num_cols=("Temperature °C", "Rain now mm", "Forecast rain next 24h mm",
                                    "Forecast max daily rain mm", "Wind km/h", "Gust km/h", "Humidity %")),
                unsafe_allow_html=True)

        box = card("wx_fac_impact", "Facilities under live forecast advisories",
                   "Next 24 hours · screening thresholds, not official warnings")
        _fa_rows = []
        for _pname, _prec in parish_records.items():
            _s = parish_forecast_summary(_prec)
            _hit = forecast_alerts_df[forecast_alerts_df["parish"].astype(str) == _pname] if not forecast_alerts_df.empty else forecast_alerts_df
            _top = ""
            if len(_hit):
                _top = max(_hit["priority"], key=lambda p: SEVERITY_ORDER.get(p, 0))
            _fa_rows.append({"Parish": _pname, "Facilities flagged": int(_hit["ares_asset_id"].nunique()) if len(_hit) else 0,
                             "priority": _top or "—", "Rain next 24h (mm)": _s["rain_24h_mm"],
                             "Strongest gust (km/h)": _s["max_gust_kmh"]})
        _fa = pd.DataFrame(_fa_rows).sort_values(["Facilities flagged", "Rain next 24h (mm)"], ascending=False)
        if forecast_alerts_df.empty:
            box.markdown('<div class="note">No parish crosses an advisory threshold in the next 24 hours '
                         '(25 mm rain or 60 km/h gusts). This is a model forecast, not an all-clear.</div>', unsafe_allow_html=True)
        box.markdown(html_table(_fa, columns=["Parish", "Facilities flagged", "priority", "Rain next 24h (mm)", "Strongest gust (km/h)"],
                                headers={"priority": "Highest priority"},
                                num_cols=("Facilities flagged", "Rain next 24h (mm)", "Strongest gust (km/h)")),
                     unsafe_allow_html=True)

        box = card("wx_parish_map", "Jamaica parish weather map",
                   "Markers show the representative reference-town points, not parish boundaries")
        with box:
            weather_map = base_map([18.15, -77.35], 8)
            rain_by_parish = {r["Parish"]: r["Forecast rain next 24h mm"] for r in summary_rows}
            for parish_name, record in parish_records.items():
                current = record.get("current", {})
                lat, lon = record.get("latitude"), record.get("longitude")
                if lat is None or lon is None:
                    continue
                try:
                    temp = float(current.get("temperature_2m"))
                    temp_label = f"{temp:.1f} °C"
                except (TypeError, ValueError):
                    temp_label = "Temperature unavailable"
                try:
                    wind_label = f"{float(current.get('wind_speed_10m')):.0f} km/h"
                except (TypeError, ValueError):
                    wind_label = "Wind unavailable"
                popup_html = (f"<b>{esc(parish_name)}</b><br>{esc(record.get('reference', ''))}"
                              f"<br>{esc(record.get('current_description', ''))}"
                              f"<br>{esc(temp_label)}<br>Wind: {esc(wind_label)}")
                _rv = rain_by_parish.get(parish_name)
                _col = next(c for lim, c, _ in RAIN_BINS if (_rv if _rv is not None else 0) < lim)
                folium.CircleMarker(location=[lat, lon], radius=8, color=_col,
                                   fill=True, fill_color=_col, fill_opacity=0.9,
                                   tooltip=f"{parish_name} · {temp_label} · rain next 24h: {fmt_cell(_rv)} mm",
                                   popup=folium.Popup(popup_html, max_width=260)).add_to(weather_map)
            weather_map.get_root().html.add_child(folium.Element(legend_box(
                "Forecast rain, next 24 h", [(c, l) for _, c, l in RAIN_BINS])))
            st_folium(weather_map, use_container_width=True, height=430,
                      key="ares_weather_parish_map", returned_objects=[])

        available_parishes = [p["parish"] for p in JAMAICA_PARISHES if p["parish"] in parish_records]
        selected_parish = st.selectbox("Parish forecast", available_parishes, key="wx_forecast_parish")
        selected_record = parish_records[selected_parish]
        selected_daily = selected_record.get("daily", {})
        selected_hourly = selected_record.get("hourly", {})

        left, right = st.columns(2, gap="medium")
        with left:
            box = card("wx_daily_temp", f"{selected_parish} · 7-day temperature", "Daily maximum and minimum · °C")
            with box:
                daily_frame = pd.DataFrame({
                    "Date": selected_daily.get("time", []),
                    "Maximum °C": selected_daily.get("temperature_2m_max", []),
                    "Minimum °C": selected_daily.get("temperature_2m_min", []),
                })
                if not daily_frame.empty:
                    daily_frame["Date"] = pd.to_datetime(daily_frame["Date"], errors="coerce")
                    themed_line(daily_frame, "Date", ["Maximum °C", "Minimum °C"], colors=["#F07178", "#4CC9E0"], y_title="°C")
                else:
                    st.info("Daily temperature forecast is unavailable.")
        with right:
            box = card("wx_daily_rain", f"{selected_parish} · 7-day rainfall", "Forecast daily total · mm")
            with box:
                rain_frame = pd.DataFrame({
                    "Date": selected_daily.get("time", []),
                    "Rainfall mm": selected_daily.get("precipitation_sum", []),
                    "Rain probability %": selected_daily.get("precipitation_probability_max", []),
                })
                if not rain_frame.empty:
                    rain_frame["Date"] = pd.to_datetime(rain_frame["Date"], errors="coerce")
                    themed_bar(rain_frame.rename(columns={"Rainfall mm": "rain"}), "Date", "rain", y_title="mm", tooltip_title="Rainfall mm")
                    st.markdown(html_table(rain_frame, limit=8, num_cols=("Rainfall mm", "Rain probability %")), unsafe_allow_html=True)
                else:
                    st.info("Daily rainfall forecast is unavailable.")

        box = card("wx_hourly", f"{selected_parish} · next 24 hours", "Hourly model forecast")
        with box:
            h_start, h_end = next_24_hour_slice(selected_hourly, selected_record.get("current", {}))
            hourly_times = selected_hourly.get("time", [])[h_start:h_end]
            hourly_frame = pd.DataFrame({
                "Local time": hourly_times,
                "Temperature °C": selected_hourly.get("temperature_2m", [])[h_start:h_end],
                "Rain probability %": selected_hourly.get("precipitation_probability", [])[h_start:h_end],
                "Rain mm": selected_hourly.get("precipitation", [])[h_start:h_end],
                "Wind km/h": selected_hourly.get("wind_speed_10m", [])[h_start:h_end],
                "Gust km/h": selected_hourly.get("wind_gusts_10m", [])[h_start:h_end],
                "Condition": [weather_description(x) for x in selected_hourly.get("weather_code", [])[h_start:h_end]],
            })
            if not hourly_frame.empty:
                st.markdown(html_table(hourly_frame, limit=24, num_cols=("Temperature °C", "Rain probability %", "Rain mm", "Wind km/h", "Gust km/h")),
                            unsafe_allow_html=True)
            else:
                st.info("Hourly forecast is unavailable.")

        st.caption(f"{weather.get('provider')} · {weather.get('attribution')} · Updated {weather.get('fetched_at_jamaica')} Jamaica time.")
        st.caption(weather.get("limitations", ""))
        if weather.get("errors"):
            st.warning("Some parish locations did not return weather data: " + "; ".join(weather["errors"]))

    # Official CAP warnings are displayed separately from forecast model output.
    alert_status = official_alerts_status()
    box = card("wx_official_alerts", "Official severe weather alerts", "Jamaica Meteorological Service SmartAlert · CAP feed")
    with box:
        if alert_status.get("status") == "ok":
            if alert_status.get("alerts"):
                st.warning(alert_status.get("message", "Official alerts are active."))
                for idx, alert in enumerate(alert_status["alerts"]):
                    title = alert.get("headline") or alert.get("event") or "Official weather alert"
                    severity = alert.get("severity", "Unknown")
                    area_text = ", ".join(alert.get("areas") or []) or "Affected area not specified in feed"
                    with st.expander(f"{severity.upper()} · {title} · {area_text}", expanded=(idx == 0)):
                        st.markdown(f"**Event:** {esc(alert.get('event', 'Weather alert'))}")
                        st.markdown(f"**Severity / urgency / certainty:** {esc(severity)} / {esc(alert.get('urgency', 'Unknown'))} / {esc(alert.get('certainty', 'Unknown'))}")
                        if alert.get("description"):
                            st.write(alert["description"])
                        if alert.get("instruction"):
                            st.markdown("**Official instructions**")
                            st.write(alert["instruction"])
                        if alert.get("onset") or alert.get("expires"):
                            st.caption(f"Onset: {alert.get('onset') or 'Not specified'} · Expires: {alert.get('expires') or 'Not specified'}")
                        if alert.get("web"):
                            st.markdown(f"[Official alert details]({alert['web']})")
            else:
                st.success(alert_status.get("message", "No active CAP alerts returned."))
        else:
            st.warning(alert_status.get("message", "Official alert feed unavailable. Check SmartAlert directly."))
        st.caption(f"Feed checked: {alert_status.get('fetched_at_utc', 'time unavailable')} · {alert_status.get('attribution', '')}")
        st.markdown("[Open Jamaica Met Service SmartAlert](https://alert.metservice.gov.jm/) · [ODPEM](https://www.odpem.org.jm/)")
        if st.button("Refresh official alerts", key="wx_refresh_alerts"):
            clear_weather_cache()
            load_jamaica_weather.clear()
            load_parish_weather_history.clear()
            st.rerun()

    # Parish-specific historical reanalysis context. This is additional to, not a replacement for, NASA POWER.
    box = card("wx_era5_history", "Parish historical weather context", "ERA5 daily reanalysis · not station observations")
    with box:
        hist_parish = st.selectbox("Historical parish", [p["parish"] for p in JAMAICA_PARISHES], key="wx_hist_parish")
        hist_left, hist_right = st.columns(2)
        default_end = datetime.now(JM_TZ).date() - timedelta(days=7)
        default_start = default_end - timedelta(days=29)
        hist_start = hist_left.date_input("Start date", value=default_start, key="wx_hist_start")
        hist_end = hist_right.date_input("End date", value=default_end, max_value=default_end, key="wx_hist_end")
        if hist_end >= hist_start and hist_end <= default_end:
            with st.spinner("Loading parish historical weather..."):
                try:
                    hist = load_parish_weather_history(hist_parish, hist_start.isoformat(), hist_end.isoformat())
                    hist_daily = hist.get("daily", {})
                    hist_frame = pd.DataFrame({
                        "Date": hist_daily.get("time", []),
                        "Mean °C": hist_daily.get("temperature_2m_mean", []),
                        "Maximum °C": hist_daily.get("temperature_2m_max", []),
                        "Minimum °C": hist_daily.get("temperature_2m_min", []),
                        "Rain mm": hist_daily.get("precipitation_sum", []),
                        "Maximum wind km/h": hist_daily.get("wind_speed_10m_max", []),
                    })
                    if not hist_frame.empty:
                        hist_frame["Date"] = pd.to_datetime(hist_frame["Date"], errors="coerce")
                        h1, h2 = st.columns(2)
                        with h1:
                            themed_line(hist_frame, "Date", ["Mean °C", "Maximum °C", "Minimum °C"], colors=["#4CC9E0", "#F07178", "#B79CF0"], y_title="°C")
                        with h2:
                            themed_bar(hist_frame.rename(columns={"Rain mm": "rain"}), "Date", "rain", y_title="mm", tooltip_title="Rain mm")
                        st.markdown(html_table(hist_frame, limit=40, num_cols=("Mean °C", "Maximum °C", "Minimum °C", "Rain mm", "Maximum wind km/h")),
                                    unsafe_allow_html=True)
                    else:
                        st.info("No historical daily records were returned for this range.")
                    st.caption(hist.get("provider", "") + " · " + hist.get("attribution", ""))
                    st.caption(hist.get("limitations", ""))
                except Exception as exc:
                    st.error(f"Could not load historical parish weather: {exc}")
        else:
            st.info("Choose a valid historical range ending at least 5 days before today.")

    # Preserve the existing NASA POWER archive and facility-linked indicators.
    section_header("NASA POWER Environmental Archive",
                   "Daily gridded observations linked to facility coordinates. This archive drives exposure scores and stored-data alerts.")

    box = card("nasa_update", "Update the archive",
               "Fetches the latest daily values for every facility. This can take a minute or two.")
    with box:
        if obs_age_days is None:
            _age_text = "No observations are stored yet."
        else:
            _age_text = (f"Newest stored observation: {obs_latest:%d %b %Y} ({obs_age_days} days ago). "
                         "NASA POWER normally trails real time by a few days.")
        st.markdown(f'<div class="note">{esc(_age_text)}</div>', unsafe_allow_html=True)
        if st.button("Update NASA POWER data now", key="btn_nasa_update"):
            try:
                with st.spinner("Contacting NASA POWER for each facility…"):
                    try:
                        backup_database("pre-nasa-update")
                    except Exception:
                        pass
                    st.session_state["nasa_update_result"] = run_environmental_update(max_age_hours=0)
                st.cache_data.clear()
                st.rerun()
            except Exception as exc:
                st.error(f"The update did not complete: {exc}")
        _res = st.session_state.get("nasa_update_result")
        if _res:
            st.success(f"Last update: {_res.get('updated_facilities', 0)} facilities, "
                       f"{_res.get('records_saved', 0)} observations saved.")
    if env.empty:
        st.warning("No NASA POWER environmental observations are stored yet.")
    else:
        latest = env["date"].max()
        kpi_row([
            ("Latest observation", latest.strftime("%d %b %Y") if pd.notna(latest) else "Unknown", "NASA POWER", "#4CC9E0", "grid"),
            ("Stored observations", f"{len(env):,}", "Rows in archive", "#4387F5", "building"),
            ("Facilities represented", env["facility_id"].nunique(), "With observations", "#35D399", "building"),
            ("Days in archive", env["date"].nunique(), "Unique dates", "#E9B44C", "grid"),
        ])
        numeric = [x for x in ["precipitation_mm_day", "temperature_c", "relative_humidity_percent", "wind_speed_m_s"] if x in env]
        labels = {"precipitation_mm_day": "Daily precipitation (mm)", "temperature_c": "Temperature (°C)",
                  "relative_humidity_percent": "Relative humidity (%)", "wind_speed_m_s": "Wind speed (m/s)"}
        box = card("wxtrend", "Environmental trend", "National mean across facility grid cells")
        with box:
            variable = st.selectbox("Environmental variable", numeric, format_func=lambda x: labels.get(x, x))
            trend = env.groupby("date")[variable].mean().reset_index().sort_values("date")
            themed_line(trend, "date", [variable], colors=["#4CC9E0"], y_title=labels.get(variable, variable))
        box = card("wxrecent", "Recent observations", "Latest 30 rows")
        with box:
            st.markdown(html_table(
                env.sort_values("date", ascending=False).head(30),
                columns=["facility_id", "date", "precipitation_mm_day", "temperature_c", "wind_speed_m_s",
                         "relative_humidity_percent", "data_source"],
                limit=30, num_cols=("precipitation_mm_day", "temperature_c", "wind_speed_m_s", "relative_humidity_percent")),
                unsafe_allow_html=True)
        note("NASA POWER is a gridded reanalysis/satellite-derived product with a publication delay and relatively coarse spatial "
             "resolution. Nearby facilities may share similar grid-cell estimates. Rolling thresholds are preliminary and require "
             "local calibration.")
    if not indicators.empty:
        box = card("wxind", "Latest facility environmental indicators", "Rolling rainfall and wind per facility")
        box.markdown(html_table(
            indicators,
            columns=["facility_id", "date", "rainfall_3day_mm", "rainfall_7day_mm", "wind_7day_max_m_s",
                     "rainfall_7day_class", "wind_7day_class"],
            limit=70, num_cols=("rainfall_3day_mm", "rainfall_7day_mm", "wind_7day_max_m_s")), unsafe_allow_html=True)
        with box.expander("All indicator columns"):
            show_df(indicators)



elif page == "Infrastructure":

    page_header(
        "Infrastructure Intelligence",
        "Facility inventory, operational status and evidence-driven status review."
    )

    sector = st.selectbox(
        "Infrastructure sector",
        ["All", "Electricity", "Water", "Telecommunications"]
    )

    data = fac if sector == "All" else fac[fac.sector == sector]
    n_known = int((data.operational_status != "Unknown").sum())
    n_aging = int(data["status_freshness"].isin(["Ageing", "Stale"]).sum()) if "status_freshness" in data else 0

    kpi_row([
        ("Facilities", len(data), sector if sector != "All" else "All sectors", "#4CC9E0", "building"),
        ("Operational", int((data.operational_status == "Operational").sum()), "Reported status", "#35D399", "grid"),
        ("Degraded / offline", int(data.operational_status.isin(["Degraded", "Offline"]).sum()), "Explicit records only", "#E9B44C", "warn"),
        ("Unknown status", int((data.operational_status == "Unknown").sum()), "Not assumed an outage", "#7F93AA", "warn"),
        ("Status ageing / stale", n_aging, f"Older than {STATUS_CURRENT_DAYS} days", "#F07178" if n_aging else "#35D399", "bell"),
    ])

    banner("cyan", "Status coverage",
           f"{n_known} of {len(data)} facilities in this view have a recorded status. A recorded status is only as current as its date: "
           f"it shows as Ageing after {STATUS_CURRENT_DAYS} days and Stale after {STATUS_STALE_DAYS}. "
           "Unknown means no evidence has been recorded; it is neither an outage nor confirmation the facility is working.")

    # ---------------------------------------------------------
    # EVIDENCE REVIEW
    # ---------------------------------------------------------

    box = card(
        "evidence_review",
        "Automated status evidence review",
        "Review source-derived proposals before they update the master asset register."
    )

    with box:
        try:
            with sqlite3.connect(ARES_DB) as con:
                con.row_factory = sqlite3.Row

                pending = con.execute("""
                    SELECT
                        p.*,
                        m.facility_name,
                        m.parish,
                        m.operational_status AS current_status,
                        COALESCE((
                            SELECT ax.match_confidence
                            FROM asset_id_crosswalk ax
                            WHERE ax.ares_asset_id = p.ares_asset_id
                              AND ax.source_asset_id = p.source_asset_id
                            ORDER BY CASE
                                WHEN lower(ax.match_confidence) IN ('confirmed','high') THEN 0
                                WHEN lower(ax.match_confidence) = 'medium' THEN 1
                                WHEN lower(ax.match_confidence) = 'provisional' THEN 2
                                ELSE 3
                            END
                            LIMIT 1
                        ), 'Unmapped') AS crosswalk_confidence,
                        COALESCE((
                            SELECT ax.match_method
                            FROM asset_id_crosswalk ax
                            WHERE ax.ares_asset_id = p.ares_asset_id
                              AND ax.source_asset_id = p.source_asset_id
                            LIMIT 1
                        ), 'No crosswalk record') AS crosswalk_method
                    FROM operational_status_proposals p
                    JOIN master_assets m
                      ON m.ares_asset_id = p.ares_asset_id
                    WHERE p.review_state = 'Pending'
                    ORDER BY p.proposal_id
                """).fetchall()

                history = con.execute("""
                    SELECT
                        p.proposal_id,
                        p.ares_asset_id,
                        m.facility_name,
                        p.proposed_status,
                        p.review_state,
                        p.reviewed_by,
                        p.reviewed_at_utc
                    FROM operational_status_proposals p
                    JOIN master_assets m
                      ON m.ares_asset_id = p.ares_asset_id
                    WHERE p.review_state != 'Pending'
                    ORDER BY p.reviewed_at_utc DESC
                    LIMIT 20
                """).fetchall()

            # Restrict proposals to the selected sector.
            if sector != "All" and "ares_asset_id" in data.columns:
                visible_asset_ids = set(
                    data["ares_asset_id"].dropna().astype(str)
                )
                pending = [
                    p for p in pending
                    if p["ares_asset_id"] in visible_asset_ids
                ]

            st.markdown(
                f'<div class="lbl">PENDING PROPOSALS</div>'
                f'<div class="kpi-v" style="margin:0 0 6px">{len(pending)}</div>',
                unsafe_allow_html=True,
            )

            if pending:
                proposal_options = {
                    f"#{p['proposal_id']} — {p['facility_name']} "
                    f"({p['proposed_status']})": p
                    for p in pending
                }

                selected_label = st.selectbox(
                    "Select a proposal to review",
                    list(proposal_options.keys()),
                    key="ares_proposal_selection"
                )

                proposal = proposal_options[selected_label]

                st.markdown('<div class="lbl">PROPOSAL EVIDENCE</div>', unsafe_allow_html=True)
                st.markdown(kv_block([
                    ("Asset", proposal["facility_name"]),
                    ("ARES asset ID", proposal["ares_asset_id"]),
                    ("Parish", proposal["parish"]),
                    ("Source asset ID", proposal["source_asset_id"]),
                    ("Source asset name", proposal["source_name"]),
                    ("Current master status", proposal["current_status"]),
                    ("Source-reported status", proposal["source_reported_status"]),
                    ("Proposed status", proposal["proposed_status"]),
                    ("Proposal match confidence", proposal["match_confidence"]),
                    ("Proposal match method", proposal["match_method"]),
                    ("Asset crosswalk confidence", proposal["crosswalk_confidence"]),
                    ("Asset crosswalk method", proposal["crosswalk_method"]),
                    ("Source document", proposal["source_document"]),
                    ("Document audit date", proposal["document_audit_date"]),
                ]), unsafe_allow_html=True)
                if proposal["review_notes"]:
                    note(f"<b>Review notes:</b> {esc(proposal['review_notes'])}")
                st.caption(
                    "The document audit date is not necessarily the date the "
                    "facility's operational status was last checked."
                )

                identity_confirmed = str(proposal["crosswalk_confidence"]).strip().lower() in {"confirmed", "high"}
                if identity_confirmed:
                    banner("green", "Identity check passed", "Asset identity mapping meets the approval threshold.")
                else:
                    banner("amber", "Approval blocked",
                           f"The ARES-to-source asset identity is {esc(proposal['crosswalk_confidence'])}. "
                           "Confirm the crosswalk first. You may still reject this proposal.")

                reviewer = st.text_input(
                    "Reviewer name or role",
                    key="ares_proposal_reviewer"
                )

                col1, col2 = st.columns(2)

                with col1:
                    approve_clicked = st.button(
                        "Approve proposal",
                        type="primary",
                        use_container_width=True,
                        key="approve_ares_proposal",
                        disabled=not identity_confirmed
                    )

                with col2:
                    reject_clicked = st.button(
                        "Reject proposal",
                        use_container_width=True,
                        key="reject_ares_proposal"
                    )

                if approve_clicked or reject_clicked:

                    if not reviewer.strip():
                        st.error("Enter a reviewer name or role first.")

                    else:
                        now = datetime.now(timezone.utc).isoformat(
                            timespec="seconds"
                        )

                        decision = (
                            "Approved" if approve_clicked else "Rejected"
                        )

                        try:
                            with sqlite3.connect(ARES_DB) as con:
                                con.execute("PRAGMA foreign_keys = ON")

                                # Only act if the proposal is still pending.
                                current = con.execute("""
                                    SELECT review_state
                                    FROM operational_status_proposals
                                    WHERE proposal_id = ?
                                """, (proposal["proposal_id"],)).fetchone()

                                if current is None or current[0] != "Pending":
                                    raise ValueError(
                                        "This proposal is no longer pending. Refresh the page."
                                    )

                                if approve_clicked:
                                    # Re-check identity mapping inside the write transaction;
                                    # never trust only the value displayed before the click.
                                    identity = con.execute("""
                                        SELECT match_confidence
                                        FROM asset_id_crosswalk
                                        WHERE ares_asset_id = ?
                                          AND source_asset_id = ?
                                        ORDER BY CASE
                                            WHEN lower(match_confidence) IN ('confirmed','high') THEN 0
                                            WHEN lower(match_confidence) = 'medium' THEN 1
                                            WHEN lower(match_confidence) = 'provisional' THEN 2
                                            ELSE 3
                                        END
                                        LIMIT 1
                                    """, (
                                        proposal["ares_asset_id"],
                                        proposal["source_asset_id"]
                                    )).fetchone()
                                    if identity is None or str(identity[0]).strip().lower() not in {"confirmed", "high"}:
                                        raise ValueError(
                                            "Approval blocked: asset identity crosswalk is not High or Confirmed."
                                        )

                                    source_label = (
                                        f"Source-reported: {proposal['source_document']} "
                                        f"| Dataset asset: {proposal['source_asset_id']} "
                                        f"| Reviewed by: {reviewer.strip()} "
                                        f"| Review time UTC: {now}"
                                    )

                                    con.execute("""
                                        UPDATE master_assets
                                        SET operational_status = ?,
                                            operational_status_source = ?,
                                            updated_at_utc = ?
                                        WHERE ares_asset_id = ?
                                    """, (
                                        proposal["proposed_status"],
                                        source_label,
                                        now,
                                        proposal["ares_asset_id"]
                                    ))

                                    record_status_history(
                                        con,
                                        proposal["ares_asset_id"],
                                        proposal["current_status"],
                                        proposal["proposed_status"],
                                        evidence_source=source_label,
                                        verified_date=None,
                                        changed_by=reviewer.strip(),
                                        method="Reviewed proposal",
                                    )

                                con.execute("""
                                    UPDATE operational_status_proposals
                                    SET review_state = ?,
                                        reviewed_by = ?,
                                        reviewed_at_utc = ?,
                                        updated_at_utc = ?
                                    WHERE proposal_id = ?
                                      AND review_state = 'Pending'
                                """, (
                                    decision,
                                    reviewer.strip(),
                                    now,
                                    now,
                                    proposal["proposal_id"]
                                ))

                            st.cache_data.clear()
                            st.session_state["ares_flash"] = f"Proposal {proposal['proposal_id']} {decision.lower()}."
                            st.rerun()

                        except Exception as exc:
                            st.error(f"Could not process proposal: {exc}")

            else:
                banner("green", "Queue clear", "There are no pending proposals for this sector.")

            if history:
                st.markdown('<div class="lbl" style="margin-top:14px">RECENT REVIEW DECISIONS</div>', unsafe_allow_html=True)
                st.markdown(html_table(
                    pd.DataFrame([dict(row) for row in history]),
                    columns=["proposal_id", "facility_name", "proposed_status", "review_state", "reviewed_by", "reviewed_at_utc"],
                    headers={"proposal_id": "ID", "facility_name": "Facility", "proposed_status": "Proposed",
                             "review_state": "Decision", "reviewed_by": "Reviewer", "reviewed_at_utc": "Reviewed (UTC)"},
                    limit=20), unsafe_allow_html=True)

        except Exception as exc:
            st.error(f"Could not load evidence proposals: {exc}")

    # ---------------------------------------------------------
    # MANUAL STATUS UPDATE
    # ---------------------------------------------------------

    box = card(
        "status_update",
        "Manual status update",
        "Record a status change with its supporting evidence. Every change is kept in the status history."
    )

    with box:
        facility_options = data["facility_id"].dropna().astype(str).tolist()

        if facility_options:
            with st.form("facility_status_form"):
                selected_id = st.selectbox(
                    "Facility",
                    facility_options,
                    format_func=lambda fid: (
                        f"{fid} — "
                        f"{data.loc[data.facility_id.astype(str) == fid, 'facility_name'].iloc[0]}"
                    )
                )

                new_status = st.selectbox(
                    "Operational status",
                    ["Select status…", "Unknown", "Operational", "Degraded", "Offline"]
                )

                evidence_source = st.text_input(
                    "Evidence source / review note",
                    placeholder="e.g. Operator report, dated inspection, official notice"
                )

                review_date = st.date_input(
                    "Evidence review date",
                    value=datetime.now(JM_TZ).date()
                )

                submitted = st.form_submit_button("Save status update")

                if submitted:
                    if new_status == "Select status…":
                        st.error("Choose the status to record. Nothing was changed.")
                    elif new_status != "Unknown" and not evidence_source.strip():
                        st.error(
                            "Provide an evidence source before recording this status."
                        )
                    else:
                        try:
                            update_facility_status(
                                selected_id,
                                new_status,
                                evidence_source.strip() or None,
                                review_date.isoformat()
                            )

                            st.cache_data.clear()
                            st.session_state["ares_flash"] = "Facility status saved and added to the status history."
                            st.rerun()

                        except Exception as exc:
                            st.error(f"Could not update facility status: {exc}")
        else:
            st.info("No facilities are available for this sector.")

    box = card("status_history", "Status history", "Every recorded change, newest first")
    try:
        _hist = get_status_history(15)
    except Exception as exc:
        _hist = pd.DataFrame()
        box.error(f"Could not load status history: {exc}")
    box.markdown(html_table(
        _hist,
        columns=["changed_at_utc", "facility_name", "previous_status", "new_status", "method", "changed_by", "evidence_source"],
        headers={"changed_at_utc": "Changed (UTC)", "facility_name": "Facility", "previous_status": "From",
                 "new_status": "To", "method": "Method", "changed_by": "By", "evidence_source": "Evidence"},
        limit=15, empty="No status changes have been recorded yet. Changes made from now on appear here."),
        unsafe_allow_html=True)

    # ---------------------------------------------------------
    # DRAINAGE EVIDENCE
    # ---------------------------------------------------------

    box = card(
        "drainage_entry",
        "Drainage evidence",
        "Unknown drainage is never scored as safe. Record a condition with its source so the vulnerability score can complete."
    )

    with box:
        try:
            _drain = load_facility_drainage()
            _with_source = int(_drain["drainage_source"].fillna("").astype(str).str.strip().ne("").sum()) if not _drain.empty else 0
        except Exception:
            _with_source = 0
        st.caption(f"Facilities with drainage evidence that names a source: {_with_source} of {len(fac)}.")

        _drain_ids = data["facility_id"].dropna().astype(str).tolist()
        if _drain_ids:
            with st.form("drainage_form"):
                drain_id = st.selectbox(
                    "Facility", _drain_ids, key="drain_fac",
                    format_func=lambda fid: (
                        f"{fid} — {data.loc[data.facility_id.astype(str) == fid, 'facility_name'].iloc[0]}"
                    )
                )
                dc1, dc2 = st.columns(2)
                drain_condition = dc1.selectbox("Drainage condition", ["Select condition…", "Unknown", "Good", "Fair", "Poor"])
                drain_confidence = dc2.selectbox("Confidence", ["Unverified", "Low", "Medium", "High"])
                drain_source = st.text_input(
                    "Evidence source",
                    placeholder="e.g. Site inspection report, operator drainage survey, dated photograph"
                )
                drain_notes = st.text_area("Notes (optional)")
                drain_submit = st.form_submit_button("Save drainage evidence")

                if drain_submit:
                    if drain_condition == "Select condition…":
                        st.error("Choose the drainage condition to record. Nothing was changed.")
                    elif drain_condition != "Unknown" and not drain_source.strip():
                        st.error("Name the evidence source before recording a drainage condition.")
                    else:
                        try:
                            update_facility_drainage(
                                drain_id, drain_condition,
                                drain_source.strip() or None,
                                drain_confidence, drain_notes.strip()
                            )
                            st.cache_data.clear()
                            st.session_state["ares_flash"] = "Drainage evidence saved."
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Could not save drainage evidence: {exc}")

    # ---------------------------------------------------------
    # ASSET REGISTER
    # ---------------------------------------------------------

    box = card("infra", "Asset register", f"{len(data)} candidate records")
    box.markdown(html_table(
        data,
        columns=["facility_id", "facility_name", "sector", "facility_type", "operator", "parish",
                 "operational_status", "status_freshness", "status_as_of", "criticality", "coordinate_confidence"],
        headers={"facility_id": "ID", "facility_name": "Facility", "facility_type": "Type",
                 "operational_status": "Status", "status_freshness": "Status age",
                 "status_as_of": "Status as of", "coordinate_confidence": "Coordinates"},
        limit=100), unsafe_allow_html=True)
    with box.expander("All register columns"):
        show_df(data)

    if not vulnerability.empty:
        _vuln = vulnerability if sector == "All" else vulnerability[vulnerability.sector == sector]
        box = card("vuln", "Vulnerability evidence assessment", "Missing evidence lowers completeness; it never lowers the risk")
        box.markdown(html_table(
            _vuln,
            columns=["facility_name", "sector", "elevation_m", "drainage_condition", "flood_history",
                     "vulnerability_evidence_status", "vulnerability_class"],
            headers={"facility_name": "Facility", "elevation_m": "Elevation (m)", "drainage_condition": "Drainage",
                     "flood_history": "Flood history", "vulnerability_evidence_status": "Evidence",
                     "vulnerability_class": "Vulnerability"},
            limit=100, num_cols=("elevation_m",)), unsafe_allow_html=True)
        with box.expander("All vulnerability columns"):
            show_df(_vuln)

    note(
        "Vulnerability scoring is incomplete when one or more required evidence "
        "components are missing. An unassessed facility is not assumed safe or "
        "resilient. Elevation is a terrain-model estimate, not a site survey. "
        "Operational status changes should be supported by dated evidence. "
        "Approved source-reported status is not equivalent to live verification."
    )


elif page == "AI Intelligence":
    page_header(
        "AI Intelligence Assessment",
        "Evidence-grounded facility analysis with automatic rule-based fallback when the AI service is unavailable."
    )

    st.markdown(
        '<div class="note">AI-generated analysis is advisory. It is not an official warning, '
        'a live forecast, an engineering inspection or confirmation of damage. '
        'Source-data coverage and limitations are shown with each assessment.</div>',
        unsafe_allow_html=True,
    )

    # The evidence service requires the authoritative ARES master asset ID.
    id_column = "ares_asset_id" if "ares_asset_id" in facilities.columns else None
    name_column = "facility_name" if "facility_name" in facilities.columns else None

    if id_column is None:
        st.error(
            "The facility register loaded by this application does not expose "
            "the required ares_asset_id field. AI assessment is paused rather "
            "than attempting an unsafe match using a legacy facility ID."
        )
    elif facilities.empty:
        st.warning("No facilities are available in the current facility register.")
    else:
        facility_options = facilities[
            facilities[id_column].notna()
        ].copy()

        facility_options[id_column] = facility_options[id_column].astype(str).str.strip()
        facility_options = facility_options[
            facility_options[id_column].str.startswith("ARES-", na=False)
        ].drop_duplicates(subset=[id_column])

        if facility_options.empty:
            st.warning(
                "No authoritative ARES asset IDs were found in the facility register. "
                "Check the master asset loader before running an assessment."
            )
        else:
            facility_options["_display"] = facility_options.apply(
                lambda row: (
                    f"{row[name_column]} · {row[id_column]}"
                    if name_column and pd.notna(row.get(name_column))
                    else str(row[id_column])
                ),
                axis=1,
            )
            display_to_id = dict(zip(
                facility_options["_display"],
                facility_options[id_column],
            ))

            selected_label = st.selectbox(
                "Select a facility",
                options=list(display_to_id.keys()),
                key="ai_facility_select",
            )
            selected_asset_id = display_to_id[selected_label]

            selected_row = facility_options[
                facility_options[id_column] == selected_asset_id
            ].iloc[0]

            _parish_txt = str(selected_row.get("parish")) if pd.notna(selected_row.get("parish")) else "Not recorded"
            _status_txt = str(selected_row.get("operational_status", "Unknown"))
            _age_txt = selected_row.get("status_freshness")
            kpi_row([
                ("ARES asset ID", selected_asset_id, "Authoritative master ID", "#4CC9E0", "target"),
                ("Parish", _parish_txt, "Facility location", "#4CC9E0", "building"),
                ("Reported status", _status_txt, f"Status age: {_age_txt if pd.notna(_age_txt) else '—'}",
                 STATUS_COLOR.get(_status_txt, GREY), "grid"),
            ])

            st.caption(
                "An assessment is generated only when you press the button. "
                "AI requests may take time or be unavailable; the rule-based "
                "evidence summary is used automatically if all configured AI models fail."
            )

            run_assessment = st.button(
                "Generate intelligence assessment",
                key="btn_run_ai_assessment",
                type="primary",
                use_container_width=True,
            )

            if run_assessment:
                try:
                    with st.spinner("Collecting facility evidence and generating assessment…"):
                        evidence_package = get_facility_ai_evidence(selected_asset_id)
                        if isinstance(evidence_package, dict):
                            evidence_package = {**evidence_package, **live_context_for(selected_row.get("parish"))}
                        result = generate_facility_intelligence(evidence_package)
                    st.session_state["ares_ai_evidence"] = evidence_package
                    st.session_state["ares_ai_generated_at"] = datetime.now(JM_TZ).strftime("%d %b %Y %H:%M UTC−5")
                    st.session_state["ares_ai_result"] = result
                    st.session_state["ares_ai_result_asset_id"] = selected_asset_id
                    st.session_state["ares_ai_result_error"] = None
                except Exception as exc:
                    st.session_state["ares_ai_result"] = None
                    st.session_state["ares_ai_result_asset_id"] = selected_asset_id
                    st.session_state["ares_ai_result_error"] = str(exc)

            result = st.session_state.get("ares_ai_result")
            result_asset_id = st.session_state.get("ares_ai_result_asset_id")
            result_error = st.session_state.get("ares_ai_result_error")

            if result_asset_id == selected_asset_id and result_error:
                st.error(
                    "ARES could not build an assessment for this facility. "
                    "Check that the AI and fallback modules are installed and "
                    "that the facility evidence can be read."
                )
                with st.expander("Technical detail"):
                    st.code(result_error)

            elif result_asset_id == selected_asset_id and isinstance(result, dict):
                assessment = result.get("assessment") or {}
                is_ai = result.get("mode") == "AI"

                st.divider()
                _stamp_ai = st.session_state.get("ares_ai_generated_at", "")
                if is_ai:
                    banner("green", "AI-generated assessment",
                           f"Provider: {esc(result.get('provider') or 'Configured provider')} · "
                           f"Model: {esc(result.get('model') or 'Model not reported')} · Generated {esc(_stamp_ai)}")
                else:
                    banner("amber", "Rule-based fallback assessment — AI service unavailable",
                           f"Generated from explicit evidence checks, not an AI interpretation · Generated {esc(_stamp_ai)}")

                summary = assessment.get("assessment_summary")
                if not summary:
                    summary = assessment.get("summary")
                if summary:
                    box = card("ai_summary", "Assessment summary")
                    with box:
                        st.write(str(summary))

                # AI and fallback engines use different field names and shapes.
                sections = [
                    ("evidence_observed", "Evidence observed"),
                    ("potential_threats", "Potential threats"),
                    ("operational_concerns", "Operational concerns"),
                    ("recommended_actions", "Recommended actions"),
                    ("missing_information", "Missing information"),
                    ("assessment_limitations", "Assessment limitations"),
                ]

                for field, heading in sections:
                    items = assessment.get(field)
                    if not items:
                        continue
                    box = card(f"ai_{field}", heading)
                    with box:
                        if isinstance(items, (str, dict)):
                            items = [items]
                        if isinstance(items, list):
                            for item in items:
                                if isinstance(item, dict):
                                    category = item.get("category")
                                    finding = item.get("finding")
                                    if category and finding:
                                        st.markdown(f"**{category}:** {finding}")
                                    else:
                                        st.write(
                                            " · ".join(
                                                f"{key}: {value}"
                                                for key, value in item.items()
                                            )
                                        )
                                else:
                                    st.markdown(f"- {item}")

                confidence = assessment.get("confidence")
                confidence_explanation = assessment.get("confidence_explanation")
                if confidence or confidence_explanation:
                    box = card("ai_confidence", "Confidence and evidence quality")
                    with box:
                        if confidence:
                            st.markdown(f"**Confidence:** {confidence}")
                        if confidence_explanation:
                            st.write(confidence_explanation)

                if not is_ai and result.get("fallback_reason"):
                    with st.expander("Why the rule-based fallback was used"):
                        st.write(result["fallback_reason"])

                with st.expander("Evidence package used for this assessment"):
                    st.caption("Everything the assessment was given. Live forecast and official-alert context are labelled "
                               "as forecast or advisory information, never as observations.")
                    st.json(st.session_state.get("ares_ai_evidence", {}), expanded=False)

                download_payload = {
                    "facility_id": selected_asset_id,
                    "service_result": result,
                }
                st.download_button(
                    "Download assessment (JSON)",
                    data=json.dumps(
                        download_payload,
                        indent=2,
                        ensure_ascii=False,
                        default=str,
                    ).encode("utf-8"),
                    file_name=f"ares_assessment_{selected_asset_id}.json",
                    mime="application/json",
                    key="dl_ai_assessment",
                    use_container_width=True,
                )

    note(
        "ARES AI output is a decision-support interpretation of the evidence "
        "retrieved for the selected asset. Historical storm-track proximity does "
        "not establish past damage or future impact. Missing or unknown evidence "
        "must not be interpreted as a safe condition. Analysts must verify source "
        "records and consult official Jamaican warning authorities."
    )


elif page == "Risk Assessment":
    page_header("Risk Assessment",
                "Environmental exposure combined with infrastructure vulnerability evidence, with missing evidence kept explicit.")
    feed_banners(compact=True)

    n_fac = len(fac)
    n_scored = int(fac["combined_exposure"].notna().sum()) if "combined_exposure" in fac else 0
    vuln_ok = (int(vulnerability["vulnerability_evidence_status"].astype(str).str.startswith("Complete").sum())
               if not vulnerability.empty and "vulnerability_evidence_status" in vulnerability else 0)
    kpi_row([
        ("Facilities with exposure score", n_scored, f"of {n_fac} in register", "#4CC9E0", "building"),
        ("Elevated or higher", elevated, f"{high_exp} high or very high", "#E9B44C", "warn"),
        ("Vulnerability evidence complete", vuln_ok, f"{n_fac - vuln_ok} incomplete", "#F07178" if vuln_ok < n_fac else "#35D399", "grid"),
        ("Combined risk score", "Withheld", "Needs complete evidence and a validated method", "#7F93AA", "target"),
    ])

    banner("cyan", "How to read this page",
           "Exposure describes the weather a facility's location has recently experienced. Vulnerability describes how the facility "
           "and its site may respond. They are shown side by side and are not combined into one score, because the evidence is "
           "incomplete and ARES has no validated combination method yet. Missing evidence lowers completeness; it never lowers risk.")

    left, right = st.columns([1, 1], gap="medium")

    with left:
        box = card("risk_dist", "Exposure distribution", "Latest stored observations · screening bands, not probabilities")
        with box:
            _levels = ["Low", "Moderate", "Elevated", "High", "Very High"]
            _dist = pd.DataFrame({
                "Level": _levels,
                "Facilities": [int((fac["combined_exposure"] == lv).sum()) if "combined_exposure" in fac else 0 for lv in _levels],
            })
            _chart = alt.Chart(_dist).mark_bar(cornerRadiusTopRight=3, cornerRadiusBottomRight=3).encode(
                y=alt.Y("Level:N", sort=_levels, axis=alt.Axis(title=None, labelColor="#B7C5D5", domain=False, ticks=False)),
                x=alt.X("Facilities:Q", axis=_axis(title=None)),
                color=alt.Color("Level:N", legend=None,
                                scale=alt.Scale(domain=_levels, range=[RISK_COLOR[lv] for lv in _levels])),
                tooltip=["Level:N", "Facilities:Q"],
            ).properties(height=200)
            show_chart(_chart)

    with right:
        box = card("risk_cov", "Evidence coverage", "What the vulnerability score is built from")
        _comp = []
        for label, column in [("Elevation", "elevation_vulnerability_score"),
                              ("Drainage condition", "drainage_vulnerability_score"),
                              ("Flood history", "flood_history_vulnerability_score"),
                              ("Facility type sensitivity", "facility_type_vulnerability_score")]:
            have = int(vulnerability[column].notna().sum()) if (not vulnerability.empty and column in vulnerability) else 0
            _comp.append({"component": label, "recorded": have, "missing": n_fac - have,
                          "coverage": f"{have / n_fac * 100:.0f}%" if n_fac else "—"})
        box.markdown(html_table(pd.DataFrame(_comp), columns=["component", "recorded", "missing", "coverage"],
                                headers={"component": "Evidence component"}, num_cols=("recorded", "missing", "coverage")),
                     unsafe_allow_html=True)
        box.caption("Drainage can be recorded on the Infrastructure page. Unknown is kept unscored; it is never treated as Good or Poor.")

    _rank = fac.copy()
    if not vulnerability.empty:
        _rank = _rank.merge(
            vulnerability[["facility_id", "vulnerability_evidence_status", "vulnerability_class"]].drop_duplicates("facility_id"),
            on="facility_id", how="left")
    _rank = _rank.sort_values("score100", ascending=False, na_position="last")

    box = card("risk_rank", "Facility exposure ranking", "Highest environmental exposure first · not failure probability")
    box.markdown(html_table(
        _rank,
        columns=["facility_name", "sector", "parish", "combined_exposure", "score100", "main_exposure_driver",
                 "operational_status", "status_freshness", "vulnerability_evidence_status", "vulnerability_class"],
        headers={"facility_name": "Facility", "combined_exposure": "Exposure", "score100": "Score",
                 "main_exposure_driver": "Main driver", "operational_status": "Status",
                 "status_freshness": "Status age", "vulnerability_evidence_status": "Vulnerability evidence",
                 "vulnerability_class": "Vulnerability"},
        limit=100, num_cols=("score100",)), unsafe_allow_html=True)

    box = card("risk_why", "Why this facility has this assessment", "Pick a facility to see the evidence behind its result")
    with box:
        _names = dict(zip(_rank["facility_id"], _rank["facility_name"]))
        _pick = st.selectbox("Facility", list(_rank["facility_id"]), key="risk_fac",
                             format_func=lambda i: str(_names.get(i, i)), label_visibility="collapsed")
        _fac_row = _rank[_rank["facility_id"] == _pick].iloc[0]
        _int_row = integrated[integrated["ares_asset_id"] == _fac_row.get("ares_asset_id")] if "ares_asset_id" in integrated else pd.DataFrame()
        _facts = [("Exposure level", _fac_row.get("combined_exposure")), ("Main driver", _fac_row.get("main_exposure_driver")),
                  ("Operational status", _fac_row.get("operational_status")), ("Status age", _fac_row.get("status_freshness"))]
        if not _int_row.empty:
            _r0 = _int_row.iloc[0]
            _facts += [("Observation date", fmt_cell(_r0.get("date"))),
                       ("7-day rainfall (mm)", fmt_cell(_r0.get("rainfall_7day_mm"))),
                       ("7-day max wind (m/s)", fmt_cell(_r0.get("wind_7day_max_m_s"))),
                       ("Vulnerability evidence", _r0.get("vulnerability_evidence_status")),
                       ("Assessment status", _r0.get("integrated_assessment_status"))]
        st.markdown(kv_block(_facts), unsafe_allow_html=True)
        if not _int_row.empty and "assessment_explanation" in _int_row:
            st.markdown(f'<div class="why" style="margin-top:12px"><b>Explanation</b>{esc(_int_row.iloc[0]["assessment_explanation"])}</div>',
                        unsafe_allow_html=True)

    with st.expander("Full assessment data (all columns)"):
        if "integrated_assessment_status" in integrated:
            st.caption("Integrated assessment")
            show_df(integrated)
        if not exposure.empty:
            st.caption("Environmental exposure screening")
            show_df(exposure)
        if not vulnerability.empty:
            st.caption("Infrastructure vulnerability")
            show_df(vulnerability)

    note("These are preliminary research assessments, not validated probabilities of failure, engineering certifications or "
         "operational determinations. Exposure describes environmental conditions; it does not prove damage or service disruption.")

elif page == "Simulation Centre":
    page_header("Scenario Simulation",
                "Explore hypothetical rainfall and wind inputs against the facility register. Scenarios are not forecasts and do not predict impacts.")
    st.session_state.setdefault("sm_rain", st.session_state.sim_rain)
    st.session_state.setdefault("sm_wind", st.session_state.sim_wind)

    def reset_scenario():
        st.session_state.sm_rain = 20
        st.session_state.sm_wind = 70
        st.session_state.sim_rain = 20
        st.session_state.sim_wind = 70

    left, right = st.columns(2, gap="medium")
    with left:
        box = card("sim_in", "Scenario parameters", "Analyst-defined hypothetical conditions", right='<span class="tag" style="margin:0">SANDBOX</span>')
        with box:
            parish = st.selectbox("Area of interest", sorted(facilities["parish"].dropna().astype(str).unique()))
            rainfall = st.slider("Rainfall intensity (mm/h)", 0, 100, key="sm_rain")
            wind = st.slider("Sustained wind (km/h)", 0, 180, key="sm_wind")
            duration = st.select_slider("Scenario duration", options=[1, 3, 6, 12, 24], value=6, format_func=lambda x: f"{x} hours")
            st.button("Reset scenario", key="btn_reset_sim", on_click=reset_scenario)
            st.session_state.sim_rain, st.session_state.sim_wind = rainfall, wind

    area = fac[fac["parish"].astype(str) == parish]
    rain_total = rainfall * duration
    wind_ms = wind / 3.6
    r_score = rainfall_exposure_score(rain_total)
    w_score = wind_exposure_score(wind_ms)
    s_score = max(r_score, w_score)
    s_level = classify_exposure(s_score)
    s_driver = "Rainfall" if r_score >= w_score else "Wind"
    s_color = RISK_COLOR.get(s_level, GREY)
    baseline_elev = int(area["combined_exposure"].isin(["Elevated", "High", "Very High"]).sum()) if "combined_exposure" in area else 0

    with right:
        box = card("sim_out", "Scenario output", "Exposure screening for the hypothetical conditions · not a forecast")
        with box:
            st.markdown(H(f'''<div style="display:flex;gap:10px">
            <div class="sc" style="flex:1"><small>Facilities in parish</small><div class="n">{len(area)}</div></div>
            <div class="sc" style="flex:1"><small>Scenario exposure level</small><div class="n" style="color:{s_color};font-size:22px;padding-top:7px">{esc(s_level)}</div></div>
            <div class="sc" style="flex:1"><small>Main driver</small><div class="n" style="font-size:22px;padding-top:7px">{esc(s_driver)}</div></div></div>'''),
                        unsafe_allow_html=True)
            st.markdown(kv_block([
                ("Scenario rainfall total", f"{rain_total:,.0f} mm over {duration} h"),
                ("Sustained wind", f"{wind} km/h ({wind_ms:.1f} m/s)"),
                ("Facilities already at elevated exposure (latest data)", baseline_elev),
            ]), unsafe_allow_html=True)

    box = card("sim_tbl", f"Facilities in {parish}", "Scenario exposure beside recorded vulnerability evidence · the two are not combined")
    _area = area.copy()
    if not vulnerability.empty:
        _area = _area.merge(
            vulnerability[["facility_id", "elevation_m", "drainage_condition", "vulnerability_evidence_status"]].drop_duplicates("facility_id"),
            on="facility_id", how="left")
    _area["scenario_exposure"] = s_level
    _area["baseline_exposure"] = _area["combined_exposure"] if "combined_exposure" in _area else None
    box.markdown(html_table(
        _area,
        columns=["facility_name", "sector", "baseline_exposure", "scenario_exposure", "elevation_m",
                 "drainage_condition", "vulnerability_evidence_status"],
        headers={"facility_name": "Facility", "baseline_exposure": "Latest observed", "scenario_exposure": "Scenario",
                 "elevation_m": "Elevation (m)", "drainage_condition": "Drainage",
                 "vulnerability_evidence_status": "Vulnerability evidence"},
        limit=60, num_cols=("elevation_m",), empty="No facilities are recorded in this parish."), unsafe_allow_html=True)

    note("The scenario is scored with the same fixed bands ARES uses for observed seven-day rainfall and wind. Total rainfall is "
         "intensity multiplied by duration, so this shows the exposure level the conditions would represent, not what would happen "
         "to a facility. ARES does not model flooding, outages or damage, and will only quantify impacts once a documented, validated "
         "model and defensible input evidence exist.")

    section_header("Historical Storm Replay",
                   "Review recorded historical storm tracks and identify facilities with historical track exposure.")

    storm_results_path = Path("Data/processed/ares_storm_exposure_results.csv")

    if not storm_results_path.exists():
        banner("amber", "Historical storm exposure results not found", "Expected file: Data/processed/ares_storm_exposure_results.csv")
    else:
        storm_results = pd.read_csv(storm_results_path)
        storms = load_storm_events()
        if storms.empty:
            banner("amber", "No historical storm events", "The storm database returned no events.")
        else:
            storm_options = storms[["storm_id", "storm_name", "season"]].drop_duplicates()
            storm_options["display"] = (
                storm_options["storm_name"].fillna("Unnamed storm")
                + " (" + storm_options["season"].astype(str) + ") — " + storm_options["storm_id"]
            )
            selected_display = st.selectbox(
                "Select a historical storm", storm_options["display"].tolist(), key="historical_replay_storm")
            selected_storm_id = storm_options.loc[storm_options["display"] == selected_display, "storm_id"].iloc[0]

            storm_exposure = storm_results[storm_results["storm_id"] == selected_storm_id].copy()
            track = load_storm_track_points(selected_storm_id)

            if storm_exposure.empty:
                banner("amber", "No facility records for this storm", "No exposure results exist for the selected storm.")
            else:
                exposed = storm_exposure[storm_exposure["track_points_within_50km"].fillna(0) > 0].copy()
                close_100 = storm_exposure[storm_exposure["track_points_within_100km"].fillna(0) > 0].copy()

                kpi_row([
                    ("Facilities assessed", len(storm_exposure), "Against the recorded track", "#4CC9E0", "building"),
                    ("Within 50 km of track", len(exposed), "At least one track point", "#F07178", "warn"),
                    ("Within 100 km of track", len(close_100), "At least one track point", "#E9B44C", "warn"),
                ])
                st.caption("These are track-proximity screening results, not confirmed facility damage or measured facility-level wind conditions.")

                box = card("storm_tbl", "Closest historical approaches", "Sorted by closest approach to the recorded track")
                box.markdown(html_table(
                    storm_exposure.sort_values("closest_approach_km"),
                    columns=["facility_name", "sector", "parish", "closest_approach_km", "closest_approach_time_utc",
                             "wind_at_closest_approach_kt", "track_points_within_50km", "max_wind_within_50km_kt"],
                    headers={"facility_name": "Facility", "closest_approach_km": "Closest (km)",
                             "closest_approach_time_utc": "Closest approach (UTC)",
                             "wind_at_closest_approach_kt": "Track wind (kt)",
                             "track_points_within_50km": "Points ≤ 50 km", "max_wind_within_50km_kt": "Max track wind ≤ 50 km (kt)"},
                    limit=40, num_cols=("closest_approach_km", "wind_at_closest_approach_kt",
                                        "track_points_within_50km", "max_wind_within_50km_kt")), unsafe_allow_html=True)

                box = card("storm_map", "Recorded storm track and facility locations", "Use the slider to step through the track")
                with box:
                    if track.empty:
                        st.warning("No track points were found for this storm.")
                    else:
                        track_map = track.copy()
                        track_map["latitude"] = pd.to_numeric(track_map["latitude"], errors="coerce")
                        track_map["longitude"] = pd.to_numeric(track_map["longitude"], errors="coerce")
                        track_map = track_map.dropna(subset=["latitude", "longitude"])
                        track_map["observation_time_utc"] = pd.to_datetime(track_map["observation_time_utc"], errors="coerce", utc=True)
                        track_map = track_map.sort_values("observation_time_utc").reset_index(drop=True)

                        if track_map.empty:
                            st.warning("The storm has no usable track coordinates.")
                        else:
                            replay_map = base_map([track_map["latitude"].mean(), track_map["longitude"].mean()], 5)

                            if len(track_map) > 1:
                                replay_index = st.slider(
                                    "Storm timeline — observation point", min_value=0, max_value=len(track_map) - 1,
                                    value=len(track_map) - 1, key=f"storm_replay_index_{selected_storm_id}")
                            else:
                                replay_index = 0

                            current_point = track_map.iloc[replay_index]
                            observation_time = current_point["observation_time_utc"]
                            wind_kt = current_point.get("maximum_sustained_wind_kt")
                            time_text = (observation_time.strftime("%Y-%m-%d %H:%M UTC")
                                         if pd.notna(observation_time) else "Time unavailable")
                            wind_text = f"{float(wind_kt):.0f} kt" if pd.notna(wind_kt) else "Not recorded"
                            st.caption(f"Observation {replay_index + 1} of {len(track_map)} · {time_text} · Recorded track wind: {wind_text}")

                            visible_track = list(zip(track_map["latitude"], track_map["longitude"]))[:replay_index + 1]
                            if len(visible_track) >= 2:
                                folium.PolyLine(visible_track, color="#F07178", weight=3, tooltip="Historical storm track").add_to(replay_map)
                            folium.CircleMarker(
                                location=[current_point["latitude"], current_point["longitude"]], radius=9,
                                color="#D6455D", fill=True, fill_color="#F07178", fill_opacity=1,
                                tooltip=f"{time_text} | Wind: {wind_text}").add_to(replay_map)

                            facility_locations = facilities.copy()
                            facility_locations["latitude"] = pd.to_numeric(facility_locations["latitude"], errors="coerce")
                            facility_locations["longitude"] = pd.to_numeric(facility_locations["longitude"], errors="coerce")
                            facility_locations = facility_locations.dropna(subset=["latitude", "longitude"])
                            exposed_ids = set(exposed["ares_asset_id"].dropna().astype(str))

                            for _, facility in facility_locations.iterrows():
                                is_exposed = str(facility["ares_asset_id"]) in exposed_ids
                                folium.CircleMarker(
                                    location=[facility["latitude"], facility["longitude"]],
                                    radius=7 if is_exposed else 4,
                                    color="#F07178" if is_exposed else "#35D399",
                                    fill=True, fill_opacity=0.85,
                                    tooltip=str(facility["facility_name"]) + (
                                        " — within 50 km of track" if is_exposed else " — no track point within 50 km"),
                                ).add_to(replay_map)

                            replay_map.get_root().html.add_child(folium.Element(legend_box(
                                "Storm replay", [("#F07178", "Track / within 50 km"), ("#35D399", "No track point within 50 km")])))
                            st_folium(replay_map, use_container_width=True, height=550, key="historical_storm_replay_map", returned_objects=[])
                            st.caption("Red line and points: recorded storm track. Red facility markers: at least one recorded track "
                                       "point within 50 km. Green markers: none within 50 km.")

elif page == "Alerts":

    page_header(
        "Alerts & Advisories",
        "Weather-driven alerts, official warnings and operational advisories, with investigation and audit history."
    )

    feed_banners()

    if alert_sync.get("error"):
        banner("red", "Alert register could not be updated", esc(alert_sync["error"]))
    elif alert_sync.get("closed"):
        banner("cyan", "Alerts closed automatically",
               f"{alert_sync['closed']} untouched alert(s) were resolved because their condition is no longer present. "
               "Acknowledged or investigated alerts are never closed automatically.")

    if dq_counts:
        _parts = []
        if dq_counts.get("Environmental data-quality advisory"):
            _parts.append(f"{dq_counts['Environmental data-quality advisory']} facilities have exposure data older than the "
                          "freshness limit")
        if dq_counts.get("Infrastructure evidence advisory"):
            _parts.append(f"{dq_counts['Infrastructure evidence advisory']} facilities have incomplete vulnerability evidence")
        banner("cyan", "Data-quality notices", "; ".join(_parts) + ". These describe the data, not a hazard, so they are summarised here "
               "instead of being raised as one alert per facility.")

    if official_summary.get("unmatched"):
        _um = official_summary["unmatched"]
        banner("cyan", "Official alerts not matched to facilities",
               f"{len(_um)} official alert(s) name no land parish (for example offshore marine warnings: "
               + ", ".join(esc(u["event"]) for u in _um[:3])
               + "), so no facility alert was created. They are listed on the Weather page; check them manually.")

    managed_alerts = get_managed_alerts()

    if not managed_alerts:

        banner("green", "No alerts recorded", "No alert has been generated yet.")

    else:

        alert_df = pd.DataFrame(managed_alerts)
        alert_df["source"] = alert_df["alert_type"].map(alert_family)
        _parish_by_asset = dict(zip(fac["ares_asset_id"].astype(str), fac["parish"]))
        alert_df["parish"] = alert_df["ares_asset_id"].astype(str).map(_parish_by_asset)
        alert_df["assessment_date"] = alert_df["assessment_date"].astype(str).str[:10]

        open_df = alert_df[alert_df["status"] != "Resolved"]
        _official_value = official_summary["official_alert_count"] if official_summary["status"] == "ok" else "—"

        kpi_row([
            ("Open alerts", len(open_df), f"{len(alert_df) - len(open_df)} resolved", "#4CC9E0", "bell"),
            ("New", int((alert_df["status"] == "New").sum()), "Awaiting acknowledgement", "#E9B44C", "warn"),
            ("Under investigation", int((alert_df["status"] == "Under Investigation").sum()), "Being worked by an analyst", "#B79CF0", "search"),
            ("Warning / critical", int(open_df["priority"].isin(["Warning", "Critical"]).sum()), "Open alerts", "#F07178", "warn"),
            ("Official alerts", _official_value, "Jamaica Met Service CAP feed", "#35D399" if official_summary["status"] == "ok" else "#7F93AA", "bell"),
        ])

        box = card("alert_queue", "Alert queue", "Highest priority first")
        with box:
            fc1, fc2, fc3 = st.columns(3)
            selected_status = fc1.selectbox(
                "Status", ["Open", "All", "New", "Acknowledged", "Under Investigation", "Resolved"],
                key="ares_alert_status_filter")
            selected_priority = fc2.selectbox(
                "Priority", ["Advisory and above", "All", "Critical", "Warning", "Advisory", "Information"],
                key="ares_alert_priority_filter")
            selected_source = fc3.selectbox(
                "Source", ["All sources", "Official (Met Service)", "Live forecast", "Stored exposure data", "Operational status"],
                key="ares_alert_source_filter")

            shown = alert_df.copy()
            if selected_status == "Open":
                shown = shown[shown["status"] != "Resolved"]
            elif selected_status != "All":
                shown = shown[shown["status"] == selected_status]
            if selected_priority == "Advisory and above":
                shown = shown[shown["priority"].isin(ACTIONABLE)]
            elif selected_priority != "All":
                shown = shown[shown["priority"] == selected_priority]
            if selected_source != "All sources":
                shown = shown[shown["source"] == selected_source]
            shown = (shown.assign(_sev=shown["priority"].map(SEVERITY_ORDER).fillna(0))
                     .sort_values("_sev", ascending=False, kind="stable").drop(columns="_sev"))

            st.caption(f"Showing {len(shown)} of {len(alert_df)} managed alerts.")
            st.markdown(html_table(
                shown,
                columns=["priority", "status", "source", "alert_type", "facility_name", "parish", "assessment_date", "assigned_to"],
                headers={"alert_type": "Alert", "facility_name": "Facility", "assessment_date": "Date",
                         "assigned_to": "Assigned to"},
                limit=100, empty="No alerts match these filters."), unsafe_allow_html=True)

        box = card("alert_manage", "Manage selected alert", "Status, priority and assignment changes are logged")
        with box:
            if shown.empty:
                st.info("No alerts match the selected filters.")
            else:
                alert_options = {}
                for _, row in shown.head(200).iterrows():
                    label = (f"{row['priority']} | {row['facility_name']} | "
                             f"{row['alert_type']} | {row['status']} | #{row['alert_id']}")
                    alert_options[label] = row["alert_id"]

                selected_alert_label = st.selectbox(
                    "Select an alert",
                    list(alert_options.keys()),
                    key="ares_selected_managed_alert",
                )
                selected_alert_id = alert_options[selected_alert_label]
                selected_alert = next(
                    item for item in managed_alerts
                    if item["alert_id"] == selected_alert_id
                )

                st.markdown(kv_block([
                    ("Facility", selected_alert["facility_name"]),
                    ("Alert", selected_alert["alert_type"]),
                    ("Source", alert_family(selected_alert["alert_type"])),
                    ("Parish", _parish_by_asset.get(str(selected_alert.get("ares_asset_id")))),
                    ("Assessment date", str(selected_alert["assessment_date"])[:10]),
                    ("Status", selected_alert["status"]),
                    ("Priority", selected_alert["priority"]),
                    ("Assigned to", selected_alert.get("assigned_to")),
                ]), unsafe_allow_html=True)
                note(f"<b>Message:</b> {esc(selected_alert['message'])}<br><br>"
                     f"<b>Explanation:</b> {esc(selected_alert['explanation'])}")

                with st.form(key=f"ares_alert_update_{selected_alert_id}"):

                    st.markdown('<div class="lbl">UPDATE ALERT</div>', unsafe_allow_html=True)

                    status_options = ["New", "Acknowledged", "Under Investigation", "Resolved"]
                    priority_options = ["Information", "Advisory", "Warning", "Critical"]
                    current_status = selected_alert["status"]
                    current_priority = selected_alert["priority"]

                    new_status = st.selectbox(
                        "Alert status",
                        status_options,
                        index=(status_options.index(current_status) if current_status in status_options else 0),
                    )
                    new_priority = st.selectbox(
                        "Alert priority",
                        priority_options,
                        index=(priority_options.index(current_priority) if current_priority in priority_options else 0),
                    )
                    assigned_to = st.text_input(
                        "Assign to analyst or team",
                        value=selected_alert.get("assigned_to") or "",
                    )
                    investigation_notes = st.text_area(
                        "Investigation notes",
                        placeholder="Enter verification findings, actions taken or investigation updates...",
                    )

                    submitted = st.form_submit_button("Save alert updates")

                    if submitted:
                        try:
                            update_alert(
                                alert_id=selected_alert_id,
                                status=new_status,
                                assigned_to=assigned_to,
                                priority=new_priority,
                                notes=investigation_notes,
                                performed_by="ARES Analyst",
                            )
                            st.session_state["ares_flash"] = "Alert updated. The change is in the investigation history."
                            st.rerun()
                        except Exception as error:
                            st.error(f"Unable to update alert: {error}")

                st.markdown('<div class="lbl" style="margin-top:14px">INVESTIGATION HISTORY</div>', unsafe_allow_html=True)
                history = get_alert_history(selected_alert_id)
                st.markdown(html_table(
                    pd.DataFrame(history) if history else pd.DataFrame(),
                    columns=["created_at_utc", "action", "previous_value", "new_value", "notes", "performed_by"],
                    headers={"created_at_utc": "When (UTC)", "previous_value": "From", "new_value": "To",
                             "performed_by": "By"},
                    empty="No management history recorded yet."), unsafe_allow_html=True)

    box = card("alert_notify", "Notifications", "Email or webhook digest of new Warning and Critical alerts")
    with box:
        _ch = channel_status()
        if not _ch["any"]:
            banner("amber", "No notification channel is configured",
                   "Set ARES_SMTP_HOST, ARES_EMAIL_FROM and ARES_EMAIL_TO for email, and/or ARES_WEBHOOK_URL for Slack, Teams or "
                   "Discord, in the environment where ARES runs, then restart it. See Docs/monitoring.md.")
        else:
            _active = configured_channels()
            _waiting = {c: len(pending_notifications(c)) for c in _active}
            st.markdown(kv_block([
                ("Channels", " · ".join(f"{c} ({_ch['email_recipients']} recipients)" if c == "email" else c for c in _active)),
                ("Waiting to be sent", " · ".join(f"{c}: {n}" for c, n in _waiting.items())),
            ]), unsafe_allow_html=True)
        nb1, nb2 = st.columns(2)
        if nb1.button("Send pending notifications", key="btn_notify_send", disabled=not _ch["any"]):
            _res = send_pending()
            if _res["failed"]:
                st.session_state["ares_flash"] = ("red", "Some notifications failed",
                                                  "; ".join(f"{c}: {r}" for c, r in _res["failed"].items()))
            elif _res["sent"]:
                st.session_state["ares_flash"] = ("green", "Notifications sent", ", ".join(f"{n} alert(s) on {c}" for c, n in _res["sent"].items()))
            else:
                st.session_state["ares_flash"] = ("cyan", "Nothing to send", "No new Warning or Critical alerts are waiting.")
            st.rerun()
        if nb2.button("Send test message", key="btn_notify_test", disabled=not _ch["any"]):
            _res = send_test()
            if _res["failed"]:
                st.session_state["ares_flash"] = ("red", "Test failed", "; ".join(f"{c}: {r}" for c, r in _res["failed"].items()))
            else:
                st.session_state["ares_flash"] = ("green", "Test message sent", "Delivered on " + ", ".join(_res["sent"]) + ".")
            st.rerun()
        st.markdown('<div class="lbl" style="margin-top:12px">RECENT NOTIFICATIONS</div>', unsafe_allow_html=True)
        st.markdown(html_table(
            pd.DataFrame(get_notification_log(10)),
            columns=["created_at_utc", "channel", "status", "priority", "facility_name", "alert_type", "detail"],
            headers={"created_at_utc": "When (UTC)", "facility_name": "Facility", "alert_type": "Alert"},
            empty="Nothing has been sent yet."), unsafe_allow_html=True)
        st.caption("ARES only checks for new alerts while it is open. To raise and send alerts without the dashboard, schedule "
                   "`python ares_monitor.py` (see Docs/monitoring.md).")

    note(
        "Forecast alerts come from a model forecast at one representative town per parish and are screening advisories, "
        "not official warnings. Official alerts are shown as issued by the Jamaica Meteorological Service and matched to "
        "facilities by parish only. An environmental exposure advisory is not a confirmed incident. Operational alerts are "
        "generated only from explicit Degraded or Offline records; Unknown status is not treated as an outage. "
        "Analyst verification is required before operational decisions."
    )

elif page == "Reports":
    page_header("Reports & Data Exports", "Printable reports and current platform datasets for analyst review and further validation.")
    box = card("rep_pdf", "Printable reports (PDF)", "Briefing-ready documents with sources, data age and limitations")
    with box:
        st.markdown('<div class="lbl">NATIONAL SITUATION REPORT</div>', unsafe_allow_html=True)
        st.caption("Alerts, official warnings, the 24-hour parish forecast, degraded or offline facilities and the highest exposure.")
        if st.button("Prepare situation report", key="btn_prep_sitrep"):
            with st.spinner("Building report…"):
                st.session_state["pdf_sitrep"] = build_situation_report(_sitrep_ctx())
        if st.session_state.get("pdf_sitrep"):
            st.download_button("Download situation report (PDF)", st.session_state["pdf_sitrep"],
                               f"ARES_situation_report_{datetime.now(JM_TZ):%Y%m%d_%H%M}.pdf", "application/pdf", key="dl_sitrep")

        st.markdown('<div class="lbl" style="margin-top:16px">FACILITY REPORT</div>', unsafe_allow_html=True)
        st.caption("One facility: identity, recorded status and its age, exposure, vulnerability evidence, live context, open alerts, "
                   "storm proximity and, if you generated one this session, the AI assessment.")
        _fr_names = dict(zip(fac["facility_id"], fac["facility_name"]))
        _fr_pick = st.selectbox("Facility", list(fac["facility_id"]), key="rep_fac",
                                format_func=lambda i: str(_fr_names.get(i, i)))
        if st.button("Prepare facility report", key="btn_prep_facrep"):
            with st.spinner("Building report…"):
                st.session_state["pdf_facility"] = (_fr_pick, build_facility_report(_facility_ctx(_fr_pick)))
        _made = st.session_state.get("pdf_facility")
        if _made:
            st.download_button(f"Download facility report: {_fr_names.get(_made[0], _made[0])}", _made[1],
                               f"ARES_facility_{_made[0]}_{datetime.now(JM_TZ):%Y%m%d}.pdf", "application/pdf", key="dl_facrep")


    _stamp = datetime.now(JM_TZ).strftime("%d %b %Y %H:%M UTC−5")
    try:
        _managed_df = pd.DataFrame(get_managed_alerts())
    except Exception:
        _managed_df = pd.DataFrame()
    try:
        _status_log = get_status_history(500)
    except Exception:
        _status_log = pd.DataFrame()

    _elev = ["Elevated", "High", "Very High"]
    _parish_summary = (
        fac.groupby("parish").agg(
            facilities=("facility_id", "size"),
            operational=("operational_status", lambda s: int((s == "Operational").sum())),
            degraded=("operational_status", lambda s: int((s == "Degraded").sum())),
            offline=("operational_status", lambda s: int((s == "Offline").sum())),
            unknown=("operational_status", lambda s: int((s == "Unknown").sum())),
            elevated_or_higher=("combined_exposure", lambda s: int(s.isin(_elev).sum())),
        ).reset_index()
        if "parish" in fac and not fac.empty else pd.DataFrame()
    )

    exports = [
        ("national", "National inventory", fac, "ares_facility_register",
         ["facility_id", "facility_name", "sector", "parish", "operational_status", "status_freshness", "status_as_of", "combined_exposure"]),
        ("parish", "Parish summary", _parish_summary, "ares_parish_summary", None),
        ("integrated", "Integrated assessments", integrated, "ares_integrated_assessments",
         ["facility_name", "sector", "parish", "combined_exposure", "main_exposure_driver", "vulnerability_evidence_status", "integrated_assessment_status"]),
        ("env", "Environmental observations", env, "ares_environmental_observations",
         ["facility_id", "date", "precipitation_mm_day", "temperature_c", "wind_speed_m_s", "data_source"]),
        ("alerts", "Current generated alerts", alerts, "ares_alerts_current",
         ["priority", "alert_type", "facility_name", "parish", "assessment_date"]),
        ("managed", "Managed alert register", _managed_df, "ares_alert_register",
         ["priority", "status", "alert_type", "facility_name", "assessment_date", "assigned_to"]),
        ("status", "Operational status history", _status_log, "ares_status_history",
         ["changed_at_utc", "facility_name", "previous_status", "new_status", "method", "changed_by"]),
    ]

    for key, title, df, fname, preview_cols in exports:
        box = card(f"rep_{key}", title, f"{len(df):,} rows · generated {_stamp}")
        if df is None or len(df) == 0:
            box.markdown('<div class="note">Nothing to export yet.</div>', unsafe_allow_html=True)
            continue
        box.markdown(html_table(df, columns=preview_cols, limit=6), unsafe_allow_html=True)
        d1, d2 = box.columns(2)
        d1.download_button("Download CSV", df.to_csv(index=False).encode("utf-8"), f"{fname}.csv", "text/csv", key=f"dl_{key}_csv")
        d2.download_button("Download JSON", df.to_json(orient="records", date_format="iso", indent=2).encode("utf-8"),
                           f"{fname}.json", "application/json", key=f"dl_{key}_json")

    with st.expander("Methodology and limitations"):
        st.markdown(
            "**Stored exposure (NASA POWER).** Daily gridded, satellite- and model-derived values at each facility's coordinates, "
            "published with a delay. Seven-day accumulated rainfall and maximum seven-day wind are scored with fixed screening bands "
            "defined in `Modules/exposure_assessment.py`. These are not station measurements and the bands are not locally calibrated.\n\n"
            "**Live forecast (Open-Meteo).** Model forecast at one representative town per parish. A facility is flagged when the next "
            "24 hours reach 25 mm (Advisory) or 50 mm (Warning) of rain, or gusts of 60 km/h (Advisory) or 90 km/h (Warning). "
            "Forecast alerts never exceed Warning. Thresholds are screening assumptions set in `Modules/live_weather_alerts.py`.\n\n"
            "**Official alerts (Jamaica Meteorological Service).** The public CAP feed, shown as issued and matched to facilities by parish.\n\n"
            f"**Operational status.** Recorded from reviewed source documents or dated analyst evidence. A status shows as Ageing after "
            f"{STATUS_CURRENT_DAYS} days and Stale after {STATUS_STALE_DAYS} days. Unknown is neither an outage nor confirmation of service.\n\n"
            "**Vulnerability and risk.** Vulnerability is scored only from recorded evidence and is shown beside exposure. "
            "No combined risk score is produced until the evidence is complete and a method is validated.\n\n"
            "**Historical storms (HURDAT2).** Track proximity only; it does not show damage or local wind speed."
        )

    note("Exports retain the current evidence limitations and data labels. They are research outputs, not operationally verified "
         "situation reports.")

elif page == "System Health":
    page_header("System Health", "Data feeds, database, backups and configuration. Nothing secret is ever shown here.")

    _beats = get_heartbeats()
    _backups = list_backups()
    _db_mb = database_size_mb()
    _counts = table_counts()
    _monitor = _beats.get("monitor")
    try:
        _drain_df = load_facility_drainage()
        _drain_n = int(_drain_df["drainage_source"].fillna("").astype(str).str.strip().ne("").sum()) if not _drain_df.empty else 0
    except Exception:
        _drain_n = 0
    try:
        _open_alerts = sum(1 for a in get_managed_alerts() if a["status"] != "Resolved")
    except Exception:
        _open_alerts = None
    _n_aging = int(fac["status_freshness"].isin(["Ageing", "Stale"]).sum()) if "status_freshness" in fac else 0
    _n_known = int((fac["operational_status"] != "Unknown").sum())

    _rows = []

    def _chk(name, level, detail):
        _rows.append({"check": name, "health": level, "detail": detail})

    _chk("Database", "OK" if _db_mb is not None else "Problem",
         f"{_db_mb} MB · {len(_counts)} tables" if _db_mb is not None else "Database file not found")
    _chk("Coordinates", "OK" if unverified == 0 else "Attention",
         f"{unverified} of {total} facility coordinates are unverified. Exposure, parish and storm results depend on them.")
    if obs_age_days is None:
        _chk("Stored environmental data", "Problem", "No observations stored")
    else:
        _chk("Stored environmental data", "OK" if obs_age_days <= MAXIMUM_OBSERVATION_AGE_DAYS else "Attention",
             f"Newest observation {obs_latest:%d %b %Y} ({obs_age_days} days ago). Update it from the Weather page or the monitor.")
    _chk("Live forecast feed", "OK" if forecast_summary["status"] == "ok" else "Attention", forecast_summary["message"])
    _chk("Official alert feed", "OK" if official_summary["status"] == "ok" else "Attention", official_summary["message"])
    _chk("Operational status coverage", "OK" if _n_known == total and not _n_aging else "Attention",
         f"{_n_known} of {total} facilities have a recorded status; {_n_aging} are ageing or stale.")
    _chk("Drainage evidence", "OK" if _drain_n >= total else "Attention",
         f"{_drain_n} of {total} facilities have drainage evidence with a source. Vulnerability scores cannot complete without it.")
    if not _backups:
        _chk("Backups", "Attention", "No backup exists yet. One is created automatically each day ARES runs.")
    else:
        _chk("Backups", "OK" if _backups[0]["age_hours"] <= 48 else "Attention",
             f"Newest backup {_backups[0]['age_hours']:.0f} hours old · {len(_backups)} kept")
    _chk("Alert register", "Info", "Unavailable" if _open_alerts is None else f"{_open_alerts} open alerts")
    _notify_state = channel_status()
    _chk("Notifications", "OK" if _notify_state["any"] else "Info",
         ("Configured: " + ", ".join(configured_channels())) if _notify_state["any"] else "No channel configured (optional). See Docs/monitoring.md.")
    if _monitor is None:
        _chk("Monitor (ares_monitor.py)", "Info", "Has not run yet. Optional: schedule it to raise alerts when the dashboard is closed.")
    elif _monitor["status"] != "ok":
        _chk("Monitor (ares_monitor.py)", "Problem", f"Last run failed: {_monitor['detail']}")
    else:
        _age = _monitor["age_hours"]
        _chk("Monitor (ares_monitor.py)", "OK" if (_age is not None and _age <= 3) else "Attention",
             f"Last ran {_age:.1f} hours ago · {_monitor['detail']}" if _age is not None else "Last run time unreadable")
    _chk("AI assessments (Gemini)", "OK" if gemini_configured() else "Info",
         "API key is set" if gemini_configured() else "GEMINI_API_KEY is not set. The rule-based fallback is used instead.")

    _ok = sum(1 for r in _rows if r["health"] == "OK")
    _attn = sum(1 for r in _rows if r["health"] in ("Attention", "Problem"))
    _last_backup = f"{_backups[0]['age_hours']:.0f} h ago" if _backups else "None"
    _monitor_text = f"{_monitor['age_hours']:.1f} h ago" if (_monitor and _monitor["age_hours"] is not None) else "Never"
    kpi_row([
        ("Checks passing", f"{_ok} of {len(_rows)}", "Info items are optional", "#35D399", "grid"),
        ("Needs attention", _attn, "Attention or problem", "#F07178" if _attn else "#35D399", "warn"),
        ("Database", f"{_db_mb} MB" if _db_mb is not None else "—", f"{len(_counts)} tables", "#4CC9E0", "building"),
        ("Last backup", _last_backup, "Automatic daily", "#4CC9E0", "bell"),
        ("Monitor last ran", _monitor_text, "ares_monitor.py", "#B79CF0", "target"),
    ])

    box = card("health_checks", "Checks", "Green is fine; amber needs a look; grey is optional")
    box.markdown(html_table(pd.DataFrame(_rows), columns=["check", "health", "detail"],
                            headers={"check": "Check", "health": "Result", "detail": "Detail"}, truncate=140),
                 unsafe_allow_html=True)

    left, right = st.columns(2, gap="medium")
    with left:
        box = card("health_db", "Database", "Rows per table")
        with box:
            if st.button("Run integrity check", key="btn_integrity"):
                try:
                    st.session_state["ares_integrity"] = integrity_check()
                except Exception as exc:
                    st.session_state["ares_integrity"] = f"Could not run: {exc}"
            _integrity = st.session_state.get("ares_integrity")
            if _integrity is not None:
                if _integrity == "ok":
                    banner("green", "Integrity check passed", "SQLite reports no problems.")
                else:
                    banner("red", "Integrity check reported a problem", esc(_integrity))
            st.markdown(html_table(pd.DataFrame(_counts, columns=["table", "rows"]), columns=["table", "rows"],
                                   limit=40, num_cols=("rows",)), unsafe_allow_html=True)
    with right:
        box = card("health_backups", "Backups", "Taken with SQLite's own backup, safe while ARES is running")
        with box:
            if st.button("Back up now", key="btn_backup_now"):
                try:
                    _made = backup_database("manual")
                    st.session_state["ares_flash"] = ("green", "Backup created", _made.name)
                except Exception as exc:
                    st.session_state["ares_flash"] = ("red", "Backup failed", str(exc))
                st.rerun()
            st.markdown(html_table(pd.DataFrame(_backups), columns=["name", "size_mb", "created", "age_hours"],
                                   headers={"size_mb": "MB", "age_hours": "Hours old"}, limit=10, num_cols=("size_mb", "age_hours"),
                                   empty="No backups yet."), unsafe_allow_html=True)
            st.caption("To restore: close ARES, then copy a backup over Data/processed/ares_environmental.db.")

    box = card("health_env", "Environment", "Versions help when asking for support")
    _versions = package_versions()
    box.markdown(html_table(pd.DataFrame(list(_versions.items()), columns=["component", "version"]),
                            columns=["component", "version"], limit=20), unsafe_allow_html=True)

st.markdown('<div style="border-top:1px solid #1A2A41;margin-top:26px;padding-top:12px;color:#5E7390;font-size:10px;letter-spacing:.8px">'
            'ARES INTELLIGENCE · RESEARCH PROTOTYPE · JAMAICA · VERIFY SOURCE DATA BEFORE OPERATIONAL USE</div>',
            unsafe_allow_html=True)