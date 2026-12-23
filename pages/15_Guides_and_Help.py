"""Guides & help: user guide, worked example (Case D), electricity tariffs 2026 and equipment costing."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.costing import cepci
from ofa.costing.correlations import CORRELATIONS
from ofa.data import electricity as elec
from ofa.knowledge import equipment as eq
from ofa.storage import projects as store
from ofa.ui.state import page, set_project

page("Guides & help", "How to use the tool, a worked example, and the methods behind electricity and equipment costs.",
     "📖")

SECTIONS = {"guide": "User guide", "example": "Worked example (Case D)", "electricity": "Electricity tariffs 2026",
            "equipment": "Equipment costing & 3D"}
default = st.session_state.pop("guide_section", "guide")
sec = st.segmented_control("Section", list(SECTIONS), format_func=SECTIONS.get,
                           default=default if default in SECTIONS else "guide", label_visibility="collapsed") or "guide"

if sec == "guide":
    st.markdown("""
**1 · Define the project.** *New assessment (quick start)* asks five questions (fuel, industry, product, capacity,
location). The assistant drafts every other input from the process knowledge base, each row labelled with its basis
(stoichiometric, draft, placeholder or sourced Oman data); you approve the table. The *Detailed setup wizard*
asks the questions one by one instead and can also start from the library. *Upload template or PDF* reads an Excel template or quotation PDFs
(with OCR and page numbers) for you to approve.

**2 · Check the inputs.** *Review and edit inputs* shows every value with a badge for where it came from
(official, secondary, dated, user, default, cost correlation, from document). The *Location data* tab shows the
2026 electricity tariff for your plant and asks for the values Oman sources do not publish.

**3 · Cost the main equipment.** *Equipment costs & 3D plant* recognises the process, lists its main equipment,
costs each item with its formula, numbers and source shown (a published equation where one exists, otherwise a
labelled screening estimate) and draws the plant in 3D with every machine at its size. Press *Use these costs in the assessment* when the
list is right.

**4 · Read the results.** The *Results dashboard* gives TCI, OPEX, revenue, profit, unit cost, minimum selling
price, NPV, IRR, ROI, payback, break-even, the end-of-year cash-flow diagram and table, and the process sketch.

**5 · Test the decision.** Scenarios, sensitivity (tornado and spider), location comparison, the feasibility gap
(what must change to break even) and make-vs-trade. The AI assistant explains results and works offline; with an
Anthropic API key Claude adds free-form answers, but every number still comes from the engine.

**6 · Report.** *Download report* gives the PDF report and the Excel workbook with all inputs, sources and cash flows.
""")

elif sec == "example":
    from samples.wizard_answers import CASE_D_ANSWERS as A, POST_WIZARD_EDITS as E
    st.markdown(f"**{A['name']}.** {A['description']}")
    rows = [("Industry", A["industry"]), ("Product", A["product"]), ("Capacity", f"{A['capacity']:g} {A['cap_unit']}"),
            ("Location", A["location"]), ("Compare with", ", ".join(A["compare"])),
            ("Operating schedule", f"{A['hours']:g} h/day, {A['days']:g} days/yr"),
            ("Utilization / ramp-up", f"{A['util']:.0%}, {A['ramp']}"),
            ("Lifetime / construction", f"{A['life']} years / {A['construction']} year"),
            ("Technology", A["technology"]),
            ("Equipment (delivered, USD)", "; ".join(f"{e['name']} {e['cost']:,.0f}" for e in A["equipment"])),
            ("Raw materials", "; ".join(f"{m['name']}: {m['consumption']:g} {m['unit']}/t at {m['price']:g} OMR"
                                         for m in A["materials"])),
            ("Utilities per t", f"electricity {A['elec']:g} kWh, water {A['water']:g} m³"),
            ("Staff", "; ".join(f"{s['role']} × {s['headcount']}" for s in A["staff"])),
            ("Selling price", f"{A['price']:g} OMR/t, saleable yield {A['saleable']:.0%}"),
            ("Financing", f"discount {A['disc']:.0%}, debt {A['debt']:.0%} at {A['rate']:.1%} for {A['tenor']} years"),
            ("Edits after the wizard", "; ".join(f"{k} = {v:g}" for k, v in E.items()))]
    st.table(pd.DataFrame(rows, columns=["Wizard question", "Answer"]))
    st.caption("Costs, prices, consumptions and staffing are illustrative assumptions for demonstrating the tool; "
               "the quicklime use per tonne is stoichiometric (56.08/74.09 ÷ 0.92).")
    sample = next((s for s in store.list_samples() if s["path"].name.startswith("case_d")), None)
    if sample and st.button("Open Case D and show the results", type="primary"):
        set_project(store.load(sample["path"]), reapply_location=True)
        st.switch_page("pages/3_Results_Dashboard.py")

elif sec == "electricity":
    st.markdown(f"""
**What Oman publishes.** Nama Power & Water Procurement (OPWP) publishes the **Bulk Supply Tariff (BST) 2026**,
valid 1 January to 31 December 2026, in RO/MWh by month and time band, for the
[Main Interconnected System]({elec.MIS_URL}) and the [Dhofar Power System]({elec.DPS_URL}) (retrieved
{elec.RETRIEVED}). Since 1 January 2025 (APSR Decision 44/2024) non-residential accounts above 100 MWh/yr pay the
**Cost Reflective Tariff (CRT)** = bulk supply cost + transmission + distribution + supply costs
([Oman Observer, 29 Dec 2024]({elec.CRT_EQUATION_URL})), as a variable, fixed seasonal or fixed non-seasonal tariff.

**What is not available.** The 2026 CRT statement of charges from Nama could not be retrieved, so the network and
supply part is unknown. The tool never uses the BST alone as your electricity price. You can enter your CRT
directly, or enter a network and supply charge and let the tool add the BST weighted over your operating hours
(labelled *Estimate*).
""")
    sysid = st.radio("System", ["MIS", "DPS"], horizontal=True,
                     format_func=lambda s: f"{s}: {elec.SYSTEMS[s]['name']}")
    T = elec.SYSTEMS[sysid]["table"]
    st.dataframe(pd.DataFrame([dict(Month=m, **T[i]) for i, m in enumerate(elec.MONTHS)]), hide_index=True,
                 use_container_width=True)
    st.caption("RO/MWh. MIS bands: off = 03:00-12:59 and 16:00-21:59; night = 22:00-02:59; day = 13:00-15:59 "
               "(wd = Sunday-Thursday, we = Friday-Saturday). DPS bands: night 00:00-02:59 and 20:00-23:59, "
               "off_am 03:00-09:59, day 10:00-15:59, off_pm 16:00-19:59.")
    fig = go.Figure()
    for pat, (label, _) in elec.PATTERNS.items():
        pr = elec.profile(sysid, pat)
        fig.add_trace(go.Scatter(x=elec.MONTHS, y=[r["rate"] for r in pr.monthly], mode="lines+markers",
                                 name=f"{label}: year {pr.annual_ro_mwh:.2f}"))
    fig.update_layout(height=340, yaxis_title="Load-weighted BST, RO/MWh", margin=dict(l=10, r=10, t=30, b=10),
                      legend=dict(orientation="h", y=-0.2), paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Each operating hour of the year is priced at its band (flat load during operating hours, weekdays "
               "5/7 and weekends 2/7 of days). Locations: Sohar, Rusayl and Duqm are on the MIS; Salalah, Raysut and "
               "Mazunah are in Dhofar (DPS).")

else:
    from ofa.knowledge import catalog
    by = {b: sum(c.basis == b for c in CORRELATIONS.values()) for b in ("published", "screening")}
    st.markdown(f"""
**Process library.** {len(catalog.processes())} industrial processes in {len(catalog.by_industry())} industries. Each one has its own raw
materials, energy and water use, chemistry or yield, trade code and price, and is made in one of {len(eq.FAMILIES)} plant types with their
real machines. Consumptions are engineering estimates written for this tool from stoichiometry, usual yields and published ranges; they are
not measured plant data. Product prices are checked against UN Comtrade import values.

**Recognition.** The product, industry, technology and description are matched against the library by name and by shared words, so it works
offline; the page shows how the match was made and lets you change the plant type. With an API key, Claude can also propose an equipment
list; its answer is checked against the database and costed here, never by the model.

**Sizes.** Each machine is sized from the duties of your plant (product, raw materials, heat, power, water, days of storage) with the rule
written next to it, labelled *{eq.SIZE_DRAFT}*. If a duty is larger than the largest machine of its kind, it is split over parallel units;
if it is smaller than the smallest standard machine, that one is taken.

**Costs.** {by['published']} types of equipment have a published purchase-cost equation (Seider et al. 2017, chapter 16, as coded in BioSTEAM
2.56.1, and Turton, Towler, Perry, Ulrich and others as collected in OpenPyTEA 3.2.3). {by['screening']} special machines without an open
equation have a **screening reference cost**, an engineering estimate marked as such: ask a vendor for the large ones. All costs are moved to
CEPCI {cepci.DEFAULT_TARGET:g} ({cepci.LATEST_YEAR} annual average) and get 10 % delivery. Accuracy is ±25-40 % for the equations and about
±50 % for the screening costs, US Gulf Coast basis, no Oman location factor (none published was found).

**3D plant.** Every machine has its own drawing at the size in the list. The process area shows the machines in process order, light ones in
a hall and tall or hot ones outdoors; the whole site adds stores, utilities, road and office. Sand-coloured machines still need a quotation.
""")
