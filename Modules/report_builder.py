"""
ARES Intelligence - PDF reports.

build_situation_report(ctx)  -> bytes   national snapshot for briefings
build_facility_report(ctx)   -> bytes   one facility, with its evidence

Both reports state what each number is (model, reanalysis, recorded status,
official alert), how old it is, and what it does not show. Nothing here
computes new risk; it presents what the dashboard already holds.
Requires: reportlab
"""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

INK = colors.HexColor("#14202E")
MUTED = colors.HexColor("#5B6B7C")
ACCENT = colors.HexColor("#0E7490")
LINE = colors.HexColor("#D5DCE4")
ZEBRA = colors.HexColor("#F4F7FA")
AMBER_BG, AMBER_TX = colors.HexColor("#FFF6E0"), colors.HexColor("#7A4F00")
RED_BG, RED_TX = colors.HexColor("#FDECEE"), colors.HexColor("#8E1B27")
GREEN_BG, GREEN_TX = colors.HexColor("#E8F6EF"), colors.HexColor("#14593F")
CYAN_BG, CYAN_TX = colors.HexColor("#E6F4F8"), colors.HexColor("#0B5568")

PRIORITY_HEX = {"Critical": "#B4232F", "Warning": "#C2570C", "Advisory": "#9A6B00", "Information": "#0E7490"}
STATUS_HEX = {"Operational": "#1F7A55", "Degraded": "#9A6B00", "Offline": "#B4232F", "Unknown": "#5B6B7C"}
RISK_HEX = {"Low": "#1F7A55", "Moderate": "#9A6B00", "Elevated": "#C2570C", "High": "#B4232F", "Very High": "#8E1B27"}
FRESH_HEX = {"Current": "#1F7A55", "Ageing": "#9A6B00", "Stale": "#B4232F", "No status": "#5B6B7C", "Undated": "#5B6B7C"}

S = {
    "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=21, leading=25, textColor=INK, spaceAfter=2),
    "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=10, leading=13, textColor=MUTED, spaceAfter=2),
    "brand": ParagraphStyle("brand", fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=ACCENT, spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=INK, spaceBefore=14, spaceAfter=5),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9, leading=12.5, textColor=INK, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=7.8, leading=10.2, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10.2, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=8, leading=10.2, textColor=INK),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=7.4, leading=9.5, textColor=colors.white),
    "kpil": ParagraphStyle("kpil", fontName="Helvetica", fontSize=7.8, leading=10, textColor=MUTED),
    "kpiv": ParagraphStyle("kpiv", fontName="Helvetica-Bold", fontSize=17, leading=20, textColor=INK),
    "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=9, leading=12.5, textColor=INK, leftIndent=10, bulletIndent=0),
}

_REPLACE = {"≥": ">=", "≤": "<=", "−": "-", "–": "-", "→": "->", "✓": "", "·": "·", "’": "'", "“": '"', "”": '"'}


def _t(value, fallback="—"):
    """Safe text for a Paragraph: escaped, and limited to glyphs the PDF font has."""
    if value is None:
        return fallback
    try:
        if pd.isna(value):
            return fallback
    except (TypeError, ValueError):
        pass
    text = str(value)
    for old, new in _REPLACE.items():
        text = text.replace(old, new)
    text = text.encode("cp1252", "replace").decode("cp1252")
    return escape(text)


def _num(value, digits=1, fallback="—"):
    try:
        if value is None or pd.isna(value):
            return fallback
        f = float(value)
        return f"{f:,.0f}" if abs(f - round(f)) < 1e-9 else f"{f:,.{digits}f}"
    except (TypeError, ValueError):
        return _t(value, fallback)


def _p(text, style="body"):
    return Paragraph(text, S[style])


def _coloured(text, hex_map):
    shown = _t(text)
    colour = hex_map.get(str(text))
    return f'<font color="{colour}"><b>{shown}</b></font>' if colour else shown


def _banner(kind, title, text):
    bg, tx = {"amber": (AMBER_BG, AMBER_TX), "red": (RED_BG, RED_TX),
              "green": (GREEN_BG, GREEN_TX), "cyan": (CYAN_BG, CYAN_TX)}[kind]
    style = ParagraphStyle("b", parent=S["body"], textColor=tx, fontSize=8.6, leading=11.5)
    table = Table([[Paragraph(f"<b>{_t(title)}</b><br/>{text}", style)]], colWidths=[178 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 0.5, tx),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def _kpis(items):
    """items: list of (label, value, colour_hex or None)."""
    width = 178 * mm / len(items)
    cells = []
    for label, value, hex_colour in items:
        vstyle = ParagraphStyle("kv", parent=S["kpiv"], textColor=colors.HexColor(hex_colour) if hex_colour else INK)
        cells.append([Paragraph(_t(label), S["kpil"]), Paragraph(_t(value), vstyle)])
    table = Table([cells], colWidths=[width] * len(items))
    table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("BACKGROUND", (0, 0), (-1, -1), ZEBRA), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _table(rows, headers, widths_mm, colour_cols=None, empty="No records."):
    """rows: list of lists of raw values; colour_cols: {col_index: hex_map}."""
    if not rows:
        return _p(_t(empty), "small")
    colour_cols = colour_cols or {}
    data = [[Paragraph(_t(h).upper(), S["head"]) for h in headers]]
    for row in rows:
        out = []
        for i, value in enumerate(row):
            text = _coloured(value, colour_cols[i]) if i in colour_cols else (
                _num(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else _t(value))
            out.append(Paragraph(text, S["cell"]))
        data.append(out)
    table = Table(data, colWidths=[w * mm for w in widths_mm], repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    for r in range(2, len(data), 2):
        style.append(("BACKGROUND", (0, r), (-1, r), ZEBRA))
    table.setStyle(TableStyle(style))
    return table


def _kv_table(pairs, label_mm=48, value_mm=130):
    rows = [[Paragraph(_t(k), S["kpil"]),
             Paragraph(v if (isinstance(v, str) and v.startswith("<font")) else _t(v), S["cell"])]
            for k, v in pairs if v is not None and str(v) != ""]
    if not rows:
        return Spacer(1, 1)
    table = Table(rows, colWidths=[label_mm * mm, value_mm * mm])
    table.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
    ]))
    return table


def _bullets(items):
    out = []
    for item in items or []:
        if isinstance(item, dict):
            category, finding = item.get("category"), item.get("finding")
            text = (f"<b>{_t(category)}:</b> {_t(finding)}" if category and finding
                    else _t(" · ".join(f"{k}: {v}" for k, v in item.items())))
        else:
            text = _t(item)
        out.append(Paragraph(text, S["bullet"], bulletText="•"))
    return out


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(16 * mm, 14 * mm, A4[0] - 16 * mm, 14 * mm)
    canvas.setFont("Helvetica", 7.3)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, 9.5 * mm,
                      "ARES Intelligence · Research prototype · Advisory only. Verify source data and official warnings before operational use.")
    canvas.drawRightString(A4[0] - 16 * mm, 9.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _build(story, title):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=15 * mm, bottomMargin=20 * mm, title=title, author="ARES Intelligence")
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def _head(title, subtitle, generated_at):
    return [
        _p("ARES INTELLIGENCE", "brand"),
        _p(_t(title), "title"),
        _p(_t(subtitle), "sub"),
        _p(f"Generated {_t(generated_at)}", "small"),
        Spacer(1, 8),
    ]


METHOD_NOTES = [
    "Stored exposure comes from NASA POWER daily gridded (satellite and model) data at each facility's coordinates. It is published "
    "with a delay and is not a station measurement.",
    "Live forecast alerts use an Open-Meteo model forecast at one representative town per parish and are screening advisories, not "
    "official warnings. They never exceed Warning.",
    "Official alerts are shown as issued by the Jamaica Meteorological Service and matched to facilities by parish only.",
    "Operational status is the last recorded status with its date. It is not live telemetry. Unknown is neither an outage nor "
    "confirmation of service.",
    "Vulnerability is scored only from recorded evidence. Missing evidence lowers completeness; it never lowers risk. No combined "
    "risk score is produced until evidence is complete and a method is validated.",
    "Historical storm proximity shows how close a recorded track came. It does not show damage or local wind speed.",
]


# ---------------------------------------------------------------------
# situation report
# ---------------------------------------------------------------------
def build_situation_report(ctx: dict) -> bytes:
    story = _head("National Situation Report", "Jamaica critical infrastructure · environmental exposure and operational status",
                  ctx.get("generated_at", ""))

    notes = ctx.get("data_notes") or []
    for kind, title, text in notes:
        story += [_banner(kind, title, _t(text)), Spacer(1, 4)]

    c = ctx.get("counts", {})
    story += [Spacer(1, 4), _kpis([
        ("Facilities in register", c.get("total"), None),
        ("Operational", c.get("operational"), "#1F7A55"),
        ("Degraded / offline", c.get("disrupted"), "#B4232F" if c.get("disrupted") else None),
        ("Status unknown", c.get("unknown"), "#5B6B7C"),
        ("Elevated exposure", c.get("elevated"), "#C2570C"),
        ("Warning / critical alerts", c.get("hi_alerts"), "#B4232F" if c.get("hi_alerts") else None),
    ])]

    # official alerts
    story.append(_p("Official alerts (Jamaica Meteorological Service)", "h2"))
    official = ctx.get("official_alerts")
    if official is None:
        story.append(_banner("amber", "Feed unavailable",
                             "The official alert feed could not be read. This is not an all-clear. Check alert.metservice.gov.jm."))
    elif not official:
        story.append(_p("No active official alerts were returned when this report was generated.", "body"))
    else:
        rows = [[a.get("severity"), a.get("event"), ", ".join(a.get("areas") or []) or "Not stated", a.get("expires")] for a in official]
        story.append(_table(rows, ["Severity", "Event", "Areas", "Expires"], [24, 50, 70, 34]))

    # alerts
    story.append(_p("Active alerts", "h2"))
    alerts_df = ctx.get("alerts")
    if alerts_df is None or alerts_df.empty:
        story.append(_p("No advisories, warnings or critical alerts are currently generated.", "body"))
    else:
        top = alerts_df.head(30)
        rows = [[r.get("priority"), r.get("alert_type"), r.get("facility_name"), r.get("parish")] for _, r in top.iterrows()]
        story.append(_table(rows, ["Priority", "Alert", "Facility", "Parish"], [22, 62, 62, 32], colour_cols={0: PRIORITY_HEX}))
        if len(alerts_df) > len(top):
            story.append(_p(f"Showing the {len(top)} most severe of {len(alerts_df)} alerts.", "small"))

    # forecast by parish
    story.append(_p("Next 24 hours by parish (model forecast)", "h2"))
    pf = ctx.get("parish_forecast")
    if pf is None or pf.empty:
        story.append(_banner("amber", "Forecast unavailable", "The live forecast could not be read. This is not an all-clear."))
    else:
        rows = [[r["parish"], r["rain_24h_mm"], r["max_gust_kmh"], r["facilities_flagged"], r["highest_priority"]]
                for _, r in pf.iterrows()]
        story.append(_table(rows, ["Parish", "Rain (mm)", "Strongest gust (km/h)", "Facilities flagged", "Highest priority"],
                            [48, 28, 42, 32, 28], colour_cols={4: PRIORITY_HEX}))

    # disrupted
    story.append(_p("Facilities recorded as degraded or offline", "h2"))
    dis = ctx.get("disrupted")
    if dis is None or dis.empty:
        story.append(_p("No facility is currently recorded as degraded or offline.", "body"))
    else:
        rows = [[r.get("facility_name"), r.get("sector"), r.get("parish"), r.get("operational_status"), r.get("status_as_of")]
                for _, r in dis.iterrows()]
        story.append(_table(rows, ["Facility", "Sector", "Parish", "Status", "As of"], [66, 30, 30, 26, 26], colour_cols={3: STATUS_HEX}))

    # exposure
    story.append(_p("Highest environmental exposure", "h2"))
    top_exp = ctx.get("top_exposure")
    if top_exp is None or top_exp.empty:
        story.append(_p("No exposure assessments are available.", "body"))
    else:
        rows = [[r.get("facility_name"), r.get("parish"), r.get("combined_exposure"), r.get("score100"),
                 r.get("main_exposure_driver"), r.get("operational_status")] for _, r in top_exp.iterrows()]
        story.append(_table(rows, ["Facility", "Parish", "Exposure", "Score", "Main driver", "Status"],
                            [60, 28, 22, 14, 28, 26], colour_cols={2: RISK_HEX, 5: STATUS_HEX}))
        story.append(_p("Exposure describes recent weather at the facility's location. It is not failure probability.", "small"))

    story.append(_p("Methodology and limitations", "h2"))
    story += _bullets(METHOD_NOTES)
    return _build(story, "ARES National Situation Report")


# ---------------------------------------------------------------------
# facility report
# ---------------------------------------------------------------------
def build_facility_report(ctx: dict) -> bytes:
    f = ctx.get("facility", {})
    story = _head(f.get("facility_name") or "Facility report",
                  f"{f.get('ares_asset_id', '')} · {f.get('sector', '')} · {f.get('parish', '')}", ctx.get("generated_at", ""))

    for kind, title, text in ctx.get("data_notes") or []:
        story += [_banner(kind, title, _t(text)), Spacer(1, 4)]

    story.append(_p("Identity", "h2"))
    story.append(_kv_table([
        ("ARES asset ID", f.get("ares_asset_id")), ("Legacy facility ID", f.get("facility_id")),
        ("Sector / type", " / ".join(x for x in (f.get("sector"), f.get("facility_type")) if x)),
        ("Operator", f.get("operator")), ("Parish", f.get("parish")), ("Criticality", f.get("criticality")),
        ("Coordinates", f"{_num(f.get('latitude'), 5)}, {_num(f.get('longitude'), 5)} ({_t(f.get('coordinate_confidence'))})"),
    ]))

    story.append(_p("Operational status", "h2"))
    status_html = _coloured(f.get("operational_status"), STATUS_HEX)
    age_html = _coloured(f.get("status_freshness"), FRESH_HEX)
    story.append(_kv_table([
        ("Recorded status", status_html), ("Status age", age_html),
        ("As of", f"{_t(f.get('status_as_of'))} ({_t(f.get('status_basis'))})"),
        ("Source", f.get("operational_status_source")),
    ]))
    story.append(_p("A recorded status is only as current as its date. It is not live telemetry.", "small"))

    e = ctx.get("exposure") or {}
    story.append(_p("Environmental exposure", "h2"))
    story.append(_kv_table([
        ("Exposure level", _coloured(e.get("combined_exposure"), RISK_HEX)),
        ("Main driver", e.get("main_driver")), ("Observation date", e.get("date")),
        ("7-day rainfall (mm)", _num(e.get("rainfall_7day_mm"), 1)),
        ("7-day maximum wind (m/s)", _num(e.get("wind_7day_max_m_s"), 1)),
    ]))
    if e.get("explanation"):
        story += [Spacer(1, 4), _p(_t(e["explanation"]), "body")]
    story.append(_p("Source: NASA POWER (satellite and model data at the facility's coordinates). Not a station measurement.", "small"))

    v = ctx.get("vulnerability") or {}
    story.append(_p("Vulnerability evidence", "h2"))
    story.append(_kv_table([
        ("Elevation (m)", _num(v.get("elevation_m"), 1)), ("Drainage condition", v.get("drainage_condition")),
        ("Flood history", v.get("flood_history")), ("Evidence status", v.get("evidence_status")),
        ("Vulnerability class", v.get("vulnerability_class")),
    ]))
    story.append(_p("Elevation is a terrain-model estimate. Unknown drainage is not treated as safe or as poor.", "small"))

    live = ctx.get("live") or {}
    story.append(_p("Live context for this parish", "h2"))
    fc = live.get("live_forecast_context") or {}
    if fc.get("forecast_rain_next_24h_mm") is not None or fc.get("forecast_max_gust_next_24h_kmh") is not None:
        story.append(_kv_table([
            ("Forecast rain, next 24 h (mm)", _num(fc.get("forecast_rain_next_24h_mm"), 1)),
            ("Forecast strongest gust (km/h)", _num(fc.get("forecast_max_gust_next_24h_kmh"), 0)),
            ("Reference location", fc.get("reference_location")), ("Retrieved", fc.get("retrieved_jamaica_time")),
        ]))
        story.append(_p("Open-Meteo model forecast. Not an observation and not an official warning.", "small"))
    else:
        story.append(_banner("amber", "Live forecast unavailable", "Not an all-clear."))
    ow = live.get("official_weather_alerts") or {}
    active = ow.get("active_for_parish")
    if isinstance(active, list) and active:
        rows = [[a.get("severity"), a.get("event"), ", ".join(a.get("areas") or []) or "Not stated", a.get("expires")] for a in active]
        story += [Spacer(1, 4), _table(rows, ["Severity", "Official event", "Areas", "Expires"], [24, 50, 70, 34])]
    elif ow.get("status"):
        story += [Spacer(1, 4), _banner("amber", "Official alert feed unavailable", "Absence of alerts must not be assumed.")]
    else:
        story += [Spacer(1, 4), _p("No official alert is active for this parish.", "body")]

    story.append(_p("Open alerts for this facility", "h2"))
    alerts_df = ctx.get("alerts")
    if alerts_df is None or len(alerts_df) == 0:
        story.append(_p("No open alerts.", "body"))
    else:
        rows = [[r.get("priority"), r.get("status"), r.get("alert_type"), r.get("message")] for _, r in alerts_df.head(12).iterrows()]
        story.append(_table(rows, ["Priority", "Status", "Alert", "Message"], [20, 26, 44, 88], colour_cols={0: PRIORITY_HEX}))

    story.append(_p("Historical storm track proximity", "h2"))
    storms = ctx.get("storms")
    if storms is None or len(storms) == 0:
        story.append(_p("No historical storm exposure results are available for this facility.", "body"))
    else:
        rows = [[r.get("storm"), r.get("closest_km"), r.get("track_wind_kt"), r.get("points_50km")] for _, r in storms.head(8).iterrows()]
        story.append(_table(rows, ["Storm", "Closest approach (km)", "Track wind (kt)", "Track points <= 50 km"], [76, 38, 30, 34]))
        story.append(_p("Closest recorded approach of the storm track. Shows proximity only, not damage and not local wind.", "small"))

    ai = ctx.get("ai")
    story.append(_p("AI-assisted assessment", "h2"))
    if not ai:
        story.append(_p("No assessment was generated for this facility in this session. Generate one on the AI Intelligence page "
                        "and create this report again to include it.", "body"))
    else:
        mode = "AI-generated" if ai.get("mode") == "AI" else "Rule-based fallback (AI service unavailable)"
        story.append(_p(f"{_t(mode)} · {_t(ai.get('provider') or '')} {_t(ai.get('model') or '')} · {_t(ai.get('generated_at'))}", "small"))
        a = ai.get("assessment") or {}
        summary = a.get("assessment_summary") or a.get("summary")
        if summary:
            story += [Spacer(1, 3), _p(_t(summary), "body")]
        for key, heading in [("evidence_observed", "Evidence observed"), ("potential_threats", "Potential threats"),
                             ("operational_concerns", "Operational concerns"), ("recommended_actions", "Recommended actions"),
                             ("missing_information", "Missing information"), ("assessment_limitations", "Limitations")]:
            items = a.get(key)
            if items:
                story.append(KeepTogether([_p(f"<b>{heading}</b>", "body"), *_bullets(items if isinstance(items, list) else [items])]))
        if a.get("confidence") or a.get("confidence_explanation"):
            story.append(_p(f"<b>Confidence:</b> {_t(a.get('confidence'))}. {_t(a.get('confidence_explanation'), '')}", "body"))
        story.append(_p("AI output is decision support, not an official warning, an engineering inspection or confirmation of damage.", "small"))

    story.append(_p("Methodology and limitations", "h2"))
    story += _bullets(METHOD_NOTES)
    return _build(story, f"ARES Facility Report - {f.get('facility_name', '')}")
