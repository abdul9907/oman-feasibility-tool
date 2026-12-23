"""Capital cost estimation: fixed capital investment (FCI), working capital, TCI.

Method: factored estimate on delivered purchased-equipment cost (PEC), ratio-factor method
(Peters, Timmerhaus & West 2003, Table 6-9), with any factor replaceable by an absolute value.

    Direct costs      D = PEC + Σ direct factors·PEC + site infrastructure (location)
    Indirect costs    I = Σ indirect factors·PEC
    Contingency       C = c%·(D + I)          (or preset factor·PEC)
    Customs duty      Y = duty rate · imported, non-exempt PEC     (capitalised)
    Start-up          S = s% · (D + I + C + Y)
    FCI (ex-VAT)      = D + I + C + Y + S
    Input VAT         V = VAT rate · VAT-applicable share · FCI
        recoverable part      -> timing only, not in TCI, not depreciated
        non-recoverable part  -> capitalised into the depreciable base
    Depreciable base  = FCI + non-recoverable VAT
    Fixed capital     = depreciable base + land premium (not depreciated)
    TCI               = fixed capital + working capital
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..costing import factors as _factors  # noqa: F401 - adds the "lines" preset to the table
from ..models import (CAPEX_CATEGORY_OF_FACTOR, CAPEX_FACTOR_PRESETS, DIRECT_FACTORS,
                      INDIRECT_FACTORS, InputError, Project)


@dataclass
class CapexResult:
    pec: float                      # delivered purchased-equipment cost, ex-duty, ex-VAT
    equipment_lines: list[dict]
    customs_duty: float
    direct: float
    indirect: float
    contingency: float
    startup: float
    fci: float                      # ex-VAT, incl. duty
    input_vat: float
    vat_recoverable: float
    vat_non_recoverable: float
    depreciable_base: float
    buildings_base: float           # part of depreciable base depreciated as buildings
    plant_base: float
    land_premium: float
    fixed_capital: float            # depreciable base + land premium
    working_capital: float = 0.0
    tci: float = 0.0
    factor_lines: dict[str, float] = field(default_factory=dict)
    categories: dict[str, float] = field(default_factory=dict)

    def finalize(self, working_capital: float) -> None:
        self.working_capital = working_capital
        self.tci = self.fixed_capital + working_capital
        self.categories["Working capital"] = working_capital


def effective_factors(project: Project) -> dict[str, float]:
    c = project.capex
    base = dict(CAPEX_FACTOR_PRESETS.get(c.factor_preset, {k: 0.0 for k in
                                                           CAPEX_FACTOR_PRESETS["fluid"]}))
    base.update(c.factors or {})
    return base


def equipment_cost_omr(item, fx_rates: dict[str, float], annual_capacity_base: float) -> float:
    if item.currency not in fx_rates:
        raise InputError(f"No exchange rate for currency '{item.currency}' "
                         f"(equipment '{item.name}')")
    cost = item.cost * item.quantity * fx_rates[item.currency] * item.cost_index_ratio
    if item.ref_capacity:
        if item.ref_capacity <= 0:
            raise InputError(f"Reference capacity of '{item.name}' must be positive")
        cost *= (annual_capacity_base / item.ref_capacity) ** item.scaling_exponent
    return cost


def _lump_sum_capex(project: Project) -> CapexResult:
    """Known fixed capital (e.g. an EPC quote): no factoring, whole amount depreciated as plant."""
    c, t = project.capex, project.tax
    fci = float(c.fci_lump_sum)
    if fci <= 0:
        raise InputError("Known fixed capital investment must be greater than zero")
    input_vat = (t.vat_rate or 0.0) * c.vat_applicable_share * fci
    vat_rec = input_vat * t.vat_recoverable_share
    vat_nonrec = input_vat - vat_rec
    dep_base = fci + vat_nonrec
    cats = {"Fixed capital (known total, user estimate)": fci,
            "Non-recoverable VAT": vat_nonrec, "Land premium": c.land_premium}
    return CapexResult(pec=0.0, equipment_lines=[], customs_duty=0.0, direct=fci, indirect=0.0,
                       contingency=0.0, startup=0.0, fci=fci, input_vat=input_vat,
                       vat_recoverable=vat_rec, vat_non_recoverable=vat_nonrec,
                       depreciable_base=dep_base, buildings_base=0.0, plant_base=dep_base,
                       land_premium=c.land_premium, fixed_capital=dep_base + c.land_premium,
                       factor_lines={}, categories=cats)


def compute_capex(project: Project, annual_nameplate_base: float) -> CapexResult:
    c, t = project.capex, project.tax
    if c.fci_lump_sum is not None:
        return _lump_sum_capex(project)
    factors = effective_factors(project)

    lines, pec, dutiable = [], 0.0, 0.0
    for item in c.equipment:
        cost = equipment_cost_omr(item, project.fx_rates, annual_nameplate_base)
        lines.append({"name": item.name, "cost_omr": cost, "imported": item.imported,
                      "duty_exempt": item.duty_exempt})
        pec += cost
        if item.imported and not item.duty_exempt:
            dutiable += cost
    if pec <= 0 and not c.overrides:
        raise InputError("CAPEX: enter at least one equipment item (or absolute cost overrides)")

    if dutiable > 0 and t.customs_duty_rate is None:
        raise InputError("Customs duty rate is missing but imported, non-exempt equipment exists")
    duty = dutiable * (t.customs_duty_rate or 0.0)

    factor_lines = {}
    for key in DIRECT_FACTORS + INDIRECT_FACTORS:
        factor_lines[key] = float(c.overrides[key]) if key in c.overrides \
            else factors.get(key, 0.0) * pec
    direct = pec + sum(factor_lines[k] for k in DIRECT_FACTORS) + c.location_infrastructure
    indirect = sum(factor_lines[k] for k in INDIRECT_FACTORS)
    if "contingency" in c.overrides:
        contingency = float(c.overrides["contingency"])
    elif c.contingency_pct is not None:
        contingency = c.contingency_pct * (direct + indirect)
    else:
        contingency = factors.get("contingency", 0.0) * pec
    pre_startup = direct + indirect + contingency + duty
    startup = c.startup_pct_fci * pre_startup
    fci = pre_startup + startup

    vat_rate = t.vat_rate or 0.0
    input_vat = vat_rate * c.vat_applicable_share * fci
    vat_rec = input_vat * t.vat_recoverable_share
    vat_nonrec = input_vat - vat_rec
    dep_base = fci + vat_nonrec

    # Buildings class for tax depreciation: the buildings share of direct cost, applied to the
    # depreciable base excluding customs duty (duty is paid on imported equipment, so it is plant).
    # Indirect costs, contingency and start-up are thereby allocated pro rata to all direct items.
    share_bld = factor_lines["buildings"] / direct if direct > 0 else 0.0
    buildings_base = (dep_base - duty) * share_bld

    cats = {"Equipment (delivered)": pec, "Customs duties": duty}
    for key, val in factor_lines.items():
        cat = CAPEX_CATEGORY_OF_FACTOR[key]
        cats[cat] = cats.get(cat, 0.0) + val
    cats["Infrastructure"] = cats.get("Infrastructure", 0.0) + c.location_infrastructure
    cats["Contingency"] = contingency
    cats["Start-up"] = startup
    cats["Non-recoverable VAT"] = vat_nonrec
    cats["Land premium"] = c.land_premium
    order = ["Equipment (delivered)", "Customs duties", "Installation", "Construction",
             "Infrastructure", "Engineering & fees", "Contingency", "Start-up",
             "Non-recoverable VAT", "Land premium"]
    cats = {k: cats.get(k, 0.0) for k in order}

    return CapexResult(pec=pec, equipment_lines=lines, customs_duty=duty, direct=direct,
                       indirect=indirect, contingency=contingency, startup=startup, fci=fci,
                       input_vat=input_vat, vat_recoverable=vat_rec,
                       vat_non_recoverable=vat_nonrec, depreciable_base=dep_base,
                       buildings_base=buildings_base, plant_base=dep_base - buildings_base,
                       land_premium=c.land_premium, fixed_capital=dep_base + c.land_premium,
                       factor_lines=factor_lines, categories=cats)


def working_capital(project: Project, capex: CapexResult, steady_cash_opex: float) -> float:
    c = project.capex
    factors = effective_factors(project)
    m = c.wc_method
    if m == "factor_pec":
        f = c.wc_value if c.wc_value is not None else factors.get("working_capital", 0.0)
        return f * capex.pec
    if m == "pct_fci":
        if c.wc_value is None:
            raise InputError("Working capital: % of FCI not given")
        return c.wc_value * capex.fci
    if m == "months_cash_opex":
        if c.wc_value is None:
            raise InputError("Working capital: months of operating cost not given")
        return c.wc_value / 12.0 * steady_cash_opex
    if m == "value":
        if c.wc_value is None:
            raise InputError("Working capital value not given")
        return float(c.wc_value)
    raise InputError(f"Unknown working-capital method '{m}'")
