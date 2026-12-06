"""Build the two validation case studies as project files.

DATA CLASSIFICATION (shown in the app and the report):
* Material balances marked STOICHIOMETRIC are derived from chemical equations (traceable).
* Oman tariffs, taxes, land rent come from the Oman database with sources.
* Every other number (equipment cost, prices, salaries, consumptions not derived from
  stoichiometry, CRT and gas prices) is an ILLUSTRATIVE ASSUMPTION for demonstrating the tool,
  NOT real plant data. Replace with quotations before any real decision.

Run:  python -m samples.build_samples
"""
from __future__ import annotations

from pathlib import Path

from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.defaults import new_project
from ofa.models import ByProduct, EquipmentItem, MaterialLine, Project, StaffLine
from ofa.ai.drafter import process_from_template
from ofa.knowledge.processes import TEMPLATES
from ofa.storage.projects import save

HERE = Path(__file__).parent

# CaCO3 -> CaO + CO2 ; M(CaCO3) = 100.09, M(CaO) = 56.08 g/mol
LIMESTONE_PER_T_CAO = 100.09 / 56.08          # = 1.785 t/t at 100 % purity
LIMESTONE_PURITY = 0.95                        # illustrative assumption


def case_a_quicklime(reg: Registry):
    p = new_project("Case A: Quicklime plant (Duqm)")
    p.meta.industry = "Metals and minerals"
    p.meta.product = "Quicklime (CaO)"
    p.meta.technology = "Limestone calcination in a gas-fired shaft kiln"
    p.meta.description = ("Validation case A. Stoichiometric limestone demand; all costs and prices "
                          "are illustrative assumptions, not real plant data.")
    s = p.spec
    s.capacity_value, s.capacity_unit = 600, "t/day"
    s.hours_per_day, s.days_per_year = 24, 330
    s.utilization, s.ramp_up = 0.85, [0.6, 0.8]
    s.lifetime_years, s.construction_years = 20, 2
    s.compare_locations = ["sohar_ic", "salalah_fz"]
    p.capex.factor_preset = "solid"
    p.capex.construction_profile = [0.4, 0.6]
    p.capex.equipment = [
        EquipmentItem("Shaft kiln with burners", 9_000_000, "USD", imported=True),
        EquipmentItem("Crushing & screening", 2_500_000, "USD", imported=True),
        EquipmentItem("Storage, conveying, dedusting", 2_000_000, "USD", imported=True),
    ]
    p.opex.materials = [
        MaterialLine("Limestone (delivered)", round(LIMESTONE_PER_T_CAO / LIMESTONE_PURITY, 4),
                     "t", 4.0),
        MaterialLine("Electricity", 45, "kWh", 0.0, category="Electricity"),
        MaterialLine("Natural gas (kiln fuel)", 4.0, "MMBtu", 0.0, category="Natural gas"),
        MaterialLine("Water", 0.2, "m3", 0.0, category="Water"),
    ]
    p.opex.staff = [StaffLine("Management & engineers", 8, 1800, on_cost_pct=0.145),
                    StaffLine("Operators & maintenance", 40, 600, on_cost_pct=0.145),
                    StaffLine("Administration & sales", 10, 700, on_cost_pct=0.145)]
    p.opex.land_area_m2 = 60_000
    p.opex.logistics_per_unit = 3.0
    p.revenue.price = 55.0
    p.financing.discount_rate = 0.10
    p.financing.debt_share = 0.6
    p.financing.interest_rate = 0.065
    p.financing.tenor_years = 10
    p.financing.grace_years = 1
    p.financing.cost_of_equity = 0.14
    p.land_use_class = "heavy"
    p.user_values = {"elec_cost_reflective": 0.030, "natural_gas_industrial": 3.0,
                     "land_sohar_fz": 1.0, "land_salalah_fz": 1.0}
    p.incentives_claimed = {"sezad_duqm": [], "sohar_ic": [], "salalah_fz": []}
    for i in range(1):
        p.provenance[f"opex.materials[{i}].price"] = "user_supplied"
    p.notes = {
        "stoichiometric": f"Limestone demand = 100.09/56.08 / purity = {LIMESTONE_PER_T_CAO:.3f}/"
                          f"{LIMESTONE_PURITY} t per t CaO.",
        "illustrative": "Equipment costs, limestone price (4 OMR/t), product price (55 OMR/t), "
                        "fuel 4 MMBtu/t, power 45 kWh/t, staffing, salaries, logistics, CRT "
                        "electricity 0.030 OMR/kWh, gas 3.0 USD/MMBtu and free-zone land rents "
                        "are illustrative assumptions.",
    }
    p.spec.location_id = "sezad_duqm"
    p.process = process_from_template(TEMPLATES["quicklime"], "quicklime")
    p, _ = apply_location(p, reg, "sezad_duqm")
    return p


def case_b_bottled_water(reg: Registry):
    p = new_project("Case B: Bottled drinking water plant (Muscat)")
    p.meta.industry = "Food and beverage"
    p.meta.product = "Bottled drinking water, 1.5 L PET"
    p.meta.technology = "Reverse osmosis + ozonation, blow-fill-cap line"
    p.meta.description = ("Validation case B (different industry and a count-based unit). All "
                          "costs and prices are illustrative assumptions, not real plant data.")
    s = p.spec
    s.capacity_value, s.capacity_unit = 120_000, "units/day"
    s.hours_per_day, s.days_per_year = 16, 300
    s.utilization, s.ramp_up = 0.75, [0.5]
    s.lifetime_years, s.construction_years = 15, 1
    s.saleable_yield = 0.99
    s.compare_locations = ["sohar_ic", "raysut_ic"]
    p.capex.factor_preset = "fluid"
    p.capex.equipment = [
        EquipmentItem("RO + ozonation water treatment", 450_000, "USD", imported=True),
        EquipmentItem("Blow-fill-cap line", 1_200_000, "USD", imported=True),
        EquipmentItem("Labelling, packing, palletising", 350_000, "USD", imported=True),
    ]
    p.opex.materials = [
        MaterialLine("PET preform 25 g", 1.0, "unit", 0.012, imported=True),
        MaterialLine("Cap", 1.0, "unit", 0.002, imported=True),
        MaterialLine("Label", 1.0, "unit", 0.001),
        MaterialLine("Shrink film & carton (per bottle)", 1.0, "unit", 0.003),
        MaterialLine("Water (incl. RO reject)", 0.0025, "m3", 0.0, category="Water"),
        MaterialLine("Electricity", 0.04, "kWh", 0.0, category="Electricity"),
    ]
    p.opex.staff = [StaffLine("Manager & QA", 3, 1500, on_cost_pct=0.145),
                    StaffLine("Operators", 18, 450, on_cost_pct=0.145),
                    StaffLine("Drivers & sales", 10, 450, on_cost_pct=0.145)]
    p.opex.land_area_m2 = 8_000
    p.opex.logistics_per_unit = 0.010
    p.opex.variable_pct_revenue = 0.03
    p.revenue.price = 0.075
    p.revenue.byproducts = [ByProduct("PET scrap", 0.0002, "t", 120)]
    p.financing.discount_rate = 0.12
    p.financing.debt_share = 0.5
    p.financing.interest_rate = 0.07
    p.financing.tenor_years = 7
    p.financing.grace_years = 1
    p.financing.cost_of_equity = 0.15
    p.user_values = {"elec_cost_reflective": 0.030}
    p.incentives_claimed = {"rusayl_ic": ["customs"], "sohar_ic": ["customs"], "raysut_ic": ["customs"]}
    for i in range(4):
        p.provenance[f"opex.materials[{i}].price"] = "user_supplied"
    p.notes = {"illustrative": "All equipment costs, material prices, bottle price (75 baisa), "
                               "consumptions, staffing and CRT electricity (0.030 OMR/kWh) are "
                               "illustrative assumptions."}
    p.spec.location_id = "rusayl_ic"
    p.process = process_from_template(TEMPLATES["bottled_water"], "bottled_water")
    p, _ = apply_location(p, reg, "rusayl_ic")
    return p


# ---------------------------------------------------------------- Cases C and D (hydrated lime)
# CaO + H2O -> Ca(OH)2 ; M(CaO) = 56.08, M(Ca(OH)2) = 74.09, M(CaCO3) = 100.09 g/mol
CAO_PER_T_HL = 56.08 / 74.09                                  # 0.757 t CaO per t Ca(OH)2
QUICKLIME_PER_T_HL = round(CAO_PER_T_HL / 0.92, 4)            # 92 % available CaO (illustrative)
LIMESTONE_PER_T_HL = round(100.09 / 74.09 / LIMESTONE_PURITY, 4)   # 1.422 t/t

HL_PRICE = 62.0          # OMR/t hydrated lime, illustrative (same in C, D and every alternative)


def _six_tenths(cost: float, size: float, ref: float, n: float = 0.6) -> float:
    return round(cost * (size / ref) ** n, -3)


def case_c_integrated_hydrated_lime(reg: Registry):
    """Initially infeasible: a small integrated plant (own kiln + hydrator) in Salalah."""
    p = new_project("Case C: Integrated hydrated lime plant (Salalah), initially infeasible")
    p.meta.industry = "Metals and minerals"
    p.meta.product = "Hydrated lime (Ca(OH)2)"
    p.meta.technology = "Own shaft kiln (limestone calcination) + atmospheric hydrator"
    p.meta.description = ("Sample for the alternatives analysis. A small integrated plant: it burns its "
                          "own quicklime and hydrates it. All costs and prices are illustrative "
                          "assumptions, not real plant or market data.")
    s = p.spec
    s.capacity_value, s.capacity_unit = 150, "t/day"
    s.hours_per_day, s.days_per_year = 24, 330
    s.utilization, s.ramp_up = 0.85, [0.6, 0.8]
    s.lifetime_years, s.construction_years = 20, 2
    s.saleable_yield = 0.98
    s.compare_locations = ["sohar_ic", "sezad_duqm"]
    p.capex.factor_preset = "solid"
    p.capex.construction_profile = [0.4, 0.6]
    annual_hl = 150 * 330                                     # t/yr at nameplate
    annual_cao = annual_hl * QUICKLIME_PER_T_HL               # quicklime made in-house
    q = TEMPLATES["quicklime"]
    h = TEMPLATES["hydrated_lime"]
    p.capex.equipment = [EquipmentItem(f"{nm} (scaled)", _six_tenths(c, annual_cao, q["ref_capacity"]),
                                       "USD", imported=True)
                         for nm, c in q["equipment"]]
    p.capex.equipment += [EquipmentItem(nm, c, "USD", imported=True) for nm, c in h["equipment"]]
    p.opex.materials = [
        MaterialLine("Limestone (95 % CaCO3, delivered)", LIMESTONE_PER_T_HL, "t", 4.0),
        MaterialLine("Bags, 25 kg (half of output bagged: 20 bags per t)", 20.0, "bag", 0.075),
        MaterialLine("Electricity", round(45 * QUICKLIME_PER_T_HL + 25, 1), "kWh", 0.0,
                     category="Electricity"),
        MaterialLine("Natural gas (kiln fuel)", round(4.0 * QUICKLIME_PER_T_HL, 3), "MMBtu", 0.0,
                     category="Natural gas"),
        MaterialLine("Water", round(0.2 * QUICKLIME_PER_T_HL + 0.35, 3), "m3", 0.0, category="Water"),
    ]
    p.opex.staff = [StaffLine("Management & engineers", 6, 1800, on_cost_pct=0.145),
                    StaffLine("Operators & maintenance", 34, 600, on_cost_pct=0.145),
                    StaffLine("Administration & sales", 8, 700, on_cost_pct=0.145)]
    p.opex.land_area_m2 = 40_000
    p.opex.logistics_per_unit = 3.0
    p.revenue.price = HL_PRICE
    f = p.financing
    f.discount_rate, f.debt_share, f.interest_rate = 0.10, 0.5, 0.065
    f.tenor_years, f.grace_years, f.cost_of_equity = 8, 1, 0.14
    p.land_use_class = "heavy"
    p.user_values = {"elec_cost_reflective": 0.030, "natural_gas_industrial": 3.0}
    p.incentives_claimed = {"raysut_ic": [], "sohar_ic": [], "sezad_duqm": []}
    for i in range(2):
        p.provenance[f"opex.materials[{i}].price"] = "user_supplied"
    p.notes = {
        "stoichiometric": (f"CaO + H2O -> Ca(OH)2: {CAO_PER_T_HL:.3f} t CaO per t; quicklime at 92 % "
                           f"available CaO = {QUICKLIME_PER_T_HL} t/t; limestone = 100.09/74.09/0.95 = "
                           f"{LIMESTONE_PER_T_HL} t/t."),
        "six_tenths": (f"Kiln, crushing and storage costs scaled from the quicklime reference plant "
                       f"({q['ref_capacity']:,} t/yr CaO) to {annual_cao:,.0f} t/yr CaO with exponent 0.6 "
                       "(equipment only, ratio inside the 0.1-10 range of the rule)."),
        "illustrative": ("Equipment costs, limestone 4 OMR/t, bags, hydrated lime price 62 OMR/t, fuel "
                         "4 MMBtu/t CaO, power, water, staffing, salaries, logistics, CRT electricity "
                         "0.030 OMR/kWh and gas 3.0 USD/MMBtu are illustrative assumptions."),
    }
    proc = process_from_template(h, "hydrated_lime")
    proc["steps"] = ["Limestone receiving & crushing", "Calcination (shaft kiln)", "Lime cooling"] + \
        proc["steps"][1:]
    proc["feeds"] = [dict(name="Limestone (95 % CaCO3, delivered)", step=0, kind="raw"),
                     dict(name="Natural gas (kiln fuel)", step=1, kind="utility"),
                     dict(name="Electricity", step=0, kind="utility"),
                     dict(name="Water", step=4, kind="utility")]
    proc["emissions"] = [f"CO2 from calcination ({0.785 * QUICKLIME_PER_T_HL * 0.92:.3f} t/t)"]
    proc["template"] = "hydrated_lime (integrated route)"
    p.process = proc
    p.spec.location_id = "raysut_ic"
    p, _ = apply_location(p, reg, "raysut_ic")
    p.alternatives = case_c_alternatives(p, reg)
    return p


def case_c_alternatives(p, reg: Registry) -> list:
    from ofa.analysis import alternatives as alt
    from ofa.analysis.trading import TradingInputs
    out = []
    # 1. Partial manufacturing: buy quicklime, hydrate only (same site, same output)
    v = p.copy()
    h = TEMPLATES["hydrated_lime"]
    v.meta.technology = "Hydration of purchased quicklime (no kiln)"
    v.spec.construction_years = 1
    v.capex.construction_profile = [1.0]
    v.capex.equipment = [EquipmentItem(nm, c, "USD", imported=True) for nm, c in h["equipment"]]
    v.opex.materials = [
        MaterialLine("Quicklime (92 % available CaO, delivered)", QUICKLIME_PER_T_HL, "t", 34.0),
        MaterialLine("Bags, 25 kg (half of output bagged: 20 bags per t)", 20.0, "bag", 0.075),
        MaterialLine("Electricity", 25.0, "kWh", 0.0, category="Electricity"),
        MaterialLine("Water", 0.35, "m3", 0.0, category="Water"),
    ]
    v.opex.staff = [StaffLine("Management & engineers", 3, 1800, on_cost_pct=0.145),
                    StaffLine("Operators & maintenance", 16, 600, on_cost_pct=0.145),
                    StaffLine("Administration & sales", 5, 700, on_cost_pct=0.145)]
    v.opex.land_area_m2 = 15_000
    v.user_values = {"elec_cost_reflective": 0.030}
    v.process = process_from_template(h, "hydrated_lime")
    v.meta.name = "Partial manufacturing: hydrate purchased quicklime"
    out.append(alt.project_variant(
        v, v.meta.name, "Buy quicklime (34 OMR/t delivered, illustrative) and only hydrate it: no kiln, "
        "no gas, smaller crew, 1-year construction.",
        "Hydration section costs as in the integrated plant; quicklime price illustrative."))
    # 2. Larger integrated plant (economies of scale, six-tenths rule on equipment)
    out.append(alt.capacity_variant(p, 2.5, "Integrated plant at 2.5 × capacity (375 t/day)"))
    # 3. Partial manufacturing at a larger scale (the market must absorb 250 t/day: to be checked)
    pv = Project.from_dict(out[0]["project"])
    big = alt.capacity_variant(pv, 250 / 150, "Partial manufacturing at 250 t/day")
    big["description"] = ("Hydrate purchased quicklime at 250 t/day instead of 150 t/day. Only valid if a "
                          "market study confirms the extra sales.")
    out.append(big)
    # 4. Same integrated plant at another location
    out.append(alt.location_variant(p, "sezad_duqm", "SEZAD Duqm"))
    # 5. Import and trade
    ti = TradingInputs(purchase_price=48.0, dutiable=True, handling_per_unit=4.0,
                       fixed_costs=150_000.0, investment=800_000.0, inventory_months=2.0)
    p.trading = ti.to_dict()          # also pre-fills the "Manufacture vs trade" tab
    out.append(alt.trading_alternative(
        ti, "Import and trade hydrated lime",
        "Buy bagged/bulk hydrated lime from a regional producer (48 OMR/t CIF, illustrative), pay customs "
        "duty (rate from the Oman database), store and resell at the same price.",
        "Warehouse and handling investment, fixed costs and CIF price are illustrative."))
    return out


def case_d_hydration_plant(reg: Registry):
    """Feasible sample built from the wizard answers (see samples/wizard_answers.py)."""
    from ofa.models import set_path
    from ofa.wizard import project_from_answers
    from samples.wizard_answers import CASE_D_ANSWERS, POST_WIZARD_EDITS
    p = project_from_answers(CASE_D_ANSWERS)
    for path, value in POST_WIZARD_EDITS.items():
        if path.startswith("user_values."):
            p.user_values[path.split(".", 1)[1]] = value
        else:
            set_path(p, path, value)
    p.process = process_from_template(TEMPLATES["hydrated_lime"], "hydrated_lime")
    p.notes = {
        "stoichiometric": "Quicklime = 56.08/74.09 ÷ 0.92 available CaO = 0.8227 t per t Ca(OH)2.",
        "illustrative": ("Equipment costs, quicklime 34 OMR/t, bags, hydrated lime price 62 OMR/t, "
                         "power 25 kWh/t, water 0.35 m3/t, staffing, salaries, logistics 3 OMR/t, site "
                         "infrastructure and CRT electricity 0.030 OMR/kWh are illustrative assumptions."),
        "wizard": "Built from the wizard answers in samples/wizard_answers.py plus two post-wizard edits.",
    }
    p, _ = apply_location(p, reg, p.spec.location_id)
    return p


def main():
    reg = Registry(":memory:")
    for builder in (case_a_quicklime, case_b_bottled_water, case_c_integrated_hydrated_lime,
                    case_d_hydration_plant):
        path = save(builder(reg), HERE)
        print("wrote", path)


if __name__ == "__main__":
    main()
