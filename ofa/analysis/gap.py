"""Feasibility gap: how much must each single lever change for the project NPV to reach zero?

This is deterministic goal-seeking (Brent's method) on the full calculation engine, one lever at
a time with everything else held constant. It works both ways:

* project NOT feasible (NPV < 0): the change each lever would need to make NPV = 0;
* project feasible (NPV > 0): the margin of safety, i.e. how far each lever can move against the
  project before NPV falls to zero.

No AI is involved in the numbers. Whether a change is achievable is an engineering and market
judgement the user must make; the tool only reports what the arithmetic requires.
"""
from __future__ import annotations

from typing import Optional

import pandas as pd
from scipy.optimize import brentq

from ..engine import evaluate
from ..models import InputError, Project
from .levers import LEVERS, apply_lever, with_fuels

GAP_LEVERS = ["selling_price", "capex", "raw_material_price", "utilization", "electricity_price",
              "gas_price", "labour_cost", "fixed_opex"]
LOW, HIGH = -0.95, 3.0      # searched range of relative change (−95 % … +300 %)


def _npv(p: Project, lever: str, x: float) -> Optional[float]:
    try:
        return evaluate(apply_lever(p, lever, x), compute_msp=False).value("npv")
    except (InputError, ValueError):
        return None


def required_change(p: Project, lever: str) -> dict:
    base = _npv(p, lever, 0.0)
    out = {"lever": lever, "parameter": LEVERS[lever], "base_npv": base, "change": None,
           "status": ""}
    if base is None:
        out["status"] = "NPV not available (no selling price?)"
        return out
    lo, hi = _npv(p, lever, LOW), _npv(p, lever, HIGH)
    if lo is None or hi is None:
        out["status"] = "Could not evaluate the searched range"
        return out
    if abs(lo - base) < 1e-6 and abs(hi - base) < 1e-6:
        out["status"] = "No effect (lever not used in this project)"
        return out
    # search on the side where NPV moves towards zero
    for a, b, fa, fb in ((0.0, HIGH, base, hi), (LOW, 0.0, lo, base)):
        if fa == 0 or (fa > 0) != (fb > 0):
            x = 0.0 if fa == 0 else brentq(lambda z: _npv(p, lever, z), a, b, xtol=1e-6)
            out["change"] = float(x)
            if lever == "utilization" and x > 0:
                new_u = p.spec.utilization * (1 + x)
                out["status"] = ("Needs utilization above 100 %: not achievable" if new_u > 1 + 1e-9
                                 else f"Utilization {new_u:.1%}")
            return out
    out["status"] = "NPV does not reach zero within −95 % … +300 %"
    return out


def gap_table(p: Project, levers: list[str] | None = None) -> pd.DataFrame:
    rows = [required_change(p, lv) for lv in (levers or with_fuels(p, GAP_LEVERS))]
    df = pd.DataFrame(rows)
    df["abs_change"] = df.change.abs()
    return df.sort_values("abs_change", na_position="last").drop(columns="abs_change")


def explain(df: pd.DataFrame, feasible: bool) -> list[str]:
    """Plain-language reading of the table (rule-based, reproducible)."""
    ok = df.dropna(subset=["change"])
    ok = ok[~ok.status.str.contains("not achievable")]
    if ok.empty:
        return ["No single lever within ±300 % brings NPV to zero; the concept needs a different "
                "design, scale or market."]
    lines = []
    if feasible:
        lines.append("The project is feasible at the base assumptions. Each figure is the margin of "
                     "safety: how far that single input can move against the project before NPV = 0.")
        top = ok.iloc[0]
        lines.append(f"Smallest margin: {top.parameter.lower()} ({top.change:+.1%}). This is the "
                     "assumption to confirm first.")
    else:
        lines.append("The project is not feasible at the base assumptions. Each figure is the change "
                     "that single input needs, alone, for NPV to reach zero.")
        for _, r in ok.head(3).iterrows():
            lines.append(f"{r.parameter}: {r.change:+.1%}.")
        lines.append("Treat these as targets to investigate (quotations, market study, design "
                     "changes), not as assumptions to type in: changing an input only to make the "
                     "result look better is not optimization.")
    return lines
