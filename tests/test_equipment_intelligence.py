"""Process recognition, typed equipment drafting, costed equipment lists and the 3D sketch."""
import json
from types import SimpleNamespace

import pytest

from ofa.costing.correlations import CORRELATIONS
from ofa.costing.equipment_list import (STATUS_ALLOWANCE, STATUS_CORR, STATUS_FACTOR, STATUS_MISSING, STATUS_QUOTE, STATUS_SCREEN,
                                        apply_to_project, cost_items, has_cost, totals)
from ofa.knowledge import equipment as eq
from ofa.models import Project
from ofa.ui import machines, plant3d


@pytest.mark.parametrize("product,industry,family", [
    ("Quicklime (CaO)", "", "lime_calcination"), ("Hydrated lime (Ca(OH)₂)", "", "lime_hydration"),
    ("Methanol", "", "syngas_methanol"), ("Urea (granular)", "", "urea"), ("Sulphuric acid 98 %", "", "sulfuric_acid"),
    ("Green hydrogen", "energy", "hydrogen_elec"), ("Caustic soda", "chemicals", "chlor_alkali"),
    ("NPK fertilizer", "agro", "fertilizer_granulation"), ("Biodiesel from used cooking oil", "", "biodiesel"),
    ("Fuel ethanol from dates", "", "ethanol_ferm"), ("Silica sand", "mining", "silica_sand"),
    ("Liquid detergent", "", "liquid_blend"), ("Camel milk powder", "food", "milk_powder"),
    ("Ammonia", "", "ammonia"), ("Base oil re-refining", "", "used_oil"),
])
def test_recognition(product, industry, family):
    assert eq.recognize(product, industry)["family"] == family


def test_unknown_process_falls_back_and_says_so():
    r = eq.recognize("Widget", "")
    assert r["family"] == "generic_fluid" and "fallback" in r["how"]
    assert eq.recognize("Widget flakes", "")["family"] == "generic_solid"
    assert eq.recognize("Clay bricks", "")["family"] == "brick"


def test_every_family_drafts_valid_items_at_small_and_large_rates():
    for fid, F in eq.FAMILIES.items():
        assert 3 <= len(F["steps"]) <= 9, fid
        for tph in (0.2, 10, 120):
            items = eq.draft_equipment(fid, tph)
            assert items
            for it in items:
                assert it["kind"] in eq.SHAPES and -1 <= it["step"] < len(F["steps"])
                if it["correlation"]:
                    assert it["correlation"] in CORRELATIONS and it["size_basis"] == eq.SIZE_DRAFT
                    assert set(it["params"]) == {k for k, *_ in CORRELATIONS[it["correlation"]].params}


def test_large_duties_are_split_into_parallel_units_inside_range():
    items = {i["name"]: i for i in eq.draft_equipment("syngas_methanol", 125)}
    comp = items["Steam reformer furnace"]
    assert comp["quantity"] >= 2 and "parallel" in comp["size_rule"]
    rows = cost_items([comp])
    assert rows[0]["warnings"] == []


def test_quote_only_items_get_no_cost_until_quoted():
    items = eq.draft_equipment("lime_calcination", 25)
    rows = cost_items(items)
    # the kiln has no open cost equation: it gets a screening reference cost that says so, never a "published" one
    kiln = next(r for r in rows if r["kind"] == "kiln")
    assert kiln["status"] == STATUS_SCREEN and "engineering estimate" in kiln["source"]
    assert {r["status"] for r in rows} <= {STATUS_CORR, STATUS_SCREEN, STATUS_ALLOWANCE, STATUS_FACTOR}
    # an item the user adds without a machine type of the database has no cost until quoted
    items.append(dict(name="Special mill", kind="other", correlation=None, params={}, quantity=1, step=2))
    rows = cost_items(items)
    assert rows[-1]["status"] == STATUS_MISSING and rows[-1]["delivered_usd"] is None
    assert totals(rows)["missing"] == ["Special mill"]
    items[-1]["quote_usd"] = 1_000_000
    rows = cost_items(items)
    assert totals(rows)["missing"] == [] and rows[-1]["status"] == STATUS_QUOTE


def _project():
    p = Project()
    p.meta.product = "Quicklime (CaO)"
    p.spec.capacity_value = 198_000
    p.fx_rates["USD"] = 0.3845
    return p


def test_apply_refuses_gaps_then_writes_traceable_lines():
    p = _project()
    p.equipment_design = eq.new_design(p)
    assert p.equipment_design["family"] == "lime_calcination"
    kiln_item = next(i for i in p.equipment_design["items"] if i["kind"] == "kiln")
    kiln_item.update(correlation=None, params={})
    rows = cost_items(p.equipment_design["items"])
    with pytest.raises(ValueError, match="quotation"):
        apply_to_project(p, rows)
    kiln_item["quote_usd"] = 500_000
    rows = cost_items(p.equipment_design["items"])
    names = apply_to_project(p, rows)
    assert len(p.capex.equipment) == len(names) == sum(r["status"] != STATUS_FACTOR for r in rows)
    crusher = next(i for i, e in enumerate(p.capex.equipment) if e.name == "Jaw crusher")
    assert p.provenance[f"capex.equipment[{crusher}].cost"] == "correlation:jaw"
    assert "CEPCI" in p.notes[f"capex.equipment[{crusher}].cost"]
    kiln = next(i for i, e in enumerate(p.capex.equipment) if e.name == kiln_item["name"])
    assert p.provenance[f"capex.equipment[{kiln}].cost"] == "user_supplied"
    assert p.capex.equipment[kiln].cost == 500_000 and p.capex.equipment[kiln].currency == "USD"
    # the design survives a JSON round trip
    q = Project.from_json(p.to_json())
    assert q.equipment_design["items"][0]["name"] == p.equipment_design["items"][0]["name"]


def test_engine_uses_the_applied_costs():
    from ofa.engine.capex import equipment_cost_omr
    p = _project()
    p.equipment_design = eq.new_design(p)
    rows = cost_items(p.equipment_design["items"])
    apply_to_project(p, rows)
    total_usd = sum(r["delivered_usd"] or 0 for r in rows if r["include"])
    total_omr = sum(equipment_cost_omr(e, p.fx_rates, 0) for e in p.capex.equipment)
    assert total_omr == pytest.approx(total_usd * 0.3845, rel=1e-3)


def test_claude_answer_is_validated_and_never_carries_costs():
    answer = {"items": [
        {"name": "Reactor", "kind": "reactor", "correlation": "reactor_agitated",
         "params": {"diameter": 2, "height": 3, "pressure": 4, "agitator_kw": 10}, "quantity": 2, "step": 2,
         "cost": 99},
        {"name": "Bad", "kind": "tank", "correlation": "tank_cone_roof", "params": {"volume": -1}},
        {"name": "Mystery unit", "kind": "spaceship", "correlation": "not_real"},
    ]}
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(text=json.dumps(answer))])))
    items = eq.claude_equipment("stirred reaction", 2.0, client=client)
    assert [i["name"] for i in items] == ["Reactor", "Mystery unit"]
    assert items[0]["size_basis"] == eq.CLAUDE_SIZE_DRAFT and "cost" not in items[0]
    assert items[1]["correlation"] is None and items[1]["kind"] == "other"


def _machines(fig, rows):
    """The mesh of every machine by name."""
    names = {r["name"] for r in rows}
    return {t.name: t for t in fig.data if t.type == "mesh3d" and t.name in names}


@pytest.mark.parametrize("view", ["site", "process"])
def test_3d_figure_draws_every_item_with_hover_text(view):
    items = eq.draft_equipment("syngas_methanol", 30) + [dict(name="Unknown unit", kind="other", correlation=None, params={}, quantity=1, step=2)]
    rows = cost_items(items)
    fig = plant3d.figure(rows, eq.FAMILIES["syngas_methanol"]["steps"], "test", view=view)
    drawn = _machines(fig, rows)
    if view == "site":
        assert set(drawn) == {r["name"] for r in rows}
        assert "plant cost factors" in drawn["Cooling tower"].text
    assert "quotation needed" in drawn["Unknown unit"].text and "Step 3" in drawn["Unknown unit"].text
    assert all("Drawn" in t.text for t in drawn.values())
    # isometric: orthographic projection, one scale for the three axes, flat shading, outlines
    sc = fig.layout.scene
    assert sc.camera.projection.type == "orthographic" and sc.aspectmode == "manual"
    k = [(getattr(sc.aspectratio, a) / (sc[f"{a}axis"].range[1] - sc[f"{a}axis"].range[0])) for a in "xyz"]
    assert max(k) == pytest.approx(min(k), rel=1e-6)
    assert all(t.flatshading for t in fig.data if t.type == "mesh3d")
    assert any(t.type == "scatter3d" and t.mode == "lines" and t.line.color == plant3d.EDGE for t in fig.data)
    assert any(t.name == "connections" for t in fig.data)


def test_green_ammonia_sketch_has_electrolyser_asu_and_converter():
    from ofa.ai.drafter import draft_project
    from ofa.data.registry import Registry
    d = draft_project("Chemicals and petrochemicals", "Green ammonia", 300, "t/day", "sezad_duqm", Registry())
    assert d.template_id == "green_ammonia"
    names = [m.name for m in d.project.opex.materials]
    assert any("Electricity" in n for n in names) and any("water" in n.lower() for n in names)
    rec = eq.recognize("Green ammonia", "Chemicals and petrochemicals")
    assert rec["family"] == "green_ammonia"
    rows = cost_items(eq.new_design(d.project)["items"])
    kinds = {r["kind"] for r in rows}
    labels = " ".join(r["name"] for r in rows)
    assert "electrolyser" in kinds and "ASU cold box" in labels and "onverter" in labels, labels
    assert set(_machines(plant3d.figure(rows, eq.FAMILIES["green_ammonia"]["steps"]), rows)) == {r["name"] for r in rows}


def test_every_machine_type_is_drawn_at_its_own_size():
    """Each type has its own drawing, stands on the ground and fills about the stated length, width and height."""
    for c in CORRELATIONS.values():
        assert machines.machine(c.kind) is not machines.other or c.kind == "other", c.kind
        lo, hi = c.unit_range or (c.params[0][3],) * 2
        heights = []
        for size in (lo, hi):
            m, (l, w, h, _) = machines.draw(dict(kind=c.kind, correlation=c.id, params={**{k: d for k, _, _, d in c.params}, c.params[0][0]: size}))
            x0, x1, y0, y1, z0, z1 = m.bounds()
            assert m.f and len(m.f) == len(m.c)
            assert z0 >= -0.05 and 0.35 < z1 <= 2.6 * h + 3, (c.id, size, z1, h)
            assert 0.3 * l < x1 - x0 <= 1.9 * l + 4 and y1 - y0 <= 2.2 * w + 4, (c.id, size)
            heights.append((x1 - x0) * (z1 - z0))
        assert heights[1] >= 0.99 * heights[0], c.id                                  # a larger machine is never drawn smaller


def test_every_shape_kind_renders():
    for k in eq.SHAPES:
        m, (l, w, h, _) = machines.draw({"kind": k, "name": k, "params": {}})
        assert m.f and min(l, w, h) > 0
    assert has_cost({"correlation": None})


@pytest.mark.parametrize("view", ["site", "process"])
def test_no_plant_layout_has_machines_inside_each_other(view):
    for fid in eq.FAMILIES:
        blocks = plant3d.arrange(eq.draft_equipment(fid, 5.0), view)["blocks"]
        for i, a in enumerate(blocks):
            for b in blocks[i + 1:]:
                apart = abs(a.x - b.x) >= (a.bl + b.bl) / 2 - 0.05 or abs(a.y - b.y) >= (a.bw + b.bw) / 2 - 0.05
                assert apart, (fid, a.row["name"], b.row["name"])


def test_product_rate_handles_daily_and_count_units():
    p = Project()
    p.spec.capacity_value, p.spec.capacity_unit = 250, "t/day"
    assert eq.annual_tonnes(p) == pytest.approx(250 * 330)
    assert eq.product_rate_tph(eq.annual_tonnes(p), 24, 330) == pytest.approx(250 / 24)
    p.spec.capacity_value, p.spec.capacity_unit = 1000, "units/day"
    assert eq.annual_tonnes(p) == pytest.approx(1000 * 330 * 0.0005)
