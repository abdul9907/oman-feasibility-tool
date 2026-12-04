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
from ofa.models import ByProduct, EquipmentItem, MaterialLine, StaffLine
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


def main():
    reg = Registry(":memory:")
    for builder in (case_a_quicklime, case_b_bottled_water):
        path = save(builder(reg), HERE)
        print("wrote", path)


if __name__ == "__main__":
    main()
