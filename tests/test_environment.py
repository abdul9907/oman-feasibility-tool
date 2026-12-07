"""Environmental assessment: inventory, Oman limits (cited), exceedance -> corrective measure."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ofa.ai.drafter import apply_review, draft_project
from ofa.data.registry import Registry
from ofa.environment import assessment as ea
from ofa.environment.regulations import AIR_LIMITS, MARINE_LIMITS, SOURCES, STACK_MIN_M
from ofa.storage.projects import SAMPLES, load

ROOT = Path(__file__).resolve().parents[1]


def _case(prefix):
    return load(sorted(SAMPLES.glob(f"{prefix}*.json"))[0])


def test_every_limit_is_tied_to_a_cited_source():
    assert all(s["url"].startswith("https://") for s in SOURCES.values())
    # values as printed in MD 118/2004 (g/m³ × 1000)
    lim = {(c, k): v for c, d in AIR_LIMITS.items() for k, _, v, _ in d["rows"]}
    assert lim[("lime", "dust_kiln")] == 100 and lim[("lime", "co")] == 50
    assert lim[("cement", "so2")] == 35 and lim[("fertilizer", "nh3")] == 20
    assert lim[("gas_firing", "no2")] == 150 and lim[("general", "dust")] == 50
    assert STACK_MIN_M["cement_kiln"][1] == 40 and STACK_MIN_M["boiler_gas"][1] == 15
    assert dict((k, l) for k, _, l, _, _ in MARINE_LIMITS)["oil"] == 15


def test_hydration_plant_checks_only_slaking_and_handling_dust():
    p = _case("case_d")
    rows = ea.air_check(p, design={})
    assert {r["pollutant"] for r in rows} == {"Particulates, slaking (hydration)",
                                             "Particulates, ancillary (crushing, handling)"}
    assert all(r["status"] == "Exceeds limit" and "Bag" in r["measure"] for r in rows)


def test_design_values_clear_the_exceedance():
    p = _case("case_d")
    rows = ea.air_check(p, design={"lime.dust_slaking": 20, "lime.dust_ancillary": 30})
    assert all(r["status"] == "Within limit" and not r["measure"] for r in rows)
    rows = ea.air_check(p, design={"lime.dust_slaking": 150})
    r = [x for x in rows if x["key"] == "lime.dust_slaking"][0]
    assert r["status"] == "Exceeds limit" and r["removal_needed"] == pytest.approx(1 - 100 / 150)


def test_quicklime_kiln_gets_combustion_co2_process_co2_and_gas_firing_limits():
    p = _case("case_a")
    inv = {r["item"]: r for r in ea.inventory(p, {})}
    out, _ = ea.actual_output(p)
    assert inv["CO₂ from calcination"]["amount"] == pytest.approx(0.785 * out, rel=1e-3)
    assert inv["CO₂ from natural gas"]["amount"] > 0
    cats = ea.categories(p)
    assert "lime" in cats and "gas_firing" in cats
    co2 = [r for r in ea.air_check(p, {}) if r["key"] == "gas_firing.co2"][0]
    assert co2["status"] == "Confirm with authority"


def test_green_ammonia_is_checked_for_ammonia_and_has_no_combustion_co2():
    d = draft_project("Chemicals and petrochemicals", "Green ammonia", 300, "t/day", "sezad_duqm", Registry(":memory:"))
    p = apply_review(d, [dict(r, include=True) for r in d.proposals], {m["id"]: 0.03 for m in d.missing})
    assert ea.categories(p) == ["fertilizer"]
    rows = ea.air_check(p, {})
    assert [r["pollutant"] for r in rows] == ["Ammonia"] and "scrubber" in rows[0]["measure"]
    inv = ea.inventory(p, {"grid_factor": 0.4})
    assert not any(r["item"] == "CO₂ from natural gas" for r in inv)
    grid = [r for r in inv if "electricity" in r["item"]][0]
    assert grid["amount"] > 0


def test_methanol_gas_co2_subtracts_carbon_in_product():
    d = draft_project("Chemicals and petrochemicals", "Methanol", 1000, "t/day", "sohar_ic", Registry(":memory:"))
    p = apply_review(d, [dict(r, include=True) for r in d.proposals], {m["id"]: 3.0 for m in d.missing})
    inv = {r["item"]: r for r in ea.inventory(p, {})}
    out, _ = ea.actual_output(p)
    per_t = inv["CO₂ from natural gas"]["amount"] / out
    assert 0.2 < per_t < 0.6                                  # 30 MMBtu × 0.0592 − 1.374
    assert "CO₂ (flue gas)" not in inv                        # not double counted


def test_stack_and_marine_checks():
    p = _case("case_a")
    s = ea.stack_check(p, {"stack_height_m": 12})
    assert s["status"] == "Exceeds limit" and "15.0 m" in s["measure"]
    m = {r["key"]: r for r in ea.marine_check({"ph": 9.5, "oil": 10, "dt": 12})}
    assert m["ph"]["status"] == "Exceeds limit" and m["oil"]["status"] == "Within limit"
    assert m["dt"]["measure"] and m["bod5"]["status"] == "Not assessed"


def test_environment_settings_survive_save_and_load():
    from ofa.models import Project
    p = _case("case_d")
    p.environment = {"grid_factor": 0.45, "design": {"lime.dust_slaking": 20}}
    q = Project.from_json(p.to_json())
    assert q.environment == p.environment


def test_page_saves_design_values():
    at = AppTest.from_file(str(ROOT / "pages" / "16_Environmental_Assessment.py"), default_timeout=120)
    at.session_state["project"] = _case("case_d")
    at.run()
    assert not at.exception
    assert any("exceeded" in w.value for w in at.warning)
