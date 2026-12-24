"""Samples C and D, the alternatives analysis and the six-tenths rule guards."""
import glob
import math

import pytest

from ofa.analysis import alternatives as alt
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.engine import evaluate
from ofa.engine.validation import validate
from ofa.models import EquipmentItem, Project
from ofa.storage.projects import load
from ofa.wizard import project_from_answers
from samples.build_samples import case_c_integrated_hydrated_lime, case_d_hydration_plant
from samples.wizard_answers import CASE_D_ANSWERS, POST_WIZARD_EDITS


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


def _saved(prefix):
    return load(glob.glob(f"samples/{prefix}_*.json")[0])


def _prep(reg):
    return lambda x: apply_location(x, reg, x.spec.location_id)[0]


def test_case_c_is_infeasible_and_an_alternative_is_feasible(reg):
    p = _saved("case_c")
    r = evaluate(p)
    assert r.value("npv") < 0 and r.value("msp") > p.revenue.price
    df = alt.compare(p, _prep(reg))
    assert len(df) == 1 + len(p.alternatives) == 6
    assert not df.Error.astype(bool).any()
    best = df.sort_values("NPV (OMR)", ascending=False).iloc[0]
    assert best["NPV (OMR)"] > 0 and not best.Option.startswith("Base")
    kinds = {a["kind"] for a in p.alternatives}
    assert kinds == {"variant", "trading"}


def test_saved_samples_match_the_builders(reg):
    for prefix, builder in [("case_c", case_c_integrated_hydrated_lime), ("case_d", case_d_hydration_plant)]:
        saved, fresh = evaluate(_saved(prefix)), evaluate(builder(reg))
        assert saved.value("npv") == pytest.approx(fresh.value("npv"), rel=1e-9)


def test_case_d_is_feasible_and_equals_the_wizard_answers(reg):
    d = _saved("case_d")
    r = evaluate(d)
    assert r.value("npv") > 0 and r.value("irr") > d.financing.discount_rate
    # rebuild from the wizard answers + documented post-wizard edits, exactly as the app does
    w = project_from_answers(CASE_D_ANSWERS)
    w.opex.logistics_per_unit = POST_WIZARD_EDITS["opex.logistics_per_unit"]
    w.user_values["elec_cost_reflective"] = POST_WIZARD_EDITS["user_values.elec_cost_reflective"]
    w, _ = apply_location(w, reg, w.spec.location_id)
    assert evaluate(w).value("npv") == pytest.approx(r.value("npv"), rel=1e-9)
    assert d.spec.capacity_value == CASE_D_ANSWERS["capacity"]
    assert [e.cost for e in d.capex.equipment] == [e["cost"] for e in CASE_D_ANSWERS["equipment"]]


def test_stoichiometry_of_hydrated_lime():
    d = _saved("case_d")
    assert d.opex.materials[0].specific_consumption == pytest.approx(56.08 / 74.09 / 0.92, abs=1e-4)
    c = _saved("case_c")
    assert c.opex.materials[0].specific_consumption == pytest.approx(100.09 / 74.09 / 0.95, abs=1e-4)


def test_capacity_variant_scales_equipment_with_six_tenths_and_materials_linearly(reg):
    p = _saved("case_d")
    v = Project.from_dict(alt.capacity_variant(p, 2.0)["project"])
    rp, rv = evaluate(p), evaluate(v)
    assert rv.capex.pec == pytest.approx(rp.capex.pec * 2 ** 0.6, rel=1e-6)
    # raw material cost per tonne is unchanged (linear in output), never scaled by 0.6
    assert rv.unit_cost["Raw materials"] == pytest.approx(rp.unit_cost["Raw materials"], rel=1e-9)
    assert [m.specific_consumption for m in v.opex.materials] == [m.specific_consumption for m in p.opex.materials]


def test_six_tenths_range_warnings():
    p = _saved("case_d")
    p.capex.equipment[0].ref_capacity = 1000.0          # 82 500 t/yr vs 1 000 t/yr: far outside 10x
    p.capex.equipment[1].ref_capacity = 82_500.0
    p.capex.equipment[1].scaling_exponent = 1.5
    msgs = " ".join(m for lst in validate(p) for m in (lst if isinstance(lst, list) else [lst]))
    assert "10" in msgs and "exponent" in msgs.lower()


def test_location_variant_refreshes_database_values(reg):
    p = _saved("case_c")
    v = Project.from_dict(alt.location_variant(p, "sezad_duqm", "SEZAD Duqm")["project"])
    v = apply_location(v, reg, v.spec.location_id)[0]
    assert v.spec.location_id == "sezad_duqm"
    assert v.provenance["opex.land_rent_omr_m2_yr"].startswith("sourced:land_sezad")


def test_user_value_tag_is_refreshed_when_changed(reg):
    p = _saved("case_d")
    i = next(i for i, m in enumerate(p.opex.materials) if m.category == "Electricity")
    p.user_values["elec_cost_reflective"] = 0.040
    q, _ = apply_location(p, reg, p.spec.location_id)
    assert q.opex.materials[i].price == 0.040
    assert q.provenance[f"opex.materials[{i}].price"] == "user_value:elec_cost_reflective"


def test_diagnosis_is_numeric_and_explains_capital_intensity():
    p = _saved("case_c")
    lines = alt.diagnose(p, evaluate(p))
    text = " ".join(lines)
    assert "Capital recovery" in text and "Minimum selling price" in text
    crf = 0.10 * 1.1 ** 20 / (1.1 ** 20 - 1)
    r = evaluate(p)
    q = r.table[r.table.operating_year == r.steady_year].iloc[0].saleable_production
    assert f"{r.value('tci') * crf / q:,.2f}" in text


def test_bottled_water_sells_no_more_scrap_than_it_rejects():
    """The scrap sold can only come from the 1 % of rejected 25 g preforms."""
    from ofa.knowledge.processes import TEMPLATES
    scrap = TEMPLATES["bottled_water"]["byproducts"][0]
    assert scrap["unit"] == "kg" and scrap["yield_per_unit"] == pytest.approx(0.025 * 0.01)
