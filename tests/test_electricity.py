"""Oman 2026 bulk supply tariffs and the CRT estimate."""
import glob

import pytest

from ofa.data import electricity as elec
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.storage.projects import load


def test_mis_continuous_average_by_hand():
    # 24 h: 16 off-peak, 5 night-peak, 3 day-peak hours (weekday 5/7, weekend 2/7)
    mayjul = (16 * 19 + 5 * 45 + 3 * (5 / 7 * 35 + 2 / 7 * 32)) / 24
    augsep = (16 * 15 + 5 * 27 + 3 * (5 / 7 * 18 + 2 / 7 * 17)) / 24
    days = elec.MONTH_DAYS
    tot = (12 * sum(days[0:3]) + 13 * days[3] + mayjul * sum(days[4:7]) + augsep * sum(days[7:9])
           + 13 * days[9] + 12 * sum(days[10:12])) / 365
    p = elec.profile("MIS", "continuous")
    assert p.annual_ro_mwh == pytest.approx(tot, rel=1e-9)
    assert p.summer_months == ["May", "Jun", "Jul", "Aug", "Sep"]


def test_day_shift_avoids_night_peak():
    # 07:00-15:00 includes 13:00-14:59 day-peak but no night-peak hours
    p = elec.profile("MIS", "day_shift")
    may = p.monthly[4]["rate"]
    assert may == pytest.approx((6 * 19 + 2 * (5 / 7 * 35 + 2 / 7 * 32)) / 8)


def test_location_systems():
    assert elec.system_for("raysut_ic")[0] == "DPS" and elec.system_for("sezad_duqm")[0] == "MIS"


def test_crt_needs_user_input_and_estimate_is_labelled():
    reg = Registry(":memory:")
    p = load(glob.glob("samples/case_d_*.json")[0])
    p.user_values.pop("elec_cost_reflective")
    i = next(i for i, m in enumerate(p.opex.materials) if m.category == "Electricity")
    q, _ = apply_location(p, reg, "sohar_ic")
    # bulk tariff alone is never used as the CRT: the initial estimate is the higher of it and 25 baisa/kWh
    assert q.opex.materials[i].price == pytest.approx(0.025)
    assert q.provenance[f"opex.materials[{i}].price"] == "estimate:crt_initial"
    p.user_values["elec_crt_network_charge"] = 0.010
    q, rep = apply_location(p, reg, "sohar_ic")
    assert q.opex.materials[i].price == pytest.approx(elec.profile("MIS").annual_omr_kwh + 0.010)
    assert q.provenance[f"opex.materials[{i}].price"] == "estimate:crt_bst_plus_network"
    p.user_values["elec_cost_reflective"] = 0.031          # the user's own CRT wins
    q, _ = apply_location(p, reg, "sohar_ic")
    assert q.opex.materials[i].price == 0.031
