"""How the numbers are calculated, and the evidence that they are right."""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.engine.cashflow import evaluate
from ofa.storage.projects import list_samples, load
from ofa.ui import charts
from ofa.ui.state import omr, page, pct

ROOT = Path(__file__).resolve().parents[1]
page("Methodology & validation", "The formulas and accounting rules behind every result, the two "
     "validation case studies, and the automated test suite.", "🧪")

t_m, t_b, t_c, t_t = st.tabs(["Methodology", "Textbook validation (Example 5-1)", "Case studies", "Test suite"])

with t_m:
    md = ROOT / "docs" / "METHODOLOGY.md"
    st.markdown(md.read_text(encoding="utf-8") if md.exists() else "METHODOLOGY.md not found.")

with t_b:
    from validation.textbook_example_5_1 import build_project, run
    st.markdown("**Source:** Sullivan, Wicks & Koelling, *Engineering Economy*, 17th ed., Pearson 2019: Example 5-1 "
                "(PW), revisited in Examples 5-6 (FW), 5-8 (AW), 5-13 (IRR) and Table 5-2 (paybacks).")
    st.markdown("**Problem:** equipment costing \\$25,000 saves \\$8,000 per year for 5 years and is worth \\$5,000 at "
                "the end of year 5. MARR 20 %, end-of-year cash flows, no taxes. The inputs below are run through "
                "the tool's normal calculation engine; the book's answers are used only for the comparison.")
    rows, r = run()
    c1, c2 = st.columns([1, 1.4])
    with c1:
        bp = build_project()
        st.markdown("**Inputs as entered in the tool**")
        st.table(pd.DataFrame([
            ("Construction period", "0 years (investment at EOY 0)"),
            ("Known fixed capital", f"{bp.capex.fci_lump_sum:,.0f}"),
            ("Output × price", f"{bp.spec.capacity_value:,.0f} units/yr × {bp.revenue.price:.2f} = 8,000/yr"),
            ("Operating cost", "0 (savings are already net)"),
            ("Salvage (market) value", f"{bp.tax.salvage_pct:.0%} of fixed capital = 5,000 at EOY 5"),
            ("Discount rate (MARR)", f"{bp.financing.discount_rate:.0%}"),
            ("Tax, VAT, duty, debt, working capital", "0")], columns=["Input", "Value"]).set_index("Input"))
    with c2:
        st.plotly_chart(charts.cash_flow_diagram(r.table), use_container_width=True, key="ex51")
    view = pd.DataFrame([{"Quantity": x["quantity"], "Textbook": x["textbook"], "Tool": x["tool"],
                          "Difference": x["difference"],
                          "Result": "✅ pass" if x["pass"] else ("ℹ️ " + x["explanation"] if x["explanation"]
                                                                 else "❌ fail")} for x in rows])
    st.dataframe(view, hide_index=True, use_container_width=True,
                 column_config={"Textbook": st.column_config.NumberColumn(format="%.4f"),
                                "Tool": st.column_config.NumberColumn(format="%.4f"),
                                "Difference": st.column_config.NumberColumn(format="%.4f")})
    st.caption(f"Interpolated paybacks from the tool: {r.value('payback'):.3f} and {r.value('discounted_payback'):.3f} "
               "years; the book reports the whole EOY at which the balance turns positive. Small differences in "
               "PW/AW come from the book's 4-digit interest-factor tables; Table 5-2 sums rounded values. Full "
               "explanation in docs/VALIDATION.md.")

with t_c:
    st.markdown("Three worked cases are shipped with the tool. Case A checks a mass-balance-driven process "
                "plant, case C a small plant that is not feasible, and case D a project entered through the wizard. "
                "Inputs marked illustrative are teaching values, not market data.")
    rows = []
    for s in list_samples():
        p = load(s["path"])
        r = evaluate(p, compute_msp=True)
        rows.append({"Case": p.meta.name, "Location": p.spec.location_id, "TCI": omr(r.value("tci")),
                     "NPV": omr(r.value("npv")), "IRR": pct(r.value("irr")), "MSP": omr(r.value("msp"), 2, ""),
                     "Payback (yr)": f"{r.value('payback'):.1f}" if r.value("payback") else "n/a",
                     "Data basis": "; ".join(f"{k}: {v}" for k, v in (p.notes or {}).items())
                     if isinstance(p.notes, dict) else str(p.notes or "")})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.caption("Open a case from the Projects page to see every input and its provenance.")
    vd = ROOT / "docs" / "VALIDATION.md"
    if vd.exists():
        with st.expander("Validation report (docs/VALIDATION.md)", expanded=False):
            st.markdown(vd.read_text(encoding="utf-8"))

with t_t:
    st.markdown("The suite checks the engine against hand calculations, closed-form results and the "
                "independent `numpy-financial` library, checks the Oman database integrity rules, runs "
                "every page headlessly, reconciles the PDF/Excel figures with the engine, and tests the "
                "AI guardrails with a simulated model (no API key used).")
    if st.button("Run the test suite now", help="Takes about a minute."):
        with st.spinner("Running pytest..."):
            out = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"],
                                 cwd=ROOT, capture_output=True, text=True, timeout=900)
        tail = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr[-500:]
        (st.success if out.returncode == 0 else st.error)(tail)
        with st.expander("Full output"):
            st.code(out.stdout[-20000:] or out.stderr[-5000:])
