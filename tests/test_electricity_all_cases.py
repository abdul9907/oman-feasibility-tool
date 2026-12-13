"""Electricity tariff for every operating pattern, consumption size, unit and location."""
import pytest

from ofa.data import electricity as el
from ofa.data.apply import CRT_THRESHOLD_KWH, annual_electricity_kwh, apply_location, unit_factor
from ofa.data.registry import Registry
from ofa.defaults import new_project
from ofa.models import MaterialLine


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


@pytest.mark.parametrize("h", [1, 4, 8, 10, 12, 16, 18, 20, 22, 24])
def test_every_hours_per_day_prices_exactly_those_hours(h):
    pat = el.pattern_for_hours(h)
    hrs = el.pattern_hours(pat)
    assert len(hrs) == h and len(set(hrs)) == h
    prof = el.profile("MIS", pat)
    assert 12 <= prof.annual_ro_mwh <= 45
    assert el.pattern_label(pat)


def test_named_patterns_unchanged_and_windows_wrap_midnight():
    assert el.pattern_for_hours(24) == "continuous" and el.pattern_for_hours(16) == "two_shift"
    assert el.pattern_for_hours(8) == "day_shift"
    assert el.pattern_hours(el.pattern_for_hours(20)) == [(6 + k) % 24 for k in range(20)]
    assert el.pattern_label("window_22_4") == "4 h/day, 22:00-02:00"


def test_night_hours_cost_more_than_morning_hours_in_summer_on_mis():
    night = el.profile("MIS", "window_22_4").annual_ro_mwh      # 22:00-01:59: night peak in summer
    morning = el.profile("MIS", "window_04_4").annual_ro_mwh    # 04:00-07:59: off-peak all year
    assert night > morning


def _plant(kwh_per_t, t_per_day, unit="kWh", loc="sohar_ic"):
    p = new_project("t")
    p.spec.capacity_value, p.spec.capacity_unit = t_per_day, "t/day"
    p.spec.hours_per_day, p.spec.days_per_year, p.spec.utilization = 24, 330, 1.0
    p.opex.materials = [MaterialLine("Power", kwh_per_t, unit, 0.0, category="Electricity")]
    p.spec.location_id = loc
    return p


def test_small_consumer_uses_flat_tariff_and_large_consumer_needs_crt(reg):
    small = _plant(1.0, 0.2)                     # 66 MWh/yr
    assert annual_electricity_kwh(small) <= CRT_THRESHOLD_KWH
    q, rep = apply_location(small, reg, "sohar_ic")
    assert q.opex.materials[0].price == pytest.approx(0.025)
    big = _plant(100, 100)
    q, rep = apply_location(big, reg, "sohar_ic")
    assert q.provenance["opex.materials[0].price"] == "estimate:crt_initial"   # CRT not in the database
    big.user_values["elec_crt_network_charge"] = 0.010
    q, rep = apply_location(big, reg, "sohar_ic")
    assert q.provenance["opex.materials[0].price"] == "estimate:crt_bst_plus_network"
    assert q.opex.materials[0].price == pytest.approx(0.01675 + 0.010, abs=2e-4)


def test_mwh_lines_are_converted_not_mispriced(reg):
    a = _plant(100, 100)
    b = _plant(0.1, 100, unit="MWh")
    for p in (a, b):
        p.user_values["elec_cost_reflective"] = 0.030
    assert annual_electricity_kwh(a) == pytest.approx(annual_electricity_kwh(b))
    qa, _ = apply_location(a, reg, "sohar_ic")
    qb, _ = apply_location(b, reg, "sohar_ic")
    assert qb.opex.materials[0].price == pytest.approx(qa.opex.materials[0].price * 1000)
    bad = _plant(100, 100, unit="horsepower")
    bad.user_values["elec_cost_reflective"] = 0.030
    q, rep = apply_location(bad, reg, "sohar_ic")
    assert q.opex.materials[0].price is None and any("unit" in r["item"] for r in rep)


def test_gas_in_gj_is_converted(reg):
    p = _plant(0, 100)
    p.opex.materials = [MaterialLine("Gas", 1.0, "GJ", 0.0, category="Natural gas")]
    p.user_values["natural_gas_industrial"] = 3.0
    q, _ = apply_location(p, reg, "sohar_ic")
    assert q.opex.materials[0].price == pytest.approx(3.0 * q.fx_rates["USD"] * 0.947817)
    assert unit_factor("Water", "m3") == 1.0


@pytest.mark.parametrize("loc", list(el.LOCATION_SYSTEM) + [None, "unknown_zone"])
def test_every_location_has_a_system(loc):
    est = el.crt_estimate(loc, 18, 0.01)
    assert est["system"] in ("MIS", "DPS") and est["crt_omr_kwh"] > 0.01
