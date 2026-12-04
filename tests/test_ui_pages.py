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
