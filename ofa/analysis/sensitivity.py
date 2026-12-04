"""One-at-a-time sensitivity analysis and tornado ranking.

Each selected lever is changed by each step while all other inputs stay at the base case.
"""
from __future__ import annotations

import pandas as pd

from ..engine import evaluate
from ..models import InputError, Project
from .levers import LEVERS, apply_lever

METRICS = {"npv": "NPV (OMR)", "irr": "IRR", "avg_net_profit": "Average net profit (OMR/yr)",
           "msp": "MSP (OMR/unit)"}


def spider(project: Project, levers: list[str], steps: list[float],
           with_msp: bool = True) -> pd.DataFrame:
    rows = []
    for lever in levers:
        for s in steps:
            try:
                r = evaluate(apply_lever(project, lever, s), compute_msp=with_msp)
                rows.append({"lever": lever, "parameter": LEVERS[lever], "change": s,
                             **{k: r.value(k) for k in METRICS}})
            except (InputError, ValueError) as exc:
                rows.append({"lever": lever, "parameter": LEVERS[lever], "change": s,
                             "error": str(exc)})
    return pd.DataFrame(rows)


def tornado(project: Project, levers: list[str], swing: float, metric: str = "npv") -> tuple[pd.DataFrame, float]:
    base = evaluate(project, compute_msp=(metric == "msp")).value(metric)
    rows = []
    for lever in levers:
        lo = evaluate(apply_lever(project, lever, -swing), compute_msp=(metric == "msp")).value(metric)
        hi = evaluate(apply_lever(project, lever, +swing), compute_msp=(metric == "msp")).value(metric)
        if lo is None or hi is None:
            continue
        rows.append({"lever": lever, "parameter": LEVERS[lever], "low_value": lo, "high_value": hi,
                     "low_label": f"−{swing:.0%}", "high_label": f"+{swing:.0%}",
                     "swing": abs(hi - lo)})
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("swing", ascending=False).reset_index(drop=True)
    return df, base
