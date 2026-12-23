"""Optimistic / realistic / pessimistic scenarios built from documented, editable variations.

Realistic = the base case exactly as entered. Optimistic and pessimistic apply relative changes
to several levers *simultaneously*. Default variations and their basis are listed in
DEFAULT_VARIATIONS; the user can edit every value.
"""
from __future__ import annotations

import pandas as pd

from ..engine import evaluate
from ..models import InputError, Project
from .levers import LEVERS, apply_lever, metrics

# lever -> (optimistic change, pessimistic change, basis)
DEFAULT_VARIATIONS = {
    "capex": (-0.15, +0.20, "AACE International RP 18R-97: Class 4 estimates have an expected "
              "accuracy of about −15 %…−30 % (low) and +20 %…+50 % (high); the narrowest band is "
              "used. Widen it for a Class 5 (order-of-magnitude) estimate."),
    "selling_price": (+0.10, -0.10, "Illustrative ±10 % market-price band: replace with the "
                      "historical price range of your product."),
    "raw_material_price": (-0.10, +0.10, "Illustrative ±10 %: replace with the observed price "
                           "volatility of your main feedstock."),
    "electricity_price": (0.0, +0.15, "Tariff assumed not to fall; +15 % illustrates a tariff "
                          "revision (APSR resets the Cost Reflective Tariff annually)."),
    "gas_price": (0.0, +0.20, "Price assumed not to fall; +20 % illustrates a renegotiated gas "
                  "allocation price."),
    "lpg_price": (0.0, +0.20, "Only used if the plant burns LPG. Subsidised price assumed not to fall; +20 % illustrates "
                  "a price revision. Without the subsidy the price would be several times higher."),
    "utilization": (+0.05, -0.10, "Illustrative: steady-state utilization 5 % higher / 10 % "
                    "lower (relative)."),
    "interest_rate": (-0.10, +0.15, "Illustrative change in borrowing cost (relative)."),
}


def build(project: Project, variations: dict[str, tuple[float, float]], which: str) -> Project:
    p = project.copy()
    if which == "Realistic":
        return p
    idx = 0 if which == "Optimistic" else 1
    for lever, v in variations.items():
        p = apply_lever(p, lever, v[idx])
    return p


def run(project: Project, variations: dict | None = None) -> tuple[pd.DataFrame, dict]:
    variations = variations or {k: v[:2] for k, v in DEFAULT_VARIATIONS.items()}
    rows, results = [], {}
    for name in ("Optimistic", "Realistic", "Pessimistic"):
        try:
            r = evaluate(build(project, variations, name))
            results[name] = r
            rows.append({"Scenario": name, **metrics(r)})
        except InputError as exc:
            rows.append({"Scenario": name, "error": str(exc)})
    return pd.DataFrame(rows).set_index("Scenario"), results


def variations_table(variations: dict | None = None) -> pd.DataFrame:
    v = variations or DEFAULT_VARIATIONS
    return pd.DataFrame([{"lever": k, "description": LEVERS[k], "optimistic_%": a * 100,
                          "pessimistic_%": b * 100,
                          "basis": DEFAULT_VARIATIONS.get(k, (0, 0, "User-defined"))[2]}
                         for k, (a, b, *_) in v.items()])
