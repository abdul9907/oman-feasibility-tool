"""Feasibility gap (goal-seek per lever) and manufacture-vs-trade comparison."""
import pandas as pd
import streamlit as st

import json

import plotly.express as px

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.analysis import alternatives as alt
from ofa.analysis import gap, trading
from ofa.data.apply import apply_location
from ofa.models import Project
from ofa.ui.state import (get_project, next_steps, num, omr, page, pct, registry, require_results,
                          set_project)

page("Feasibility gap & make vs trade",
     "Why the project is (or is not) feasible, which alternative creates the most value, what would have to "
     "change for it to break even, and whether importing and reselling the product would be better.", "🛠️")
r = require_results()
p = get_project()
tab_alt, tab_gap, tab_trade = st.tabs(["Diagnosis and alternatives", "What would make it feasible?",
                                       "Manufacture vs trade"])

# ------------------------------------------------------------------------------- alternatives
with tab_alt:
    st.markdown("**Why is the project (not) feasible?** Each statement below is computed from the engine "
                "results by fixed rules (no language model), so it is reproducible and can be checked by hand.")
    for line in alt.diagnose(p, r):
        st.markdown(f"- {line}")
    st.markdown("**Alternatives compared on the same basis** (same product price, discount rate, tax rules "
                "and Oman database; each option evaluated by the same engine). For mutually exclusive options "
                "the decision criterion is **NPV**; IRR and payback are shown for information.")

    def _prep(x: Project) -> Project:
        return apply_location(x, registry(), x.spec.location_id)[0] if x.spec.location_id else x

    if not p.alternatives:
        st.info("No alternatives stored yet. Add one below, or open the sample *Case C* to see a worked "
                "example with five alternatives.")
    else:
        with st.spinner("Evaluating every alternative with the full model..."):
            cmp_ = alt.compare(p, _prep)
        view = pd.DataFrame({
            "Rank": cmp_["Rank by NPV"].astype("Int64"), "Option": cmp_.Option, "Type": cmp_.Type,
            "Investment (OMR)": [omr(x) for x in cmp_["Investment TCI (OMR)"]],
            "NPV (OMR)": [omr(x) for x in cmp_["NPV (OMR)"]],
            "IRR": [pct(x) for x in cmp_.IRR],
            "Payback after start-up (yr)": ["not recovered" if pd.isna(x) else f"{x:.1f}"
                                            for x in cmp_["Payback after start-up (yr)"]],
            f"MSP (OMR/{r.base_unit})": ["—" if pd.isna(x) else num(x, 2) for x in cmp_["MSP (OMR/unit)"]],
        })
        st.dataframe(view.sort_values("Rank"), hide_index=True, use_container_width=True)
        ok = cmp_.dropna(subset=["NPV (OMR)"])
        fig = px.bar(ok, x="NPV (OMR)", y="Option", orientation="h",
                     color=ok["NPV (OMR)"] >= 0, color_discrete_map={True: "#0B6B26", False: "#A42222"})
        fig.update_layout(showlegend=False, height=60 + 45 * len(ok), margin=dict(l=10, r=10, t=10, b=10),
                          yaxis_title="", xaxis_title="NPV at the project discount rate (OMR)")
        st.plotly_chart(fig, use_container_width=True)
        best = ok.sort_values("NPV (OMR)", ascending=False).iloc[0]
        if best["NPV (OMR)"] >= 0:
            st.success(f"Highest NPV: **{best.Option}** ({omr(best['NPV (OMR)'])}). Check its basis below before "
                       "relying on it: an alternative is only as good as its own inputs.")
        else:
            st.error("No option reaches a positive NPV with the current assumptions.")
        for e in cmp_[cmp_.Error.astype(bool)].itertuples():
            st.warning(f"{e.Option}: could not be evaluated ({e.Error}).")
        with st.expander("What each alternative assumes"):
            for a in p.alternatives:
                st.markdown(f"**{a['name']}**: {a.get('description', '')}  \n*Basis:* {a.get('basis', '')}")
        with st.expander("Open or remove an alternative"):
            names = [a["name"] for a in p.alternatives]
            pick = st.selectbox("Alternative", names, key="alt_pick")
            a = p.alternatives[names.index(pick)]
            c1, c2 = st.columns(2)
            if a["kind"] == "variant" and c1.button("Open it as the main assessment (to edit or report it)"):
                q = Project.from_dict(a["project"])
                q.alternatives = []
                set_project(q)
                st.switch_page("pages/3_Results_Dashboard.py")
            if c2.button("Remove it from the list"):
                newp = p.copy()
                newp.alternatives = [x for x in p.alternatives if x["name"] != pick]
                set_project(newp, reapply_location=False)
                st.rerun()

    st.markdown("**Add an alternative**")
    kind = st.radio("Type", ["Different capacity", "Different location", "Import and trade",
                             "Other technology or partial manufacturing (project file)"], horizontal=True)
    newalt = None
    if kind == "Different capacity":
        fac = st.number_input("Capacity factor (× current capacity)", 0.1, 10.0, 2.0, 0.25)
        st.caption("Equipment cost follows each item's cost-capacity exponent (six-tenths rule, 0.6 unless you set "
                   "another value), which is only reliable within about 0.1–10 × the size the cost was quoted for. "
                   "Staff ∝ factor^0.25 and land ∝ factor^0.5 are rules of thumb. Per-tonne consumptions and prices "
                   "are unchanged: raw materials and utilities scale linearly with output, never with 0.6. "
                   "Confirm that the market can absorb the new output.")
        if st.button("Add capacity alternative"):
            newalt = alt.capacity_variant(p, fac)
    elif kind == "Different location":
        locs = {l["id"]: l["name"] for l in registry().locations() if l["id"] != p.spec.location_id}
        lid = st.selectbox("Location", list(locs), format_func=locs.get)
        st.caption("Tariffs, land rent and taxes come from the Oman database; transport to your customers is not "
                   "location-specific unless you change the logistics cost in the variant.")
        if st.button("Add location alternative"):
            newalt = alt.location_variant(p, lid, locs[lid])
    elif kind == "Import and trade":
        ti = trading.TradingInputs.from_project(p)
        if ti.purchase_price is None:
            st.info("Enter the trading inputs on the *Manufacture vs trade* tab first; they are reused here.")
        elif st.button("Add the trading option from the *Manufacture vs trade* tab"):
            newalt = alt.trading_alternative(ti, basis="Trading inputs entered on the Manufacture vs trade tab.")
    else:
        st.caption("A different technology or a partial-manufacturing route changes the equipment list, the "
                   "consumptions and the staffing, so it must be described as its own project: create it with the "
                   "wizard or *Review and edit inputs*, download it as a project file (.json) on *Projects*, then "
                   "upload it here. Scaling the base case cannot represent a different process.")
        up = st.file_uploader("Project file (.json)", type=["json"], key="alt_upload")
        if up is not None:
            try:
                q = Project.from_dict(json.loads(up.getvalue()))
                desc = st.text_input("What is different in this alternative?", q.meta.technology or "")
                if st.button("Add this project as an alternative"):
                    newalt = alt.project_variant(q, q.meta.name, desc, "Uploaded project file")
            except Exception as e:  # noqa: BLE001 - any malformed file
                st.error(f"Not a valid project file: {e}")
    if newalt is not None:
        newp = p.copy()
        newp.alternatives = [x for x in (p.alternatives or []) if x["name"] != newalt["name"]] + [newalt]
        set_project(newp, reapply_location=False)
        st.rerun()

# ------------------------------------------------------------------------------- feasibility gap
with tab_gap:
    npv = r.value("npv")
    if npv is None:
        st.info("Enter a selling price first: the feasibility gap is measured on NPV. Without a price, the "
                "minimum selling price on the dashboard already tells you the price needed.")
    else:
        feasible = npv >= 0
        st.markdown(("**The project is feasible** (NPV = " if feasible else "**The project is not feasible** "
                     "(NPV = ") + f"{omr(npv)}). For each input below the engine searched, one at a time, for "
                    "the change that brings NPV exactly to zero (Brent's method on the full cash-flow model). "
                    + ("These are margins of safety." if feasible else "These are the changes needed."))
        st.caption("This is calculation, not AI. The engine does not decide whether a change is achievable: "
                   "that needs quotations, a market study or a design change.")
        if st.button("Calculate the feasibility gap", type="primary", key="gap_go"):
            with st.spinner("Goal-seeking each lever on the full model..."):
                st.session_state["gap_table"] = (p.to_json(), gap.gap_table(p))
        stored = st.session_state.get("gap_table")
        if stored and stored[0] == p.to_json():
            df = stored[1]
            view = pd.DataFrame({
                "Input changed (alone)": df.parameter,
                "Change for NPV = 0": [("—" if pd.isna(x) else f"{x:+.1%}") for x in df.change],
                "Note": df.status})
            st.dataframe(view, hide_index=True, use_container_width=True)
            st.markdown("**Reading the table** (rule-based, reproducible):")
            for line in gap.explain(df, feasible):
                st.markdown(f"- {line}")
            ok = df.dropna(subset=["change"])
            if not feasible and not ok.empty:
                st.markdown("**Try one change as a what-if** (you can undo it):")
                pick = st.selectbox("Lever", list(ok.lever), format_func=lambda k: gap.LEVERS[k])
                x = float(ok.set_index("lever").change[pick])
                if st.button(f"Apply {x:+.1%} to '{gap.LEVERS[pick]}' and recalculate"):
                    st.session_state["project_before_gap"] = p.copy()
                    newp = gap.apply_lever(p, pick, x)
                    newp.notes["what_if"] = f"What-if: {gap.LEVERS[pick]} changed by {x:+.1%} (feasibility gap)"
                    set_project(newp, reapply_location=False)
                    st.rerun()
        if "project_before_gap" in st.session_state:
            st.warning("A what-if change from this page is applied to the open assessment.")
            if st.button("Undo the what-if change"):
                set_project(st.session_state.pop("project_before_gap"), reapply_location=False)
                st.rerun()

# ------------------------------------------------------------------------------- make vs trade
with tab_trade:
    st.markdown("Compare building the plant with **importing the same product and reselling it** in Oman, "
                "for the same volume, price, lifetime, discount rate and tax rules. Enter the trading costs "
                "from your own quotations; nothing is pre-filled because no reliable public figure exists.")
    ti = trading.TradingInputs.from_project(p)
    u = r.base_unit
    with st.form("trade_form"):
        c1, c2, c3 = st.columns(3)
        pp = c1.number_input(f"Purchase price, CIF Oman (OMR/{u})", min_value=0.0, value=ti.purchase_price,
                             help="Price of the imported product delivered to an Omani port (supplier quotation).")
        dut = c1.checkbox("Customs duty applies to the imported product", value=ti.dutiable,
                          help=f"Uses the project's customs duty rate ({pct(p.tax.customs_duty_rate)}).")
        hand = c2.number_input(f"Handling, inland transport, storage (OMR/{u})", min_value=0.0,
                               value=float(ti.handling_per_unit))
        fixed = c2.number_input("Trading fixed costs (OMR/yr)", min_value=0.0, value=float(ti.fixed_costs),
                                help="Staff, warehouse rent, administration.")
        inv = c3.number_input("Trading investment (OMR)", min_value=0.0, value=float(ti.investment),
                              help="Warehouse, handling equipment, at start-up.")
        months = c3.number_input("Inventory held (months of purchases)", min_value=0.0, max_value=24.0,
                                 value=float(ti.inventory_months))
        hol = st.checkbox("Apply the project's tax holiday to trading as well", value=ti.same_tax_holiday,
                          help="Manufacturing incentives usually do not apply to pure trading; leave off unless "
                               "the zone confirms it.")
        go_ = st.form_submit_button("Compare", type="primary")
    if go_:
        ti = trading.TradingInputs(pp, dut, hand, fixed, inv, months, hol)
        newp = p.copy()
        newp.trading = ti.to_dict()
        set_project(newp, reapply_location=False)
        p = newp
    if ti.purchase_price is None:
        st.info("Enter the purchase price of the imported product to run the comparison.")
    else:
        try:
            out = trading.compare(p, ti, r)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        rows = []
        for k in out["make"]:
            a, b = out["make"][k], out["trade"][k]
            def f(v, k=k):
                if k == "IRR":
                    return pct(v)
                if "unit" in k:
                    return num(v, 4 if v is not None and abs(v) < 1 else 2)
                if "Payback" in k:
                    return "not recovered" if v is None else f"{v:.1f}"
                return omr(v)
            rows.append({"Indicator": k, "Manufacture": f(a), "Import and trade": f(b)})
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        if out["verdict"]:
            st.success(out["verdict"])
        if out["incremental_irr"] is not None:
            st.markdown(f"Incremental IRR of manufacturing over trading: **{pct(out['incremental_irr'])}** "
                        f"(vs {pct(p.financing.discount_rate)} discount rate). For mutually exclusive options, decide "
                        "on NPV or on the incremental IRR, not on each option's own IRR: trading needs little "
                        "capital, so its own IRR is usually high even when it creates less value.")
        if out["parity_purchase_price"] is not None:
            st.markdown(f"**Import parity price:** trading and manufacturing have the same NPV when the product can "
                        f"be bought at **{num(out['parity_purchase_price'], 2)} OMR/{u}** CIF. Below that price, "
                        "trading is the better use of money; above it, manufacturing is.")
        st.caption(f"Landed cost used: {num(out['landed_cost'], 2)} OMR/{u} = purchase price × (1 + duty) + handling. "
                   "Recoverable VAT is a pass-through in both cases and is left out.")

next_steps([("pages/7_AI_Assistant.py", "Ask the AI assistant to explain the results", "🤖"),
            ("pages/8_Report.py", "Download the report", "📄")])
