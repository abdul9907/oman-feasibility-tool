"""Case studies recomputed by validation/independent_check.py (no engine code) agree with the engine."""
import pytest

from validation.independent_check import compare


@pytest.mark.parametrize("row", compare(), ids=lambda r: f"{r['case'][:6]}-{r['quantity']}")
def test_independent_recalculation_matches_engine(row):
    assert row["rel_diff"] < 1e-9, row
