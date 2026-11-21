

import streamlit as st
import pandas as pd
import folium
import html

from streamlit_folium import st_folium
from Modules.data_loader import load_facilities


st.set_page_config(
    page_title="ARES | Intelligence Command",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded"
)


# =========================================================
# ARES DESIGN SYSTEM
# =========================================================

st.markdown("""
<style>

/* ---------- GLOBAL ---------- */

:root {
    --bg: #080E18;
    --sidebar: #0B1220;
    --panel: #101A2A;
    --panel-raised: #152236;
    --border: #233249;
    --text: #F1F5F9;
    --muted: #94A3B8;
    --cyan: #38BDF8;
    --blue: #3B82F6;
    --green: #22C55E;
    --amber: #F59E0B;
    --orange: #F97316;
    --red: #EF4444;
}

.stApp {
    background: var(--bg);
    color: var(--text);
    font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif;
}

/* ---------- REMOVE DEFAULT STREAMLIT CHROME ---------- */

#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header[data-testid="stHeader"] {
    background: transparent;
}

[data-testid="stAppViewContainer"] {
    background: var(--bg);
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 1800px;
}

/* ---------- SIDEBAR ---------- */

[data-testid="stSidebar"] {
    background: var(--sidebar);
    border-right: 1px solid var(--border);
}

[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.5rem;
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    color: var(--muted);
}

[data-testid="stSidebar"] .stRadio label {
    color: #CBD5E1;
    font-size: 14px;
}

[data-testid="stSidebar"] .stRadio > div {
    gap: 8px;
}

/* ---------- TYPOGRAPHY ---------- */

h1, h2, h3, h4 {
    color: var(--text) !important;
    letter-spacing: -0.5px;
}

h1 {
    font-size: 30px !important;
    font-weight: 700 !important;
}

h2 {
    font-size: 21px !important;
    font-weight: 650 !important;
}

h3 {
    font-size: 16px !important;
    font-weight: 650 !important;
}

p {
    color: #CBD5E1;
}

/* ---------- METRIC CARDS ---------- */

.metric-card {
    background: linear-gradient(145deg, #132137, #101A2A);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 19px 18px;
    min-height: 118px;
    transition: border-color 0.2s ease, transform 0.2s ease;
}

.metric-card:hover {
    border-color: #38BDF8;
    transform: translateY(-2px);
}

.metric-label {
    color: #94A3B8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    text-transform: uppercase;
}

.metric-value {
    color: #F1F5F9;
    font-size: 29px;
    font-weight: 750;
    margin-top: 12px;
    line-height: 1;
}

.metric-description {
    color: #64748B;
    font-size: 11px;
    margin-top: 10px;
}

.metric-accent {
    height: 3px;
    width: 35px;
    border-radius: 5px;
    margin-top: 12px;
}

/* ---------- PANELS ---------- */

.ares-panel {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px;
    margin-bottom: 14px;
}

.panel-heading {
    color: #F1F5F9;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.3px;
}

.panel-subtitle {
    color: #64748B;
    font-size: 11px;
    margin-top: 5px;
}

/* ---------- HEADER ---------- */

.ares-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: #0B1525;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 13px 20px;
    margin-bottom: 25px;
}

.ares-brand {
    color: #F1F5F9;
    font-weight: 800;
    font-size: 17px;
    letter-spacing: 2px;
}

.ares-brand span {
    color: var(--cyan);
}

.ares-system {
    color: var(--green);
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1px;
}

.ares-context {
    color: var(--muted);
    font-size: 10px;
    letter-spacing: 1px;
}

/* ---------- STATUS ---------- */

.status-dot {
    display: inline-block;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    margin-right: 7px;
    background: var(--green);
}

/* ---------- STREAMLIT CONTROLS ---------- */

.stSelectbox > div > div {
    background: var(--panel-raised);
    border-color: var(--border);
}

.stButton button {
    background: #132B42;
    border: 1px solid #256080;
    color: #7DD3FC;
    border-radius: 8px;
}

.stButton button:hover {
    background: #1A3C57;
    border-color: var(--cyan);
    color: white;
}

hr {
    border-color: var(--border);
}

/* ---------- DATA TABLE ---------- */

[data-testid="stDataFrame"] {
    border: 1px solid var(--border);
    border-radius: 10px;
}

/* ---------- ALERT BOX ---------- */

.intel-note {
    background: #12243A;
    border: 1px solid #23415E;
    border-left: 3px solid var(--cyan);
    padding: 13px 15px;
    border-radius: 7px;
    color: #CBD5E1;
    font-size: 12px;
    line-height: 1.6;
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# DATA
# =========================================================

try:
    facilities = load_facilities()
except Exception as error:
    st.error(f"Unable to load facility register: {error}")
    st.stop()


total = len(facilities)

operational = int(
    (facilities["operational_status"] == "Operational").sum()
)

disrupted = int(
    facilities["operational_status"]
    .isin(["Degraded", "Offline"]).sum()
)

unknown = int(
    (facilities["operational_status"] == "Unknown").sum()
)

unverified_coordinates = int(
    (facilities["coordinate_confidence"] == "Unverified").sum()
)


# =========================================================
# CUSTOM COMPONENTS
# =========================================================

def metric_card(label, value, description, accent):

    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">{label}</div>
        <div class="metric-value">{value}</div>
        <div class="metric-description">{description}</div>
        <div class="metric-accent" style="background:{accent};"></div>
    </div>
    """, unsafe_allow_html=True)


def panel_heading(title, subtitle=None):

    subtitle_html = ""

    if subtitle:
        subtitle_html = f'<div class="panel-subtitle">{subtitle}</div>'

    st.markdown(f"""
    <div style="margin-bottom:13px;">
        <div class="panel-heading">{title}</div>
        {subtitle_html}
    </div>
    """, unsafe_allow_html=True)


# =========================================================
# MAP
# =========================================================

def create_facility_map(data):

    m = folium.Map(
        location=[18.1096, -77.2975],
        zoom_start=8,
        tiles="OpenStreetMap"
    )

    colours = {
        "Operational": "#22C55E",
        "Degraded": "#F59E0B",
        "Offline": "#EF4444",
        "Unknown": "#94A3B8"
    }

    for _, facility in data.iterrows():

        lat = facility["latitude"]
        lon = facility["longitude"]

        if pd.isna(lat) or pd.isna(lon):
            continue

        status = str(facility["operational_status"])
        colour = colours.get(status, "#94A3B8")

        name = html.escape(str(facility["facility_name"]))
        fid = html.escape(str(facility["facility_id"]))
        sector = html.escape(str(facility["sector"]))
        parish = html.escape(str(facility["parish"]))
        ftype = html.escape(str(facility["facility_type"]))
        operator = html.escape(str(facility["operator"]))
        criticality = html.escape(str(facility["criticality"]))

        popup = f"""
        <div style="width:230px;font-family:Arial;color:#172033;">
            <h4>{name}</h4>
            <b>Facility:</b> {fid}<br>
            <b>Sector:</b> {sector}<br>
            <b>Type:</b> {ftype}<br>
            <b>Operator:</b> {operator}<br>
            <b>Parish:</b> {parish}<br>
            <b>Status:</b> {status}<br>
            <b>Criticality:</b> {criticality}<br><br>
            <i>Candidate record — verification pending.</i>
        </div>
        """

        folium.CircleMarker(
            location=[lat, lon],
            radius=7,
            color=colour,
            fill=True,
            fill_color=colour,
            fill_opacity=0.9,
            weight=1,
            tooltip=name,
            popup=folium.Popup(popup, max_width=300)
        ).add_to(m)

    return m


# =========================================================
# SIDEBAR
# =========================================================

with st.sidebar:

    st.markdown("""
    <div style="padding:8px 5px 20px 5px;">
        <div style="font-size:28px;font-weight:850;
        letter-spacing:3px;color:#F1F5F9;">
            🌐 ARES<span style="color:#38BDF8;">.</span>
        </div>
        <div style="font-size:9px;letter-spacing:1.5px;
        color:#64748B;margin-top:5px;">
            ATMOSPHERIC RISK & EMERGENCY SYSTEM
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.divider()

    st.markdown(
        "<div style='font-size:10px;letter-spacing:1.5px;"
        "font-weight:700;color:#64748B;margin-bottom:10px;'>"
        "INTELLIGENCE NAVIGATION</div>",
        unsafe_allow_html=True
    )

    page = st.radio(
        "Navigation",
        [
            "Overview",
            "Intelligence Map",
            "Weather",
            "Infrastructure",
            "Risk Assessment",
            "Simulation Centre",
            "Alerts",
            "Reports"
        ],
        label_visibility="collapsed"
    )

    st.divider()

    st.markdown("""
    <div style="background:#10251F;border:1px solid #1D4938;
    border-radius:8px;padding:12px;">
        <div style="color:#4ADE80;font-size:10px;
        font-weight:800;letter-spacing:1px;">
            <span class="status-dot"></span>SYSTEM INITIALISED
        </div>
        <div style="font-size:10px;color:#64748B;margin-top:8px;">
            ARES Research Build v0.1.0<br>
            Jamaica Environment
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown(
        "<div style='font-size:9px;color:#475569;"
        "margin-top:25px;letter-spacing:1px;'>"
        "RESEARCH PROTOTYPE · 2026</div>",
        unsafe_allow_html=True
    )


# =========================================================
# TOP HEADER
# =========================================================

st.markdown("""
<div class="ares-header">
    <div>
        <div class="ares-brand">ARES<span>.</span> INTELLIGENCE</div>
        <div class="ares-context">NATIONAL ENVIRONMENTAL & INFRASTRUCTURE MONITORING</div>
    </div>
    <div style="text-align:right;">
        <div class="ares-system">
            <span class="status-dot"></span>PLATFORM INITIALISED
        </div>
        <div class="ares-context" style="margin-top:5px;">
            JAMAICA · RESEARCH ENVIRONMENT
        </div>
    </div>
</div>
""", unsafe_allow_html=True)


# =========================================================
# OVERVIEW PAGE
# =========================================================

if page == "Overview":

    st.markdown("# National Intelligence Overview")

    st.markdown(
        "<p style='color:#64748B;font-size:13px;margin-top:-10px;'>"
        "Environmental awareness. Infrastructure resilience. "
        "National situational intelligence.</p>",
        unsafe_allow_html=True
    )

    st.markdown("<div style='height:12px;'></div>",
                unsafe_allow_html=True)

    # METRIC CARDS

    c1, c2, c3, c4, c5 = st.columns(5, gap="medium")

    with c1:
        metric_card(
            "MONITORED FACILITIES",
            total,
            "Candidate inventory records",
            "#38BDF8"
        )

    with c2:
        metric_card(
            "OPERATIONAL",
            operational,
            "Reported operational status",
            "#22C55E"
        )

    with c3:
        metric_card(
            "DISRUPTED",
            disrupted,
            "Degraded or offline records",
            "#F59E0B"
        )

    with c4:
        metric_card(
            "ELEVATED RISK",
            "—",
            "Risk engine not yet connected",
            "#F97316"
        )

    with c5:
        metric_card(
            "ACTIVE ALERTS",
            "—",
            "Alert engine not yet connected",
            "#EF4444"
        )

    st.markdown("<div style='height:22px;'></div>",
                unsafe_allow_html=True)

    # MAIN MAP AND INTELLIGENCE PANEL

    left, right = st.columns([2.15, 1], gap="medium")

    with left:

        st.markdown('<div class="ares-panel">', unsafe_allow_html=True)

        panel_heading(
            "NATIONAL INTELLIGENCE MAP",
            "Jamaica · Candidate critical infrastructure locations"
        )

        map_sector = st.selectbox(
            "MAP SECTOR",
            [
                "All",
                "Electricity",
                "Water",
                "Telecommunications"
            ],
            key="overview_sector"
        )

        if map_sector == "All":
            map_data = facilities.copy()
        else:
            map_data = facilities[
                facilities["sector"] == map_sector
            ].copy()

        st.caption(f"{len(map_data)} facilities in current view")

        facility_map = create_facility_map(map_data)

        st_folium(
            facility_map,
            width=None,
            height=510,
            key="overview_map"
        )

        st.markdown("""
        <div style="display:flex;gap:18px;flex-wrap:wrap;
        font-size:10px;color:#94A3B8;margin-top:8px;">
            <span>● <span style="color:#22C55E;">Operational</span></span>
            <span>● <span style="color:#F59E0B;">Degraded</span></span>
            <span>● <span style="color:#EF4444;">Offline</span></span>
            <span>● <span style="color:#94A3B8;">Unknown</span></span>
        </div>
        """, unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

    with right:

        st.markdown('<div class="ares-panel">', unsafe_allow_html=True)

        panel_heading(
            "ENVIRONMENTAL INTELLIGENCE",
            "Environmental data integration status"
        )

        st.markdown("""
        <div style="background:#152236;padding:15px;
        border-radius:8px;margin-bottom:12px;">
            <div style="font-size:10px;color:#94A3B8;
            letter-spacing:1px;">RAINFALL INTELLIGENCE</div>
            <div style="font-size:22px;color:#38BDF8;
            font-weight:750;margin-top:7px;">AWAITING DATA</div>
            <div style="font-size:10px;color:#64748B;
            margin-top:5px;">NASA GPM IMERG</div>
        </div>

        <div style="background:#152236;padding:15px;
        border-radius:8px;margin-bottom:12px;">
            <div style="font-size:10px;color:#94A3B8;
            letter-spacing:1px;">WEATHER INTELLIGENCE</div>
            <div style="font-size:22px;color:#38BDF8;
            font-weight:750;margin-top:7px;">AWAITING DATA</div>
            <div style="font-size:10px;color:#64748B;
            margin-top:5px;">NASA POWER</div>
        </div>

        <div style="background:#152236;padding:15px;
        border-radius:8px;margin-bottom:12px;">
            <div style="font-size:10px;color:#94A3B8;
            letter-spacing:1px;">TERRAIN INTELLIGENCE</div>
            <div style="font-size:22px;color:#38BDF8;
            font-weight:750;margin-top:7px;">AWAITING DATA</div>
            <div style="font-size:10px;color:#64748B;
            margin-top:5px;">GLOBAL DEM</div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown(
            "<div class='intel-note'>"
            "Environmental data sources have not yet been integrated. "
            "No live environmental measurements are currently displayed."
            "</div>",
            unsafe_allow_html=True
        )

        st.markdown('</div>', unsafe_allow_html=True)

    # LOWER DASHBOARD

    st.markdown("<div style='height:8px;'></div>",
                unsafe_allow_html=True)

    lower_left, lower_right = st.columns(2, gap="medium")

    with lower_left:

        st.markdown('<div class="ares-panel">', unsafe_allow_html=True)

        panel_heading(
            "INFRASTRUCTURE REGISTER",
            "Current inventory overview"
        )

        sector_counts = facilities["sector"].value_counts()

        for sector_name in [
            "Electricity",
            "Water",
            "Telecommunications"
        ]:

            count = int(sector_counts.get(sector_name, 0))

            st.markdown(f"""
            <div style="display:flex;justify-content:space-between;
            padding:12px 0;border-bottom:1px solid #233249;">
                <span style="font-size:12px;color:#CBD5E1;">
                    {sector_name}
                </span>
                <b style="font-size:13px;color:#38BDF8;">
                    {count}
                </b>
            </div>
            """, unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

    with lower_right:

        st.markdown('<div class="ares-panel">', unsafe_allow_html=True)

        panel_heading(
            "DATA QUALITY & VERIFICATION",
            "Inventory confidence overview"
        )

        st.metric(
            "Unknown operational status",
            unknown
        )

        st.metric(
            "Unverified coordinates",
            unverified_coordinates
        )

        st.markdown(
            "<div class='intel-note'>"
            "Facility status, coordinate confidence and criticality "
            "must be independently verified before operational "
            "risk conclusions are drawn."
            "</div>",
            unsafe_allow_html=True
        )

        st.markdown('</div>', unsafe_allow_html=True)


# =========================================================
# INTELLIGENCE MAP PAGE
# =========================================================

elif page == "Intelligence Map":

    st.title("National Intelligence Map")

    st.caption(
        "Geospatial infrastructure intelligence and "
        "environmental exposure mapping."
    )

    selected_sector = st.selectbox(
        "INFRASTRUCTURE SECTOR",
        [
            "All",
            "Electricity",
            "Water",
            "Telecommunications"
        ]
    )

    if selected_sector == "All":
        map_data = facilities.copy()
    else:
        map_data = facilities[
            facilities["sector"] == selected_sector
        ].copy()

    st.markdown(
        f"**{len(map_data)} facilities** in the current map view"
    )

    st_folium(
        create_facility_map(map_data),
        width=None,
        height=680,
        key="full_intelligence_map"
    )


# =========================================================
# WEATHER PAGE
# =========================================================

elif page == "Weather":

    st.title("Environmental Intelligence")

    st.caption(
        "Atmospheric monitoring and environmental observations."
    )

    st.info(
        "NASA GPM IMERG and NASA POWER integrations are "
        "planned for this module."
    )


# =========================================================
# INFRASTRUCTURE PAGE
# =========================================================

elif page == "Infrastructure":

    st.title("Infrastructure Intelligence")

    st.caption("National candidate infrastructure register.")

    st.dataframe(
        facilities,
        use_container_width=True,
        hide_index=True
    )


# =========================================================
# RISK ASSESSMENT PAGE
# =========================================================

elif page == "Risk Assessment":

    st.title("Predictive Risk Assessment")

    st.info(
        "The environmental exposure and predictive "
        "risk engine has not yet been implemented."
    )


# =========================================================
# SIMULATION CENTRE
# =========================================================

elif page == "Simulation Centre":

    st.title("Scenario Simulation")

    st.info(
        "Environmental hazard simulations will be developed "
        "after the environmental data pipeline."
    )


# =========================================================
# ALERTS
# =========================================================

elif page == "Alerts":

    st.title("Alerts & Notifications")

    st.info(
        "No verified environmental or infrastructure alerts "
        "are currently available."
    )


# =========================================================
# REPORTS
# =========================================================

elif page == "Reports":

    st.title("Reports & Analytics")

    st.info(
        "Reporting and analytical tools will be developed "
        "in a later stage."
    )
