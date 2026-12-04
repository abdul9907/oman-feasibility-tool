"""Depreciation and corporate income tax.

Depreciation (non-cash; reduces taxable income only):
    straight line      D_t = base / life               for t = 1..life
    declining balance  D_t = rate × opening book value (no switch; residual written off at end)

Corporate income tax with tax holiday and loss carry-forward:
    taxable_t = max(0, EBT_t − losses brought forward still within the carry-forward window)
    tax_t     = CIT rate × taxable_t, or 0 during a tax-holiday year
Losses are used oldest first. A loss older than ``loss_carryforward_years`` expires.
Losses incurred in holiday years lapse unless ``losses_cf_from_holiday`` is True.
Tax is never negative (stand-alone project, no group relief).
"""
from __future__ import annotations

import numpy as np

from ..models import InputError


def depreciation_schedule(base: float, method: str, n_years: int, life: float = 10.0,
                          rate: float = 0.1) -> np.ndarray:
    d = np.zeros(n_years)
    if base <= 0 or n_years <= 0:
        return d
    if method == "straight_line":
        if life <= 0:
            raise InputError("Depreciation life must be positive")
        annual = base / life
        remaining = base
        for t in range(n_years):
            d[t] = min(annual, remaining)
            remaining -= d[t]
            if remaining <= 1e-9:
                break
    elif method == "declining_balance":
        if not 0 < rate <= 1:
            raise InputError("Declining-balance rate must be in (0, 1]")
        book = base
        for t in range(n_years):
            d[t] = rate * book
            book -= d[t]
    else:
        raise InputError(f"Unknown depreciation method '{method}'")
    return d


def corporate_tax(ebt: np.ndarray, rate: float, holiday_years: int = 0,
                  cf_years: int = 0, cf_from_holiday: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Return (tax, taxable_income) arrays for operating years (index 0 = year 1)."""
    n = len(ebt)
    tax = np.zeros(n)
    taxable = np.zeros(n)
    losses: list[list[float]] = []   # [year_index, remaining]
    for t in range(n):
        losses = [l for l in losses if t - l[0] <= cf_years and l[1] > 1e-12]
        in_holiday = t < holiday_years
        if ebt[t] < 0:
            if cf_years > 0 and (not in_holiday or cf_from_holiday):
                losses.append([t, -ebt[t]])
            continue
        if in_holiday:
            continue
        income = ebt[t]
        for l in losses:
            use = min(l[1], income)
            l[1] -= use
            income -= use
            if income <= 0:
                break
        taxable[t] = income
        tax[t] = rate * income
    return tax, taxable
