"""Environmental Assessment: emissions and waste, Oman limits (MD 118/2004, MD 159/2005), corrective measures."""
import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.environment import assessment as ea
from ofa.environment.regulations import AMBIENT, GRID_TCO2_PER_MWH, SOURCES, STACK_MIN_M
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
permit = summ["permit"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("CO₂, direct + electricity", f"{summ['co2_t_yr']:,.0f} t/yr" if summ["co2_t_yr"] else "–",
          help=f"Direct {summ['co2_direct']:,.0f} t/yr (fuel and process); purchased electricity "
               f"{summ['co2_indirect']:,.0f} t/yr")
c2.metric("CO₂ per unit of product", "–" if not summ["co2_per_unit"] else
          f"{summ['co2_per_unit']:,.3g} t/{summ['base_unit']}")
c3.metric("Limits exceeded", f"{len(exceed)} of {len(air) + len(marine)}")
c4.metric("Fresh water", f"{summ['water_m3']:,.0f} m³/yr")
st.markdown(f"**Permit route:** {permit['category']}. {permit['basis']}")
if exceed:
    st.warning(f"{len(exceed)} limit(s) exceeded: corrective measures are listed below. Until you enter design "
               "values, the check uses typical *uncontrolled* concentrations (AI draft, unverified), so an "
               "exceedance here means abatement equipment is needed, not that the plant is non-compliant.")
else:
    st.success("No exceedance with the values used. Confirm with vendor guarantees and the permit conditions.")

if summ["gaps"]:
    with st.expander(f"What this check does not know yet ({len(summ['gaps'])})", expanded=ea._template(p) is None):
        for g in summ["gaps"]:
            st.markdown(f"- {g}")

t0, t6, t1, t2, t3, t4, t5 = st.tabs(["Impact register", "Permit & cutting CO₂", "Emissions & waste", "Air emission limits", "Stack height",
                              "Wastewater to sea", "Sources & method"])

with t0:
    st.markdown("Each aspect is scored **likelihood (1-5) × severity (1-5)**, first without and then with the mitigation. "
                "15 or more is high, 8 to 14 medium, below 8 low.")
    reg_rows = ea.impact_register(p, summ)
    rdf = pd.DataFrame([{"Phase": r["phase"], "Aspect": r["aspect"], "L": r["likelihood"], "S": r["severity"],
                         "Before": f"{r['band']} ({r['score']})", "Mitigation": r["mitigation"],
                         "After": f"{r['residual_band']} ({r['residual']})", "Monitoring": r["monitoring"],
                         "Why this score": r["rule"]} for r in reg_rows])

    def band(v):
        return {"H": "background-color:#F8D7D3", "M": "background-color:#FCEFD2", "L": "background-color:#DDEFE6"}[v[0]]
    st.dataframe(rdf.style.map(band, subset=["Before", "After"]), hide_index=True, use_container_width=True, height=430)
    st.caption("Screening judgement from the rules in the last column. An EIA by an approved consultancy replaces it.")
    st.download_button("Download the register (CSV)", rdf.to_csv(index=False).encode("utf-8-sig"),
                       "impact_register.csv", "text/csv")

with t6:
    src = SOURCES[permit["source"]]
    st.markdown(f"**Permit route: {permit['category']}** · {permit['authority']}")
    st.markdown(f"- **Why:** {permit['basis']}\n- **To submit:** {permit['submit']}\n- **Source:** "
                f"[{src['title']}]({src['url']})")
    st.caption("The authority decides the final category. An EIA study takes time and money that are not in the "
               "investment cost: get a consultant's quotation.")
    st.divider()
    st.markdown("**What would cut CO₂**")
    a, b = st.columns(2)
    sol = a.slider("Share of electricity from renewable supply (%)", 0, 100, 30, 5) / 100
    sav = b.slider("Fuel saved by efficiency (%)", 0, 40, 10, 5) / 100
    opts = ea.reduction_options(p, sol, sav, summ)
    if opts:
        st.dataframe(pd.DataFrame([{"Option": o["option"], "Change in CO₂ (t/yr)": round(o["saving"]),
                                    "Share of total": f"{o['share']:+.0%}" if o["share"] is not None else "",
                                    "Basis": o["note"]} for o in opts]), hide_index=True, use_container_width=True)
    st.markdown("**What if carbon had a price?**")
    cp = st.number_input("Carbon price to test (USD per t CO₂)", min_value=0.0, value=0.0, step=5.0,
                         help="Your own what-if value. It is not added to the project's costs.")
    usd = p.fx_rates.get("USD")
    if cp and usd:
        st.markdown(f"Direct emissions of {summ['co2_direct']:,.0f} t/yr would cost "
                    f"**{summ['co2_direct'] * cp * usd:,.0f} OMR/yr**. This is a test, not a tariff.")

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
                         help=f"Leave 0 to use {GRID_TCO2_PER_MWH} kg/kWh, the 2024 generation figure published by Nama "
                              "Power and Water Procurement (7-Year Statement 2025-2031, p. 25).")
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
                        "With proposed control": "" if r["value_after"] is None else
                        f"{r['value_after']:,.0f} mg/m³: {r['after_status'].lower()}",
                        "Corrective measure": r["measure"] or r["note"]} for r in air])

    def colour(v):
        return {"Exceeds limit": "background-color:#F8D7D3", "Within limit": "background-color:#DDEFE6",
                "Confirm with authority": "background-color:#FCEFD2"}.get(v, "")
    st.dataframe(df.drop(columns="Key").style.map(colour, subset=["Status"]).format(
                     {"Limit mg/m³": "{:,.0f}", "Value used mg/m³": lambda v: "" if v is None or pd.isna(v) else f"{v:,.0f}"}),
                 hide_index=True, use_container_width=True)
    st.caption("*With proposed control* applies a typical removal efficiency to the uncontrolled value (AI draft, unverified). "
               "It shows whether one treatment stage could be enough; the vendor's guarantee decides."
               + (" MD 118/2004 has no separate limits for LPG: the limits for gas firing are used, to be confirmed with the authority."
                  if any(m.category == "LPG" for m in p.opex.materials) else ""))
    with st.expander("Add the cost of emission control equipment to the project"):
        st.caption("The tool has no published correlation for bag filters or scrubbers, so it does not guess. Enter a "
                   "vendor's delivered price and it becomes part of the equipment cost.")
        a, b, c = st.columns([2, 1, 1], vertical_alignment="bottom")
        nm = a.text_input("Equipment", "Bag filter" if any("dust" in r["key"] for r in air) else "Scrubber")
        ct = b.number_input("Delivered price (OMR)", min_value=0.0, step=1000.0)
        if c.button("Add to equipment", disabled=ct <= 0 or not nm):
            from ofa.models import EquipmentItem
            q = p.copy()
            q.capex.equipment.append(EquipmentItem(nm, ct, "OMR", imported=True))
            q.provenance[f"capex.equipment[{len(q.capex.equipment) - 1}].cost"] = "user_supplied"
            set_project(q, reapply_location=False)
            st.rerun()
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
