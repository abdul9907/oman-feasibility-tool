"""AI guardrails, tested offline with a fake client (no network, no key)."""
import json
from types import SimpleNamespace as NS

import pytest

from ofa.ai.assistant import Assistant
from ofa.ai.insights import interpret
from ofa.ai.tools import TOOLS, ToolContext
from ofa.data.registry import Registry
from ofa.engine import evaluate
from ofa.storage.projects import SAMPLES, load


@pytest.fixture()
def ctx():
    return ToolContext(load(sorted(SAMPLES.glob("*.json"))[0]), Registry(":memory:"))


def test_tool_schemas_valid():
    names = {t["name"] for t in TOOLS}
    assert {"get_results", "propose_assumption", "run_scenario"} <= names
    for t in TOOLS:
        assert t["input_schema"]["type"] == "object"


def test_results_tool_matches_engine(ctx):
    out = json.loads(ctx.execute("get_results", {}))
    assert out["indicators"]["npv"]["value"] == pytest.approx(evaluate(ctx.project).value("npv"), rel=1e-6)


def test_scenario_does_not_change_project(ctx):
    before = ctx.project.to_json()
    out = json.loads(ctx.execute("run_scenario", {"name": "x", "changes": [
        {"lever": "selling_price", "change_pct": -10}]}))
    assert out["scenario_result"]["NPV (OMR)"] < out["base"]["NPV (OMR)"]
    assert ctx.project.to_json() == before


def test_proposal_is_queued_not_applied(ctx):
    before = ctx.project.opex.maintenance_pct_fci
    out = json.loads(ctx.execute("propose_assumption", {"path": "opex.maintenance_pct_fci",
                                                        "value": 0.05, "justification": "j",
                                                        "evidence": "e"}))
    assert out["queued"] and ctx.project.opex.maintenance_pct_fci == before
    assert ctx.proposals[0]["status"] == "pending"


def test_invalid_proposal_path_returns_error(ctx):
    out = json.loads(ctx.execute("propose_assumption", {"path": "opex.nonexistent", "value": 1,
                                                        "justification": "", "evidence": ""}))
    assert "error" in out and not ctx.proposals


class FakeClient:
    """Calls get_results, then answers quoting the tool output."""
    def __init__(self):
        self.calls = 0
        self.messages = self
        self.beta = NS(messages=self)

    def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            return NS(stop_reason="tool_use", content=[
                NS(type="tool_use", id="t1", name="get_results", input={})])
        tool_out = json.loads(kw["messages"][-1]["content"][0]["content"])
        npv = tool_out["indicators"]["npv"]["value"]
        return NS(stop_reason="end_turn", content=[NS(type="text", text=f"NPV is {npv:,.0f} OMR")])


def test_assistant_loop_uses_engine_numbers(ctx):
    a = Assistant(ctx, client=FakeClient(), model="claude-opus-5-5")
    turn, hist = a.ask([], "What is my NPV?")
    assert f"{evaluate(ctx.project).value('npv'):,.0f}" in turn.text
    assert turn.tool_calls[0]["tool"] == "get_results"


def test_refusal_handled(ctx):
    c = NS(beta=NS(messages=NS(create=lambda **k: NS(stop_reason="refusal", content=[]))))
    turn, _ = Assistant(ctx, client=c, model="claude-opus-5-5").ask([], "x")
    assert turn.refused


def test_insights_without_ai(ctx):
    s = interpret(ctx.project, evaluate(ctx.project), ctx.registry)
    assert s["Result"] and s["Key drivers"]
