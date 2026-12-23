"""Collect everything a report needs in one object, computed once by the engine/analysis modules.
The PDF, Excel and PowerPoint exports all read this bundle, so they always agree with each other and with
the dashboard."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from ..ai.insights import interpret
from ..analysis import evidence, locations, scenarios, sensitivity
from ..analysis.levers import LEVERS, with_fuels
from ..data import lpg
from ..data.apply import apply_location
from ..data.registry import Registry
from ..engine import Results, evaluate
from ..environment import assessment as ea
from ..models import Project


@dataclass
class ReportBundle:
    project: Project
    results: Results
    registry: Registry
    generated: str
    location_report: list
    scenario_table: pd.DataFrame
    scenario_variations: dict
    tornado: pd.DataFrame
    tornado_base: Optional[float]
    tornado_swing: float
    location_table: Optional[pd.DataFrame]
    location_text: str
    insights: dict
    notes: list = field(default_factory=list)
    evidence: Optional[evidence.Evidence] = None
    fuel_table: Optional[pd.DataFrame] = None           # natural gas against LPG, when the plant burns one of them
    env: dict = field(default_factory=dict)            # environmental summary, impact register, CO2 options


def build(project: Project, registry: Registry, scenario_vars: dict | None = None,
          swing: float = 0.2, location_ids: list[str] | None = None) -> ReportBundle:
    _, loc_report = apply_location(project, registry, project.spec.location_id) \
        if project.spec.location_id else (project, [])
    r = evaluate(project)
    svars = scenario_vars or {k: v[:2] for k, v in scenarios.DEFAULT_VARIATIONS.items()}
    stable, _ = scenarios.run(project, svars)
    tor, base = (pd.DataFrame(), None)
    if r.value("npv") is not None:
        levers = with_fuels(project, [k for k in ["selling_price", "capex", "raw_material_price", "utilization",
                              "electricity_price", "gas_price", "labour_cost", "interest_rate"]
                  if k in LEVERS])
        tor, base = sensitivity.tornado(project, levers, swing)
    ids = location_ids or ([project.spec.location_id] + [x for x in project.spec.compare_locations
                                                         if x != project.spec.location_id])
    ids = [i for i in ids if i]
    ltab, ltext = None, "Location comparison not requested (only one location selected)."
    if len(ids) >= 2:
        ltab, _ = locations.compare(project, registry, ids)
        ltext = locations.recommendation(ltab).replace("**", "")
    fuel = None
    if (lpg.uses(project, "Natural gas") or lpg.uses(project, "LPG")) and project.spec.location_id:
        fuel = lpg.compare(project, registry, (project.fuel or {}).get("storage_days") or 7)
    env = ea.summary(project)
    env["register"] = ea.impact_register(project, env)
    env["options"] = ea.reduction_options(project, summ=env)
    return ReportBundle(project, r, registry, dt.datetime.now().strftime("%d %B %Y, %H:%M"),
                        loc_report, stable, svars, tor, base, swing, ltab, ltext,
                        interpret(project, r, registry), evidence=evidence.assess(project, r), env=env,
                        fuel_table=fuel)
