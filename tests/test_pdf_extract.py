"""PDF reading: text layer + OCR, candidates with page numbers, import only after approval."""
import glob

import pytest

from ofa.documents import pdf_extract as px
from ofa.engine import evaluate
from ofa.reporting.assumptions import register
from ofa.data.registry import Registry
from ofa.storage.projects import load
from tests.fixtures.make_quotation_pdf import PDF, build


@pytest.fixture(scope="module")
def pages():
    build()
    return px.read_pdf(PDF.read_bytes(), use_ocr=True)


def _find(cands, target):
    return [c for c in cands if c.target == target]


def test_text_layer_candidates_with_page_numbers(pages):
    assert [g.method for g in pages[:2]] == ["text layer", "text layer"]
    c = px.extract(pages)
    eq = _find(c, "equipment")
    assert [(e.page, e.value, e.unit) for e in eq] == [(2, 1_630_000, "USD"), (2, 1_090_000, "USD"),
                                                       (2, 1_220_000, "USD")]
    assert eq[0].name == "Hydrator with dust scrubber"
    assert [(x.value, x.unit) for x in _find(c, "capacity")] == [(250, "t/day")]
    assert _find(c, "elec")[0].value == 25 and _find(c, "water")[0].value == 0.35
    assert _find(c, "utilization")[0].value == pytest.approx(0.85)
    assert _find(c, "land")[0].value == 19_000          # 1.9 ha converted
    assert _find(c, "lifetime")[0].value == 20


@pytest.mark.skipif(not px.ocr_available(), reason="OCR package not installed")
def test_scanned_page_is_read_by_ocr(pages):
    assert pages[2].method == "OCR"
    c = [x for x in px.extract(pages) if x.page == 3]
    assert any(x.target == "material_price" and x.value == 34 and x.unit == "OMR/t" for x in c)
    assert any(x.target == "infra" and x.value == 50_000 for x in c)


def test_gj_converted_to_mmbtu_and_unitless_numbers_ignored():
    pg = [px.PageText(1, "Fuel 4.22 GJ/t\nThe kiln has 3 burners and 12 fans", "text layer")]
    c = px.extract(pg)
    assert len(c) == 1 and c[0].unit == "MMBtu/t"
    assert c[0].value == pytest.approx(4.22 * 0.947817, abs=1e-4)


def test_nothing_imported_without_approval_and_tagged_after(pages):
    p = load(glob.glob("samples/case_d_*.json")[0])
    before = evaluate(p).value("npv")
    c = px.extract(pages)
    q, log = px.apply_approved(p, [], "offer.pdf")
    assert evaluate(q).value("npv") == pytest.approx(before)
    rows = [{"target": x.target, "value": x.value, "unit": x.unit, "page": x.page, "name": x.name}
            for x in _find(c, "elec") + _find(c, "capacity")]
    rows[0]["value"] = 30.0                              # user corrects a value before importing
    q, log = px.apply_approved(p, rows, "offer.pdf")
    i = next(i for i, m in enumerate(q.opex.materials) if m.category == "Electricity")
    assert q.opex.materials[i].specific_consumption == 30.0
    assert q.provenance[f"opex.materials[{i}].specific_consumption"] == "document:offer.pdf p.2"
    assert q.provenance["spec.capacity_value"] == "document:offer.pdf p.2"
    reg_df = register(q, Registry(":memory:"))
    assert (reg_df.Date == "page 2").any() and (reg_df.Source == "offer.pdf").any()
    assert p.opex.materials[i].specific_consumption == 25.0      # original untouched


def test_equipment_import_adds_item_in_its_currency():
    p = load(glob.glob("samples/case_d_*.json")[0])
    n = len(p.capex.equipment)
    q, _ = px.apply_approved(p, [{"target": "equipment", "value": 100_000, "unit": "USD", "page": 4,
                                   "name": "Spare hydrator paddles"}], "x.pdf")
    assert len(q.capex.equipment) == n + 1 and q.capex.equipment[-1].currency == "USD"
    with pytest.raises(ValueError):
        px.apply_approved(p, [{"target": "equipment", "value": 1, "unit": "EUR", "page": 1}], "x.pdf")
    with pytest.raises(ValueError):
        px.apply_approved(p, [{"target": "utilization", "value": 85, "unit": "fraction", "page": 1}], "x.pdf")
