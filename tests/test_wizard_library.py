"""The guided setup can start from the process library, and keeps every library figure labelled as a draft."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.engine.cashflow import evaluate
from ofa.wizard import library_answers, project_from_answers

ROOT = Path(__file__).resolve().parents[1]
BASE = dict(industry="Paints, detergents and specialty chemicals", capacity=36.0, cap_unit="t/day", location="sohar_ic", hours=16, days=330,
            util=0.85, ramp="None", life=20, construction=1, disc=0.1, debt=0.0)


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


@pytest.mark.parametrize("product, unit", [("Paints and coatings (solvent-based alkyd)", "t/day"), ("Bottled drinking water", "t/day"), ("Camel leather shoes", "t/year")])
def test_library_answers_make_a_complete_project(reg, product, unit):
    W = dict(BASE, product=product, cap_unit=unit)
    answers, note = library_answers(W, reg)
    W.update(answers)
    p = project_from_answers(W)
    assert len(p.capex.equipment) >= 5 and p.opex.materials and p.opex.staff and p.opex.land_area_m2 > 0
    assert "unverified" in note
    tags = [p.provenance[f"capex.equipment[{i}].cost"] for i in range(len(p.capex.equipment))]
    assert all(t.startswith(("correlation:", "screening:")) for t in tags), tags
    r = evaluate(apply_location(p, reg, "sohar_ic")[0])
    assert r.value("msp") > 0 and r.value("tci") > 0


def test_a_figure_the_user_changes_is_the_users(reg):
    W = dict(BASE, product="Paints and coatings (solvent-based alkyd)")
    W.update(library_answers(W, reg)[0])
    W["equipment"][0]["cost"] = 123_456.0
    W["materials"][0]["price"] = 1.5
    p = project_from_answers(W)
    assert p.provenance["capex.equipment[0].cost"] == "user_supplied"
    assert p.provenance["opex.materials[0].price"] == "user_supplied"
    assert p.provenance["opex.materials[1].price"].startswith("ai_draft_approved")


def test_wizard_page_fills_the_next_steps():
    at = AppTest.from_file(str(ROOT / "pages" / "1_Setup_Wizard.py"), default_timeout=120)
    at.session_state["wiz"] = dict(BASE, product="Paints and coatings (solvent-based alkyd)", name="Paint plant")
    at.session_state["wiz_step"] = 1
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert at.selectbox(key="r_product").value == "Paints and coatings (solvent-based alkyd)"
    at.session_state["wiz_step"] = 7
    at.run()
    next(b for b in at.button if b.label.startswith("Fill the next steps")).click().run()
    assert not at.exception, [e.message for e in at.exception]
    W = at.session_state["wiz"]
    assert len(W["equipment"]) > 5 and W["plant_type"] in ("solid", "solid_fluid", "fluid", "lines")
    for step in range(8, 17):
        at.session_state["wiz_step"] = step
        at.run()
        assert not at.exception, (step, [e.message for e in at.exception])
