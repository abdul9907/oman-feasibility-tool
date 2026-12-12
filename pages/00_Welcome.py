"""Oman Industrial Feasibility Assistant: home page (layout after the project author's reference design).

Shown as the Home page by the navigation in Home.py.
"""
import streamlit as st

from ofa import APP_NAME, __version__
from ofa.storage import projects as store
from ofa.ui import theme
from ofa.ui.state import get_project, results, set_project, sidebar_summary

st.set_page_config(page_title=APP_NAME, page_icon="🏭", layout="wide")
sidebar_summary()

T = theme
st.markdown(f"""
<style>
.st-key-hero {{position: relative; border-radius: 10px; padding: 2.3rem 2.6rem 2.1rem 2.6rem; min-height: 340px;
  background: linear-gradient(90deg, #F3F5F6 0%, #F3F5F6 38%, rgba(243,245,246,.92) 46%, rgba(243,245,246,.3) 60%,
  rgba(243,245,246,0) 70%), url("{T.data_uri('hero')}") right bottom / auto 100% no-repeat, #E4EBF0;
  box-shadow: 0 10px 28px rgba(27,37,46,.10); border: 1px solid #D3DAE0; border-left: 6px solid {T.ACCENT};
  margin-bottom: 1.2rem;}}
.hero-title {{font-size: 2.45rem; line-height: 1.12; font-weight: 800; color: {T.INK}; margin: .2rem 0 .7rem 0;
  max-width: 560px; letter-spacing: -.015em;}}
.hero-title .g {{color: {T.PRIMARY};}}
.hero-sub {{font-size: 1.12rem; color: #3E4C57; margin: 0; max-width: 540px;}}
.hero-rule {{width: 150px; height: 7px; border-radius: 1px; margin: .9rem 0 1.3rem 0;
  background: repeating-linear-gradient(-45deg, {T.ACCENT} 0 9px, {T.INK} 9px 18px);}}
.hero-kicker {{font-size: .78rem; font-weight: 700; letter-spacing: .14em; text-transform: uppercase;
  color: {T.PRIMARY_2};}}
.st-key-hero [data-testid="stBaseButton-primary"], .st-key-hero [data-testid="stBaseButton-secondary"] {{
  padding: .65rem 1.3rem; font-size: 1rem; border-radius: 6px;}}
.cardhead {{display: flex; justify-content: space-between; align-items: center; margin-bottom: .5rem;}}
.cardhead h4 {{margin: 0; padding: 0; color: {T.INK}; font-size: 1.15rem; font-weight: 700;}}
.proj-name {{font-weight: 700; color: {T.INK}; font-size: .98rem; margin-bottom: .15rem;}}
.proj-sub {{color: {T.MUTED}; font-size: .82rem; margin-top: .2rem;}}
.st-key-card_projects [data-testid="stImage"] img {{border-radius: 6px;}}
.st-key-card_tools [data-testid="stBaseButton-secondary"] {{height: 92px; border-radius: 8px; border: 1px solid #D3DAE0;
  background: linear-gradient(180deg, #FFFFFF, #F1F4F6); box-shadow: 0 3px 8px rgba(27,37,46,.06); color: {T.INK};}}
.st-key-card_tools [data-testid="stBaseButton-secondary"]:hover {{border-color: {T.ACCENT};}}
.st-key-card_tools button span[data-has-shortcut] {{display: flex; flex-direction: column; align-items: center;
  gap: .3rem;}}
.st-key-card_tools button [data-testid="stIconMaterial"] {{font-size: 1.9rem; color: {T.PRIMARY};}}
.st-key-card_tools button [data-testid="stMarkdownContainer"] {{white-space: normal; overflow: visible;
  text-overflow: clip; text-align: center;}}
.st-key-card_tools button {{padding: .35rem .25rem;}}
.st-key-card_tools button p {{font-size: .8rem; line-height: 1.2; font-weight: 600; white-space: normal;
  word-break: keep-all; overflow-wrap: normal; hyphens: none;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"] {{
  width: 100%; justify-content: flex-start; padding: .55rem .7rem; border-radius: 6px; color: {T.INK};
  border-bottom: 1px solid #E6EBEF;}}
.st-key-card_learn button > div {{width: 100%; justify-content: flex-start;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"]:hover {{background: #E8EEF2;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"] [data-testid="stIconMaterial"] {{color: {T.PRIMARY};
  font-size: 1.35rem; margin-right: .5rem;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"]::after {{content: "›"; margin-left: auto; font-size: 1.3rem;
  color: {T.MUTED};}}
.st-key-features {{background: #FFFFFF; border-radius: 10px; border: 1px solid #D3DAE0;
  padding: 1rem 1.4rem; box-shadow: 0 6px 18px rgba(27,37,46,.06); margin-top: 1.1rem;}}
.st-key-features span[role="img"] {{font-size: 2.1rem !important; color: {T.PRIMARY}; vertical-align: middle;
  margin-right: .5rem;}}
.st-key-features p {{font-size: .98rem; color: {T.INK}; margin: 0; display: flex; align-items: center; gap: .7rem;
  line-height: 1.3;}}
.foot {{color: #7A8894; font-size: .8rem; margin-top: 1.6rem;}}
</style>
""", unsafe_allow_html=True)


def _start_new():
    st.session_state["wiz"], st.session_state["wiz_step"] = {}, 0
    st.session_state.pop("qs_draft", None)
    st.switch_page("pages/0_Quick_Start.py")


# ---------------------------------------------------------------------------------------------- hero
with st.container(key="hero"):
    st.markdown(
        '<div class="hero-kicker">Techno-economic screening · process industries</div>'
        '<div class="hero-title">Screen an industrial project idea <span class="g">for Oman</span></div>'
        '<p class="hero-sub">A screening-level techno-economic assessment. Results are preliminary estimates '
        'to be confirmed with quotations and official tariffs.</p><div class="hero-rule"></div>',
        unsafe_allow_html=True)
    b1, b2, _ = st.columns([1.15, 0.95, 2.6])
    if b1.button("Start New Assessment", type="primary", icon=":material/play_circle:", use_container_width=True):
        _start_new()
    if b2.button("Open Project", icon=":material/folder_open:", use_container_width=True):
        st.switch_page("pages/9_Projects.py")


# ---------------------------------------------------------------------------------------------- cards
@st.cache_data(show_spinner=False)
def _sample_npv(path: str, mtime: float):
    from ofa.data.apply import apply_location
    from ofa.engine import evaluate
    from ofa.ui.state import registry
    p = store.load(path)
    if p.spec.location_id:
        p = apply_location(p, registry(), p.spec.location_id)[0]
    return evaluate(p).value("npv")


def _badge(npv):
    if npv is None:
        return '<span class="badge b-old">Incomplete</span>'
    return ('<span class="badge b-feas">Feasible</span>' if npv >= 0 else
            '<span class="badge b-infeas">Infeasible</span>')


SAMPLES = [("case_c", "thumb_refinery.jpg", "Exploring alternatives", "pages/13_Improve_and_Alternatives.py"),
           ("case_d", "thumb_tanks.jpg", "Complete assessment", "pages/3_Results_Dashboard.py")]
samples = {s["path"].name[:6]: s for s in store.list_samples()}

c1, c2, c3 = st.columns([1.05, 1.08, 1], gap="medium")
with c1, st.container(key="card_projects"):
    h1, h2 = st.columns([2, 1])
    h1.markdown("#### :material/folder_open: Your Projects")
    if h2.button("View all", icon=":material/arrow_forward:", type="tertiary", key="viewall"):
        st.switch_page("pages/9_Projects.py")
    cur = get_project()
    if cur is not None:
        r, _ = results()
        a, b = st.columns([3.2, 1])
        a.markdown(f'<div class="proj-name">{cur.meta.name}</div>{_badge(r.value("npv") if r else None)}'
                   f'<div class="proj-sub">Open now · {cur.meta.product or "—"}</div>', unsafe_allow_html=True)
        if b.button("", icon=":material/chevron_right:", key="open_cur", help="Open the results"):
            st.switch_page("pages/3_Results_Dashboard.py")
    for key, img, sub, target in SAMPLES:
        s = samples.get(key)
        if not s:
            continue
        npv = _sample_npv(str(s["path"]), s["path"].stat().st_mtime)
        a, b, c = st.columns([1.25, 2.4, 0.6], vertical_alignment="center")
        a.image(str(T.ASSETS / img), use_container_width=True)
        name = s["name"].split(":")[0]
        b.markdown(f'<div class="proj-name">Sample {name}</div>{_badge(npv)}'
                   f'<div class="proj-sub">{sub}</div>', unsafe_allow_html=True)
        if c.button("", icon=":material/chevron_right:", key=f"open_{key}", help=f"Open {s['name']}"):
            set_project(store.load(s["path"]), reapply_location=True)
            st.switch_page(target)

    a, b = st.columns([3.2, 1], vertical_alignment="center")
    a.markdown('<div class="proj-name">New assessment</div><div class="proj-sub">Four questions, the AI drafts the '
               'rest for you to approve</div>', unsafe_allow_html=True)
    if b.button("", icon=":material/add:", key="new_from_card", help="Start a new assessment"):
        _start_new()

TOOLS = [("Economic Assessment", "calculate", "pages/3_Results_Dashboard.py"),
         ("Location Comparison", "location_on", "pages/6_Location_Comparison.py"),
         ("Scenario Analysis", "trending_up", "pages/4_Scenarios.py"),
         ("Sensitivity Analysis", "show_chart", "pages/5_Sensitivity.py"),
         ("Oman Database", "database", "pages/10_Data_Sources.py"),
         ("AI Assistant", "smart_toy", "pages/7_AI_Assistant.py"),
         ("Equipment & 3D Plant", "precision_manufacturing", "pages/14_Equipment_and_3D.py"),
         ("Make vs Trade", "compare_arrows", "pages/13_Improve_and_Alternatives.py"),
         ("Download Report", "description", "pages/8_Report.py"),
         ("Upload Quotation", "request_quote", "pages/17_Upload_Quotation.py"),
         ("Update Oman Data", "cloud_upload", "pages/10_Data_Sources.py"),
         ("Environmental Check", "eco", "pages/16_Environmental_Assessment.py")]
with c2, st.container(key="card_tools"):
    st.markdown("#### :material/apps: Core Tools")
    for row in range(0, len(TOOLS), 3):
        cols = st.columns(3, gap="small")
        for col, (label, icon, target) in zip(cols, TOOLS[row:row + 3]):
            if col.button(label, icon=f":material/{icon}:", key=f"tool_{icon}", use_container_width=True):
                st.switch_page(target)

LEARN = [("User Guide", "menu_book", "guide"), ("Worked Example", "lightbulb", "example"),
         ("Economic Methodology", "article", "method"), ("Data Sources", "link", "data"),
         ("Electricity Tariffs 2026", "bolt", "electricity")]
with c3, st.container(key="card_learn"):
    st.markdown("#### :material/auto_stories: Learn & Explore")
    for label, icon, section in LEARN:
        if st.button(label, icon=f":material/{icon}:", key=f"learn_{section}", type="tertiary",
                     use_container_width=True):
            if section == "method":
                st.switch_page("pages/11_Methodology_Validation.py")
            if section == "data":
                st.switch_page("pages/10_Data_Sources.py")
            st.session_state["guide_section"] = section
            st.switch_page("pages/15_Guides_and_Help.py")

with st.expander("How the assessment works, and the design principles behind it"):
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown(
            """
1. **Describe the project.** Industry, product, capacity and location: the quick start drafts every other
   input and a block flow diagram for you to approve, or use the detailed wizard.
2. **Refine the cost model.** CAPEX, OPEX, revenue and financing, pre-filled from referenced Oman location data
   (including the 2026 bulk electricity tariff by season and time of day) and flagged where you must supply a value.
3. **Cost the main equipment.** The process is recognised, its main equipment listed and costed with published
   correlations (formula and source shown), and drawn as a rotatable 3D plant sketch.
4. **Get the indicators.** TCI, operating costs, revenue, net profit, unit cost, minimum selling price, NPV, IRR,
   ROI, payback periods, break-even capacity and full end-of-year cash flows.
5. **Stress-test it.** Scenarios, sensitivity and tornado charts, location comparison, feasibility gap and
   make-vs-trade.
6. **Report.** Download a preliminary feasibility report (PDF) and the full calculation workbook (Excel).
            """)
    with right:
        for line in [
            "**Deterministic engine.** Every number comes from tested engineering-economics formulas, never from "
            "AI text generation.",
            "**Traceable Oman data.** Each tariff, tax and incentive shows its source, date and conditions. "
            "Unverified values are labelled as such.",
            "**No guessed costs.** Equipment costs come from published correlations with the formula shown; "
            "equipment the database cannot cost needs your quotation.",
            "**AI as consultant, not calculator.** The assistant explains and proposes; you approve any assumption "
            "before it enters the assessment.",
        ]:
            st.markdown(f"- {line}")

st.markdown(
    f'<div class="foot">Version {__version__} · CHPE5412 Plant and Process Design, Sultan Qaboos University · '
    "Results are preliminary (screening-level) estimates and not investment advice.</div>",
    unsafe_allow_html=True)
