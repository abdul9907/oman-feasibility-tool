"""Offline AI features: drafted inputs, block flow diagrams, offline assistant, Claude template guard."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from ofa.ai.drafter import CLAUDE_DRAFT, apply_review, claude_template, draft_project, process_for
from ofa.ai.offline import SUGGESTIONS, answer
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.engine.cashflow import evaluate
from ofa.knowledge.processes import DRAFT, M, PLACEHOLDER, STOICH, TEMPLATES
from ofa.reporting import bfd
from ofa.storage.projects import SAMPLES, load

ROOT = Path(__file__).resolve().parents[1]
CASES = [("Limestone / lime", 600, "t/day", "sezad_duqm"), ("Bottled drinking water", 120000, "units/day", "rusayl_ic"),
         ("Methanol", 3000, "t/day", "sezad_duqm"), ("Urea", 1000, "t/day", "sohar_ic"),
         ("HDPE pipes", 40, "t/day", "sohar_ic"), ("Oxygen / nitrogen (air separation)", 100, "t/day", "sohar_ic"),
         ("Ceramic tiles", 200, "t/day", "rusayl_ic")]
USER = {"elec_cost_reflective": 0.03, "natural_gas_industrial": 3.0}


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


def _approve(d, user=USER):
    rows = [dict(r, include=True) for r in d.proposals]
    return apply_review(d, rows, {m["id"]: user.get(m["id"], 1.0) for m in d.missing})


def test_every_template_value_is_labelled_and_no_oman_tariffs_are_stored():
    for tid, t in TEMPLATES.items():
        for m in t["materials"]:
            assert m["basis"] in (STOICH, DRAFT, PLACEHOLDER), (tid, m["name"])
            if m["category"] in ("Electricity", "Water", "Natural gas"):
                assert m["price"] == 0.0, "utility prices must come from the Oman database"
            else:
                assert m["price_basis"] == PLACEHOLDER
        assert 3 <= len(t["steps"]) <= 9


def test_stoichiometric_factors():
    q = TEMPLATES["quicklime"]["materials"][0]
    assert q["sc"] == pytest.approx(100.09 / 56.08 / 0.95, rel=1e-4)
    u = {m["name"]: m["sc"] for m in TEMPLATES["urea"]["materials"]}
    assert u["Ammonia"] == pytest.approx(2 * 17.03 / 60.06, rel=1e-4)
    assert u["Carbon dioxide"] == pytest.approx(44.01 / 60.06, rel=1e-4)
    assert TEMPLATES["quicklime"]["emissions"][0][1] == pytest.approx(M["CO2"] / M["CaO"], abs=1e-3)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[0][:10])
def test_draft_runs_through_engine_and_needs_no_price(case, reg):
    d = draft_project("x", *case, reg)
    assert d.project.revenue.price is None              # selling price is never drafted
    assert all(r["status"] for r in d.proposals)
    p = _approve(d)
    p2, _ = apply_location(p, reg, case[3])
    r = evaluate(p2)
    assert r.value("tci") > 0 and r.value("msp") > 0
    assert all(v.startswith(("ai_draft_approved", "default", "user_supplied", "user_value", "ai_draft", "sourced", "incentive", "correlation:", "screening:"))
               for v in p.provenance.values())
    assert bfd.png(p.process)[:4] == b"\x89PNG"


def test_unavailable_oman_values_are_requested_with_a_labelled_estimate(reg):
    d = draft_project("x", "Limestone / lime", 600, "t/day", "sezad_duqm", reg)
    assert {m["id"] for m in d.missing} == {"elec_cost_reflective", "natural_gas_industrial"}
    # each is offered with an initial estimate built from published figures, and its basis
    assert all(m["estimate"] and m["estimate_basis"].startswith("Estimate") for m in d.missing)
    p = d.project.copy()
    p.revenue.price = 55.0
    q = apply_location(p, reg, "sezad_duqm")[0]
    tags = {t for k, t in q.provenance.items() if k.startswith("opex.materials")}
    assert {"estimate:crt_initial", "estimate:gas_2015_escalated"} <= tags
    assert evaluate(q).value("npv") is not None


def test_offline_draft_of_case_a_reproduces_the_case_study(reg):
    d = draft_project("x", "Limestone / lime", 600, "t/day", "sezad_duqm", reg)
    p, _ = apply_location(_approve(d), reg, "sezad_duqm")
    case = load(SAMPLES / "case_a_quicklime_plant_duqm.json")
    assert evaluate(p).value("msp") == pytest.approx(evaluate(case).value("msp"), rel=1e-9)


def test_review_edits_and_exclusions(reg):
    d = draft_project("x", "HDPE pipes", 40, "t/day", "sohar_ic", reg)
    rows = [dict(r, include=True) for r in d.proposals]
    for r in rows:
        if r["path"] == "opex.materials[0].price":
            r["value"] = 470.0
        if r.get("list_key") == "opex.materials[1]":
            r["include"] = False                         # drop the masterbatch line
    p = apply_review(d, rows, {})
    assert [m.name for m in p.opex.materials][0] == "HDPE resin (PE100)" and len(p.opex.materials) == 3
    assert p.opex.materials[0].price == 470.0 and p.provenance["opex.materials[0].price"] == "user_supplied"
    assert p.opex.materials[1].name == "Electricity"
    assert p.provenance["opex.materials[1].specific_consumption"].startswith("ai_draft_approved")
    assert len(p.process["feeds"]) == 3


def _fake(text):
    msg = SimpleNamespace(content=[SimpleNamespace(text=text)], stop_reason="end_turn")
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **k: msg))


def test_claude_template_is_validated_and_labelled(reg):
    t = dict(TEMPLATES["generic"])
    t = json.loads(json.dumps({k: v for k, v in t.items() if k != "aliases"}))
    t["product"] = "Ceramic tiles"
    out = claude_template("Building materials", "Ceramic tiles", client=_fake("Here:\n" + json.dumps(t)))
    assert all(m["basis"] == CLAUDE_DRAFT for m in out["materials"])
    d = draft_project("Building materials", "Ceramic tiles", 200, "t/day", "rusayl_ic", reg, template=out)
    assert d.template_label == CLAUDE_DRAFT and d.project.revenue.price is None
    bad = dict(t, hours=30)
    with pytest.raises(ValueError):
        claude_template("x", "y", client=_fake(json.dumps(bad)))
    with pytest.raises(ValueError):
        claude_template("x", "y", client=_fake("no json"))


@pytest.mark.parametrize("sample", sorted(SAMPLES.glob("*.json")), ids=lambda p: p.stem[:6])
def test_offline_assistant_answers_from_engine(sample, reg):
    p = load(sample)
    r = evaluate(p)
    for q in SUGGESTIONS:
        a = answer(q, p, r, reg)
        assert len(a) > 40, q
    assert f"{r.value('npv'):,.0f}" in answer("Explain my results", p, r, reg)
    assert process_for(p)["steps"] and bfd.png(process_for(p))[:4] == b"\x89PNG"


def test_quick_start_page_end_to_end():
    at = AppTest.from_file(str(ROOT / "pages" / "0_Quick_Start.py"), default_timeout=180)
    at.run()
    at.selectbox(key="qs_ind").set_value("Metals and minerals").run()
    at.selectbox(key="qs_prod").set_value("Limestone / lime (quicklime)").run()
    next(b for b in at.button if b.label == "Draft my assessment").click().run()
    assert not at.exception, [e.message for e in at.exception]
    at.number_input(key="qs_uv_elec_cost_reflective").set_value(0.03).run()
    at.number_input(key="qs_uv_natural_gas_industrial").set_value(3.0).run()
    at.number_input(key="qs_price").set_value(55.0).run()
    [b for b in at.button if b.label.startswith("Approve")][0].click().run()
    assert not at.exception, [e.message for e in at.exception]
    p = at.session_state["project"]
    assert p.revenue.price == 55.0 and p.process["steps"]
