"""Optimistic / realistic / pessimistic scenarios with editable, documented variations."""
import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.analysis import scenarios
from ofa.analysis.levers import LEVERS
from ofa.ui import charts
from ofa.ui.state import omr, page, pct, require_results

page("Scenario analysis", "Three investment scenarios. Every variation is editable and shows "
     "its basis; the realistic case is your base case exactly as entered.", "🎯")
require_results()
p = st.session_state["project"]

st.markdown("**Scenario variations** (relative change, %). Edit the numbers; add or remove levers.")
vt = st.session_state.get("scen_table")
if vt is None:
    vt = scenarios.variations_table()
vt = st.data_editor(vt, num_rows="dynamic", use_container_width=True, hide_index=True,
                    disabled=["description", "basis"], key="scen_editor", column_config={
                        "lever": st.column_config.SelectboxColumn(options=list(LEVERS)),
                        "optimistic_%": st.column_config.NumberColumn(format="%.1f"),
                        "pessimistic_%": st.column_config.NumberColumn(format="%.1f")})
st.session_state["scen_table"] = vt
var = {r["lever"]: (float(r["optimistic_%"] or 0) / 100, float(r["pessimistic_%"] or 0) / 100)
       for r in vt.to_dict("records") if r.get("lever") in LEVERS}
st.session_state["scen_vars"] = var

with st.spinner("Running the three scenarios through the engine..."):
    table, res = scenarios.run(p, var)
if "error" in table and table["error"].notna().any():
    st.error(table["error"].dropna().to_dict())

order = ["Optimistic", "Realistic", "Pessimistic"]
cols = st.columns(3)
for c, name in zip(cols, order):
    if name in res:
        r = res[name]
        c.markdown(f"#### {name}")
        c.metric("NPV", omr(r.value("npv")))
        c.metric("IRR", pct(r.value("irr")))
        c.metric("ROI", pct(r.value("roi")))
        c.metric("EBITDA", omr(r.value("ebitda")) + "/yr")
        pb = r.value("payback")
        c.metric("Payback", "beyond lifetime" if pb is None else f"{pb:.1f} yr")

c1, c2 = st.columns(2)
cl = [charts.SERIES[2], charts.SERIES[0], charts.SERIES[1]]
with c1:
    st.plotly_chart(charts.grouped_metric(order, [table.loc[n, "NPV (OMR)"] for n in order],
                                          "NPV by scenario", "OMR", colors=cl), use_container_width=True)
with c2:
    irr = [None if pd.isna(table.loc[n, "IRR"]) else table.loc[n, "IRR"] * 100 for n in order]
    st.plotly_chart(charts.grouped_metric(order, irr, "IRR by scenario", "%", fmt=".1f", colors=cl),
                    use_container_width=True)
fig = charts.go.Figure()
for i, n in enumerate(order):
    if n in res:
        d = res[n].table
        fig.add_scatter(x=d.year, y=d.cumulative_project_cf, name=n, mode="lines+markers",
                        line=dict(color=cl[i], width=2), marker=dict(size=8))
fig.add_hline(y=0, line_color="#7A8894", line_width=1)
st.plotly_chart(charts._layout(fig, "Cumulative project cash flow by scenario", "OMR",
                               "End of year (EOY 0 = project start)"), use_container_width=True)
st.markdown("**Scenario comparison table**")
st.dataframe(table.T.style.format(lambda v: "—" if v is None or (isinstance(v, float) and pd.isna(v))
                                  else (f"{v:,.4f}" if isinstance(v, float) and abs(v) < 2 else
                                        (f"{v:,.0f}" if isinstance(v, (int, float)) else v))),
             use_container_width=True)
st.caption("Scenarios change several assumptions at once; they show a plausible range, not "
           "probabilities. The optimistic case is not a forecast.")
