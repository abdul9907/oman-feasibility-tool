"""Upload a filled Excel input template, or read values from a PDF document (with approval)."""
import hashlib

import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.data.apply import apply_location
from ofa.documents import pdf_extract as px
from ofa.storage.template import SCALARS, build_template, check, read_template
from ofa.ui.state import get_project, go, next_steps, page, registry, set_project

page("Upload a template or a document",
     "Prepare the inputs offline in Excel and upload the file, or read costs, capacities and utilities from a "
     "PDF quotation, datasheet or report. Nothing from a document is used until you approve it.", "📥")
reg = registry()

st.markdown("**Supported files**")
st.markdown(
    "- ✅ The Excel input template from this page (`.xlsx`): read completely.\n"
    "- ✅ PDF documents (`.pdf`): quotations, datasheets, design or feasibility reports. The text of each page is "
    "read (scanned pages by OCR) and values with recognised units are listed **with their page number** for you "
    "to check and approve.\n"
    "- ✅ A project file saved by this tool (`.json`), on the *Projects* page.\n"
    "- ❌ Word files and other spreadsheets: save them as PDF first, or copy the values into the template.")
mode = st.radio("What do you want to upload?", ["Excel input template", "PDF document"], horizontal=True)

# ============================================================================== PDF document
if mode == "PDF document":
    cur = get_project()
    if cur is None:
        st.info("Open or create an assessment first (wizard, Quick Start or a sample): approved values are added to "
                "the open assessment.")
    ocr_ok = px.ocr_available()
    use_ocr = st.checkbox("Read scanned pages with OCR", value=ocr_ok, disabled=not ocr_ok,
                          help="OCR reads pages that are images. It can misread digits: always compare with the page.")
    if not ocr_ok:
        st.caption("OCR is not installed, so scanned pages are skipped. To enable it: "
                   "`pip install rapidocr_onnxruntime pypdfium2`.")
    pdf = st.file_uploader("PDF document", type=["pdf"], key="pdf_up")
    if pdf is None:
        st.stop()
    data = pdf.getvalue()
    key = hashlib.sha1(data).hexdigest() + str(use_ocr)
    if st.session_state.get("pdf_key") != key:
        with st.spinner("Reading the pages" + (" (OCR can take a few seconds per scanned page)" if use_ocr else "")):
            try:
                pages = px.read_pdf(data, use_ocr=use_ocr)
            except Exception as e:  # noqa: BLE001 - damaged or encrypted PDF
                st.error(f"This PDF cannot be read: {e}")
                st.stop()
        st.session_state.update(pdf_key=key, pdf_pages=pages, pdf_cands=px.extract(pages), pdf_log=None)
    pages, cands = st.session_state["pdf_pages"], st.session_state["pdf_cands"]

    st.subheader("1 · Pages read")
    st.dataframe(pd.DataFrame([{"Page": g.page, "How it was read": g.method, "Characters": len(g.text)}
                               for g in pages]), hide_index=True, use_container_width=True, height=160)
    with st.expander("Show the text of a page (to check a value against its source)"):
        pg = st.number_input("Page", 1, len(pages), 1)
        st.text(pages[pg - 1].text or "(no text)")

    st.subheader("2 · Values found: tick the ones to use")
    if not cands:
        st.warning("No values with a recognised unit were found. The tool only lists numbers followed by a unit "
                   "(e.g. USD 1,200,000; 250 t/day; 25 kWh/t; 85 %), so nothing is guessed.")
        st.stop()
    labels = {k: v[0] for k, v in px.TARGETS.items()}
    mats = [f"{i}: {m.name}" for i, m in enumerate(cur.opex.materials)] if cur else []
    df = pd.DataFrame([{"Use": False, "Page": c.page, "Found in": c.line, "Value": c.value, "Unit": c.unit,
                        "Import as": labels[c.target], "Item name": c.name,
                        "Raw material line": "", "Read by": c.method, "Note": c.note} for c in cands])
    ed = st.data_editor(df, hide_index=True, use_container_width=True, key="pdf_editor", column_config={
        "Use": st.column_config.CheckboxColumn("Use?", help="Tick only values you have checked on the page"),
        "Page": st.column_config.NumberColumn(disabled=True),
        "Found in": st.column_config.TextColumn(disabled=True, width="large"),
        "Value": st.column_config.NumberColumn(format="%.4g", help="Correct it here if the document was misread"),
        "Import as": st.column_config.SelectboxColumn(options=list(labels.values())),
        "Raw material line": st.column_config.SelectboxColumn(options=[""] + mats,
                                                              help="Only for 'Raw material price'"),
        "Read by": st.column_config.TextColumn(disabled=True), "Note": st.column_config.TextColumn(disabled=True)})
    st.caption("Percentages are shown as fractions (85 % = 0.85). Currency amounts in USD are converted with the "
               "project's exchange rate; EUR needs a rate first. Values read by OCR must be compared with the page.")

    st.subheader("3 · Import the approved values")
    chosen = ed[ed.Use]
    rev = {v: k for k, v in labels.items()}
    if chosen.empty:
        st.caption("Tick at least one row.")
    elif cur is None:
        st.caption("Open an assessment to import into.")
    elif st.button(f"Import {len(chosen)} approved value(s) into '{cur.meta.name}'", type="primary"):
        rows = [{"target": rev[x["Import as"]], "value": x.Value, "unit": x.Unit, "page": x.Page,
                 "name": x["Item name"], "material": int(x["Raw material line"].split(":")[0])
                 if x["Raw material line"] else -1} for _, x in chosen.iterrows() if rev[x["Import as"]]]
        try:
            newp, log = px.apply_approved(cur, rows, pdf.name)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        set_project(newp, reapply_location=True)
        st.session_state["pdf_log"] = log
    if st.session_state.get("pdf_log"):
        st.success("Imported (each value is tagged with the file name and page, and listed in the report's "
                   "assumptions register):\n\n" + "\n".join(f"- {x}" for x in st.session_state["pdf_log"]))
    next_steps([("pages/2_Project_Inputs.py", "Review and edit inputs", "✏️"),
                ("pages/3_Results_Dashboard.py", "Results dashboard", "📊"),
                ("pages/8_Report.py", "Generate the PDF / Excel report", "📄")])
    st.stop()

# ============================================================================== Excel template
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
