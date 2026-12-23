"""LPG (liquefied petroleum gas) as an alternative fuel to natural gas: prices, energy equivalence, storage.

What is published and used here (retrieved 23 Dec 2026):
* Saudi Aramco contract price (CP) for December 2026: propane 730 USD/t, butane 790 USD/t. The CP is the
  reference price for LPG exported from the Gulf (f.o.b.).
* 61 OMR/t: price from the Omani production source to cylinder-filling companies from 1 May 2017 (Ministry of Oil
  and Gas statement, Al Watan, 2 May 2017). It is dated and applied to filling companies, not to factories.
* IPCC 2006 defaults for LPG: 47.3 GJ/t net calorific value, 63.1 kg CO₂/GJ.

What is NOT published: an LPG tariff for industrial users in Oman. The tool says so, starts from the CP (what the
gas would cost on the export market) as a labelled estimate, and lets the user enter a supplier's quotation.
"""
from __future__ import annotations

import math

import pandas as pd

from ..models import EquipmentItem, MaterialLine, Project

RETRIEVED = "2026-12-23"
CP_URL = "https://gazewire.com/energy-climate/oil-gas-petrochemicals/aramco-lifts-december-lpg-prices-as-sonatrach-slashes-rates"
CP_URL_2 = "https://www.argaam.com/en/reports/propane-butane-prices/63647?preview=true"
CP_HISTORY_URL = "https://sgltrading.com/market/"
FILLER_URL = "https://alwatan.om/details/190851"
IPCC_URL = "https://www.ipcc-nggip.iges.or.jp/public/2006gl/pdf/2_Volume2/V2_2_Ch2_Stationary_Combustion.pdf"

GJ_PER_MMBTU = 1.055056
LPG_NCV_GJ_T = 47.3                                  # IPCC 2006, Vol. 2, Table 1.2
MMBTU_PER_T = LPG_NCV_GJ_T / GJ_PER_MMBTU            # 44.83 MMBtu (net) per tonne
LPG_TCO2_PER_T = LPG_NCV_GJ_T * 63.1 / 1000          # 2.985 t CO₂ per tonne burnt
PROPANE_SHARE = 0.5                                  # commercial propane-butane mix, screening assumption

# Monthly Aramco CP, USD/t (propane, butane); trading-company table at CP_HISTORY_URL. July 2026 is left out:
# the page's own propane, butane and average figures for that month contradict each other.
CP_HISTORY = [
    ("2025-01", 625, 615), ("2025-02", 635, 625), ("2025-03", 615, 605), ("2025-04", 615, 605),
    ("2025-05", 610, 590), ("2025-06", 600, 570), ("2025-07", 575, 545), ("2025-08", 520, 490),
    ("2025-09", 520, 490), ("2025-10", 495, 475), ("2025-11", 475, 460), ("2025-12", 495, 485),
    ("2026-01", 525, 520), ("2026-02", 545, 540), ("2026-03", 545, 540), ("2026-04", 750, 800),
    ("2026-05", 750, 800), ("2026-06", 760, 820), ("2026-08", 620, 640), ("2026-09", 625, 660),
    ("2026-10", 680, 730), ("2026-11", 720, 780), ("2026-12", 730, 790)]

BASES = {
    "aramco_cp": "Export-market reference: Saudi Aramco contract price, December 2026",
    "filler_2017": "Domestic price to cylinder fillers, 2017 (61 OMR/t): dated, not an industrial tariff",
}
PRICE_PARAMS = ("lpg_industrial", "lpg_delivery", "lpg_cp_propane", "lpg_cp_butane", "lpg_filler_2017")
STORAGE_NAME, VAPORISER_NAME = "LPG storage vessels", "LPG vaporiser"


def cp_history() -> pd.DataFrame:
    df = pd.DataFrame(CP_HISTORY, columns=["month", "propane", "butane"])
    df["mix"] = PROPANE_SHARE * df.propane + (1 - PROPANE_SHARE) * df.butane
    return df


def price(p: Project, reg) -> dict:
    """LPG price for the project: {value (OMR/t), tag, note, status, param}. Priority: the user's own quotation,
    then the basis chosen on the fuel page (default: Aramco CP + any delivery charge entered)."""
    quote = p.user_values.get("lpg_industrial")
    if quote is not None:
        return dict(value=float(quote), tag="user_value:lpg_industrial", param=reg.get("lpg_industrial"),
                    note="Your supplier's price, used as entered (delivered)")
    extra = float(p.user_values.get("lpg_delivery") or 0.0)
    add = f" + {extra:,.1f} OMR/t delivery (yours)" if extra else ""
    basis = (p.fuel or {}).get("lpg_basis", "aramco_cp")
    if basis == "filler_2017":
        prm = reg.get("lpg_filler_2017")
        if prm and prm["value"] is not None:
            return dict(value=prm["value"] + extra, tag="estimate:lpg_filler_2017", param=prm,
                        note=f"{prm['value']:g} OMR/t (2017 price to cylinder-filling companies){add}. Dated, and "
                             "not an industrial tariff: use it only as a low case")
    c3, c4, fx = reg.get("lpg_cp_propane"), reg.get("lpg_cp_butane"), p.fx_rates.get("USD")
    if not (c3 and c4 and fx) or c3["value"] is None or c4["value"] is None:
        return dict(value=None, tag="unavailable", param=reg.get("lpg_industrial"), note="Enter a supplier's price")
    usd = PROPANE_SHARE * c3["value"] + (1 - PROPANE_SHARE) * c4["value"]
    note = (f"Estimate: mean of propane {c3['value']:g} and butane {c4['value']:g} USD/t ({c3['effective']}) = "
            f"{usd:g} USD/t × {fx:g} OMR/USD = {usd * fx:,.1f} OMR/t{add}. ")
    note += ("" if extra else "Export price at the loading port: delivery to your site is not included. ")
    note += "Oman publishes no LPG tariff for factories: replace it with a supplier's quotation"
    return dict(value=usd * fx + extra, tag="estimate:lpg_aramco_cp", param=c3, note=note)


# --------------------------------------------------------------------------------------- fuel switching
def is_feedstock(m: MaterialLine) -> bool:
    """Gas that is (partly) a chemical raw material cannot be swapped for LPG on energy content alone."""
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
        if to == "LPG" and is_feedstock(m):
            notes.append(f"'{m.name}' was kept: part of this gas is a raw material of the process, so LPG cannot "
                         "replace it without a different process design.")
            continue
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
    if to == "Natural gas" and changed:
        remove_storage(p)
    p.fuel = dict(p.fuel or {}, choice=to if changed else (p.fuel or {}).get("choice"), typed_prices=saved)
    if not changed and not notes:
        notes.append(f"The project has no {frm} line to change.")
    return p, notes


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


def storage_design(p: Project, days: float = 7.0) -> dict | None:
    """Horizontal storage vessels and a vaporiser for ``days`` of use at full capacity, sized for screening."""
    t_day = annual_lpg_t(p, 1.0) / max(p.spec.days_per_year, 1)
    if t_day <= 0:
        return None
    vol = t_day * days / 0.51 / 0.85                 # 0.51 t/m³ liquid, vessels filled to 85 %
    D, L_max = 3.0, 14.0
    one = math.pi / 4 * D ** 2 * L_max
    n = max(1, math.ceil(vol / one))
    L = max(vol / n / (math.pi / 4 * D ** 2), 3.0)
    kw = t_day * 1000 / 86400 * 450                  # about 450 kJ/kg to vaporise and warm the gas
    area = max(kw / (0.5 * 40), 14.0)                # U = 0.5 kW/m²K, ΔT = 40 K; 14 m² = correlation minimum
    basis = "AI draft – unverified size"
    return dict(t_per_day=t_day, days=days, volume_m3=vol, n=n, items=[
        dict(name=STORAGE_NAME, kind="vessel_horizontal", correlation="vessel_horizontal", quantity=n, step=0,
             params=dict(diameter=D, length=round(L, 1), pressure=17.0), size_basis=basis, include=True,
             quote_usd=None, note="Add fire protection and safety distances in detailed design",
             size_rule=f"{days:g} days × {t_day:,.1f} t/day ÷ 0.51 t/m³ ÷ 85 % fill = {vol:,.0f} m³ in {n} vessel(s)"),
        dict(name=VAPORISER_NAME, kind="heat_exchanger", correlation="hx_kettle", quantity=1, step=0,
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


def add_storage(p: Project, days: float = 7.0) -> dict | None:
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
            p.equipment_design["items"].append(dict(it))
    d["cost_usd"] = sum(e.cost * e.quantity for e in p.capex.equipment if e.name in (STORAGE_NAME, VAPORISER_NAME))
    p.fuel = dict(p.fuel or {}, storage_days=days)
    return d


def to_lpg(project: Project, reg, days: float = 7.0) -> tuple[Project, list[str], dict | None]:
    """Switch to LPG, price it and add storage. Returns (project, notes, storage design)."""
    from .apply import apply_location
    p, notes = switch_fuel(project, "LPG")
    st = add_storage(p, days) if days and uses(p, "LPG") else None
    p, _ = apply_location(p, reg, p.spec.location_id)
    return p, notes, st


def to_gas(project: Project, reg) -> tuple[Project, list[str]]:
    from .apply import apply_location
    p, notes = switch_fuel(project, "Natural gas")
    return apply_location(p, reg, p.spec.location_id)[0], notes


def compare(project: Project, reg, days: float = 7.0) -> pd.DataFrame:
    """The same plant on natural gas and on LPG, evaluated by the engine (storage included for LPG)."""
    from ..engine import evaluate
    from ..environment.assessment import fuel_co2
    from ..models import InputError
    from .apply import apply_location, unit_factor
    if uses(project, "LPG"):
        lpg = project.copy()
        if days:
            add_storage(lpg, days)
        lpg = apply_location(lpg, reg, lpg.spec.location_id)[0]
        gas = to_gas(project, reg)[0]
    else:
        gas = project.copy()
        lpg = to_lpg(project, reg, days)[0]
    rows = []
    for name, q in (("Natural gas", gas), ("LPG", lpg)):
        fuel = [m for m in q.opex.materials if m.category == name]
        pr = next((m.price / unit_factor(name, m.unit) for m in fuel if m.price is not None and unit_factor(name, m.unit)), None)
        row = {"Fuel": name, "Price (OMR/MMBtu)": None if pr is None else (pr / MMBTU_PER_T if name == "LPG" else pr)}
        try:
            r = evaluate(q)
            row.update({"Fuel cost (OMR/yr)": r.opex_breakdown.get(name, 0.0), "TCI (OMR)": r.value("tci"),
                        "Annual OPEX (OMR/yr)": r.value("opex_total"), "MSP (OMR/unit)": r.value("msp"),
                        "NPV (OMR)": r.value("npv"), "IRR": r.value("irr")})
        except InputError as exc:
            row["error"] = str(exc)
        row["Fuel CO₂ (t/yr)"] = sum(x["amount"] for x in fuel_co2(q))
        rows.append(row)
    return pd.DataFrame(rows)
