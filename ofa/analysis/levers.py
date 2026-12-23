"""Economic 'levers': named, documented ways to perturb a project for scenarios and sensitivity.

Each lever applies a *relative* change (e.g. +0.10 = +10 %) to a copy of the project.
"""
from __future__ import annotations

from ..models import Project

LEVERS = {
    "capex": "Capital cost (equipment, absolute CAPEX overrides, site infrastructure)",
    "construction_cost": "Construction cost (buildings and construction-expense factors)",
    "selling_price": "Product selling price",
    "raw_material_price": "Raw material prices",
    "electricity_price": "Electricity tariff",
    "gas_price": "Natural gas price",
    "lpg_price": "LPG price",
    "water_price": "Water tariff",
    "utilization": "Capacity utilization (capped at 100 %)",
    "labour_cost": "Salaries",
    "fixed_opex": "Other fixed operating costs (maintenance %, insurance %, other fixed lines)",
    "interest_rate": "Loan interest rate",
    "discount_rate": "Project discount rate",
}


def with_fuels(p: Project, levers: list[str]) -> list[str]:
    """Lever list for this project: the LPG price is tested only when the plant burns LPG, and takes the gas
    price's place when no natural gas is used."""
    cats = {m.category for m in p.opex.materials}
    out = []
    for k in levers:
        if k == "gas_price" and "LPG" in cats:
            out += (["gas_price"] if "Natural gas" in cats else []) + ["lpg_price"]
        else:
            out.append(k)
    return out


def _scale_materials(p: Project, category: str, f: float) -> None:
    for m in p.opex.materials:
        if m.category == category and m.price is not None:
            m.price *= f


def apply_lever(project: Project, lever: str, change: float) -> Project:
    if lever not in LEVERS:
        raise KeyError(f"Unknown lever '{lever}'")
    p = project.copy()
    f = 1.0 + change
    if f < 0:
        raise ValueError("A change below −100 % is not meaningful")
    if lever == "capex":
        for e in p.capex.equipment:
            e.cost *= f
        p.capex.overrides = {k: v * f for k, v in p.capex.overrides.items()}
        p.capex.location_infrastructure *= f
        if p.capex.fci_lump_sum is not None:
            p.capex.fci_lump_sum *= f
    elif lever == "construction_cost":
        from ..engine.capex import effective_factors
        fac = effective_factors(p)
        for k in ("buildings", "construction_expenses"):
            if k in p.capex.overrides:
                p.capex.overrides[k] *= f
            else:
                p.capex.factors[k] = fac.get(k, 0.0) * f
    elif lever == "selling_price":
        if p.revenue.price is not None:
            p.revenue.price *= f
    elif lever == "raw_material_price":
        _scale_materials(p, "Raw materials", f)
    elif lever == "electricity_price":
        _scale_materials(p, "Electricity", f)
    elif lever == "gas_price":
        _scale_materials(p, "Natural gas", f)
    elif lever == "lpg_price":
        _scale_materials(p, "LPG", f)
    elif lever == "water_price":
        _scale_materials(p, "Water", f)
    elif lever == "utilization":
        p.spec.utilization = min(1.0, p.spec.utilization * f)
        p.spec.ramp_up = [min(1.0, u * f) for u in p.spec.ramp_up]
    elif lever == "labour_cost":
        for s in p.opex.staff:
            s.monthly_salary *= f
    elif lever == "fixed_opex":
        p.opex.maintenance_pct_fci *= f
        p.opex.insurance_pct_fci *= f
        for c in p.opex.other_fixed:
            c.annual_cost *= f
        p.opex.logistics_fixed *= f
    elif lever == "interest_rate":
        p.financing.interest_rate *= f
    elif lever == "discount_rate":
        if p.financing.discount_rate is not None:
            p.financing.discount_rate *= f
    return p


def metrics(r) -> dict:
    return {"NPV (OMR)": r.value("npv"), "IRR": r.value("irr"), "ROI": r.value("roi"),
            "Payback (yr)": r.value("payback"), "Avg net profit (OMR/yr)": r.value("avg_net_profit"),
            "Annual net profit (OMR/yr)": r.value("net_profit"), "EBITDA (OMR/yr)": r.value("ebitda"),
            "Unit cost (OMR/unit)": r.value("unit_cost"), "MSP (OMR/unit)": r.value("msp"),
            "TCI (OMR)": r.value("tci"), "Annual OPEX (OMR/yr)": r.value("opex_total")}
