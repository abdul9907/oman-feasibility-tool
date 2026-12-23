"""Oman Industrial Feasibility Assistant: home page (layout after the project author's reference design).

Shown as the Home page by the navigation in Home.py.
"""
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa import APP_NAME, __version__
from ofa.storage import projects as store
from ofa.ui import theme
from ofa.ui.state import get_project, results, set_project, sidebar_summary

st.set_page_config(page_title=APP_NAME, page_icon="🏭", layout="wide")
sidebar_summary()

T = theme
st.markdown(f"""
<style>
.st-key-hero {{position: relative; border-radius: 24px; padding: 2.3rem 2.6rem 2.1rem 2.6rem; min-height: 340px;
  background: linear-gradient(90deg, #F2F7F7 0%, #F2F7F7 40%, rgba(242,247,247,.9) 47%, rgba(242,247,247,.35) 60%,
  rgba(242,247,247,0) 72%), url("{T.data_uri('hero_plant.jpg')}") right center / auto 100% no-repeat, #F2F7F7;
  box-shadow: 0 14px 36px rgba(17,97,92,.10); border: 1px solid rgba(255,255,255,.7); margin-bottom: 1.2rem;}}
.hero-title {{font-size: 2.65rem; line-height: 1.12; font-weight: 800; color: {T.INK}; margin: .2rem 0 .7rem 0;
  max-width: 640px; letter-spacing: -.015em;}}
.hero-title .g {{color: {T.TEAL};}}
.hero-sub {{font-size: 1.18rem; color: #3E5551; margin: 0;}}
.hero-rule {{width: 140px; height: 3px; border-radius: 3px; margin: .9rem 0 1.3rem 0;
  background: linear-gradient(90deg, {T.SAND}, rgba(201,163,106,0));}}
.oman-pill {{float: right; background: rgba(255,255,255,.85); border-radius: 999px; padding: .3rem .8rem;
  font-weight: 600; color: {T.INK}; box-shadow: 0 4px 12px rgba(0,0,0,.08); font-size: .9rem;}}
.st-key-hero [data-testid="stBaseButton-primary"], .st-key-hero [data-testid="stBaseButton-secondary"] {{
  padding: .65rem 1.3rem; font-size: 1rem; border-radius: 999px;}}
.cardhead {{display: flex; justify-content: space-between; align-items: center; margin-bottom: .5rem;}}
.cardhead h4 {{margin: 0; padding: 0; color: {T.INK}; font-size: 1.15rem; font-weight: 700;}}
.proj-name {{font-weight: 700; color: {T.INK}; font-size: .98rem; margin-bottom: .15rem;}}
.proj-sub {{color: {T.MUTED}; font-size: .82rem; margin-top: .2rem;}}
.st-key-card_projects [data-testid="stImage"] img {{border-radius: 12px;}}
.st-key-card_tools [data-testid="stBaseButton-secondary"] {{height: 92px; border-radius: 16px; border: 1px solid #E2ECE9;
  background: linear-gradient(180deg, #FFFFFF, #F4F9F8); box-shadow: 0 4px 12px rgba(17,97,92,.06); color: {T.INK};}}
.st-key-card_tools button span[data-has-shortcut] {{display: flex; flex-direction: column; align-items: center;
  gap: .3rem;}}
.st-key-card_tools button [data-testid="stIconMaterial"] {{font-size: 1.9rem; color: {T.TEAL};}}
.st-key-card_tools button [data-testid="stMarkdownContainer"] {{white-space: normal; overflow: visible;
  text-overflow: clip; text-align: center;}}
.st-key-card_tools button {{padding: .35rem .25rem;}}
.st-key-card_tools button p {{font-size: .8rem; line-height: 1.2; font-weight: 600; white-space: normal;
  word-break: keep-all; overflow-wrap: normal; hyphens: none;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"] {{
  width: 100%; justify-content: flex-start; padding: .55rem .7rem; border-radius: 12px; color: {T.INK};
  border-bottom: 1px solid #EEF2F1;}}
.st-key-card_learn button > div {{width: 100%; justify-content: flex-start;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"]:hover {{background: #EEF6F4;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"] [data-testid="stIconMaterial"] {{color: {T.TEAL};
  font-size: 1.35rem; margin-right: .5rem;}}
.st-key-card_learn [data-testid="stBaseButton-tertiary"]::after {{content: "›"; margin-left: auto; font-size: 1.3rem;
  color: {T.MUTED};}}
.st-key-features {{background: rgba(255,255,255,.82); border-radius: 18px; border: 1px solid #E2ECE9;
  padding: 1rem 1.4rem; box-shadow: 0 10px 28px rgba(17,97,92,.06); margin-top: 1.1rem;}}
.st-key-features span[role="img"] {{font-size: 2.1rem !important; color: {T.TEAL}; vertical-align: middle;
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
        '<div class="oman-pill">🇴🇲 Oman</div>'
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
    a.markdown('<div class="proj-name">New assessment</div><div class="proj-sub">Five questions, the AI drafts the '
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
6. **Report.** Download a preliminary feasibility report (PDF), a slide deck (PowerPoint) and the full
   calculation workbook (Excel).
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
