"""Evidence check: which numbers carry the result, how well supported they are, and a search for sourced prices."""
import datetime as dt

import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.analysis.evidence import CLASSES, assess
from ofa.research import lookup
from ofa.ui.state import next_steps, page, registry, require_results, set_project

page("Evidence & price search", "See which numbers carry your result and how well supported they are. Then replace "
     "placeholders with prices from trade statistics, or with your own quotations.", "🔎")
r = require_results()
p = st.session_state["project"]
reg = registry()
ev = assess(p, r)
usd = p.fx_rates.get("USD")

cols = st.columns(4)
for c, k in zip(cols, CLASSES):
    c.metric(k, f"{ev.shares[k]:.0%}", help="Share of the annual cost. The investment is spread over the project life with "
                                            "the capital recovery factor.")
(st.info if ev.positive is not None else st.warning)(ev.verdict)

t1, t2, t3 = st.tabs(["What carries the cost", "Find a price", "Studies on this product"])
with t1:
    st.dataframe(pd.DataFrame([{"Cost item": x["item"], "OMR per year": round(x["annual"]), "Share of cost": x["share"] * 100,
                                "Evidence": CLASSES[x["cls"]]} for x in ev.items]), hide_index=True, use_container_width=True,
                 column_config={"Share of cost": st.column_config.ProgressColumn(format="%.0f %%", min_value=0, max_value=100),
                                "OMR per year": st.column_config.NumberColumn(format="localized")})
    st.caption("For each item the weaker of its price and its quantity sets the class. More than 40 % placeholders: the tool "
               "gives no verdict. Below that, it tests whether the sign of NPV holds with placeholders 30 % lower and 50 % higher.")

PER_T = {"t": 1.0, "kg": 1000.0}
targets = {}
for i, m in enumerate(p.opex.materials):
    if m.category in ("Raw materials", "Packaging") and m.unit in PER_T:
        targets[f"Raw material: {m.name}"] = (f"opex.materials[{i}].price", m.name, m.unit, "M")
if r.base_unit == "t":
    targets[f"Selling price: {p.meta.product}"] = ("revenue.price", p.meta.product, "t", "M")


@st.cache_data(ttl=86400, show_spinner=False)
def _hs():
    return lookup.hs_table()


@st.cache_data(ttl=86400, show_spinner=False)
def _values(code):
    return lookup.both_values(code)


@st.cache_data(ttl=86400, show_spinner=False)
def _reading(product):
    return lookup.reading(product)


with t2:
    st.markdown("The search uses **UN Comtrade** customs statistics: value ÷ weight of what Oman (or, if Oman reports nothing, "
                "the UAE or Saudi Arabia) really traded. It is an average over grades and countries, so treat it as an "
                "estimate until you have a quotation.")
    if not targets:
        st.info("No raw material is priced per tonne or kg in this project.")
    else:
        what = st.selectbox("Price to look up", list(targets), key="ev_target")
        path, default, unit, _ = targets[what]
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        term = a.text_input("Search words", value=default, key=f"ev_term_{path}",
                            help="Use the chemical or trade name, for example 'sulphur' or 'kaolin'. Only these words are searched.")
        if b.button("Search", type="primary", key="ev_go", use_container_width=True):
            try:
                with st.spinner("Searching the customs code list..."):
                    st.session_state["ev_codes"] = (path, lookup.match_hs(term, _hs()))
            except lookup.LookupFailed as e:
                st.session_state["ev_codes"] = (path, None)
                st.error(f"{e}. Nothing was changed. You can look the price up yourself at https://comtradeplus.un.org and "
                         "type it on Project Inputs.")
        got = st.session_state.get("ev_codes")
        if got and got[0] == path and got[1] is not None:
            if not got[1]:
                st.warning("No customs code matches these words. Try a more general name, or British spelling. "
                           "No price was guessed.")
            else:
                code = st.radio("Which description fits?", [x["code"] for x in got[1]], key=f"ev_code_{path}",
                                format_func=lambda c: f"{c}: " + next(x["text"] for x in got[1] if x["code"] == c))
                if st.button("Get the average price", key="ev_price"):
                    try:
                        with st.spinner("Reading trade statistics..."):
                            st.session_state["ev_value"] = (path, _values(code))
                    except lookup.LookupFailed as e:
                        st.session_state.pop("ev_value", None)
                        st.warning(f"{e}. Nothing was changed. Try another description from the list.")
        val = st.session_state.get("ev_value")
        if val and val[0] == path:
            tv = val[1][0]
            if len(val[1]) > 1:
                tv = st.radio("Which figure?", val[1], format_func=lookup.describe_trade, key="ev_which",
                              help="The larger quantity is listed first because it is closer to a bulk price. Import values "
                                   "include freight to Oman; export values do not.")
            omr = tv["usd_per_t"] * usd / PER_T[unit] if usd else None
            with st.container(border=True):
                st.markdown(f"**{lookup.describe_trade(tv)}** · [UN Comtrade]({tv['url']})")
                if omr is None:
                    st.warning("Enter the USD exchange rate on Project Inputs first.")
                else:
                    old = p.revenue.price if path == "revenue.price" else p.opex.materials[int(path.split("[")[1].split("]")[0])].price
                    st.markdown(f"That is **{omr:,.4g} OMR/{unit}**; the project uses "
                                f"{'no price' if old is None else f'{old:,.4g} OMR/{unit}'} now.")
                    if tv["small"]:
                        st.warning("Under 100 t was traded, so the average can be far from an industrial price.")
                    if st.button("Use this price", type="primary", key="ev_use"):
                        q = p.copy()
                        if path == "revenue.price":
                            q.revenue.price = round(omr, 4)
                        else:
                            q.opex.materials[int(path.split("[")[1].split("]")[0])].price = round(omr, 6)
                        q.provenance[path] = lookup.trade_tag(tv)
                        st.session_state.pop("ev_value", None)
                        set_project(q, reapply_location=False)
                        st.rerun()

with t3:
    st.markdown("Background on the process, from Wikipedia and OpenAlex. Read these to check the process steps, raw "
                "materials and consumption figures. The tool takes **no numbers** from them.")
    if st.button("Search for studies", key="ev_read"):
        with st.spinner("Searching..."):
            found, msgs = _reading(p.meta.product)
        q = p.copy()
        q.research = dict(q.research or {}, product=p.meta.product, reading=found, retrieved=dt.date.today().isoformat())
        st.session_state["ev_msgs"] = msgs + ([] if found or msgs else ["No study names this product in its title. "
                                                                         "That is a finding too: ask a technology supplier."])
        set_project(q, reapply_location=False)
        st.rerun()
    for m in st.session_state.pop("ev_msgs", []):
        st.warning(m)
    res = p.research or {}
    if res.get("reading") and res.get("product") == p.meta.product:
        st.dataframe(pd.DataFrame(res["reading"])[["kind", "title", "year", "note", "url"]], hide_index=True,
                     use_container_width=True, column_config={"url": st.column_config.LinkColumn("link", display_text="open")})
        st.caption(f"Retrieved {res.get('retrieved', '')}.")
    if res.get("sources"):
        st.markdown("**Pages Claude's web search returned and used in the draft**")
        for s in res["sources"]:
            st.markdown(f"- [{s['title'].replace('[', '(').replace(']', ')')}]({s['url']})")
    for x in res.get("not_found", []):
        st.markdown(f"- Not found: {x}")
next_steps([("pages/2_Project_Inputs.py", "Enter a quotation", "✏️"),
            ("pages/3_Results_Dashboard.py", "Back to results", "📊")])
