"""Deterministic, rule-based insights: always available, with or without an AI key.

Every statement is generated from engine results and the project's provenance tags, so it can be
checked line by line.
"""
from __future__ import annotations

from ..analysis import evidence, sensitivity
from ..analysis.levers import with_fuels
from ..data.registry import Registry
from ..defaults import DEFAULT_ASSUMPTIONS
from ..engine import Results, evaluate
from ..models import Project


def missing_and_weak_inputs(p: Project, reg: Registry) -> list[str]:
    out = []
    if p.revenue.price is None:
        out.append("No selling price: NPV, IRR and payback cannot be assessed (MSP is shown instead).")
    if not p.opex.materials or all(m.category != "Raw materials" for m in p.opex.materials):
        out.append("No raw materials entered: operating cost is probably understated.")
    if not p.opex.staff:
        out.append("No manpower entered.")
    if p.opex.land_area_m2 == 0:
        out.append("No plot area: land rental is zero.")
    defaults = [k for k in DEFAULT_ASSUMPTIONS if p.provenance.get(k) == "default"]
    if defaults:
        out.append(f"{len(defaults)} secondary assumptions still use published default values "
                   "(maintenance, insurance, overheads, depreciation, working capital).")
    for pid, v in p.user_values.items():
        prm = reg.get(pid)
        if prm:
            out.append(f"'{prm['name']}' = {v} {prm['unit']} is user-supplied (database: "
                       f"{prm['status']}); confirm it with the supplier or zone operator.")
    for x in evidence.assess(p, evaluate(p)).to_replace:
        out.append(f"{x['item']} ({x['share']:.0%} of annual cost) is a placeholder: replace it with a quotation or a "
                   "sourced price.")
    if p.notes.get("illustrative"):
        out.append("This project contains illustrative assumptions: " + p.notes["illustrative"])
    return out


def interpret(p: Project, r: Results, reg: Registry) -> dict[str, list[str]]:
    I = r.indicators
    v = r.value
    rate = p.financing.discount_rate
    s: dict[str, list[str]] = {"Result": [], "Key drivers": [], "Risks": [],
                               "Missing or weak inputs": missing_and_weak_inputs(p, reg),
                               "Before a detailed study, obtain": []}
    npv, irr, msp, price = v("npv"), v("irr"), v("msp"), p.revenue.price
    ev = evidence.assess(p, r)
    if npv is not None and ev.positive is None:
        s["Result"].append(f"Calculated NPV is {npv:,.0f} OMR at a {rate:.1%} discount rate, but it rests on placeholder "
                           "costs and is not a verdict.")
    elif npv is not None:
        s["Result"].append(f"Project NPV is {npv:,.0f} OMR at a {rate:.1%} discount rate: the "
                           f"project {'earns more than' if npv > 0 else 'does not earn'} the "
                           "required return under the current assumptions.")
    if irr is not None:
        s["Result"].append(f"Project IRR is {irr:.1%} vs the {rate:.1%} hurdle.")
    elif r.irr_project.message:
        s["Result"].append(r.irr_project.message)
    if msp is not None and price:
        margin = (price - msp) / price
        s["Result"].append(f"Minimum selling price {msp:,.2f} OMR/{r.base_unit} vs assumed price "
                           f"{price:,.2f}: a {margin:.0%} price cushion.")
        if margin < 0.10:
            s["Risks"].append("Price cushion below 10 %: a modest price fall makes the project "
                              "unviable.")
    be = v("breakeven_fraction")
    if be is not None:
        s["Result"].append(f"Break-even at {be:.0%} of nameplate capacity vs planned "
                           f"{p.spec.utilization:.0%} utilization.")
        if be > 0.7:
            s["Risks"].append("Break-even above 70 % of capacity: high operating leverage.")
    pb = v("payback")
    if npv is not None and pb is None:
        s["Risks"].append("Investment is not paid back within the project lifetime.")
    if npv is not None:
        levers = with_fuels(p, ["selling_price", "capex", "raw_material_price", "utilization",
                                "electricity_price", "gas_price", "labour_cost"])
        tor, base = sensitivity.tornado(p, levers, 0.2)
        for _, row in tor.head(3).iterrows():
            s["Key drivers"].append(f"{row['parameter']}: ±20 % moves NPV between "
                                    f"{row['low_value']:,.0f} and {row['high_value']:,.0f} OMR.")
        flips = tor[(tor.low_value < 0) != (tor.high_value < 0)]
        for _, row in flips.iterrows():
            s["Risks"].append(f"NPV changes sign within ±20 % of {row['parameter'].lower()}.")
    cap = r.capex.categories
    top_capex = max(cap, key=cap.get)
    s["Key drivers"].append(f"Largest CAPEX item: {top_capex} ({cap[top_capex] / v('tci'):.0%} of TCI).")
    opx = r.opex_breakdown
    if opx:
        top = max(opx, key=opx.get)
        s["Key drivers"].append(f"Largest operating cost: {top} ({opx[top] / max(sum(opx.values()), 1):.0%} of OPEX).")
    s["Risks"].append("Estimate accuracy is screening-level (AACE Class 4–5, about −30 %/+50 %).")
    s["Before a detailed study, obtain"] = [
        "Vendor quotations for the main equipment (replace factored estimates).",
        "Written tariff confirmation for electricity (Cost Reflective Tariff), water and gas "
        "from the supplier/zone operator.",
        "Land allocation terms and rent from the zone operator.",
        "Confirmation of incentive eligibility (tax holiday, customs exemption) from the "
        "licensing authority.",
        "Market study: achievable price, volumes and competition.",
        "Financing term sheet (interest rate, tenor, security).",
    ]
    return s
