"""Turn the guided-setup (wizard) answers into a Project.

Kept outside the Streamlit page so that the same function builds the project in the app, in the
saved sample built from wizard answers (``samples/build_samples.py``) and in the tests. This
guarantees that the worked wizard example document and the saved sample hold identical values.

Answer keys (``W``): industry, product, name, description, cap_unit, capacity, density, location,
compare, hours, days, util, ramp, life, construction, plant_type, technology, equipment, materials,
elec, water, gas, staff, land_m2, land_class, infra, price, saleable, byproducts, disc, debt, rate,
tenor, grace, ke, claimed; and ``lib``, written by ``library_answers``: the figures taken from the process library with
their labels, so that a line the user left unchanged keeps its "unverified draft" label in the project.
"""
from __future__ import annotations

from .defaults import new_project
from .models import ByProduct, EquipmentItem, MaterialLine, Project, StaffLine

RAMP_OPTIONS = {"None": [], "2 years (60 %, 80 %)": [0.6, 0.8],
                "3 years (50 %, 70 %, 85 %)": [0.5, 0.7, 0.85]}


def library_answers(W: dict, reg) -> tuple[dict, str]:
    """(answers for the equipment, materials, utilities, manpower and site steps from the process library, a message).

    The same draft as on Quick Start, for the wizard's product, capacity and location. Every figure is an unverified
    estimate for the user to correct in the following steps."""
    from .ai.drafter import draft_project
    d = draft_project(W.get("industry") or "Other", W["product"], float(W["capacity"]), W["cap_unit"], W.get("location"), reg)
    p = d.project
    tag = {r["path"]: r["status"] for r in d.proposals if r.get("path")}

    def label(path):
        status = tag.get(path, "")
        for prefix, new in (("Correlation:", "correlation:"), ("Screening cost:", "screening:")):
            if status.startswith(prefix):
                return new + status.split(":", 1)[1]
        return "ai_draft_approved:" + (status or "AI draft – unverified")
    raw = [(i, m) for i, m in enumerate(p.opex.materials) if m.category not in ("Electricity", "Water", "Natural gas", "LPG")]
    use = {c: round(sum(m.specific_consumption for m in p.opex.materials if m.category == c), 5) for c in ("Electricity", "Water", "Natural gas")}
    out = dict(
        plant_type=p.capex.factor_preset, technology=p.meta.technology,
        equipment=[dict(name=e.name, cost=float(e.cost), currency=e.currency, quantity=int(e.quantity), imported=bool(e.imported))
                   for e in p.capex.equipment],
        materials=[dict(name=m.name, consumption=float(m.specific_consumption), unit=m.unit, price=float(m.price), imported=bool(m.imported))
                   for _, m in raw],
        elec=use["Electricity"], water=use["Water"], gas=use["Natural gas"],
        staff=[dict(role=s.role, headcount=float(s.headcount), salary=float(s.monthly_salary), oncost=float(s.on_cost_pct)) for s in p.opex.staff],
        land_m2=float(p.opex.land_area_m2),
        byproducts=[{"name": b.name, "yield": float(b.yield_per_unit), "unit": b.unit, "price": float(b.price)} for b in p.revenue.byproducts],
        lib=dict(product=W["product"], logistics=float(p.opex.logistics_per_unit), wc=[p.capex.wc_method, p.capex.wc_value],
                 equipment={e.name: [float(e.cost), label(f"capex.equipment[{i}].cost"), p.notes.get(f"capex.equipment[{i}].cost", "")]
                            for i, e in enumerate(p.capex.equipment)},
                 materials={m.name: [float(m.specific_consumption), float(m.price), label(f"opex.materials[{i}].specific_consumption"),
                                     label(f"opex.materials[{i}].price")] for i, m in raw}))
    s, note = p.spec, ""
    if s.capacity_unit != W["cap_unit"]:                          # a plant counted in pieces, or a volume turned into tonnes
        out.update(capacity=float(s.capacity_value), cap_unit=s.capacity_unit)
        note = f" Your capacity is now written as {s.capacity_value:,g} {s.capacity_unit}, because the library counts this product that way."
    out["lib"]["size"] = f"{s.capacity_value:g} {s.capacity_unit}"
    source = (p.process or {}).get("source", "")
    if source == "library process":
        source = f"library process '{p.meta.technology}'"
    return out, f"Filled in from: {source}.{note} All figures are unverified drafts: check them in the next steps."


def _library_labels(p: Project, lib: dict) -> None:
    """Keep the label of every library figure the user did not change; add the two the wizard does not ask for."""
    p.opex.logistics_per_unit = lib.get("logistics", 0.0)
    p.capex.wc_method, p.capex.wc_value = lib.get("wc", [p.capex.wc_method, p.capex.wc_value])
    for path in ("opex.logistics_per_unit", "capex.wc_value"):
        p.provenance[path] = "ai_draft"
    for i, e in enumerate(p.capex.equipment):
        cost, tag, note = lib.get("equipment", {}).get(e.name, (None, "", ""))
        path = f"capex.equipment[{i}].cost"
        p.provenance[path] = tag if cost == e.cost else "user_supplied"
        if cost == e.cost and note:
            p.notes[path] = note
    for i, m in enumerate(p.opex.materials):
        use, price, tag_use, tag_price = lib.get("materials", {}).get(m.name, (None, None, "", ""))
        if use == m.specific_consumption:
            p.provenance[f"opex.materials[{i}].specific_consumption"] = tag_use
        if price == m.price:
            p.provenance[f"opex.materials[{i}].price"] = tag_price


def project_from_answers(W: dict) -> Project:
    p = new_project(W.get("name") or f"{W.get('product')} plant")
    p.meta.industry, p.meta.product = W.get("industry", ""), W.get("product", "")
    p.meta.description, p.meta.technology = W.get("description", ""), W.get("technology", "")
    sp = p.spec
    sp.capacity_value, sp.capacity_unit = float(W["capacity"]), W["cap_unit"]
    sp.hours_per_day, sp.days_per_year = float(W["hours"]), float(W["days"])
    sp.utilization = float(W["util"])
    sp.ramp_up = list(RAMP_OPTIONS[W.get("ramp", "None")])
    sp.lifetime_years, sp.construction_years = int(W["life"]), int(W["construction"])
    sp.compare_locations = list(W.get("compare", []))
    sp.saleable_yield = float(W.get("saleable", 1.0))
    sp.density_kg_m3 = W.get("density") or None
    p.capex.factor_preset = W.get("plant_type", "solid_fluid")
    p.capex.construction_profile = [1 / sp.construction_years] * sp.construction_years
    p.capex.location_infrastructure = float(W.get("infra", 0.0))
    p.capex.equipment = [EquipmentItem(r["name"] or f"Item {i+1}", float(r["cost"]),
                                       r.get("currency", "OMR"), int(r.get("quantity", 1)),
                                       bool(r.get("imported", True)))
                         for i, r in enumerate(W["equipment"]) if float(r["cost"]) > 0]
    p.opex.materials = [MaterialLine(r["name"], float(r["consumption"]), r.get("unit", "t"),
                                     float(r["price"]), bool(r.get("imported", False)))
                        for r in W.get("materials", [])]
    for i, _ in enumerate(p.opex.materials):
        p.provenance[f"opex.materials[{i}].price"] = "user_supplied"
    if W.get("lib"):
        _library_labels(p, W["lib"])
    for cat, key, unit in [("Electricity", "elec", "kWh"), ("Water", "water", "m3"),
                           ("Natural gas", "gas", "MMBtu")]:
        if W.get(key, 0) > 0:
            p.opex.materials.append(MaterialLine(cat, float(W[key]), unit, 0.0, category=cat))
    p.opex.staff = [StaffLine(r["role"], float(r["headcount"]), float(r["salary"]),
                              on_cost_pct=float(r.get("oncost", 0)))
                    for r in W.get("staff", []) if float(r.get("headcount", 0)) > 0]
    p.opex.land_area_m2 = float(W.get("land_m2", 0.0))
    p.land_use_class = W.get("land_class", "heavy")
    p.revenue.price = W.get("price")
    p.revenue.byproducts = [ByProduct(r["name"], float(r["yield"]), r.get("unit", "t"),
                                      float(r["price"])) for r in W.get("byproducts", [])]
    f = p.financing
    f.discount_rate = float(W["disc"])
    f.debt_share = float(W.get("debt", 0))
    if f.debt_share > 0:
        f.interest_rate, f.tenor_years = float(W["rate"]), int(W["tenor"])
        f.grace_years, f.cost_of_equity = int(W["grace"]), float(W["ke"])
    else:
        f.cost_of_equity = float(W["disc"])
    p.incentives_claimed = {W["location"]: list(W.get("claimed", []))}
    for path in ["revenue.price", "financing.discount_rate", "spec.capacity_value"]:
        p.provenance[path] = "user_supplied"
    p.spec.location_id = W["location"]
    return p
