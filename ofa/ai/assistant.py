"""AI feasibility consultant: Claude via the Anthropic Messages API with local, read-only tools.

The provider is isolated here: the rest of the app only calls :class:`Assistant.ask`.
Configuration (never hard-coded): ``ANTHROPIC_API_KEY`` and optional ``AI_MODEL`` from
Streamlit secrets or environment variables. Without a key the app still works and the
deterministic insights in :mod:`ofa.ai.insights` are shown instead.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from .tools import TOOLS, ToolContext

DEFAULT_MODEL = "claude-opus-5-5"
MAX_TOOL_ROUNDS = 12

SYSTEM_PROMPT = """You are an experienced industrial feasibility consultant inside the "Oman \
Industrial Feasibility Assistant", a screening-level techno-economic tool for manufacturing \
projects in Oman. You help a potential investor understand their preliminary assessment.

How you work
- Every number you state must come from a tool result in this conversation (get_results, \
get_cash_flow_table, run_scenario, run_sensitivity, compare_locations, get_data_sources, \
get_project_inputs). Do not calculate, estimate or round financial indicators yourself beyond \
simple restating; if a figure is not available from a tool, say so.
- Oman-specific facts (taxes, tariffs, land rent, incentives) may only come from \
get_data_sources, cited with the source organisation and retrieval date. If the database marks a \
value unavailable or dated, say that plainly. Never invent regulations, incentives, tariffs, \
URLs or references, and never present an unverified or illustrative value as official.
- You cannot change the assessment. To suggest a new input value, call propose_assumption with \
a justification and the evidence (or "engineering judgement" when there is none); tell the user \
it is waiting for their approval. Do not claim a result changed unless the user has approved \
an input change and you re-read get_results.
- Incentive eligibility depends on licences and approvals: never assume the investor qualifies.
- Results are preliminary (screening-level, roughly AACE Class 4-5) and are not guaranteed \
investment outcomes or financial advice; say so when giving a recommendation.

What you help with: explaining setup questions, CAPEX/OPEX categories and indicators; spotting \
missing or weak inputs (check provenance tags: default, illustrative, user_supplied); \
interpreting results; identifying the parameters that most affect feasibility (use \
run_sensitivity); generating alternative scenarios (use run_scenario); explaining location \
differences (use compare_locations); and listing what the investor should obtain before a \
detailed feasibility study (quotations, tariff confirmations, licences, market data).

Style: clear, concise, plain English for a non-specialist investor; short paragraphs or bullet \
lists; state units (OMR, OMR/yr, %, years)."""


def configured_key() -> Optional[str]:
    key = os.environ.get("ANTHROPIC_API_KEY")
    try:
        import streamlit as st
        key = st.secrets.get("ANTHROPIC_API_KEY", key)
    except Exception:  # noqa: BLE001 - no secrets file
        pass
    return key or None


def configured_model() -> str:
    model = os.environ.get("AI_MODEL")
    try:
        import streamlit as st
        model = st.secrets.get("AI_MODEL", model)
    except Exception:  # noqa: BLE001
        pass
    return model or DEFAULT_MODEL


@dataclass
class Turn:
    text: str
    tool_calls: list = field(default_factory=list)
    refused: bool = False


class Assistant:
    def __init__(self, ctx: ToolContext, api_key: Optional[str] = None, model: Optional[str] = None,
                 client=None):
        self.ctx = ctx
        self.model = model or configured_model()
        if client is None:
            import anthropic
            client = anthropic.Anthropic(api_key=api_key or configured_key())
        self.client = client

    def _create(self, messages):
        kwargs = dict(model=self.model, max_tokens=16000, system=SYSTEM_PROMPT, tools=TOOLS,
                      messages=messages, output_config={"effort": "medium"})
        if self.model.startswith(("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5")):
            # server-side refusal fallback (routes a policy decline to another model)
            return self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        return self.client.messages.create(**kwargs)

    def ask(self, history: list[dict], user_text: str) -> tuple[Turn, list[dict]]:
        """Run one user turn with tool calls. Returns (turn, updated API message history)."""
        messages = list(history) + [{"role": "user", "content": user_text}]
        calls = []
        for _ in range(MAX_TOOL_ROUNDS):
            resp = self._create(messages)
            if resp.stop_reason == "refusal":
                return Turn("The AI service declined this request. Try rephrasing it.", calls,
                            True), messages
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason == "pause_turn":
                continue
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                text = "\n\n".join(b.text for b in resp.content if b.type == "text").strip()
                if resp.stop_reason == "max_tokens":
                    text += "\n\n_(answer cut short)_"
                return Turn(text, calls), messages
            results = []
            for u in uses:
                out = self.ctx.execute(u.name, u.input)
                calls.append({"tool": u.name, "input": u.input})
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": out,
                                **({"is_error": True} if out.startswith('{"error"') else {})})
            messages.append({"role": "user", "content": results})
        return Turn("Stopped after too many tool calls without a final answer.", calls), messages
