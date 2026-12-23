"""Quick start: five questions, then the AI drafts the full set of inputs for one-step approval."""
import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.ai.assistant import configured_key
from ofa.ai.drafter import CLAUDE_DRAFT, WEB_DRAFT, apply_review, draft_project
from ofa.data import lpg
from ofa.data.apply import apply_location
from ofa.data.guidance import how_to_obtain
from ofa.defaults import INDUSTRIES
from ofa.knowledge.processes import PLACEHOLDER, find_template
from ofa.reporting import bfd
from ofa.research import lookup
from ofa.research.claude_research import research_template
from ofa.units import CAPACITY_UNITS
from ofa.ui.fuel import price_field
from ofa.ui.state import go, page, registry, set_project

page("Quick start with AI", "Answer five questions. The AI assistant drafts everything else (process steps, raw "
     "materials, utilities, equipment, staffing, site) from its process knowledge base and the Oman database. "
     "You review the draft once, edit anything, and approve it.", "🚀")
reg = registry()
key = configured_key() or st.session_state.get("user_api_key")

c1, c2 = st.columns(2)
other = "Other (type it)"
industry = c1.selectbox("1 ● Industry", list(INDUSTRIES) + [other], key="qs_ind")
if industry == other:
    # an industry name is optional: the product name drives the draft
    industry = c1.text_input("Industry name (optional)", key="qs_ind_txt") or "Other"
prods = INDUSTRIES.get(industry, [])
product = c2.selectbox("2 ● Product", prods + [other], key="qs_prod") if prods else other
if product == other:
    product = c2.text_input("Product name", key="qs_prod_txt")
tid, _ = find_template(product or "", industry or "")
if product:
    if tid == "generic":
        c2.caption("No built-in process template for this product: the draft will use a generic process"
                   + (" unless you ask Claude below." if key else ". Add an API key on the AI page to let Claude "
                      "draft a product-specific process."))
    else:
        c2.caption("✅ Built-in process template available for this product.")
c3, c4, c5 = st.columns([1, 1, 2])
cap = c3.number_input("3 ● Production capacity", min_value=0.0, value=600.0, step=10.0, key="qs_cap")
unit = c4.selectbox("Unit", CAPACITY_UNITS, index=CAPACITY_UNITS.index("t/day"), key="qs_unit")
locs = {l["id"]: l["name"] for l in reg.locations()}
loc = c5.selectbox("4 ● Location in Oman", list(locs), format_func=locs.get, key="qs_loc")
f1, f2 = st.columns([1, 1.4])
fuel = f1.radio("5 ● Fuel, if the process needs any", ["Natural gas", "LPG"], horizontal=True, key="qs_fuel",
                help="LPG supplies the same energy as natural gas. Its storage tanks are added to the equipment.")
fuel_pid, fuel_price = price_field(f2, fuel, reg, key="qs_uv_" + ("lpg_industrial" if fuel == "LPG" else "natural_gas_industrial"))
fam_choice = None
if product and tid == "generic":
    from ofa.knowledge import equipment as eq
    rec = eq.recognize(product, industry or "")
    fams = [f for f in eq.FAMILIES]
    with st.container(border=True):
        weak = "weak" in rec["how"] or rec["family"].startswith("generic")
        st.markdown(f"**Recognised as:** {rec['name']}  \n<small>How: {rec['how']}</small>", unsafe_allow_html=True)
        if weak:
            st.warning("The recognition is weak for this product: check the process family below.")
        fam_choice = st.selectbox("Process family (change it if the recognition is wrong)", fams,
                                  index=fams.index(rec["family"]), format_func=lambda f: eq.FAMILIES[f]["name"],
                                  key="qs_family")
recipe = st.text_area(
    "Recipe or main raw materials per tonne of product (optional)", key="qs_recipe", height=80,
    placeholder="e.g. sulfur 80 %, sodium lignosulfonate 7 % @ 300, kaolin 13 % @ 40   or   limestone 1.8 t; coal 120 kg",
    help="One ingredient per comma or line: name, amount and unit (% of product, kg or t per t of product). "
         "Add '@ price' for a delivered price in OMR/t; prices left out stay labelled placeholders.")
use_claude = bool(key) and tid == "generic" and st.checkbox(
    "Let Claude search the web and draft a process for this product (uses your API key, takes one to three minutes)",
    help="Every figure keeps its link only if the search really returned that page. Figures without a page stay labelled as "
         "unverified AI drafts, prices without a page as placeholders.")
if product and tid == "generic":
    with st.expander("🔎 Look this product up before drafting (no key needed)"):
        st.caption("Searches Wikipedia and OpenAlex for the product name only. Use what you find to fill in the recipe above. "
                   "No numbers are taken automatically.")
        if st.button("Search", key="qs_lookup"):
            with st.spinner("Searching..."):
                st.session_state["qs_found"] = (product, *lookup.reading(product))
        hit = st.session_state.get("qs_found")
        if hit and hit[0] == product:
            for m in hit[2]:
                st.warning(m)
            for x in hit[1]:
                title = x["title"].replace("[", "(").replace("]", ")")
                st.markdown(f"- [{title}]({x['url']}) · {x['kind']}{', ' + str(x['year']) if x['year'] else ''}")
            if not hit[1]:
                st.info("Nothing found that names this product. Check the spelling or use its chemical name.")

if st.button("Draft my assessment", type="primary", disabled=not (industry and product and cap > 0)):
    template = None
    if use_claude:
        with st.spinner("Claude is searching and drafting. This can take a few minutes..."):
            try:
                template = research_template(industry, product, api_key=key)
            except Exception as e:  # noqa: BLE001 - fall back to the offline draft
                st.warning(f"Claude's draft could not be used ({e}); using the offline generic template.")
    try:
        args = dict(industry=industry, product=product, capacity_value=cap, capacity_unit=unit, location_id=loc,
                    template=template, family=fam_choice, recipe=recipe or "")
        st.session_state["qs_draft"] = draft_project(**args, reg=reg, fuel=fuel)
        st.session_state["qs_draft_args"], st.session_state["qs_draft_fuel"] = args, fuel
    except Exception as e:  # noqa: BLE001
        st.error(f"Could not draft this project: {e}")
try:
    st.page_link("pages/1_Setup_Wizard.py", label="Prefer to enter everything yourself? Use the detailed 17-step setup",
                 icon="🧭")
except Exception:  # noqa: BLE001 - page registry unavailable when this page runs on its own (tests)
    st.caption("Prefer to enter everything yourself? Use the detailed setup page.")

d = st.session_state.get("qs_draft")
if d is None:
    st.stop()
if st.session_state.get("qs_draft_fuel", fuel) != fuel:      # the fuel was changed after drafting
    d = st.session_state["qs_draft"] = draft_project(**st.session_state["qs_draft_args"], reg=reg, fuel=fuel)
    st.session_state["qs_draft_fuel"] = fuel
    st.session_state.pop("qs_editor", None)
    st.toast(f"Draft updated for {fuel}")

st.divider()
st.subheader(f"Draft for: {d.project.meta.product} · {d.project.spec.capacity_value:,.0f} {d.project.spec.capacity_unit}")
st.caption(f"Source: {d.template_label}. Technology: {d.project.meta.technology}.")
refs = [w.split(": ", 1)[1] for w in d.warnings if w.startswith("Reference data for this process: ")]
for w in d.warnings:
    if not w.startswith("Reference data for this process: "):
        st.warning(w)
if refs:
    with st.expander("📚 Reference data for this process (sources)", expanded=True):
        for x in refs:
            st.markdown(f"- {x}")
left, right = st.columns([1, 1.25], gap="large")
with left:
    st.markdown("**Block flow diagram (draft)**")
    st.image(bfd.png(d.project.process), use_container_width=True)
with right:
    rows = pd.DataFrame(d.proposals)
    n_ph = int((rows.status == PLACEHOLDER).sum())
    st.markdown("**How to read the status column**")
    st.markdown(
        "- *Stoichiometric*: from the reaction equation, traceable.\n"
        "- *Oman database (sourced)*: tariff with source and date for your location.\n"
        "- *AI draft – unverified* / *" + CLAUDE_DRAFT + "*: engineering estimate to confirm.\n"
        f"- *{WEB_DRAFT}*: Claude took it from a page it found; open the link and check it.\n"
        f"- *Placeholder – replace with a quote*: market prices ({n_ph} in this draft); they only let the model run.")
    st.info("The selling price is not drafted. Leave it empty and the tool calculates the minimum selling price "
            "(the price at which NPV = 0); enter your market price to get NPV and IRR.")
    price = st.number_input(f"Your expected selling price (OMR per {d.project.process.get('product', 'unit')} unit, optional)",
                            min_value=0.0, value=None, step=1.0, key="qs_price")

st.markdown("**Drafted inputs**: edit any value; untick an item to leave it out.")
view = rows.copy()
view.insert(0, "include", True)
edited = st.data_editor(view[["include", "group", "item", "value", "unit", "status", "basis"]],
                        hide_index=True, use_container_width=True, height=480, key="qs_editor",
                        disabled=["group", "item", "unit", "status", "basis"],
                        column_config={"include": st.column_config.CheckboxColumn("Use", width="small"),
                                       "value": st.column_config.NumberColumn("Value", format="%.6g")})

needed = {m["id"] for m in d.missing}
uv = {fuel_pid: fuel_price if fuel_price is not None else lpg.tariff(fuel, reg)["value"]} if fuel_pid in needed else {}
others = [m for m in d.missing if m["id"] != fuel_pid]        # the fuel price is already asked in question 5
if not any(m.category == fuel for m in d.project.opex.materials):
    st.info("The tool drafted no fuel for this process, so the price in question 5 is not used. If your plant has a boiler, "
            "dryer or furnace, approve the draft and add the fuel under *Review and edit inputs*, OPEX tab.")
if others:
    st.markdown("**Oman values not published as an official figure.** Where the tool can build an initial "
                "estimate from published figures it is filled in and labelled; change it to your own value "
                "whenever you have one.")
    cols = st.columns(len(others))
    for c, m in zip(cols, others):
        uv[m["id"]] = c.number_input(f"{m['name']} ({m['unit']})", min_value=0.0, value=m.get("estimate"),
                                     format="%.4f", key=f"qs_uv_{m['id']}", help=m["conditions"])
        if m.get("estimate") is not None:
            c.caption(m["estimate_basis"])
        prm = reg.get(m["id"])
        if prm:
            h = how_to_obtain(prm)
            c.caption(f"Ask: {h['who']}. {h['what']}")
        if m["url"]:
            c.caption(f"[Source to check]({m['url']}) · {m['org']}")



def reviewed():
    """The project with the table edits and Oman values as they stand now."""
    recs = [dict(r) for r in d.proposals]
    for r, (_, e) in zip(recs, edited.iterrows()):
        r["value"] = None if pd.isna(e["value"]) else float(e["value"]) if r["path"] else None
        r["include"] = bool(e["include"])
    # an untouched estimate stays tagged as an estimate (applied by the location step), not as the user's value
    q = apply_review(d, recs, {k: v for k, v in uv.items() if not any(
        m["id"] == k and m.get("estimate") is not None and v == m["estimate"] for m in d.missing)})
    if price:
        q.revenue.price = float(price)
        q.provenance["revenue.price"] = "user_supplied"
    return q


if fuel == "LPG":
    try:
        better = lpg.gas_check(apply_location(reviewed(), reg, loc)[0], reg)
    except ValueError:
        better = None                  # an emptied table cell: reported when the draft is approved
    if better:
        st.warning(better + " Approve the draft to go on with LPG, or change question 5.")

if st.button("Approve draft and calculate", type="primary"):
    gaps = [m["name"] for m in d.missing if uv.get(m["id"]) is None]
    if gaps:
        st.error("Enter these values first (or obtain a quote): " + "; ".join(gaps))
        st.stop()
    try:
        p = reviewed()
    except ValueError as e:
        st.error(str(e))
        st.stop()
    if (st.session_state.get("qs_found") or [None])[0] == p.meta.product and st.session_state["qs_found"][1]:
        p.research = dict(p.research or {}, product=p.meta.product, reading=st.session_state["qs_found"][1],
                          retrieved=pd.Timestamp.today().date().isoformat())
    set_project(p, reapply_location=True)
    st.session_state.pop("qs_draft", None)
    go("pages/3_Results_Dashboard.py")
