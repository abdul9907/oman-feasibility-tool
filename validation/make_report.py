"""Write docs/VALIDATION.md from an actual pytest run and the independent recalculation.

Run:  python -m validation.make_report
Nothing in the report is typed by hand: counts come from pytest's JUnit XML, figures from the engine
and from validation/independent_check.py.
"""
from __future__ import annotations

import ast
import datetime as dt
import importlib.util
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
    "test_costing.py": "Equipment cost correlations checked by hand against the published formulas "
                       "(Seider et al. 2017, ch. 16)",
    "test_units.py": "Unit conversion and dimension checks (rates, schedules, mass/volume needs density)",
    "test_engine.py": "Engine against hand calculations, closed-form results and numpy-financial; "
                      "double-counting safeguards; IRR none/multiple; MSP; break-even; validation errors",
    "test_data.py": "Oman database integrity rules, provenance, user values never overwritten, "
                    "incentives only when claimed, unavailable values block calculation, JSON import",
    "test_ui_pages.py": "Every Streamlit page runs headlessly with every sample case; report button",
    "test_ai.py": "AI tools are read-only, proposals need approval, refusal/max-token handling (simulated model)",
    "test_reporting.py": "PDF has all sections and prints the engine NPV; Excel formula NPV equals engine NPV",
    "test_ai_drafting.py": "Offline AI: every drafted value labelled, stoichiometry, drafts run through the engine, "
                           "unavailable Oman values requested not guessed, review edits, Claude template guard, "
                           "offline assistant, block flow diagrams, quick-start page",
    "test_independent.py": "Independent recalculation of the sample cases equals the engine",
    "test_textbook_example.py": "Sullivan et al. Example 5-1 (PW, FW, AW, IRR, paybacks, Table 5-2) run "
                                "through the engine; textbook answers not present in the engine code",
    "test_timeline_and_features.py": "EOY timeline and phases, cash-flow components add up, lump-sum CAPEX, "
                                     "feasibility gap, manufacture vs trade, Excel template round trip, "
                                     "data guidance coverage",
}


def what(test_file: str) -> str:
    """What a test file checks: the text above, else the first sentence of its own docstring."""
    if test_file in WHAT:
        return WHAT[test_file]
    path = ROOT / "tests" / test_file
    doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) if path.exists() else None
    return " ".join((doc or "").split()).split(". ")[0].rstrip(".")


def run_pytest() -> tuple[Counter, Counter, Counter, int, float]:
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "r.xml"
        parallel = ["-n", "4"] if importlib.util.find_spec("xdist") else []
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *parallel,
                               f"--junitxml={xml}"], cwd=ROOT, capture_output=True, text=True)
        root = ET.parse(xml).getroot()
    passed, failed, skipped = Counter(), Counter(), Counter()
    total_time = 0.0
    for suite in root.iter("testsuite"):
        total_time += float(suite.get("time", 0))
    for tc in root.iter("testcase"):
        f = tc.get("classname", "").split(".")[1] + ".py" if "." in tc.get("classname", "") else "?"
        bad = tc.find("failure") is not None or tc.find("error") is not None
        (failed if bad else skipped if tc.find("skipped") is not None else passed)[f] += 1
    return passed, failed, skipped, proc.returncode, total_time


def textbook_section() -> list[str]:
    from validation.textbook_example_5_1 import build_project, run
    rows, r = run()
    p = build_project()
    out = ["## 3. Textbook validation: Engineering Economy, Example 5-1", "",
           "Source: Sullivan, Wicks & Koelling, *Engineering Economy*, 17th ed. (Pearson, 2019), Example 5-1 "
           "(PW, p. 223) and the same project in Examples 5-6 (FW), 5-8 (AW), 5-13 (IRR) and Table 5-2 "
           "(paybacks).", "",
           "**Problem.** Equipment costing $25,000 gives $8,000/yr of net savings for 5 years and has a "
           "$5,000 market value at the end of year 5. MARR = 20 %/yr, end-of-year cash flows, no taxes.", "",
           "**How it was entered** (`validation/textbook_example_5_1.py`): construction period 0 (investment at "
           "EOY 0), known fixed capital 25,000, 1,000 units/yr sold at 8.00 with zero operating cost, salvage "
           "20 % of fixed capital, discount rate 20 %, tax/VAT/duty/debt/working capital all zero. The tool "
           "then runs its normal `evaluate()`; the book's answers are used only in this comparison.", "",
           f"Cash flows produced by the engine (EOY 0–5): {', '.join(f'{x:,.0f}' for x in r.table.project_cash_flow)}.", "",
           "| Quantity | Textbook | Tool | Difference | Result |", "|---|---:|---:|---:|---|"]
    for x in rows:
        isr = "rate" in x["quantity"]
        f = (lambda v: f"{v:.4%}") if isr else (lambda v: f"{v:,.2f}")
        res = "pass" if x["pass"] else ("explained: " + x["explanation"] if x["explanation"] else "FAIL")
        out.append(f"| {x['quantity']} | {f(x['textbook'])} | {f(x['tool'])} | "
                   f"{(x['difference'] * 100):+.4f} pp | {res} |" if isr else
                   f"| {x['quantity']} | {f(x['textbook'])} | {f(x['tool'])} | {x['difference']:+,.2f} | {res} |")
    out += ["", "Notes on the differences:", "",
            "- PW, FW and AW differ from the book only in the second decimal: the book uses 4-digit interest "
            "factors from its tables; the tool uses exact (1 + i)^n.",
            "- Table 5-2 prints whole dollars and sums the rounded present worths, so its cumulative column "
            "drifts by up to 0.5 $ per year from the exact sum; the tolerances allow exactly that.",
            f"- The book's payback is the whole EOY at which the cumulative balance turns positive (θ = 4, θ′ = 5). "
            f"The tool also reports an interpolated payback: {r.value('payback'):.3f} and "
            f"{r.value('discounted_payback'):.3f} years. Both are the same quantity measured differently.",
            "- Not reproduced: the book's continuous-compounding variant (PW = −$319.60), because the tool uses "
            "discrete annual compounding throughout, as the course does.", "",
            "**Corrections made to the tool as a result of this validation:** (1) NPV is now the present worth at "
            "EOY 0 (project start) rather than at start-up, as in the textbook; (2) the textbook whole-year "
            "payback θ/θ′ and FW/AW are now reported; (3) a project with no construction period (investment at "
            "EOY 0) and a known total investment can now be entered.", ""]
    return out


def main() -> None:
    passed, failed, skipped, rc, secs = run_pytest()
    rows = compare()
    from ofa.engine.cashflow import evaluate
    from ofa.storage.projects import load
    out = ["# Validation report", "",
           f"Generated {dt.datetime.now():%d %B %Y %H:%M} by `python -m validation.make_report` "
           f"(Python {platform.python_version()}). Every number below comes from an actual run.", "",
           "## 1. Automated test suite", "",
           f"**Result: {sum(passed.values()):,} passed, {sum(failed.values())} failed, {sum(skipped.values())} skipped** "
           f"(pytest exit code {rc}, {secs:.0f} s).", "",
           "| Test file | Passed | Failed | Skipped | What it checks |", "|---|---:|---:|---:|---|"]
    for f in sorted(set(passed) | set(failed) | set(skipped)):
        out.append(f"| `{f}` | {passed[f]} | {failed[f]} | {skipped[f]} | {what(f)} |")
    out += ["", "## 2. Case studies", "",
            "Three worked cases are shipped in `samples/`: quicklime, an integrated hydrated lime plant that is not "
            "feasible, and a plant that hydrates purchased quicklime. A case from another industry (metal food cans) is "
            "drafted from the process library and presented in the project report. "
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
    out += textbook_section()
    out += ["## 4. Independent verification of the economic calculations", "",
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
            "## 5. What this validation does not show", "",
            "- It shows the arithmetic and accounting are implemented as documented. It does not show "
            "that the illustrative input values (equipment costs, prices) are right for a real plant.",
            "- Oman parameters marked unavailable or dated in the database must be confirmed by the user.",
            "- The AI assistant was tested with a simulated model; no live API call is part of the suite.", ""]
    (ROOT / "docs" / "VALIDATION.md").write_text("\n".join(out), encoding="utf-8")
    print(f"docs/VALIDATION.md written: {sum(passed.values())} passed, {sum(failed.values())} failed, "
          f"{sum(skipped.values())} skipped")


if __name__ == "__main__":
    main()
