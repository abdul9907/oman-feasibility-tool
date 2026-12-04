"""PDF and Excel exports reconcile with the engine (same numbers as the dashboard)."""
import io
import shutil
import subprocess

import openpyxl
import pytest

from ofa.data.registry import Registry
from ofa.engine.cashflow import evaluate
from ofa.reporting.bundle import build
from ofa.reporting.excel_export import build_xlsx
from ofa.reporting.pdf_report import build_pdf
from ofa.storage.projects import SAMPLES, load

SAMPLE_FILES = sorted(SAMPLES.glob("*.json"))


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


@pytest.fixture(scope="module", params=SAMPLE_FILES, ids=lambda p: p.stem[:6])
def made(request, reg):
    p = load(request.param)
    b = build(p, reg)
    return p, b, build_pdf(b), build_xlsx(b)


def test_bundle_uses_engine_results(made):
    p, b, _, _ = made
    assert b.results.value("npv") == pytest.approx(evaluate(p).value("npv"), rel=1e-12)


def test_pdf_is_valid_and_has_all_sections(made, tmp_path):
    p, b, pdf, _ = made
    assert pdf[:5] == b"%PDF-"
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext not installed")
    f = tmp_path / "r.pdf"
    f.write_bytes(pdf)
    text = subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True).stdout
    for n, title in [(1, "Executive summary"), (6, "Capital investment"), (11, "Financial performance"),
                     (12, "Annual cash-flow"), (14, "Sensitivity"), (17, "Oman-specific"),
                     (19, "Limitations")]:
        assert f"{n}. {title}" in text, title
    assert "Ethical integrity" in text
    assert f"{b.results.value('npv'):,.0f}" in text  # NPV printed exactly as the engine computed


def test_excel_matches_engine(made):
    p, b, _, xlsx = made
    wb = openpyxl.load_workbook(io.BytesIO(xlsx))
    for sheet in ["Indicators", "Inputs", "Provenance", "CAPEX", "Cash flows", "Scenarios", "Sensitivity",
                  "Locations", "Oman data sources"]:
        assert sheet in wb.sheetnames
    ws = wb["Cash flows"]
    found = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(1, ws.max_row + 1)}
    assert found["NPV from engine"] == pytest.approx(b.results.value("npv"))
    assert str(found["NPV recomputed by Excel"]).startswith("=SUMPRODUCT")
    # the formula's inputs reproduce the engine NPV when evaluated here
    hdr = [c.value for c in ws[1]]
    yi, ci = hdr.index("year"), hdr.index("project_cash_flow")
    rate = found["Discount rate"]
    rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if isinstance(r[yi], int)]
    assert sum(r[ci] * (1 + rate) ** (-r[yi]) for r in rows) == pytest.approx(b.results.value("npv"), rel=1e-9)
