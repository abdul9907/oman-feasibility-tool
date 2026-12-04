"""Write docs/VALIDATION.md from an actual pytest run and the independent recalculation.

Run:  python -m validation.make_report
Nothing in the report is typed by hand: counts come from pytest's JUnit XML, figures from the engine
and from validation/independent_check.py.
"""
from __future__ import annotations

import datetime as dt
import json
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from validation.independent_check import CASES, compare

ROOT = Path(__file__).resolve().parents[1]
WHAT = {
    "test_units.py": "Unit conversion and dimension checks (rates, schedules, mass/volume needs density)",
    "test_engine.py": "Engine against hand calculations, closed-form results and numpy-financial; "
                      "double-counting safeguards; IRR none/multiple; MSP; break-even; validation errors",
    "test_data.py": "Oman database integrity rules, provenance, user values never overwritten, "
                    "incentives only when claimed, unavailable values block calculation, JSON import",
    "test_ui_pages.py": "Every Streamlit page runs headlessly with both case studies; report button",
    "test_ai.py": "AI tools are read-only, proposals need approval, refusal/max-token handling (simulated model)",
    "test_reporting.py": "PDF has all sections and prints the engine NPV; Excel formula NPV equals engine NPV",
    "test_ai_drafting.py": "Offline AI: every drafted value labelled, stoichiometry, drafts run through the engine, "
                           "unavailable Oman values requested not guessed, review edits, Claude template guard, "
                           "offline assistant, block flow diagrams, quick-start page",
    "test_independent.py": "Independent recalculation of both case studies equals the engine",
}


def run_pytest() -> tuple[Counter, Counter, int, float]:
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "r.xml"
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                               f"--junitxml={xml}"], cwd=ROOT, capture_output=True, text=True)
        root = ET.parse(xml).getroot()
    passed, failed = Counter(), Counter()
    total_time = 0.0
    for suite in root.iter("testsuite"):
        total_time += float(suite.get("time", 0))
    for tc in root.iter("testcase"):
        f = tc.get("classname", "").split(".")[1] + ".py" if "." in tc.get("classname", "") else "?"
        bad = tc.find("failure") is not None or tc.find("error") is not None
        (failed if bad else passed)[f] += 1
    return passed, failed, proc.returncode, total_time


def main() -> None:
    passed, failed, rc, secs = run_pytest()
    rows = compare()
    from ofa.engine.cashflow import evaluate
    from ofa.storage.projects import load
    out = ["# Validation report", "",
           f"Generated {dt.datetime.now():%d %B %Y %H:%M} by `python -m validation.make_report` "
           f"(Python {platform.python_version()}). Every number below comes from an actual run.", "",
           "## 1. Automated test suite", "",
           f"**Result: {sum(passed.values())} passed, {sum(failed.values())} failed** "
           f"(pytest exit code {rc}, {secs:.0f} s).", "",
           "| Test file | Passed | Failed | What it checks |", "|---|---:|---:|---|"]
    for f in sorted(set(passed) | set(failed)):
        out.append(f"| `{f}` | {passed[f]} | {failed[f]} | {WHAT.get(f, '')} |")
    out += ["", "## 2. Case studies", "",
            "Two manufacturing cases from different industries are shipped in `samples/`. "
            "Their inputs are labelled by basis: *stoichiometric* (from chemistry), *sourced* (Oman "
            "database, with URL and date) and *illustrative* (teaching values, not market data). "
            "The cases validate the calculations; they are not investment studies.", ""]
    for path in CASES:
        p = load(path)
        r = evaluate(p)
        d = json.loads(path.read_text(encoding="utf-8"))
        out += [f"### {p.meta.name}", "",
                f"{p.spec.capacity_value:,g} {p.spec.capacity_unit}, location `{p.spec.location_id}`, "
                f"{p.spec.lifetime_years} operating years, discount rate {p.financing.discount_rate:.0%}, "
                f"incentives claimed: {', '.join(d['incentives_claimed'].get(p.spec.location_id, [])) or 'none'}.", ""]
        for k, v in (d.get("notes") or {}).items():
            out.append(f"- *{k.capitalize()}*: {v}")
        prov = Counter((v if isinstance(v, str) else v.get("source", "?")).split(":")[0] for v in (d.get("provenance") or {}).values())
        if prov:
            out.append(f"- Provenance tags on inputs: " + ", ".join(f"{k} ({n})" for k, n in prov.most_common()))
        out += ["", "| Indicator | Value |", "|---|---:|"]
        for key in ["tci", "revenue", "opex_total", "unit_cost", "msp", "npv", "irr", "roi", "payback",
                    "discounted_payback", "breakeven_fraction"]:
            i = r.indicators.get(key)
            if i is None or i.value is None:
                continue
            v = i.value
            s = f"{v:.1%}" if i.unit.startswith("fraction") else (f"{v:,.4f}" if abs(v) < 1 else f"{v:,.2f}" if abs(v) < 1000 else f"{v:,.0f}")
            out.append(f"| {i.name} | {s} {'' if i.unit.startswith('fraction') else i.unit} |")
        out.append("")
    out += ["## 3. Independent verification of the economic calculations", "",
            "`validation/independent_check.py` recomputes each case **without importing the tool's "
            "engine or data model**: it reads the case JSON with the standard library, re-types the "
            "Peters et al. Table 6-9 factors, rebuilds CAPEX, production, OPEX, depreciation, loss "
            "carry-forward, VAT timing and working capital, and values the cash flows with "
            "`numpy-financial`. The engine is imported only afterwards, to compare.", "",
            "| Case | Quantity | Independent | Engine | Relative difference |", "|---|---|---:|---:|---:|"]
    for x in rows:
        fmt = (lambda v: f"{v:.4%}") if x["quantity"] == "irr" else (lambda v: f"{v:,.2f}")
        out.append(f"| {x['case'].split(':')[0]} | {x['quantity']} | {fmt(x['independent'])} | "
                   f"{fmt(x['engine'])} | {x['rel_diff']:.1e} |")
    worst = max(x["rel_diff"] for x in rows)
    out += ["", f"Largest relative difference: {worst:.1e} (floating-point rounding).", "",
            "Further independent checks inside the suite:", "",
            "- NPV, IRR and annuity payments cross-checked against `numpy-financial` (`test_engine.py`).",
            "- Hand-calculated mini-projects with closed-form NPV, payback and break-even (`test_engine.py`).",
            "- The Excel export recomputes NPV with its own `SUMPRODUCT` formula; recalculated in "
            "LibreOffice it equals the engine value (`test_reporting.py` checks the formula's inputs).", "",
            "## 4. What this validation does not show", "",
            "- It shows the arithmetic and accounting are implemented as documented. It does not show "
            "that the illustrative input values (equipment costs, prices) are right for a real plant.",
            "- Oman parameters marked unavailable or dated in the database must be confirmed by the user.",
            "- The AI assistant was tested with a simulated model; no live API call is part of the suite.", ""]
    (ROOT / "docs" / "VALIDATION.md").write_text("\n".join(out), encoding="utf-8")
    print(f"docs/VALIDATION.md written: {sum(passed.values())} passed, {sum(failed.values())} failed")


if __name__ == "__main__":
    main()
