"""Visual theme: industrial (steel blue, graphite, safety amber) on light concrete with a faint blueprint grid.

Colours live in ``.streamlit/config.toml`` (Streamlit theme) and here (CSS for cards, sidebar, hero). The artwork is
vector drawing generated in ``ofa/ui/art.py`` (process plant skyline); ``ofa/ui/assets`` holds only the two
industrial photographs used as sample thumbnails.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from . import art

ASSETS = Path(__file__).resolve().parent / "assets"
PRIMARY, PRIMARY_2, ACCENT, INK, MUTED = "#1F4E6B", "#2F6E93", "#E39B12", "#1B252E", "#5B6873"
GREEN = "#1E8A5A"
SIDEBAR_BG = "#E7EBEE"
CANVAS = "#EEF1F3"
# older names kept for pages that import them
TEAL, TEAL_2, SAND = PRIMARY, PRIMARY_2, ACCENT


@lru_cache(maxsize=None)
def data_uri(name: str) -> str:
    if name == "hero":
        return art.hero_uri()
    raw = (ASSETS / name).read_bytes()
    mime = "image/jpeg" if name.endswith(".jpg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


@lru_cache(maxsize=None)
def _brand_svg() -> str:
    """Sidebar brand block: plant icon + title as vector text (crisp at any zoom)."""
    return art.brand_uri("Oman Industrial", "Feasibility Assistant", "PLAN  ·  ANALYZE  ·  COMPARE", INK, MUTED)


@lru_cache(maxsize=None)
def css() -> str:
    return f"""
<style>
/* ---------- canvas ---------- */
.stApp {{background-color: {CANVAS};
   background-image: linear-gradient(rgba(31,78,107,.045) 1px, transparent 1px),
     linear-gradient(90deg, rgba(31,78,107,.045) 1px, transparent 1px),
     linear-gradient(180deg, #E9EEF1 0%, #F2F3F2 100%);
   background-size: 28px 28px, 28px 28px, 100% 100%;}}
[data-testid="stMainBlockContainer"] {{padding-top: 1.8rem; max-width: 1280px;}}
[data-testid="stHeader"] {{background: transparent;}}
h1, h2, h3, h4 {{color: {INK}; letter-spacing: -.01em;}}
h1 [role="img"], h2 [role="img"], h3 [role="img"], h4 [role="img"] {{color: {PRIMARY};}}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {{background: {SIDEBAR_BG}; border-right: 1px solid #D3DAE0;
   border-top: 4px solid {ACCENT};}}
[data-testid="stSidebarContent"]::after {{content: ""; display: block; height: 150px; margin: .8rem -1rem 0 -1rem;
   background: url("{art.skyline_uri()}") bottom center / 100% auto no-repeat; opacity: .55;
   -webkit-mask-image: linear-gradient(to bottom, transparent 0, #000 45%);
   mask-image: linear-gradient(to bottom, transparent 0, #000 45%);}}
[data-testid="stSidebarHeader"] {{height: 2.2rem; padding-bottom: 0;}}
[data-testid="stSidebarNav"]::before {{content: ""; display: block; height: 160px; margin: -1.0rem .6rem .4rem .6rem;
   background: url("{_brand_svg()}") center top / contain no-repeat;}}
[data-testid="stNavSectionHeader"] p {{font-size: .72rem; text-transform: uppercase; letter-spacing: .06em;
   color: {MUTED}; font-weight: 700;}}
[data-testid="stSidebarNavLink"] {{border-radius: 6px; padding: .32rem .9rem; margin: 1px .35rem;
   transition: background .15s ease;}}
[data-testid="stSidebarNavLink"]:hover {{background: rgba(31,78,107,.09);}}
[data-testid="stSidebarNavLink"][aria-current="page"] {{background: linear-gradient(90deg, {PRIMARY} 0%, {PRIMARY_2} 100%);
   box-shadow: inset 4px 0 0 {ACCENT}, 0 3px 10px rgba(31,78,107,.25);}}
[data-testid="stSidebarNavLink"][aria-current="page"] p,
[data-testid="stSidebarNavLink"][aria-current="page"] span {{color: #fff !important; font-weight: 600;}}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {{color: {PRIMARY};}}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {{background: rgba(255,255,255,.75);
   border-radius: 8px; padding: .6rem .8rem; border: 1px solid #D6DDE3;}}

[data-testid="stSidebarUserContent"] [data-testid="stMetricValue"] {{font-size: 1.35rem;}}
[data-testid="stSidebarUserContent"] [data-testid="stMetric"] {{padding: .45rem .7rem; box-shadow: none;}}
div[class*="st-key-card"] h4 {{font-size: 1.15rem; padding-top: .2rem;}}

/* ---------- page header ---------- */
.pagehead {{margin: 0 0 1.1rem 0; padding: 0;}}
.pagehead h2 {{margin: 0; color: {INK}; font-weight: 750; font-size: 1.9rem; padding: 0;}}
.pagehead h2 .ic {{font-size: 1.6rem; margin-right: .35rem;}}
.pagehead p {{margin: .25rem 0 0 0; color: {MUTED}; font-size: 1rem; max-width: 980px;}}
.pagehead .rule {{width: 132px; height: 6px; border-radius: 1px; margin-top: .6rem;
   background: repeating-linear-gradient(-45deg, {ACCENT} 0 8px, {INK} 8px 16px);}}

/* ---------- cards, metrics, containers ---------- */
.kpi, [data-testid="stMetric"] {{background: #FFFFFF; border: 1px solid #D6DDE3; border-radius: 8px;
   border-top: 3px solid {PRIMARY}; box-shadow: 0 4px 12px rgba(27,37,46,.06);}}
.kpi {{padding: .8rem 1rem; min-height: 98px; margin-bottom: .6rem;}}
[data-testid="stMetric"] {{padding: .7rem .95rem;}}
.kpi .l {{font-size: .72rem; color: {MUTED}; text-transform: uppercase; letter-spacing: .05em; font-weight: 600;}}
.kpi .v {{font-size: 1.25rem; font-weight: 750; color: {PRIMARY}; margin-top: .15rem;
   font-variant-numeric: tabular-nums;}}
.kpi .s {{font-size: .76rem; color: {MUTED};}}
[data-testid="stVerticalBlockBorderWrapper"], div[class*="st-key-card"] {{border-radius: 10px;}}
div[class*="st-key-card"] {{background: #FFFFFF; border: 1px solid #D6DDE3; padding: 1rem 1.1rem;
   box-shadow: 0 6px 18px rgba(27,37,46,.07);}}
[data-testid="stExpander"] details {{border-radius: 8px; background: rgba(255,255,255,.85); border-color: #D6DDE3;}}
[data-testid="stDataFrame"], [data-testid="stTable"] {{border-radius: 6px; overflow: hidden;}}
[data-testid="stAlert"] {{border-radius: 8px;}}

/* ---------- buttons, tabs ---------- */
button[kind="primary"], [data-testid="stBaseButton-primary"] {{background: linear-gradient(180deg, {PRIMARY_2}, {PRIMARY});
   border: none; box-shadow: 0 3px 10px rgba(31,78,107,.28); font-weight: 600; letter-spacing: .01em;}}
button[kind="primary"]:hover {{filter: brightness(1.06);}}
button[kind="primary"]:disabled {{background: #D3DAE0; color: #5B6873; box-shadow: none;}}
[data-testid="stBaseButton-secondary"] {{border-color: {PRIMARY}; color: {PRIMARY}; background: #FFFFFF;
   font-weight: 600;}}
[data-testid="stBaseButton-secondary"]:hover {{background: #E8EEF2; color: {PRIMARY}; border-color: {PRIMARY};}}
[data-testid="stPageLink"] a {{border-radius: 6px;}}
[data-testid="stPageLink"] a:hover {{background: #E8EEF2;}}
.stTabs [data-baseweb="tab-list"] {{gap: .3rem; border-bottom: 2px solid #D3DAE0;}}
.stTabs [data-baseweb="tab"] {{border-radius: 6px 6px 0 0; padding: .45rem .9rem; font-weight: 600;}}
.stTabs [aria-selected="true"] {{background: #FFFFFF; color: {PRIMARY};}}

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
