"""Every process of the library is a plant of its own that adds up: reactions, materials, investment, price and reports."""
import io
import math
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

import pytest
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

from ofa.ai.drafter import apply_review, draft_project
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.engine.cashflow import evaluate
from ofa.knowledge import catalog, equipment, plant
from ofa.knowledge.routes import routes
from ofa.reporting import bundle
from ofa.reporting.excel_export import build_xlsx
from ofa.reporting.pdf_report import build_pdf
from ofa.reporting.pptx_report import build_pptx

ROOT = Path(__file__).resolve().parents[1]

P = catalog.processes()
USER = {"elec_cost_reflective": 0.03, "natural_gas_industrial": 4.15, "lpg_industrial": 75, "land_salalah_fz": 1.0}
MASS = dict(H=1.008, C=12.011, N=14.007, O=15.999, F=18.998, Na=22.99, Mg=24.305, Al=26.98, Si=28.086, P=30.974, S=32.06, Cl=35.45,
            K=39.098, Ca=40.078, Ti=47.867, Cr=51.996, Mn=54.938, Fe=55.845, Ni=58.693, Cu=63.546, Zn=65.38, Br=79.904, Mo=95.95,
            I=126.9, Ba=137.33, Li=6.94, B=10.81, V=50.94, W=183.84, Pb=207.2, Sn=118.71, Sb=121.76, Zr=91.224, Au=196.97, Sr=87.62,
            As=74.92, Co=58.933)
SUBSCRIPT = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
# what these plants sell is a service, or matter that is not a purchased raw material (seawater, air, treated water)
NO_FEED = {"desalination", "water_treat", "air_separation", "psa_nitrogen", "cylinder_gas", "galvanizing", "wte"}


def atoms(formula: str) -> Counter:
    """Atoms of a formula such as ``Ca(OH)2`` or ``MgSO4·7H2O``."""
    total = Counter()
    for part in formula.translate(SUBSCRIPT).split("·"):
        lead = re.match(r"(\d+)(?=[A-Z(])", part)
        times, part = (int(lead[1]), part[lead.end():]) if lead else (1, part)
        stack = [Counter()]
        for t in re.finditer(r"([A-Z][a-z]?)(\d*)|(\()|\)(\d*)", part):
            if t[1]:
                assert t[1] in MASS, f"unknown element {t[1]} in {formula}"
                stack[-1][t[1]] += int(t[2] or 1)
            elif t[3]:
                stack.append(Counter())
            else:
                inner = stack.pop()
                for e, n in inner.items():
                    stack[-1][e] += n * int(t[4] or 1)
        for e, n in stack[0].items():
            total[e] += n * times
    return total


def side(text: str) -> Counter:
    total = Counter()
    for term in text.split(" + "):
        m = re.match(r"\s*(?:([\d./]+|n)\s+)?(\S+)\s*$", term)      # "n" monomers give one repeat unit
        assert m, f"cannot read '{term}'"
        for e, n in atoms(m[2]).items():
            total[e] += n * (1 if m[1] in (None, "n") else float(Fraction(m[1])))
    return total


def test_library_size_and_names():
    listed = [p.name for ps in catalog.by_industry().values() for p in ps]
    assert len(listed) >= 800 and len(set(listed)) == len(listed)
    assert {p.route for p in P.values()} <= set(routes())
    unused = set(routes()) - {p.route for p in P.values()} - {"generic_fluid", "generic_solid"}     # for typed products
    assert not unused, "a plant type that no process uses"
    assert all(m in catalog.materials() for p in P.values() for m, _ in p.raws)


def test_every_listed_name_finds_its_own_process():
    for p in P.values():
        assert catalog.find(p.name).id == p.id, p.name


def test_every_reaction_is_balanced():
    checked = 0
    for p in P.values():
        for step in (s for r in p.rx for s in r.split(" ; ")):
            left, right = (side(x) for x in step.split("->"))
            assert all(abs(left[e] - right[e]) < 0.02 * max(left[e], 1) for e in set(left) | set(right)), (p.name, step)
            checked += 1
    assert checked > 150


def test_feed_covers_the_product():
    """Raw materials and water weigh at least about as much as what leaves the gate."""
    for p in P.values():
        gas_from_air = any("N2" in r or "O2" in r for r in p.rx)
        if p.route in NO_FEED or gas_from_air:
            continue
        assert sum(q for _, q in p.raws) + p.water >= 0.92, (p.name, p.raws, p.water)
        assert all(q > 0 for _, q in p.raws), p.name


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


def project(p, reg, fuel):
    d = draft_project(p.industry, p.name, p.kty * 1000, "t/year", "sohar_ic", reg, fuel=fuel)
    q = apply_review(d, [dict(r, include=True) for r in d.proposals],
                     {m["id"]: USER.get(m["id"], m.get("estimate") or 1.0) for m in d.missing})
    q.revenue.price = d.price_ref["omr"] if d.price_ref else None
    return d, apply_location(q, reg, "sohar_ic")[0]


@pytest.mark.parametrize("fuel", ["Natural gas", "LPG"])
@pytest.mark.parametrize("industry", list(catalog.by_industry()))
def test_costs_and_prices_are_in_a_sensible_range(reg, industry, fuel):
    """At its typical size every plant costs about what such plants cost, and its product about what it trades for."""
    ratios = []
    for p in (p for p in P.values() if p.industry == industry and "unlisted" not in p.flags):
        d, q = project(p, reg, fuel)
        assert q.process["family"] == p.route, (p.name, d.template_id, q.process["family"])
        r = evaluate(q)
        tci, msp = r.value("tci") / plant.FX / 1e6, r.value("msp")
        kty, usual = routes()[p.route].inv
        reference = usual * (p.kty / kty) ** 0.65
        assert 0.4 * min(p.x, 1.0) < tci / reference < 15, (p.name, tci)       # x < 1: a simpler plant than the type's reference
        assert msp and math.isfinite(msp) and msp > 0
        price = q.revenue.price
        if price:
            assert 0.3 < msp / price < 5, (p.name, msp, price)
            ratios.append(msp / price)
    ratios.sort()
    assert not ratios or 0.7 < ratios[len(ratios) // 2] < 1.4, (industry, "the library is biased")


@pytest.mark.parametrize("name,fuel", [("Paints and coatings (solvent-based alkyd)", "LPG"), ("Methanol", "Natural gas"),
                                       ("Bottled drinking water", "LPG"), ("Generic tablets", "Natural gas")])
def test_reports_show_the_plant_and_its_equipment(reg, name, fuel):
    p = catalog.find(name)
    _, q = project(p, reg, fuel)
    b = bundle.build(q, reg)
    names = [r["name"] for r in b.plant.rows]
    assert "equipment cost behind the investment" in b.plant.note           # the list and the investment agree
    pdf = PdfReader(io.BytesIO(build_pdf(b)))
    text = re.sub(r"\s+", " ", " ".join(pg.extract_text() for pg in pdf.pages))
    assert "preliminary plant layout" in text and "the process area alone" in text
    assert all(n in text for n in names)
    wb = load_workbook(io.BytesIO(build_xlsx(b)))
    assert [r[1] for r in wb["Equipment"].iter_rows(min_row=2, values_only=True)] == names
    assert len(wb["Plant layout"]._images) == 1
    slide = next(s for s in Presentation(io.BytesIO(build_pptx(b))).slides if s.shapes.title.text_frame.text.startswith("Plant:"))
    assert any(s.shape_type == 13 for s in slide.shapes) and any(s.has_table for s in slide.shapes)


def test_lpg_vessels_stand_outside_the_process_hall(reg):
    """Stored LPG belongs in the open, lying down, away from the machines."""
    from ofa.data import lpg
    from ofa.reporting.plant import section
    from ofa.ui import plant3d
    _, q = project(catalog.find("Paints and coatings (solvent-based alkyd)"), reg, "LPG")
    rows = section(q, 1.0).rows
    lay = plant3d.arrange(rows, "site")
    tank = next(b for b in lay["blocks"] if b.row["name"] == lpg.STORAGE_NAME)
    assert tank in lay["raw"] and tank.l > tank.w and lay["hall"]
    assert next(b for b in lay["blocks"] if b.row["name"] == lpg.VAPORISER_NAME) in lay["utility"]


def test_a_second_assessment_starts_from_its_own_plant_size():
    """Leaving Quick Start empties its fields: the next product takes its own usual size, never a general default."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "pages" / "0_Quick_Start.py"), default_timeout=120).run()
    first = at.session_state["qs_typical"]
    assert (at.number_input(key="qs_cap").value, at.selectbox(key="qs_unit").value) == first
    again = AppTest.from_file(str(ROOT / "pages" / "0_Quick_Start.py"), default_timeout=120)
    again.session_state["qs_typical"] = (12345.0, "t/day")            # left over from the previous product
    again.run()
    assert (again.number_input(key="qs_cap").value, again.selectbox(key="qs_unit").value) == first
    again.number_input(key="qs_cap").set_value(77.0).run()            # a typed size stays
    assert again.number_input(key="qs_cap").value == 77.0


@pytest.mark.parametrize("typed, route", [
    ("Biodiesel from used cooking oil", "biodiesel"), ("Used cooking oil", "uco"), ("Helium from natural gas", "helium"),
    ("Tyre pyrolysis oil", "pyrolysis"), ("Rubber crumb from old tyres", "tyre_recycle"), ("Plywood", "plywood"),
    ("Water tanks", "rotomoulding"), ("Instant coffee", "instant_coffee"), ("Fuel ethanol from dates", "ethanol_ferm")])
def test_the_product_is_recognised_not_its_raw_material(typed, route):
    assert equipment.recognize(typed)["family"] == route
