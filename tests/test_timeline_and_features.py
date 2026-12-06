"""EOY timeline, cash-flow statement, lump-sum CAPEX, feasibility gap, make-vs-trade, template upload."""
import numpy as np
import pytest

from ofa.analysis import gap, trading
from ofa.data.apply import apply_location
from ofa.data.guidance import HOW_TO_OBTAIN
from ofa.data.registry import Registry
from ofa.engine import evaluate
from ofa.engine.indicators import payback, payback_eoy
from ofa.reporting.cashflow_statement import COMPONENTS, long_table, statement
from ofa.storage.projects import list_samples, load
from ofa.storage.template import build_template, read_template
from validation.textbook_example_5_1 import build_project

SAMPLES = [s["path"] for s in list_samples()]


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem[:6])
def test_components_add_up_to_project_cash_flow(path):
    r = evaluate(load(path))
    total = sum(f(r.table) for _, f, _ in COMPONENTS)
    assert np.allclose(total, r.table.project_cash_flow, atol=1e-6)
    assert long_table(r.table).EOY.tolist() == list(range(len(r.table)))
    assert statement(r.table).shape[1] == len(r.table)


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem[:6])
def test_timeline_phases(path):
    p = load(path)
    t = evaluate(p).table
    c, N = p.spec.construction_years, p.spec.lifetime_years
    assert t.year.iloc[0] == 0 and t.year.iloc[-1] == c + N
    assert (t.phase.iloc[1:c + 1] == "Construction").all()
    assert t.fixed_capital_spend.iloc[c + 1:].abs().sum() == 0        # no capital spent after start-up
    assert t.operating_year.iloc[c + 1] == 1 and t.revenue.iloc[:c + 1].sum() == 0
    assert t.working_capital_recovery.iloc[-1] > 0


def test_zero_construction_years_invests_at_eoy0():
    r = evaluate(build_project())
    assert r.table.phase.iloc[0] == "Investment"
    assert r.table.fixed_capital_spend.iloc[0] == pytest.approx(25_000)


def test_payback_helpers():
    cf, yrs = [0, -100, 30, 50, 50], [0, 1, 2, 3, 4]
    assert payback(cf, yrs, start=1) == pytest.approx(2 + 20 / 50)    # EOY 3.4 = 2.4 yr after start-up
    assert payback_eoy(cf, yrs) == 4                                     # recovered at EOY 4
    assert payback_eoy([-10, 5], [0, 1]) is None


def test_gap_selling_price_matches_msp():
    p = load(SAMPLES[1])
    r = evaluate(p)
    x = gap.required_change(p, "selling_price")["change"]
    assert p.revenue.price * (1 + x) == pytest.approx(r.value("msp"), rel=1e-4)


def test_gap_capex_change_gives_zero_npv():
    p = load(SAMPLES[0])
    x = gap.required_change(p, "capex")["change"]
    assert evaluate(gap.apply_lever(p, "capex", x), compute_msp=False).value("npv") == pytest.approx(0, abs=1)


def test_trading_parity_price_equalises_npv():
    p = load(SAMPLES[0])
    ti = trading.TradingInputs(purchase_price=40, handling_per_unit=5, fixed_costs=300_000,
                               investment=1_000_000)
    out = trading.compare(p, ti)
    ti.purchase_price = out["parity_purchase_price"]
    out2 = trading.compare(p, ti)
    assert out2["trade"]["NPV (OMR)"] == pytest.approx(out2["make"]["NPV (OMR)"], rel=1e-6)


def test_trading_hand_calculation_no_tax():
    p = build_project()                                  # 1,000 units/yr at 8.00, 5 years, 20 %
    ti = trading.TradingInputs(purchase_price=5.0, dutiable=False, inventory_months=0)
    out = trading.compare(p, ti)
    # trading profit 3.00/unit × 1,000 = 3,000/yr for 5 years, no investment
    af = (1 - 1.2 ** -5) / 0.2
    assert out["trade"]["NPV (OMR)"] == pytest.approx(3000 * af)


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem[:6])
def test_template_round_trip_reproduces_results(path):
    reg = Registry()
    p = load(path)
    q, problems, _ = read_template(build_template(p, reg.locations()))
    assert problems == []
    a, _ = apply_location(p, reg, p.spec.location_id)
    b, _ = apply_location(q, reg, q.spec.location_id)
    assert evaluate(b).value("npv") == pytest.approx(evaluate(a).value("npv"))


def test_blank_template_lists_required_inputs():
    _, problems, _ = read_template(build_template(None, []))
    assert any("Production capacity" in x for x in problems)
    assert any("discount rate" in x for x in problems)


def test_every_parameter_has_how_to_obtain_guidance():
    ids = {p["id"] for p in Registry().parameters()}
    assert ids <= set(HOW_TO_OBTAIN)
