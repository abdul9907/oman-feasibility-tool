"""Production, revenue and operating cost for one operating year.

Production chain (all annual, in the product's base unit: t, m3 or unit):
    nameplate  = capacity converted with the operating schedule (units.rate_to_annual)
    actual     = nameplate × utilization(year)
    saleable   = actual × saleable yield

Variable costs scale with actual (or saleable) production; fixed costs do not.
    material cost  = specific consumption × actual × price × (1 + duty if imported, non-exempt)
                     × (1 + VAT if input VAT on OPEX is not recoverable)
"""
from __future__ import annotations

from ..models import InputError, Project

VARIABLE_ORDER = ["Raw materials", "Electricity", "Water", "Natural gas", "LPG", "Other utilities",
                  "Packaging", "Logistics (variable)", "Sales & royalties", "Other variable"]
FIXED_ORDER = ["Manpower", "Maintenance", "Insurance", "Land rental", "Plant overheads",
               "Logistics (fixed)", "Utilities (fixed)", "Other fixed"]


def utilization_for_year(project: Project, op_year: int) -> float:
    """op_year is 1-based."""
    ramp = project.spec.ramp_up or []
    if op_year <= len(ramp):
        return ramp[op_year - 1]
    return project.spec.utilization


def _material_multiplier(project: Project, line) -> float:
    m = 1.0
    if line.imported and not line.duty_exempt:
        if project.tax.customs_duty_rate is None:
            raise InputError(f"Customs duty rate missing for imported input '{line.name}'")
        m *= 1.0 + project.tax.customs_duty_rate
    if not project.opex.vat_recoverable_on_opex:
        m *= 1.0 + (project.tax.vat_rate or 0.0)
    return m


def operating_year(project: Project, actual: float, saleable: float, price: float,
                   fci: float, esc_price: float, esc_cost: float, year: int = 1) -> dict:
    """Return revenue and cost breakdown for one operating year."""
    o, r = project.opex, project.revenue
    rev_main = saleable * price * esc_price
    rev_by = sum(actual * b.yield_per_unit * b.price for b in r.byproducts) * esc_price
    revenue = rev_main + rev_by

    var = {k: 0.0 for k in VARIABLE_ORDER}
    fix = {k: 0.0 for k in FIXED_ORDER}
    for line in o.materials:
        mult = _material_multiplier(project, line) * esc_cost
        cat = line.category if line.category in var else "Other variable"
        var[cat] += line.specific_consumption * actual * line.price * mult
        if line.fixed_annual_consumption:
            fix["Utilities (fixed)" if cat != "Raw materials" else "Other fixed"] += \
                line.fixed_annual_consumption * line.price * mult
    var["Logistics (variable)"] = o.logistics_per_unit * saleable * esc_cost
    var["Sales & royalties"] = o.variable_pct_revenue * revenue
    var["Other variable"] += o.other_variable_per_unit * actual * esc_cost

    labour = sum(s.headcount * s.monthly_salary * s.months_per_year * (1 + s.on_cost_pct)
                 for s in o.staff) * esc_cost
    maint = o.maintenance_pct_fci * fci * esc_cost
    fix["Manpower"] = labour
    fix["Maintenance"] = maint
    fix["Insurance"] = o.insurance_pct_fci * fci * esc_cost
    if o.land_area_m2 > 0:
        if o.land_rent_omr_m2_yr is None:
            raise InputError("Land rental rate (OMR/m²/year) missing for the selected location")
        if year > (o.land_rent_free_years or 0):
            fix["Land rental"] = o.land_area_m2 * o.land_rent_omr_m2_yr * esc_cost
    fix["Plant overheads"] = o.overhead_pct_labour_maint * (labour + maint)
    fix["Logistics (fixed)"] = o.logistics_fixed * esc_cost
    fix["Other fixed"] += sum(c.annual_cost for c in o.other_fixed) * esc_cost

    variable = sum(var.values())
    fixed = sum(fix.values())
    return {"revenue_main": rev_main, "revenue_byproducts": rev_by, "revenue": revenue,
            "variable": var, "fixed": fix, "variable_total": variable, "fixed_total": fixed,
            "opex_total": variable + fixed}
