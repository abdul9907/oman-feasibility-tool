"""Independent verification of the calculation engine.

Expected values are derived by hand (closed-form annuity formulas) or with numpy-financial,
which is independent of the engine's own NPV/IRR code.
"""
import math

import numpy as np
import numpy_financial as npf
import pytest

from ofa.engine import evaluate, irr, npv, payback
from ofa.engine.financing import loan_schedule
from ofa.engine.tax import corporate_tax, depreciation_schedule
from ofa.models import (ByProduct, CostLine, EquipmentItem, InputError, MaterialLine, Project,
                        StaffLine)

R = 0.10
AF10 = (1 - 1.1 ** -10) / 0.10           # annuity factor, 10 %, 10 years
DF10 = 1.1 ** -10


def base_project(**kw) -> Project:
    """Hand-checkable case: no factors, no tax, no VAT, no debt.

    Capacity 10 000 t/yr at 100 % utilization; price 100 OMR/t -> revenue 1 000 000.
    Equipment 1 000 000 (domestic); WC 100 000; raw material 0.5 t/t × 40 = 200 000/yr;
    fixed cost 100 000/yr. Lifetime 10 y; r = 10 %.
    CF0 = −1 100 000; CF1..9 = 700 000; CF10 = 800 000 (WC recovered).
    """
    p = Project()
    p.spec.capacity_value = 10_000
    p.spec.capacity_unit = "t/year"
    p.spec.utilization = 1.0
    p.spec.lifetime_years = 10
    p.capex.equipment = [EquipmentItem("Plant", 1_000_000, imported=False)]
    p.capex.factor_preset = "custom"
    p.capex.wc_method = "value"
    p.capex.wc_value = 100_000
    p.opex.materials = [MaterialLine("Feed", 0.5, "t", 40)]
    p.opex.other_fixed = [CostLine("Fixed", 100_000)]
    p.revenue.price = 100
    p.tax.cit_rate = 0.0
    p.tax.vat_rate = 0.0
    p.tax.customs_duty_rate = 0.0
    p.tax.dep_life_plant = 10
    p.financing.discount_rate = R
    for k, v in kw.items():
        setattr(p, k, v)
    return p


EXPECTED_CF = [-1_100_000] + [700_000] * 9 + [800_000]


# ---------------------------------------------------------------- TCI / CAPEX
def test_tci_simple():
    r = evaluate(base_project())
    assert r.value("tci") == pytest.approx(1_100_000)
    assert r.value("fci") == pytest.approx(1_000_000)


def test_tci_peters_fluid_factors():
    """Peters et al. Table 6-9, fluid plant: TCI = 593 % of delivered equipment cost."""
    p = base_project()
    p.capex.factor_preset = "fluid"
    p.capex.wc_method = "factor_pec"
    p.capex.wc_value = None
    r = evaluate(p)
    assert r.capex.direct == pytest.approx(3_600_000)
    assert r.capex.indirect == pytest.approx(1_000_000)
    assert r.value("fci") == pytest.approx(5_040_000)
    assert r.value("tci") == pytest.approx(5_930_000)


def test_absolute_override_replaces_factor():
    p = base_project()
    p.capex.factor_preset = "fluid"
    p.capex.overrides = {"piping": 100_000}
    r = evaluate(p)
    assert r.capex.factor_lines["piping"] == 100_000


def test_customs_duty_capitalised_and_exemption():
    p = base_project()
    p.capex.equipment = [EquipmentItem("Imported", 1_000_000, imported=True)]
    p.tax.customs_duty_rate = 0.05
    r = evaluate(p)
    assert r.capex.customs_duty == pytest.approx(50_000)
    assert r.value("fci") == pytest.approx(1_050_000)
    p.capex.equipment[0].duty_exempt = True
    assert evaluate(p).capex.customs_duty == 0


def test_missing_duty_rate_is_error_not_assumed():
    p = base_project()
    p.capex.equipment = [EquipmentItem("Imported", 1_000_000, imported=True)]
    p.tax.customs_duty_rate = None
    with pytest.raises(InputError):
        evaluate(p)


def test_foreign_currency_and_capacity_scaling():
    p = base_project()
    p.fx_rates["USD"] = 0.3845
    p.capex.equipment = [EquipmentItem("Plant", 1_000_000, "USD", imported=False,
                                       ref_capacity=5_000, scaling_exponent=0.6)]
    r = evaluate(p)
    assert r.capex.pec == pytest.approx(384_500 * 2 ** 0.6)


def test_missing_fx_rate_rejected():
    p = base_project()
    p.capex.equipment = [EquipmentItem("Plant", 1, "EUR", imported=False)]
    with pytest.raises(InputError):
        evaluate(p)


# ---------------------------------------------------------------- OPEX / revenue
def test_opex_and_revenue():
    r = evaluate(base_project())
    assert r.value("revenue") == pytest.approx(1_000_000)
    assert r.value("opex_variable") == pytest.approx(200_000)
    assert r.value("opex_fixed") == pytest.approx(100_000)


def test_production_chain_nameplate_actual_saleable():
    p = base_project()
    p.spec.capacity_value = 100
    p.spec.capacity_unit = "t/day"
    p.spec.days_per_year = 300
    p.spec.utilization = 0.8
    p.spec.saleable_yield = 0.95
    r = evaluate(p)
    row = r.table[r.table.operating_year == 1].iloc[0]
    assert row.nameplate_production == pytest.approx(30_000)
    assert row.actual_production == pytest.approx(24_000)
    assert row.saleable_production == pytest.approx(22_800)
    assert row.revenue == pytest.approx(22_800 * 100)
    assert row["var: Raw materials"] == pytest.approx(24_000 * 0.5 * 40)  # on actual output


def test_utilities_labour_maintenance_land():
    p = base_project()
    p.opex.materials.append(MaterialLine("Power", 200, "kWh", 0.025, category="Electricity"))
    p.opex.staff = [StaffLine("Operator", 10, 500, on_cost_pct=0.1)]
    p.opex.maintenance_pct_fci = 0.03
    p.opex.land_area_m2 = 20_000
    p.opex.land_rent_omr_m2_yr = 1.0
    r = evaluate(p)
    assert r.variable_breakdown["Electricity"] == pytest.approx(10_000 * 200 * 0.025)
    assert r.fixed_breakdown["Manpower"] == pytest.approx(10 * 500 * 12 * 1.1)
    assert r.fixed_breakdown["Maintenance"] == pytest.approx(30_000)
    assert r.fixed_breakdown["Land rental"] == pytest.approx(20_000)


def test_missing_land_rent_is_error():
    p = base_project()
    p.opex.land_area_m2 = 1000
    with pytest.raises(InputError):
        evaluate(p)


def test_byproduct_revenue():
    p = base_project()
    p.revenue.byproducts = [ByProduct("Steam", 2.0, "t", 3.0)]
    r = evaluate(p)
    assert r.value("revenue") == pytest.approx(1_000_000 + 10_000 * 2 * 3)


# ---------------------------------------------------------------- DCF indicators
def test_cash_flows_npv_irr_against_numpy_financial():
    r = evaluate(base_project())
    cf = r.table.project_cash_flow.values
    # EOY 0 = project start (nothing spent), EOY 1 = construction, EOY 2..11 = operating years
    assert cf == pytest.approx([0.0] + EXPECTED_CF)
    expected_npv = (-1_100_000 + 700_000 * AF10 + 100_000 * DF10) / (1 + R)   # PW at EOY 0
    assert r.value("npv") == pytest.approx(expected_npv)
    assert r.value("npv") == pytest.approx(npf.npv(R, [0.0] + EXPECTED_CF))
    assert r.value("irr") == pytest.approx(npf.irr(EXPECTED_CF), abs=1e-9)
    assert r.value("fw") == pytest.approx(expected_npv * (1 + R) ** 11)
    assert r.value("aw") == pytest.approx(npf.pmt(R, 11, -expected_npv))


def test_paybacks():
    r = evaluate(base_project())
    assert r.value("payback") == pytest.approx(1_100_000 / 700_000)
    # discounted: 700k/1.1 = 636 364 ; cumulative after y1 = −463 636 ; y2 disc = 578 512
    assert r.value("discounted_payback") == pytest.approx(1 + 463_636.3636 / 578_512.3967, rel=1e-6)


def test_roi_definition():
    r = evaluate(base_project())
    # net profit = 1 000 000 − 300 000 − depreciation 100 000 = 600 000 (no tax)
    assert r.value("avg_net_profit") == pytest.approx(600_000)
    assert r.value("roi") == pytest.approx(600_000 / 1_100_000)


def test_msp_closed_form_and_npv_zero():
    p = base_project()
    r = evaluate(p)
    # NPV(P) = −1.1e6 + (10 000 P − 300 000)·AF10 + 100 000·DF10 = 0
    expected = (1_100_000 - 100_000 * DF10) / AF10 / 10_000 + 30
    assert r.value("msp") == pytest.approx(expected, rel=1e-8)
    p.revenue.price = r.value("msp")
    assert evaluate(p, compute_msp=False).value("npv") == pytest.approx(0, abs=1e-3)


def test_msp_with_taxes_and_debt_gives_zero_project_npv():
    p = full_project()
    m = evaluate(p).value("msp")
    p.revenue.price = m
    assert evaluate(p, compute_msp=False).value("npv") == pytest.approx(0, abs=1e-2)


def test_breakeven_closed_form_and_consistency():
    r = evaluate(base_project())
    # F = 100 000 fixed + 100 000 depreciation ; margin = 100 − 20 = 80 OMR/t
    assert r.value("breakeven_quantity") == pytest.approx(2_500)
    assert r.value("breakeven_fraction") == pytest.approx(0.25)
    p = base_project()
    p.spec.utilization = r.value("breakeven_fraction")
    row = evaluate(p, compute_msp=False).table.query("operating_year == 1").iloc[0]
    assert row.ebt == pytest.approx(0, abs=1e-6)


def test_unit_cost_components_sum():
    r = evaluate(base_project())
    assert r.value("unit_cash_cost") == pytest.approx(30)
    assert r.value("unit_cost") == pytest.approx(40)
    assert sum(v for k, v in r.unit_cost.items() if k != "Interest") == pytest.approx(40)


# ---------------------------------------------------------------- taxation / depreciation
def test_depreciation_straight_line_and_db():
    d = depreciation_schedule(1000, "straight_line", 12, life=10)
    assert d[:10] == pytest.approx([100] * 10) and d[10:].sum() == 0
    db = depreciation_schedule(1000, "declining_balance", 3, rate=0.2)
    assert db == pytest.approx([200, 160, 128])


def test_corporate_tax_with_tax():
    p = base_project()
    p.tax.cit_rate = 0.15
    r = evaluate(p)
    # EBIT = 600 000, tax 90 000 -> CF 610 000 ; depreciation is NOT a cash outflow
    cf = r.table.project_cash_flow.values
    assert cf[2] == pytest.approx(610_000)          # first operating year = EOY 2
    assert r.value("avg_net_profit") == pytest.approx(510_000)


def test_loss_carry_forward():
    tax, taxable = corporate_tax(np.array([-100., 60., 60., 60.]), 0.15, cf_years=5)
    assert taxable == pytest.approx([0, 0, 20, 60])
    assert tax == pytest.approx([0, 0, 3, 9])


def test_loss_expiry():
    tax, taxable = corporate_tax(np.array([-100., 0., 0., 50.]), 0.1, cf_years=2)
    assert taxable[3] == 50          # loss from year 1 expired after 2 years


def test_tax_holiday_is_tax_benefit_not_revenue():
    p = base_project()
    p.tax.cit_rate = 0.15
    r0 = evaluate(p)
    p.tax.tax_holiday_years = 5
    r1 = evaluate(p)
    assert r1.value("revenue") == r0.value("revenue")
    assert r1.table.corporate_tax.iloc[1:6].sum() == 0
    assert r1.value("npv") > r0.value("npv")


def test_holiday_losses_lapse_by_default():
    tax, _ = corporate_tax(np.array([-100., 50., 50.]), 0.1, holiday_years=1, cf_years=5)
    assert tax == pytest.approx([0, 5, 5])


def test_salvage_gain_taxed():
    p = base_project()
    p.tax.cit_rate = 0.15
    p.tax.salvage_pct = 0.10
    r = evaluate(p)
    last = r.table.iloc[-1]
    assert last.salvage_value == pytest.approx(100_000)
    assert last.salvage_gain == pytest.approx(100_000)          # fully depreciated
    assert last.corporate_tax == pytest.approx(0.15 * 700_000)


# ---------------------------------------------------------------- VAT
def test_recoverable_vat_not_in_tci_or_depreciation():
    p = base_project()
    p.tax.vat_rate = 0.05
    r = evaluate(p)
    assert r.value("tci") == pytest.approx(1_100_000)
    assert r.capex.depreciable_base == pytest.approx(1_000_000)
    # cash timing: 50 000 paid with construction at EOY 1, refunded one year later (EOY 2)
    t = r.table
    assert t.vat_paid_recoverable.iloc[1] == pytest.approx(50_000)
    assert t.vat_refund.iloc[2] == pytest.approx(50_000)
    assert r.value("npv") == pytest.approx(evaluate(base_project()).value("npv")
                                           + (-50_000 + 50_000 / 1.1) / 1.1)


def test_vat_timing_switch_and_zero_lag():
    p = base_project()
    p.tax.vat_rate = 0.05
    p.tax.vat_refund_lag_years = 0
    assert evaluate(p).value("npv") == pytest.approx(evaluate(base_project()).value("npv"))


def test_non_recoverable_vat_capitalised():
    p = base_project()
    p.tax.vat_rate = 0.05
    p.tax.vat_recoverable_share = 0.0
    r = evaluate(p)
    assert r.capex.vat_non_recoverable == pytest.approx(50_000)
    assert r.capex.depreciable_base == pytest.approx(1_050_000)
    assert r.value("tci") == pytest.approx(1_150_000)


def test_output_vat_not_revenue():
    p = base_project()
    p.tax.vat_rate = 0.05
    assert evaluate(p).value("revenue") == pytest.approx(1_000_000)


def test_non_recoverable_vat_on_opex():
    p = base_project()
    p.tax.vat_rate = 0.05
    p.opex.vat_recoverable_on_opex = False
    assert evaluate(p).value("opex_variable") == pytest.approx(210_000)


# ---------------------------------------------------------------- financing
def full_project() -> Project:
    p = base_project()
    p.tax.cit_rate = 0.15
    p.tax.vat_rate = 0.05
    p.tax.loss_carryforward_years = 5
    p.financing.debt_share = 0.6
    p.financing.interest_rate = 0.07
    p.financing.tenor_years = 8
    p.financing.grace_years = 1
    p.financing.cost_of_equity = 0.14
    return p


def test_annuity_matches_numpy_financial():
    s = loan_schedule(660_000, 0.07, 8, 1, 10)
    pmt = -npf.pmt(0.07, 7, 660_000)
    assert s["interest"][0] == pytest.approx(0.07 * 660_000)
    assert s["principal"][0] == 0
    assert (s["interest"] + s["principal"])[1:8] == pytest.approx([pmt] * 7)
    assert s["principal"].sum() == pytest.approx(660_000)
    assert s["closing"][-1] == pytest.approx(0, abs=1e-6)


def test_equal_principal():
    s = loan_schedule(1000, 0.1, 4, 0, 5, "equal_principal")
    assert s["principal"][:4] == pytest.approx([250] * 4)
    assert s["interest"][:4] == pytest.approx([100, 75, 50, 25])


def test_principal_not_expense_and_equity_cf_reconciles():
    p = full_project()
    r = evaluate(p)
    t = r.table
    # net profit = EBT − tax; principal never appears in EBT
    assert (t.ebt - (t.ebit - t.interest)).abs().max() < 1e-6
    rec = (t.project_cash_flow + t.tax_unlevered - t.corporate_tax - t.interest
           - t.principal_repayment + t.debt_drawdown - t.interest_during_construction)
    assert np.allclose(rec, t.equity_cash_flow)
    assert t.debt_drawdown.sum() == pytest.approx(t.principal_repayment.sum())


def test_project_cf_independent_of_financing():
    a = evaluate(base_project())
    p = full_project()
    p.tax.cit_rate = 0.0
    p.tax.vat_rate = 0.0
    b = evaluate(p)
    assert b.value("npv") == pytest.approx(a.value("npv"))   # debt changes equity CF only


def test_zero_debt_equity_equals_project():
    p = base_project()
    p.financing.cost_of_equity = R
    r = evaluate(p)
    assert np.allclose(r.table.project_cash_flow, r.table.equity_cash_flow)


def test_multi_year_construction_and_idc():
    p = full_project()
    p.spec.construction_years = 2
    p.capex.construction_profile = [0.4, 0.6]
    r = evaluate(p)
    t = r.table
    assert list(t.year[:3]) == [0, 1, 2]
    assert list(t.phase[:3]) == ["Project start", "Construction", "Construction"]
    assert t.fixed_capital_spend[:3].sum() == pytest.approx(r.capex.fixed_capital)
    assert t.interest_during_construction.iloc[2] == pytest.approx(
        0.07 * 0.4 * 0.6 * r.value("tci"))


# ---------------------------------------------------------------- working capital, ramp-up
def test_working_capital_recovered_and_ramp():
    p = base_project()
    p.spec.ramp_up = [0.5, 0.75]
    r = evaluate(p)
    w = r.table.working_capital_change
    assert w.sum() == pytest.approx(0, abs=1e-6)
    assert w.iloc[1] == pytest.approx(50_000)      # EOY 1 = start-up (construction_years = 1)
    assert w.iloc[2] == pytest.approx(25_000)
    assert r.steady_year == 3


def test_wc_months_of_opex():
    p = base_project()
    p.capex.wc_method = "months_cash_opex"
    p.capex.wc_value = 2
    assert evaluate(p).capex.working_capital == pytest.approx(300_000 * 2 / 12)


# ---------------------------------------------------------------- IRR edge cases
def test_irr_no_sign_change():
    res = irr([100, 50, 50], [0, 1, 2])
    assert res.value is None and res.status == "none"


def test_irr_multiple_roots():
    # −100 + 230/(1+r) − 132/(1+r)^2 = 0 -> r = 10 % and 20 %
    res = irr([-100, 230, -132], [0, 1, 2])
    assert res.status == "multiple"
    assert res.roots == pytest.approx([0.10, 0.20], abs=1e-9)
    assert res.value is None


def test_irr_never_positive_npv():
    res = irr([-100, 10, 10], [0, 1, 2])   # total return negative but IRR exists below 0
    assert res.value == pytest.approx(npf.irr([-100, 10, 10]), abs=1e-9)


def test_payback_never():
    assert payback([-100, 10, 10], [0, 1, 2]) is None


def test_npv_function():
    assert npv(0.1, [-100, 110], [0, 1]) == pytest.approx(0)
    with pytest.raises(ValueError):
        npv(-1.0, [1], [0])


# ---------------------------------------------------------------- edge cases and validation
def test_zero_production():
    p = base_project()
    p.spec.capacity_value = 0
    r = evaluate(p)
    assert r.value("unit_cost") is None
    assert r.value("msp") is None
    assert r.value("npv") < 0
    assert any("MSP" in w for w in r.warnings)


def test_negative_cash_flows_project():
    p = base_project()
    p.revenue.price = 20       # below unit cash cost
    p.tax.cit_rate = 0.15
    p.tax.loss_carryforward_years = 5
    r = evaluate(p)
    assert r.value("npv") < 0
    assert r.value("payback") is None
    assert r.irr_project.status == "none"
    assert r.table.corporate_tax.sum() == 0


def test_unknown_price_still_gives_msp():
    p = base_project()
    p.revenue.price = None
    r = evaluate(p)
    assert r.value("npv") is None and r.value("msp") > 0


def test_missing_inputs_reported_together():
    p = Project()
    with pytest.raises(InputError) as exc:
        evaluate(p)
    msg = str(exc.value)
    for word in ["capacity", "discount rate", "income tax", "VAT"]:
        assert word.lower() in msg.lower()


@pytest.mark.parametrize("field,value", [("utilization", 1.2), ("utilization", -0.1),
                                         ("hours_per_day", 30), ("lifetime_years", 0),
                                         ("saleable_yield", 0), ("capacity_unit", "t/week")])
def test_invalid_spec_rejected(field, value):
    p = base_project()
    setattr(p.spec, field, value)
    with pytest.raises(InputError):
        evaluate(p)


def test_tenor_longer_than_life_rejected():
    p = full_project()
    p.financing.tenor_years = 15
    with pytest.raises(InputError):
        evaluate(p)


def test_json_round_trip_gives_identical_results():
    p = full_project()
    p.revenue.byproducts = [ByProduct("Steam", 1, "t", 2)]
    q = Project.from_json(p.to_json())
    assert evaluate(q).summary() == evaluate(p).summary()


def test_results_finite():
    r = evaluate(full_project())
    for k, v in r.summary().items():
        assert v is None or math.isfinite(v), k
