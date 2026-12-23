"""Generate the PDF report, the Excel workbook and the PowerPoint slides from the current assessment."""
import hashlib
import re
from datetime import date

import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.reporting.bundle import build
from ofa.reporting.excel_export import build_xlsx
from ofa.reporting.pdf_report import build_pdf
from ofa.reporting.pptx_report import build_pptx
from ofa.ui.state import omr, page, pct, registry, require_results

page("Report & export", "The same assessment in three formats: a full PDF report, an Excel workbook "
     "with every input, result and source, and an editable PowerPoint deck. All numbers come from the same engine run "
     "as the dashboard.", "📄")
r = require_results()
p = st.session_state["project"]
reg = registry()

c1, c2, c3 = st.columns(3)
c1.metric("NPV", omr(r.value("npv")))
c2.metric("IRR", pct(r.value("irr")))
c3.metric("Minimum selling price", omr(r.value("msp"), 2, r.indicators["msp"].unit))

st.markdown("##### Report options")
o1, o2 = st.columns(2)
swing = o1.slider("Sensitivity swing for the tornado chart (±%)", 5, 50, 20, 5) / 100
locs = {l["id"]: l["name"] for l in reg.locations()}
default_locs = list(dict.fromkeys(x for x in [p.spec.location_id, *p.spec.compare_locations] if x in locs))
picked = o2.multiselect("Locations to compare in section 15", list(locs), default=default_locs,
                        format_func=lambda k: locs[k])
scen = st.session_state.get("scen_vars")
st.caption("Scenario variations: " + ("your edited set from the Scenarios page." if scen else
                                       "the documented defaults (edit them on the Scenarios page)."))

slug = re.sub(r"[^a-zA-Z0-9]+", "_", p.meta.name).strip("_").lower() or "project"
stamp = date.today().isoformat()

key = hashlib.sha1(f"{p.to_json()}|{swing}|{picked}|{scen}".encode()).hexdigest()
if st.button("Generate report files", type="primary"):
    with st.spinner("Running scenarios, sensitivity and location comparison, then writing the files..."):
        b = build(p, reg, scenario_vars=scen, swing=swing, location_ids=picked or None)
        st.session_state["report_files"] = (build_pdf(b), build_xlsx(b), build_pptx(b))
        st.session_state["report_key"] = key

files = st.session_state.get("report_files")
if files and st.session_state.get("report_key") != key:
    st.warning("The project or the options changed after these files were made. Generate them again.")
elif files:
    pdf, xlsx, pptx = files
    d1, d2, d3 = st.columns(3)
    d1.download_button("⬇ Download PDF report", pdf, f"{slug}_feasibility_{stamp}.pdf", "application/pdf",
                       use_container_width=True)
    d2.download_button("⬇ Download Excel workbook", xlsx, f"{slug}_feasibility_{stamp}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       use_container_width=True)
    d3.download_button("⬇ Download PowerPoint", pptx, f"{slug}_feasibility_{stamp}.pptx",
                       "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                       use_container_width=True)
    st.success(f"Report ready: PDF {len(pdf) / 1024:,.0f} KB, Excel {len(xlsx) / 1024:,.0f} KB, PowerPoint "
               f"{len(pptx) / 1024:,.0f} KB. "
               "The Excel 'Cash flows' sheet recomputes NPV with its own formula next to the engine value.")

with st.expander("What the PDF contains"):
    st.markdown("""
1 Executive summary · 2 Project description · 3 Project specifications · 4 Location and site ·
5 Technical and economic assumptions · 6 CAPEX breakdown · 7 OPEX breakdown · 8 Revenue ·
9 Financing · 10 Methodology · 11 Financial indicators · 12 Annual cash-flow table ·
13 Scenarios · 14 Sensitivity (tornado) · 15 Location comparison · 16 Risks and uncertainties ·
17 Oman economic and regulatory references · 18 Conclusion and preliminary recommendation ·
19 Limitations and assumptions · Environmental screening · Ethical integrity and responsible use of AI
""")
with st.expander("What the Excel workbook and the PowerPoint contain"):
    st.markdown("""
**Excel:** summary with charts, indicators, inputs, assumptions with their sources, evidence behind the costs, CAPEX, OPEX,
cash flows with an NPV check formula, scenarios, sensitivity, locations, gas or LPG, environment, impact register, data sources.

**PowerPoint:** up to 12 slides with editable tables and charts: result, process, evidence, costs, cash flow, sensitivity and
scenarios, locations, gas or LPG, environment, risks and next steps, sources.
""")
