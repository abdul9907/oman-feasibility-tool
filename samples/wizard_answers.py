"""Wizard answers for Case D, exactly as typed in the guided setup (pages/1_Setup_Wizard.py).

The saved sample ``case_d_*.json`` is built from these answers with ``ofa.wizard.project_from_answers``
plus the post-wizard edits listed in ``POST_WIZARD_EDITS`` (things the wizard does not ask). The
Worked Wizard Example document walks through these same values; a test checks they stay equal.

All costs, prices, consumptions and staffing are ILLUSTRATIVE ASSUMPTIONS for demonstrating the
tool, not real plant or market data. The quicklime-per-tonne figure is stoichiometric.
"""
from ofa.knowledge.processes import M

QUICKLIME_PER_T = round(M["CaO"] / M["CaOH2"] / 0.92, 4)   # 56.08/74.09/0.92 = 0.8227 t/t

CASE_D_ANSWERS = {
    # 1 Industry, 2 Product
    "industry": "Metals and minerals",
    "product": "Hydrated lime (Ca(OH)2)",
    "name": "Case D: Hydrated lime plant from purchased quicklime (Sohar)",
    "description": ("Sample project for the worked wizard example: a hydrating plant that buys "
                    "quicklime and sells hydrated lime. All costs and prices are illustrative."),
    # 3 Capacity
    "cap_unit": "t/day", "capacity": 250.0, "density": 0.0,
    # 4 Location
    "location": "sohar_ic", "compare": ["rusayl_ic", "sezad_duqm"],
    # 5 Schedule, 6 Utilization, 7 Lifetime
    "hours": 24.0, "days": 330.0,
    "util": 0.85, "ramp": "2 years (60 %, 80 %)",
    "life": 20, "construction": 1,
    # 8 Plant type and technology
    "plant_type": "solid",
    "technology": "Atmospheric hydration of purchased quicklime, air classification",
    # 9 Equipment (delivered cost, USD, imported). Sized for 250 t/day from the 150 t/day hydration
    #   section of Case C with the six-tenths rule: cost x (250/150)^0.6 = x 1.359, rounded.
    "equipment": [
        {"name": "Hydrator with dust scrubber", "cost": 1_630_000.0, "currency": "USD", "quantity": 1,
         "imported": True},
        {"name": "Air classifier & reject mill", "cost": 1_090_000.0, "currency": "USD", "quantity": 1,
         "imported": True},
        {"name": "Product silos, bagging & bulk loading", "cost": 1_220_000.0, "currency": "USD",
         "quantity": 1, "imported": True},
    ],
    # 10 Raw materials (per t of hydrated lime)
    "materials": [
        {"name": "Quicklime (92 % available CaO, delivered)", "consumption": QUICKLIME_PER_T,
         "unit": "t", "price": 34.0, "imported": False},
        {"name": "Bags, 25 kg (half of output bagged: 20 bags per t)", "consumption": 20.0,
         "unit": "bag", "price": 0.075, "imported": False},
    ],
    # 11 Utilities (per t of product)
    "elec": 25.0, "water": 0.35, "gas": 0.0,
    # 12 Manpower
    "staff": [
        {"role": "Plant manager / engineers", "headcount": 3, "salary": 1800.0, "oncost": 0.145},
        {"role": "Operators and technicians", "headcount": 18, "salary": 600.0, "oncost": 0.145},
        {"role": "Administration and sales", "headcount": 6, "salary": 700.0, "oncost": 0.145},
    ],
    # 13 Site
    "land_m2": 19_000.0, "infra": 50_000.0,
    # 14 Selling price
    "price": 62.0, "saleable": 0.98, "byproducts": [],
    # 15 Financing
    "disc": 0.10, "debt": 0.5, "rate": 0.065, "tenor": 8, "grace": 1, "ke": 0.14,
    # 16 Incentives
    "claimed": [],
}

# Edits made on "Review and edit inputs" after the wizard, because the wizard does not ask them.
POST_WIZARD_EDITS = {
    "opex.logistics_per_unit": 3.0,                       # OMR/t outbound delivery (illustrative)
    "user_values.elec_cost_reflective": 0.030,            # CRT electricity, OMR/kWh (illustrative)
}
