"""Environmental Assessment: emissions and waste, Oman limits (MD 118/2004, MD 159/2005), corrective measures."""
import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.environment import assessment as ea
from ofa.environment.regulations import AMBIENT, SOURCES, STACK_MIN_M
from ofa.ui.state import next_steps, page, require_project, set_project

page("Environmental assessment",
     "Screening-level estimate of emissions and wastes, compared with Oman's published limits. Exceedances get "
     "corrective measures. Permit conditions are set by the Environment Authority and can be stricter.", "🌿")

p = require_project()
env = dict(p.environment or {})
env.setdefault("design", {})
env.setdefault("effluent", {})


def save(**kw):
    q = p.copy()
    q.environment = dict(env, **kw)
    set_project(q, reapply_location=False)
    st.rerun()


summ = ea.summary(p)
air, stack, marine = summ["air"], summ["stack"], summ["marine"]
exceed = summ["exceedances"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Direct + indirect CO₂", f"{summ['co2_t_yr']:,.0f} t/yr" if summ["co2_t_yr"] else "–",
          help="CO₂ from burnt natural gas, process CO₂ and (if you enter a grid factor) purchased electricity")
c2.metric("Air limits checked", len(air))
c3.metric("Limits exceeded", len(exceed))
c4.metric("Checked against your own design values", sum(1 for r in air if r["basis"].startswith("Your")))
if exceed:
    st.warning(f"{len(exceed)} limit(s) exceeded: corrective measures are listed below. Until you enter design "
               "values, the check uses typical *uncontrolled* concentrations (AI draft, unverified), so an "
               "exceedance here means abatement equipment is needed, not that the plant is non-compliant.")
else:
    st.success("No exceedance with the values used. Confirm with vendor guarantees and the permit conditions.")

t1, t2, t3, t4, t5 = st.tabs(["Emissions & waste", "Air emission limits", "Stack height",
                              "Wastewater to sea", "Sources & method"])

with t1:
    st.markdown("**Annual inventory** at steady-state output (nameplate × utilization).")
    inv = pd.DataFrame([{"Item": r["item"], "Type": r["kind"], "Amount": None if r["amount"] is None else round(r["amount"], 1),
                         "Unit": r["unit"], "Basis": r["basis"], "How": r["note"]} for r in summ["inventory"]])
    if len(inv):
        st.dataframe(inv, hide_index=True, use_container_width=True)
    else:
        st.info("No emissions are listed for this process. Add your own below.")
    gf = st.number_input("Grid emission factor for purchased electricity, kg CO₂/kWh (yours)", min_value=0.0,
                         max_value=2.0, value=float(env.get("grid_factor") or 0.0), step=0.01,
                         help="There is no verified Oman grid factor in the database. Use a value from your "
                              "supplier or an official national inventory and note its source.")
    st.markdown("**Solid and other wastes** (your estimates)")
    wdf = pd.DataFrame(env.get("wastes") or [], columns=["name", "amount", "unit", "note"])
    wdf = st.data_editor(wdf, num_rows="dynamic", hide_index=True, use_container_width=True,
                         column_config={"name": "Waste", "amount": st.column_config.NumberColumn("Amount"),
                                        "unit": "Unit", "note": "Disposal route / note"}, key="env_w")
    if st.button("Save inventory inputs"):
        save(grid_factor=gf or None, wastes=[r for r in wdf.to_dict("records") if r.get("name")])
    st.caption("Classify each waste (hazardous or not) with the Environment Authority before choosing a disposal "
               "route; the hazardous-waste regulations are not in the database.")

with t2:
    st.markdown("Categories applied for this process: " + ", ".join(summ["categories"]) +
                ". Limits from MD 118/2004 Annex (g/m³, shown here as mg/m³).")
    df = pd.DataFrame([{"Key": r["key"], "Category": r["category"], "Pollutant": r["pollutant"],
                        "Limit mg/m³": r["limit_mg_m3"], "Value used mg/m³": r["value_mg_m3"],
                        "Basis": r["basis"], "Status": r["status"],
                        "Removal needed": f"{r['removal_needed']:.1%}" if r["removal_needed"] else "",
                        "Corrective measure": r["measure"] or r["note"]} for r in air])

    def colour(v):
        return {"Exceeds limit": "background-color:#F8D7D3", "Within limit": "background-color:#DDEFE6",
                "Confirm with authority": "background-color:#FCEFD2"}.get(v, "")
    st.dataframe(df.drop(columns="Key").style.map(colour, subset=["Status"]).format(
                     {"Limit mg/m³": "{:,.0f}", "Value used mg/m³": lambda v: "" if v is None or pd.isna(v) else f"{v:,.0f}"}),
                 hide_index=True, use_container_width=True)
    st.markdown("**Your design values after abatement** (vendor guarantee). Leave blank to use the uncontrolled draft.")
    ed = pd.DataFrame([{"Key": r["key"], "Pollutant": f"{r['category']}: {r['pollutant']}",
                        "Design mg/m³": env["design"].get(r["key"])} for r in air])
    ed = st.data_editor(ed, hide_index=True, disabled=["Key", "Pollutant"], use_container_width=True, key="env_d",
                        column_config={"Key": None})
    if st.button("Save design values and re-check", type="primary"):
        d = {r["Key"]: float(r["Design mg/m³"]) for r in ed.to_dict("records")
             if r["Design mg/m³"] is not None and not pd.isna(r["Design mg/m³"])}
        save(design=d)
    st.caption("General rule: no smoke darker than Ringelmann shade 1 (20 % opacity). MD 118/2004 gives no "
               "reference O₂ or moisture: confirm the basis used in your permit.")

with t3:
    kinds = list(STACK_MIN_M)
    cur = stack["type"]
    k = st.selectbox("Main stack serves", kinds, index=kinds.index(cur), format_func=lambda x: STACK_MIN_M[x][0])
    h = st.number_input("Planned stack height, m", min_value=0.0, value=float(env.get("stack_height_m") or 0.0))
    b = st.number_input("Tallest nearby building, m (for 'other sources')", min_value=0.0,
                        value=float(env.get("building_height_m") or 10.0))
    if st.button("Check stack height"):
        save(stack_type=k, stack_height_m=h or None, building_height_m=b)
    st.markdown(f"Minimum height: **{stack['minimum_m']:.1f} m** ({stack['label']}). Status: **{stack['status']}**"
                + (f". Corrective measure: {stack['measure']}" if stack["measure"] else ""))

with t4:
    sea = st.checkbox("The plant discharges wastewater or brine to the sea", value=bool(env.get("discharge_to_sea")))
    vals = {}
    from ofa.environment.regulations import MARINE_LIMITS
    cols = st.columns(4)
    for i, (key, label, lim, rng, unit) in enumerate(MARINE_LIMITS):
        v = env["effluent"].get(key)
        vals[key] = cols[i % 4].number_input(f"{label} ({unit})", value=None if v is None else float(v),
                                             key=f"eff_{key}", format="%.4g")
    if st.button("Save and check discharge"):
        save(discharge_to_sea=sea, effluent={k_: v for k_, v in vals.items() if v is not None})
    if marine:
        st.dataframe(pd.DataFrame([{"Parameter": r["parameter"], "Limit": r["limit"], "Unit": r["unit"],
                                    "Your value": r["value"], "Status": r["status"], "Corrective measure": r["measure"]}
                                   for r in marine]), hide_index=True, use_container_width=True)
    else:
        st.caption("Tick the box and enter your expected effluent quality to check it against MD 159/2005.")

with t5:
    st.markdown("**How the check works**\n\n" + (ea.__doc__ or "").split("How the check works (screening level, "
                                                                           "explained on the page):")[-1])
    for sid, s_ in SOURCES.items():
        st.markdown(f"- [{s_['title']}]({s_['url']}) — *{s_['status']}*" + (f". {s_['note']}" if s_["note"] else ""))
    st.markdown("**Ambient air quality standards (MD 41/2017)**, for reference: checking them needs a dispersion "
                "study in the EIA.")
    st.dataframe(pd.DataFrame(AMBIENT, columns=["Pollutant", "Standard"]), hide_index=True)
    st.caption("Unofficial English translations: the Arabic text in the Official Gazette prevails.")

next_steps([("pages/3_Results_Dashboard.py", "Results dashboard", "📊"),
            ("pages/14_Equipment_and_3D.py", "Equipment costs & 3D plant", "🏗️")])
