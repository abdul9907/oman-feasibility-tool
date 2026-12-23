"""LPG fuel option, PowerPoint/Excel exports, evidence grade, sourced price search and environmental additions."""
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import openpyxl
import pytest
from pptx import Presentation
from streamlit.testing.v1 import AppTest

from ofa.ai.drafter import CLAUDE_DRAFT, WEB_DRAFT, apply_review, draft_project
from ofa.analysis import evidence
from ofa.data import lpg
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.defaults import INDUSTRIES
from ofa.engine import evaluate
from ofa.environment import assessment as ea
from ofa.knowledge.processes import PLACEHOLDER
from ofa.reporting.assumptions import register
from ofa.reporting.bundle import build
from ofa.reporting.excel_export import build_xlsx
from ofa.reporting.pdf_report import build_pdf
from ofa.reporting.pptx_report import build_pptx
from ofa.research import lookup
from ofa.research.claude_research import check_sources, research_template
from ofa.storage.projects import load
from ofa.storage.template import build_template, read_template

sys.path.insert(0, str(Path(__file__).parent))
from test_unknown_products import UNKNOWN  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CASE = {k: next((ROOT / "samples").glob(f"case_{k}*.json")) for k in "abcd"}


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


def case(k, reg):
    p = load(CASE[k])
    return apply_location(p, reg, p.spec.location_id)[0]


def typed(reg, product="Sulfur 80 WDG", price=None, recipe="sulfur 80 %, kaolin 20 % @ 40"):
    d = draft_project("Other", product, 15000, "t/yr", "sohar_ic", reg, recipe=recipe)
    p = apply_review(d, [dict(x, include=True) for x in d.proposals], {})
    p.revenue.price = price
    return apply_location(p, reg, p.spec.location_id)[0]


# ------------------------------------------------------------------ LPG
def test_lpg_replaces_gas_at_equal_heat_and_back(reg):
    p = case("a", reg)
    q, notes, storage = lpg.to_lpg(p, reg)
    out = ea.actual_output(p)[0]
    heat = sum(m.specific_consumption for m in p.opex.materials if m.category == "Natural gas") * out
    assert not lpg.uses(q, "Natural gas") and lpg.uses(q, "LPG")
    assert lpg.annual_lpg_t(q) * lpg.MMBTU_PER_T == pytest.approx(heat, rel=1e-6)
    assert evaluate(q).value("tci") > evaluate(p).value("tci")              # storage is paid for
    back = apply_location(lpg.to_gas(q, reg)[0], reg, p.spec.location_id)[0]
    assert evaluate(back).value("npv") == pytest.approx(evaluate(p).value("npv"), rel=1e-9)


def test_lpg_price_is_never_called_an_official_tariff(reg):
    q = lpg.to_lpg(case("a", reg), reg)[0]
    row = register(q, reg).set_index("Input").filter(like="price", axis=0)
    basis = " ".join(row.Basis)
    assert "National Gas Company" in basis and "not an official tariff" in basis
    assert "not an official tariff" in lpg.tariff("LPG", reg)["basis"] and "292" in lpg.tariff("LPG", reg)["basis"]
    assert reg.get("lpg_industrial")["value"] is None and reg.get("lpg_industrial")["status"] == "unavailable"


def test_lpg_quotation_overrides_the_reference(reg):
    q = lpg.to_lpg(case("a", reg), reg)[0]
    i = next(i for i, m in enumerate(q.opex.materials) if m.category == "LPG")
    q.opex.materials[i].price = 200.0
    q.provenance[f"opex.materials[{i}].price"] = "user_supplied"
    q = apply_location(q, reg, q.spec.location_id)[0]
    assert q.opex.materials[i].price == 200.0


def test_lpg_survives_the_template_round_trip(reg):
    q = lpg.to_lpg(case("a", reg), reg)[0]
    back, problems, _ = read_template(build_template(q, reg.locations()))
    assert problems == []
    assert any(m.category == "LPG" for m in back.opex.materials)


def test_lpg_emits_more_co2_than_gas(reg):
    p = case("a", reg)
    gas, lp = (sum(x["amount"] for x in ea.fuel_co2(q)) for q in (p, lpg.to_lpg(p, reg)[0]))
    assert lp / gas == pytest.approx(63.1 / 56.1, rel=0.01)


@pytest.mark.parametrize("industry, product", [("Other", "Sulfur 80 WDG"), ("Lime and cement", "Quicklime")])
def test_lpg_draft_shows_no_natural_gas(reg, industry, product):
    d = draft_project(industry, product, 600, "t/day", "sezad_duqm", reg, fuel="LPG")
    text = " ".join(f"{r['item']} {r['status']}" for r in d.proposals)
    ids = {m["id"]: m for m in d.missing}
    assert "LPG" in text and "Natural gas" not in text and "natural_gas_industrial" not in ids
    assert ids["lpg_industrial"]["estimate"] == lpg.tariff("LPG", reg)["value"] == 75.0
    assert lpg.STORAGE_NAME in text
    # same plant and same result as switching a natural-gas project to LPG afterwards
    rows = lambda x: [dict(r, include=True) for r in x.proposals]  # noqa: E731
    own = {m["id"]: m["estimate"] or 1.0 for m in d.missing if m["id"] != "lpg_industrial"}
    a = apply_location(apply_review(d, rows(d), own), reg, "sezad_duqm")[0]
    g = draft_project(industry, product, 600, "t/day", "sezad_duqm", reg)
    g = apply_location(apply_review(g, rows(g), own), reg, "sezad_duqm")[0]
    b = lpg.to_lpg(g, reg)[0]
    assert [e.name for e in a.capex.equipment] == [e.name for e in b.capex.equipment]
    assert evaluate(a).value("msp") == pytest.approx(evaluate(b).value("msp"), rel=2e-3)


def test_lpg_price_the_user_types_is_used(reg):
    q = lpg.to_lpg(case("a", reg), reg)[0]
    q.user_values["lpg_industrial"] = 180.0
    q = apply_location(q, reg, q.spec.location_id)[0]
    assert next(m.price for m in q.opex.materials if m.category == "LPG") == 180.0
    t = lpg.fuel_summary(q, evaluate(q))
    assert list(t["Price"]) == [180.0] and list(t["Price unit"]) == ["OMR/t"]
    assert lpg.price_basis(q, reg) == ["LPG price: entered by the user."]


ALL_PRODUCTS = [(i, p) for i, v in INDUSTRIES.items() for p in v] + [
    ("Other", x) for x in ["Marble PCC", "Quicklime", "Hydrated lime", "Hydrogen", "Precipitated calcium carbonate", "DME"]
    + [u[0] for u in UNKNOWN]]


@pytest.mark.parametrize("industry, product", ALL_PRODUCTS)
def test_no_natural_gas_in_any_lpg_project(reg, industry, product):
    """Every product of the library: choosing LPG leaves no natural gas in the draft, the results or the assessment."""
    d = draft_project(industry, product, 100, "t/day" if "ottled" not in product else "units/day", "sohar_ic", reg, fuel="LPG")
    p = apply_review(d, [dict(x, include=True) for x in d.proposals], {m["id"]: 1.0 for m in d.missing if m["estimate"] is None})
    p = apply_location(p, reg, "sohar_ic")[0]
    s = ea.summary(p)
    text = json.dumps([d.proposals, d.warnings, d.missing, d.project.process, p.meta.technology, s, ea.reduction_options(p, summ=s),
                       ea.impact_register(p, s), register(p, reg).to_dict("records")], default=str, ensure_ascii=False).lower()
    text = text.replace("emission factor for natural gas 56,100", "")          # title of the IPCC reference
    if "natural gas" in product.lower():                                       # the product itself (LNG, CNG, LPG recovery)
        for name in (product.lower(), "liquefied natural gas", "compressed natural gas"):
            text = text.replace(name, "")
    i = text.find("natural gas")
    assert i < 0, text[max(0, i - 150):i + 100]
    assert not lpg.uses(p, "Natural gas") and evaluate(p).value("msp") > 0


def test_methanol_can_run_on_lpg_and_back(reg):
    d = draft_project("Chemicals and petrochemicals", "Methanol", 600, "t/day", "sohar_ic", reg, fuel="LPG")
    assert lpg.FEED_NOTE in d.warnings and "LPG" in d.project.process["steps"][0] and "C₃H₈" in d.project.process["reaction"]
    g = draft_project("Chemicals and petrochemicals", "Methanol", 600, "t/day", "sohar_ic", reg)
    p = apply_location(apply_review(g, [dict(x, include=True) for x in g.proposals], {}), reg, "sohar_ic")[0]
    q, notes, storage = lpg.to_lpg(p, reg)
    assert notes == [lpg.FEED_NOTE] and q.process["steps"] == d.project.process["steps"] and storage["n"] < 20
    back = lpg.to_gas(q, reg)[0]
    assert back.process == p.process and back.meta.technology == p.meta.technology
    assert evaluate(back).value("msp") == pytest.approx(evaluate(p).value("msp"))
    # carbon that leaves in the methanol is not counted as CO₂
    burnt = lpg.annual_lpg_t(q) * lpg.LPG_TCO2_PER_T
    assert ea.fuel_co2(q)[0]["amount"] == pytest.approx(burnt - 1.374 * ea.actual_output(q)[0], rel=1e-3)


@pytest.mark.parametrize("product", ["Cement", "Glass", "Ceramic tiles", "Steel rebar", "Gypsum board", "Dairy products", "Carbon dioxide"])
def test_plants_that_burn_fuel_are_drafted_with_it(reg, product):
    d = draft_project("Building materials", product, 600, "t/day", "sohar_ic", reg, fuel="LPG")
    assert lpg.uses(d.project, "LPG") and any("process heat" in r["item"] for r in d.proposals)


def test_fuel_can_be_added_to_a_project_without_any(reg):
    at = AppTest.from_file(str(ROOT / "pages" / "2_Project_Inputs.py"), default_timeout=120)
    p = case("b", reg)
    assert not lpg.fuel_lines(p)
    at.session_state["project"] = p
    at.run()
    at.number_input(key="in_heat").set_value(0.5).run()
    at.radio(key="in_heat_fuel").set_value("LPG").run()
    next(b for b in at.button if b.label == "Add fuel").click().run()
    q = at.session_state["project"]
    assert not at.exception and lpg.uses(q, "LPG") and not lpg.uses(q, "Natural gas") and evaluate(q).value("msp") > 0


def test_bottled_water_in_tonnes_is_counted_in_bottles(reg):
    t = draft_project("Food and beverage", "Bottled drinking water", 600, "t/day", "sohar_ic", reg)
    u = draft_project("Food and beverage", "Bottled drinking water", 600 / 0.000525, "units/day", "sohar_ic", reg)
    assert t.project.spec.capacity_unit == "units/day" and any("pieces per day" in w for w in t.warnings)
    msp = [evaluate(apply_location(apply_review(d, [dict(x, include=True) for x in d.proposals], {}), reg, "sohar_ic")[0]).value("msp")
           for d in (t, u)]
    assert msp[0] == pytest.approx(msp[1], rel=1e-3) and 0.01 < msp[0] < 0.1


def test_two_visitors_can_read_the_database_at_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    r = Registry(tmp_path / "oman.sqlite")

    def work(_):
        for p in r.parameters():
            assert r.get(p["id"])["id"] == p["id"]
        return len(r.locations())
    with ThreadPoolExecutor(8) as pool:
        assert len(set(pool.map(work, range(60)))) == 1


def test_warning_only_when_gas_is_more_feasible(reg):
    q = lpg.to_lpg(case("a", reg), reg)[0]
    assert "Natural gas would be more feasible" in lpg.gas_check(q, reg) and "continue with LPG" in lpg.gas_check(q, reg)
    q.user_values.update(lpg_industrial=20.0, natural_gas_industrial=9.0)
    assert lpg.gas_check(apply_location(q, reg, q.spec.location_id)[0], reg) is None
    assert lpg.gas_check(case("a", reg), reg) is None


# ------------------------------------------------------------------ evidence
def test_shares_add_up_and_samples_keep_their_verdict(reg):
    for k in "abcd":
        p = case(k, reg)
        r = evaluate(p)
        e = evidence.assess(p, r)
        assert sum(e.shares.values()) == pytest.approx(1)
        assert e.positive is (r.value("npv") > 0)


def test_no_verdict_when_placeholders_carry_the_cost(reg):
    p = typed(reg, price=400)
    e = evidence.assess(p, evaluate(p))
    assert e.shares["Placeholder"] > evidence.WEAK_SHARE and e.positive is None
    assert e.verdict.startswith("No verdict yet") and e.npv_high_cost < e.npv < e.npv_low_cost
    text = " ".join(build(p, reg).insights["Result"])
    assert "not a verdict" in text and "earns more" not in text


# ------------------------------------------------------------------ exports
@pytest.mark.parametrize("which", ["a", "b", "typed", "typed_price"])
def test_exports_agree_with_the_engine(which, reg):
    p = case(which, reg) if len(which) == 1 else typed(reg, price=400 if "price" in which else None)
    b = build(p, reg)
    assert build_pdf(b)[:5] == b"%PDF-"                        # also without a selling price
    wb = openpyxl.load_workbook(io.BytesIO(build_xlsx(b)))
    ws = wb["Summary"]
    cells = {ws.cell(i, c).value: ws.cell(i, c + 1).value for i in range(9, 16) for c in (1, 5)}
    npv = b.results.value("npv")
    assert cells["NPV (project)"] == ("n/a" if npv is None else pytest.approx(npv))
    assert cells["Total capital investment"] == pytest.approx(b.results.value("tci"))
    assert {"Environment", "Impact register", "Evidence", "Assumptions"} <= set(wb.sheetnames)
    assert len(ws._charts) == 2
    prs = Presentation(io.BytesIO(build_pptx(b)))
    titles = [sh.text_frame.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame]
    assert 9 <= len(prs.slides) <= 13 and any(t.startswith("Plant: ") for t in titles)
    text = "\n".join(s.text_frame.text for sl in prs.slides for s in sl.shapes if s.has_text_frame)
    assert all(sl.shapes.title.text_frame.text for sl in prs.slides)
    assert b.evidence.verdict in text
    charts = [s.chart for sl in prs.slides for s in sl.shapes if s.has_chart]
    assert len(charts) == (4 if npv is not None else 2)
    if npv is not None:
        assert list(charts[2].plots[0].series[1].values)[-1] == pytest.approx(npv, rel=1e-6)
    W, H = prs.slide_width, prs.slide_height
    for sl in prs.slides:
        for s in sl.shapes:
            assert s.left >= 0 and s.top >= 0 and s.left + s.width <= W and s.top + s.height <= H, s.name


def test_excel_keeps_text_that_looks_like_a_formula_as_text(reg):
    p = case("b", reg)
    p.meta.description = '=HYPERLINK("http://x","y")'
    wb = openpyxl.load_workbook(io.BytesIO(build_xlsx(build(p, reg))))
    vals = [c.value for row in wb["Inputs"].iter_rows() for c in row if isinstance(c.value, str)]
    assert not any(v.startswith("=") for v in vals)


# ------------------------------------------------------------------ price and study search
HS = {"results": [{"id": "25", "text": "25 - Salt; sulphur; earths"}, {"id": "250300", "text": "250300 - Sulphur; of all kinds"},
                  {"id": "250700", "text": "250700 - Kaolin and other kaolinic clays"},
                  {"id": "380892", "text": "380892 - Fungicides; put up for retail"}]}


def test_hs_matching():
    t = lookup.hs_table(lambda url, params=None: HS)
    assert len(t) == 3
    assert lookup.match_hs("Kaolin clay", t)[0]["code"] == "250700"
    assert lookup.match_hs("unobtainium", t) == []


def test_unit_value_uses_latest_year_then_neighbour():
    calls = []

    def get(url, params=None):
        calls.append((params["reporterCode"], params["period"]))
        if params["reporterCode"] == 784 and params["period"] == 2024:
            return {"data": [{"primaryValue": 50_000.0, "netWgt": 250_000.0}]}
        return {"data": [{"primaryValue": 10.0, "netWgt": 0}] if params["period"] == 2025 else []}
    u = lookup.unit_value("250700", get=get, today=2026)
    assert u["country"] == "United Arab Emirates" and u["year"] == 2024 and u["usd_per_t"] == pytest.approx(200)
    assert calls[0] == (512, 2025)
    assert evidence.classify(lookup.trade_tag(u)) == 2


def test_no_trade_data_gives_an_error_not_a_number():
    with pytest.raises(lookup.LookupFailed):
        lookup.unit_value("250700", get=lambda *a: {"data": []}, today=2026)


def test_studies_must_name_the_product():
    d = {"results": [{"title": "Kaolin calcination plant design", "doi": "https://doi.org/10.1/a", "publication_year": 2020},
                     {"title": "Deep learning for cats", "doi": "https://doi.org/10.1/b", "publication_year": 2021}]}
    assert [x["url"] for x in lookup.studies("kaolin", lambda *a: d)] == ["https://doi.org/10.1/a"]


def test_trade_price_is_described_in_the_register(reg):
    p = typed(reg)
    p.provenance["opex.materials[0].price"] = "trade:250300:M:Oman:2024:2026-12-23"
    row = register(p, reg).set_index("Input").loc["Sulfur price"]
    assert row.Source == "UN Comtrade" and "not a quotation" in row.Basis


# ------------------------------------------------------------------ Claude with web search
TEMPLATE = dict(product="X", unit="t", technology="t", preset="solid", hours=24, days=330, lifetime=20, construction_years=2,
                steps=["a", "b", "c"], ref_capacity=10000, equipment=[["Mill", 1e6], ["Dryer", 2e6]],
                staff=[["Ops", 10, 600], ["Eng", 2, 1500]], land_m2=5000, logistics=3,
                materials=[dict(name="ore", category="Raw materials", unit="t", sc=1.2, price=20, step=0,
                                sc_url="https://real.org/a", price_url="https://invented.org/p")],
                equipment_urls=["https://real.org/a/", ""], not_found=["Dryer price"])


def test_invented_links_are_dropped():
    t = check_sources(json.loads(json.dumps(TEMPLATE)), {"https://real.org/a": dict(title="A", url="https://real.org/a")})
    m = t["materials"][0]
    assert m["basis"] == WEB_DRAFT and m["price_basis"] == PLACEHOLDER
    assert "invented" not in json.dumps(t) and t["equipment_sources"] == ["https://real.org/a", ""]


def test_research_template_resumes_and_feeds_the_draft(reg):
    hit = NS(type="web_search_tool_result", content=[NS(url="https://real.org/a", title="A")])
    bad = NS(type="web_search_tool_result", content=NS(error_code="max_uses_exceeded"))
    answers = [NS(stop_reason="pause_turn", content=[hit]),
               NS(stop_reason="end_turn", content=[bad, NS(type="text", text=json.dumps(TEMPLATE))])]
    seen = []

    def create(**kw):
        seen.append(len(kw["messages"]))
        return answers[len(seen) - 1]
    m = NS(create=create)
    t = research_template("Other", "X", model="claude-opus-5-5", client=NS(messages=m, beta=NS(messages=m)))
    assert seen == [1, 2]
    d = draft_project("Other", "X", 10000, "t/yr", "sohar_ic", reg, template=t)
    st = {r["item"]: r["status"] for r in d.proposals}
    assert st["ore: consumption"] == WEB_DRAFT and st["ore: price"] == PLACEHOLDER
    assert st["Mill"] == WEB_DRAFT and st["Dryer"] == CLAUDE_DRAFT
    assert d.project.research["not_found"] == ["Dryer price"]


def test_unfinished_search_is_not_used():
    m = NS(create=lambda **kw: NS(stop_reason="pause_turn", content=[]))
    with pytest.raises(ValueError):
        research_template("Other", "X", model="claude-opus-5-5", client=NS(messages=m, beta=NS(messages=m)))


# ------------------------------------------------------------------ environment
def test_environment_summary_and_register(reg):
    s = ea.summary(case("a", reg))
    assert s["co2_t_yr"] == pytest.approx(s["co2_direct"] + s["co2_indirect"]) and s["co2_indirect"] > 0
    for r in ea.impact_register(case("a", reg), s):
        assert 1 <= r["residual"] <= r["score"] <= 25 and r["mitigation"]
    unknown = ea.summary(typed(reg, "Quantum dot display film"))
    assert any("not in the knowledge base" in g for g in unknown["gaps"])
    listed = ea.summary(typed(reg, "Camel leather shoes"))           # a library process without a recorded emission
    assert any("no process emission or waste" in g for g in listed["gaps"])


# ------------------------------------------------------------------ pages
def test_quick_start_shows_the_price_of_the_chosen_fuel_only():
    at = AppTest.from_file(str(ROOT / "pages" / "0_Quick_Start.py"), default_timeout=120).run()
    at.selectbox(key="qs_prod").select("Other (type it)").run()
    at.text_input(key="qs_prod_txt").set_value("Sulfur 80 WDG").run()
    assert "Natural gas price (USD/MMBtu)" in [n.label for n in at.number_input]
    next(b for b in at.button if b.label == "Draft my assessment").click().run()
    at.radio(key="qs_fuel").set_value("LPG").run()                 # changed after drafting: the draft follows
    assert not at.exception
    labels = [n.label for n in at.number_input]
    assert "LPG price (OMR/t)" in labels and not any("atural gas" in x for x in labels)
    assert at.number_input(key="qs_uv_lpg_industrial").value == 75.0
    at.number_input(key="qs_uv_lpg_industrial").set_value(200.0).run()
    assert any("Natural gas would be more feasible" in w.value for w in at.warning)
    next(b for b in at.button if b.label.startswith("Approve")).click().run()
    p = at.session_state["project"]
    assert not lpg.uses(p, "Natural gas")
    assert next(m.price for m in p.opex.materials if m.category == "LPG") == 200.0


def test_project_inputs_switches_fuel_and_edits_its_price(reg):
    at = AppTest.from_file(str(ROOT / "pages" / "2_Project_Inputs.py"), default_timeout=120)
    at.session_state["project"] = case("a", reg)
    at.run()
    at.radio(key="in_fuel_Natural gas").set_value("LPG").run()
    assert not at.exception and lpg.uses(at.session_state["project"], "LPG")
    labels = [n.label for n in at.number_input]
    assert "LPG price (OMR/t)" in labels and "Natural gas price (USD/MMBtu)" not in labels
    next(n for n in at.number_input if n.label == "LPG price (OMR/t)").set_value(210.0).run()
    p = at.session_state["project"]
    assert next(m.price for m in p.opex.materials if m.category == "LPG") == 210.0
    at.radio(key="in_fuel_LPG").set_value("Natural gas").run()
    p = at.session_state["project"]
    assert next(m.price for m in p.opex.materials if m.category == "Natural gas") == pytest.approx(3.0 * p.fx_rates["USD"])


def test_price_page_says_so_when_the_source_is_down(monkeypatch, reg):
    def down(*a, **k):
        raise lookup.LookupFailed("comtradeapi.un.org did not answer")
    monkeypatch.setattr(lookup, "hs_table", down)
    at = AppTest.from_file(str(ROOT / "pages" / "19_Evidence_and_Prices.py"), default_timeout=120)
    p = typed(reg, price=400)
    at.session_state["project"] = p
    at.run()
    at.button(key="ev_go").click().run()
    assert not at.exception and any("Nothing was changed" in e.value for e in at.error)
    assert at.session_state["project"].opex.materials[0].price == p.opex.materials[0].price


@pytest.mark.parametrize("page", ["16_Environmental_Assessment.py", "3_Results_Dashboard.py",
                                  "8_Report.py", "19_Evidence_and_Prices.py", "2_Project_Inputs.py", "5_Sensitivity.py"])
@pytest.mark.parametrize("kind", ["typed", "typed_lpg"])
def test_pages_with_a_typed_project(page, kind, reg):
    p = typed(reg, price=None if kind == "typed" else 400)
    at = AppTest.from_file(str(ROOT / "pages" / page), default_timeout=120)
    at.session_state["project"] = lpg.to_lpg(p, reg)[0] if kind == "typed_lpg" else p
    at.run()
    assert not at.exception, at.exception


def test_larger_trade_quantity_comes_first():
    def get(url, params=None):
        kg = 9e6 if params["flowCode"] == "X" else 4e5
        return {"data": [{"primaryValue": kg / 10, "netWgt": kg}]}
    assert [u["flow"] for u in lookup.both_values("250300", get=get, today=2026)] == ["X", "M"]


def test_the_product_itself_ranks_before_its_compounds():
    t = [dict(code="281123", text="Sulphur dioxide"), dict(code="250300", text="Sulphur; of all kinds")]
    assert lookup.match_hs("sulfur", t)[0]["code"] == "250300"


def test_implausibly_high_irr_on_estimates_gets_no_verdict(reg):
    p = typed(reg, price=2000)
    for i, _ in enumerate(p.opex.materials):
        if p.provenance.get(f"opex.materials[{i}].price", "").endswith(PLACEHOLDER):
            p.provenance[f"opex.materials[{i}].price"] = "trade:250300:M:Oman:2025:2026-12-23"
    e = evidence.assess(p, evaluate(p))
    assert e.shares["Placeholder"] <= evidence.WEAK_SHARE and e.positive is None and "too good" in e.verdict


def test_wizard_uses_the_price_of_the_chosen_fuel():
    from samples.wizard_answers import CASE_D_ANSWERS
    at = AppTest.from_file(str(ROOT / "pages" / "1_Setup_Wizard.py"), default_timeout=120)
    at.session_state["wiz"] = dict(CASE_D_ANSWERS, gas=0.5)
    at.session_state["wiz_step"] = 10
    at.run()
    next(r for r in at.radio if r.label.startswith("Which fuel")).set_value("LPG").run()
    labels = [n.label for n in at.number_input]
    assert "LPG price (OMR/t)" in labels and "Natural gas price (USD/MMBtu)" not in labels
    next(n for n in at.number_input if n.label == "LPG price (OMR/t)").set_value(220.0).run()
    at.session_state["wiz_step"] = 16
    at.run()
    b = next(b for b in at.button if b.label.startswith("Create"))
    try:
        b.click().run()
    except Exception:  # noqa: BLE001 - the page switch is not available when the page runs on its own
        pass
    p = at.session_state["project"]
    assert next(m.price for m in p.opex.materials if m.category == "LPG") == 220.0 and not lpg.uses(p, "Natural gas")
