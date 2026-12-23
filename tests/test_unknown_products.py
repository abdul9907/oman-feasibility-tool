"""Products the knowledge base does not know (typed by a user, industry "Other" or blank) still draft a
process of the right kind and run to a finite result."""
import math
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ofa.ai.drafter import apply_review, draft_project
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.engine.cashflow import evaluate
from ofa.knowledge import equipment as eq
from ofa.knowledge.forms import parse_recipe, product_form

ROOT = Path(__file__).resolve().parents[1]
USER = {"elec_cost_reflective": 0.03, "natural_gas_industrial": 3.0, "land_salalah_fz": 1.0}

# (product, expected phase or None when the name does not say)
UNKNOWN = [
    ("Sulfur 80 WDG", "solid"), ("sulphur 80% wdg fungicide", "solid"), ("Mancozeb 80 WP", "solid"),
    ("Thiamethoxam 25 WG", "solid"), ("Glyphosate 41% SL", "fluid"), ("Imidacloprid 200 SC", "fluid"),
    ("Lambda-cyhalothrin 5 ec", "fluid"), ("Copper oxychloride 50 WP", "solid"),
    ("Granular sulfur bentonite fertilizer", "solid"), ("Frankincense oil", "fluid"), ("Date vinegar", "fluid"),
    ("Camel milk powder", "solid"), ("Fish meal", "solid"), ("Citric acid crystals", "solid"),
    ("Activated carbon pellets", "solid"), ("Rose water", "fluid"), ("Liquid hand soap", "fluid"),
    ("Washing powder", "solid"), ("Gypsum plaster powder", "solid"), ("Salt tablets", "solid"),
    ("Biodiesel from used cooking oil", "fluid"), ("Insulation boards", "solid"), ("Wood pellets", "solid"),
    ("Bitumen emulsion", "fluid"), ("Chocolate bars", "solid"), ("Tomato paste", None),
    ("Halwa (Omani sweet)", None), ("Dried lime (loomi)", None), ("Solar-grade silicon", None),
    ("Aluminium cans", None), ("Desalination membranes", None), ("Activated carbon", None),
    ("Magnesium hydroxide", None), ("Calcium chloride flakes", "solid"), ("Seaweed extract", None),
    ("Animal feed pellets", "solid"), ("Glass wool", None), ("Paper cups", None), ("Ice cream", None),
    ("Zinc sulphate monohydrate", None),
]
INDUSTRIES = ["Other", "", "Chemicals and petrochemicals"]


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


def _approve(d):
    return apply_review(d, [dict(r, include=True) for r in d.proposals],
                        {m["id"]: USER.get(m["id"], 1.0) for m in d.missing})


@pytest.mark.parametrize("prod,phase", UNKNOWN, ids=[u[0][:22] for u in UNKNOWN])
@pytest.mark.parametrize("ind", INDUSTRIES, ids=["other", "blank", "chem"])
def test_unknown_product_drafts_the_right_phase_and_converges(reg, ind, prod, phase):
    d = draft_project(ind, prod, 15000, "t/year", "sohar_ic", reg)
    fam = eq.design_for(d.project)["family"] if d.template_id == "generic" else None
    rec = eq.recognize(prod, ind)
    named = rec["how"].startswith("keyword match") and not rec["form"]["code"]
    if phase and fam and not named:
        # an industry word can no longer give a granule plant a liquid process (or the reverse)
        assert bool(eq.FAMILIES[fam].get("solid")) == (phase == "solid"), (prod, ind, fam)
    p = _approve(d)
    p.revenue.price = None
    q, _ = apply_location(p, reg, "sohar_ic")
    r = evaluate(q)
    for k in ("tci", "msp", "unit_cost"):
        v = r.value(k)
        assert v is not None and math.isfinite(v) and v > 0, (prod, ind, k, v)


@pytest.mark.parametrize("ind", INDUSTRIES + ["Fertilizers", "Agrochemicals"])
def test_formulation_codes_pick_the_formulation_family(ind):
    assert eq.recognize("Sulfur 80 WDG", ind)["family"] == "agro_dry_formulation"
    assert eq.recognize("Mancozeb 80 WP", ind)["family"] == "agro_dry_formulation"
    assert eq.recognize("Imidacloprid 200 SC", ind)["family"] == "agro_liquid_formulation"


def test_lower_case_words_are_not_read_as_codes():
    assert product_form("Bottled water in sc packs")["code"] is None     # "sc" without a strength
    assert product_form("Sulfur 80 wdg")["code"] == "WDG"
    assert product_form("Glyphosate 41%sl")["code"] == "SL"


def test_industry_only_match_is_flagged_weak():
    r = eq.recognize("Unobtainium", "Cement")
    assert "weak" in r["how"] and r["sure"] is False
    # a word for the form alone (powder, flakes) is no evidence for a process
    assert eq.recognize("Widget flakes")["family"] == "generic_solid" and not eq.recognize("Widget flakes")["sure"]


def test_recipe_parsing():
    lines, notes = parse_recipe("sulfur 80 %, sodium lignosulfonate 7 % @ 300; kaolin 13 % @ 40")
    assert [r["name"] for r in lines] == ["Sulfur", "Sodium lignosulfonate", "Kaolin"]
    assert lines[0]["sc"] == pytest.approx(0.80 / 0.99, abs=1e-4) and lines[0]["price"] is None
    assert lines[1]["price"] == 300
    assert not notes
    lines, _ = parse_recipe("limestone 1.8 t\ncoal 120 kg @ 45")
    assert lines[0]["sc"] == 1.8 and lines[1]["sc"] == pytest.approx(0.12) and lines[1]["price"] == 45
    lines, notes = parse_recipe("urea 30, water 20")
    assert len(lines) == 2 and notes                       # unitless shares that do not add up to 100 %
    assert parse_recipe("???")[0] == []


def test_recipe_and_family_choice_reach_the_draft(reg):
    d = draft_project("Other", "Sulfur 80 WDG", 15000, "t/year", "sohar_ic", reg,
                      recipe="sulfur 81 % @ 185, sodium lignosulfonate 7 % @ 300, kaolin 12 %")
    raw = [m for m in d.project.opex.materials if m.category == "Raw materials"]
    assert [m.name for m in raw] == ["Sulfur", "Sodium lignosulfonate", "Kaolin"]
    assert raw[0].price == 185 and raw[2].price == 100.0               # placeholder, labelled
    assert {m.category for m in d.project.opex.materials} >= {"Electricity", "Natural gas", "Water"}
    assert d.project.process["family"] == "agro_dry_formulation"
    assert any(f["name"] == "Sulfur" for f in d.project.process["feeds"])
    d2 = draft_project("Other", "Sulfur 80 WDG", 15000, "t/year", "sohar_ic", reg, family="minerals")
    assert d2.project.process["family"] == "mineral_grinding"


def test_quick_start_with_other_industry_and_typed_product_runs():
    at = AppTest.from_file(str(ROOT / "pages" / "0_Quick_Start.py"), default_timeout=120)
    at.run()
    at.selectbox(key="qs_ind").set_value("Other (type it)").run()
    at.text_input(key="qs_prod_txt").set_value("Sulfur 80 WDG").run()
    at.text_area(key="qs_recipe").set_value("sulfur 81 % @ 185, kaolin 19 % @ 40").run()
    at.number_input(key="qs_cap").set_value(15000.0).run()
    at.selectbox(key="qs_unit").set_value("t/year").run()
    [b for b in at.button if b.label == "Draft my assessment"][0].click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert at.session_state["qs_draft"].project.process["family"] == "agro_dry_formulation"


def test_tariff_estimates_are_labelled_and_overridable(reg):
    from ofa.data.estimates import crt_initial, gas_estimate
    g = gas_estimate(2026)
    assert g["value"] == pytest.approx(3.0 * 1.03 ** 11, abs=0.01) and "Estimate" in g["basis"]
    assert crt_initial("sohar_ic", 24)["value"] >= 0.025
    d = draft_project("Other", "Sulfur 80 WDG", 15000, "t/year", "sohar_ic", reg)
    q, rep = apply_location(_approve_untouched(d), reg, "sohar_ic")
    gas = next(i for i, m in enumerate(q.opex.materials) if m.category == "Natural gas")
    assert q.provenance[f"opex.materials[{gas}].price"] == "estimate:gas_2015_escalated"
    assert any(r["status"].startswith("Estimate") for r in rep if r["item"] == "Natural gas price")
    q.user_values["natural_gas_industrial"] = 5.0                       # the user's value wins
    q, _ = apply_location(q, reg, "sohar_ic")
    assert q.provenance[f"opex.materials[{gas}].price"] == "user_value:natural_gas_industrial"


def _approve_untouched(d):
    return apply_review(d, [dict(r, include=True) for r in d.proposals], {})


def _hs(code, text, matched=1, own=True):
    return dict(code=code, text=text, matched=matched, own=own)


def test_a_shared_word_does_not_hide_a_different_substance():
    """Titanium sponge is not foam rubber and coffee capsules are not a medicine: customs puts them with their substance."""
    from ofa.knowledge import catalog
    from ofa.research.investigate import closest
    P = catalog.processes()
    first = closest("Titanium sponge", "", None, (_hs("810820", "Titanium; unwrought, powders"),))[0]
    assert P[first["id"]].hs[:2] == "81" and "customs" in first["why"]
    assert closest("Coffee capsules", "", None, (_hs("090122", "Coffee; roasted, decaffeinated"),))[0]["name"] == "Coffee roasting"
    # a code that agrees with the recognised process changes nothing
    vaccine = closest("Cattle vaccine", "", None, (_hs("300230", "Vaccines; for veterinary medicine"),))[0]
    assert vaccine["why"] == "the product name" and "Vaccines" in vaccine["name"]
    # chapters as broad as organic chemicals give no neighbour of their own
    assert not [x for x in closest("Zorblanium", "", None, (_hs("299999", "Zorblanium; and its salts"),)) if "customs" in x["why"]]


@pytest.mark.parametrize("name,sure", [("Lithium iron phosphate cathode", False), ("Ceramic membranes", False), ("Copper nanowires", False),
                                       ("Camel milk powder", True), ("Mancozeb 80 WP", True), ("Cattle vaccine", True)])
def test_half_known_names_are_reported_as_weak(name, sure):
    assert eq.recognize(name)["sure"] is sure
