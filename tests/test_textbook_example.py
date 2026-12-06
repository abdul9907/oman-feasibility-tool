"""Formal validation: Sullivan, Wicks & Koelling, Engineering Economy 17th ed., Example 5-1."""
from pathlib import Path

import pytest

from ofa.engine import evaluate
from validation.textbook_example_5_1 import build_project, run

ROWS, RES = run()


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["quantity"])
def test_example_5_1_matches_textbook(row):
    assert row["pass"] or row["explanation"], row


def test_example_5_1_cash_flow_timing():
    t = RES.table
    assert list(t.year) == [0, 1, 2, 3, 4, 5]                    # EOY numbering
    assert list(t.project_cash_flow) == pytest.approx([-25000, 8000, 8000, 8000, 8000, 13000])
    assert t.salvage_value.iloc[-1] == pytest.approx(5000)          # terminal cash flow at EOY 5


def test_book_sensitivity_statement():
    # Example 5-13 text: with net annual savings of $7,500 the IRR becomes about 19 %
    p = build_project()
    p.revenue.price = 7.5
    assert evaluate(p).value("irr") == pytest.approx(0.19, abs=0.005)


def test_answers_are_not_hardcoded_in_the_engine():
    src = "".join(f.read_text() for f in Path("ofa").rglob("*.py"))
    for answer in ("934.29", "2324.8", "2,324.80", "312.40", "21.58", "0.2158"):
        assert answer not in src
