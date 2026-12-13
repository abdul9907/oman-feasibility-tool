import json

import pytest

from ofa.data.apply import apply_location
from ofa.data.registry import SEED, DataIntegrityError, Registry, check_integrity
from ofa.engine import evaluate
from ofa.models import EquipmentItem, InputError, MaterialLine, Project


@pytest.fixture()
def reg():
    return Registry(":memory:")


def test_seed_integrity_every_row():
    data = json.loads(SEED.read_text(encoding="utf-8"))
    ids = [p["id"] for p in data["parameters"]]
    assert len(ids) == len(set(ids))
    for p in data["parameters"]:
        check_integrity(p)
        if p["status"] != "unavailable":
            assert p["source_url"].startswith("https://"), p["id"]
            assert p["date_retrieved"], p["id"]
    for loc in data["locations"]:
        for inc in loc["incentives"]:
            assert inc["source_url"].startswith("https://") and inc["conditions"]


def test_required_locations_present(reg):
    names = " ".join(l["name"] for l in reg.locations())
    for place in ["Sohar", "Duqm", "Salalah", "Muscat"]:
        assert place in names


def test_verified_requires_source(reg):
    with pytest.raises(DataIntegrityError):
        reg.update("cit_standard_rate", {"source_url": ""})


def test_unavailable_cannot_have_value(reg):
    with pytest.raises(DataIntegrityError):
        reg.update("natural_gas_industrial", {"value": 3.0})


def test_update_logged_and_dated(reg):
    reg.update("water_commercial", {"value": 1.4}, note="new tariff")
    assert reg.get("water_commercial")["value"] == 1.4
    log = reg.change_log()
    assert log[0]["param_id"] == "water_commercial" and log[0]["note"] == "new tariff"


def test_export_roundtrip(reg, tmp_path):
    f = tmp_path / "x.json"
    f.write_text(reg.export_json(), encoding="utf-8")
    r2 = Registry(":memory:", seed=f)
    assert len(r2.parameters()) == len(reg.parameters())


def _project():
    p = Project()
    p.spec.capacity_value = 1000
    p.spec.capacity_unit = "t/year"
    p.spec.utilization = 1.0
    p.capex.equipment = [EquipmentItem("Mixer", 100_000, imported=True)]
    p.opex.materials = [MaterialLine("Power", 50, "kWh", 0, category="Electricity"),
                        MaterialLine("Water", 2, "m3", 0, category="Water")]
    p.opex.land_area_m2 = 5000
    p.revenue.price = 300
    p.financing.discount_rate = 0.1
    return p


def test_apply_location_fills_national_and_local(reg):
    p, report = apply_location(_project(), reg, "sezad_duqm")
    assert p.tax.cit_rate == pytest.approx(0.15)
    assert p.tax.vat_rate == pytest.approx(0.05)
    assert p.tax.customs_duty_rate == pytest.approx(0.05)
    assert p.opex.land_rent_omr_m2_yr == pytest.approx(0.5)
    assert p.opex.materials[0].price == pytest.approx(0.025)   # 50 MWh/yr < 100 MWh
    assert p.opex.materials[1].price == pytest.approx(1.32)
    assert p.tax.tax_holiday_years == 0                        # not claimed
    assert any("not applied" in r["status"] for r in report)
    evaluate(p)


def test_incentive_only_when_claimed(reg):
    p = _project()
    p.incentives_claimed = {"sezad_duqm": ["tax_holiday", "customs"]}
    q, _ = apply_location(p, reg, "sezad_duqm")
    assert q.tax.tax_holiday_years == 20       # capped at project lifetime
    assert q.tax.customs_duty_rate == 0
    r_claimed, r_not = evaluate(q), evaluate(apply_location(_project(), reg, "sezad_duqm")[0])
    assert r_claimed.value("revenue") == r_not.value("revenue")   # incentive is not revenue
    assert r_claimed.value("npv") > r_not.value("npv")


def test_unavailable_land_rent_blocks_until_user_supplies(reg):
    p, _ = apply_location(_project(), reg, "sohar_fz")
    assert p.opex.land_rent_omr_m2_yr is None
    with pytest.raises(InputError):
        evaluate(p)
    q = _project()
    q.user_values["land_sohar_fz"] = 2.0
    q, rep = apply_location(q, reg, "sohar_fz")
    assert q.opex.land_rent_omr_m2_yr == 2.0
    assert any(r["status"] == "User-supplied" for r in rep)


def test_large_consumer_needs_crt(reg):
    p = _project()
    p.opex.materials[0].specific_consumption = 500        # 500 MWh/yr > 100 MWh
    q, _ = apply_location(p, reg, "sezad_duqm")
    assert q.opex.materials[0].price == pytest.approx(0.025)   # CRT unavailable: labelled initial estimate
    assert q.provenance["opex.materials[0].price"] == "estimate:crt_initial"
    p.user_values["elec_cost_reflective"] = 0.03
    q, _ = apply_location(p, reg, "sezad_duqm")
    assert q.opex.materials[0].price == 0.03


def test_user_supplied_input_not_overwritten(reg):
    p = _project()
    p.tax.cit_rate = 0.03
    p.provenance["tax.cit_rate"] = "user_supplied"
    q, _ = apply_location(p, reg, "sohar_ic")
    assert q.tax.cit_rate == 0.03


def test_import_json_roundtrip_and_rejects_bad_records():
    import json

    from ofa.data.registry import DataIntegrityError, Registry
    a = Registry(":memory:")
    text = a.export_json()
    b = Registry(":memory:")
    assert b.import_json(text) == len(a.parameters())
    bad = json.loads(text)
    unav = next(p for p in bad["parameters"] if p["status"] == "unavailable")
    unav["value"] = 0.05  # an 'unavailable' record may not carry a guessed value
    before = b.parameters()
    with pytest.raises(DataIntegrityError):
        b.import_json(json.dumps(bad))
    assert b.parameters() == before  # nothing changed
