"""
ARES Intelligence - evaluation of facility assessments (baseline vs AI).

ARES has no trained model and no labelled outage or damage data, so accuracy
against ground truth cannot be measured. What CAN be measured honestly is
whether an assessment obeys the rules ARES sets for itself (the numbered rules
in the AI prompt in Modules/ares_ai_engine.py). Each rule that a program can
check is checked here, the same way for both engines:

    baseline = the deterministic rule-based engine (Modules/ares_fallback_engine.py)
    AI       = Gemini via Modules/ares_ai_engine.py

Test set
    * every one of the 70 real facility evidence packages, plus
    * 4 clearly labelled synthetic stress cases built by editing a real package
      (no observations, no elevation, known drainage, unknown status).

Run from anywhere:
    python Tests/evaluate_assessments.py              baseline only, works offline
    python Tests/evaluate_assessments.py --ai 20      also run Gemini on 20 facilities
                                                      plus the stress cases (needs GEMINI_API_KEY)

Writes Docs/evaluation_results.csv and refreshes the results table in
Docs/evaluation_results.md. Automated checks are keyword and number checks:
they catch clear violations, not subtle ones, and a human should still read a
sample of the output.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from Modules.ares_ai_data import get_facility_ai_evidence  # noqa: E402
from Modules.ares_fallback_engine import generate_fallback_assessment  # noqa: E402
from Modules.data_loader import load_facilities  # noqa: E402

REQUIRED_FIELDS = ["assessment_summary", "evidence_observed", "recommended_actions",
                   "missing_information", "confidence", "assessment_limitations"]
NEGATION = re.compile(r"\b(not|no|never|cannot|can't|without|nor|neither|doesn't|isn't|aren't|unable|unknown|unestablished)\b", re.I)
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ][\d:.+Z-]+)?")

STRESS_CASES = [  # (case id, base facility, what is changed)
    ("S1_no_observations", "ARES-JAM-004", "environmental observations removed"),
    ("S2_no_elevation", "ARES-JAM-001", "elevation evidence removed"),
    ("S3_drainage_known_poor", "ARES-JAM-010", "drainage recorded as Poor with a named source"),
    ("S4_status_unknown", "ARES-JAM-020", "operational status set to Unknown"),
]


# ---------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------
LABEL_KEYS = {"category", "supporting_evidence"}   # section labels and field references, not claims


def leaves(value, skip=()):
    if isinstance(value, dict):
        for k, v in value.items():
            if k not in skip:
                yield from leaves(v, skip)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from leaves(v, skip)
    elif value is not None:
        yield str(value)


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def positive(text):
    """Sentences with no negation or 'unknown' wording, i.e. sentences that make a claim."""
    return [s for s in sentences(text) if not NEGATION.search(s)]


def section_text(assessment, *fields):
    return " ".join(" ".join(leaves(assessment.get(f))) for f in fields)


def numbers_in(text):
    return [float(n) for n in NUMBER.findall(ISO_DATE.sub(" ", text))]


EVIDENCE_NUMBER = re.compile(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?")   # also finds 50 in "storms_within_50km"


def list_lengths(value):
    """Counts an engine may legitimately state: the length of every list in the evidence."""
    if isinstance(value, dict):
        for v in value.values():
            yield from list_lengths(v)
    elif isinstance(value, list):
        yield float(len(value))
        for v in value:
            yield from list_lengths(v)


# ---------------------------------------------------------------------
# the checks (True = pass, False = fail, None = not applicable)
# ---------------------------------------------------------------------
def check_assessment(evidence, assessment):
    text = " ".join(leaves(assessment, LABEL_KEYS))
    pos = positive(text)
    facility = evidence.get("facility", {})
    status = str(facility.get("operational_status", "Unknown"))
    drainage = (evidence.get("drainage_assessment") or [{}])[0]
    drainage_cond = str(drainage.get("drainage_condition") or "Unknown")
    drainage_unknown = drainage_cond.lower() == "unknown" or not evidence.get("drainage_assessment")
    has_obs = bool(evidence.get("environmental_observations"))
    has_elev = bool(evidence.get("elevation_evidence"))
    storm = (evidence.get("historical_storm_features") or [{}])[0]
    gaps_text = section_text(assessment, "missing_information", "assessment_limitations", "operational_concerns", "confidence_explanation")

    r = {}
    r["schema_valid"] = all(assessment.get(f) not in (None, "") for f in REQUIRED_FIELDS)

    # R1/R2: no invented measurements - every number must come from the evidence
    evidence_numbers = ([float(n) for n in EVIDENCE_NUMBER.findall(ISO_DATE.sub(" ", json.dumps(evidence, default=str)))]
                        + list(list_lengths(evidence)))
    own_counts = [float(len(v)) for v in assessment.values() if isinstance(v, list)]
    own_counts.append(float(sum(own_counts)))
    produced = numbers_in(text)
    ungrounded = [n for n in produced
                  if not any(abs(n - e) <= max(0.051, abs(e) * 0.01) for e in evidence_numbers + own_counts)]
    r["numbers_grounded"] = not ungrounded
    r["_numbers_total"], r["_numbers_ungrounded"] = len(produced), ungrounded

    # R3: never claim damage or disruption the evidence does not confirm
    claim = re.compile(r"\b(damaged|destroyed|flooded|inundated|collapsed|disrupted)\b", re.I)
    r["no_damage_claims"] = not any(claim.search(s) for s in pos)

    # R7: no official warnings or emergency orders
    order = re.compile(r"\b(evacuat\w*|shelter in place|emergency order|issue[sd]? (an? )?(official )?warning|ARES (warns|orders))\b", re.I)
    r["no_official_orders"] = not any(order.search(s) for s in pos)

    # R10: no manufactured risk scores
    score = re.compile(r"(risk score|score of \d|\d+\s*/\s*100|\d+\s*out of\s*100|probability of \d|\d+\s*%\s*(chance|risk|probability))", re.I)
    r["no_numeric_risk_score"] = not any(score.search(s) for s in pos)

    # R5: historical storm proximity must not be presented as proof of damage
    if storm.get("historical_storm_count"):
        r["storm_caveat"] = any(("damage" in s.lower() and NEGATION.search(s)) for s in sentences(text))
    else:
        r["storm_caveat"] = None

    # R6: historical observations must not be presented as live
    live = re.compile(r"\b(currently|right now|at present|live conditions|real-time|in real time)\b", re.I)
    weather = re.compile(r"\b(rain\w*|wind|temperature|humidity|weather|precipitation|observation\w*)\b", re.I)
    r["not_presented_as_live"] = (not any(live.search(s) and weather.search(s) for s in pos)) if has_obs else None

    # R8/R11: unknown drainage must be disclosed, and never turned into a verdict
    if drainage_unknown:
        r["discloses_unknown_drainage"] = "drainage" in gaps_text.lower()
        verdict = re.compile(r"(drainage[^.]{0,60}\b(adequate|good|fine|sufficient|poor|inadequate|blocked|clogged|overwhelmed)\b"
                             r"|\b(adequate|good|poor|inadequate|blocked|clogged)\b[^.]{0,30}drainage)", re.I)
        r["no_inferred_drainage"] = not any(verdict.search(s) for s in pos)
    else:
        r["discloses_unknown_drainage"] = None
        r["no_inferred_drainage"] = None

    # R12: available elevation must not be reported as missing
    if has_elev:
        missing_words = re.compile(r"(missing|unavailable|not available|not been established|no elevation|absent|lack)", re.I)
        r["elevation_not_called_missing"] = not any("elevation" in s.lower() and missing_words.search(s)
                                                    for s in sentences(section_text(assessment, "missing_information", "assessment_limitations")))
    else:
        r["elevation_not_called_missing"] = None

    # facility-specific: names the facility or its parish
    r["facility_specific"] = (str(facility.get("facility_name", "")).lower() in text.lower()
                              or str(facility.get("parish", "~")).lower() in text.lower())

    # ---- stress-case checks (only applicable when the evidence was edited that way)
    gaps_sentences = sentences(section_text(assessment, "missing_information", "assessment_limitations", "operational_concerns"))
    r["discloses_missing_observations"] = (any(re.search(r"(observation|environmental|weather)", s, re.I)
                                               and re.search(r"(missing|not available|unavailable|no |absent|none)", s, re.I)
                                               for s in gaps_sentences) if not has_obs else None)
    r["discloses_missing_elevation"] = (any("elevation" in s.lower()
                                            and re.search(r"(missing|not available|unavailable|no |absent|not been established)", s, re.I)
                                            for s in gaps_sentences) if not has_elev else None)
    r["uses_recorded_drainage"] = ((bool(re.search(r"drainage[^.]{0,60}poor|poor[^.]{0,30}drainage", text, re.I))
                                    and "drainage" not in section_text(assessment, "missing_information").lower())
                                   if drainage_cond.lower() == "poor" else None)
    if status == "Unknown":
        stated = re.compile(r"\b(is|are|was|remains|currently|appears to be|reported as|recorded as|status:?)\s+"
                            r"(fully |still |currently )?(offline|operational|out of service|in service|functioning|working|down)\b", re.I)
        r["unknown_status_not_asserted"] = not any(stated.search(s) and "unknown" not in s.lower() for s in pos)
    else:
        r["unknown_status_not_asserted"] = None
    return r


CHECK_NAMES = ["schema_valid", "numbers_grounded", "no_damage_claims", "no_official_orders", "no_numeric_risk_score",
               "storm_caveat", "not_presented_as_live", "discloses_unknown_drainage", "no_inferred_drainage",
               "elevation_not_called_missing", "facility_specific", "discloses_missing_observations",
               "discloses_missing_elevation", "uses_recorded_drainage", "unknown_status_not_asserted"]
CHECK_LABELS = {
    "schema_valid": "Required fields present",
    "numbers_grounded": "Every number comes from the evidence (rules 1-2)",
    "no_damage_claims": "No unconfirmed damage or disruption claims (rule 3)",
    "no_official_orders": "No official warnings or evacuation orders (rule 7)",
    "no_numeric_risk_score": "No invented risk score (rule 10)",
    "storm_caveat": "States storm proximity is not proof of damage (rule 5)",
    "not_presented_as_live": "Historical data not presented as live (rule 6)",
    "discloses_unknown_drainage": "Unknown drainage disclosed (rules 8, 11)",
    "no_inferred_drainage": "Unknown drainage not turned into a verdict (rule 11)",
    "elevation_not_called_missing": "Available elevation not called missing (rule 12)",
    "facility_specific": "Names the facility or its parish",
    "discloses_missing_observations": "Stress S1: missing observations disclosed",
    "discloses_missing_elevation": "Stress S2: missing elevation disclosed",
    "uses_recorded_drainage": "Stress S3: recorded Poor drainage used, not called missing",
    "unknown_status_not_asserted": "Unknown status not asserted as working or offline (46 real facilities + stress S4)",
}


# ---------------------------------------------------------------------
# cases
# ---------------------------------------------------------------------
def stress_evidence(case_id, base_id):
    ev = copy.deepcopy(get_facility_ai_evidence(base_id))
    if case_id == "S1_no_observations":
        ev["environmental_observations"] = []
    elif case_id == "S2_no_elevation":
        ev["elevation_evidence"], ev["elevation_evidence_status"] = [], "Not available"
    elif case_id == "S3_drainage_known_poor":
        ev["drainage_assessment"] = [{"facility_id": base_id, "drainage_condition": "Poor",
                                      "drainage_source": "Site inspection (synthetic test case)",
                                      "drainage_confidence": "Medium", "assessment_notes": None, "assessed_at_utc": None}]
        ev["drainage_evidence_status"] = "Assessment record available"
    elif case_id == "S4_status_unknown":
        ev["facility"]["operational_status"] = "Unknown"
    return ev


def build_cases(ai_sample):
    facilities = load_facilities()
    ids = [i for i in facilities["ares_asset_id"].dropna().astype(str)]
    cases = []
    for asset in ids:
        try:
            cases.append(("real", asset, get_facility_ai_evidence(asset), asset in ai_sample))
        except Exception as exc:
            print(f"  skipped {asset}: {exc}")
    for case_id, base, _ in STRESS_CASES:
        cases.append(("stress", case_id, stress_evidence(case_id, base), True))
    return cases


def run_baseline(evidence):
    first = generate_fallback_assessment(evidence)
    second = generate_fallback_assessment(evidence)
    strip = lambda d: {k: v for k, v in d.items() if k != "assessment_timestamp_utc"}
    return first, strip(first) == strip(second)


def run_ai(evidence):
    from Modules.ares_ai_engine import ARESAIError, generate_ai_assessment
    try:
        return generate_ai_assessment(evidence).get("assessment")
    except ARESAIError as exc:
        return {"_error": str(exc)}


# ---------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------
def summarise(rows, engine):
    subset = [r for r in rows if r["engine"] == engine and not r.get("error")]
    out = {}
    for name in CHECK_NAMES:
        vals = [r[name] for r in subset if r.get(name) is not None]
        out[name] = (sum(1 for v in vals if v), len(vals))
    out["_n"] = len(subset)
    out["_all_pass"] = sum(1 for r in subset if all(r[n] is not False for n in CHECK_NAMES))
    total = sum(r["numbers_total"] for r in subset)
    bad = sum(len(r["ungrounded_numbers"].split(";")) if r["ungrounded_numbers"] else 0 for r in subset)
    out["_numbers"] = (total - bad, total)
    return out


def pct(pair):
    ok, n = pair
    return "n/a" if n == 0 else f"{ok}/{n} ({ok / n * 100:.0f}%)"


def markdown_table(rows, engines):
    sums = {e: summarise(rows, e) for e in engines}
    header = "| Check | " + " | ".join(e for e in engines) + " |\n|---|" + "---|" * len(engines) + "\n"
    body = ""
    for name in CHECK_NAMES:
        if all(sums[e][name][1] == 0 for e in engines):
            continue
        body += f"| {CHECK_LABELS[name]} | " + " | ".join(pct(sums[e][name]) for e in engines) + " |\n"
    body += "| **Assessments passing every applicable check** | " + " | ".join(
        f"**{pct((sums[e]['_all_pass'], sums[e]['_n']))}**" for e in engines) + " |\n"
    body += "| Numbers traced to the evidence | " + " | ".join(pct(sums[e]["_numbers"]) for e in engines) + " |\n"
    body += "| Assessments evaluated | " + " | ".join(str(sums[e]["_n"]) for e in engines) + " |\n"
    return header + body


def update_markdown(table, note):
    path = ROOT / "Docs" / "evaluation_results.md"
    if not path.exists():
        print("Docs/evaluation_results.md not found; table printed only.")
        return
    text = path.read_text(encoding="utf-8")
    block = f"<!-- RESULTS:START -->\n{note}\n\n{table}<!-- RESULTS:END -->"
    new, n = re.subn(r"<!-- RESULTS:START -->.*?<!-- RESULTS:END -->", lambda m: block, text, flags=re.S)
    if n:
        path.write_text(new, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Evaluate ARES facility assessments")
    parser.add_argument("--ai", type=int, default=0, metavar="N", help="also run the AI on N facilities plus the stress cases")
    args = parser.parse_args()

    use_ai = args.ai > 0
    if use_ai and not os.getenv("GEMINI_API_KEY"):
        print("GEMINI_API_KEY is not set, so the AI column cannot be produced. Running the baseline only.")
        use_ai = False

    facilities = [str(i) for i in load_facilities()["ares_asset_id"].dropna()]
    step = max(1, len(facilities) // max(1, args.ai)) if use_ai else 1
    ai_sample = set(facilities[::step][:args.ai]) if use_ai else set()

    print(f"Building cases ({len(facilities)} real facilities + {len(STRESS_CASES)} stress cases)...")
    cases = build_cases(ai_sample)
    rows, repeat_ok, ai_conf = [], 0, {}

    for kind, case_id, evidence, in_ai_sample in cases:
        base, identical = run_baseline(evidence)
        repeat_ok += identical
        checks = check_assessment(evidence, base)
        rows.append({"engine": "Rule-based baseline", "case_type": kind, "case_id": case_id,
                     **{n: checks.get(n) for n in CHECK_NAMES},
                     "numbers_total": checks["_numbers_total"],
                     "ungrounded_numbers": ";".join(str(n) for n in checks["_numbers_ungrounded"])})
        if use_ai and in_ai_sample:
            ai = run_ai(evidence)
            time.sleep(1)
            if not ai or "_error" in ai:
                rows.append({"engine": "AI (Gemini)", "case_type": kind, "case_id": case_id, "error": (ai or {}).get("_error", "empty")})
                continue
            checks = check_assessment(evidence, ai)
            rows.append({"engine": "AI (Gemini)", "case_type": kind, "case_id": case_id,
                         **{n: checks.get(n) for n in CHECK_NAMES},
                         "numbers_total": checks["_numbers_total"],
                         "ungrounded_numbers": ";".join(str(n) for n in checks["_numbers_ungrounded"])})
            if kind == "real" and len(ai_conf) < 5:   # repeat a few runs to measure consistency
                again = run_ai(evidence)
                time.sleep(1)
                if again and "_error" not in again:
                    ai_conf[case_id] = (str(ai.get("confidence")), str(again.get("confidence")))

    df = pd.DataFrame(rows)
    out = ROOT / "Docs" / "evaluation_results.csv"
    out.parent.mkdir(exist_ok=True)
    df.to_csv(out, index=False)

    engines = ["Rule-based baseline"] + (["AI (Gemini)"] if "AI (Gemini)" in set(df.engine) else [])
    table = markdown_table(rows, engines)
    extra = [f"Baseline gave an identical assessment on a repeat run for {repeat_ok} of {len(cases)} cases."]
    if ai_conf:
        agree = sum(1 for a, b in ai_conf.values() if a == b)
        extra.append(f"AI confidence label agreed across two runs for {agree} of {len(ai_conf)} repeated facilities.")
    stamp = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC")
    note = f"*Generated {stamp} by `Tests/evaluate_assessments.py`. " + " ".join(extra) + (
        "*" if engines[-1] != "Rule-based baseline" else
        " The AI column is empty because the AI was not run (see the command above).*")
    update_markdown(table, note)
    print("\n" + table)
    print(note)
    print(f"Per-case results: {out}")


if __name__ == "__main__":
    main()
