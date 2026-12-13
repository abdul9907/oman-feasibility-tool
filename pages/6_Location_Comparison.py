"""Compare the same plant across Omani locations."""
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.analysis import locations
from ofa.ui import charts
from ofa.ui.state import page, registry, require_results

page("Location comparison", "The same plant, technology and assumptions evaluated at several "
     "Omani locations. Only location-dependent data change.", "🗺️")
require_results()
p = st.session_state["project"]
reg = registry()
locs = {l["id"]: l["name"] for l in reg.locations()}
default = [p.spec.location_id] + [x for x in p.spec.compare_locations if x != p.spec.location_id]
sel = st.multiselect("Locations", list(locs), default=default or list(locs)[:3], format_func=locs.get)
with st.expander("Incentives claimed per location (eligibility is yours to confirm)"):
    changed = False
    for lid in sel:
        loc = reg.location(lid)
        cur = set(p.incentives_claimed.get(lid, []))
        new = [i["id"] for i in loc["incentives"]
               if st.checkbox(f"{loc['name']}: {i['name']} ({i['value']} {i['unit']})", i["id"] in cur,
                              key=f"lc_{lid}_{i['id']}", help=i["conditions"])]
        if set(new) != cur:
            p.incentives_claimed[lid] = new
            changed = True
    if changed:
        st.session_state["project"] = p
        st.rerun()
if len(sel) < 2:
    st.info("Select at least two locations.")
    st.stop()

with st.spinner("Evaluating each location..."):
    df, res = locations.compare(p, reg, sel)
st.session_state["loc_last"] = df
st.markdown(locations.recommendation(df))
ok = df[df["error"].isna()] if "error" in df else df
if not ok.empty:
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(charts.grouped_metric(list(ok.Location), list(ok["NPV (OMR)"]),
                                              "NPV by location", "OMR"), use_container_width=True)
    with c2:
        st.plotly_chart(charts.grouped_metric(list(ok.Location), list(ok["Annual OPEX (OMR/yr)"]),
                                              "Annual operating cost by location", "OMR/yr"),
                        use_container_width=True)
st.dataframe(df.drop(columns=["id"]).set_index("Location").T, use_container_width=True)
if "error" in df and df["error"].notna().any():
    for _, row in df[df["error"].notna()].iterrows():
        st.error(f"{row['Location']}: {row['error']}. Enter the missing values on the Inputs page "
                 "(Location data tab) for this location.")
st.caption("Transport and logistics costs are not location-specific in the database (no verified "
           "data); edit logistics inputs per location manually if you have quotations.")
