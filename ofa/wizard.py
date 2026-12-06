"""Turn the guided-setup (wizard) answers into a Project.

Kept outside the Streamlit page so that the same function builds the project in the app, in the
saved sample built from wizard answers (``samples/build_samples.py``) and in the tests. This
guarantees that the worked wizard example document and the saved sample hold identical values.

Answer keys (``W``): industry, product, name, description, cap_unit, capacity, density, location,
compare, hours, days, util, ramp, life, construction, plant_type, technology, equipment, materials,
elec, water, gas, staff, land_m2, land_class, infra, price, saleable, byproducts, disc, debt, rate,
tenor, grace, ke, claimed.
"""
from __future__ import annotations

from .defaults import new_project
from .models import ByProduct, EquipmentItem, MaterialLine, Project, StaffLine

RAMP_OPTIONS = {"None": [], "2 years (60 %, 80 %)": [0.6, 0.8],
                "3 years (50 %, 70 %, 85 %)": [0.5, 0.7, 0.85]}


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
