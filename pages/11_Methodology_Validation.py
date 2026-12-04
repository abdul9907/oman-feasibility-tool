"""How the numbers are calculated, and the evidence that they are right."""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from ofa.engine.cashflow import evaluate
from ofa.storage.projects import list_samples, load
from ofa.ui.state import omr, page, pct

ROOT = Path(__file__).resolve().parents[1]
page("Methodology & validation", "The formulas and accounting rules behind every result, the two "
     "validation case studies, and the automated test suite.", "🧪")

t_m, t_c, t_t = st.tabs(["Methodology", "Case studies", "Test suite"])

with t_m:
    md = ROOT / "docs" / "METHODOLOGY.md"
    st.markdown(md.read_text(encoding="utf-8") if md.exists() else "METHODOLOGY.md not found.")

with t_c:
    st.markdown("Two worked cases are shipped with the tool. Case A checks a mass-balance-driven process "
                "plant; case B checks a high-volume packaged-goods plant with a claimed incentive. "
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
