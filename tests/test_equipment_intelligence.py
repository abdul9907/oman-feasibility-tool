"""Process recognition, typed equipment drafting, costed equipment lists and the 3D sketch."""
import json
from types import SimpleNamespace

import pytest

from ofa.costing.correlations import CORRELATIONS
from ofa.costing.equipment_list import (STATUS_CORR, STATUS_MISSING, STATUS_QUOTE, apply_to_project, cost_items,
                                        totals)
from ofa.knowledge import equipment as eq
from ofa.models import Project
from ofa.ui import process3d


@pytest.mark.parametrize("product,industry,family", [
    ("Quicklime (CaO)", "", "lime_calcination"), ("Hydrated lime (Ca(OH)₂)", "", "lime_hydration"),
    ("Methanol", "", "syngas_methanol"), ("Urea (granular)", "", "urea"), ("Sulphuric acid 98 %", "", "sulfuric_acid"),
    ("Green hydrogen", "energy", "hydrogen"), ("Caustic soda", "chemicals", "chlor_alkali"),
    ("NPK fertilizer", "agro", "fertilizer_granulation"), ("Biodiesel from used cooking oil", "", "biodiesel"),
    ("Fuel ethanol from dates", "", "fermentation"), ("Silica sand", "mining", "minerals"),
    ("Liquid detergent", "", "liquid_blending"), ("Camel milk powder", "food", "food_processing"),
    ("Ammonia", "", "ammonia"), ("Base oil re-refining", "", "refining_distillation"),
])
def test_recognition(product, industry, family):
    assert eq.recognize(product, industry)["family"] == family


def test_unknown_process_falls_back_and_says_so():
    r = eq.recognize("Widget", "")
    assert r["family"] == "generic_fluid" and "fallback" in r["how"]
    assert eq.recognize("Widget flakes", "")["family"] == "generic_solid"
    assert eq.recognize("Clay bricks", "")["family"] == "ceramics"


def test_every_family_drafts_valid_items_at_small_and_large_rates():
    for fid, F in eq.FAMILIES.items():
        assert F["steps"] and len(F["steps"]) == 6, fid
        for tph in (0.2, 10, 120):
            items = eq.draft_equipment(fid, tph)
            assert items
            for it in items:
                assert it["kind"] in eq.SHAPES and 0 <= it["step"] <= 5
                if it["correlation"]:
                    assert it["correlation"] in CORRELATIONS and it["size_basis"] == eq.SIZE_DRAFT
                    assert set(it["params"]) == {k for k, *_ in CORRELATIONS[it["correlation"]].params}


def test_large_duties_are_split_into_parallel_units_inside_range():
    items = {i["name"]: i for i in eq.draft_equipment("syngas_methanol", 125)}
    comp = items["Syngas compressor"]
    assert comp["quantity"] >= 2 and "parallel" in comp["size_rule"]
    rows = cost_items([comp])
    assert rows[0]["warnings"] == []


def test_quote_only_items_get_no_cost_until_quoted():
    items = eq.draft_equipment("lime_calcination", 25)
    rows = cost_items(items)
    kiln = next(r for r in rows if r["kind"] == "kiln")
    assert kiln["status"] == STATUS_MISSING and kiln["delivered_usd"] is None
    assert "Shaft / rotary kiln with burners" in totals(rows)["missing"]
    for it in items:
        if it["correlation"] is None:
            it["quote_usd"] = 1_000_000
    rows = cost_items(items)
    assert totals(rows)["missing"] == []
    assert any(r["status"] == STATUS_QUOTE for r in rows)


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
    rows = cost_items(p.equipment_design["items"])
    with pytest.raises(ValueError, match="quotation"):
        apply_to_project(p, rows)
    for it in p.equipment_design["items"]:
        if not it["correlation"]:
            it["quote_usd"] = 500_000
    rows = cost_items(p.equipment_design["items"])
    names = apply_to_project(p, rows)
    assert len(p.capex.equipment) == len(names) == len(rows)
    crusher = next(i for i, e in enumerate(p.capex.equipment) if e.name == "Primary crusher")
    assert p.provenance[f"capex.equipment[{crusher}].cost"] == "correlation:hammer_mill"
    assert "4310" in p.notes[f"capex.equipment[{crusher}].cost"]
    kiln = next(i for i, e in enumerate(p.capex.equipment) if "kiln" in e.name)
    assert p.provenance[f"capex.equipment[{kiln}].cost"] == "user_supplied"
    assert p.capex.equipment[kiln].cost == 500_000 and p.capex.equipment[kiln].currency == "USD"
    # the design survives a JSON round trip
    q = Project.from_json(p.to_json())
    assert q.equipment_design["items"][0]["name"] == p.equipment_design["items"][0]["name"]


def test_engine_uses_the_applied_costs():
    from ofa.engine.capex import equipment_cost_omr
    p = _project()
    p.equipment_design = eq.new_design(p)
    for it in p.equipment_design["items"]:
        if not it["correlation"]:
            it["include"] = False
    rows = cost_items(p.equipment_design["items"])
    apply_to_project(p, rows)
    total_usd = sum(r["delivered_usd"] for r in rows if r["include"])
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


def test_3d_figure_draws_every_item_with_hover_text():
    rows = cost_items(eq.draft_equipment("syngas_methanol", 30))
    fig = process3d.figure(rows, eq.FAMILIES["syngas_methanol"]["steps"], "test")
    hover = [t for t in fig.data if getattr(t, "name", None) == "equipment"][0]
    assert len(hover.hovertext) == len(rows)
    assert any("Quotation needed" in h or "quotation" in h for h in hover.hovertext)
    assert sum(1 for t in fig.data if t.type == "mesh3d") > len(rows)
    # isometric: orthographic projection, true-scale aspect ratio, flat shading, outlines and a pipe rack
    sc = fig.layout.scene
    assert sc.camera.projection.type == "orthographic" and sc.aspectmode == "manual"
    meshes = [t for t in fig.data if t.type == "mesh3d"]
    assert all(t.flatshading for t in meshes)
    assert any(t.type == "scatter3d" and t.mode == "lines" and t.line.color == process3d.EDGE for t in fig.data)
    assert any(t.type == "scatter3d" and t.mode == "lines" and t.line.color == process3d.PIPE for t in fig.data)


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
    assert "electrolyser" in kinds and "ASU" in labels and "Ammonia converter" in labels
    fig = process3d.figure(rows, eq.FAMILIES["green_ammonia"]["steps"])
    hover = [t for t in fig.data if getattr(t, "name", None) == "equipment"][0]
    assert len(hover.hovertext) == len(rows)


def test_every_shape_kind_renders():
    for k in eq.SHAPES:
        traces, top, foot = process3d.shape({"kind": k, "name": k, "params": {}}, 0, 0, "#888888")
        assert traces and top > 0 and foot > 0


def test_product_rate_handles_daily_and_count_units():
    p = Project()
    p.spec.capacity_value, p.spec.capacity_unit = 250, "t/day"
    assert eq.annual_tonnes(p) == pytest.approx(250 * 330)
    assert eq.product_rate_tph(eq.annual_tonnes(p), 24, 330) == pytest.approx(250 / 24)
    p.spec.capacity_value, p.spec.capacity_unit = 1000, "units/day"
    assert eq.annual_tonnes(p) == pytest.approx(1000 * 330 * 0.0005)
