"""Feasibility gap (goal-seek per lever) and manufacture-vs-trade comparison."""
import pandas as pd
import streamlit as st

from ofa.analysis import gap, trading
from ofa.ui.state import (get_project, next_steps, num, omr, page, pct, require_results, set_project)

page("Feasibility gap & make vs trade",
     "Two engineering checks on the decision: what would have to change for the project to break even, "
     "and whether importing and reselling the product would be better than manufacturing it.", "🛠️")
r = require_results()
p = get_project()
tab_gap, tab_trade = st.tabs(["What would make it feasible?", "Manufacture vs trade"])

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
