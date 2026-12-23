"""Main equipment: process recognition, costs with their source for every machine, 3D plant view."""
import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.costing import cepci
from ofa.costing.correlations import CORRELATIONS, DELIVERY_FACTOR, catalogue
from ofa.costing.equipment_list import STATUS_FACTOR, STATUS_MISSING, apply_to_project, cepci_label, cost_items, totals
from ofa.knowledge import equipment as eq
from ofa.ui import plant3d
from ofa.ui.state import get_project, next_steps, omr, page, set_project

page("Equipment & 3D plant",
     "Recognise the process, list its main machines, cost each one with its source shown, and see the plant in 3D "
     "with every machine at its own size.", "🏗️")

QUOTE, ALLOWANCE = "(quotation)", "Allowance, % of the list"
LABEL = {cid: f"{c.name} [{c.params[0][2]}]" for cid, c in CORRELATIONS.items()}
if len(set(LABEL.values())) < len(LABEL):                      # two types with one name: add the id
    names = list(LABEL.values())
    LABEL = {cid: n if names.count(n) == 1 else f"{n} {cid}" for cid, n in LABEL.items()}
ID_OF = {n: cid for cid, n in LABEL.items()}
MORE = [("head", "Head m"), ("power", "Power kW"), ("height", "Height m"), ("length", "Length m"), ("pressure", "Pressure barg"),
        ("trays", "Trays"), ("agitator_kw", "Agitator kW")]    # second inputs of some published equations


def items_to_df(items):
    rows = []
    for it in items:
        cid, params = it.get("correlation"), it.get("params") or {}
        c = CORRELATIONS.get(cid)
        r = {"Use": it.get("include", True), "Equipment": it["name"],
             "Machine type [size unit]": ALLOWANCE if it.get("allowance") else LABEL.get(cid, QUOTE),
             "Size": 100 * it["allowance"] if it.get("allowance") else float(params[c.params[0][0]]) if c and c.params[0][0] in params else None,
             "Qty": int(it.get("quantity", 1)), "Step": int(it.get("step", 0)) + 1, "Quote USD/unit": it.get("quote_usd")}
        second = [k for k, *_ in c.params[1:]] if c else []
        for k, col in MORE:
            r[col] = float(params[k]) if k in second and k in params else None
        r["3D shape"] = it.get("kind", "other")
        rows.append(r)
    df = pd.DataFrame(rows)
    return df.drop(columns=[col for _, col in MORE if df[col].isna().all()])


def _num(v):
    return None if v is None or pd.isna(v) else float(v)


def df_to_items(df, old):
    old_by_name = {o["name"]: o for o in old}
    items = []
    for _, r in df.iterrows():
        name = str(r.get("Equipment") or "").strip()
        if not name or name == "nan":
            continue
        label, size, o = r.get("Machine type [size unit]"), _num(r.get("Size")), old_by_name.get(name, {})
        share = (size or 0) / 100 if label == ALLOWANCE else None
        cid = ID_OF.get(label) if isinstance(label, str) else None
        params = {}
        if cid:
            c = CORRELATIONS[cid]
            params = {c.params[0][0]: c.params[0][3] if size is None else size}
            for k, _, _, default in c.params[1:]:
                v = _num(r.get(dict(MORE).get(k)))
                params[k] = default if v is None else v
        changed = (o.get("params") or {}) != params or o.get("correlation") != cid or abs((o.get("allowance") or 0) - (share or 0)) > 1e-9
        kind = r.get("3D shape")
        if cid and (o.get("correlation") != cid or kind not in eq.SHAPES):
            kind = CORRELATIONS[cid].kind                      # a new machine type brings its own shape
        item = dict(name=name, kind=kind if kind in eq.SHAPES else "other", correlation=cid, params=params,
                    quantity=max(int(_num(r.get("Qty")) or 1), 1), step=max(min(int(_num(r.get("Step")) if _num(r.get("Step")) is not None else 1), 12), 0) - 1,
                    include=bool(r.get("Use", True)), size_basis="User-entered size" if changed or not o else o.get("size_basis", ""),
                    size_rule=("edited by the user" if changed else o.get("size_rule", "")) if o else "added by the user",
                    note=o.get("note", ""), quote_usd=_num(r.get("Quote USD/unit")))
        if share:
            item["allowance"] = share
        if o.get("complete"):
            item["complete"] = True
        items.append(item)
    return items


p = get_project()
tab_list, tab_3d, tab_db = st.tabs(["Main equipment and costs", "3D plant", "Cost database"])

# ------------------------------------------------------------------------------------- cost database
with tab_db:
    count = {b: sum(c.basis == b for c in CORRELATIONS.values()) for b in ("published", "screening", "factor")}
    st.markdown(f"**{len(CORRELATIONS)} types of equipment, in three groups that the tool never mixes:**\n\n"
                f"- **{count['published']} with a published cost equation.** Sources: Seider, Lewin, Seader, Widagdo, Gani & Ng (2017), "
                "*Product and Process Design Principles*, 4th ed., Wiley, chapter 16, as coded in BioSTEAM 2.56.1 (Illinois/NCSA open source licence, "
                "[github.com/BioSTEAMDevelopmentGroup/biosteam](https://github.com/BioSTEAMDevelopmentGroup/biosteam)), and the equations "
                "collected in OpenPyTEA (MIT licence, [github.com/pbtamarona/OpenPyTEA](https://github.com/pbtamarona/OpenPyTEA)). "
                "The 'Check in' column names the file, so every number can be traced.\n"
                f"- **{count['screening']} with a screening reference cost.** These are special machines (bead mills, tablet presses, filling "
                "lines, kilns, looms...) for which no open equation was found. The figure is an engineering estimate written for this tool "
                "and marked as such: replace it with a vendor price.\n"
                f"- **{count['factor']} utility and building items** that are drawn and sized but carry no cost of their own, because the plant "
                "cost factors already hold them.\n\n"
                "Each equation keeps its own cost year (CEPCI) and is moved to the target year with the index ratio; "
                f"{(DELIVERY_FACTOR - 1) * 100:.0f} % delivery is added (Peters, Timmerhaus & West 2003).")
    group = st.radio("Show", ["Published equations", "Screening reference costs", "Inside the plant factors"], horizontal=True)
    basis = {"P": "published", "S": "screening", "I": "factor"}[group[0]]
    st.dataframe(pd.DataFrame([q for q in catalogue() if CORRELATIONS[q["id"]].basis == basis]).drop(columns=["id"]),
                 use_container_width=True, hide_index=True)
    c1, c2 = st.columns([1, 1.4])
    with c1:
        st.markdown("**Chemical Engineering Plant Cost Index (CEPCI), annual averages**")
        st.dataframe(pd.DataFrame({"Year": list(cepci.CEPCI), "CEPCI": list(cepci.CEPCI.values())}),
                     hide_index=True, use_container_width=True)
        st.caption(cepci.SOURCE)
    with c2:
        st.markdown("**A machine that is not in the list**")
        st.markdown("Add a row in the equipment table, choose `(quotation)` as machine type and type the vendor's delivered price. "
                    "Until then the tool shows no cost for it and does not guess one.")
        st.warning("Limits: published equations are US Gulf Coast, carbon steel (unless stated), ±25-40 %; screening "
                   "reference costs are wider, about ±50 %. No Oman location factor is applied because no published one was found; freight, "
                   "duty and local installation are covered by the Peters factors and customs settings.")

if p is None:
    with tab_list:
        st.info("Open or create an assessment first (New assessment or Saved projects). The cost database "
                "tab works without one.")
    st.stop()

# ------------------------------------------------------------------------------------- list
if not (p.equipment_design or {}).get("items"):
    p.equipment_design = eq.new_design(p)
design = p.equipment_design
rec = design.get("recognition") or {}
if rec.get("family") not in eq.FAMILIES:
    rec = eq.recognize(p.meta.product, p.meta.industry, p.meta.technology, p.meta.description)
ver = st.session_state.get("eq_ver", 0)

with tab_list:
    fams = sorted(eq.FAMILIES, key=lambda f: eq.FAMILIES[f]["name"])
    c1, c2, c3 = st.columns([2.2, 1, 1])
    with c1:
        st.markdown(f"**Recognised plant:** {eq.FAMILIES[rec['family']]['name']}  \n"
                    f"<small>How: {rec['how']}"
                    + (f" · matched: {', '.join(rec['matched'])}" if rec.get("matched") else "")
                    + (f" · other candidates: {', '.join(eq.FAMILIES[a]['name'] for a in rec['alternatives'] if a in eq.FAMILIES)}"
                       if rec.get("alternatives") else "") + "</small>", unsafe_allow_html=True)
        fam = st.selectbox(f"Plant type ({len(fams)} to choose from; change it if the recognition is wrong)", fams,
                           index=fams.index(eq.route_of(design.get("family") or rec["family"])),
                           format_func=lambda f: eq.FAMILIES[f]["name"])
    tph = eq.product_rate_tph(eq.annual_tonnes(p), p.spec.hours_per_day, p.spec.days_per_year)
    c2.metric("Product rate used for sizing", f"{tph:,.2f} t/h", help="Nameplate capacity ÷ operating hours. "
              "Count units (bottles, pieces) are converted at 0.5 kg per unit for sizing only.")
    target = c3.number_input("Target CEPCI", 100.0, 2000.0, float(design.get("target_ce", cepci.DEFAULT_TARGET)),
                             step=1.0, help=cepci_label(cepci.DEFAULT_TARGET) + ". Enter a newer index if you "
                             "have one (Chemical Engineering magazine).")
    design["target_ce"] = target
    b1, b2, _ = st.columns([1.2, 1.4, 2])
    if b1.button("Draft the equipment list again", help="Replaces the list below with a fresh draft for the "
                 "selected plant type"):
        p.equipment_design = dict(eq.new_design(p, fam), target_ce=target)
        st.session_state["eq_ver"] = ver + 1
        st.rerun()
    from ofa.ai.assistant import configured_key
    if configured_key():
        if b2.button("✨ Ask Claude for an equipment list", help="Sends only the product, technology and "
                     "description text and the rate. Claude proposes items and sizes; costs are still computed "
                     "here from the cost database."):
            try:
                with st.spinner("Asking Claude..."):
                    items = eq.claude_equipment(f"{p.meta.product}; {p.meta.technology}; {p.meta.description}", tph)
                p.equipment_design = dict(family=fam, recognition=rec, tph=tph, target_ce=target, items=items,
                                          source="Claude")
                st.session_state["eq_ver"] = ver + 1
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.warning(f"Claude could not draft a list ({exc}); the offline draft is kept.")
    else:
        b2.caption("Offline drafting (rule based). Add an Anthropic API key to also ask Claude.")

    st.markdown("**Edit the list.** Sizes are drafts worked out from the product rate, raw materials, heat and power of this plant, "
                "with the rule shown in the trace below: confirm them with your process design or a vendor. The unit of *Size* stands "
                f"behind the machine type. Choose `{QUOTE}` and type a vendor price for a machine the database does not hold. Untick "
                "*Use* to leave an item out. Step 0 is for utilities.")
    ed_key = f"eq_ed_{st.session_state.get('eq_ver', 0)}_{abs(hash((p.meta.name, p.meta.created))) % 10**8}"
    if ed_key not in st.session_state or "eq_base" not in st.session_state:
        st.session_state["eq_base"] = items_to_df(design["items"])
    cfg = {"Use": st.column_config.CheckboxColumn(width="small"),
           "Machine type [size unit]": st.column_config.SelectboxColumn(options=[QUOTE, ALLOWANCE] + sorted(ID_OF), width="large"),
           "Size": st.column_config.NumberColumn(min_value=0.0, format="%.4g", help="Size of one unit, in the unit behind the machine type"),
           "3D shape": st.column_config.SelectboxColumn(options=eq.SHAPES, help="Shape drawn in the 3D plant"),
           "Qty": st.column_config.NumberColumn(min_value=1, step=1, width="small"),
           "Step": st.column_config.NumberColumn(min_value=0, max_value=12, step=1, width="small",
                                                 help="Process step (block flow order); 0 = utilities"),
           "Quote USD/unit": st.column_config.NumberColumn(min_value=0.0, format="%.0f",
                                                           help="Delivered vendor price per unit, USD")}
    edited = st.data_editor(st.session_state["eq_base"], key=ed_key, num_rows="dynamic", hide_index=True,
                            use_container_width=True, column_config=cfg)
    design["items"] = df_to_items(edited, design["items"])
    rows = cost_items(design["items"], target)
    t = totals(rows)
    fx = p.fx_rates.get("USD")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("From published equations", f"{t['correlation_usd'] / 1e6:,.2f} M USD")
    k2.metric("Screening estimates", f"{t['screening_usd'] / 1e6:,.2f} M USD", help="Special machines without an open cost equation, and the "
              "allowance for small items. Engineering estimates: replace the large ones with vendor prices.")
    k3.metric("Your quotations", f"{t['quote_usd'] / 1e6:,.2f} M USD")
    k4.metric("Items still needing a quotation", len(t["missing"]))
    if fx:
        st.caption(f"Delivered cost ≈ {omr(t['correlation_usd'] * fx)} from published equations, {omr(t['screening_usd'] * fx)} from "
                   f"screening estimates and {omr(t['quote_usd'] * fx)} from quotations at {fx:g} OMR per USD."
                   + (f" {len(t['out_of_range'])} size(s) are outside the range of their equation (see the warnings)." if t["out_of_range"] else ""))

    used = [r for r in rows if r["include"]]
    show = pd.DataFrame([{"No.": i + 1, "Equipment": r["name"], "Qty": r["quantity"], "Cost from": r["status"],
                          "Purchase USD/unit": None if r["usd_each"] is None else round(r["usd_each"]),
                          "Delivered USD (all units)": None if r["delivered_usd"] is None else round(r["delivered_usd"]),
                          "Size basis": r["size_basis"], "Warning": "; ".join(r["warnings"])} for i, r in enumerate(used)])
    st.dataframe(show, use_container_width=True, hide_index=True)
    with st.expander("🔎 Cost trace for every item (formula, numbers, source, where to check, sizing rule)"):
        for r in rows:
            if not r["include"]:
                continue
            st.markdown(f"**{r['name']}** × {r['quantity']} · *{r['status']}*")
            if r["status"] == STATUS_FACTOR:
                st.markdown(f"- No cost of its own: it is inside the plant cost factors\n- Size: {r['size_basis']}, {r['size_rule']}")
            elif r["status"] != STATUS_MISSING and r["formula"]:
                st.markdown(f"- Formula: `{r['formula']}`\n- Source: {r['source']}\n"
                            + (f"- Check in: `{r['where']}`\n" if r["where"] else "") + f"- Size: {r['size_basis']}, {r['size_rule']}")
            else:
                st.markdown(f"- {r['source']}")
            if r["note"]:
                st.markdown(f"- Note: {r['note']}")
            for w in r["warnings"]:
                st.markdown(f"- ⚠️ {w}")

    st.markdown("**Use these costs in the assessment.** This replaces the project's equipment lines with the "
                "items above (delivered cost in USD, converted at the project exchange rate). The Peters factors "
                "then add installation, piping, buildings, engineering and contingency as before.")
    if t["missing"]:
        st.info("Before applying, enter a quotation or untick: " + ", ".join(t["missing"]))
    if st.button("Use these costs in the assessment", type="primary", disabled=bool(t["missing"])):
        try:
            q = p.copy()
            names = apply_to_project(q, rows, target)
            set_project(q)
            st.success(f"{len(names)} equipment lines written to the assessment. Open the results dashboard to "
                       "see the effect.")
        except ValueError as exc:
            st.error(str(exc))
    if p.capex.equipment:
        st.caption("Current equipment lines in the assessment: "
                   + "; ".join(f"{e.name} ({e.cost:,.0f} {e.currency} × {e.quantity})" for e in p.capex.equipment[:8])
                   + (" …" if len(p.capex.equipment) > 8 else ""))

# ------------------------------------------------------------------------------------- 3D
with tab_3d:
    steps = eq.FAMILIES[eq.route_of(design.get("family") or rec["family"])]["steps"]
    c1, c2 = st.columns([2, 1])
    view = c1.radio("View", ["Process area", "Whole site"], horizontal=True, key="eq_view",
                    help="The process area shows the machines close up. The whole site adds stores, utilities, road and office.")
    names = c2.toggle("Show names", value=True, key="eq_names", help="Off: only the numbers of the equipment table")
    st.plotly_chart(plant3d.figure(rows, steps, p.meta.product or "Plant", height=680, names=names,
                                   view="process" if view == "Process area" else "site"),
                    use_container_width=True, config={"displaylogo": False}, key="eq_plot")
    st.caption("Drag to turn, scroll to zoom, hover a machine for its step, size, cost and source. The numbers are those of the equipment "
               "table. Machines are drawn at the size in the list, in process order; a person is 1.75 m tall for scale. Up to 8 "
               "identical units are drawn, the label gives the real number. Sand-coloured machines have no cost yet. It is a screening "
               "layout: distances, pipes and buildings are schematic, not a plot plan.")

next_steps([("pages/3_Results_Dashboard.py", "Results dashboard", "📊"),
            ("pages/2_Project_Inputs.py", "Review and edit inputs", "✏️")])
