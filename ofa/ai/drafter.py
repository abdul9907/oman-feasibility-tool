"""AI-assisted input drafting: from industry, product, capacity and location to a complete draft.

Works offline from the hand-written templates (``ofa.knowledge.processes``) and the process catalogue
(``ofa.knowledge.catalog``), whose machines are sized and costed from their plant route. A product in neither is drafted
from the closest library process, with its raw materials marked as placeholders. When an API key is configured, Claude can draft a template for a product the knowledge base does not cover; its output
is validated and labelled as an unverified AI draft. Nothing enters the assessment until the user
approves the proposal table (see ``apply_review``).
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Optional

from ..data import lpg
from ..data.apply import CRT_THRESHOLD_KWH, annual_electricity_kwh, apply_location, unit_factor
from ..data.registry import Registry
from ..defaults import new_project
from ..knowledge import plant
from ..knowledge.processes import DRAFT, LPG_ROUTES, PLACEHOLDER, STOICH, TEMPLATES, find_template
from ..knowledge.routes import routes
from ..models import CAPEX_FACTOR_PRESETS, ByProduct, EquipmentItem, MaterialLine, Project, StaffLine, set_path
from ..units import OperatingSchedule, rate_to_annual

CLAUDE_DRAFT = "AI (Claude) draft – unverified"
WEB_DRAFT = "AI draft with a web source"      # the link was returned by the search tool; the figure is still to confirm
USER_RECIPE = "Your recipe"
ANALOG = "Placeholder – from the closest library process"
SCREEN_COST = "Screening cost:"              # + equipment type: no open published equation, engineering estimate of this tool
SOURCED = "Oman database (sourced)"
FUEL_PRICE = "Fuel price"
UTILITY_UNITS = {"Electricity": "kWh", "Natural gas": "MMBtu", "LPG": "t", "Water": "m3"}
CONSTRUCTION_PROFILES = {1: [1.0], 2: [0.4, 0.6], 3: [0.2, 0.4, 0.4], 4: [0.1, 0.3, 0.4, 0.2]}


@dataclass
class Draft:
    project: Project
    proposals: list[dict]
    template_id: str
    template_label: str
    missing: list[dict] = field(default_factory=list)   # Oman values the user must still supply
    warnings: list[str] = field(default_factory=list)
    price_ref: Optional[dict] = None                    # reference selling price {omr, status, basis}, or None


def _row(group, item, path, value, unit, status, basis, list_key=None, editable=True):
    return dict(group=group, item=item, path=path, value=value, unit=unit, status=status, basis=basis,
                list_key=list_key, editable=editable)


def draft_project(industry: str, product: str, capacity_value: float, capacity_unit: str,
                  location_id: Optional[str], reg: Registry, name: Optional[str] = None,
                  template: Optional[dict] = None, family: Optional[str] = None, recipe: str = "",
                  fuel: str = "Natural gas", process: Optional[str] = None) -> Draft:
    """Draft a full project. For a product that is not in the library, ``process`` (a catalogue id, the "closest
    process" picker on Quick Start) or ``family`` (a plant route or an equipment group) overrides the recognised
    process. ``recipe`` ("sulfur 80 %, kaolin 10 % @ 40") replaces the drafted raw materials with the user's own, per
    tonne of product. ``fuel`` "LPG" drafts the heat demand as LPG at equal heat, with its storage, instead of natural
    gas."""
    if template is not None:
        tid, T, label = "claude", template, CLAUDE_DRAFT
    else:
        tid, T = find_template(product, industry)
        from ..knowledge.equipment import route_of
        if family and tid != "generic" and process is None and route_of(family) != T.get("route"):
            tid = "generic"                              # the user wants another kind of plant than the library's
        label = ("built-in template" if tid in TEMPLATES and tid != "generic" else "library process" if tid != "generic" else
                 "generic template (product not in the knowledge base)")
    bas = (lambda b: b if template is None or b in (WEB_DRAFT, PLACEHOLDER) else CLAUDE_DRAFT)
    warnings = []
    rec = None
    if tid == "generic":
        rec, T = _closest(product, industry, family, process)
        what = ("raw materials come from your recipe" if recipe and recipe.strip() else
                "its raw materials are placeholders: type your own recipe or replace them with your process data")
        if T.get("process_id"):
            label = f"closest library process '{T['analog']}' (your product is not in the library)"
            warnings.append(f"'{product}' is not in the process library. The draft uses the machines, energy use and staffing of the "
                            f"closest library process, '{T['analog']}' ({rec['how']}); {what}.")
        else:
            warnings.append(f"'{product}' matches nothing in the process library. The draft uses a generic plant "
                            f"('{rec['name']}'); {what}.")
    if recipe and recipe.strip():
        from ..knowledge.forms import parse_recipe
        lines, notes = parse_recipe(recipe)
        warnings += notes
        if lines:
            utils = [m for m in T["materials"] if m["category"] in UTILITY_UNITS or m["category"] == "Packaging"]
            raw = [dict(name=r["name"], category="Raw materials", unit="t", sc=r["sc"], basis=USER_RECIPE,
                        note=r["basis"], price=r["price"] if r["price"] is not None else 100.0,
                        price_basis=USER_RECIPE if r["price"] is not None else PLACEHOLDER, imported=False, step=0)
                   for r in lines]
            T = dict(T, materials=raw + utils)
            warnings.append(f"Raw materials taken from your recipe ({len(raw)} lines, per {T['unit']} of product). "
                            "Prices you did not type are placeholders: replace them with quotations.")
    if fuel == "LPG":
        T, feed = _burn_lpg(T, tid)
        if feed:
            warnings.append(lpg.FEED_NOTE)
    p = new_project(name or f"{product} plant")
    p.fuel = dict(p.fuel or {}, choice=fuel)
    p.meta.industry, p.meta.product = industry, product
    p.meta.technology = T["technology"]
    p.meta.description = (f"Inputs drafted by the AI assistant from the {label} "
                          f"'{T['product']}' and approved by the user. Drafted values are unverified.")
    if T.get("sources") or T.get("not_found"):
        p.research = dict(p.research or {}, sources=T.get("sources", []), not_found=T.get("not_found", []))
    s = p.spec
    s.capacity_value, s.capacity_unit = float(capacity_value), capacity_unit
    s.hours_per_day, s.days_per_year = float(T["hours"]), float(T["days"])
    s.utilization, s.ramp_up = 0.85, [0.6, 0.8]
    s.lifetime_years, s.construction_years = int(T["lifetime"]), int(T["construction_years"])
    p.capex.construction_profile = CONSTRUCTION_PROFILES[s.construction_years]
    p.capex.factor_preset = T["preset"]
    p.provenance["capex.factor_preset"] = "ai_draft"
    annual, base = rate_to_annual(s.capacity_value, capacity_unit, OperatingSchedule(s.hours_per_day, s.days_per_year))
    if base == "m3" and T["unit"] == "t" and T.get("route") and "m3" not in (T.get("per_unit") or {}):
        # liquid capacity typed in m³: the library works per tonne
        rho = _density(T)
        s.capacity_value, s.capacity_unit = float(f"{annual * rho / s.days_per_year:.4g}"), "t/day"
        warnings.append(f"Your capacity of {capacity_value:,g} {capacity_unit} is {s.capacity_value:,g} t/day at a density of "
                        f"{rho:g} t/m³. Costs and prices are per tonne.")
        annual, base = rate_to_annual(s.capacity_value, s.capacity_unit, OperatingSchedule(s.hours_per_day, s.days_per_year))
    size = (T.get("per_unit") or {}).get(base)
    if base != T["unit"] and size:
        # a plant counted in pieces: turn the tonnes or m³ typed by the user into pieces per day
        s.capacity_value, s.capacity_unit = round(annual / size / s.days_per_year), "units/day"
        warnings.append(f"Your capacity of {capacity_value:,g} {capacity_unit} is {s.capacity_value:,.0f} pieces per day "
                        f"({T['product']}, {size * 1000:g} {'kg' if base == 't' else 'L'} each). Costs and prices are per piece.")
        annual, base = rate_to_annual(s.capacity_value, s.capacity_unit, OperatingSchedule(s.hours_per_day, s.days_per_year))
    if base != T["unit"]:
        warnings.append(f"The template is per {T['unit']} of product but your capacity is in {base}; "
                        "check every consumption figure.")
    for ref in T.get("references", []):
        warnings.append("Reference data for this process: " + ref)
    if T.get("references"):
        p.notes["process_references"] = "\n".join(T["references"])
    scale = annual / T["ref_capacity"]
    typical = T.get("typical_t") or T["ref_capacity"]
    if not 0.1 <= annual / typical <= 10:
        warnings.append(f"Your capacity is {annual / typical:.2g}× a typical plant for this product ({typical:,.0f} {T['unit']}/yr). "
                        "Equipment sizes, staff and costs are less reliable this far from the usual size.")
    if T.get("note"):
        warnings.append(f"Note on this process: {T['note']}.")
    rows = [
        _row("Schedule", "Operating hours per day", "spec.hours_per_day", s.hours_per_day, "h/day", bas(DRAFT),
             "Typical for this kind of plant"),
        _row("Schedule", "Operating days per year", "spec.days_per_year", s.days_per_year, "days/yr", bas(DRAFT),
             "Typical for this kind of plant"),
        _row("Schedule", "Steady-state capacity utilization", "spec.utilization", s.utilization, "fraction",
             DRAFT, "Screening assumption; ramp-up 60 % then 80 % in the first two years"),
        _row("Schedule", "Project lifetime", "spec.lifetime_years", s.lifetime_years, "years", bas(DRAFT),
             "Typical economic life"),
        _row("Schedule", "Construction period", "spec.construction_years", s.construction_years, "years",
             bas(DRAFT), "Typical for the plant size"),
    ]
    # materials and utilities (before the equipment, whose sizes follow them)
    material_rows = []
    for i, m in enumerate(T["materials"]):
        util = m["category"] in UTILITY_UNITS
        p.opex.materials.append(MaterialLine(m["name"], float(m["sc"]), m["unit"], 0.0 if util else float(m["price"]),
                                             imported=bool(m.get("imported")), category=m["category"]))
        material_rows.append(_row("Raw materials & utilities", f"{m['name']}: consumption",
                         f"opex.materials[{i}].specific_consumption", m["sc"], f"{m['unit']}/{T['unit']}",
                         bas(m["basis"]), m["note"], list_key=f"opex.materials[{i}]"))
        if m["category"] in lpg.FUEL_PRICES:
            material_rows.append(_row("Raw materials & utilities", f"{m['name']}: price", None, None, "", FUEL_PRICE,
                             "The calculated, editable price in question 5" if m["category"] == fuel else
                             "Shown below this table", list_key=f"opex.materials[{i}]", editable=False))
        elif util:
            material_rows.append(_row("Raw materials & utilities", f"{m['name']}: price", None, None, "", SOURCED,
                             "Tariff for the chosen location from the Oman database", list_key=f"opex.materials[{i}]",
                             editable=False))
        else:
            material_rows.append(_row("Raw materials & utilities", f"{m['name']}: price", f"opex.materials[{i}].price",
                             m["price"], f"OMR/{m['unit']}", bas(m.get("price_basis") or PLACEHOLDER),
                             m.get("price_note") or "Market price: replace with a supplier quotation", list_key=f"opex.materials[{i}]"))
    if T.get("route") and not T.get("keep_costs"):
        p.meta.technology = T["technology"]
        p.capex.factor_preset = plant.factor_preset(routes()[T["route"]])
        p.capex.wc_method, p.capex.wc_value = "months_cash_opex", WC_MONTHS
        rows.append(_row("Schedule", "Working capital, months of cash operating cost", "capex.wc_value", WC_MONTHS, "months", DRAFT,
                         "Stocks, receivables and cash less payables; screening assumption"))
        rows += _route_equipment(p, T, rec, annual)
    else:
        for i, (nm, cost) in enumerate(T["equipment"]):
            # six-tenths rule from the template's reference size
            c = round(cost * scale ** 0.6, -3)
            # keep the scaling basis: if the capacity is changed later, the engine rescales this item
            # from the drafted size with the same exponent instead of leaving a stale cost
            p.capex.equipment.append(EquipmentItem(nm, c, "USD", imported=True, ref_capacity=annual,
                                                   scaling_exponent=0.6))
            url = (T.get("equipment_sources") or [""] * (i + 1))[i]
            rows.append(_row("Equipment (delivered cost)", nm, f"capex.equipment[{i}].cost", c, "USD",
                             WEB_DRAFT if url else bas(DRAFT), (f"{url} · " if url else "") + f"{cost:,.0f} USD at {T['ref_capacity']:,.0f} {T['unit']}/yr, scaled by "
                             f"(capacity ratio {scale:.2f})^0.6", list_key=f"capex.equipment[{i}]"))
    rows += material_rows
    # by-products
    for i, b in enumerate(T.get("byproducts", [])):
        p.revenue.byproducts.append(ByProduct(b["name"], float(b["yield_per_unit"]), b["unit"], float(b["price"])))
        rows.append(_row("By-products", f"{b['name']}: yield", f"revenue.byproducts[{i}].yield_per_unit",
                         b["yield_per_unit"], f"{b['unit']}/{T['unit']}", bas(DRAFT), "Per unit of production",
                         list_key=f"revenue.byproducts[{i}]"))
        rows.append(_row("By-products", f"{b['name']}: price", f"revenue.byproducts[{i}].price", b["price"],
                         f"OMR/{b['unit']}", bas(PLACEHOLDER), "Replace with an offtake quotation",
                         list_key=f"revenue.byproducts[{i}]"))
    # manpower
    soc = reg.get("employer_social_insurance_omani")
    on_cost = (soc["value"] + 1.0) / 100 if soc and soc.get("value") is not None else 0.145
    exponent = T.get("staff_exponent", 0.25)
    for i, (role, n, sal) in enumerate(T["staff"]):
        hc = max(1, round(n * scale ** exponent))
        p.opex.staff.append(StaffLine(role, hc, float(sal), on_cost_pct=round(on_cost, 4)))
        rows.append(_row("Manpower", f"{role}: headcount", f"opex.staff[{i}].headcount", hc, "persons", bas(DRAFT),
                         f"{n} at {T['ref_capacity']:,.0f} {T['unit']}/yr, scaled by (capacity ratio)^{exponent:g}", list_key=f"opex.staff[{i}]"))
        rows.append(_row("Manpower", f"{role}: monthly salary", f"opex.staff[{i}].monthly_salary", float(sal),
                         "OMR/month", bas(PLACEHOLDER), "Replace with your salary scale; on-cost "
                         f"{on_cost:.1%} = employer social insurance (Oman database)", list_key=f"opex.staff[{i}]"))
    land_exp = T.get("land_exponent", 0.5)
    land = max(round(T["land_m2"] * scale ** land_exp, -2), 500.0)
    p.opex.land_area_m2 = land
    p.opex.logistics_per_unit = float(T["logistics"])
    p.opex.variable_pct_revenue = float(T.get("pct_revenue", 0.0))
    rows += [
        _row("Site & logistics", "Plot area", "opex.land_area_m2", land, "m²", bas(DRAFT),
             f"Scaled by (capacity ratio)^{land_exp:g}; land rent per m² comes from the Oman database"),
        _row("Site & logistics", "Delivery logistics", "opex.logistics_per_unit", float(T["logistics"]),
             f"OMR/{T['unit']}", bas(PLACEHOLDER), "Depends on customers and distance"),
        _row("Site & logistics", "Sales commissions / royalties", "opex.variable_pct_revenue",
             float(T.get("pct_revenue", 0.0)), "fraction of revenue", bas(DRAFT), ""),
    ]
    # financing: shown for confirmation, never silently assumed
    p.financing.discount_rate, p.financing.debt_share = 0.10, 0.0
    p.financing.cost_of_equity = 0.10
    rows += [
        _row("Financing", "Discount rate (your required return)", "financing.discount_rate", 0.10, "fraction",
             DRAFT, "Investor's own hurdle rate: confirm it. Not an Oman statistic"),
        _row("Financing", "Debt share of TCI", "financing.debt_share", 0.0, "fraction", DRAFT,
             "All-equity draft; add debt terms on Project Inputs"),
    ]
    p.revenue.price = None
    # process description for the block flow diagram
    p.process = process_from_template(T, tid, label)
    if tid == "generic":
        p.process["product"] = product
    # location
    if location_id:
        s.location_id = location_id
        s.compare_locations = [x for x in ["sohar_ic", "rusayl_ic", "sezad_duqm", "raysut_ic"] if x != location_id][:2]
    if fuel == "LPG":
        rows += _lpg_storage(p, reg)
    missing = missing_location_values(p, reg)
    return Draft(p, rows, tid, label, missing, warnings, reference_price(T))


def _burn_lpg(T: dict, tid: str) -> tuple[dict, bool]:
    """The template with its natural-gas lines as LPG at equal energy, and whether that gas was also a raw material."""
    mats, feed = [], False
    for m in T["materials"]:
        if m["category"] == "Natural gas":
            is_feed = "feed" in m["name"].lower()
            feed = feed or is_feed
            t = float(m["sc"]) * (unit_factor("Natural gas", m["unit"]) or 1.0) / lpg.MMBTU_PER_T
            m = dict(m, name=m["name"].replace("Natural gas", "LPG"), category="LPG", unit="t", sc=float(f"{t:.4g}"),
                     note=(f"{m['sc']:g} {m['unit']} of {'feed and fuel' if is_feed else 'heat'} ÷ {lpg.MMBTU_PER_T:.1f} MMBtu per t "
                           f"of LPG. {'' if is_feed else m['note']}").strip())
        mats.append(m)
    return dict(T, materials=mats, **(LPG_ROUTES.get(tid, {}) if feed else {})), feed


def _lpg_storage(p: Project, reg: Registry) -> list[dict]:
    """Add LPG storage and a vaporiser to the draft; returns their review rows."""
    fx = reg.get("fx_usd_omr")
    if fx and fx.get("value") is not None:
        p.fx_rates.setdefault("USD", fx["value"])
    if not lpg.uses(p, "LPG") or lpg.add_storage(p) is None:
        return []
    rows = []
    for i, e in enumerate(p.capex.equipment):
        path = f"capex.equipment[{i}].cost"
        if e.name in (lpg.STORAGE_NAME, lpg.VAPORISER_NAME):
            rows.append(_row("Equipment (delivered cost)", e.name + (f" (× {e.quantity}, cost per unit)" if e.quantity > 1 else ""),
                             path, e.cost, "USD", "Correlation:" + p.provenance[path].split(":", 1)[1], p.notes[path],
                             list_key=f"capex.equipment[{i}]"))
    return rows


WC_MONTHS = 2.0
SIZE_NOTE = plant.SIZE_DRAFT


def _closest(product: str, industry: str, family: Optional[str], process: Optional[str]) -> tuple[dict, dict]:
    """(recognition, template) for a product that is not in the library: the closest library process with its raw materials
    marked as placeholders, or the generic template on a generic plant route."""
    from ..knowledge import catalog
    from ..knowledge import equipment as eq
    rec = eq.recognize(product, industry)
    pid = rec["process"]
    family = eq.GROUPS[family]["route"] if family in eq.GROUPS else family
    chosen = process if process in catalog.processes() else None
    if chosen is None and family in eq.FAMILIES and family != rec["family"]:
        rep = plant.representatives().get(family)
        chosen = rep.id if rep else None
        rec = dict(rec, family=family, name=eq.FAMILIES[family]["name"], how="chosen by the user", process=chosen)
        pid = chosen
    elif chosen and chosen != pid:
        fam = catalog.processes()[chosen].route
        rec = dict(rec, family=fam, name=eq.FAMILIES[fam]["name"], how="chosen by the user", process=chosen)
        pid = chosen
    if pid is None:
        r = routes()[rec["family"]]
        return rec, dict(TEMPLATES["generic"], route=r.id, technology=r.name, steps=list(r.steps))
    T = plant.template(pid)
    mats = [dict(m, basis=ANALOG, note=f"Used by the closest library process ({T['product']}), not by your product: replace it")
            if m["category"] == "Raw materials" else m for m in T["materials"]]
    return rec, dict(T, materials=mats, analog=T["product"], reaction="", byproducts=[], note="")


def _density(T: dict) -> float:
    from ..knowledge import catalog
    q = catalog.processes().get(T.get("process_id") or "")
    return (q.rho if q else 0) or routes()[T["route"]].rho or 1.0


def reference_price(T: dict) -> Optional[dict]:
    """Reference selling price of the drafted product in OMR per template unit, or None for a product drafted by analogy."""
    from ..knowledge import catalog
    q = catalog.processes().get(T.get("process_id") or "")
    if q is None or T.get("analog"):
        return None
    ref = plant.product_price(q)
    if T["unit"] == "unit":
        ref = dict(ref, omr=float(f"{ref['omr'] * (T.get('per_unit') or {}).get('t', 0.0005):.3g}"))
    return dict(ref, unit=T["unit"], tag="ai_draft_approved:" + ref["status"])


def _route_equipment(p: Project, T: dict, rec: Optional[dict], annual: float) -> list[dict]:
    """Sized and costed machines of the template's plant route; fills ``p.capex.equipment`` and ``p.equipment_design``."""
    from ..costing.cepci import DEFAULT_TARGET
    from ..costing.equipment_list import STATUS_ALLOWANCE, STATUS_FACTOR, STATUS_SCREEN, cost_items
    from ..knowledge import equipment as eq
    p.process = dict(family=T["route"], process_id=T.get("process_id"))      # read by new_design; completed later
    design = eq.new_design(p, T["route"], T.get("process_id"))
    rows, i = [], 0
    for r in cost_items(design["items"], DEFAULT_TARGET):
        if r["status"] == STATUS_FACTOR:
            continue
        q, path = r["quantity"], f"capex.equipment[{i}]"
        each = float(f"{r['delivered_usd'] / q:.3g}")
        status = (SCREEN_COST + "allowance" if r["status"] == STATUS_ALLOWANCE else SCREEN_COST + r["correlation"] if
                  r["status"] == STATUS_SCREEN else "Correlation:" + r["correlation"])
        p.capex.equipment.append(EquipmentItem(r["name"], each, "USD", quantity=q, imported=True, ref_capacity=annual,
                                               scaling_exponent=0.6))
        rows.append(_row("Equipment (delivered cost)", r["name"] + (f" (× {q}, cost per unit)" if q > 1 else ""), path + ".cost", each,
                         "USD", status, f"{r['formula']}; {r['source']}. Size ({SIZE_NOTE}): {r['size_rule']}", list_key=path))
        i += 1
    p.equipment_design = dict(design, recognition=rec or design["recognition"], target_ce=DEFAULT_TARGET, applied=True)
    return rows


def process_from_template(T: dict, tid: str, label: str = "built-in template") -> dict:
    return dict(template=tid, source=label, product=T["product"], reaction=T.get("reaction", ""),
                family=T.get("route"), process_id=T.get("process_id"),
                steps=list(T["steps"]),
                feeds=[dict(name=m["name"], step=int(m.get("step", 0)),
                            kind="utility" if m["category"] in UTILITY_UNITS else "raw")
                       for m in T["materials"]],
                byproducts=[b["name"] for b in T.get("byproducts", [])],
                emissions=[f"{e[0]} ({e[1]} {e[2]})" for e in T.get("emissions", [])])


def missing_location_values(p: Project, reg: Registry) -> list[dict]:
    """Oman values that are unavailable in the database and needed for this project."""
    out = []
    if p.spec.location_id is None:
        return out
    if any(m.category == "Electricity" for m in p.opex.materials) and \
            annual_electricity_kwh(p) > CRT_THRESHOLD_KWH:
        out.append("elec_cost_reflective")
    if any(m.category == "Natural gas" for m in p.opex.materials):
        out.append("natural_gas_industrial")
    if lpg.uses(p, "LPG"):
        out.append("lpg_industrial")
    _, report = apply_location(p, reg, p.spec.location_id)
    loc = reg.location(p.spec.location_id) or {}
    land_pid = loc.get("land_param") or {"sohar_fz": "land_sohar_fz", "salalah_fz": "land_salalah_fz",
                                         "mazunah_fz": "land_mazunah_fz"}.get(p.spec.location_id)
    if any(r["item"] == "Industrial land rental" and r["value"] is None for r in report) and land_pid:
        out.append(land_pid)
    res = []
    for pid in out:
        prm = reg.get(pid)
        if prm and prm["status"] in ("unavailable", "outdated") and pid not in p.user_values:
            if prm["status"] == "outdated" and prm.get("value") is not None:
                continue
            est = None
            if pid == "elec_cost_reflective":
                from ..data.estimates import crt_initial
                est = crt_initial(p.spec.location_id, p.spec.hours_per_day,
                                  (reg.get("elec_nonresidential_flat") or {}).get("value"))
            elif pid in ("natural_gas_industrial", "lpg_industrial"):
                t = lpg.tariff("LPG" if pid.startswith("lpg") else "Natural gas", reg)
                est = dict(value=t["value"], basis=t["basis"]) if t["value"] is not None else None
            res.append(dict(id=pid, name=prm["name"], unit=prm["unit"], url=prm.get("source_url") or "",
                            org=prm.get("source_org") or "", conditions=prm.get("conditions") or "",
                            estimate=est["value"] if est else None, estimate_basis=est["basis"] if est else ""))
    return res


def apply_review(d: Draft, edited: list[dict], user_values: dict[str, float]) -> Project:
    """Build the approved project from the reviewed proposal rows.

    ``edited`` holds the rows with possibly changed ``value`` and an ``include`` flag. Rows whose list item
    is excluded remove that item. Every approved value is tagged in the provenance register.
    """
    p = d.project.copy()
    excluded = {r["list_key"] for r in edited if r.get("list_key") and not r.get("include", True)}
    orig = {r["path"]: r["value"] for r in d.proposals if r["path"]}
    for r in edited:
        if not r["path"] or (r.get("list_key") in excluded):
            continue
        v = r["value"]
        if v is None or (isinstance(v, float) and math.isnan(v)):
            raise ValueError(f"'{r['item']}' needs a value (or untick it)")
        if isinstance(orig.get(r["path"]), int) and float(v).is_integer():
            v = int(v)
        set_path(p, r["path"], v)
        changed = orig.get(r["path"]) is not None and abs(float(v) - float(orig[r["path"]])) > 1e-12
        if changed:
            p.provenance[r["path"]] = "user_supplied"
        elif r["status"].startswith("Correlation:"):
            p.provenance[r["path"]] = "correlation:" + r["status"].split(":", 1)[1]
        elif r["status"].startswith(SCREEN_COST):
            p.provenance[r["path"]] = "screening:" + r["status"].split(":", 1)[1]
        else:
            p.provenance[r["path"]] = "ai_draft_approved:" + r["status"]
    # keep the equipment design in step with the reviewed equipment rows (utility and civil items have no row)
    from ..costing.equipment_list import has_cost
    items = [x for x in (p.equipment_design or {}).get("items") or [] if has_cost(x)]
    for r in edited:
        mm = re.match(r"capex\.equipment\[(\d+)\]\.cost$", r["path"] or "")
        if mm and int(mm.group(1)) < len(items):
            it = items[int(mm.group(1))]
            if r.get("list_key") in excluded:
                it["include"] = False
            elif p.provenance.get(r["path"]) == "user_supplied":
                it["quote_usd"] = float(r["value"])
    p.capex.construction_profile = CONSTRUCTION_PROFILES.get(p.spec.construction_years,
                                                             [1 / p.spec.construction_years] * p.spec.construction_years)
    # remove excluded list items and renumber their provenance tags
    by_list: dict[str, set[int]] = {}
    for key in excluded:
        lst, idx = key.split("[")
        by_list.setdefault(lst, set()).add(int(idx[:-1]))
    for lst, gone in by_list.items():
        obj, attr = lst.split(".")
        items = getattr(getattr(p, obj), attr)
        keep = [i for i in range(len(items)) if i not in gone]
        setattr(getattr(p, obj), attr, [items[i] for i in keep])
        for store in (p.provenance, p.notes):
            moved = {}
            for k, v in list(store.items()):
                mm = re.match(rf"{re.escape(lst)}\[(\d+)\](.*)", k)
                if mm:
                    del store[k]
                    old_i = int(mm.group(1))
                    if old_i in keep:
                        moved[f"{lst}[{keep.index(old_i)}]{mm.group(2)}"] = v
            store.update(moved)
        if attr == "materials" and p.process.get("feeds"):
            p.process["feeds"] = [p.process["feeds"][i] for i in keep if i < len(p.process["feeds"])]
        if attr == "byproducts" and p.process.get("byproducts"):
            p.process["byproducts"] = [p.process["byproducts"][i] for i in keep if i < len(p.process["byproducts"])]
    # LPG storage follows the reviewed fuel use, unless the user priced or removed it
    tags = [p.provenance.get(f"capex.equipment[{i}].cost", "") for i, e in enumerate(p.capex.equipment)
            if e.name in (lpg.STORAGE_NAME, lpg.VAPORISER_NAME)]
    if len(tags) == 2 and all(t.startswith("correlation:") for t in tags):
        lpg.add_storage(p)
    p.user_values.update({k: float(v) for k, v in user_values.items() if v is not None})
    p.notes["ai_draft"] = (f"Inputs drafted from the {d.template_label}; approved by the user. "
                           "Values tagged 'AI draft – unverified' or 'Placeholder' must be confirmed.")
    return p


# --------------------------------------------------------------------------- Claude enhancement
TEMPLATE_SCHEMA_HINT = """Return ONLY a JSON object with these keys:
"product" (string), "unit" ("t" or "unit"), "technology" (string), "preset" ("solid"|"solid_fluid"|"fluid"),
"hours" (number 1-24), "days" (number 200-365), "lifetime" (integer 5-40), "construction_years" (1-4),
"reaction" (string), "steps" (3-9 short unit-operation names in process order),
"materials": list of {"name","category" ("Raw materials"|"Electricity"|"Natural gas"|"Water"|"Packaging"),
  "unit" (kWh for Electricity, MMBtu for Natural gas, m3 for Water, otherwise t/kg/unit/m3),
  "sc" (consumption per product unit), "price" (OMR per unit; 0 for utilities), "step" (index into steps),
  "note" (how the figure was obtained)},
"byproducts": list of {"name","yield_per_unit","unit","price"} (may be empty),
"emissions": list of [name, amount, unit] (may be empty),
"ref_capacity" (annual production in product units at which equipment costs apply),
"equipment": list of [name, delivered cost in USD at ref_capacity] (2-6 items),
"staff": list of [role, headcount, monthly salary OMR] (2-5 items),
"land_m2", "logistics" (OMR per product unit), "pct_revenue" (fraction).
Give order-of-magnitude engineering estimates; do not invent Oman tariffs or taxes (the tool has them)."""


def _num(x, lo, hi):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and lo <= x <= hi


def validate_template(t: dict) -> dict:
    """Check a Claude-drafted template; raise ValueError on anything out of range."""
    req = ["product", "unit", "technology", "preset", "hours", "days", "lifetime", "construction_years",
           "steps", "materials", "ref_capacity", "equipment", "staff", "land_m2", "logistics"]
    miss = [k for k in req if k not in t]
    if miss:
        raise ValueError(f"missing keys {miss}")
    if t["preset"] not in CAPEX_FACTOR_PRESETS or t["unit"] not in ("t", "unit"):
        raise ValueError("bad preset or unit")
    if not (_num(t["hours"], 1, 24) and _num(t["days"], 200, 365) and _num(t["lifetime"], 5, 40)
            and _num(t["construction_years"], 1, 4) and _num(t["ref_capacity"], 1, 1e10)
            and _num(t["land_m2"], 100, 1e7) and _num(t["logistics"], 0, 1e4)):
        raise ValueError("number out of range")
    t["lifetime"], t["construction_years"] = int(t["lifetime"]), int(t["construction_years"])
    steps = t["steps"]
    if not (isinstance(steps, list) and 3 <= len(steps) <= 9 and all(isinstance(x, str) for x in steps)):
        raise ValueError("steps must be 3-9 strings")
    for m in t["materials"]:
        cat = m.get("category")
        if cat not in ("Raw materials", "Electricity", "Natural gas", "Water", "Packaging"):
            raise ValueError(f"bad category {cat}")
        if cat in UTILITY_UNITS and m.get("unit") != UTILITY_UNITS[cat]:
            raise ValueError(f"{cat} must use {UTILITY_UNITS[cat]}")
        if not (_num(m.get("sc"), 1e-9, 1e5) and _num(m.get("price", 0), 0, 1e6)):
            raise ValueError(f"bad numbers for {m.get('name')}")
        m["step"] = int(m.get("step", 0)) if _num(m.get("step", 0), 0, len(steps) - 1) else 0
        m.setdefault("note", "Claude estimate")
    for e in t["equipment"]:
        if not (len(e) == 2 and isinstance(e[0], str) and _num(e[1], 1e3, 1e10)):
            raise ValueError("bad equipment item")
    for s_ in t["staff"]:
        if not (len(s_) == 3 and _num(s_[1], 1, 2000) and _num(s_[2], 100, 20000)):
            raise ValueError("bad staff item")
    for b in t.get("byproducts", []):
        if not (_num(b.get("yield_per_unit"), 0, 1e3) and _num(b.get("price"), 0, 1e6)):
            raise ValueError("bad by-product")
    t.setdefault("byproducts", [])
    t.setdefault("emissions", [])
    t.setdefault("pct_revenue", 0.0)
    t.setdefault("reaction", "")
    return t


def claude_template(industry: str, product: str, api_key: Optional[str] = None, model: Optional[str] = None,
                    client=None) -> dict:
    """Ask Claude for a process template for a product the knowledge base does not cover."""
    from .assistant import configured_key, configured_model
    if client is None:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key or configured_key())
    resp = client.messages.create(
        model=model or configured_model(), max_tokens=4000,
        system="You are a process engineer drafting screening-level inputs for a techno-economic model. "
               "Be realistic and conservative. Output JSON only.",
        messages=[{"role": "user", "content": f"Industry: {industry}\nProduct: {product}\n\n{TEMPLATE_SCHEMA_HINT}"}])
    if getattr(resp, "stop_reason", None) == "refusal":
        raise ValueError("The AI service declined the request")
    text = "".join(getattr(b, "text", "") for b in resp.content)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in the AI answer")
    t = validate_template(json.loads(m.group(0)))
    for mm in t["materials"]:
        mm["basis"] = CLAUDE_DRAFT
        mm["price_basis"] = PLACEHOLDER
    t["aliases"] = []
    return t


def process_for(p: Project) -> dict:
    """The project's block-flow description; for projects without one, derive it from the knowledge base
    (process steps) and the project's own material lines (feeds)."""
    if p.process.get("steps"):
        return p.process
    tid, T = find_template(p.meta.product, p.meta.industry)
    if lpg.uses(p, "LPG") and not lpg.uses(p, "Natural gas"):
        T = _burn_lpg(T, tid)[0]
    proc = process_from_template(T, tid, "built-in template" if tid != "generic" else "generic template")
    proc["product"] = p.meta.product or T["product"]
    n = len(proc["steps"])
    proc["feeds"] = [dict(name=m.name, step=0 if m.category not in UTILITY_UNITS else min(1, n - 1),
                          kind="utility" if m.category in UTILITY_UNITS else "raw") for m in p.opex.materials]
    proc["byproducts"] = [b.name for b in p.revenue.byproducts]
    return proc
