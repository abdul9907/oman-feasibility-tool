"""Results dashboard: required indicators, charts with their data, and per-indicator method."""
import pandas as pd
import streamlit as st

from ofa.ai.drafter import process_for
from ofa.reporting import bfd
from ofa.ui import charts
from ofa.ui.state import kpi, num, omr, page, pct, require_results

page("Results dashboard", "All figures come from the deterministic calculation engine. "
     "Open any indicator to see its formula, inputs and interpretation.", "📊")
r = require_results()
I = r.indicators
u = r.base_unit
p = st.session_state["project"]

for w in r.warnings:
    st.warning(w)

def yrs(x):
    return "Not within lifetime" if x is None else f"{x:.1f} years"

cards = [
    ("Total capital investment", omr(I["tci"].value), "FCI + WC, excl. recoverable VAT"),
    ("Annual revenue", omr(I["revenue"].value) + "/yr", f"steady-state year {r.steady_year}"),
    ("Annual operating cost", omr(I["opex_total"].value) + "/yr",
     f"fixed {omr(I['opex_fixed'].value)} · variable {omr(I['opex_variable'].value)}"),
    ("Annual net profit", omr(I["net_profit"].value) + "/yr", "after interest and tax"),
    ("Unit production cost", f"{num(I['unit_cost'].value, 2)} OMR/{u}",
     f"cash cost {num(I['unit_cash_cost'].value, 2)}"),
    ("Minimum selling price", f"{num(I['msp'].value, 2)} OMR/{u}", "price at NPV = 0"),
    ("NPV (project)", omr(I["npv"].value), f"at {pct(p.financing.discount_rate)} discount rate"),
    ("IRR (project)", pct(I["irr"].value), r.irr_project.message[:60] if r.irr_project.message else "unlevered"),
    ("ROI", pct(I["roi"].value) + "/yr", "avg net profit ÷ TCI"),
    ("Payback (simple / discounted)", f"{yrs(I['payback'].value)}",
     f"discounted: {yrs(I['discounted_payback'].value)}"),
    ("Break-even capacity", pct(I["breakeven_fraction"].value) + " of nameplate",
     f"{num(I['breakeven_quantity'].value)} {u}/yr saleable"),
    ("Equity NPV / IRR", omr(I["npv_equity"].value), f"equity IRR {pct(I['irr_equity'].value)}"),
]
for row in range(0, len(cards), 4):
    cols = st.columns(4)
    for c, (l, v, s) in zip(cols, cards[row:row + 4]):
        c.markdown(kpi(l, v, s), unsafe_allow_html=True)

npv = I["npv"].value
if npv is not None:
    verdict = ("**Preliminary verdict: economically attractive at these assumptions** (NPV > 0)."
               if npv > 0 else "**Preliminary verdict: not attractive at these assumptions** (NPV < 0).")
    st.info(verdict + " This is a screening-level estimate; see the sensitivity and scenario pages "
            "before drawing conclusions.")

t1, t2, t3, t4, t5, t6 = st.tabs(["Cash flows", "Costs", "Unit cost", "Indicator details", "Cash-flow table",
                                  "Process (block flow diagram)"])
df = r.table

def show(fig, data: pd.DataFrame, key: str):
    st.plotly_chart(fig, use_container_width=True, key=f"fig_{key}")
    with st.expander("Data behind this chart"):
        st.dataframe(data, use_container_width=True, hide_index=True)

with t1:
    c1, c2 = st.columns(2)
    with c1:
        show(charts.annual_cash_flow(df), df[["year", "project_cash_flow"]], "acf")
    with c2:
        show(charts.cumulative_cash_flow(df),
             df[["year", "cumulative_project_cf", "cumulative_discounted_project_cf"]], "ccf")
    show(charts.revenue_vs_cost(df),
         df[df.phase == "operation"][["year", "revenue", "variable_opex", "fixed_opex"]], "rvc")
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
    cols = ["year", "phase", "utilization", "actual_production", "saleable_production", "revenue",
            "opex", "ebitda", "depreciation", "interest", "ebt", "corporate_tax", "net_profit",
            "fixed_capital_spend", "working_capital_change", "vat_paid_recoverable", "vat_refund",
            "salvage_value", "project_cash_flow", "cumulative_project_cf", "discounted_project_cf",
            "cumulative_discounted_project_cf", "equity_cash_flow"]
    st.dataframe(df[cols].round(2), use_container_width=True, hide_index=True)
    st.download_button("Download full cash-flow table (CSV)", df.to_csv(index=False).encode(),
                       "cash_flows.csv", "text/csv")
with t6:
    proc = process_for(st.session_state["project"])
    c1, c2 = st.columns([1.3, 1])
    c1.image(bfd.png(proc), use_container_width=True)
    c2.markdown(f"**Process route:** {st.session_state['project'].meta.technology or 'not specified'}")
    if proc.get("reaction"):
        c2.markdown(f"**Chemistry / basis:** {proc['reaction']}")
    c2.caption(f"Diagram source: {proc.get('source', 'project inputs')}. Main steps come from the process "
               "knowledge base; feeds are your material and utility lines. It is a screening-level block "
               "diagram, not a process design.")
