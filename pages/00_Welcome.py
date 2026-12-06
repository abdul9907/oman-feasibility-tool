"""Oman Industrial Feasibility Assistant: landing page.

Shown as the Home page by the navigation in Home.py.
"""
import streamlit as st

from ofa import APP_NAME, __version__
from ofa.ui.state import sidebar_summary

st.set_page_config(page_title=APP_NAME, page_icon="🏭", layout="wide")
sidebar_summary()

st.markdown(
    """
    <style>
      .block-container {padding-top: 2rem; max-width: 1200px;}
      .hero {background: linear-gradient(120deg, #0B3C49 0%, #0F5C6E 55%, #1F7A8C 100%);
             color: #fff; border-radius: 14px; padding: 2.6rem 2.8rem 2.2rem 2.8rem;
             margin-bottom: 1.6rem;}
      .hero h1 {color:#fff; font-size: 2.35rem; margin: 0 0 .5rem 0; font-weight: 700;}
      .hero p.sub {font-size: 1.12rem; opacity: .92; margin: 0 0 1.2rem 0; max-width: 820px;}
      .hero .tags span {display:inline-block; background: rgba(255,255,255,.14);
             border: 1px solid rgba(255,255,255,.25); border-radius: 20px;
             padding: .22rem .8rem; margin: 0 .4rem .4rem 0; font-size: .85rem;}
      .card {background:#fff; border:1px solid #DCE3E8; border-radius: 12px;
             padding: 1.1rem 1.1rem; min-height: 200px; margin-bottom:.5rem;}
      .card h4 {margin: .1rem 0 .5rem 0; color:#0B3C49; font-size:1.02rem; line-height:1.3;}
      .card p {color:#4A5A66; font-size:.86rem; margin:0; line-height:1.45;}
      .pill {font-size:.72rem; font-weight:600; color:#0F5C6E; background:#E3F0F3;
             border-radius: 6px; padding: .1rem .45rem;}
      .principle {border-left: 4px solid #0F5C6E; background:#fff; padding:.8rem 1rem;
             border-radius: 0 8px 8px 0; margin-bottom:.6rem; color:#334;}
      .foot {color:#7A8894; font-size:.8rem; margin-top: 2rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="hero">
      <h1>{APP_NAME}</h1>
      <p class="sub">An AI-enabled techno-economic decision-support platform for evaluating
      industrial investment opportunities in Oman.</p>
      <div class="tags">
        <span>Sohar</span><span>Duqm</span><span>Salalah</span><span>Muscat</span>
        <span>Industrial estates &amp; free zones</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

ENTRY_POINTS = [
    ("Start New Assessment", "Answer four questions (industry, product, capacity, location); the AI "
     "drafts every other input and a block flow diagram for you to approve.", "🚀", "pages/0_Quick_Start.py"),
    ("Continue Existing Assessment", "Open a saved project or upload a project file to keep "
     "working on it.", "📂", "pages/9_Projects.py"),
    ("Explore Sample Projects", "Walk through two worked case studies from different "
     "manufacturing industries.", "🧪", "pages/9_Projects.py"),
    ("Compare Industrial Locations", "Run the same plant in several Omani locations and see how "
     "tariffs, rent and incentives change the economics.", "🗺️", "pages/6_Location_Comparison.py"),
    ("Access Economic Data Sources", "Browse every Oman tariff, tax and incentive in the database "
     "with its official source, date and conditions.", "📚", "pages/10_Data_Sources.py"),
]

cols = st.columns(5, gap="small")
for col, (title, text, icon, target) in zip(cols, ENTRY_POINTS):
    with col:
        st.markdown(f'<div class="card"><h4>{icon} {title}</h4><p>{text}</p></div>',
                    unsafe_allow_html=True)
        if st.button("Open", key=f"btn_{title}", use_container_width=True):
            if title == "Start New Assessment":
                st.session_state["wiz"], st.session_state["wiz_step"] = {}, 0
                st.session_state.pop("qs_draft", None)
            st.switch_page(target)

st.write("")
left, right = st.columns([1.15, 1], gap="large")
with left:
    st.subheader("How the assessment works")
    st.markdown(
        """
1. **Describe the project.** Industry, product, capacity, location, operating hours,
   utilization and lifetime, through a guided wizard with suggested options.
2. **Refine the cost model.** CAPEX, OPEX, revenue and financing, pre-filled from referenced
   Oman location data where it exists, and flagged where you must supply a value.
3. **Get the indicators.** TCI, operating costs, revenue, net profit, unit cost, minimum selling
   price, NPV, IRR, ROI, payback periods, break-even capacity and full cash flows.
4. **Stress-test it.** Optimistic, realistic and pessimistic scenarios, sensitivity and tornado
   charts, and side-by-side location comparison.
5. **Report.** Download a preliminary feasibility report (PDF) and the full calculation workbook
   (Excel).
        """
    )
with right:
    st.subheader("Design principles")
    for p in [
        "<b>Deterministic engine.</b> Every number comes from tested engineering-economics "
        "formulas, never from AI text generation.",
        "<b>Traceable Oman data.</b> Each tariff, tax and incentive shows its source, date and "
        "conditions. Unverified values are labelled as such.",
        "<b>AI as consultant, not calculator.</b> The assistant explains and proposes; you approve "
        "any assumption before it enters the assessment.",
        "<b>No double-counting.</b> Recoverable VAT, depreciation, loan principal and incentives "
        "are treated by explicit accounting rules.",
    ]:
        st.markdown(f'<div class="principle">{p}</div>', unsafe_allow_html=True)

st.markdown(
    f'<div class="foot">Version {__version__} · CHPE5412 Plant and Process Design, Sultan Qaboos '
    "University · Results are preliminary (screening-level) estimates and not investment "
    "advice.</div>",
    unsafe_allow_html=True,
)
