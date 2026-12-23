"""Equipment cost correlations: hand checks against the published formulas (Seider et al. 2017, ch. 16)."""
import math

import pytest

from ofa.costing import cepci
from ofa.costing.correlations import (CORRELATIONS, DELIVERY_FACTOR, QUOTE_ONLY_KINDS, catalogue,
                                      estimate)


def test_every_correlation_runs_with_defaults_and_names_its_source():
    assert len(CORRELATIONS) >= 25
    for cid, c in CORRELATIONS.items():
        e = estimate(cid, {})
        if c.basis == "factor":                         # utilities and buildings: their cost is inside the plant factors
            assert e.usd == 0 and "factors" in c.source
            continue
        assert e.usd > 0 and e.delivered_usd == pytest.approx(e.usd * DELIVERY_FACTOR)
        assert c.source and c.where, cid
        assert e.target_ce == cepci.DEFAULT_TARGET


def test_fixed_head_heat_exchanger_by_hand():
    A = 100 * 10.7639                                   # 100 m² in ft²
    base = math.exp(11.4185 - 0.9228 * math.log(A) + 0.09861 * math.log(A) ** 2)
    e = estimate("hx_fixed_head", {"area": 100}, target_ce=567)
    assert e.base_usd == pytest.approx(base, rel=1e-4)
    assert e.usd == pytest.approx(base, rel=1e-4)       # same index -> no escalation


def test_cepci_escalation_is_a_ratio_of_indices():
    e = estimate("hx_fixed_head", {"area": 100}, target_ce=797.9)
    assert e.usd == pytest.approx(e.base_usd * 797.9 / 567, rel=1e-9)
    assert cepci.CEPCI[2023] == 797.9 and cepci.LATEST_YEAR == 2023


def test_storage_tank_power_law_by_hand():
    gal = 500 * 264.172
    e = estimate("tank_cone_roof", {"volume": 500}, target_ce=567)
    assert e.base_usd == pytest.approx(265 * gal ** 0.513, rel=1e-4)


def test_pump_size_factor_and_proration_below_400():
    e = estimate("pump_centrifugal", {"flow": 50, "head": 40}, target_ce=567)
    S = 50 * 4.40287 * (40 * 3.28084) ** 0.5
    assert e.size_value == pytest.approx(S, rel=1e-3)
    assert e.base_usd == pytest.approx(math.exp(12.1656 - 1.1448 * math.log(S) + 0.0862 * math.log(S) ** 2), rel=1e-3)
    small = estimate("pump_centrifugal", {"flow": 2, "head": 10}, target_ce=567)
    c400 = math.exp(12.1656 - 1.1448 * math.log(400) + 0.0862 * math.log(400) ** 2)
    assert small.base_usd == pytest.approx(c400 * small.size_value / 400, rel=1e-6)


def test_vessel_weight_uses_minimum_wall_at_low_pressure():
    e = estimate("vessel_vertical", {"diameter": 2.0, "height": 6.0, "pressure": 0.0}, target_ce=567)
    D, L = 2 * 3.28084, 6 * 3.28084
    ts = max(30 * D * 12 / (2 * 15000 * 0.85 - 1.2 * 30) + 0.125, 0.03125 * D + 0.125)
    W = math.pi * (D * 12 + ts) * (L * 12 + 0.8 * D * 12) * ts * 0.284
    assert e.size_value == pytest.approx(W, rel=1e-6)
    shell = math.exp(7.1390 + 0.18255 * math.log(W) + 0.02297 * math.log(W) ** 2)
    assert e.base_usd == pytest.approx(shell + 410 * D ** 0.7396 * L ** 0.70684, rel=1e-6)


def test_higher_pressure_means_heavier_and_dearer_vessel():
    lo = estimate("vessel_vertical", {"diameter": 2, "height": 6, "pressure": 2})
    hi = estimate("vessel_vertical", {"diameter": 2, "height": 6, "pressure": 40})
    assert hi.size_value > lo.size_value and hi.usd > lo.usd


def test_reactor_adds_agitator_cost():
    v = estimate("vessel_vertical", {"diameter": 2.5, "height": 4, "pressure": 5}, target_ce=567)
    r = estimate("reactor_agitated", {"diameter": 2.5, "height": 4, "pressure": 5, "agitator_kw": 30}, target_ce=567)
    assert r.base_usd - v.base_usd == pytest.approx(4105 * (30 / 0.7457) ** 0.57, rel=1e-4)


def test_column_trays_use_number_factor_and_ce_500_basis():
    c = CORRELATIONS["column_trayed"]
    assert c.base_ce == 500
    a = estimate("column_trayed", {"diameter": 1.5, "height": 20, "pressure": 2, "trays": 0}, target_ce=500)
    b = estimate("column_trayed", {"diameter": 1.5, "height": 20, "pressure": 2, "trays": 30}, target_ce=500)
    assert b.base_usd - a.base_usd == pytest.approx(30 * 1.0 * 412.6985 * math.exp(0.1482 * 1.5 * 3.28084), rel=1e-6)


def test_out_of_range_sizes_are_flagged_not_hidden():
    e = estimate("compressor_screw", {"power": 2000})          # 2,682 hp > 750 hp
    assert not e.in_range and "above" in e.warnings[0]
    e = estimate("hx_fixed_head", {"area": 5})                 # 54 ft² < 150 ft²
    assert not e.in_range and "below" in e.warnings[0]


def test_invalid_sizes_raise():
    with pytest.raises(ValueError):
        estimate("hx_fixed_head", {"area": 0})
    with pytest.raises(ValueError):
        estimate("tank_cone_roof", {"volume": -5})


def test_catalogue_lists_every_correlation_and_quote_only_kinds_are_separate():
    rows = catalogue()
    assert {r["id"] for r in rows} == {c.id for c in CORRELATIONS.values() if c.basis != "factor"}
    assert all(r["Source"] for r in rows)
    kinds = {c.kind for c in CORRELATIONS.values()}
    assert not (set(QUOTE_ONLY_KINDS) & kinds)
