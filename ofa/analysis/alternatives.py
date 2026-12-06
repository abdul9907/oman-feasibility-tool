"""Compare a base project with alternative ways of serving the same market.

An alternative is either
* a *variant*: a complete project (different capacity, location, technology or a partial
  manufacturing route), evaluated by the same engine; or
* *trading*: importing and reselling the product (``ofa.analysis.trading``).

All alternatives are ranked on project NPV at each one's own discount rate (normally the same).
For mutually exclusive options NPV is the decision criterion; IRR is shown for information only.
The diagnosis that explains *why* the base case fails is rule-based and reproducible
(``diagnose``): every statement is computed from engine results.
"""
from __future__ import annotations

import math
from typing import Optional

import pandas as pd

from ..engine import Results, evaluate
from ..knowledge.processes import find_template
from ..models import InputError, Project
from ..units import OperatingSchedule, rate_to_annual
from . import gap, trading

LABOUR_EXPONENT = 0.25   # rule of thumb: operating labour grows roughly with capacity^0.2–0.25


def _annual(p: Project) -> float:
    a, _ = rate_to_annual(p.spec.capacity_value or 0, p.spec.capacity_unit,
                          OperatingSchedule(p.spec.hours_per_day, p.spec.days_per_year))
    return a


def capacity_variant(p: Project, factor: float, name: Optional[str] = None) -> dict:
    """Same plant at ``factor`` × capacity. Equipment cost follows each item's cost-capacity exponent
    (six-tenths rule by default) from the current size; staff headcount follows capacity^0.25; land
    follows capacity^0.5 (layout heuristic); specific consumptions and unit prices stay the same
    (they are per unit of product, i.e. they scale linearly with output)."""
    if factor <= 0:
        raise ValueError("Capacity factor must be positive")
    v = p.copy()
    v.alternatives = []
    annual = _annual(p)
    for e in v.capex.equipment:
        if not e.ref_capacity:
            e.ref_capacity = annual            # cost as entered applies at the current size
    v.spec.capacity_value = p.spec.capacity_value * factor
    for s in v.opex.staff:
        s.headcount = max(1, round(s.headcount * factor ** LABOUR_EXPONENT))
    v.opex.land_area_m2 = round(p.opex.land_area_m2 * math.sqrt(factor), -2)
    v.capex.location_infrastructure = p.capex.location_infrastructure * factor ** 0.6
    if v.capex.fci_lump_sum is not None:
        v.capex.fci_lump_sum = p.capex.fci_lump_sum * factor ** 0.6
    v.meta.name = name or f"{p.meta.name}: capacity × {factor:g}"
    return {"name": v.meta.name, "kind": "variant",
            "description": f"Same process at {factor:g} × capacity "
                           f"({v.spec.capacity_value:,.0f} {v.spec.capacity_unit}).",
            "basis": "Equipment scaled with each item's cost-capacity exponent (default 0.6) from the "
                     "current size; staff × factor^0.25; land × factor^0.5; per-unit consumptions and "
                     "prices unchanged. The market must absorb the extra output.",
            "project": v.to_dict()}


def location_variant(p: Project, location_id: str, location_name: str = "") -> dict:
    v = p.copy()
    v.alternatives = []
    v.spec.location_id = location_id
    if p.spec.location_id in p.incentives_claimed and location_id not in v.incentives_claimed:
        v.incentives_claimed[location_id] = list(p.incentives_claimed[p.spec.location_id])
    for path in [k for k, t in v.provenance.items() if t.startswith("sourced:")]:
        v.provenance.pop(path)                  # let the database fill the new location's values
    v.meta.name = f"{p.meta.name}: at {location_name or location_id}"
    return {"name": f"Same plant at {location_name or location_id}", "kind": "variant",
            "description": f"Same plant at {location_name or location_id}.",
            "basis": "Tariffs, land rent and taxes from the Oman database for that location; your own "
                     "entered values and incentive claims carried over.",
            "project": v.to_dict()}


def project_variant(v: Project, name: str, description: str, basis: str) -> dict:
    v = v.copy()
    v.alternatives = []
    return {"name": name, "kind": "variant", "description": description, "basis": basis,
            "project": v.to_dict()}


def trading_alternative(ti: trading.TradingInputs, name: str = "Import and trade",
                        description: str = "", basis: str = "") -> dict:
    return {"name": name, "kind": "trading", "description": description or
            "Import the finished product and resell it (no manufacturing).", "basis": basis,
            "trading": ti.to_dict()}


def _row(name, kind, r: Optional[Results], err: str = "", npv=None, irr=None, pb=None, tci=None,
         unit_cost=None, msp=None, desc="", basis=""):
    if r is not None:
        npv, irr, pb, tci = r.value("npv"), r.value("irr"), r.value("payback"), r.value("tci")
        unit_cost, msp = r.value("unit_cost"), r.value("msp")
    return {"Option": name, "Type": kind, "Investment TCI (OMR)": tci, "NPV (OMR)": npv, "IRR": irr,
            "Payback after start-up (yr)": pb, "Unit cost (OMR/unit)": unit_cost,
            "MSP (OMR/unit)": msp, "Description": desc, "Basis": basis, "Error": err}


def compare(p: Project, prepare=None) -> pd.DataFrame:
    """Evaluate the base and every stored alternative. ``prepare`` (optional) is applied to each
    project before evaluation, e.g. to fill location data from the Oman database."""
    prep = prepare or (lambda x: x)
    base = prep(p)
    rb = evaluate(base)
    rows = [_row(f"Base case: {p.meta.name}", "Manufacture (base)", rb,
                 desc=p.meta.technology or "", basis="As entered")]
    for a in p.alternatives or []:
        try:
            if a["kind"] == "trading":
                out = trading.compare(base, trading.TradingInputs(**a["trading"]), rb)
                t = out["trade"]
                rows.append(_row(a["name"], "Import and trade", None, npv=t["NPV (OMR)"], irr=t["IRR"],
                                 pb=t["Payback after start-up (yr)"], tci=float(t["Investment (OMR)"]),
                                 unit_cost=float(t["Unit cost of product sold (OMR/unit)"]),
                                 desc=a.get("description", ""), basis=a.get("basis", "")))
            else:
                v = prep(Project.from_dict(a["project"]))
                rows.append(_row(a["name"], "Manufacture (variant)", evaluate(v),
                                 desc=a.get("description", ""), basis=a.get("basis", "")))
        except (InputError, ValueError, KeyError, TypeError) as e:
            rows.append(_row(a.get("name", "?"), a.get("kind", "?"), None, err=str(e),
                             desc=a.get("description", "")))
    df = pd.DataFrame(rows)
    df["Rank by NPV"] = df["NPV (OMR)"].rank(ascending=False, method="min")
    return df


def diagnose(p: Project, r: Results) -> list[str]:
    """Rule-based diagnosis of why a project is (not) feasible. Every number is from the engine."""
    out = []
    u, price, npv = r.base_unit, p.revenue.price, r.value("npv")
    rate, N = p.financing.discount_rate, p.spec.lifetime_years
    srow = r.table[r.table.operating_year == r.steady_year].iloc[0]
    q = srow.saleable_production
    if npv is not None:
        out.append(f"NPV is {npv:,.0f} OMR at a {rate:.0%} discount rate: the project "
                   + ("earns more than" if npv >= 0 else "does not earn") + " the required return.")
    if price and r.value("msp"):
        out.append(f"Minimum selling price {r.value('msp'):,.2f} OMR/{u} vs assumed price {price:,.2f}: "
                   f"the price would have to be {r.value('msp') / price - 1:+.0%} different for NPV = 0.")
    if q > 0 and rate:
        crf = rate * (1 + rate) ** N / ((1 + rate) ** N - 1)
        cap_charge = r.value("tci") * crf / q
        cash = r.value("unit_cash_cost") or 0.0
        out.append(f"Per {u} sold: cash operating cost {cash:,.2f} OMR + capital recovery "
                   f"{cap_charge:,.2f} OMR (TCI × (A/P, {rate:.0%}, {N}) ÷ annual sales) = "
                   f"{cash + cap_charge:,.2f} OMR" + (f" vs price {price:,.2f}." if price else "."))
        if price:
            share = cap_charge / price
            if share > 0.3:
                out.append(f"Capital recovery alone takes {share:.0%} of the price: the plant is capital-"
                           "intensive for its output (small scale or costly equipment).")
    lines = sorted(r.capex.equipment_lines, key=lambda l: -l["cost_omr"]) if r.capex.equipment_lines else []
    pec = sum(l["cost_omr"] for l in lines)
    if pec > 0:
        top = lines[0]
        out.append(f"Largest equipment item: {top['name']} = {top['cost_omr']:,.0f} OMR, "
                   f"{top['cost_omr'] / pec:.0%} of purchased equipment cost; installation, buildings, "
                   "engineering and working capital are estimated in proportion to equipment cost, so it "
                   "drives the whole investment.")
    comps = sorted(((k, v) for k, v in r.unit_cost.items() if v > 0), key=lambda kv: -kv[1])[:3]
    if comps:
        out.append("Largest cost items per unit: " + ", ".join(f"{k} {v:,.2f}" for k, v in comps) + f" OMR/{u}.")
    tid, T = find_template(p.meta.product or "", p.meta.industry or "")
    if tid != "generic" and T.get("ref_capacity"):
        ratio = _annual(p) / T["ref_capacity"]
        if ratio < 0.5:
            out.append(f"The plant is {ratio:.2f}× the size of the knowledge-base reference plant for this "
                       "product; with equipment cost ∝ capacity^0.6, cost per unit of capacity is "
                       f"{ratio ** -0.4:.1f}× the reference: economies of scale are lost.")
    be = r.value("breakeven_fraction")
    if be is not None:
        out.append(f"Break-even at {be:.0%} of nameplate vs planned utilization {p.spec.utilization:.0%}.")
    if npv is not None and npv < 0:
        g = gap.gap_table(p).dropna(subset=["change"])
        g = g[~g.status.str.contains("not achievable")]
        if not g.empty:
            out.append("Single changes that would each bring NPV to zero: " + "; ".join(
                f"{x.parameter.lower()} {x.change:+.0%}" for x in g.head(3).itertuples()) + ".")
    return out
