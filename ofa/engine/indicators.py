"""Discounted-cash-flow mathematics: NPV, IRR, payback periods.

Convention: end-of-year cash flows. Year index t is measured from the end of the last
construction year (start of operation), so construction years have t ≤ 0 and operating years
t = 1..N. Discount factor DF_t = (1 + r)^−t. NPV is therefore valued at start-up.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from scipy.optimize import brentq


def npv(rate: float, cash_flows, years) -> float:
    if rate <= -1:
        raise ValueError("Discount rate must be greater than −100 %")
    cf = np.asarray(cash_flows, dtype=float)
    t = np.asarray(years, dtype=float)
    return float(np.sum(cf * (1.0 + rate) ** (-t)))


def discount_factors(rate: float, years) -> np.ndarray:
    return (1.0 + rate) ** (-np.asarray(years, dtype=float))


@dataclass
class IRRResult:
    value: Optional[float]
    roots: list[float] = field(default_factory=list)
    status: str = "none"          # unique | multiple | none
    message: str = ""


def _sign_changes(cf: np.ndarray) -> int:
    s = np.sign(cf[np.abs(cf) > 1e-9])
    return int(np.sum(s[1:] != s[:-1])) if len(s) > 1 else 0


def irr(cash_flows, years) -> IRRResult:
    """Find every IRR in (−95 %, 1000 %) by grid bracketing + Brent's method.

    * No sign change in the cash flows -> no IRR exists.
    * One root -> unique IRR.
    * Several roots (non-conventional cash flows) -> all reported, headline value withheld,
      user directed to NPV (or MIRR) instead.
    """
    cf = np.asarray(cash_flows, dtype=float)
    t = np.asarray(years, dtype=float)
    if not np.all(np.isfinite(cf)):
        return IRRResult(None, [], "none", "Cash flows contain non-finite values")
    n_changes = _sign_changes(cf)
    if n_changes == 0:
        return IRRResult(None, [], "none",
                         "IRR does not exist: cash flows never change sign")
    grid = np.unique(np.concatenate([np.linspace(-0.95, -0.2, 150), np.linspace(-0.2, 1.0, 1200),
                                     np.linspace(1.0, 10.0, 400)]))
    f = lambda r: float(np.sum(cf * (1.0 + r) ** (-t)))  # noqa: E731
    vals = np.array([f(r) for r in grid])
    roots = []
    for i in range(len(grid) - 1):
        a, b = vals[i], vals[i + 1]
        if a == 0:
            roots.append(float(grid[i]))
        elif np.sign(a) != np.sign(b) and np.isfinite(a) and np.isfinite(b):
            roots.append(float(brentq(f, grid[i], grid[i + 1], xtol=1e-12, rtol=1e-12,
                                      maxiter=200)))
    roots = sorted(set(round(r, 12) for r in roots))
    if not roots:
        return IRRResult(None, [], "none",
                         "No IRR between −95 % and 1000 %: NPV keeps the same sign at every rate")
    if len(roots) == 1:
        msg = "" if n_changes == 1 else ("Non-conventional cash flows, but only one IRR found "
                                         "in the search range")
        return IRRResult(roots[0], roots, "unique", msg)
    return IRRResult(None, roots, "multiple",
                     f"Multiple IRRs ({', '.join(f'{r:.2%}' for r in roots)}) because the cash "
                     "flows change sign more than once; use NPV for the decision")


def payback(cash_flows, years) -> Optional[float]:
    """Years after start-up (t = 0) until cumulative cash flow first becomes ≥ 0.

    Linear interpolation inside the recovery year. Returns None if never recovered.
    Cash flows at t ≤ 0 (construction) form the initial cumulative position.
    """
    cf = np.asarray(cash_flows, dtype=float)
    t = np.asarray(years, dtype=float)
    cum = float(np.sum(cf[t <= 0]))
    if cum >= 0:
        return 0.0
    for c, year in zip(cf[t > 0], t[t > 0]):
        if cum + c >= 0:
            return float(year - 1 + (-cum / c if c > 0 else 0.0))
        cum += c
    return None
