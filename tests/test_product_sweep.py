"""Sweep: every industry/product in the Quick Start list drafts, approves and evaluates consistently."""
import math

import pytest

from ofa.ai.drafter import apply_review, draft_project
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.defaults import INDUSTRIES
from ofa.engine.cashflow import evaluate
from ofa.knowledge import equipment as eq
from ofa.costing.equipment_list import cost_items
from ofa.ui import plant3d

PRODUCTS = [(ind, prod) for ind, ps in INDUSTRIES.items() for prod in ps]
LOCS = ["sohar_ic", "sezad_duqm", "salalah_fz"]
USER = {"elec_cost_reflective": 0.03, "natural_gas_industrial": 3.0, "land_salalah_fz": 1.0}


@pytest.fixture(scope="module")
def reg():
    return Registry(":memory:")


def _approve(d):
    rows = [dict(r, include=True) for r in d.proposals]
    return apply_review(d, rows, {m["id"]: USER.get(m["id"], 1.0) for m in d.missing})


@pytest.mark.parametrize("ind,prod", PRODUCTS, ids=[p[1][:20] for p in PRODUCTS])
def test_every_product_drafts_and_evaluates_everywhere(reg, ind, prod):
    d = draft_project(ind, prod, 100, "t/day", LOCS[0], reg)
    p = _approve(d)
    # the process steps, the recognised equipment family and the 3D sketch belong to the same process
    fam = eq.design_for(p)["family"]
    assert d.template_id != "generic", "every listed product must have its own library process"
    assert p.process.get("family") == fam and p.process["steps"]
    rows = cost_items(eq.design_for(p)["items"])
    fig = plant3d.figure(rows, eq.FAMILIES[fam]["steps"])
    drawn = [t.name for t in fig.data if t.type == "mesh3d"]
    assert all(r["name"] in drawn for r in rows if r["include"])
    for loc in LOCS:
        q, _ = apply_location(p.copy(), reg, loc)
        q.user_values.update(USER)
        q, _ = apply_location(q, reg, loc)
        r = evaluate(q)
        for k in ("tci", "msp"):
            v = r.value(k)
            assert v is not None and math.isfinite(v) and v > 0, (prod, loc, k, v)
        assert r.value("tci") > 0


def test_products_without_template_are_no_longer_one_identical_plant(reg):
    tcis = {}
    for ind, prod in PRODUCTS[::9]:
        d = draft_project(ind, prod, 100, "t/day", "sohar_ic", reg)
        q, _ = apply_location(_approve(d), reg, "sohar_ic")
        tcis[prod] = round(evaluate(q).value("tci"))
    # products of different processes must differ; before the fix 37 products had one TCI
    assert len(set(tcis.values())) >= 0.9 * len(tcis)


def test_family_equipment_rows_are_traceable(reg):
    d = draft_project("Building materials", "Glass bottles and jars", 200, "t/day", "sohar_ic", reg)
    eqrows = [r for r in d.proposals if r["group"] == "Equipment (delivered cost)"]
    assert eqrows and all(r["status"].startswith(("Correlation:", "Screening cost:")) for r in eqrows), {r["status"] for r in eqrows}
    p = _approve(d)
    tags = {v for k, v in p.provenance.items() if k.startswith("capex.equipment[")}
    assert any(t.startswith("correlation:") for t in tags)
    assert p.equipment_design["family"] == "glass_container"


def test_excluding_a_drafted_item_keeps_design_in_step(reg):
    d = draft_project("Building materials", "Glass bottles and jars", 200, "t/day", "sohar_ic", reg)
    rows = [dict(r, include=True) for r in d.proposals]
    first = next(r for r in rows if r["group"] == "Equipment (delivered cost)")
    for r in rows:
        if r["list_key"] == first["list_key"]:
            r["include"] = False
    p = apply_review(d, rows, {m["id"]: USER.get(m["id"], 1.0) for m in d.missing})
    assert p.equipment_design["items"][0]["include"] is False
    from ofa.costing.equipment_list import has_cost
    assert [e.name for e in p.capex.equipment] == [i["name"] for i in p.equipment_design["items"][1:] if has_cost(i)]
