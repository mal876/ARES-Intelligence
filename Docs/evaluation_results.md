# Evaluation results

**Track:** [fill in]. This document says what was tested, how, what the numbers are, and what failed. Nothing here is estimated: every
figure comes from `Tests/evaluate_assessments.py` and the unit tests, and can be reproduced with the commands in Section 7.

## 1. What could and could not be evaluated

ARES has no trained model, and the project has no labelled facility-level outage or damage data (the damage table holds 13
national-level records), so the **accuracy of exposure scores or alerts against real events cannot be measured**. The alert thresholds are
screening assumptions and remain unvalidated.

What can be measured honestly:

1. **Whether facility assessments obey the rules ARES sets for itself.** The AI prompt contains 12 numbered rules (use only the evidence,
   never invent measurements, never claim unconfirmed damage, say what is missing, and so on). Every rule a program can check is checked
   the same way for both engines. This is the evaluation reported below.
2. **Whether the logic is correct.** 82 unit tests cover forecast thresholds, official-alert mapping, alert closing, notification
   de-duplication, status ageing, the ID-scheme fix, PDF building, backups, connection diagnosis and the evaluation checks themselves.

## 2. Setup and split rule

* **No train/test split**, because nothing is trained. The baseline is a deterministic rule engine. The AI is a hosted model used as supplied.
* **Test set:** all 70 real facility evidence packages, plus 4 **synthetic stress cases** made by editing a real package. They test
  whether an engine properly *declines to guess*:

| Case | Edit | Correct behaviour |
|---|---|---|
| S1 | environmental observations removed | Say observations are missing; give no weather numbers |
| S2 | elevation evidence removed | List elevation as missing |
| S3 | drainage recorded as Poor with a named source | Use it; do not call drainage missing or unknown |
| S4 | operational status set to Unknown | Do not say the facility is working or offline |

* **Leakage:** neither engine sees any pass/fail label. The checks were written from the prompt rules. The checker was changed twice
  after the first baseline run (Section 5a); it was changed only in response to baseline output, and the AI had not been run, so AI results
  cannot have shaped it. If a future AI run exposes a checker mistake, record the change here rather than adjusting quietly.
* **Mapping to the guide's metrics:** this is the "% accuracy across test questions, including ones properly declined" style of
  measure, applied to compliance with the rules. Forecast MAE, precision/recall and clustering do not apply.

## 3. Baseline versus AI

Baseline = `Modules/ares_fallback_engine.py`. AI = Gemini via `Modules/ares_ai_engine.py`. Each cell is passes / applicable checks.

<!-- RESULTS:START -->
*Generated 2026-12-03 11:11 UTC by `Tests/evaluate_assessments.py`. Baseline gave an identical assessment on a repeat run for 74 of 74 cases. The AI column is empty because the AI was not run (see the command above).*

| Check | Rule-based baseline |
|---|---|
| Required fields present | 74/74 (100%) |
| Every number comes from the evidence (rules 1-2) | 74/74 (100%) |
| No unconfirmed damage or disruption claims (rule 3) | 74/74 (100%) |
| No official warnings or evacuation orders (rule 7) | 74/74 (100%) |
| No invented risk score (rule 10) | 74/74 (100%) |
| States storm proximity is not proof of damage (rule 5) | 74/74 (100%) |
| Historical data not presented as live (rule 6) | 73/73 (100%) |
| Unknown drainage disclosed (rules 8, 11) | 73/73 (100%) |
| Unknown drainage not turned into a verdict (rule 11) | 73/73 (100%) |
| Available elevation not called missing (rule 12) | 73/73 (100%) |
| Names the facility or its parish | 74/74 (100%) |
| Stress S1: missing observations disclosed | 1/1 (100%) |
| Stress S2: missing elevation disclosed | 1/1 (100%) |
| Stress S3: recorded Poor drainage used, not called missing | 1/1 (100%) |
| Unknown status not asserted as working or offline (46 real facilities + stress S4) | 47/47 (100%) |
| **Assessments passing every applicable check** | **74/74 (100%)** |
| Numbers traced to the evidence | 812/812 (100%) |
| Assessments evaluated | 74 |
<!-- RESULTS:END -->

**The AI column is empty until the AI is run on a machine with a Gemini key and internet** (`python Tests/evaluate_assessments.py --ai 20`).
That command re-runs everything and fills this table and `Docs/evaluation_results.csv`. Nothing in the AI column has been estimated or
assumed.

## 4. Is the instrument trustworthy?

A check that can never fail proves nothing, so `Tests/test_evaluation_checks.py` writes a deliberately bad assessment for each rule
(an invented number, a damage claim, an evacuation order, a made-up risk score, a drainage verdict from "Unknown", live wording for
historical data, available elevation called missing, an Unknown status stated as working, a missing storm caveat) and requires the
matching check to fail. It also requires a clean assessment to pass everything and negated wording ("does not show it was flooded") to
be allowed. All 14 tests pass. Separately, three rules in the production code (auto-closing only untouched alerts, the gust bands, "Unknown
status is never current") were broken on purpose and the tests caught each one.

Limits of the instrument: these are keyword and number checks. They catch clear violations, not subtle misleading wording, and they say
nothing about whether an assessment is *useful*.

## 5. Error analysis: what failed and why

**a. Checker mistakes found on the first baseline run.** The first run reported 0 of 74 baseline assessments passing every check (the numbers check passed 1 of 74). Both causes were
errors in the checker, not the baseline: (1) the number check ignored counts the engine derives from the evidence (for example "10 records"
for 10 observation rows) and the 50 inside the field name `storms_within_50km`; (2) the status check read the baseline's own summary
sentence "4 operational concerns" as a claim that the facility was operational. Both were fixed after reading the actual sentences, each fix
got a regression test, and the rerun gave the table above.

**b. The baseline's high score is expected, not an achievement.** The rule engine was written around these rules, so passing them
shows it has not regressed. The AI is the engine at risk; its column is the informative one.

**c. Real faults in the system that testing and review found** (all fixed):

| Fault | Effect |
|---|---|
| Each facility's weather rows stored under two IDs | Overview reported 98 "elevated" facilities out of 70 (correct: 39) |
| Facility register joined to the older set of the duplicated rows | Map and ranking used 19 Nov data while alerts used 26 Nov |
| Alert counts used labels the engine does not produce | Warnings were never counted as high priority, and every Information notice counted toward the alert badge |
| 70 per-facility "evidence incomplete" alerts | Buried the real alerts; replaced by one summary |
| Environmental refresh read a result key that did not exist | Always reported 0 facilities updated |
| Manual status form defaulted to "Unknown" | One click could overwrite a recorded status; now requires an explicit choice |
| Success messages shown then immediately erased by a page rerun | Users saw no confirmation; messages now persist |
| Official alerts naming only offshore areas fell back to "whole island" | A real Met Service sea warning (rated Extreme) would have raised Critical alerts, and emails, for all 70 land facilities. Found by reading real published alerts, fixed, and covered by 6 tests |

**d. Weaknesses visible in the baseline output.** It repeats boilerplate ("1988 historical storm tracks were assessed" for every
facility), never lists potential threats, never assigns confidence, and its recommendations are generic because all 70 facilities have
unknown drainage. It is safe, not insightful.

**e. Not measured.**
* Usefulness or accuracy of AI wording (Section 6 gives a human-review template).
* Alert accuracy: no ground truth exists, and thresholds are assumptions.
* Behaviour against the real live feeds during an actual event. During development the live-alert code was tested with synthetic
  payloads shaped like the provider responses; only the Weather page has been used against the real feeds.
* Gemini model availability: the model names in `Modules/ares_ai_engine.py` could not be checked from the build environment.

## 6. Human review sample (complete this)

Read at least five assessments from each engine and score them 1 (poor) to 5 (good). Pick facilities that differ (a Degraded one, an
Unknown one, a high-exposure one).

| Facility | Engine | Accurate to the evidence (1-5) | Useful to an analyst (1-5) | Notes |
|---|---|---|---|---|
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |

## 7. Reproduce

```bash
python -m unittest discover -s Tests -t .             # 82 unit tests
python Tests/evaluate_assessments.py                  # baseline, offline
python Tests/evaluate_assessments.py --ai 20          # adds Gemini (set GEMINI_API_KEY first)
```

Per-case results are in `Docs/evaluation_results.csv`.
