# ARES Intelligence (Atmospheric Risk & Emergency System)

|  **Team:**  |  **Status:** Research prototype

ARES is a Streamlit dashboard that joins weather information to a register of 70 power, water and telecom facilities in Jamaica.
It shows which facilities lie in the path of forecast rain and wind or an official Jamaica Met Service alert, raises alerts for them,
and writes an evidence-grounded assessment for any one facility. It is intended for a duty analyst or emergency planner at a
utility or agency who needs to know *which specific assets* a weather event affects, not only which parishes.

> **Research prototype.** ARES shows environmental *exposure* and last-*recorded* status. It does not know whether a facility is
> working right now, does not predict damage or outages, and is not an official warning system. See [Limitations](#limitations-and-disclaimers).

## What it does

| Page | Purpose |
|---|---|
| Overview | National map, key figures, parish weather, priority facilities and recent alerts |
| Intelligence Map | Facilities coloured by recorded status, rainfall or exposure |
| Weather | Live parish forecast, official Met Service alerts, historical context, NASA POWER archive |
| Infrastructure | Asset register, status review, status history, drainage evidence |
| Risk Assessment | Exposure and vulnerability side by side, with the evidence behind each result |
| AI Intelligence | Evidence-grounded assessment for one facility (Gemini, with a rule-based fallback) |
| Simulation Centre | Hypothetical rainfall/wind scenarios and historical storm replay |
| Alerts | Alert queue with acknowledge / investigate / resolve, audit history and email or webhook notifications |
| Reports | PDF situation report and facility report, plus CSV and JSON exports |
| System Health | Feed status, database, backups and configuration checks |

## Quick start

Requires Python 3.10 or newer (developed on 3.13, tested on 3.12).

```bash
git clone <your-repo-url>
cd <repo-folder>
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate      # macOS / Linux
pip install -r requirements.txt
streamlit run app.py
```

The repository includes everything needed to run: the database (`Data/processed/ares_environmental.db`, about 23 MB) and the
historical storm results. No account or key is required.

**Offline mode.** With no internet the app still runs. The live forecast and official alerts show as *unavailable* (never as
"all clear"), stored data is used, and AI assessments fall back to the rule-based engine. Pages may be slow while live feeds time out.

**Optional settings** (environment variables, never stored in the code):

| Variable | Enables |
|---|---|
| `GEMINI_API_KEY` | AI-generated assessments. Without it the rule-based baseline is used |
| `ARES_SMTP_HOST`, `ARES_EMAIL_FROM`, `ARES_EMAIL_TO` (and related) | Email notifications |
| `ARES_WEBHOOK_URL` | Slack, Teams or Discord notifications |

Details for notifications and the scheduled monitor are in [`Docs/monitoring.md`](Docs/monitoring.md).

## Project structure

```
app.py                  Streamlit dashboard (all pages)
ares_monitor.py         Headless monitor: refreshes feeds, updates alerts, sends notifications
config.py               Intentionally empty - configuration is by environment variable
requirements.txt
Modules/                Application logic
    data_loader.py          facility register, status freshness and history
    environmental_*.py      NASA POWER retrieval, storage, rolling indicators
    exposure_assessment.py  rainfall / wind exposure screening
    infrastructure_vulnerability.py   vulnerability evidence scoring
    risk_engine.py          integrates exposure and vulnerability, withholds scores when evidence is incomplete
    live_weather_alerts.py  forecast and official alerts -> facility alerts
    alert_engine.py, alert_management.py, ares_pipeline.py   alert generation, lifecycle, shared pipeline
    ares_ai_*.py, ares_fallback_engine.py, ares_intelligence_service.py   AI assessment and rule-based baseline
    storm_*.py              HURDAT2 storm tracks and facility proximity
    notifications.py, report_builder.py, db_backup.py, system_health.py
Data/
    Demo/facilities.csv     The 70-facility inventory (small demo dataset)
    Raw/                    Raw inputs (facilities_original.csv is empty; see Docs/data_notes.md)
    processed/              SQLite database, storm result tables, audit output
Models/                 Empty on purpose: there are no trained models (see below)
Tests/                  63 unit tests and the assessment evaluation script
Docs/                   data_notes.md, evaluation_results.md, contribution_log.md, data_sources.md, monitoring.md
```

The other `.py` files in the project root are one-off data-preparation and inspection scripts used while building the register.

## Data and model summary

* **Data:** facility inventory supplied by the team; weather from NASA POWER, Open-Meteo and the Jamaica Met Service; storm tracks
  from NOAA HURDAT2; terrain elevation from Copernicus GLO-90. Sources, licences, units and cleaning steps are in
  [`Docs/data_notes.md`](Docs/data_notes.md).
* **No trained model.** ARES uses fixed screening rules (exposure bands, alert thresholds) and, for assessments, an AI model.
  Saved models are therefore not needed and `Models/` is empty.
* **Baseline:** a deterministic rule-based assessment engine (`Modules/ares_fallback_engine.py`) that cites its evidence.
* **AI model:** Google Gemini through the Gemini API. Model names are set in `Modules/ares_ai_engine.py` (`DEFAULT_MODEL`,
  `FALLBACK_MODELS`); confirm they are current before relying on them. Only facility evidence is sent, never personal data.
* **Evaluation:** [`Docs/evaluation_results.md`](Docs/evaluation_results.md) compares the baseline and the AI against the rules ARES sets
  itself. There is no labelled outage data, so predictive accuracy is **not** measured.

## Tests and evaluation

```bash
python -m unittest discover -s Tests -t .             # 63 unit tests, under a few seconds, no network needed
python Tests/evaluate_assessments.py                  # baseline evaluation, works offline
python Tests/evaluate_assessments.py --ai 20          # also run Gemini on 20 facilities (needs GEMINI_API_KEY)
```

## Limitations and disclaimers

* **Exposure is not impact.** Scores describe recent weather at a facility's location, not whether it failed or will fail.
* **Status is last-recorded, not live.** Only 30 of 70 facilities have a recorded status. A status shows as *Ageing* after 14 days
  and *Stale* after 30. *Unknown* is neither an outage nor confirmation of service.
* **Thresholds are screening assumptions**, not validated or sourced from a meteorological standard.
* **Coordinates are unverified** for all 70 facilities, and the forecast is one reference point per parish.
* **Weather alerts from the forecast are advisories**, capped at Warning, and not official warnings. Official alerts are shown as
  issued by the Jamaica Meteorological Service and matched to facilities by parish only.
* **AI output is decision support.** It is not an official warning, an engineering inspection or confirmation of damage.
* **Not for operational use** without independent validation.

**Privacy and safety.** The data describes infrastructure, not people; there is no customer data. The database may contain reviewer
initials typed into the review forms. Secrets are read only from environment variables.

## AI assistance

Parts of this project were written with AI assistance. What was done by whom is recorded in [`Docs/contribution_log.md`](Docs/contribution_log.md).

## Licence

[Add a licence before publishing.] Data remains subject to the terms of its original providers (see `Docs/data_notes.md`).
