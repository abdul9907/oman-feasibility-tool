"""Discounted-cash-flow mathematics: NPV, IRR, payback periods.

Convention: discrete end-of-year (EOY) cash flows, as in Sullivan, Wicks & Koelling,
Engineering Economy, Ch. 4-5. EOY 0 is the project start (decision point). With c construction
years, construction spending falls at EOY 1..c, operation starts at EOY c and operating year j
falls at EOY c + j. Discount factor DF_t = (1 + r)^−t, so NPV (= present worth, PW) is valued at
EOY 0. FW = PW·(1 + r)^n and AW = PW·(A/P, r, n), with n the last EOY.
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


def payback(cash_flows, years, start: float = 0.0) -> Optional[float]:
    """Years after ``start`` (the EOY at which operation starts) until the cumulative cash flow
    first becomes ≥ 0, with linear interpolation inside the recovery year.

    All cash flows at EOY ≤ start (construction, working capital) form the initial cumulative
    position. Returns None if the investment is never recovered.
    """
    cf = np.asarray(cash_flows, dtype=float)
    t = np.asarray(years, dtype=float)
    cum = float(np.sum(cf[t <= start]))
    if cum >= 0:
        return 0.0
    for c, year in zip(cf[t > start], t[t > start]):
        if cum + c >= 0:
            return float(year - 1 - start + (-cum / c if c > 0 else 0.0))
        cum += c
    return None


def payback_eoy(cash_flows, years) -> Optional[int]:
    """Textbook payback θ: the smallest EOY k at which the cumulative cash flow (from EOY 0)
    is ≥ 0 (Sullivan et al., Eq. 5-9 / 5-10). Whole years, no interpolation."""
    cum = np.cumsum(np.asarray(cash_flows, dtype=float))
    t = np.asarray(years)
    invested = False
    for k, c in zip(t, cum):
        if c < -1e-9:
            invested = True
        elif invested:
            return int(k)
    return None if invested else int(t[0])


def future_worth(rate: float, pw: float, n: int) -> float:
    """FW at EOY n of a present worth at EOY 0: FW = PW·(F/P, r, n)."""
    return float(pw * (1.0 + rate) ** n)


def annual_worth(rate: float, pw: float, n: int) -> float:
    """Equivalent uniform annual worth over EOY 1..n: AW = PW·(A/P, r, n)."""
    if n <= 0:
        return float("nan")
    if abs(rate) < 1e-12:
        return float(pw / n)
    return float(pw * rate * (1.0 + rate) ** n / ((1.0 + rate) ** n - 1.0))
