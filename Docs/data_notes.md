# Data notes

This document records where every dataset came from, what is in it, how it was cleaned, and every assumption behind a number ARES
shows. Counts below were read from the project database on 3 December 2026.

**Summary of what is real and what is not:** ARES uses no synthetic operational data. Facility records are team-supplied, weather and
storm data come from the public sources below, and the only synthetic items are labelled hypothetical scenarios (Section 5).

## 1. Datasets, sources and terms

| Dataset | Source | Period | Rows | Terms (confirm before publishing) |
|---|---|---|---|---|
| Facility register (`master_assets`, `Data/Demo/facilities.csv`) | Team-supplied candidate inventory | Compiled Nov 2026 | 70 | Team-created. Not an official register |
| Operational status evidence | `JamaicaARESMasterDataPackage Updated.pdf` (team-supplied document) reviewed into `operational_status_proposals`, plus manual entries | Nov 2026 | 19 proposals | Team-supplied |
| Daily weather observations | NASA POWER, daily point API (T2M, RH2M, WS10M, PRECTOTCORR) | 2026-11-07 to 2026-11-26 | 1,820 | Openly available NASA data; cite the POWER Project and check current terms at power.larc.nasa.gov |
| Live forecast | Open-Meteo Forecast API, 14 parish reference towns | Fetched live, not stored | n/a | CC BY 4.0 data; free API for non-commercial use (check open-meteo.com/en/terms) |
| Historical weather context | Open-Meteo archive API (ERA5 reanalysis) | Fetched on request | n/a | Copernicus Climate Change Service licence; attribution required |
| Official alerts | Jamaica Meteorological Service SmartAlert CAP feed (alert.metservice.gov.jm) | Fetched live | n/a | **Terms not confirmed.** Used as published; check permitted use |
| Terrain elevation | Open-Meteo Elevation API (Copernicus GLO-90, 90 m) | Retrieved Nov 2026 | 70 | Copernicus DEM licence; attribution required |
| Historical storms | NOAA National Hurricane Center HURDAT2 | Atlantic record through the version imported | 1,988 storms, 55,524 track points | US government data, public domain |
| Facility-to-storm results | Derived by ARES (`Data/processed/ares_storm_exposure_results.csv`) | n/a | 139,160 (70 facilities x 1,988 storms) | Derived |
| Historical damage and events | Two public documents on Hurricane Melissa (a statement to Parliament and a financing technical annex) plus a UNEP/UWI report, entered by hand | n/a | 13 damage records, 12 events | Public documents; entered manually, national level only |

Tables that exist but hold no data yet: `drainage_evidence` (0 rows), `storm_hazard_observations` (0 rows), `notification_log`
(0 rows until a notification is sent).

## 2. Schema and units

**`master_assets` (70 rows).** `ares_asset_id` (authoritative ID, e.g. ARES-JAM-004), `facility_name`, `sector` (Electricity 35,
Water 29, Telecommunications 6), `facility_type`, `operator`, `parish` (14 parishes), `latitude`/`longitude` (decimal degrees, WGS84),
`capacity` (empty), `operational_status` (Operational / Degraded / Offline / Unknown), `criticality`, `coordinate_confidence`
(all Unverified), `last_verified`, `source_reference`, `operational_status_source`. Legacy IDs (`JAM-004`) are mapped in
`asset_id_crosswalk` (92 rows).

**`environmental_observations` (1,820 rows).** `date`, `latitude`, `longitude`, `temperature_c` (degrees Celsius), `relative_humidity_percent`
(%), `wind_speed_m_s` (**metres per second**, 10 m height), `precipitation_mm_day` (**millimetres per day**), `data_source`,
`retrieved_at_utc`. These are gridded satellite/model values at each facility's coordinates, not station measurements.

**`facility_elevations` (70 rows).** `elevation_m` (metres above sea level), `elevation_resolution_m` (90).

**`storm_events` (1,988) and `storm_track_points` (55,524).** Wind in **knots** (`maximum_sustained_wind_kt`) and km/h, pressure in hPa,
times in UTC. Track wind is not wind measured at a facility.

**`managed_alerts`, `alert_management_history`, `operational_status_history`, `notification_log`.** Created and written by the app: alert
workflow records, an audit trail, every status change, and every notification attempt.

**Other units used in the app.** Forecast rain in mm over 24 h, gusts in km/h; scenario inputs in mm/h and km/h (converted to mm and m/s
to reuse the exposure bands); distances in km. There is no energy data (kW, kWh, MW) in this project.

## 3. Cleaning and preprocessing

* **Duplicate ID schemes in the weather archive.** Each facility's observations were stored under two IDs (`JAM-001` and `ARES-JAM-001`),
  which doubled every exposure figure (98 "elevated" facilities reported out of 70) and joined the register to older dates. They are
  now mapped onto one ID and the most recently retrieved row per facility and date is kept (`Modules/ares_pipeline.py`, covered by tests).
* **Rolling indicators.** 3-day and 7-day rainfall totals and 7-day maximum wind are computed from the daily rows; a window with
  fewer rows than its length (3 or 7) is left empty rather than estimated.
* **Coordinates and numbers** are coerced to numeric; unreadable values become missing, not zero.
* **Status age.** A status's date is `last_verified` when present, otherwise the time it was recorded, and is labelled *Verified* or
  *Recorded* accordingly. `Unknown` status is never given an age.
* **Storm data.** HURDAT2 records were parsed into events and track points; facility proximity is the great-circle distance to the
  nearest track point (closest approach, and track-point counts within 50, 100 and 250 km). It is track proximity only.
* **Missing evidence is kept missing.** Unknown drainage, missing flood history and missing capacity are never replaced with a default
  or treated as safe.
* **Gaps.** `Data/Raw/facilities_original.csv` is empty in this repository; the inventory lives in `Data/Demo/facilities.csv` and the
  database. All 70 drainage conditions are `Unknown` and have no source.

## 4. Thresholds and assumptions

None of these come from an official standard or have been calibrated against local events. They are screening assumptions chosen by
the team (the exposure bands) or during development (the forecast and status rules).

| Rule | Value | Where |
|---|---|---|
| Rainfall exposure score, 7-day total (mm) | < 10 -> 10; < 25 -> 30; < 50 -> 55; < 100 -> 75; otherwise 100 | `Modules/exposure_assessment.py` |
| Wind exposure score, 7-day maximum (m/s) | < 5 -> 10; < 10 -> 30; < 15 -> 55; < 20 -> 75; otherwise 100 | same |
| Combined exposure | The higher of the rainfall and wind scores; Low < 20, Moderate < 40, Elevated < 60, High < 80, Very High otherwise | same |
| Stored-data freshness | Observations older than 3 days downgrade exposure alerts to Information | `Modules/alert_engine.py` |
| Forecast alert, next 24 h | Rain 25 mm = Advisory, 50 mm = Warning; gusts 60 km/h = Advisory, 90 km/h = Warning; never above Warning | `Modules/live_weather_alerts.py` |
| Official alert severity mapping | Extreme = Critical, Severe = Warning, Moderate = Advisory, Minor = Information | same |
| Status age | Current up to 14 days, Ageing up to 30, Stale beyond | `Modules/data_loader.py` |
| Storm proximity | 50, 100 and 250 km radii around a facility | `Modules/storm_exposure_engine.py` |

Vulnerability is scored from four evidence components (elevation, drainage, flood history, facility type). With any missing, the result
is labelled Incomplete and a combined risk score is withheld. Currently every facility is Incomplete (2 of 4 components).

## 5. What is simulated or synthetic

* **Simulation Centre scenarios** are analyst-chosen hypothetical inputs, labelled as scenarios, never as forecasts.
* **Evaluation stress cases** (4) are real evidence packages deliberately edited to test behaviour, labelled `S1`-`S4` in
  `Docs/evaluation_results.md`.
* **Test fixtures** in `Tests/` are small invented tables used only by the unit tests.

No customer names, addresses, tariffs or telemetry exist in this project, real or invented. Facility names and operators refer to real
organisations but come from a team-supplied candidate inventory that has not been verified against any official record.

## 6. Privacy

No personal data about customers or members of the public. Free-text fields (`reviewed_by`, `performed_by`, `assigned_to`) hold
whatever the team typed, currently initials and role labels. Check them before sharing the database publicly.

## 7. Known gaps

All 70 coordinates are unverified; 46 of 70 facilities have no recorded status; no drainage or flood-history evidence is recorded;
forecast values are for one reference point per parish; and no labelled facility-level outage or damage data exists, so alert thresholds
cannot be validated. Full list and the evaluation of what was tested are in `Docs/evaluation_results.md`.
