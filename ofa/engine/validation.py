"""Input validation: returns (errors, warnings). Errors block calculation.

Critical economic values are never silently assumed: if a value the calculation needs is
missing, an error names it so the UI can ask the user (or the Oman database) for it.
"""
from __future__ import annotations

import math

from ..models import Project
from ..units import UnitError, parse_rate_unit


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def validate(p: Project) -> tuple[list[str], list[str]]:
    E, W = [], []
    s, t, f, c, o = p.spec, p.tax, p.financing, p.capex, p.opex

    if s.capacity_value is None:
        E.append("Production capacity is missing")
    elif not _num(s.capacity_value) or s.capacity_value < 0:
        E.append("Production capacity must be a non-negative number")
    elif s.capacity_value == 0:
        W.append("Production capacity is zero: no output, revenue-based indicators are undefined")
    try:
        parse_rate_unit(s.capacity_unit)
    except UnitError as exc:
        E.append(f"Capacity unit: {exc}")
    if not (0 < s.hours_per_day <= 24):
        E.append("Operating hours per day must be between 0 and 24")
    if not (0 < s.days_per_year <= 366):
        E.append("Operating days per year must be between 0 and 366")
    if not (0 <= s.utilization <= 1):
        E.append("Capacity utilization must be between 0 % and 100 %")
    if any((not _num(u)) or u < 0 or u > 1 for u in (s.ramp_up or [])):
        E.append("Ramp-up utilizations must be between 0 % and 100 %")
    if not (0 < s.saleable_yield <= 1):
        E.append("Saleable yield must be in (0, 100 %]")
    if not (isinstance(s.lifetime_years, int) and 1 <= s.lifetime_years <= 60):
        E.append("Project lifetime must be a whole number of years between 1 and 60")
    if not (isinstance(s.construction_years, int) and 0 <= s.construction_years <= 6):
        E.append("Construction period must be 0 to 6 whole years (0 = bought ready to run)")
    if s.ramp_up and isinstance(s.lifetime_years, int) and len(s.ramp_up) >= s.lifetime_years:
        E.append("Ramp-up schedule is as long as the project lifetime")
    prof = c.construction_profile or []
    if prof and s.construction_years > 0 and len(prof) != s.construction_years:
        W.append("Construction spending profile length differs from construction period; "
                 "an even profile is used")
    if prof and any(x < 0 for x in prof):
        E.append("Construction spending profile cannot contain negative values")

    if f.discount_rate is None:
        E.append("Project discount rate is missing")
    elif not (-0.99 < f.discount_rate < 1):
        E.append("Project discount rate must be between −99 % and 100 %")
    if t.cit_rate is None:
        E.append("Corporate income tax rate is missing (select a location or enter it)")
    elif not (0 <= t.cit_rate < 1):
        E.append("Corporate income tax rate must be between 0 and 100 %")
    if t.vat_rate is None:
        E.append("VAT rate is missing (select a location or enter it; enter 0 if not applicable)")
    elif not (0 <= t.vat_rate < 1):
        E.append("VAT rate must be between 0 and 100 %")
    if not (0 <= t.vat_recoverable_share <= 1):
        E.append("Recoverable VAT share must be between 0 and 100 %")
    if t.tax_holiday_years < 0 or t.loss_carryforward_years < 0:
        E.append("Tax holiday and loss carry-forward years cannot be negative")
    if not (0 <= f.debt_share < 1):
        E.append("Debt share must be at least 0 % and below 100 %")
    if f.debt_share > 0:
        if f.interest_rate is None or f.interest_rate < 0:
            E.append("Interest rate is missing or negative")
        if isinstance(s.lifetime_years, int) and f.tenor_years > s.lifetime_years:
            E.append("Loan tenor is longer than the project lifetime")
        if f.tenor_years <= f.grace_years:
            E.append("Loan tenor must be longer than the grace period")
    if f.cost_of_equity is None and f.debt_share > 0:
        W.append("Cost of equity not given: equity NPV is not calculated")

    if p.revenue.price is not None and (not _num(p.revenue.price) or p.revenue.price < 0):
        E.append("Selling price must be a non-negative number")
    for b in p.revenue.byproducts:
        if b.price < 0 or b.yield_per_unit < 0:
            E.append(f"By-product '{b.name}': price and yield must be non-negative")
    for m in o.materials:
        if m.price is None or not _num(m.price):
            E.append(f"Price missing for '{m.name}'")
        elif m.price < 0 or m.specific_consumption < 0:
            E.append(f"'{m.name}': consumption and price must be non-negative")
    for e in c.equipment:
        if not _num(e.cost) or e.cost < 0:
            E.append(f"Equipment '{e.name}': cost must be a non-negative number")
        if e.ref_capacity:
            if not (0.2 <= e.scaling_exponent <= 1.0):
                W.append(f"Equipment '{e.name}': cost-capacity exponent {e.scaling_exponent:g} is outside "
                         "the usual 0.2–1.0 range for equipment (0.6 is only the average)")
            try:
                from ..units import OperatingSchedule, rate_to_annual
                annual, _ = rate_to_annual(s.capacity_value or 0, s.capacity_unit,
                                           OperatingSchedule(s.hours_per_day, s.days_per_year))
                ratio = annual / e.ref_capacity if e.ref_capacity > 0 else 0
                if ratio and not (0.1 <= ratio <= 10):
                    W.append(f"Equipment '{e.name}': capacity is {ratio:.2g}× the size its cost was quoted "
                             "for; the cost-capacity (six-tenths) rule is unreliable beyond about 10× up or "
                             "down. Get a quotation at the new size")
            except (UnitError, ValueError, TypeError):
                pass
    for st in o.staff:
        if st.headcount < 0 or st.monthly_salary < 0:
            E.append(f"Staff '{st.role}': headcount and salary must be non-negative")
    if c.fci_lump_sum is not None:
        if not _num(c.fci_lump_sum) or c.fci_lump_sum <= 0:
            E.append("Known fixed capital investment must be a positive number")
        elif c.wc_method == "factor_pec" and c.wc_value is None:
            W.append("Fixed capital is a known total, so working capital as a factor of equipment "
                     "cost is zero: choose % of FCI, months of operating cost or a value")
    if t.salvage_pct < 0:
        E.append("Salvage value cannot be negative")
    if p.revenue.price is None:
        W.append("Selling price not given")
    return E, W
