"""Upload a filled Excel input template: check it, run the engine, then go to results and report."""
import pandas as pd
import streamlit as st

from ofa.data.apply import apply_location
from ofa.storage.template import SCALARS, build_template, check, read_template
from ofa.ui.state import get_project, go, next_steps, page, registry, set_project

page("Upload a filled template",
     "Prepare the inputs offline in Excel, upload the file, and the tool checks it, lists anything missing, "
     "runs the calculation engine and produces the report.", "📥")
reg = registry()

st.markdown("**Supported files**")
st.markdown(
    "- ✅ The Excel input template from this page (`.xlsx`).\n"
    "- ✅ A project file saved by this tool (`.json`), on the *Open / save projects* page.\n"
    "- ❌ Other spreadsheets, PDF or Word design reports: their layout cannot be read reliably, so the tool does "
    "not try to guess numbers from them. Copy the values into the template instead.")

c1, c2 = st.columns(2)
c1.download_button("⬇ Blank template (.xlsx)", build_template(None, reg.locations()),
                   "feasibility_input_template.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
cur = get_project()
if cur is not None:
    c2.download_button("⬇ Template filled with the open assessment", build_template(cur, reg.locations()),
                       f"{cur.meta.name.replace(' ', '_')}_inputs.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

up = st.file_uploader("Upload the filled template", type=["xlsx"])
if up is None:
    st.stop()
try:
    p, problems, filled = read_template(up.getvalue())
except Exception as e:  # noqa: BLE001 - any unreadable workbook
    st.error(f"This file cannot be read as the tool's template: {e}")
    st.stop()

if p.spec.location_id and reg.location(p.spec.location_id) is None:
    problems.append(f"Unknown location id '{p.spec.location_id}' (see sheet 'Locations')")
    p.spec.location_id = None
if p.spec.location_id:
    p, loc_report = apply_location(p, reg, p.spec.location_id)
errors, warnings = check(p)

st.subheader("1 · What was read")
labels = {s[0]: s[1] for s in SCALARS}
st.caption(f"{len(filled)} inputs filled in the file; blank cells use published default assumptions or the Oman "
           "database for the chosen location.")
st.dataframe(pd.DataFrame([{"Input": labels.get(f, f.split('.')[-1].replace('_', ' ')), "Path": f}
                           for f in filled]), hide_index=True, use_container_width=True, height=220)

st.subheader("2 · Missing or invalid inputs")
issues = problems + errors
if issues:
    for x in issues:
        st.error(x)
    st.info("Correct these in the Excel file and upload it again, or load it as it is and complete the inputs "
            "on the *Review and edit inputs* page.")
else:
    st.success("No missing or invalid inputs: the assessment can be calculated.")
for w in warnings:
    st.warning(w)

st.subheader("3 · Calculate")
if st.button("Load these inputs" + (" and open the results" if not issues else ""), type="primary"):
    set_project(p, reapply_location=True)
    go("pages/3_Results_Dashboard.py" if not issues else "pages/2_Project_Inputs.py")

next_steps([("pages/3_Results_Dashboard.py", "Results dashboard", "📊"),
            ("pages/8_Report.py", "Generate the PDF / Excel report", "📄")])
