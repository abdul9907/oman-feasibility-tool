"""Debt schedule.

Debt D = debt share × TCI, drawn at the end of each construction year in proportion to the
capital spending profile. Repayment over operating years 1..tenor:
    grace years      : interest only
    remaining n years: annuity  PMT = D·i / (1 − (1 + i)^−n)   (D/n when i = 0)
                       or equal principal D/n per year
Interest_t = i × opening balance_t. Interest is tax-deductible (levered P&L only).
Interest accruing during construction (multi-year construction) is paid in cash by equity and is
conservatively treated as non-deductible.
"""
from __future__ import annotations

import numpy as np

from ..models import InputError


def loan_schedule(principal: float, rate: float, tenor: int, grace: int, n_years: int,
                  kind: str = "annuity") -> dict[str, np.ndarray]:
    interest = np.zeros(n_years)
    repay = np.zeros(n_years)
    opening = np.zeros(n_years)
    if principal <= 0:
        return {"opening": opening, "interest": interest, "principal": repay,
                "closing": np.zeros(n_years)}
    if rate < 0:
        raise InputError("Interest rate cannot be negative")
    if tenor <= grace:
        raise InputError("Loan tenor must be longer than the grace period")
    if tenor > n_years:
        raise InputError(f"Loan tenor ({tenor} y) exceeds project lifetime ({n_years} y)")
    n = tenor - grace
    if kind == "annuity":
        pmt = principal / n if rate == 0 else principal * rate / (1 - (1 + rate) ** -n)
    elif kind != "equal_principal":
        raise InputError(f"Unknown repayment type '{kind}'")
    bal = principal
    for t in range(n_years):
        opening[t] = bal
        interest[t] = rate * bal
        if grace <= t < tenor:
            repay[t] = (pmt - interest[t]) if kind == "annuity" else principal / n
            repay[t] = min(repay[t], bal)
            if t == tenor - 1:
                repay[t] = bal          # clear rounding residue
        bal -= repay[t]
    closing = opening - repay
    return {"opening": opening, "interest": interest, "principal": repay, "closing": closing}
