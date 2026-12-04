import pytest

from ofa.units import (OperatingSchedule, UnitError, annual_to_rate, convert_amount,
                       rate_to_annual)

S = OperatingSchedule(hours_per_day=24, days_per_year=330)


def test_tonnes_per_year_passthrough():
    assert rate_to_annual(50_000, "t/year", S) == (50_000, "t")


def test_tonnes_per_day_uses_operating_days():
    annual, unit = rate_to_annual(100, "t/day", S)
    assert unit == "t" and annual == pytest.approx(33_000)


def test_kg_per_day_to_tonnes():
    annual, unit = rate_to_annual(2_000, "kg/day", S)
    assert unit == "t" and annual == pytest.approx(660.0)


def test_per_hour_uses_hours_and_days():
    s16 = OperatingSchedule(hours_per_day=16, days_per_year=300)
    annual, _ = rate_to_annual(2, "t/h", s16)
    assert annual == pytest.approx(2 * 16 * 300)


def test_volume_and_count_rates():
    assert rate_to_annual(500, "m3/day", S) == (pytest.approx(165_000), "m3")
    assert rate_to_annual(1e6, "units/year", S) == (1e6, "unit")


def test_round_trip():
    for u in ["t/day", "kg/day", "kg/h", "m3/day", "units/day", "t/year"]:
        annual, _ = rate_to_annual(123.4, u, S)
        assert annual_to_rate(annual, u, S) == pytest.approx(123.4)


def test_mass_volume_needs_density():
    with pytest.raises(UnitError):
        convert_amount(1, "m3", "t")
    assert convert_amount(1, "m3", "t", density_kg_m3=1000) == pytest.approx(1.0)
    assert convert_amount(2, "t", "m3", density_kg_m3=800) == pytest.approx(2.5)


@pytest.mark.parametrize("bad", ["t", "t/week", "furlongs/year", "kWh/fortnight"])
def test_invalid_units_rejected(bad):
    with pytest.raises(UnitError):
        rate_to_annual(1, bad, S)


def test_incompatible_dimensions_rejected():
    with pytest.raises(UnitError):
        convert_amount(1, "kg", "units")


@pytest.mark.parametrize("bad", [-5, float("nan"), float("inf"), None, "abc"])
def test_invalid_values_rejected(bad):
    with pytest.raises(UnitError):
        rate_to_annual(bad, "t/year", S)


def test_zero_capacity_allowed():
    assert rate_to_annual(0, "t/year", S)[0] == 0


@pytest.mark.parametrize("h,d", [(0, 300), (25, 300), (24, 0), (24, 400)])
def test_invalid_schedule(h, d):
    with pytest.raises(UnitError):
        OperatingSchedule(hours_per_day=h, days_per_year=d)
