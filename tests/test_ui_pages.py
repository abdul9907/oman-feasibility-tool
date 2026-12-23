"""Smoke-test every Streamlit page headlessly with a sample project loaded."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ofa.storage.projects import SAMPLES, load

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted((ROOT / "pages").glob("*.py"))


@pytest.mark.parametrize("page", [ROOT / "Home.py"] + PAGES, ids=lambda p: p.name)
@pytest.mark.parametrize("sample", sorted(SAMPLES.glob("*.json")), ids=lambda p: p.stem[:6])
def test_page_runs(page, sample):
    at = AppTest.from_file(str(page), default_timeout=120)
    at.session_state["project"] = load(sample)
    at.run()
    assert not at.exception, [e.message for e in at.exception]


def test_report_page_generates_files():
    at = AppTest.from_file(str(ROOT / "pages" / "8_Report.py"), default_timeout=180)
    at.session_state["project"] = load(sorted(SAMPLES.glob("*.json"))[0])
    at.run()
    at.button[0].click().run()
    assert not at.exception, [e.message for e in at.exception]
    pdf, xlsx, pptx = at.session_state["report_files"]
    assert pdf[:5] == b"%PDF-" and xlsx[:2] == b"PK" and pptx[:2] == b"PK"


def test_equipment_page_writes_costed_list_to_the_project():
    from ofa.knowledge import equipment as eq
    p = load(sorted(SAMPLES.glob("case_d*.json"))[0])
    p.equipment_design = eq.new_design(p)
    for it in p.equipment_design["items"]:
        if not it["correlation"]:
            it["quote_usd"] = 250_000.0
    at = AppTest.from_file(str(ROOT / "pages" / "14_Equipment_and_3D.py"), default_timeout=120)
    at.session_state["project"] = p
    at.run()
    btn = [b for b in at.button if b.label == "Use these costs in the assessment"][0]
    assert not btn.disabled
    btn.click().run()
    assert not at.exception, [e.message for e in at.exception]
    q = at.session_state["project"]
    # utility and building items are drawn but their cost is inside the plant factors: they are not written as cost lines
    from ofa.costing.equipment_list import has_cost
    assert [e.name for e in q.capex.equipment] == [i["name"] for i in p.equipment_design["items"] if has_cost(i)]
    assert any(v.startswith("correlation:") for v in q.provenance.values())
    assert any(v.startswith("screening:") for v in q.provenance.values())
