"""Session state, shared styling and formatting helpers for the Streamlit pages."""
from __future__ import annotations

import datetime as dt
import hashlib
from typing import Optional

import streamlit as st

from .. import APP_NAME
from ..data.apply import apply_location
from ..data.registry import SEED, Registry
from ..engine import evaluate
from ..models import InputError, Project

CSS = ""  # styling now lives in ofa.ui.theme (applied once by Home.py for every page)

STATUS_BADGE = {"verified": ("Official", "b-ver"), "verified_secondary": ("Secondary", "b-sec"),
                "outdated": ("Dated", "b-old"), "unavailable": ("Unavailable", "b-na"),
                "user_supplied": ("User", "b-usr")}


def page(title: str, subtitle: str = "", icon: str = "🏭") -> None:
    st.set_page_config(page_title=f"{title} · {APP_NAME}", page_icon=icon, layout="wide")
    st.markdown(f'<div class="pagehead"><h2>{title}</h2><p>{subtitle}</p>'
                f'<div class="rule"></div></div>', unsafe_allow_html=True)
    sidebar_summary()


@st.cache_resource(max_entries=1)
def _registry(seed_stamp: int) -> Registry:
    return Registry()


def registry() -> Registry:
    """The Oman database, shared by all sessions; opened again when an app update ships a new seed file."""
    return _registry(SEED.stat().st_mtime_ns)


def get_project() -> Optional[Project]:
    return st.session_state.get("project")


def set_project(p: Project, reapply_location: bool = True) -> None:
    if reapply_location and p.spec.location_id:
        p, report = apply_location(p, registry(), p.spec.location_id)
        st.session_state["location_report"] = report
    p.meta.modified = dt.datetime.now().isoformat(timespec="seconds")
    st.session_state["project"] = p


def _key(p: Project) -> str:
    return hashlib.sha1(p.to_json().encode()).hexdigest()


def results():
    """Evaluate the current project (cached on its content). Returns (results, error)."""
    p = get_project()
    if p is None:
        return None, "No project loaded"
    k = _key(p)
    cache = st.session_state.setdefault("_results_cache", {})
    if k not in cache:
        try:
            cache.clear()
            cache[k] = (evaluate(p), None)
        except InputError as exc:
            cache[k] = (None, str(exc))
    return cache[k]


def require_project() -> Project:
    p = get_project()
    if p is None:
        st.info("No assessment is open. Start one with the setup wizard or load a sample project.")
        c1, c2 = st.columns(2)
        if c1.button("Start the setup wizard", type="primary"):
            st.switch_page("pages/1_Setup_Wizard.py")
        if c2.button("Load a sample project"):
            st.switch_page("pages/9_Projects.py")
        st.stop()
    return p


def require_results():
    require_project()
    r, err = results()
    if err:
        st.error("The assessment cannot be calculated yet:")
        for e in err.split("; "):
            st.markdown(f"- {e}")
        st.page_link("pages/2_Project_Inputs.py", label="Complete the inputs", icon="✏️")
        st.stop()
    return r


def sidebar_summary() -> None:
    p = get_project()
    with st.sidebar:
        if p is None:
            st.caption("No assessment open")
            return
        st.markdown(f"**{p.meta.name}**")
        st.caption(f"{p.meta.product or '—'} · {p.meta.industry or '—'}")
        loc = registry().location(p.spec.location_id) if p.spec.location_id else None
        st.caption(f"📍 {loc['name'] if loc else 'No location selected'}")
        r, err = results()
        if r is not None:
            npv = r.value("npv")
            st.metric("NPV (project)", "—" if npv is None else omr(npv))
            irr = r.value("irr")
            st.metric("IRR", pct(irr))
        elif err:
            st.warning("Inputs incomplete")


# ------------------------------------------------------------------- formatting
def omr(x: Optional[float], digits: int = 0, unit: str = "OMR") -> str:
    if x is None:
        return "—"
    a = abs(x)
    if a >= 1e6:
        s = f"{x/1e6:,.2f} M"
    elif a >= 1e4:
        s = f"{x/1e3:,.1f} k"
    else:
        s = f"{x:,.{digits}f}"
    return f"{s} {unit}".strip()


def pct(x: Optional[float], d: int = 1) -> str:
    return "—" if x is None else f"{x*100:.{d}f} %"


def num(x: Optional[float], d: int = 0) -> str:
    return "—" if x is None else f"{x:,.{d}f}"


def kpi(label: str, value: str, sub: str = "") -> str:
    return f'<div class="kpi"><div class="l">{label}</div><div class="v">{value}</div>' \
           f'<div class="s">{sub}</div></div>'


def badge(status: str) -> str:
    t, c = STATUS_BADGE.get(status, (status, "b-na"))
    return f'<span class="badge {c}">{t}</span>'


def go(page_path: str, label: str = "Open the results") -> None:
    """Switch page; when the page registry is unavailable (a page run on its own), show a link instead."""
    try:
        st.switch_page(page_path)
    except st.errors.StreamlitAPIException:
        st.success(f"Done. {label} from the sidebar.")


def next_steps(items: list[tuple[str, str, str]], title: str = "Next step") -> None:
    """Show 'what to do next' links at the bottom of a page: [(page path, label, icon)]."""
    st.divider()
    st.markdown(f"**{title}**")
    cols = st.columns(len(items))
    for c, (path, label, icon) in zip(cols, items):
        try:
            c.page_link(path, label=label, icon=icon)
        except Exception:  # noqa: BLE001 - page registry unavailable when a page runs on its own
            c.caption(f"{icon} {label}")
