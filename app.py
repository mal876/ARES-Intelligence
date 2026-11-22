import html
import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium

from Modules.data_loader import load_facilities
from Modules.environmental_store import load_environmental_data
from Modules.environmental_indicators import get_latest_facility_indicators
from Modules.exposure_assessment import assess_facility_exposure
from Modules.infrastructure_vulnerability import assess_infrastructure_vulnerability
from Modules.risk_engine import assess_integrated_risk
from Modules.explanations import add_assessment_explanations
from Modules.alert_engine import generate_alerts

st.set_page_config(
    page_title="ARES Intelligence",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------
# ARES VISUAL SYSTEM
# ---------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
:root {
 --bg:#070D17; --sidebar:#0A1321; --panel:#0E1A2B; --panel2:#122239;
 --line:#20334B; --text:#E8F0FA; --muted:#8497AD; --cyan:#48C8E8;
 --blue:#4387F5; --green:#36C98A; --amber:#E9B44C; --red:#F16C72;
}
html,body,[class*="css"],.stApp {font-family:'Manrope',sans-serif;color:var(--text);}
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"] {background:var(--bg);}
[data-testid="stHeader"],[data-testid="stToolbar"],#MainMenu,footer,
[data-testid="stDeployButton"],[data-testid="stAppDeployButton"] {display:none !important;visibility:hidden !important;}
[data-testid="stSidebar"],[data-testid="stSidebarNav"] {display:none !important;}
.block-container {max-width:1900px;padding:1.35rem 2.2rem 3rem 2.2rem;}
h1,h2,h3,h4 {color:var(--text)!important;letter-spacing:-.45px;}
h1 {font-size:29px!important;font-weight:800!important;}
h2 {font-size:19px!important;font-weight:750!important;}
h3 {font-size:14px!important;font-weight:750!important;}
p, label, .stCaption {color:#B7C5D5;}
small {color:var(--muted);}
div[data-testid="stVerticalBlock"] {gap:.75rem;}
div[data-testid="stMetric"] {background:transparent;border:0;padding:0;}
div[data-testid="stMetricLabel"] {color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:1px;}
div[data-testid="stMetricValue"] {color:var(--text);font-weight:800;}
.stButton>button {background:#132A40;color:#BDEEFF;border:1px solid #28506A;border-radius:8px;font-weight:700;min-height:38px;}
.stButton>button:hover {background:#1A3C57;border-color:var(--cyan);color:white;}
.stSelectbox>div>div,.stTextInput input,.stNumberInput input {background:#101F33;color:var(--text);border-color:var(--line);}
[data-testid="stDataFrame"],[data-testid="stTable"] {border:1px solid var(--line);border-radius:10px;}
hr {border-color:var(--line);}
.ares-top {display:flex;justify-content:space-between;align-items:center;padding:13px 18px;background:#0B1727;border:1px solid var(--line);border-radius:12px;margin-bottom:18px;}
.brand {font-size:17px;font-weight:800;letter-spacing:2px;color:#F2F7FC;}
.brand b {color:var(--cyan);}
.eyebrow {font-size:9px;letter-spacing:1.6px;color:#71869D;font-weight:800;margin-top:4px;}
.top-status {font:500 10px 'DM Mono',monospace;color:var(--green);letter-spacing:1px;text-align:right;}
.top-meta {font:10px 'DM Mono',monospace;color:var(--muted);text-align:right;margin-top:5px;}
.section-kicker {font:700 9px 'DM Mono',monospace;color:var(--cyan);letter-spacing:1.7px;text-transform:uppercase;margin:3px 0 7px;}
.page-sub {color:var(--muted);font-size:12px;margin-top:-12px;margin-bottom:18px;}
.metric {background:linear-gradient(145deg,#12233A,#0D1929);border:1px solid var(--line);border-radius:11px;padding:15px 16px;min-height:108px;}
.metric .k {font:700 9px 'DM Mono',monospace;letter-spacing:1.2px;color:#8CA2B9;}
.metric .v {font-size:27px;font-weight:800;color:#F3F7FC;margin-top:11px;line-height:1.1;}
.metric .d {font-size:10px;color:#758BA3;margin-top:7px;}
.panel {background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:17px 18px;margin-bottom:12px;}
.panel-title {font-size:13px;font-weight:800;color:#EAF3FC;}
.panel-sub {font-size:10px;color:#7388A0;margin-top:4px;margin-bottom:12px;}
.pill {display:inline-block;border:1px solid #29465E;background:#10283B;color:#8EDCF2;border-radius:30px;padding:4px 9px;font:9px 'DM Mono',monospace;letter-spacing:.7px;}
.note {background:#10253A;border-left:3px solid var(--cyan);padding:11px 13px;border-radius:5px;color:#B9CADB;font-size:11px;line-height:1.6;}
.nav-label {font:800 9px 'DM Mono',monospace;color:#627B94;letter-spacing:1.5px;padding:8px 2px;}
div[data-testid="stVerticalBlock"]:has(.nav-anchor) {background:#0A1422;border:1px solid #1D3046;border-radius:13px;padding:14px 12px;min-height:78vh;}
.nav-anchor {font-size:9px;letter-spacing:1.5px;color:#637B94;font-weight:800;padding:5px 2px 10px;}
div[data-testid="stVerticalBlock"]:has(.nav-anchor) .stButton>button {width:100%;text-align:left;background:transparent;border:1px solid transparent;color:#9CB0C5;padding:8px 10px;font-size:11px;}
div[data-testid="stVerticalBlock"]:has(.nav-anchor) .stButton>button:hover {background:#13283D;border-color:#29465E;color:#EAF8FF;}
div[data-testid="stVerticalBlock"]:has(.nav-anchor) [data-testid="stMarkdownContainer"] p {font-size:10px;color:#7388A0;}
div[data-testid="stPlotlyChart"],div[data-testid="stMap"] {border-radius:10px;overflow:hidden;}
@media(max-width:900px){.block-container{padding:1rem .8rem 2rem}.ares-top{padding:10px}.metric .v{font-size:22px}}
</style>
""", unsafe_allow_html=True)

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
    return facilities, integrated, alerts, environmental, indicators, exposure, vulnerability

try:
    facilities, integrated, alerts, environmental, indicators, exposure, vulnerability = load_ares_data()
except Exception as exc:
    st.error(f"ARES could not load its data modules: {exc}")
    st.exception(exc)
    st.stop()

total = len(facilities)
operational = int((facilities["operational_status"] == "Operational").sum())
disrupted = int(facilities["operational_status"].isin(["Degraded", "Offline"]).sum())
unknown = int((facilities["operational_status"] == "Unknown").sum())
elevated = int(integrated["combined_exposure"].isin(["Elevated", "High", "Very High"]).sum()) if "combined_exposure" in integrated else 0
unverified = int((facilities["coordinate_confidence"] == "Unverified").sum()) if "coordinate_confidence" in facilities else 0

PAGES = ["Overview","Intelligence Map","Weather","Infrastructure","Risk Assessment","Simulation Centre","Alerts","Reports"]
ICONS = ["⌂","◎","◌","▦","◇","⌁","△","▤"]
if "ares_page" not in st.session_state:
    st.session_state.ares_page = "Overview"

# ---------------------------------------------------------------------
# NAVIGATION + APP FRAME
# ---------------------------------------------------------------------
nav, main = st.columns([0.205,0.795], gap="medium")

with nav:
    with st.container():
        st.markdown('<div class="nav-anchor">ARES / NATIONAL INTELLIGENCE</div>', unsafe_allow_html=True)
        st.markdown('<div class="brand">ARES<b>.</b></div><div class="eyebrow">ATMOSPHERIC RISK & EMERGENCY SYSTEM</div>', unsafe_allow_html=True)
        st.markdown('<div class="nav-label">COMMAND CENTRE</div>', unsafe_allow_html=True)

        for name, icon in zip(PAGES, ICONS):
            label = f"{icon}   {name}"
            if st.button(label, key=f"nav_{name}", use_container_width=True):
                st.session_state.ares_page = name
                st.rerun()

        st.markdown("---", unsafe_allow_html=True)
        st.markdown('<div class="pill">● RESEARCH BUILD</div><p style="margin-top:10px">ARES Research Build v0.1<br>Jamaica · Evidence-led prototype</p>', unsafe_allow_html=True)
        st.markdown('<div class="eyebrow" style="margin-top:35px">SYSTEM STATUS</div><div style="font-size:11px;color:#36C98A;margin-top:6px">● DATA MODULES LOADED</div>', unsafe_allow_html=True)

page = st.session_state.ares_page

with main:
    st.markdown("""
    <div class="ares-top">
      <div><div class="brand">ARES<b>.</b> INTELLIGENCE</div>
      <div class="eyebrow">NATIONAL ENVIRONMENTAL & INFRASTRUCTURE MONITORING</div></div>
      <div><div class="top-status">● ASSESSMENT SYSTEM LOADED</div>
      <div class="top-meta">JAMAICA · RESEARCH ENVIRONMENT</div></div>
    </div>
    """, unsafe_allow_html=True)

    # -----------------------------------------------------------------
    # OVERVIEW
    # -----------------------------------------------------------------
    if page == "Overview":
        st.markdown('<div class="section-kicker">WORKSPACE / NATIONAL OPERATIONS</div>', unsafe_allow_html=True)
        st.title("National Intelligence Overview")
        st.markdown('<div class="page-sub">Environmental awareness. Infrastructure resilience. National situational intelligence.</div>', unsafe_allow_html=True)

        metrics = [
            ("MONITORED FACILITIES",total,"Candidate inventory records","#48C8E8"),
            ("OPERATIONAL",operational,"Reported operational status","#36C98A"),
            ("DISRUPTED",disrupted,"Degraded or offline records","#E9B44C"),
            ("ELEVATED EXPOSURE",elevated,"Elevated or higher environmental exposure","#F16C72"),
            ("ACTIVE ALERTS",len(alerts),"Environmental and evidence advisories","#4387F5"),
        ]

        cols = st.columns(5)
        for col,(label,value,desc,color) in zip(cols,metrics):
            with col:
                st.markdown(
                    f'<div class="metric"><div class="k">{label}</div><div class="v">{value}</div><div class="d">{desc}</div><div style="height:3px;width:32px;background:{color};border-radius:3px;margin-top:11px"></div></div>',
                    unsafe_allow_html=True
                )

        st.write("")
        left,right = st.columns([1.85,1],gap="medium")

        with left:
            st.markdown('<div class="panel"><div class="panel-title">NATIONAL INTELLIGENCE MAP</div><div class="panel-sub">Jamaica · candidate critical infrastructure locations</div></div>',unsafe_allow_html=True)

            map_mode = st.segmented_control(
                "Map intelligence layer",
                ["All Intelligence","Weather","Operations","Predictive Risk"],
                default="All Intelligence",
                key="overview_map_mode"
            )

            sector = st.selectbox(
                "Sector filter",
                ["All","Electricity","Water","Telecommunications"],
                key="overview_sector"
            )

            map_df = facilities if sector=="All" else facilities[facilities.sector==sector]

            m = folium.Map(
                location=[18.1096,-77.2975],
                zoom_start=8,
                tiles="CartoDB dark_matter",
                control_scale=True
            )

            palette = {
                "Operational":"#36C98A",
                "Degraded":"#E9B44C",
                "Offline":"#F16C72",
                "Unknown":"#8497AD"
            }

            for _,r in map_df.iterrows():
                if pd.isna(r.latitude) or pd.isna(r.longitude):
                    continue

                status = str(r.operational_status)
                color = palette.get(status,"#8497AD")

                popup = (
                    f"<b>{html.escape(str(r.facility_name))}</b><br>"
                    f"{html.escape(str(r.sector))} · "
                    f"{html.escape(str(r.parish))}<br>"
                    f"Status: {html.escape(status)}<br>"
                    f"<i>Candidate record; verification pending.</i>"
                )

                folium.CircleMarker(
                    [r.latitude,r.longitude],
                    radius=6,
                    color=color,
                    fill=True,
                    fill_color=color,
                    fill_opacity=.9,
                    tooltip=str(r.facility_name),
                    popup=folium.Popup(popup,max_width=280)
                ).add_to(m)

            st_folium(
                m,
                use_container_width=True,
                height=460,
                key="ares_overview_map"
            )

            st.caption(
                f"{len(map_df)} candidate facilities · layer: {map_mode} · "
                "markers indicate reported operational status, not verified live telemetry."
            )

        with right:
            st.markdown('<div class="panel"><div class="panel-title">FACILITY INTELLIGENCE</div><div class="panel-sub">Inventory and evidence posture</div></div>',unsafe_allow_html=True)

            st.metric("Facilities in register",total)
            st.metric("Unknown operational status",unknown)
            st.metric("Unverified coordinates",unverified)
            st.metric("Facilities with elevated exposure",elevated)

            st.markdown(
                '<div class="note">Environmental exposure is not evidence of asset damage or outage. Unknown status remains unknown. Current risk assessments are preliminary screening outputs.</div>',
                unsafe_allow_html=True
            )

        a,b = st.columns(2)

        with a:
            st.markdown('<div class="panel"><div class="panel-title">INFRASTRUCTURE REGISTER</div><div class="panel-sub">Candidate inventory by sector</div></div>',unsafe_allow_html=True)
            st.dataframe(
                facilities.groupby("sector",dropna=False).size().rename("Facilities").reset_index(),
                use_container_width=True,
                hide_index=True
            )

        with b:
            st.markdown('<div class="panel"><div class="panel-title">PRIORITY FACILITIES</div><div class="panel-sub">Ranked by environmental exposure · not failure probability</div></div>',unsafe_allow_html=True)

            if not exposure.empty:
                cols_show = [
                    c for c in [
                        "facility_id",
                        "combined_exposure",
                        "combined_exposure_score",
                        "main_exposure_driver",
                        "exposure_rank"
                    ] if c in exposure
                ]
                st.dataframe(exposure[cols_show].head(8),use_container_width=True,hide_index=True)
            else:
                st.info("No exposure assessments are available.")

        st.markdown('<div class="panel"><div class="panel-title">RECENT ALERTS</div><div class="panel-sub">Generated advisories · analyst review required</div></div>',unsafe_allow_html=True)
        st.dataframe(alerts.head(8),use_container_width=True,hide_index=True)

    # -----------------------------------------------------------------
    # INTELLIGENCE MAP
    # -----------------------------------------------------------------
    elif page == "Intelligence Map":
        st.markdown('<div class="section-kicker">GEOSPATIAL / NATIONAL VIEW</div>',unsafe_allow_html=True)
        st.title("Intelligence Map")

        mode = st.segmented_control(
            "Intelligence layer",
            ["All Intelligence","Weather","Operations","Predictive Risk"],
            default="All Intelligence",
            key="map_mode"
        )

        c1,c2 = st.columns([3,1])

        with c1:
            query = st.text_input(
                "Find a facility, parish or town",
                placeholder="Search facility name, parish or ID"
            )

        with c2:
            sector = st.selectbox(
                "Sector",
                ["All","Electricity","Water","Telecommunications"]
            )

        data = facilities.copy()

        if sector!="All":
            data = data[data.sector==sector]

        if query:
            mask = data.astype(str).apply(
                lambda s:s.str.contains(query,case=False,na=False)
            ).any(axis=1)
            data = data[mask]

        m = folium.Map(
            location=[18.1096,-77.2975],
            zoom_start=8,
            tiles="CartoDB dark_matter"
        )

        for _,r in data.iterrows():
            if pd.isna(r.latitude) or pd.isna(r.longitude):
                continue

            color = {
                "Operational":"#36C98A",
                "Degraded":"#E9B44C",
                "Offline":"#F16C72",
                "Unknown":"#8497AD"
            }.get(str(r.operational_status),"#8497AD")

            folium.CircleMarker(
                [r.latitude,r.longitude],
                radius=7,
                color=color,
                fill=True,
                fill_color=color,
                fill_opacity=.9,
                tooltip=str(r.facility_name)
            ).add_to(m)

        st_folium(
            m,
            use_container_width=True,
            height=610,
            key="ares_full_map"
        )

        st.caption(
            f"{len(data)} candidate records shown · {mode} layer selected. "
            "The current map uses facility inventory coordinates; environmental "
            "layers are not spatially interpolated."
        )

        st.dataframe(data,use_container_width=True,hide_index=True)

    # -----------------------------------------------------------------
    # WEATHER
    # -----------------------------------------------------------------
    elif page == "Weather":
        st.markdown('<div class="section-kicker">ENVIRONMENTAL INTELLIGENCE</div>',unsafe_allow_html=True)
        st.title("Weather & Environmental Conditions")
        st.markdown('<div class="page-sub">NASA POWER gridded daily estimates linked to facility coordinates. Not live station or sensor readings.</div>',unsafe_allow_html=True)

        if environmental.empty:
            st.warning("No environmental observations are stored yet.")
        else:
            env = environmental.copy()
            env["date"] = pd.to_datetime(env["date"],errors="coerce")
            latest = env["date"].max()

            c = st.columns(4)
            c[0].metric("Latest observation",latest.strftime("%d %b %Y") if pd.notna(latest) else "Unknown")
            c[1].metric("Stored observations",len(env))
            c[2].metric("Facilities represented",env["facility_id"].nunique())
            c[3].metric("Days in archive",env["date"].nunique())

            numeric = [
                x for x in [
                    "precipitation_mm_day",
                    "temperature_c",
                    "relative_humidity_percent",
                    "wind_speed_m_s"
                ] if x in env
            ]

            variable = st.selectbox(
                "Environmental variable",
                numeric,
                format_func=lambda x:{
                    "precipitation_mm_day":"Daily precipitation (mm)",
                    "temperature_c":"Temperature (°C)",
                    "relative_humidity_percent":"Relative humidity (%)",
                    "wind_speed_m_s":"Wind speed (m/s)"
                }.get(x,x)
            )

            trend = env.groupby("date")[variable].mean().reset_index().sort_values("date")
            st.line_chart(trend.set_index("date"),use_container_width=True)

            st.dataframe(
                env.sort_values("date",ascending=False).head(30),
                use_container_width=True,
                hide_index=True
            )

            st.markdown(
                '<div class="note">NASA POWER is a gridded reanalysis/satellite-derived product with a publication delay and relatively coarse spatial resolution. Nearby facilities may share similar grid-cell estimates. Rolling thresholds are preliminary and require local calibration.</div>',
                unsafe_allow_html=True
            )

        if not indicators.empty:
            st.subheader("Latest facility environmental indicators")
            st.dataframe(indicators,use_container_width=True,hide_index=True)

    # -----------------------------------------------------------------
    # INFRASTRUCTURE
    # -----------------------------------------------------------------
    elif page == "Infrastructure":
        st.markdown('<div class="section-kicker">ASSET REGISTER / VULNERABILITY EVIDENCE</div>',unsafe_allow_html=True)
        st.title("Infrastructure Intelligence")
        st.markdown('<div class="page-sub">Facility inventory, operational status and available vulnerability evidence.</div>',unsafe_allow_html=True)

        sector = st.selectbox(
            "Infrastructure sector",
            ["All","Electricity","Water","Telecommunications"]
        )

        data = facilities if sector=="All" else facilities[facilities.sector==sector]

        c = st.columns(4)
        c[0].metric("Facilities",len(data))
        c[1].metric("Operational",int((data.operational_status=="Operational").sum()))
        c[2].metric("Degraded / offline",int(data.operational_status.isin(["Degraded","Offline"]).sum()))
        c[3].metric("Unknown status",int((data.operational_status=="Unknown").sum()))

        st.dataframe(data,use_container_width=True,hide_index=True)

        st.subheader("Vulnerability evidence assessment")

        if not vulnerability.empty:
            st.dataframe(vulnerability,use_container_width=True,hide_index=True)

        st.markdown(
            '<div class="note">Vulnerability scoring is incomplete when one or more required evidence components are missing. An unassessed facility is not assumed safe or resilient. Elevation is a terrain-model estimate, not a site survey.</div>',
            unsafe_allow_html=True
        )

    # -----------------------------------------------------------------
    # RISK ASSESSMENT
    # -----------------------------------------------------------------
    elif page == "Risk Assessment":
        st.markdown('<div class="section-kicker">INTEGRATED ASSESSMENT</div>',unsafe_allow_html=True)
        st.title("Risk Assessment")
        st.markdown('<div class="page-sub">Environmental exposure combined with infrastructure vulnerability evidence, with missing evidence kept explicit.</div>',unsafe_allow_html=True)

        if "integrated_assessment_status" in integrated:
            st.dataframe(integrated,use_container_width=True,hide_index=True)
            st.caption(
                "Assessment coverage is shown separately from risk. "
                "A combined risk score is withheld where vulnerability evidence is incomplete."
            )

        st.subheader("Environmental exposure screening")

        if not exposure.empty:
            st.dataframe(exposure,use_container_width=True,hide_index=True)

        st.subheader("Infrastructure vulnerability")

        if not vulnerability.empty:
            st.dataframe(vulnerability,use_container_width=True,hide_index=True)

        st.markdown(
            '<div class="note">These are preliminary research assessments, not validated probabilities of failure, engineering certifications or operational determinations. Exposure describes environmental conditions; it does not prove damage or service disruption.</div>',
            unsafe_allow_html=True
        )

    # -----------------------------------------------------------------
    # SCENARIO SIMULATION
    # -----------------------------------------------------------------
    elif page == "Simulation Centre":
        st.markdown('<div class="section-kicker">SCENARIO INTELLIGENCE / SANDBOX</div>',unsafe_allow_html=True)
        st.title("Scenario Simulation")
        st.markdown('<div class="page-sub">Explore illustrative rainfall and wind inputs. This sandbox does not generate a forecast or validated impact prediction.</div>',unsafe_allow_html=True)

        left,right = st.columns([1,1])

        with left:
            st.markdown('<div class="panel"><div class="panel-title">SCENARIO PARAMETERS</div><div class="panel-sub">Analyst-defined hypothetical conditions</div></div>',unsafe_allow_html=True)

            parish = st.selectbox(
                "Area of interest",
                sorted(facilities["parish"].dropna().astype(str).unique())
            )

            rainfall = st.slider("Rainfall intensity (mm/h)",0,100,20,1)
            wind = st.slider("Sustained wind (km/h)",0,180,70,1)

            duration = st.select_slider(
                "Scenario duration",
                options=[1,3,6,12,24],
                value=6,
                format_func=lambda x:f"{x} hours"
            )

            run = st.button("Run illustrative scenario",use_container_width=True)

        with right:
            st.markdown('<div class="panel"><div class="panel-title">SCENARIO OUTPUT</div><div class="panel-sub">Transparent screening preview · not a forecast</div></div>',unsafe_allow_html=True)

            if run:
                area = facilities[facilities.parish.astype(str)==parish]

                baseline = int(
                    integrated[
                        integrated.facility_id.isin(area.facility_id)
                    ]["combined_exposure"].isin(
                        ["Elevated","High","Very High"]
                    ).sum()
                ) if "combined_exposure" in integrated else 0

                rain_band = "High" if rainfall>=25 else "Moderate" if rainfall>=10 else "Low"
                wind_band = "High" if wind>=60 else "Moderate" if wind>=30 else "Low"

                st.metric("Facilities in selected parish",len(area))
                st.metric("Existing elevated exposure records",baseline)
                st.write(f"**Input rainfall band:** {rain_band}")
                st.write(f"**Input wind band:** {wind_band}")
                st.write(f"**Duration:** {duration} hours")

                st.markdown(
                    '<div class="note">No projected additional assets at risk, outages or availability values are calculated. The current platform lacks a validated scenario impact model and facility-level engineering thresholds.</div>',
                    unsafe_allow_html=True
                )
            else:
                st.info("Set scenario parameters and select Run to display the screening context.")

        st.markdown(
            '<div class="note">Simulation outputs in the visual reference are explicitly illustrative. ARES will only display quantified impacts after a documented, validated model and defensible input evidence are implemented.</div>',
            unsafe_allow_html=True
        )

    # -----------------------------------------------------------------
    # ALERTS
    # -----------------------------------------------------------------
    elif page == "Alerts":
        st.markdown('<div class="section-kicker">EVENT & ADVISORY MANAGEMENT</div>',unsafe_allow_html=True)
        st.title("Alerts & Advisories")
        st.markdown('<div class="page-sub">System-generated environmental exposure and evidence-quality advisories. Analyst review is required.</div>',unsafe_allow_html=True)

        if alerts.empty:
            st.success("No alerts currently generated.")
        else:
            if "priority" in alerts:
                levels = ["All"] + sorted(alerts["priority"].dropna().astype(str).unique())
                level = st.selectbox("Priority",levels)
                shown = alerts if level=="All" else alerts[alerts.priority.astype(str)==level]
            else:
                shown = alerts

            st.metric("Generated advisories",len(alerts))
            st.dataframe(shown,use_container_width=True,hide_index=True)

        st.markdown(
            '<div class="note">An environmental exposure advisory is not a confirmed incident. Operational alerts are generated only from explicit Degraded or Offline records; Unknown status is not treated as an outage.</div>',
            unsafe_allow_html=True
        )

    # -----------------------------------------------------------------
    # REPORTS
    # -----------------------------------------------------------------
    elif page == "Reports":
        st.markdown('<div class="section-kicker">SITUATION REPORTING / EXPORTS</div>',unsafe_allow_html=True)
        st.title("Reports & Data Exports")
        st.markdown('<div class="page-sub">Download current platform datasets for analyst review and further validation.</div>',unsafe_allow_html=True)

        st.subheader("National inventory")
        st.dataframe(facilities,use_container_width=True,hide_index=True)

        st.download_button(
            "Download facility register (CSV)",
            facilities.to_csv(index=False).encode("utf-8"),
            "ares_facility_register.csv",
            "text/csv"
        )

        st.subheader("Integrated assessments")
        st.dataframe(integrated,use_container_width=True,hide_index=True)

        st.download_button(
            "Download integrated assessments (CSV)",
            integrated.to_csv(index=False).encode("utf-8"),
            "ares_integrated_assessments.csv",
            "text/csv"
        )

        st.subheader("Environmental observations")

        st.download_button(
            "Download environmental observations (CSV)",
            environmental.to_csv(index=False).encode("utf-8"),
            "ares_environmental_observations.csv",
            "text/csv"
        )

        st.subheader("Generated alerts")

        st.download_button(
            "Download alerts (CSV)",
            alerts.to_csv(index=False).encode("utf-8"),
            "ares_alerts.csv",
            "text/csv"
        )

        st.markdown(
            '<div class="note">Exports retain the current evidence limitations and data labels. They are research outputs, not operationally verified situation reports.</div>',
            unsafe_allow_html=True
        )

    st.markdown(
        '<div style="border-top:1px solid #20334B;margin-top:28px;padding-top:12px;color:#60758C;font:9px DM Mono,monospace;letter-spacing:1px">ARES INTELLIGENCE · RESEARCH PROTOTYPE · JAMAICA · VERIFY SOURCE DATA BEFORE OPERATIONAL USE</div>',
        unsafe_allow_html=True
    )