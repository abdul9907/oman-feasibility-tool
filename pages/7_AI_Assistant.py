"""AI feasibility consultant (optional) + deterministic insights (always available)."""
import datetime as dt

import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.ai.assistant import Assistant, configured_key, configured_model
from ofa.ai.insights import interpret
from ofa.ai.offline import SUGGESTIONS
from ofa.ai.offline import answer as offline_answer
from ofa.ai.tools import ToolContext
from ofa.models import get_path, set_path
from ofa.ui.state import page, registry, require_results, set_project

page("AI assistant", "An AI consultant that reads the engine's results. It explains, questions "
     "and proposes; it never calculates results or changes your inputs without your approval. "
     "It works offline; an API key adds open-ended answers from Claude.", "🤖")
r = require_results()
p = st.session_state["project"]
reg = registry()

left, right = st.columns([1, 1.25], gap="large")
with left:
    st.subheader("Automatic insights")
    st.caption("Generated directly from the engine results by the built-in (offline) assistant.")
    for section, items in interpret(p, r, reg).items():
        if items:
            st.markdown(f"**{section}**")
            for it in items:
                st.markdown(f"- {it}")

with right:
    st.subheader("Ask the consultant")
    key = configured_key() or st.session_state.get("user_api_key")
    st.markdown("Mode: **Claude (" + configured_model() + ")**" if key else
                "Mode: **Offline assistant** — answers from your engine results and the built-in knowledge "
                "base. Add an API key below for open-ended questions.")
    with st.expander("AI settings" + (" (Claude connected)" if key else " (optional API key)"), expanded=False):
        st.caption(f"Model: `{configured_model()}`. Configure ANTHROPIC_API_KEY / AI_MODEL in "
                   "`.streamlit/secrets.toml` or environment variables. A key typed here is kept "
                   "only in this browser session and never saved. Only the current project's "
                   "inputs and results are sent to the AI service.")
        if not configured_key():
            k = st.text_input("Anthropic API key (session only)", type="password")
            if k:
                st.session_state["user_api_key"] = k
                key = k
    proposals = st.session_state.setdefault("ai_proposals", [])
    hist = st.session_state.setdefault("ai_history", [])
    for role, text in st.session_state.setdefault("ai_display", []):
        st.chat_message(role).markdown(text)
    suggestions = SUGGESTIONS
    cols = st.columns(3)
    clicked = None
    for i, sug in enumerate(suggestions):
        if cols[i % 3].button(sug, key=f"sg{i}", use_container_width=True):
            clicked = sug
    q = st.chat_input("Ask about your project...") or clicked
    if q:
        st.chat_message("user").markdown(q)
        if not key:
            with st.spinner("Working it out from the engine results..."):
                answer = offline_answer(q, p, r, reg) + "\n\n*Answered by the offline assistant*"
        else:
            ctx = ToolContext(p, reg, proposals)
            with st.spinner("Consulting (the assistant is querying the calculation engine)..."):
                try:
                    turn, hist = Assistant(ctx, api_key=key).ask(hist, q)
                    st.session_state["ai_history"] = hist
                    answer = turn.text + ("\n\n*Tools used: " +
                                          ", ".join(c["tool"] for c in turn.tool_calls) + "*"
                                          if turn.tool_calls else "")
                except Exception as exc:  # noqa: BLE001 - fall back to the offline assistant
                    answer = (offline_answer(q, p, r, reg) + f"\n\n*Claude unavailable "
                              f"({type(exc).__name__}); answered by the offline assistant.*")
        st.session_state["ai_display"] += [("user", q), ("assistant", answer)]
        st.rerun()
    if st.button("Clear conversation"):
        st.session_state["ai_history"], st.session_state["ai_display"] = [], []
        st.rerun()

    pend = [x for x in proposals if x["status"] == "pending"]
    if proposals:
        st.subheader("Assumptions proposed by the AI")
        st.caption("Nothing below is part of the assessment until you approve it. Approved values "
                   "are tagged 'AI-proposed (approved)' in the assumptions register and the report.")
    for i, prop in enumerate(proposals):
        with st.container(border=True):
            st.markdown(f"**`{prop['path']}`**: {prop['current']} → **{prop['value']}** "
                        f"· status: {prop['status']}")
            st.markdown(f"_Justification:_ {prop['justification']}  \n_Evidence:_ {prop['evidence']}")
            if prop["status"] == "pending":
                c1, c2 = st.columns(2)
                if c1.button("Approve", key=f"ap{i}", type="primary"):
                    q = p.copy()
                    set_path(q, prop["path"], prop["value"])
                    q.provenance[prop["path"]] = "ai_proposed_approved"
                    q.notes[f"ai:{prop['path']}"] = (f"{dt.date.today()}: {prop['justification']} "
                                                    f"(evidence: {prop['evidence']})")
                    prop["status"] = "approved"
                    set_project(q)
                    st.rerun()
                if c2.button("Reject", key=f"rj{i}"):
                    prop["status"] = "rejected"
                    st.rerun()
