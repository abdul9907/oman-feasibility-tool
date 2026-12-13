"""Save, reopen, upload/download assessments, and open the sample case studies."""
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.models import Project
from ofa.storage import projects as store
from ofa.ui.state import get_project, page, set_project

page("Projects", "Save your assessment, reopen a saved one, or explore the sample case studies.", "📂")

p = get_project()
if p is not None:
    st.subheader("Current assessment")
    c1, c2 = st.columns(2)
    if c1.button("💾 Save on this server", type="primary"):
        path = store.save(p)
        st.success(f"Saved as {path.name}")
    c2.download_button("⬇️ Download project file (.json)", p.to_json().encode(),
                       f"{p.meta.name.replace(' ', '_')}.json", "application/json")
    st.caption("On a hosted demo the server copy may be cleared on restart: keep the downloaded "
               "file as your permanent copy.")

st.subheader("Sample projects (validation case studies)")
st.caption("All samples combine stoichiometric balances and referenced Oman data with clearly "
           "labelled **illustrative assumptions** (costs, prices). They are not real plant data. "
           "Case C is deliberately infeasible: open *Feasibility gap & make vs trade* to see its diagnosis "
           "and five alternatives. Case D was entered through the setup wizard (see the worked example).")
for s in store.list_samples():
    c1, c2 = st.columns([4, 1])
    c1.markdown(f"**{s['name']}**: {s['product']}")
    if c2.button("Open", key=f"s_{s['path'].name}"):
        set_project(store.load(s["path"]), reapply_location=True)
        st.switch_page("pages/3_Results_Dashboard.py")

st.subheader("Saved assessments")
saved = store.list_saved()
if not saved:
    st.caption("None yet.")
for s in saved:
    c1, c2 = st.columns([4, 1])
    c1.markdown(f"**{s['name']}** · {s['product']} · modified {s['modified']}")
    if c2.button("Open", key=f"o_{s['path'].name}"):
        set_project(store.load(s["path"]), reapply_location=True)
        st.switch_page("pages/3_Results_Dashboard.py")

st.subheader("Upload a project file")
up = st.file_uploader("Project file (.json)", type=["json"])
if up is not None:
    try:
        set_project(Project.from_json(up.read().decode("utf-8")), reapply_location=True)
        st.success("Loaded.")
        st.page_link("pages/3_Results_Dashboard.py", label="Open the results", icon="📊")
    except Exception as exc:  # noqa: BLE001
        st.error(f"Not a valid project file: {exc}")
