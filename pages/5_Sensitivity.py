"""One-at-a-time sensitivity (spider plot) and tornado diagram."""
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.analysis import sensitivity
from ofa.analysis.levers import LEVERS, with_fuels
from ofa.ui import charts
from ofa.ui.state import page, require_results

page("Sensitivity analysis", "Change one parameter at a time and see its effect on NPV, IRR, "
     "profit and the minimum selling price.", "🌪️")
require_results()
p = st.session_state["project"]

default = [k for k in ["selling_price", "capex", "raw_material_price", "utilization",
                       "electricity_price", "gas_price", "interest_rate"] if k in LEVERS]
default = with_fuels(p, default)
c1, c2 = st.columns([3, 1])
levers = c1.multiselect("Parameters to investigate", list(LEVERS), default=default,
                        format_func=LEVERS.get)
rng = c2.slider("Range (± %)", 5, 50, 20, 5) / 100
npts = st.radio("Points per parameter", [3, 5, 9], index=1, horizontal=True)
with_msp = st.checkbox("Include MSP (slower)", value=True)
steps = [round(-rng + 2 * rng * i / (npts - 1), 6) for i in range(npts)]
if not levers:
    st.stop()

with st.spinner("Running the engine for every point..."):
    tor, base = sensitivity.tornado(p, levers, rng, "npv")
    sp = sensitivity.spider(p, levers, steps, with_msp)
st.session_state["sens_last"] = (tor, base, rng)

t1, t2, t3 = st.tabs(["Tornado (NPV)", "Spider plots", "Data"])
with t1:
    if tor.empty:
        st.info("NPV is not available (selling price missing?).")
    else:
        st.plotly_chart(charts.tornado(tor, base, "Project NPV", "OMR"), use_container_width=True)
        top = tor.iloc[0]
        st.markdown(f"**Most influential parameter:** {top['parameter']}: a ±{rng:.0%} change "
                    f"moves NPV between {top['low_value']:,.0f} and {top['high_value']:,.0f} OMR.")
        flips = tor[(tor.low_value < 0) != (tor.high_value < 0)]
        if not flips.empty:
            st.warning("Within this range the NPV changes sign for: " + ", ".join(flips.parameter)
                       + ". The investment decision depends on these assumptions.")
with t2:
    for key, label, unit, fmt in [("npv", "NPV", "OMR", ",.0f"), ("irr", "IRR", "fraction", ".3f"),
                                  ("avg_net_profit", "average net profit", "OMR/yr", ",.0f"),
                                  ("msp", "minimum selling price", "OMR/unit", ",.2f")]:
        if key in sp and sp[key].notna().any():
            st.plotly_chart(charts.spider(sp[["parameter", "change", key]].rename(columns={key: "value"}),
                                          label, unit, fmt), use_container_width=True)
    st.caption("The MSP does not depend on the selling price, so that line is flat by definition.")
with t3:
    st.dataframe(sp, use_container_width=True, hide_index=True)
    st.dataframe(tor, use_container_width=True, hide_index=True)
