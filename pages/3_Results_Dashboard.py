"""Results dashboard: required indicators, charts with their data, and per-indicator method."""
import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.ai.drafter import process_for
from ofa.analysis.evidence import assess
from ofa.data import lpg
from ofa.reporting import bfd
from ofa.reporting.assumptions import register, unverified_count
from ofa.reporting.cashflow_statement import long_table, statement
from ofa.ui import charts
from ofa.ui.state import kpi, num, omr, page, pct, registry, require_results

page("Results dashboard", "All figures come from the deterministic calculation engine. "
     "Open any indicator to see its formula, inputs and interpretation.", "📊")
r = require_results()
I = r.indicators
u = r.base_unit
p = st.session_state["project"]

for w in r.warnings:
    st.warning(w)

better = lpg.gas_check(p, registry())
if better:
    st.warning(better + " To change the fuel, open *Review and edit inputs*, OPEX tab.")

def yrs(x):
    return "Not within lifetime" if x is None else f"{x:.1f} years"

cards = [
    ("Total capital investment", omr(I["tci"].value), "FCI + WC, excl. recoverable VAT"),
    ("Annual revenue", omr(I["revenue"].value) + "/yr", f"steady-state year {r.steady_year}"),
    ("Annual operating cost", omr(I["opex_total"].value) + "/yr",
     f"fixed {omr(I['opex_fixed'].value)} · variable {omr(I['opex_variable'].value)}"),
    ("EBITDA", omr(I["ebitda"].value) + "/yr", f"margin {pct(I['ebitda_margin'].value)} · "
     f"life average {omr(I['avg_ebitda'].value)}/yr"),
    ("Annual net profit", omr(I["net_profit"].value) + "/yr", "after interest and tax"),
    ("Unit production cost", f"{num(I['unit_cost'].value, 2)} OMR/{u}",
     f"cash cost {num(I['unit_cash_cost'].value, 2)}"),
    ("Minimum selling price", f"{num(I['msp'].value, 2)} OMR/{u}", "price at NPV = 0"),
    ("NPV (project)", omr(I["npv"].value), f"at {pct(p.financing.discount_rate)} discount rate"),
    ("IRR (project)", pct(I["irr"].value), r.irr_project.message[:60] if r.irr_project.message else "unlevered"),
    ("ROI", pct(I["roi"].value) + "/yr", "avg net profit ÷ TCI"),
    ("Payback after start-up", f"{yrs(I['payback'].value)}",
     f"discounted: {yrs(I['discounted_payback'].value)} · recovered at EOY "
     f"{'—' if I['payback_eoy'].value is None else int(I['payback_eoy'].value)}"),
    ("Break-even capacity", pct(I["breakeven_fraction"].value) + " of nameplate",
     f"{num(I['breakeven_quantity'].value)} {u}/yr saleable"),
    ("Equity NPV / IRR", omr(I["npv_equity"].value), f"equity IRR {pct(I['irr_equity'].value)}"),
    ("Annual worth (project)", omr(I["aw"].value) + "/yr", "NPV spread over the project life"),
    ("Cash break-even", pct(I["cash_breakeven_fraction"].value) + " of nameplate", "covers cash costs only"),
]
for row in range(0, len(cards), 5):
    cols = st.columns(5)
    for c, (l, v, s) in zip(cols, cards[row:row + 5]):
        c.markdown(kpi(l, v, s), unsafe_allow_html=True)

npv = I["npv"].value
ev = assess(p, r)
if npv is not None and ev.positive is None:
    st.warning(f"**{ev.verdict}** Open *Evidence & price search* to see what to replace and to look up prices.")
elif npv is not None:
    verdict = ("**Preliminary verdict: economically attractive at these assumptions** (NPV > 0)."
               if npv > 0 else "**Preliminary verdict: not attractive at these assumptions** (NPV < 0).")
    if ev.npv_low_cost is not None:
        verdict = f"**Preliminary verdict:** {ev.verdict}"
    st.info(verdict + " This is a screening-level estimate; see the sensitivity and scenario pages "
            "before drawing conclusions.")

areg = register(p, registry())
n_unv = unverified_count(areg)
with st.expander(f"Assumptions register: where the key inputs come from ({n_unv} of {len(areg)} are not "
                 "from an official source)", expanded=False):
    st.dataframe(areg, hide_index=True, use_container_width=True,
                 column_config={"Link": st.column_config.LinkColumn(display_text="open")})
    st.caption("Only values read from the responsible authority's own publication are labelled *Official source*. "
               "Change any value on the Project Inputs page; see Data Sources → *How to obtain a value* for whom to ask.")

t1, t2, t3, t4, t5, t6 = st.tabs(["Cash-flow diagram", "Costs", "Unit cost", "Indicator details",
                                  "Cash-flow table", "Process (3D sketch and block flow diagram)"])
df = r.table
c_yrs, N = p.spec.construction_years, p.spec.lifetime_years

def show(fig, data: pd.DataFrame, key: str):
    st.plotly_chart(fig, use_container_width=True, key=f"fig_{key}")
    with st.expander("Data behind this chart"):
        st.dataframe(data, use_container_width=True, hide_index=True)

with t1:
    if c_yrs:
        st.markdown(f"**Timeline (end-of-year basis):** EOY 0 project start · construction years 1–{c_yrs} "
                    f"(spending booked at EOY 1–{c_yrs}) · start-up and working capital at EOY {c_yrs} · "
                    f"operating years 1–{N} at EOY {c_yrs + 1}–{c_yrs + N} · salvage and working-capital "
                    f"recovery at EOY {c_yrs + N}. NPV is the present worth at EOY 0.")
    else:
        st.markdown(f"**Timeline (end-of-year basis):** investment at EOY 0 · operating years at EOY 1–{N} · "
                    f"salvage and working-capital recovery at EOY {N}. NPV is the present worth at EOY 0.")
    show(charts.cash_flow_diagram(df), long_table(df).iloc[:, :11], "cfd")
    st.caption("Bars below zero are cash out (construction investment, working capital, income tax); bars above "
               "zero are cash in (operating cash flow, terminal salvage and working-capital recovery). The black "
               "line is the net project cash flow used for NPV, IRR and payback. Depreciation is not a cash flow; "
               "it only lowers the income tax (see the cash-flow table).")
    c1, c2 = st.columns(2)
    with c1:
        show(charts.annual_cash_flow(df), df[["year", "project_cash_flow"]], "acf")
    with c2:
        show(charts.cumulative_cash_flow(df),
             df[["year", "cumulative_project_cf", "cumulative_discounted_project_cf"]], "ccf")
    show(charts.revenue_vs_cost(df),
         df[df.operating_year > 0][["year", "operating_year", "revenue", "variable_opex", "fixed_opex"]], "rvc")
    show(charts.annual_cash_flow(df, "equity_cash_flow", "Annual equity cash flow (after debt service)"),
         df[["year", "equity_cash_flow", "debt_drawdown", "interest", "principal_repayment"]], "ecf")
with t2:
    c1, c2 = st.columns(2)
    with c1:
        cap = {k: v for k, v in r.capex.categories.items()}
        show(charts.breakdown_bar(cap, "CAPEX breakdown (OMR)"),
             pd.DataFrame(cap.items(), columns=["Category", "OMR"]), "capex")
    with c2:
        show(charts.breakdown_bar(r.opex_breakdown, f"OPEX breakdown, year {r.steady_year} (OMR/yr)"),
             pd.DataFrame(r.opex_breakdown.items(), columns=["Category", "OMR/yr"]), "opex")
    st.caption(f"Input VAT on CAPEX: {omr(r.capex.input_vat)}, of which recoverable "
               f"{omr(r.capex.vat_recoverable)} (timing only, excluded from TCI) and non-recoverable "
               f"{omr(r.capex.vat_non_recoverable)} (capitalised). Customs duty capitalised: "
               f"{omr(r.capex.customs_duty)}.")
with t3:
    show(charts.unit_cost_bar(r.unit_cost, u, p.revenue.price, I["msp"].value),
         pd.DataFrame(r.unit_cost.items(), columns=["Component", f"OMR/{u}"]), "unit")
with t4:
    for key, ind in I.items():
        val = ind.value
        if ind.unit == "fraction" or ind.unit.startswith("fraction"):
            sval = pct(val)
        elif ind.unit == "OMR" or ind.unit.startswith("OMR/year"):
            sval = omr(val)
        else:
            sval = num(val, 2)
        with st.expander(f"{ind.name}: {sval} ({ind.unit})"):
            st.markdown(f"**Formula:** `{ind.formula}`")
            st.markdown(f"**Method:** {ind.method}")
            if ind.inputs:
                st.markdown("**Inputs:**")
                st.json({k: (round(v, 4) if isinstance(v, float) else v) for k, v in ind.inputs.items()})
            if ind.interpretation:
                st.markdown(f"**Interpretation:** {ind.interpretation}")
with t5:
    view = st.radio("Layout", ["Cash-flow statement (items × EOY)", "Year by year (EOY × items)", "Full engine table"],
                    horizontal=True, key="cf_layout")
    if view.startswith("Cash-flow statement"):
        stmt = statement(df)
        st.dataframe(stmt.style.format("{:,.0f}").format("{:.4f}", subset=pd.IndexSlice[
            ["Discount factor (P/F, r, EOY)"], :]), use_container_width=True)
        st.caption("Discount factor row: (P/F, r, EOY) = (1 + r)^−EOY. Net project cash flow = sum of the "
                   "component rows above it; depreciation is shown as a memo line only.")
    elif view.startswith("Year by year"):
        st.dataframe(long_table(df).round(4), use_container_width=True, hide_index=True)
    cols = ["year", "operating_year", "phase", "utilization", "actual_production", "saleable_production", "revenue",
            "opex", "ebitda", "depreciation", "interest", "ebt", "corporate_tax", "net_profit",
            "fixed_capital_spend", "working_capital_change", "vat_paid_recoverable", "vat_refund",
            "salvage_value", "project_cash_flow", "cumulative_project_cf", "discounted_project_cf",
            "cumulative_discounted_project_cf", "equity_cash_flow"]
    if view == "Full engine table":
        st.dataframe(df[cols].round(2), use_container_width=True, hide_index=True)
    st.download_button("Download full cash-flow table (CSV)", df.to_csv(index=False).encode(),
                       "cash_flows.csv", "text/csv")
with t6:
    from ofa.costing.equipment_list import cost_items
    from ofa.knowledge import equipment as eqk
    from ofa.ui import plant3d
    _p = st.session_state["project"]
    proc = process_for(_p)
    _d = eqk.design_for(_p)
    _rows = cost_items(_d["items"], _d.get("target_ce", 797.9))
    _fam = eqk.FAMILIES[eqk.route_of(_d["family"])]
    _view = st.radio("3D view", ["Whole site", "Process area"], horizontal=True, key="dash_view")
    st.plotly_chart(plant3d.figure(_rows, eqk.steps_of(_d), _fam["name"], height=600, view="site" if _view == "Whole site" else "process"),
                    use_container_width=True, config={"displaylogo": False}, key="dash_plot")
    st.caption("Main equipment at its listed size (drag to turn, hover for size, cost and source). Edit the "
               "equipment, sizes and quotations on the *Equipment costs & 3D plant* page.")
    try:
        st.page_link("pages/14_Equipment_and_3D.py", label="Open Equipment costs & 3D plant", icon="🏗️")
    except Exception:  # noqa: BLE001
        pass
    c1, c2 = st.columns([1.3, 1])
    c1.image(bfd.png(proc), use_container_width=True)
    c2.markdown(f"**Process route:** {st.session_state['project'].meta.technology or 'not specified'}")
    if proc.get("reaction"):
        c2.markdown(f"**Chemistry / basis:** {proc['reaction']}")
    c2.caption(f"Diagram source: {proc.get('source', 'project inputs')}. Main steps come from the process "
               "knowledge base; feeds are your material and utility lines. It is a screening-level block "
               "diagram, not a process design.")
