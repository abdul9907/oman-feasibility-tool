"""LPG (liquefied petroleum gas) as an alternative fuel to natural gas: prices, energy equivalence, storage.

What was found (retrieved 23 Dec 2026):
* 75 OMR/t: bulk LPG price to industry in Oman, stated by the chief executive of National Gas Company SAOG (the largest
  bulk supplier) on its results call of 26 Aug 2026. The price is subsidised at source and negotiated, not a tariff. It is
  read from a machine transcript, so it is used as an estimate to confirm. Cross-check: the regulated 1.9 OMR per 22 kg
  cylinder (Oman Observer, 31 Aug 2026) is 86 OMR/t.
* Saudi Aramco contract price (CP) for December 2026: propane 730 USD/t, butane 790 USD/t. It is the export value, shown
  as the price to expect if the subsidy ended.
* 61 OMR/t: price from the Omani production source to cylinder-filling companies from 1 May 2017 (Ministry of Oil
  and Gas statement, Al Watan, 2 May 2017). Dated; kept in the database for reference.
* IPCC 2006 defaults for LPG: 47.3 GJ/t net calorific value, 63.1 kg CO₂/GJ.

No official LPG tariff for factories was found. The tool says so and lets the user enter a supplier's price.
"""
from __future__ import annotations

import math

import pandas as pd

from ..models import EquipmentItem, MaterialLine, Project

RETRIEVED = "2026-12-23"
CP_URL = "https://gazewire.com/energy-climate/oil-gas-petrochemicals/aramco-lifts-december-lpg-prices-as-sonatrach-slashes-rates"
CP_URL_2 = "https://www.argaam.com/en/reports/propane-butane-prices/63647?preview=true"
IPCC_URL = "https://www.ipcc-nggip.iges.or.jp/public/2006gl/pdf/2_Volume2/V2_2_Ch2_Stationary_Combustion.pdf"

GJ_PER_MMBTU = 1.055056
LPG_NCV_GJ_T = 47.3                                  # IPCC 2006, Vol. 2, Table 1.2
MMBTU_PER_T = LPG_NCV_GJ_T / GJ_PER_MMBTU            # 44.83 MMBtu (net) per tonne
LPG_TCO2_PER_T = LPG_NCV_GJ_T * 63.1 / 1000          # 2.985 t CO₂ per tonne burnt
PROPANE_SHARE = 0.5                                  # commercial propane-butane mix, screening assumption

FEED_NOTE = ("In this process the fuel is also the raw material. LPG now supplies both, at equal energy. A plant fed with LPG "
             "also needs a pre-reformer, which is not in the equipment cost: confirm the design and the LPG use with the "
             "technology licensor.")
STORAGE_DAYS = 7.0                                   # on-site storage added to the equipment when LPG is chosen
FUEL_PRICES = {"Natural gas": ("natural_gas_industrial", "USD/MMBtu"), "LPG": ("lpg_industrial", "OMR/t")}
STORAGE_NAME, VAPORISER_NAME = "LPG storage vessels", "LPG vaporiser"


def price(p: Project, reg) -> dict:
    """LPG price for the project: {value (OMR/t), tag, note, param}: the user's own price when entered,
    otherwise the calculated estimate."""
    own = p.user_values.get("lpg_industrial")
    if own is not None:
        return dict(value=float(own), tag="user_value:lpg_industrial", param=reg.get("lpg_industrial"),
                    note="Your LPG price, used as entered")
    export = export_value(p, reg)
    later = f" The export value is about {export:,.0f} OMR/t, which is the risk if the subsidy ends." if export else ""
    bulk = reg.get("lpg_oman_bulk")
    if bulk and bulk["value"] is not None:
        return dict(value=float(bulk["value"]), tag="estimate:lpg_oman_bulk", param=bulk, note=(
            f"Bulk LPG price to industry in Oman, {bulk['value']:g} OMR/t, stated by the chief executive of National Gas "
            f"Company ({bulk['effective']}). It is subsidised and negotiated, not an official tariff: confirm it with your "
            f"supplier.{later}"))
    if export is None:
        return dict(value=None, tag="unavailable", param=reg.get("lpg_industrial"), note="Enter a supplier's price")
    return dict(value=export, tag="estimate:lpg_aramco_cp", param=reg.get("lpg_cp_propane"), note=(
        f"Estimate from the Saudi Aramco contract price = {export:,.2f} OMR/t, before delivery. Replace it with your "
        "supplier's price."))


def export_value(p: Project, reg) -> float | None:
    """Gulf export value of a 50/50 propane-butane mix (Aramco contract price), OMR/t."""
    c3, c4 = reg.get("lpg_cp_propane"), reg.get("lpg_cp_butane")
    fx = p.fx_rates.get("USD") or (reg.get("fx_usd_omr") or {}).get("value")
    if not (c3 and c4 and fx) or c3["value"] is None or c4["value"] is None:
        return None
    return round((PROPANE_SHARE * c3["value"] + (1 - PROPANE_SHARE) * c4["value"]) * fx, 2)


def tariff(fuel: str, reg, p: Project | None = None) -> dict:
    """The calculated starting price of one fuel, ignoring any price the user entered:
    {pid, unit, value, basis}. LPG in OMR/t, natural gas in USD/MMBtu."""
    from ..defaults import new_project
    from .estimates import gas_estimate
    pid, unit = FUEL_PRICES[fuel]
    if fuel == "LPG":
        q = (p or new_project("")).copy()
        q.user_values.pop(pid, None)
        r = price(q, reg)
        return dict(pid=pid, unit=unit, value=r["value"], basis=r["note"])
    db = (reg.get(pid) or {})
    if db.get("value") is not None:
        return dict(pid=pid, unit=unit, value=float(db["value"]), basis=f"Oman database: {db['source_org']}")
    g = gas_estimate()
    return dict(pid=pid, unit=unit, value=g["value"], basis=g["basis"])


# --------------------------------------------------------------------------------------- fuel switching
def is_feedstock(m: MaterialLine) -> bool:
    """Gas or LPG that is (partly) a chemical raw material of the process, not only a fuel."""
    return "feed" in m.name.lower()


def fuel_lines(p: Project) -> list[int]:
    return [i for i, m in enumerate(p.opex.materials) if m.category in ("Natural gas", "LPG")]


def uses(p: Project, category: str) -> bool:
    return any(m.category == category for m in p.opex.materials)


def switch_fuel(project: Project, to: str) -> tuple[Project, list[str]]:
    """Copy of the project with its fuel lines changed to ``to`` ('LPG' or 'Natural gas') at equal energy
    (net calorific value). Returns (project, notes). Prices are left empty for ``apply_location`` to fill."""
    from .apply import unit_factor
    if to not in ("LPG", "Natural gas"):
        raise ValueError("fuel must be 'LPG' or 'Natural gas'")
    p, notes = project.copy(), []
    frm = "Natural gas" if to == "LPG" else "LPG"
    changed, saved = 0, dict((project.fuel or {}).get("typed_prices", {}))
    for i, m in enumerate(p.opex.materials):
        if m.category != frm:
            continue
        if to == "LPG" and is_feedstock(m) and FEED_NOTE not in notes:
            notes.append(FEED_NOTE)
        f = unit_factor(frm, m.unit)
        if not f:
            notes.append(f"'{m.name}' was kept: its unit '{m.unit}' cannot be converted to energy.")
            continue
        k = f / MMBTU_PER_T if to == "LPG" else f * MMBTU_PER_T
        old = m.name
        m.name = old.replace("Natural gas", "LPG") if to == "LPG" else old.replace("LPG", "Natural gas")
        m.specific_consumption *= k
        m.fixed_annual_consumption *= k
        path = f"opex.materials[{i}].price"
        tag = p.provenance.pop(path, "")
        if m.price is not None and (tag == "user_supplied" or tag.startswith("document:")):
            saved[f"{frm}|{old}"] = [m.price * (1 / f), tag]      # a typed price is kept for switching back
        m.category, m.unit, m.price = to, ("t" if to == "LPG" else "MMBtu"), None
        if f"{to}|{m.name}" in saved:
            m.price, p.provenance[path] = saved[f"{to}|{m.name}"]
        for fd in (p.process or {}).get("feeds", []) or []:
            if fd.get("name") == old:
                fd["name"] = m.name
        changed += 1
    if changed:
        _set_route(p, to)
    if to == "Natural gas" and changed:
        remove_storage(p)
    p.fuel = dict(p.fuel or {}, choice=to if changed else (p.fuel or {}).get("choice"), typed_prices=saved)
    if not changed and not notes:
        notes.append(f"The project has no {frm} line to change.")
    return p, notes


def _set_route(p: Project, to: str) -> None:
    """Process texts (technology, reaction, steps) that name the raw material follow it, unless the user changed them."""
    from ..knowledge.processes import LPG_ROUTES, TEMPLATES
    tid = (p.process or {}).get("template")
    if tid not in LPG_ROUTES:
        return
    new, old = (LPG_ROUTES[tid], TEMPLATES[tid]) if to == "LPG" else (TEMPLATES[tid], LPG_ROUTES[tid])
    if p.meta.technology == old["technology"]:
        p.meta.technology = new["technology"]
    for k in ("product", "reaction", "steps"):
        if p.process.get(k) == old[k]:
            p.process[k] = new[k]


def gas_check(p: Project, reg) -> str | None:
    """A warning when the same plant would be more feasible on natural gas than on LPG, otherwise None."""
    from ..engine import evaluate
    from ..models import InputError
    if not uses(p, "LPG"):
        return None
    try:
        g = to_gas(p, reg)[0]
        a, b = evaluate(p), evaluate(g)
    except InputError:
        return None
    msp, msp_gas = a.value("msp"), b.value("msp")
    if msp is None or msp_gas is None or msp - msp_gas <= 0.001 * abs(msp):
        return None
    text = (f"**Natural gas would be more feasible than LPG for this plant.** The minimum selling price would be about "
            f"{msp_gas:,.2f} instead of {msp:,.2f} OMR/{a.base_unit} ({1 - msp_gas / msp:.1%} lower)")
    if a.value("npv") is not None and b.value("npv") is not None:
        text += f", and the NPV {(b.value('npv') - a.value('npv')) / 1e6:,.2f} million OMR higher"
    own = p.user_values.get("natural_gas_industrial")
    gas = own if own is not None else tariff("Natural gas", reg)["value"]
    return (text + f". This assumes gas at {gas:g} USD/MMBtu{'' if own is not None else ' (estimate)'} and a gas allocation "
            "for your site. You can still continue with LPG.")


def annual_lpg_t(p: Project, utilization: float | None = None) -> float:
    from ..units import OperatingSchedule, rate_to_annual
    from .apply import unit_factor
    s = p.spec
    try:
        annual, _ = rate_to_annual(s.capacity_value or 0, s.capacity_unit, OperatingSchedule(s.hours_per_day, s.days_per_year))
    except Exception:  # noqa: BLE001 - estimate only
        return 0.0
    out = annual * (s.utilization if utilization is None else utilization)
    return sum((m.specific_consumption * out + m.fixed_annual_consumption) * (unit_factor("LPG", m.unit) or 0.0)
               for m in p.opex.materials if m.category == "LPG")


def storage_design(p: Project, days: float = STORAGE_DAYS) -> dict | None:
    """Horizontal storage vessels and a vaporiser for ``days`` of use at full capacity, sized for screening."""
    t_day = annual_lpg_t(p, 1.0) / max(p.spec.days_per_year, 1)
    if t_day <= 0:
        return None
    vol = t_day * days / 0.51 / 0.85                 # 0.51 t/m³ liquid, vessels filled to 85 %
    # one small tank, road-delivered vessels, or large ones built on site
    D, L_max = (1.8, 10.0) if vol <= 25 else (3.0, 14.0) if vol <= 1000 else (5.0, 40.0)
    one = math.pi / 4 * D ** 2 * L_max
    n = max(1, math.ceil(vol / one))
    L = max(vol / n / (math.pi / 4 * D ** 2), 3.0)
    kw = t_day * 1000 / 86400 * 450                  # about 450 kJ/kg to vaporise and warm the gas
    area = max(kw / (0.5 * 40), 14.0)                # U = 0.5 kW/m²K, ΔT = 40 K; 14 m² = correlation minimum
    basis = "AI draft – unverified size"
    return dict(t_per_day=t_day, days=days, volume_m3=vol, n=n, items=[
        dict(name=STORAGE_NAME, kind="bullet", correlation="vessel_horizontal", quantity=n, step=0,
             params=dict(diameter=D, length=round(L, 1), pressure=17.0), size_basis=basis, include=True,
             quote_usd=None, note="Add fire protection and safety distances in detailed design",
             size_rule=f"{days:g} days × {t_day:,.1f} t/day ÷ 0.51 t/m³ ÷ 85 % fill = {vol:,.0f} m³ in {n} vessel(s)"),
        dict(name=VAPORISER_NAME, kind="heat_exchanger", correlation="hx_kettle", quantity=1, step=-1,
             params=dict(area=round(area, 1)), size_basis=basis, include=True, quote_usd=None, note="",
             size_rule=f"{kw:,.0f} kW at U = 0.5 kW/m²K and 40 K (at least 14 m²)")])


def remove_storage(p: Project) -> None:
    names = {STORAGE_NAME, VAPORISER_NAME}
    keep = [i for i, e in enumerate(p.capex.equipment) if e.name not in names]
    if len(keep) != len(p.capex.equipment):
        for store in (p.provenance, p.notes):
            old = {k: v for k, v in store.items() if k.startswith("capex.equipment[")}
            for k in old:
                del store[k]
            for k, v in old.items():
                i = int(k.split("[")[1].split("]")[0])
                if i in keep:
                    store[k.replace(f"[{i}]", f"[{keep.index(i)}]", 1)] = v
        p.capex.equipment = [p.capex.equipment[i] for i in keep]
    if (p.equipment_design or {}).get("items"):
        p.equipment_design["items"] = [x for x in p.equipment_design["items"] if x["name"] not in names]


def add_storage(p: Project, days: float = STORAGE_DAYS) -> dict | None:
    """Put the LPG storage and vaporiser (published cost correlations) into the project's equipment, in place."""
    from ..costing.cepci import DEFAULT_TARGET
    from ..costing.equipment_list import cost_items
    remove_storage(p)
    d = storage_design(p, days)
    if d is None or p.capex.fci_lump_sum is not None or "USD" not in p.fx_rates:
        return None
    for it, r in zip(d["items"], cost_items(d["items"], DEFAULT_TARGET)):
        i = len(p.capex.equipment)
        p.capex.equipment.append(EquipmentItem(r["name"], round(r["delivered_usd"] / r["quantity"]), "USD",
                                               quantity=r["quantity"], imported=True))
        p.provenance[f"capex.equipment[{i}].cost"] = f"correlation:{r['correlation']}"
        p.notes[f"capex.equipment[{i}].cost"] = f"{r['formula']}. {r['source']}. Size: {it['size_basis']} ({it['size_rule']})."
        if (p.equipment_design or {}).get("items"):
            p.equipment_design["items"].append(dict(it, complete=True))
    d["cost_usd"] = sum(e.cost * e.quantity for e in p.capex.equipment if e.name in (STORAGE_NAME, VAPORISER_NAME))
    p.fuel = dict(p.fuel or {}, storage_days=days)
    return d


def to_lpg(project: Project, reg, days: float = STORAGE_DAYS) -> tuple[Project, list[str], dict | None]:
    """Switch to LPG, price it and add storage. Returns (project, notes, storage design)."""
    from .apply import apply_location
    p, notes = switch_fuel(project, "LPG")
    fx = (reg.get("fx_usd_omr") or {}).get("value")
    if fx is not None:
        p.fx_rates.setdefault("USD", fx)         # a new project has no exchange rate until its location is applied
    st = add_storage(p, days) if days and uses(p, "LPG") else None
    p, _ = apply_location(p, reg, p.spec.location_id)
    return p, notes, st


def to_gas(project: Project, reg) -> tuple[Project, list[str]]:
    from .apply import apply_location
    p, notes = switch_fuel(project, "Natural gas")
    return apply_location(p, reg, p.spec.location_id)[0], notes


def fuel_summary(p: Project, result) -> pd.DataFrame | None:
    """What the project's own fuel costs: price in use, yearly use and yearly cost, one row per fuel line."""
    from ..environment.assessment import actual_output
    from .apply import unit_factor
    out, rows = actual_output(p)[0], []
    for i in fuel_lines(p):
        m = p.opex.materials[i]
        f = unit_factor(m.category, m.unit)
        if m.price is None or not f:
            continue
        use = m.specific_consumption * out + m.fixed_annual_consumption
        per = m.price / f                                  # OMR per t of LPG or per MMBtu of gas
        rows.append({"Fuel": m.name, "Price": per, "Price unit": "OMR/t" if m.category == "LPG" else "OMR/MMBtu",
                     "Price (OMR/MMBtu)": per / MMBTU_PER_T if m.category == "LPG" else per,
                     "Use per year": use * f, "Use unit": "t" if m.category == "LPG" else "MMBtu",
                     "Cost (OMR/yr)": use * m.price,
                     "Share of operating cost": use * m.price / result.value("opex_total")})
    return pd.DataFrame(rows) if rows else None


def price_basis(p: Project, reg) -> list[str]:
    """One line per fuel on where its price comes from."""
    out = []
    for i in fuel_lines(p):
        m, tag = p.opex.materials[i], p.provenance.get(f"opex.materials[{i}].price", "")
        text = (f"{m.category} price: " + (tariff(m.category, reg, p)["basis"] if tag.startswith("estimate:") else
                "entered by the user." if tag.startswith(("user", "document:")) else "see the assumptions register."))
        if text not in out:
            out.append(text)
    return out


def relevant_parameters(p: Project, reg) -> list[dict]:
    """The Oman database without the prices of a fuel this project does not burn (for the report appendices)."""
    return [x for x in reg.parameters() if x["category"] not in FUEL_PRICES or uses(p, x["category"])]
