import html
import json
import os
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
)

from Modules.data_loader import load_facilities, update_facility_status
from Modules.environmental_store import load_environmental_data
from Modules.environmental_indicators import get_latest_facility_indicators
from Modules.exposure_assessment import assess_facility_exposure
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

st.set_page_config(
    page_title="ARES Intelligence",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded",
)

JM_TZ = timezone(timedelta(hours=-5))  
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
         "AI Intelligence", "Simulation Centre", "Alerts", "Reports"]
NAV_ICONS = [":material/grid_view:", ":material/map:", ":material/cloud:", ":material/apartment:",
             ":material/warning:", ":material/psychology:", ":material/science:",
             ":material/notifications:", ":material/description:"]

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
    <div class="ph-r"><div><span class="feed">● RESEARCH BUILD</span><span class="ph-d">{now:%d %b %Y} · {now:%H:%M} EST</span></div>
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
# DATA
# ---------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def load_ares_data():
    facilities = load_facilities()
    integrated = add_assessment_explanations(assess_integrated_risk())
    alerts = generate_alerts(integrated)
    environmental = load_environmental_data()
    indicators = get_latest_facility_indicators(environmental)
    exposure = assess_facility_exposure()
    vulnerability = assess_infrastructure_vulnerability()
    return facilities, integrated, alerts, environmental, indicators, exposure, vulnerability, datetime.now(JM_TZ)


@st.cache_data(ttl=900, show_spinner=False)
def load_jamaica_weather(forecast_days=7):
    return fetch_jamaica_weather(forecast_days=forecast_days, cache_minutes=15)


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
    (facilities, integrated, alerts, environmental, indicators,
     exposure, vulnerability, loaded_at) = load_ares_data()
except Exception as exc:
    st.error(f"ARES could not load its data modules: {exc}")
    st.exception(exc)
    st.stop()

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
n_alerts = len(alerts)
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
    <div class="b">Last sync {loaded_at:%H:%M:%S} EST</div><div class="c">Research build v0.7</div></div>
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
    m = folium.Map(location=[18.1096, -77.2975], zoom_start=8, tiles=None, control_scale=True, max_zoom=16)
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
                 f"Status: {esc(r.get('operational_status'))}<br><i>Candidate record; verification pending.</i>")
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
    if alerts.empty:
        return '<div class="note">No alerts currently generated.</div>'
    pcol = pick(alerts, ["priority", "severity", "level"])
    tcol = pick(alerts, ["title", "alert_title", "headline", "alert_type", "type", "message", "summary"])
    scol = pick(alerts, ["message", "description", "details", "facility_name", "parish", "facility_id"])
    out = ""
    for _, r in alerts.head(limit).iterrows():
        p = str(r[pcol]) if pcol else "INFO"
        lab = {"high": "HIGH", "critical": "CRIT", "medium": "MOD", "moderate": "MOD", "low": "LOW"}.get(p.lower(), p.upper()[:4])
        col = "#F07178" if lab in ("HIGH", "CRIT") else "#E9B44C" if lab == "MOD" else "#4CC9E0"
        title = str(r[tcol]) if tcol else "Advisory"
        subt = str(r[scol]) if scol and scol != tcol else ""
        out += (f'<div class="al"><div class="d" style="background:{col}"></div><div><div class="p" style="color:{col}">{esc(lab)}</div>'
                f'<div class="t">{esc(title[:70])}</div><div class="s">{esc(subt[:90])}</div></div></div>')
    return H(out)


# =====================================================================
# PAGES
# =====================================================================
if page == "Overview":
    page_header("National Intelligence Overview",
                "Environmental awareness. Infrastructure resilience.")
    avail = f"{operational / total * 100:.1f}% reported operational" if total else "No records"
    hi_alerts = int(alerts["priority"].astype(str).str.lower().isin(["high", "critical"]).sum()) if "priority" in alerts else 0
    kpi_row([
        ("Facilities in register", total, f"Across {n_parishes} parishes · verification varies", "#4CC9E0", "building"),
        ("Operational", operational, avail, "#35D399", "grid"),
        ("Disrupted", disrupted, f"{degraded} degraded · {offline} offline", "#E9B44C", "warn"),
        ("Elevated exposure", elevated, f"{high_exp} high or very high", "#E9B44C", "warn"),
        ("Active alerts", f"{n_alerts:02d}", f"{hi_alerts} high · {n_alerts - hi_alerts} other", "#F07178", "bell"),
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
    box = card("maptable", "Facility records", "Filtered inventory")
    with box:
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
            st.dataframe(pd.DataFrame(summary_rows).sort_values("Forecast rain next 24h mm", ascending=False, na_position="last"),
                         use_container_width=True, hide_index=True)

        box = card("wx_parish_map", "Jamaica parish weather map",
                   "Markers show the representative reference-town points, not parish boundaries")
        with box:
            weather_map = folium.Map(location=[18.15, -77.35], zoom_start=8, tiles="OpenStreetMap", control_scale=True)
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
                folium.CircleMarker(location=[lat, lon], radius=7, color="#4CC9E0",
                                   fill=True, fill_color="#4CC9E0", fill_opacity=0.9,
                                   tooltip=f"{parish_name} · {temp_label}",
                                   popup=folium.Popup(popup_html, max_width=260)).add_to(weather_map)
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
                    st.line_chart(daily_frame.set_index("Date")[["Maximum °C", "Minimum °C"]])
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
                    st.bar_chart(rain_frame.set_index("Date")[["Rainfall mm"]])
                    st.dataframe(rain_frame, use_container_width=True, hide_index=True)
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
                st.dataframe(hourly_frame, use_container_width=True, hide_index=True)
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
                            st.line_chart(hist_frame.set_index("Date")[["Mean °C", "Maximum °C", "Minimum °C"]])
                        with h2:
                            st.bar_chart(hist_frame.set_index("Date")[["Rain mm"]])
                        st.dataframe(hist_frame, use_container_width=True, hide_index=True)
                    else:
                        st.info("No historical daily records were returned for this range.")
                    st.caption(hist.get("provider", "") + " · " + hist.get("attribution", ""))
                    st.caption(hist.get("limitations", ""))
                except Exception as exc:
                    st.error(f"Could not load historical parish weather: {exc}")
        else:
            st.info("Choose a valid historical range ending at least 5 days before today.")

    # Preserve the existing NASA POWER archive and facility-linked indicators.
    st.divider()
    page_header("NASA POWER Environmental Archive",
                "Existing daily gridded observations linked to facility coordinates. Retained as the original historical data layer.")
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
            st.line_chart(trend.set_index("date"), color="#4CC9E0")
        box = card("wxrecent", "Recent observations", "Latest 30 rows")
        with box:
            show_df(env.sort_values("date", ascending=False).head(30))
        note("NASA POWER is a gridded reanalysis/satellite-derived product with a publication delay and relatively coarse spatial "
             "resolution. Nearby facilities may share similar grid-cell estimates. Rolling thresholds are preliminary and require "
             "local calibration.")
    if not indicators.empty:
        box = card("wxind", "Latest facility environmental indicators")
        with box:
            show_df(indicators)



elif page == "Infrastructure":

    import sqlite3
    from pathlib import Path
    from datetime import datetime, timezone

    ARES_DB = Path("Data/processed/ares_environmental.db")

    page_header(
        "Infrastructure Intelligence",
        "Facility inventory, operational status and evidence-driven status review."
    )

    sector = st.selectbox(
        "Infrastructure sector",
        ["All", "Electricity", "Water", "Telecommunications"]
    )

    data = fac if sector == "All" else fac[fac.sector == sector]

    kpi_row([
        ("Facilities", len(data), sector if sector != "All" else "All sectors", "#4CC9E0", "building"),
        ("Operational", int((data.operational_status == "Operational").sum()), "Reported status", "#35D399", "grid"),
        ("Degraded / offline", int(data.operational_status.isin(["Degraded", "Offline"]).sum()), "Explicit records only", "#E9B44C", "warn"),
        ("Unknown status", int((data.operational_status == "Unknown").sum()), "Not assumed an outage", "#7F93AA", "warn"),
    ])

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

            st.metric("Pending proposals", len(pending))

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

                st.markdown("#### Proposal evidence")

                st.write("**Asset:**", proposal["facility_name"])
                st.write("**ARES asset ID:**", proposal["ares_asset_id"])
                st.write("**Parish:**", proposal["parish"])
                st.write("**Source asset ID:**", proposal["source_asset_id"])
                st.write("**Source asset name:**", proposal["source_name"])
                st.write("**Current master status:**", proposal["current_status"])
                st.write("**Source-reported status:**", proposal["source_reported_status"])
                st.write("**Proposed status:**", proposal["proposed_status"])
                st.write("**Proposal match confidence:**", proposal["match_confidence"])
                st.write("**Proposal match method:**", proposal["match_method"])
                st.write("**Asset crosswalk confidence:**", proposal["crosswalk_confidence"])
                st.write("**Asset crosswalk method:**", proposal["crosswalk_method"])
                identity_confirmed = str(proposal["crosswalk_confidence"]).strip().lower() in {"confirmed", "high"}
                if identity_confirmed:
                    st.success("Asset identity mapping meets the approval threshold.")
                else:
                    st.warning(
                        "Approval is blocked: the ARES-to-source asset identity is "
                        f"{proposal['crosswalk_confidence']}. Confirm the crosswalk first. "
                        "You may still reject this proposal."
                    )
                st.write("**Review notes:**", proposal["review_notes"])
                st.write("**Source document:**", proposal["source_document"])
                st.write("**Document audit date:**", proposal["document_audit_date"])
                st.caption(
                    "The document audit date is not necessarily the date the "
                    "facility's operational status was last checked."
                )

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
                            st.success(
                                f"Proposal {proposal['proposal_id']} {decision.lower()}."
                            )
                            st.rerun()

                        except Exception as exc:
                            st.error(f"Could not process proposal: {exc}")

            else:
                st.success(
                    "There are no pending proposals for this sector."
                )

            if history:
                st.markdown("#### Recent review decisions")
                history_rows = [dict(row) for row in history]
                st.dataframe(
                    history_rows,
                    use_container_width=True,
                    hide_index=True
                )

        except Exception as exc:
            st.error(f"Could not load evidence proposals: {exc}")

    # ---------------------------------------------------------
    # MANUAL STATUS UPDATE
    # ---------------------------------------------------------

    box = card(
        "status_update",
        "Manual status update",
        "Record a status change with its supporting evidence."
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
                    ["Unknown", "Operational", "Degraded", "Offline"]
                )

                evidence_source = st.text_input(
                    "Evidence source / review note",
                    placeholder="e.g. Operator report, dated inspection, official notice"
                )

                review_date = st.date_input(
                    "Evidence review date",
                    value=datetime.now(JM_TZ).date()
                )

                submitted = st.form_submit_button(
                    "Save status update",
                    use_container_width=True
                )

                if submitted:
                    if new_status != "Unknown" and not evidence_source.strip():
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
                            st.success("Facility status saved.")
                            st.rerun()

                        except Exception as exc:
                            st.error(f"Could not update facility status: {exc}")
        else:
            st.info("No facilities are available for this sector.")

    # ---------------------------------------------------------
    # ASSET REGISTER
    # ---------------------------------------------------------

    box = card("infra", "Asset register", "Candidate inventory")

    with box:
        show_df(data)

    if not vulnerability.empty:
        box = card("vuln", "Vulnerability evidence assessment")

        with box:
            show_df(vulnerability)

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

            info_cols = st.columns(3)
            with info_cols[0]:
                st.metric("ARES asset ID", selected_asset_id)
            with info_cols[1]:
                st.metric(
                    "Parish",
                    str(selected_row.get("parish", "Not recorded"))
                    if pd.notna(selected_row.get("parish"))
                    else "Not recorded",
                )
            with info_cols[2]:
                st.metric(
                    "Reported status",
                    str(selected_row.get("operational_status", "Unknown")),
                )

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
                        result = generate_facility_intelligence(evidence_package)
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
                if is_ai:
                    st.success("AI-generated assessment")
                    st.caption(
                        f"Provider: {result.get('provider') or 'Configured provider'} · "
                        f"Model: {result.get('model') or 'Model not reported'}"
                    )
                else:
                    st.warning(
                        "Rule-based fallback assessment — AI service unavailable"
                    )
                    st.caption(
                        "This result is generated from explicit evidence checks. "
                        "It is not an AI-generated interpretation."
                    )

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
    if "integrated_assessment_status" in integrated:
        box = card("risk_int", "Integrated assessment",
                   "Coverage is shown separately from risk · combined score withheld where evidence is incomplete")
        with box:
            show_df(integrated)
    if not exposure.empty:
        box = card("risk_exp", "Environmental exposure screening")
        with box:
            show_df(exposure)
    if not vulnerability.empty:
        box = card("risk_vuln", "Infrastructure vulnerability")
        with box:
            show_df(vulnerability)
    note("These are preliminary research assessments, not validated probabilities of failure, engineering certifications or "
         "operational determinations. Exposure describes environmental conditions; it does not prove damage or service disruption.")

elif page == "Simulation Centre":
    page_header("Scenario Simulation",
                "Explore illustrative rainfall and wind inputs. This sandbox does not generate a forecast or validated impact prediction.")
    st.session_state.setdefault("sm_rain", st.session_state.sim_rain)
    st.session_state.setdefault("sm_wind", st.session_state.sim_wind)
    left, right = st.columns(2, gap="medium")
    with left:
        box = card("sim_in", "Scenario parameters", "Analyst-defined hypothetical conditions", right='<span class="tag" style="margin:0">SANDBOX</span>')
        with box:
            parish = st.selectbox("Area of interest", sorted(facilities["parish"].dropna().astype(str).unique()))
            rainfall = st.slider("Rainfall intensity (mm/h)", 0, 100, key="sm_rain")
            wind = st.slider("Sustained wind (km/h)", 0, 180, key="sm_wind")
            duration = st.select_slider("Scenario duration", options=[1, 3, 6, 12, 24], value=6, format_func=lambda x: f"{x} hours")
            run = st.button("Run illustrative scenario", key="btn_run_sim")
            st.session_state.sim_rain, st.session_state.sim_wind = rainfall, wind
    with right:
        box = card("sim_out", "Scenario output", "Transparent screening preview · not a forecast")
        with box:
            if run:
                area = facilities[facilities.parish.astype(str) == parish]
                baseline = int(integrated[integrated.facility_id.isin(area.facility_id)]["combined_exposure"]
                               .isin(["Elevated", "High", "Very High"]).sum()) if "combined_exposure" in integrated else 0
                rain_band = "High" if rainfall >= 25 else "Moderate" if rainfall >= 10 else "Low"
                wind_band = "High" if wind >= 60 else "Moderate" if wind >= 30 else "Low"
                st.markdown(H(f'''<div style="display:flex;gap:10px">
                <div class="sc" style="flex:1"><small>Facilities in parish</small><div class="n">{len(area)}</div></div>
                <div class="sc" style="flex:1"><small>Existing elevated exposure</small><div class="n" style="color:#E9B44C">{baseline}</div></div></div>
                <div class="kv"><span>Input rainfall band</span><span>{rain_band}</span></div>
                <div class="kv"><span>Input wind band</span><span>{wind_band}</span></div>
                <div class="kv"><span>Duration</span><span>{duration} hours</span></div>'''), unsafe_allow_html=True)
                note("No projected additional assets at risk, outages or availability values are calculated. The current platform "
                     "lacks a validated scenario impact model and facility-level engineering thresholds.")
            else:
                st.info("Set scenario parameters and select Run to display the screening context.")
    note("ARES will only display quantified impacts after a documented, validated model and defensible input evidence are implemented.")


    st.divider()
    page_header(
        "Historical Storm Replay",
        "Review recorded historical storm tracks and identify facilities with historical track exposure."
    )

    exposure_path = Path("Data/processed/ares_storm_exposure_results.csv")

    if not exposure_path.exists():
        st.error("Historical storm exposure results were not found.")
    else:
        exposure = pd.read_csv(exposure_path)

        storms = load_storm_events()
        if storms.empty:
            st.warning("No historical storm events are available.")
        else:
            storm_options = storms[
                ["storm_id", "storm_name", "season"]
            ].drop_duplicates()

            storm_options["display"] = (
                storm_options["storm_name"].fillna("Unnamed storm")
                + " ("
                + storm_options["season"].astype(str)
                + ") — "
                + storm_options["storm_id"]
            )

            selected_display = st.selectbox(
                "Select a historical storm",
                storm_options["display"].tolist(),
                key="historical_replay_storm"
            )

            selected_storm_id = storm_options.loc[
                storm_options["display"] == selected_display,
                "storm_id"
            ].iloc[0]

            storm_exposure = exposure[
                exposure["storm_id"] == selected_storm_id
            ].copy()

            track = load_storm_track_points(selected_storm_id)

            if storm_exposure.empty:
                st.warning("No facility exposure records were found for this storm.")
            else:
                st.subheader("Historical exposure summary")

                exposed = storm_exposure[
                    storm_exposure["track_points_within_50km"].fillna(0) > 0
                ].copy()

                close_100 = storm_exposure[
                    storm_exposure["track_points_within_100km"].fillna(0) > 0
                ].copy()

                c1, c2, c3 = st.columns(3)
                c1.metric("Facilities assessed", len(storm_exposure))
                c2.metric("Within 50 km of track", len(exposed))
                c3.metric("Within 100 km of track", len(close_100))

                st.caption(
                    "These are track-proximity screening results, not confirmed "
                    "facility damage or measured facility-level wind conditions."
                )

                st.subheader("Facilities with closest historical approaches")

                display_columns = [
                    "facility_name",
                    "sector",
                    "parish",
                    "closest_approach_km",
                    "closest_approach_time_utc",
                    "wind_at_closest_approach_kt",
                    "track_points_within_50km",
                    "max_wind_within_50km_kt",
                ]

                available_columns = [
                    col for col in display_columns
                    if col in storm_exposure.columns
                ]

                st.dataframe(
                    storm_exposure[available_columns].sort_values(
                        "closest_approach_km"
                    ),
                    use_container_width=True,
                    hide_index=True
                )

                st.subheader("Recorded storm track and facility locations")

                if track.empty:
                    st.warning("No track points were found for this storm.")
                else:
                    track_map = track.copy()
                    track_map["latitude"] = pd.to_numeric(
                        track_map["latitude"], errors="coerce"
                    )
                    track_map["longitude"] = pd.to_numeric(
                        track_map["longitude"], errors="coerce"
                    )
                    track_map = track_map.dropna(
                        subset=["latitude", "longitude"]
                    )

                    track_map["observation_time_utc"] = pd.to_datetime(
                        track_map["observation_time_utc"],
                        errors="coerce",
                        utc=True
                    )

                    track_map = track_map.sort_values(
                        "observation_time_utc"
                    ).reset_index(drop=True)

                    if track_map.empty:
                        st.warning("The storm has no usable track coordinates.")
                    else:
                        center_lat = track_map["latitude"].mean()
                        center_lon = track_map["longitude"].mean()

                        replay_map = folium.Map(
                            location=[center_lat, center_lon],
                            zoom_start=5,
                            tiles="OpenStreetMap",
                            control_scale=True
                        )

                        
                        track_coordinates = list(zip(
                            track_map["latitude"],
                            track_map["longitude"]
                        ))

                        if len(track_map) > 1:
                            replay_index = st.slider(
                                "Storm timeline — observation point",
                                min_value=0,
                                max_value=len(track_map) - 1,
                                value=len(track_map) - 1,
                                key=f"storm_replay_index_{selected_storm_id}"
                            )
                        else:
                            replay_index = 0

                        current_point = track_map.iloc[replay_index]

                        observation_time = current_point["observation_time_utc"]
                        wind_kt = current_point.get(
                            "maximum_sustained_wind_kt"
                        )

                        time_text = (
                            observation_time.strftime("%Y-%m-%d %H:%M UTC")
                            if pd.notna(observation_time)
                            else "Time unavailable"
                        )

                        wind_text = (
                            f"{float(wind_kt):.0f} kt"
                            if pd.notna(wind_kt)
                            else "Not recorded"
                        )

                        st.caption(
                            f"Observation {replay_index + 1} of {len(track_map)}"
                            f" · {time_text} · Recorded track wind: {wind_text}"
                        )

                        visible_track = track_coordinates[:replay_index + 1]

                        if len(visible_track) >= 2:
                            folium.PolyLine(
                                visible_track,
                                color="red",
                                weight=3,
                                tooltip="Historical storm track"
                            ).add_to(replay_map)

                        folium.CircleMarker(
                            location=[
                                current_point["latitude"],
                                current_point["longitude"]
                            ],
                            radius=9,
                            color="darkred",
                            fill=True,
                            fill_color="red",
                            fill_opacity=1,
                            tooltip=f"{time_text} | Wind: {wind_text}"
                        ).add_to(replay_map)


                       

                        facility_locations = facilities.copy()
                        facility_locations["latitude"] = pd.to_numeric(
                            facility_locations["latitude"], errors="coerce"
                        )
                        facility_locations["longitude"] = pd.to_numeric(
                            facility_locations["longitude"], errors="coerce"
                        )

                        facility_locations = facility_locations.dropna(
                            subset=["latitude", "longitude"]
                        )

                        exposed_ids = set(
                            exposed["ares_asset_id"].dropna().astype(str)
                        )

                        for _, facility in facility_locations.iterrows():
                            asset_id = str(facility["ares_asset_id"])
                            is_exposed = asset_id in exposed_ids

                            folium.CircleMarker(
                                location=[
                                    facility["latitude"],
                                    facility["longitude"]
                                ],
                                radius=7 if is_exposed else 4,
                                color="#E85D5D" if is_exposed else "#269B75",
                                fill=True,
                                fill_opacity=0.85,
                                tooltip=(
                                    str(facility["facility_name"])
                                    + (" — within 50 km of track" if is_exposed
                                       else " — no track point within 50 km")
                                )
                            ).add_to(replay_map)

                        st_folium(
                            replay_map,
                            use_container_width=True,
                            height=550,
                            key="historical_storm_replay_map"
                        )

                        st.caption(
                            "Red line and points: recorded storm track. "
                            "Red facility markers: at least one recorded track "
                            "point within 50 km. Green markers: no recorded "
                            "track point within 50 km."
                        )



elif page == "Alerts":

    page_header(
        "Alerts & Advisories",
        "ARES alert monitoring, investigation and management centre."
    )

    # --------------------------------------------------
    # SYNC GENERATED ALERTS
    # --------------------------------------------------

    sync_generated_alerts(alerts)

    # --------------------------------------------------
    # LOAD MANAGED ALERTS
    # --------------------------------------------------

    managed_alerts = get_managed_alerts()

    if not managed_alerts:

        st.success("No alerts currently generated.")

    else:

        alert_df = pd.DataFrame(managed_alerts)

        # --------------------------------------------------
        # ALERT SUMMARY
        # --------------------------------------------------

        total = len(alert_df)

        new_count = (alert_df["status"] == "New").sum()

        acknowledged_count = (
            alert_df["status"] == "Acknowledged"
        ).sum()

        investigation_count = (
            alert_df["status"] == "Under Investigation"
        ).sum()

        resolved_count = (
            alert_df["status"] == "Resolved"
        ).sum()

        critical_count = (
            alert_df["priority"] == "Critical"
        ).sum()

        warning_count = (
            alert_df["priority"] == "Warning"
        ).sum()

        st.subheader("Alert Management Overview")

        metric_columns = st.columns(3)

        metric_columns[0].metric(
            "Total Alerts",
            total
        )

        metric_columns[1].metric(
            "New Alerts",
            new_count
        )

        metric_columns[2].metric(
            "Under Investigation",
            investigation_count
        )

        metric_columns = st.columns(3)

        metric_columns[0].metric(
            "Acknowledged",
            acknowledged_count
        )

        metric_columns[1].metric(
            "Resolved",
            resolved_count
        )

        metric_columns[2].metric(
            "Critical / Warning",
            f"{critical_count} / {warning_count}"
        )

        st.divider()

        # --------------------------------------------------
        # FILTERS
        # --------------------------------------------------

        st.subheader("Generated and Managed Alerts")

        filter_columns = st.columns(2)

        with filter_columns[0]:

            selected_status = st.selectbox(
                "Filter by status",
                [
                    "All",
                    "New",
                    "Acknowledged",
                    "Under Investigation",
                    "Resolved",
                ],
                key="ares_alert_status_filter",
            )

        with filter_columns[1]:

            selected_priority = st.selectbox(
                "Filter by priority",
                [
                    "All",
                    "Critical",
                    "Warning",
                    "Advisory",
                    "Information",
                ],
                key="ares_alert_priority_filter",
            )

        shown = alert_df.copy()

        if selected_status != "All":

            shown = shown[
                shown["status"] == selected_status
            ]

        if selected_priority != "All":

            shown = shown[
                shown["priority"] == selected_priority
            ]

        st.caption(
            f"Showing {len(shown)} of {total} managed alerts."
        )

        # --------------------------------------------------
        # ALERT TABLE
        # --------------------------------------------------

        display_columns = [
            "ares_asset_id",
            "facility_name",
            "alert_type",
            "priority",
            "status",
            "assigned_to",
            "assessment_date",
        ]

        display_columns = [
            column for column in display_columns
            if column in shown.columns
        ]

        st.dataframe(
            shown[display_columns],
            use_container_width=True,
            hide_index=True,
        )

        st.divider()

        # --------------------------------------------------
        # INDIVIDUAL ALERT MANAGEMENT
        # --------------------------------------------------

        st.subheader("Manage Individual Alert")

        if not shown.empty:

            alert_options = {}

            for _, row in shown.iterrows():

                label = (
                    f"{row['facility_name']} | "
                    f"{row['alert_type']} | "
                    f"{row['priority']} | "
                    f"{row['status']}"
                )

                alert_options[label] = row["alert_id"]

            selected_alert_label = st.selectbox(
                "Select an alert",
                list(alert_options.keys()),
                key="ares_selected_managed_alert",
            )

            selected_alert_id = alert_options[
                selected_alert_label
            ]

            selected_alert = next(
                item for item in managed_alerts
                if item["alert_id"] == selected_alert_id
            )

            st.markdown(
                f"**Facility:** {selected_alert['facility_name']}"
            )

            st.markdown(
                f"**Alert:** {selected_alert['alert_type']}"
            )

            st.markdown(
                f"**Message:** {selected_alert['message']}"
            )

            st.markdown(
                f"**Explanation:** {selected_alert['explanation']}"
            )

            st.markdown(
                f"**Assessment date:** "
                f"{selected_alert['assessment_date']}"
            )

            st.markdown(
                f"**Current status:** "
                f"{selected_alert['status']}"
            )

            st.markdown(
                f"**Current priority:** "
                f"{selected_alert['priority']}"
            )

            st.divider()

            # --------------------------------------------------
            # UPDATE FORM
            # --------------------------------------------------

            with st.form(
                key=f"ares_alert_update_{selected_alert_id}"
            ):

                st.markdown("### Update Alert")

                status_options = [
                    "New",
                    "Acknowledged",
                    "Under Investigation",
                    "Resolved",
                ]

                priority_options = [
                    "Information",
                    "Advisory",
                    "Warning",
                    "Critical",
                ]

                current_status = selected_alert["status"]

                current_priority = selected_alert["priority"]

                new_status = st.selectbox(
                    "Alert status",
                    status_options,
                    index=(
                        status_options.index(current_status)
                        if current_status in status_options
                        else 0
                    ),
                )

                new_priority = st.selectbox(
                    "Alert priority",
                    priority_options,
                    index=(
                        priority_options.index(current_priority)
                        if current_priority in priority_options
                        else 0
                    ),
                )

                current_assignee = (
                    selected_alert.get("assigned_to") or ""
                )

                assigned_to = st.text_input(
                    "Assign to analyst or team",
                    value=current_assignee,
                )

                investigation_notes = st.text_area(
                    "Investigation notes",
                    placeholder=(
                        "Enter verification findings, "
                        "actions taken or investigation updates..."
                    ),
                )

                submitted = st.form_submit_button(
                    "Save Alert Updates",
                    use_container_width=True,
                )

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

                        st.success(
                            "Alert management record updated successfully."
                        )

                        st.rerun()

                    except Exception as error:

                        st.error(
                            f"Unable to update alert: {error}"
                        )

            # --------------------------------------------------
            # ALERT HISTORY
            # --------------------------------------------------

            st.divider()

            st.markdown("### Alert Investigation History")

            history = get_alert_history(
                selected_alert_id
            )

            if history:

                history_df = pd.DataFrame(history)

                history_columns = [
                    "action",
                    "previous_value",
                    "new_value",
                    "notes",
                    "performed_by",
                    "created_at_utc",
                ]

                history_columns = [
                    column for column in history_columns
                    if column in history_df.columns
                ]

                st.dataframe(
                    history_df[history_columns],
                    use_container_width=True,
                    hide_index=True,
                )

            else:

                st.info(
                    "No management history recorded yet."
                )

        else:

            st.info(
                "No alerts match the selected filters."
            )

    # --------------------------------------------------
    # OPERATIONAL DISCLAIMER
    # --------------------------------------------------

    note(
        "An environmental exposure advisory is not a confirmed incident. "
        "Operational alerts are generated only from explicit Degraded "
        "or Offline records. Unknown status is not treated as an outage. "
        "Analyst verification is required before operational decisions."
    )


elif page == "Reports":
    page_header("Reports & Data Exports", "Download current platform datasets for analyst review and further validation.")
    exports = [
        ("national", "National inventory", facilities, "Download facility register (CSV)", "ares_facility_register.csv"),
        ("integrated", "Integrated assessments", integrated, "Download integrated assessments (CSV)", "ares_integrated_assessments.csv"),
        ("env", "Environmental observations", env, "Download environmental observations (CSV)", "ares_environmental_observations.csv"),
        ("alerts", "Generated alerts", alerts, "Download alerts (CSV)", "ares_alerts.csv"),
    ]
    for key, title, df, label, fname in exports:
        box = card(f"rep_{key}", title, f"{len(df):,} rows")
        with box:
            if key in ("national", "integrated"):
                show_df(df)
            st.download_button(label, df.to_csv(index=False).encode("utf-8"), fname, "text/csv", key=f"dl_{key}")
    note("Exports retain the current evidence limitations and data labels. They are research outputs, not operationally verified "
         "situation reports.")

st.markdown('<div style="border-top:1px solid #1A2A41;margin-top:26px;padding-top:12px;color:#5E7390;font-size:10px;letter-spacing:.8px">'
            'ARES INTELLIGENCE · RESEARCH PROTOTYPE · JAMAICA · VERIFY SOURCE DATA BEFORE OPERATIONAL USE</div>',
            unsafe_allow_html=True)