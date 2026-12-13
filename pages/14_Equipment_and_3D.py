"""Main equipment: process recognition, traceable cost estimates by published correlations, 3D process sketch."""
import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.costing import cepci
from ofa.costing.correlations import CORRELATIONS, DELIVERY_FACTOR, QUOTE_ONLY_KINDS, catalogue
from ofa.costing.equipment_list import STATUS_CORR, apply_to_project, cepci_label, cost_items, totals
from ofa.knowledge import equipment as eq
from ofa.ui import process3d
from ofa.ui.state import get_project, next_steps, omr, page, set_project

page("Equipment & 3D plant",
     "Recognise the process, list its main equipment, cost each item with a published correlation (formula and "
     "source shown) and see the plant as a rotatable 3D sketch.", "🏗️")

QUOTE = "(quotation)"
PARAM_COLS = [("area", "Area m²"), ("volume", "Volume m³"), ("flow", "Flow m³/h"), ("head", "Head m"),
              ("power", "Power kW"), ("duty", "Duty kW"), ("diameter", "Diameter m"), ("height", "Height/length m"),
              ("pressure", "Pressure barg"), ("trays", "Trays"), ("agitator_kw", "Agitator kW"),
              ("throughput", "Throughput t/h"), ("evaporation", "Water evap. kg/h")]
COL_OF = dict(PARAM_COLS)
COL_OF["length"] = "Height/length m"


def items_to_df(items):
    rows = []
    for it in items:
        r = {"Use": it.get("include", True), "Equipment": it["name"], "Type": it.get("kind", "other"),
             "Correlation": it.get("correlation") or QUOTE, "Qty": int(it.get("quantity", 1)),
             "Step": int(it.get("step", 0)) + 1}
        for _, col in PARAM_COLS:
            r[col] = None
        for k, v in (it.get("params") or {}).items():
            if k in COL_OF:
                r[COL_OF[k]] = float(v)
        r["Quote USD/unit"] = it.get("quote_usd")
        rows.append(r)
    return pd.DataFrame(rows)


def df_to_items(df, old):
    old_by_name = {o["name"]: o for o in old}
    items = []
    for _, r in df.iterrows():
        name = str(r.get("Equipment") or "").strip()
        if not name:
            continue
        cid = r.get("Correlation")
        cid = None if cid in (None, QUOTE) or (isinstance(cid, float) and pd.isna(cid)) else cid
        params = {}
        if cid:
            for k, _, _, default in CORRELATIONS[cid].params:
                v = r.get(COL_OF[k])
                params[k] = default if v is None or pd.isna(v) else float(v)
        o = old_by_name.get(name, {})
        changed = cid and (o.get("params") != params or o.get("correlation") != cid)
        q = r.get("Quote USD/unit")
        kind = r.get("Type") if r.get("Type") in eq.SHAPES else (CORRELATIONS[cid].kind if cid else "other")
        items.append(dict(name=name, kind=kind, correlation=cid, params=params,
                          quantity=max(int(r.get("Qty") or 1), 1), step=max(min(int(r.get("Step") or 1), 6), 1) - 1,
                          include=bool(r.get("Use", True)),
                          size_basis="User-entered size" if changed or not o else o.get("size_basis", ""),
                          size_rule=("edited by the user" if changed else o.get("size_rule", "")) if o else "added by the user",
                          note=o.get("note", ""), quote_usd=None if q is None or pd.isna(q) else float(q)))
    return items


p = get_project()
tab_list, tab_3d, tab_db = st.tabs(["Main equipment and costs", "3D process sketch", "Cost database"])

# ------------------------------------------------------------------------------------- cost database
with tab_db:
    st.markdown(f"**{len(CORRELATIONS)} published purchase-cost correlations.** Each gives the f.o.b. purchase "
                "cost in USD at its own CEPCI basis; the tool escalates it with the CEPCI ratio and adds "
                f"{(DELIVERY_FACTOR - 1) * 100:.0f} % delivery (Peters, Timmerhaus & West 2003). The equations are "
                "from Seider, Lewin, Seader, Widagdo, Gani & Ng (2017), *Product and Process Design Principles*, "
                "4th ed., Wiley, chapter 16, as coded in the open-source BioSTEAM 2.56.1 package (MIT licence, "
                "[github.com/BioSTEAMDevelopmentGroup/biosteam](https://github.com/BioSTEAMDevelopmentGroup/biosteam)); "
                "the 'Check in' column names the file and function, so every number can be traced.")
    st.dataframe(pd.DataFrame(catalogue()).drop(columns=["id"]), use_container_width=True, hide_index=True)
    c1, c2 = st.columns([1, 1.4])
    with c1:
        st.markdown("**Chemical Engineering Plant Cost Index (CEPCI), annual averages**")
        st.dataframe(pd.DataFrame({"Year": list(cepci.CEPCI), "CEPCI": list(cepci.CEPCI.values())}),
                     hide_index=True, use_container_width=True)
        st.caption(cepci.SOURCE)
    with c2:
        st.markdown("**Equipment with no correlation in the database: quotation needed**")
        st.dataframe(pd.DataFrame({"Type": list(QUOTE_ONLY_KINDS.values())}), hide_index=True,
                     use_container_width=True)
        st.caption("For these items the tool shows no cost until you enter a vendor quotation. It never guesses.")
        st.warning("Limits: correlations are US Gulf Coast, carbon steel (unless stated), ±25-40 % screening "
                   "accuracy. No Oman location factor is applied because no published one was found; freight, "
                   "duty and local installation are covered by the Peters factors and customs settings.")

if p is None:
    with tab_list:
        st.info("Open or create an assessment first (New assessment or Saved projects). The cost database "
                "tab works without one.")
    st.stop()

# ------------------------------------------------------------------------------------- list
if not (p.equipment_design or {}).get("items"):
    p.equipment_design = eq.new_design(p)
design = p.equipment_design
rec = design.get("recognition") or eq.recognize(p.meta.product, p.meta.industry, p.meta.technology,
                                                p.meta.description)
ver = st.session_state.get("eq_ver", 0)

with tab_list:
    fams = list(eq.FAMILIES)
    c1, c2, c3 = st.columns([2.2, 1, 1])
    with c1:
        st.markdown(f"**Recognised process:** {eq.FAMILIES[rec['family']]['name']}  \n"
                    f"<small>How: {rec['how']}"
                    + (f" · matched: {', '.join(rec['matched'])}" if rec.get("matched") else "")
                    + (f" · other candidates: {', '.join(eq.FAMILIES[a]['name'] for a in rec['alternatives'])}"
                       if rec.get("alternatives") else "") + "</small>", unsafe_allow_html=True)
        fam = st.selectbox("Process family (change it if the recognition is wrong)", fams,
                           index=fams.index(design.get("family", rec["family"])),
                           format_func=lambda f: eq.FAMILIES[f]["name"])
    tph = eq.product_rate_tph(eq.annual_tonnes(p), p.spec.hours_per_day, p.spec.days_per_year)
    c2.metric("Product rate used for sizing", f"{tph:,.2f} t/h", help="Nameplate capacity ÷ operating hours. "
              "Count units (bottles, pieces) are converted at 0.5 kg per unit for sizing only.")
    target = c3.number_input("Target CEPCI", 100.0, 2000.0, float(design.get("target_ce", cepci.DEFAULT_TARGET)),
                             step=1.0, help=cepci_label(cepci.DEFAULT_TARGET) + ". Enter a newer index if you "
                             "have one (Chemical Engineering magazine).")
    design["target_ce"] = target
    b1, b2, _ = st.columns([1.2, 1.4, 2])
    if b1.button("Draft the equipment list again", help="Replaces the list below with a fresh draft for the "
                 "selected process family"):
        p.equipment_design = dict(eq.new_design(p, fam), target_ce=target)
        st.session_state["eq_ver"] = ver + 1
        st.rerun()
    from ofa.ai.assistant import configured_key
    if configured_key():
        if b2.button("✨ Ask Claude for an equipment list", help="Sends only the product, technology and "
                     "description text and the rate. Claude proposes items and sizes; costs are still computed "
                     "here from the correlations."):
            try:
                with st.spinner("Asking Claude..."):
                    items = eq.claude_equipment(f"{p.meta.product}; {p.meta.technology}; {p.meta.description}", tph)
                p.equipment_design = dict(family=fam, recognition=rec, tph=tph, target_ce=target, items=items,
                                          source="Claude")
                st.session_state["eq_ver"] = ver + 1
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.warning(f"Claude could not draft a list ({exc}); the offline draft is kept.")
    else:
        b2.caption("Offline drafting (rule based). Add an Anthropic API key to also ask Claude.")

    st.markdown("**Edit the list.** Sizes are drafts made from the product rate with the rule shown in the trace "
                "below: confirm them with your process design or a vendor. Leave *Correlation* as "
                f"`{QUOTE}` and type a vendor price for equipment the database cannot cost. Untick *Use* to "
                "leave an item out.")
    ed_key = f"eq_ed_{st.session_state.get('eq_ver', 0)}_{abs(hash((p.meta.name, p.meta.created))) % 10**8}"
    if ed_key not in st.session_state or "eq_base" not in st.session_state:
        st.session_state["eq_base"] = items_to_df(design["items"])
    cfg = {"Use": st.column_config.CheckboxColumn(width="small"),
           "Type": st.column_config.SelectboxColumn(options=eq.SHAPES),
           "Correlation": st.column_config.SelectboxColumn(options=[QUOTE] + list(CORRELATIONS), width="medium"),
           "Qty": st.column_config.NumberColumn(min_value=1, step=1, width="small"),
           "Step": st.column_config.NumberColumn(min_value=1, max_value=6, step=1, width="small",
                                                 help="Process step 1-6 (block flow order)"),
           "Quote USD/unit": st.column_config.NumberColumn(min_value=0.0, format="%.0f",
                                                           help="Delivered vendor price per unit, USD")}
    edited = st.data_editor(st.session_state["eq_base"], key=ed_key, num_rows="dynamic", hide_index=True,
                            use_container_width=True, column_config=cfg)
    design["items"] = df_to_items(edited, design["items"])
    rows = cost_items(design["items"], target)
    t = totals(rows)
    fx = p.fx_rates.get("USD")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Costed by correlations", f"{t['correlation_usd'] / 1e6:,.2f} M USD")
    k2.metric("Your quotations", f"{t['quote_usd'] / 1e6:,.2f} M USD")
    k3.metric("Items still needing a quotation", len(t["missing"]))
    k4.metric("Sizes outside a correlation's range", len(t["out_of_range"]))
    if fx:
        st.caption(f"Delivered cost ≈ {omr(t['correlation_usd'] * fx)} from correlations and "
                   f"{omr(t['quote_usd'] * fx)} from quotations at {fx:g} OMR per USD.")

    show = pd.DataFrame([{"Equipment": r["name"], "Qty": r["quantity"], "Status": r["status"],
                          "Purchase USD/unit": None if r["usd_each"] is None else round(r["usd_each"]),
                          "Delivered USD (all units)": None if r["delivered_usd"] is None else round(r["delivered_usd"]),
                          "Size basis": r["size_basis"], "Warning": "; ".join(r["warnings"])}
                         for r in rows if r["include"]])
    st.dataframe(show, use_container_width=True, hide_index=True)
    with st.expander("🔎 Cost trace for every item (formula, numbers, source, where to check, sizing rule)"):
        for r in rows:
            if not r["include"]:
                continue
            st.markdown(f"**{r['name']}** × {r['quantity']} · *{r['status']}*")
            if r["status"] == STATUS_CORR:
                st.markdown(f"- Formula: `{r['formula']}`\n- Source: {r['source']}\n- Check in: `{r['where']}`\n"
                            f"- Size: {r['size_basis']}, {r['size_rule']}")
            else:
                st.markdown(f"- {r['source']}")
            if r["note"]:
                st.markdown(f"- Note: {r['note']}")
            for w in r["warnings"]:
                st.markdown(f"- ⚠️ {w}")

    st.markdown("**Use these costs in the assessment.** This replaces the project's equipment lines with the "
                "items above (delivered cost in USD, converted at the project exchange rate). The Peters factors "
                "then add installation, piping, buildings, engineering and contingency as before.")
    if t["missing"]:
        st.info("Before applying, enter a quotation or untick: " + ", ".join(t["missing"]))
    if st.button("Use these costs in the assessment", type="primary", disabled=bool(t["missing"])):
        try:
            q = p.copy()
            names = apply_to_project(q, rows, target)
            set_project(q)
            st.success(f"{len(names)} equipment lines written to the assessment. Open the results dashboard to "
                       "see the effect.")
        except ValueError as exc:
            st.error(str(exc))
    if p.capex.equipment:
        st.caption("Current equipment lines in the assessment: "
                   + "; ".join(f"{e.name} ({e.cost:,.0f} {e.currency} × {e.quantity})" for e in p.capex.equipment[:8])
                   + (" …" if len(p.capex.equipment) > 8 else ""))

# ------------------------------------------------------------------------------------- 3D
with tab_3d:
    steps = (p.process or {}).get("steps") or eq.FAMILIES[design.get("family", rec["family"])]["steps"]
    st.plotly_chart(process3d.figure(rows, steps, f"{p.meta.product or 'Plant'}: main equipment"),
                    use_container_width=True, config={"displaylogo": False})
    st.caption("Drag to rotate, scroll to zoom, hover an item for its size, cost and source. Items are placed in "
               "process order (one bay per step) and joined by the overhead pipe rack. Sand-coloured items have no "
               "cost yet (quotation needed). Isometric (orthographic) view with flat shading; pipes are schematic. It is a screening sketch, not a plot plan: columns, vessels, reactors "
               "and tanks are drawn at their size inputs, other items at a nominal size.")

next_steps([("pages/3_Results_Dashboard.py", "Results dashboard", "📊"),
            ("pages/2_Project_Inputs.py", "Review and edit inputs", "✏️")])
