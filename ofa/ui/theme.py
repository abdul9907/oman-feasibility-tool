"""Visual theme: deep teal and sand on light glassy cards, Omani fort artwork (after the user's reference design).

Colours live in ``.streamlit/config.toml`` (Streamlit theme) and here (CSS for cards, sidebar, hero). The
artwork in ``ofa/ui/assets`` was cropped from the reference image supplied by the project author.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
TEAL, TEAL_2, GREEN, SAND, INK, MUTED = "#11615C", "#2F8A7E", "#1E8A5A", "#C9A36A", "#17322F", "#5E716D"
SIDEBAR_BG = "#F4F1F2"


@lru_cache(maxsize=None)
def data_uri(name: str) -> str:
    raw = (ASSETS / name).read_bytes()
    mime = "image/jpeg" if name.endswith(".jpg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


@lru_cache(maxsize=None)
def _brand_svg() -> str:
    """Sidebar brand block: fort artwork + title as vector text (crisp at any zoom)."""
    svg = f"""<svg xmlns='http://www.w3.org/2000/svg' xmlns:xlink='http://www.w3.org/1999/xlink' width='260'
height='196' viewBox='0 0 260 196'><image x='25' y='0' width='210' height='116' href='{data_uri("logo_fort.jpg")}'
xlink:href='{data_uri("logo_fort.jpg")}'/><text x='130' y='140' text-anchor='middle'
font-family='Segoe UI, Helvetica, Arial, sans-serif' font-size='17.5' font-weight='700' fill='{INK}'>Oman Industrial</text>
<text x='130' y='162' text-anchor='middle' font-family='Segoe UI, Helvetica, Arial, sans-serif' font-size='17.5'
font-weight='700' fill='{INK}'>Feasibility Assistant</text><text x='130' y='186' text-anchor='middle'
font-family='Segoe UI, Helvetica, Arial, sans-serif' font-size='12.5' fill='{MUTED}'>Plan  •  Analyze  •  Compare</text></svg>"""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.replace("\n", " ").encode()).decode()


@lru_cache(maxsize=None)
def css() -> str:
    return f"""
<style>
/* ---------- canvas ---------- */
.stApp {{background: radial-gradient(1200px 500px at 75% -10%, #DDEFF2 0%, rgba(221,239,242,0) 60%),
         linear-gradient(180deg, #F3F8F8 0%, #F5F5F2 100%);}}
[data-testid="stMainBlockContainer"] {{padding-top: 1.8rem; max-width: 1280px;}}
[data-testid="stHeader"] {{background: transparent;}}
h1, h2, h3, h4 {{color: {INK}; letter-spacing: -.01em;}}
h1 [role="img"], h2 [role="img"], h3 [role="img"], h4 [role="img"] {{color: {TEAL};}}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {{background: {SIDEBAR_BG}; border-right: 1px solid #E7E2DC;}}
[data-testid="stSidebarContent"]::after {{content: ""; display: block; height: 180px; margin: .8rem -2rem 0 -2rem;
   background: url("{data_uri('sidebar_fort.jpg')}") bottom center / 100% auto no-repeat;
   -webkit-mask-image: linear-gradient(to bottom, transparent 0, #000 35%);
   mask-image: linear-gradient(to bottom, transparent 0, #000 35%);}}
[data-testid="stSidebarHeader"] {{height: 2.2rem; padding-bottom: 0;}}
[data-testid="stSidebarNav"]::before {{content: ""; display: block; height: 178px; margin: -1.2rem .6rem .4rem .6rem;
   background: url("{_brand_svg()}") center top / contain no-repeat;}}
[data-testid="stNavSectionHeader"] p {{font-size: .72rem; text-transform: uppercase; letter-spacing: .06em;
   color: {MUTED}; font-weight: 700;}}
[data-testid="stSidebarNavLink"] {{border-radius: 999px; padding: .32rem .9rem; margin: 1px .35rem;
   transition: background .15s ease;}}
[data-testid="stSidebarNavLink"]:hover {{background: rgba(17,97,92,.08);}}
[data-testid="stSidebarNavLink"][aria-current="page"] {{background: linear-gradient(90deg, {TEAL} 0%, {TEAL_2} 100%);
   box-shadow: 0 4px 12px rgba(17,97,92,.28);}}
[data-testid="stSidebarNavLink"][aria-current="page"] p,
[data-testid="stSidebarNavLink"][aria-current="page"] span {{color: #fff !important; font-weight: 600;}}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {{color: {TEAL};}}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {{background: rgba(255,255,255,.7);
   border-radius: 14px; padding: .6rem .8rem; border: 1px solid #ECE6DF;}}

[data-testid="stSidebarUserContent"] [data-testid="stMetricValue"] {{font-size: 1.35rem;}}
[data-testid="stSidebarUserContent"] [data-testid="stMetric"] {{padding: .45rem .7rem; box-shadow: none;}}
div[class*="st-key-card"] h4 {{font-size: 1.15rem; padding-top: .2rem;}}

/* ---------- page header ---------- */
.pagehead {{margin: 0 0 1.1rem 0; padding: 0;}}
.pagehead h2 {{margin: 0; color: {INK}; font-weight: 750; font-size: 1.9rem; padding: 0;}}
.pagehead h2 .ic {{font-size: 1.6rem; margin-right: .35rem;}}
.pagehead p {{margin: .25rem 0 0 0; color: {MUTED}; font-size: 1rem; max-width: 980px;}}
.pagehead .rule {{width: 120px; height: 3px; border-radius: 3px; margin-top: .55rem;
   background: linear-gradient(90deg, {SAND}, rgba(201,163,106,0));}}

/* ---------- cards, metrics, containers ---------- */
.kpi, [data-testid="stMetric"] {{background: rgba(255,255,255,.88); border: 1px solid #E2ECE9; border-radius: 16px;
   box-shadow: 0 6px 18px rgba(17,97,92,.07); backdrop-filter: blur(6px);}}
.kpi {{padding: .8rem 1rem; min-height: 98px; margin-bottom: .6rem;}}
[data-testid="stMetric"] {{padding: .7rem .95rem;}}
.kpi .l {{font-size: .72rem; color: {MUTED}; text-transform: uppercase; letter-spacing: .05em; font-weight: 600;}}
.kpi .v {{font-size: 1.25rem; font-weight: 750; color: {TEAL}; margin-top: .15rem;}}
.kpi .s {{font-size: .76rem; color: {MUTED};}}
[data-testid="stVerticalBlockBorderWrapper"], div[class*="st-key-card"] {{border-radius: 18px;}}
div[class*="st-key-card"] {{background: rgba(255,255,255,.86); border: 1px solid #E2ECE9; padding: 1rem 1.1rem;
   box-shadow: 0 10px 28px rgba(17,97,92,.08); backdrop-filter: blur(8px);}}
[data-testid="stExpander"] details {{border-radius: 14px; background: rgba(255,255,255,.75); border-color: #E2ECE9;}}
[data-testid="stDataFrame"], [data-testid="stTable"] {{border-radius: 12px; overflow: hidden;}}
[data-testid="stAlert"] {{border-radius: 14px;}}

/* ---------- buttons, tabs ---------- */
button[kind="primary"], [data-testid="stBaseButton-primary"] {{background: linear-gradient(90deg, {TEAL}, {TEAL_2});
   border: none; box-shadow: 0 6px 16px rgba(17,97,92,.25); font-weight: 600;}}
button[kind="primary"]:hover {{filter: brightness(1.06);}}
button[kind="primary"]:disabled {{background: #D5E0DD; color: #5E716D; box-shadow: none;}}
[data-testid="stBaseButton-secondary"] {{border-color: {TEAL}; color: {TEAL}; background: rgba(255,255,255,.85);
   font-weight: 600;}}
[data-testid="stBaseButton-secondary"]:hover {{background: #E9F3F1; color: {TEAL}; border-color: {TEAL};}}
[data-testid="stPageLink"] a {{border-radius: 12px;}}
[data-testid="stPageLink"] a:hover {{background: #EAF3F1;}}
.stTabs [data-baseweb="tab-list"] {{gap: .3rem; border-bottom: 1px solid #DCE7E4;}}
.stTabs [data-baseweb="tab"] {{border-radius: 10px 10px 0 0; padding: .45rem .9rem; font-weight: 600;}}
.stTabs [aria-selected="true"] {{background: rgba(255,255,255,.85); color: {TEAL};}}

/* ---------- badges ---------- */
.badge {{display: inline-block; font-size: .7rem; font-weight: 700; padding: .1rem .55rem; border-radius: 999px;
   margin-left: .3rem;}}
.b-ver {{background: #DFF3E7; color: #126B3A;}} .b-sec {{background: #E2EFF6; color: #1D5E86;}}
.b-old {{background: #FBEFD5; color: #8A5A00;}} .b-na {{background: #FBE3E4; color: #A42A33;}}
.b-usr {{background: #ECE8F8; color: #4B36A8;}}
.b-feas {{background: #DDF2E6; color: #11663A;}} .b-infeas {{background: #FBE1E3; color: #B0303B;}}
</style>
"""


def apply() -> None:
    import streamlit as st
    st.markdown(css(), unsafe_allow_html=True)
