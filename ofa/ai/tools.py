"""Tools the AI assistant may call. All are READ-ONLY with respect to the live project.

* Numbers always come from the deterministic engine (``evaluate``), never from the model.
* ``run_scenario`` works on a copy of the project.
* ``propose_assumption`` only queues a suggestion; the user must approve it in the UI before it
  changes the assessment.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

from ..analysis import locations as loc_mod
from ..analysis import sensitivity
from ..analysis.levers import LEVERS, apply_lever, metrics
from ..data.registry import Registry
from ..engine import evaluate
from ..models import InputError, Project, get_path

TOOLS = [
    {"name": "get_project_inputs",
     "description": "Return the current project inputs (specification, CAPEX, OPEX, revenue, tax, "
                    "financing) and the provenance tag of each input (sourced / user_supplied / "
                    "default / illustrative...). Use it to identify missing or weak inputs.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "get_results",
     "description": "Return every economic indicator calculated by the deterministic engine, with "
                    "its formula, unit and inputs, plus CAPEX and OPEX breakdowns and engine "
                    "warnings. Always quote numbers from this tool; never compute them yourself.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "get_cash_flow_table",
     "description": "Return the year-by-year cash-flow table (revenue, OPEX, depreciation, tax, "
                    "net profit, project and equity cash flows).",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "run_scenario",
     "description": "Evaluate a what-if scenario on a COPY of the project by applying relative "
                    "changes to named levers. Does not change the user's assessment. Levers: "
                    + ", ".join(f"{k} ({v})" for k, v in LEVERS.items()),
     "input_schema": {"type": "object", "properties": {
         "name": {"type": "string", "description": "Short scenario name"},
         "changes": {"type": "array", "items": {"type": "object", "properties": {
             "lever": {"type": "string", "enum": list(LEVERS)},
             "change_pct": {"type": "number", "description": "Relative change in percent, e.g. -10"}},
             "required": ["lever", "change_pct"], "additionalProperties": False}}},
         "required": ["name", "changes"], "additionalProperties": False}},
    {"name": "run_sensitivity",
     "description": "Tornado ranking: change each lever by ±swing_pct one at a time and report "
                    "the effect on project NPV, sorted by influence.",
     "input_schema": {"type": "object", "properties": {
         "levers": {"type": "array", "items": {"type": "string", "enum": list(LEVERS)}},
         "swing_pct": {"type": "number"}}, "required": ["levers", "swing_pct"],
         "additionalProperties": False}},
    {"name": "compare_locations",
     "description": "Evaluate the same project at several Omani locations (ids from "
                    "get_data_sources) and report tariffs, incentives, NPV, IRR and data gaps.",
     "input_schema": {"type": "object", "properties": {
         "location_ids": {"type": "array", "items": {"type": "string"}}},
         "required": ["location_ids"], "additionalProperties": False}},
    {"name": "get_data_sources",
     "description": "Return Oman database entries (value, unit, source organisation, URL, "
                    "retrieval date, conditions, status) and the list of locations with their "
                    "incentives. These are the ONLY Oman-specific facts you may cite.",
     "input_schema": {"type": "object", "properties": {
         "category": {"type": "string", "description": "Optional filter, e.g. Tax, Electricity, Land"}},
         "additionalProperties": False}},
    {"name": "propose_assumption",
     "description": "Suggest a value for ONE project input. The suggestion is queued for the user "
                    "to approve or reject; it does NOT change the assessment. Give a "
                    "justification and say what evidence supports it (or that it is a judgement "
                    "call). Never propose Oman tariffs/taxes that are not in get_data_sources.",
     "input_schema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Dotted input path, e.g. opex.maintenance_pct_fci"},
         "value": {"type": "number"},
         "justification": {"type": "string"},
         "evidence": {"type": "string", "description": "Source or 'engineering judgement'"}},
         "required": ["path", "value", "justification", "evidence"], "additionalProperties": False}},
]


def _clean(x):
    if isinstance(x, float):
        return None if not math.isfinite(x) else round(x, 6)
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


@dataclass
class ToolContext:
    project: Project
    registry: Registry
    proposals: list = field(default_factory=list)

    def execute(self, name: str, args: dict) -> str:
        try:
            out = getattr(self, "_" + name)(**(args or {}))
        except (InputError, KeyError, ValueError, TypeError, AttributeError, IndexError) as exc:
            return json.dumps({"error": str(exc)})
        return json.dumps(_clean(out), default=str)

    # -- tools -------------------------------------------------------------------------
    def _get_project_inputs(self):
        d = self.project.to_dict()
        return {"inputs": d, "provenance": self.project.provenance}

    def _get_results(self):
        r = evaluate(self.project)
        return {"indicators": {k: {"name": i.name, "value": i.value, "unit": i.unit,
                                   "formula": i.formula, "method": i.method}
                               for k, i in r.indicators.items()},
                "capex_breakdown_omr": r.capex.categories,
                "opex_breakdown_omr_per_yr": r.opex_breakdown,
                "unit_cost_breakdown": r.unit_cost, "base_unit": r.base_unit,
                "steady_state_year": r.steady_year, "warnings": r.warnings,
                "irr_note": r.irr_project.message}

    def _get_cash_flow_table(self):
        r = evaluate(self.project, compute_msp=False)
        cols = ["year", "operating_year", "phase", "utilization", "saleable_production", "revenue", "opex", "depreciation",
                "interest", "corporate_tax", "net_profit", "project_cash_flow",
                "cumulative_project_cf", "equity_cash_flow"]
        return r.table[cols].round(2).to_dict("records")

    def _run_scenario(self, name, changes):
        p = self.project.copy()
        for c in changes:
            p = apply_lever(p, c["lever"], float(c["change_pct"]) / 100)
        base = metrics(evaluate(self.project))
        new = metrics(evaluate(p))
        return {"scenario": name, "changes": changes, "base": base, "scenario_result": new,
                "note": "Evaluated on a copy; the user's assessment is unchanged."}

    def _run_sensitivity(self, levers, swing_pct):
        df, base = sensitivity.tornado(self.project, levers, abs(float(swing_pct)) / 100)
        return {"base_npv": base, "ranking": df.to_dict("records")}

    def _compare_locations(self, location_ids):
        df, _ = loc_mod.compare(self.project, self.registry, location_ids)
        return {"table": df.to_dict("records"), "recommendation_text": loc_mod.recommendation(df)}

    def _get_data_sources(self, category=None):
        return {"parameters": self.registry.parameters(category=category),
                "locations": self.registry.locations()}

    def _propose_assumption(self, path, value, justification, evidence):
        current = get_path(self.project, path)      # raises if path is invalid
        if isinstance(current, (list, dict)) or (current is not None and
                                                 not isinstance(current, (int, float))):
            raise ValueError(f"'{path}' is not a numeric input")
        prop = {"path": path, "current": current, "value": float(value),
                "justification": justification, "evidence": evidence, "status": "pending"}
        self.proposals.append(prop)
        return {"queued": True, "message": "Queued for the user's approval. The assessment has "
                                           "NOT changed."}
