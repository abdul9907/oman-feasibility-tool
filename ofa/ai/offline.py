"""Offline assistant: answers common feasibility questions from the engine results, with no API key.

It is rule-based (keyword intents) and only reports numbers the deterministic engine produced, so it
cannot fabricate values. Claude, when configured, handles open-ended questions instead.
"""
from __future__ import annotations

import re

from ..analysis import locations, scenarios, sensitivity
from ..analysis.levers import LEVERS, with_fuels
from ..data.registry import Registry
from ..defaults import GLOSSARY
from ..engine.cashflow import Results
from ..models import Project
from .insights import interpret, missing_and_weak_inputs

SUGGESTIONS = ["Explain my results in plain language", "Why is it not feasible, and what are the alternatives?",
               "What would make the project feasible?",
               "Which inputs are missing or weak?",
               "What drives feasibility most?", "Generate a cautious scenario",
               "Which location is best?", "What should I obtain before a detailed feasibility study?"]


def _m(x, unit="OMR"):
    return "n/a" if x is None else (f"{x / 1e6:,.2f} M {unit}" if abs(x) >= 1e6 else f"{x:,.2f} {unit}")


def _bullets(items):
    return "\n".join(f"- {i}" for i in items) if items else "- nothing to report"


def answer(question: str, p: Project, r: Results, reg: Registry) -> str:
    q = question.lower()
    ins = interpret(p, r, reg)
    if re.search(r"why|diagnos|alternativ|option|instead|partial|trad|capacity|technolog", q):
        from ..analysis import alternatives as alt
        from ..data.apply import apply_location
        out = "**Diagnosis** (rule-based, from the engine results):\n" + _bullets(alt.diagnose(p, r))
        if p.alternatives:
            df = alt.compare(p, lambda x: apply_location(x, reg, x.spec.location_id)[0]
                             if x.spec.location_id else x).sort_values("NPV (OMR)", ascending=False)
            rows = [f"{x['Option']}: NPV {_m(x['NPV (OMR)'])}, IRR "
                    + ("n/a" if x["IRR"] is None or x["IRR"] != x["IRR"] else f"{x['IRR']:.1%}")
                    for _, x in df.iterrows() if x["NPV (OMR)"] == x["NPV (OMR)"]]
            out += ("\n\n**Stored alternatives, ranked by NPV** (same engine, same price and discount rate):\n"
                    + _bullets(rows) + "\n\nNPV is the decision criterion for mutually exclusive options. Check "
                    "each alternative's basis on the *Feasibility gap & make vs trade* page before relying on it.")
        else:
            out += ("\n\nNo alternatives are stored yet. On the *Feasibility gap & make vs trade* page you can add "
                    "a different capacity, location, an import-and-trade option, or another technology / partial "
                    "manufacturing route as its own project file, and compare them on NPV.")
        return out
    if re.search(r"make .*feasib|what would|feasibility gap|margin of safety|break.?even change", q):
        from ..analysis import gap
        if r.value("npv") is None:
            return ("Enter a selling price first. Without one, the minimum selling price "
                    f"({_m(r.value('msp'), r.indicators['msp'].unit)}) is the price the project needs.")
        df = gap.gap_table(p)
        rows = [f"{x.parameter}: {x.change:+.1%}" + (f" ({x.status})" if x.status else "")
                for x in df.itertuples() if x.change == x.change and x.change is not None]
        return ("**Feasibility gap** (calculated by the engine: each input changed alone until NPV = 0):\n"
                + _bullets(rows) + "\n\n" + " ".join(gap.explain(df, r.value("npv") >= 0))
                + "\n\nThese are calculated targets, not recommendations: check each against quotations and "
                "the market before changing any input.")
    if re.search(r"missing|weak|gap|incomplete", q):
        return "**Missing or weak inputs** (from the input checks):\n" + _bullets(missing_and_weak_inputs(p, reg))
    if re.search(r"driv|sensitiv|tornado|most|influen", q):
        lev = [k for k in ["selling_price", "utilization", "capex", "raw_material_price", "electricity_price",
                           "gas_price", "labour_cost"] if k in LEVERS]
        lev = with_fuels(p, lev)
        if p.revenue.price is None:
            lev = [k for k in lev if k != "selling_price"]
            df, base = sensitivity.tornado(p, lev, 0.2, metric="msp")
            if base is None or df.empty:
                return "Enter a selling price to see what drives NPV."
            unit = r.indicators["msp"].unit
            lines = [f"{row.parameter}: MSP from {min(row.low_value, row.high_value):,.2f} to "
                     f"{max(row.low_value, row.high_value):,.2f} {unit}" for row in df.head(4).itertuples()]
            return (f"No selling price yet, so I measured what moves the minimum selling price "
                    f"(base {base:,.2f} {unit}) when one input changes by ±20 %:\n" + _bullets(lines) +
                    "\n\nCompare the MSP with prices you can achieve; enter a price to get NPV and IRR.")
        df, base = sensitivity.tornado(p, lev, 0.2)
        if base is None or df.empty:
            return "Sensitivity needs an NPV: enter a selling price first."
        lines = [f"{row.parameter}: NPV from {_m(min(row.low_value, row.high_value))} to "
                 f"{_m(max(row.low_value, row.high_value))}" for row in df.head(4).itertuples()]
        flip = [row.parameter for row in df.itertuples() if min(row.low_value, row.high_value) < 0 < base]
        return (f"Changing one input at a time by ±20 % around the base NPV of {_m(base)}:\n" + _bullets(lines)
                + ("\n\nNPV turns negative within ±20 % for: " + ", ".join(flip) + ". Firm these up first."
                   if flip else "\n\nNo single ±20 % change makes NPV negative."))
    if re.search(r"scenario|cautious|pessimis|worst|optimis", q):
        var = {k: v[:2] for k, v in scenarios.DEFAULT_VARIATIONS.items()}
        table, _ = scenarios.run(p, var)
        cols = [c for c in ["NPV (OMR)", "IRR", "Payback (yr)", "MSP (OMR/unit)"] if c in table]
        lines = []
        for name in table.index:
            vals = []
            for c in cols:
                v = table.loc[name, c]
                vals.append(f"{c.split(' (')[0]} {v:.1%}" if c == "IRR" and v == v else
                            f"{c.split(' (')[0]} {v:,.2f}" if v == v else f"{c.split(' (')[0]} n/a")
            lines.append(f"**{name}**: " + ", ".join(vals))
        return ("Scenarios built from the documented default variations (CAPEX −15 %/+20 % per AACE Class 4; "
                "price, raw materials, energy and utilization shifts). Edit them on the Scenarios page.\n"
                + _bullets(lines))
    if re.search(r"location|where|site|zone|duqm|sohar|salalah|muscat", q):
        ids = list(dict.fromkeys([p.spec.location_id, *p.spec.compare_locations]))
        ids = [i for i in ids if i]
        if len(ids) < 2:
            return "Pick at least one location to compare with on the Location Comparison page."
        df, _ = locations.compare(p, reg, ids)
        return locations.recommendation(df)
    if re.search(r"obtain|before|detailed|next step|quote", q):
        return "**Before a detailed feasibility study, obtain:**\n" + _bullets(ins.get("Before a detailed study, obtain", []))
    if re.search(r"risk|uncertain|danger", q):
        return "**Risks**\n" + _bullets(ins.get("Risks", []))
    for term, text in GLOSSARY.items():
        if term.lower() in q or (term.lower().split()[0] in q and len(term) > 4):
            key = {"NPV": "npv", "IRR": "irr", "MSP": "msp", "payback": "payback", "break-even": "breakeven_fraction",
                   "CAPEX": "tci", "OPEX": "opex_total", "EBITDA": "ebitda"}.get(term)
            ind = r.indicators.get(key) if key else None
            val = ""
            if ind is not None and ind.value is not None:
                val = (f"\n\nFor your project: **{ind.name} = {ind.value:.1%}**" if ind.unit.startswith("fraction")
                       else f"\n\nFor your project: **{ind.name} = {ind.value:,.2f} {ind.unit}**")
            return f"**{term}**: {text}{val}"
    if re.search(r"explain|result|plain|summary|feasib|worth|profit", q) or True:
        return ("**Result**\n" + _bullets(ins.get("Result", [])) + "\n\n**Key drivers**\n" +
                _bullets(ins.get("Key drivers", [])[:4]) +
                "\n\n_Offline assistant: I can also answer about missing inputs, drivers, scenarios, "
                "locations, risks, next steps and terms such as NPV, IRR or MSP._")
