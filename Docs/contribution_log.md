# Contribution log

## 1. Group roster and roles

| Malik Kymani Dekid | Team Lead, Data and Model Developer, Interface Developer |
| Joshua Micah McKenzie | Data Developer | 
| Andre Roy Phinn | Tester |
| Akeem Damanic Richards | Presenter |
| Prince Mark Steele | Tester |

## 2. Dated activity log (team members)

One row per piece of work. Add commit dates from `git log` where possible.

| Date | Member | What was completed |

| 2026-11-14 | Malik | Initial concept and preliminary deisgns |
| 2026-11-16 | Malik | Proof of concept pitch slides finished |
| 2026-11-17 | Malik |All required libraries downloaded, and initial app.py started |
| 2026-11-18:23 | Malik | Relevant Data Collection and Verification, Modules Creation and Integration |
| 2026-11-23 | Joshua | Data Submission |
| 2026-11-23:25 | Malik | Integration of Malik's and Joshua's Data into one database |
| 2026-11-26:28 | Malik | Further Modules integration and testing, ensured that simulation worked and feedback accurate enough |
| 2026-11-29| Malik | Redesign and Update of the Interface to streamline | 
| 2026-11-29 | Malik | AI integration of Gemini |
| 2026-11-30 | Malik | Provided the full ARES project (application, modules, database) for a complete audit of files, tables and evidence |
| 2026-12-01:02 | Malik | Fixed all issues highlighted in the audit |
| 2026-12-03 | Malik | Ensured that everything worked |

| 2026-12-01 | [Name] | Ran the updated application on their own machine and confirmed it worked |
| [date] | [Name] | [e.g. built the facility inventory and source document] |
| [date] | [Name] | [e.g. original data pipeline, storm analysis, risk engine, AI integration - say which parts were written with AI help] |
| [date] | Malik | [e.g. tested notifications / read through the alert code / rehearsed the demo] |
| [date] | [Name] | [ ] |

## 3. AI assistance disclosure



**Claude (Anthropic), in chat sessions between about 30 November and 3 December 2026, at the team's direction:**

| Work | What Claude did |

| Audit | Read the project, queried the database, and reported what was complete, empty or broken (for example the duplicated weather IDs, stale dates, and all-Unknown status data) |
| Data fixes | Fixed the refresh summary bug and the Jamaica-time stamp, added status age and a status history table |
| Live alerts | Wrote `live_weather_alerts.py`, automatic closing of cleared alerts, and the shared `ares_pipeline.py`; connected the live forecast and official alerts to facility alerts and to the AI evidence |
| Interface | Restyled tables, charts, maps and forms to one theme; rebuilt the Risk Assessment, Alerts, Reports and Simulation pages; added drainage and status forms with safe defaults |
| Operations | Wrote notifications (email and webhook), `ares_monitor.py`, PDF reports, database backups and the System Health page |


**Limits of that help:** Claude had no browser and no internet in its build environment, so the live feeds were exercised with
synthetic payloads and the screens were checked with a headless test runner, not by eye. Claude did not choose the project's
concept, supply the facility data, or run the Gemini evaluation.

**The team's own work:** [State plainly: the concept and requirements; the facility inventory and the source document; the original ARES
application and modules, and which of those parts, if any, were also written with AI help; running, checking and deciding scope.]

