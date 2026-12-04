"""Guided project setup: one logical question at a time, with options, custom entry and skip."""
import pandas as pd
import streamlit as st

from ofa.defaults import GLOSSARY, INDUSTRIES, new_project
from ofa.models import (ByProduct, EquipmentItem, MaterialLine, StaffLine)
from ofa.ui.state import page, registry, set_project
from ofa.units import CAPACITY_UNITS

page("New assessment: guided setup", "Answer one question at a time. Required questions are "
     "marked ●, optional ones ○ and can be skipped.", "🧭")

W = st.session_state.setdefault("wiz", {})
STEPS = [
    ("Industry", True), ("Product", True), ("Production capacity", True), ("Location", True),
    ("Operating schedule", True), ("Capacity utilization", True), ("Project lifetime", True),
    ("Plant type and technology", True), ("Equipment cost", True), ("Raw materials", False),
    ("Utilities", False), ("Manpower", False), ("Site", False), ("Selling price", False),
    ("Financing", True), ("Incentives", False), ("Review", True),
]
step = st.session_state.setdefault("wiz_step", 0)
n = len(STEPS)

st.progress((step + 1) / n, text=f"Step {step + 1} of {n}: {STEPS[step][0]}")
with st.sidebar:
    st.markdown("**Setup progress**")
    for i, (name, req) in enumerate(STEPS):
        mark = "✅" if i < step else ("👉" if i == step else ("●" if req else "○"))
        st.caption(f"{mark} {name}")


def explain(term):
    st.caption(f"ℹ️ **{term.capitalize()}**: {GLOSSARY[term]}")


def options_custom(label, options, key, fmt=lambda x: str(x), custom_label="Custom",
                   number=True, min_value=0.0, step_=1.0, horizontal=True):
    opts = list(options) + [custom_label]
    cur = W.get(key)
    idx = opts.index(cur) if cur in options else (len(opts) - 1 if cur is not None else 0)
    sel = st.radio(label, opts, index=idx, format_func=lambda o: o if o == custom_label else fmt(o),
                   horizontal=horizontal, key=f"r_{key}")
    if sel == custom_label:
        if number:
            v = st.number_input(f"{label}: custom value", min_value=min_value,
                                value=float(cur) if isinstance(cur, (int, float)) else float(options[0]),
                                step=step_, key=f"c_{key}")
        else:
            v = st.text_input(f"{label}: custom value", value=cur if isinstance(cur, str) else "",
                              key=f"c_{key}")
        W[key] = v
    else:
        W[key] = sel
    return W[key]


base_unit = {"t": "t", "kg": "t", "m3": "m³", "units": "unit"}.get(
    W.get("cap_unit", "t/year").split("/")[0], "t")
missing = None

# ======================================================================== steps
s = STEPS[step][0]
if s == "Industry":
    st.subheader("● What manufacturing industry are you interested in?")
    options_custom("Industry", list(INDUSTRIES), "industry", number=False,
                   custom_label="Other (type it)", horizontal=False)
    if not W.get("industry"):
        missing = "Choose or type an industry"

elif s == "Product":
    st.subheader("● What product will the facility manufacture?")
    sugg = INDUSTRIES.get(W.get("industry"), [])
    if sugg:
        options_custom("Suggested products", sugg, "product", number=False,
                       custom_label="Other (type it)", horizontal=False)
    else:
        W["product"] = st.text_input("Product", W.get("product", ""))
    W["name"] = st.text_input("Project name", W.get("name") or
                              (f"{W.get('product')} plant" if W.get("product") else ""))
    W["description"] = st.text_area("Short description (optional)", W.get("description", ""))
    if not W.get("product"):
        missing = "Enter the product"

elif s == "Production capacity":
    st.subheader("● What is the desired production capacity?")
    explain("nameplate capacity")
    unit = st.selectbox("Capacity unit", CAPACITY_UNITS,
                        index=CAPACITY_UNITS.index(W.get("cap_unit", "t/year")))
    W["cap_unit"] = unit
    st.caption("The scale options below are generic orders of magnitude to help you start, **not "
               "industry benchmarks** (no verified product-specific capacity data is built in). "
               "Use your own figure if you have one.")
    scale = {"t/year": [1_000, 10_000, 100_000], "t/day": [10, 100, 1000],
             "kg/day": [500, 5_000, 50_000], "kg/h": [50, 500, 5_000], "t/h": [1, 10, 100],
             "m3/day": [100, 1_000, 10_000], "m3/year": [10_000, 100_000, 1_000_000],
             "units/year": [100_000, 1_000_000, 10_000_000], "units/day": [1_000, 10_000, 100_000]}[unit]
    labels = {scale[0]: "Small", scale[1]: "Medium", scale[2]: "Large"}
    options_custom("Scale", scale, "capacity", fmt=lambda v: f"{labels[v]}: {v:,.0f} {unit}",
                   step_=1.0)
    if unit.startswith("m3"):
        W["density"] = st.number_input("Product density (kg/m³), optional: only needed for "
                                       "mass ↔ volume conversion", 0.0, 30000.0,
                                       float(W.get("density") or 0.0))

elif s == "Location":
    st.subheader("● Where do you want to establish the facility?")
    locs = registry().locations()
    names = {l["id"]: f"{l['name']} · {l['governorate']}" for l in locs}
    ids = list(names)
    W["location"] = st.radio("Main location", ids, format_func=names.get,
                             index=ids.index(W["location"]) if W.get("location") in ids else 0)
    W["compare"] = st.multiselect("Also compare with (optional, for the location comparison)",
                                  [i for i in ids if i != W["location"]],
                                  default=[i for i in W.get("compare", []) if i != W["location"]],
                                  format_func=names.get)
    loc = registry().location(W["location"])
    st.info(f"**{loc['name']}** ({loc['kind']}, operator {loc['operator']}). Nearest port: "
            f"{loc['nearest_port']}. Tariffs, land rent and incentives are taken from the Oman "
            "database with their sources; missing values will be flagged for you to enter.")

elif s == "Operating schedule":
    st.subheader("● What are the planned operating hours?")
    options_custom("Hours per day", [8, 16, 24], "hours", fmt=lambda h: f"{h} h/day", step_=0.5)
    options_custom("Operating days per year", [250, 300, 330, 350], "days",
                   fmt=lambda d: f"{d} days/yr", step_=1.0)
    st.caption(f"Annual operating hours: **{W['hours'] * W['days']:,.0f} h/yr**. "
               "If capacity was given per day or per hour, annual output = rate × these days/hours.")
    if W["hours"] > 24 or W["days"] > 366 or W["hours"] <= 0 or W["days"] <= 0:
        missing = "Hours must be ≤ 24 and days ≤ 366"

elif s == "Capacity utilization":
    st.subheader("● What capacity utilization do you expect at steady state?")
    explain("capacity utilization")
    options_custom("Steady-state utilization", [0.6, 0.7, 0.8, 0.9], "util",
                   fmt=lambda u: f"{u:.0%}", step_=0.05)
    if W["util"] > 1:
        missing = "Utilization cannot exceed 100 % (enter a fraction, e.g. 0.85)"
    ramp = st.radio("Start-up ramp-up", ["None", "2 years (60 %, 80 %)", "3 years (50 %, 70 %, 85 %)"],
                    index=["None", "2 years (60 %, 80 %)", "3 years (50 %, 70 %, 85 %)"].index(
                        W.get("ramp", "None")), horizontal=True)
    W["ramp"] = ramp
    st.caption("A ramp-up reduces output in the first years while the plant is commissioned. "
               "These profiles are editable assumptions, not benchmarks.")

elif s == "Project lifetime":
    st.subheader("● What is the intended project lifetime?")
    options_custom("Operating lifetime", [10, 15, 20, 25, 30], "life", fmt=lambda y: f"{y} years")
    W["construction"] = st.radio("Construction period", [1, 2, 3],
                                 index=[1, 2, 3].index(W.get("construction", 1)),
                                 format_func=lambda y: f"{y} year{'s' if y > 1 else ''}",
                                 horizontal=True)
    if not 1 <= W["life"] <= 60:
        missing = "Lifetime must be 1–60 years"

elif s == "Plant type and technology":
    st.subheader("● What type of process is it?")
    st.caption("This selects the published capital-cost ratio factors (Peters et al. 2003, "
               "Table 6-9) used to estimate installation, piping, buildings, engineering, "
               "contingency and working capital from the equipment cost.")
    pt = {"solid": "Solids processing (e.g. cement, blocks, food solids)",
          "solid_fluid": "Solid–fluid processing (e.g. fertilizer granulation, crystallisation)",
          "fluid": "Fluid processing (e.g. petrochemicals, liquids, gases)"}
    W["plant_type"] = st.radio("Plant type", list(pt), format_func=pt.get,
                               index=list(pt).index(W.get("plant_type", "solid_fluid")))
    W["technology"] = st.text_input("○ Technology / manufacturing route (optional)",
                                    W.get("technology", ""))

elif s == "Equipment cost":
    st.subheader("● What is the purchased cost of the main process equipment?")
    st.caption("Delivered cost, excluding VAT (CIF value if imported). Use vendor quotes or a "
               "costing reference; every other CAPEX item is estimated from it and can be edited "
               "later. Imported items attract customs duty unless exempt.")
    df = pd.DataFrame(W.get("equipment") or [{"name": "Main process equipment", "cost": 0.0,
                                                "currency": "OMR", "quantity": 1, "imported": True}])
    df = st.data_editor(df, num_rows="dynamic", use_container_width=True, column_config={
        "name": "Item", "cost": st.column_config.NumberColumn("Unit cost", min_value=0, format="%.0f"),
        "currency": st.column_config.SelectboxColumn("Currency", options=["OMR", "USD"]),
        "quantity": st.column_config.NumberColumn("Qty", min_value=1, step=1),
        "imported": st.column_config.CheckboxColumn("Imported?")}, key="eq_editor")
    W["equipment"] = df.fillna({"cost": 0, "quantity": 1, "currency": "OMR",
                                "imported": True}).to_dict("records")
    if sum(float(r["cost"]) * float(r["quantity"]) for r in W["equipment"]) <= 0:
        missing = "Enter at least one equipment cost"

elif s == "Raw materials":
    st.subheader(f"○ Which raw materials are consumed, per {base_unit} of product?")
    st.caption("Enter consumption per unit of product and the delivered price (ex-VAT). "
               "Annual cost = consumption × annual production × price. Skipping leaves raw "
               "materials at zero cost, which overstates profit.")
    df = pd.DataFrame(W.get("materials") or [{"name": "", "consumption": 0.0, "unit": "t",
                                                "price": 0.0, "imported": False}])
    df = st.data_editor(df, num_rows="dynamic", use_container_width=True, column_config={
        "name": "Material", "consumption": st.column_config.NumberColumn(
            f"Consumption per {base_unit} product", min_value=0, format="%.4f"),
        "unit": "Unit", "price": st.column_config.NumberColumn("Price (OMR per unit)", min_value=0,
                                                              format="%.3f"),
        "imported": st.column_config.CheckboxColumn("Imported?")}, key="rm_editor")
    W["materials"] = [r for r in df.fillna({"consumption": 0, "price": 0, "imported": False,
                                            "unit": "t"}).to_dict("records") if r.get("name")]

elif s == "Utilities":
    st.subheader(f"○ Utility consumption per {base_unit} of product")
    st.caption("Tariffs come from the Oman database for your location (with sources). "
               "Leave 0 for utilities you do not use.")
    c1, c2, c3 = st.columns(3)
    W["elec"] = c1.number_input(f"Electricity (kWh/{base_unit})", 0.0, value=float(W.get("elec", 0.0)))
    W["water"] = c2.number_input(f"Water (m³/{base_unit})", 0.0, value=float(W.get("water", 0.0)))
    W["gas"] = c3.number_input(f"Natural gas (MMBtu/{base_unit})", 0.0, value=float(W.get("gas", 0.0)))
    if W["gas"] > 0:
        st.warning("No public industrial gas price was found for Oman: you will be asked to enter "
                   "the price from your gas-supply offer.")

elif s == "Manpower":
    st.subheader("○ How many people will the plant employ?")
    st.caption("Monthly gross salary per person (OMR). On-cost covers employer social insurance "
               "and allowances: for Omani private-sector staff the employer contribution is "
               "13.5 % + 1 % (Deloitte Oman Highlights 2026); for non-Omani staff it is lower.")
    df = pd.DataFrame(W.get("staff") or [
        {"role": "Plant manager / engineers", "headcount": 0, "salary": 0.0, "oncost": 0.0},
        {"role": "Operators and technicians", "headcount": 0, "salary": 0.0, "oncost": 0.0},
        {"role": "Administration and sales", "headcount": 0, "salary": 0.0, "oncost": 0.0}])
    df = st.data_editor(df, num_rows="dynamic", use_container_width=True, column_config={
        "role": "Role", "headcount": st.column_config.NumberColumn("Headcount", min_value=0, step=1),
        "salary": st.column_config.NumberColumn("Monthly salary (OMR)", min_value=0),
        "oncost": st.column_config.NumberColumn("On-cost (fraction, e.g. 0.145)", min_value=0,
                                                max_value=1, format="%.3f")}, key="staff_editor")
    W["staff"] = df.fillna(0).to_dict("records")

elif s == "Site":
    st.subheader("○ How much land does the plant need?")
    W["land_m2"] = st.number_input("Plot area (m²)", 0.0, value=float(W.get("land_m2", 0.0)),
                                   step=500.0)
    if W.get("location") == "sezad_duqm":
        W["land_class"] = st.radio("Land-use class (Duqm tariffs differ)", ["heavy", "medium", "light"],
                                   index=["heavy", "medium", "light"].index(W.get("land_class", "heavy")),
                                   horizontal=True)
    W["infra"] = st.number_input("○ Site-specific infrastructure / utility connection cost (OMR, "
                                 "one-off)", 0.0, value=float(W.get("infra", 0.0)), step=1000.0)

elif s == "Selling price":
    st.subheader(f"○ What price do you expect for the product (OMR/{base_unit}, ex-VAT)?")
    known = st.radio("Do you know the expected selling price?",
                     ["Yes, I'll enter it", "No: calculate the minimum selling price for me"],
                     index=0 if W.get("price") is not None else 1, horizontal=True)
    if known.startswith("Yes"):
        W["price"] = st.number_input(f"Selling price (OMR/{base_unit})", 0.0,
                                     value=float(W.get("price") or 0.0))
    else:
        W["price"] = None
        st.info("The tool will compute the MSP: the lowest price at which the project recovers its "
                "costs, taxes and the required return. NPV and IRR need a price.")
    W["saleable"] = st.slider("Saleable share of production (after losses / off-spec)", 0.80, 1.0,
                              float(W.get("saleable", 1.0)), 0.01)
    with st.expander("By-products (optional)"):
        df = pd.DataFrame(W.get("byproducts") or [{"name": "", "yield": 0.0, "unit": "t",
                                                     "price": 0.0}])
        df = st.data_editor(df, num_rows="dynamic", use_container_width=True, column_config={
            "yield": st.column_config.NumberColumn(f"Yield per {base_unit} product", min_value=0),
            "price": st.column_config.NumberColumn("Price (OMR per unit)", min_value=0)},
            key="bp_editor")
        W["byproducts"] = [r for r in df.fillna(0).to_dict("records") if r.get("name")]

elif s == "Financing":
    st.subheader("● How will the project be financed, and what return do you require?")
    explain("discount rate")
    st.caption("No default is assumed: choose the rate that reflects your cost of capital and the "
               "project's risk.")
    options_custom("Project discount rate (required return)", [0.08, 0.10, 0.12, 0.15], "disc",
                   fmt=lambda r: f"{r:.0%}", step_=0.005)
    options_custom("Debt share of total investment", [0.0, 0.5, 0.6, 0.7], "debt",
                   fmt=lambda r: f"{r:.0%}", step_=0.05)
    if W["debt"] > 0:
        c1, c2, c3 = st.columns(3)
        W["rate"] = c1.number_input("Loan interest rate (fraction, e.g. 0.07)", 0.0, 0.5,
                                    float(W.get("rate") or 0.0), 0.0025, format="%.4f")
        W["tenor"] = c2.number_input("Loan tenor (years)", 1, 30, int(W.get("tenor", 10)))
        W["grace"] = c3.number_input("Grace years (interest only)", 0, 5, int(W.get("grace", 1)))
        W["ke"] = st.number_input("Cost of equity (for equity NPV, fraction)", 0.0, 1.0,
                                  float(W.get("ke") or W["disc"]), 0.005, format="%.3f")
        if W["rate"] <= 0:
            missing = "Enter the loan interest rate from your bank offer"
        if W["tenor"] > W.get("life", 20):
            missing = "Loan tenor cannot exceed the project lifetime"
    if W["disc"] >= 1:
        missing = "Enter rates as fractions (0.10 = 10 %)"

elif s == "Incentives":
    st.subheader("○ Which incentives do you expect to qualify for?")
    loc = registry().location(W["location"])
    st.caption("Incentives are **not** applied automatically: eligibility depends on your licence "
               "and approvals. Tick only those you expect to obtain; the report will state this "
               "as an assumption.")
    claimed = []
    for inc in loc["incentives"]:
        if st.checkbox(f"{inc['name']}: {inc['value']} {inc['unit']}",
                       value=inc["id"] in W.get("claimed", []), key=f"inc_{inc['id']}"):
            claimed.append(inc["id"])
        st.caption(f"Conditions: {inc['conditions']} [Source]({inc['source_url']}) "
                   f"({inc['source_org']}, retrieved {inc['date_retrieved']})")
    W["claimed"] = claimed

elif s == "Review":
    st.subheader("Review your answers")
    rows = [("Industry", W.get("industry")), ("Product", W.get("product")),
            ("Capacity", f"{W.get('capacity', 0):,.0f} {W.get('cap_unit')}"),
            ("Location", W.get("location")), ("Compare with", ", ".join(W.get("compare", [])) or "—"),
            ("Schedule", f"{W.get('hours')} h/day × {W.get('days')} days/yr"),
            ("Utilization", f"{W.get('util', 0):.0%} (ramp-up: {W.get('ramp')})"),
            ("Lifetime", f"{W.get('life')} years + {W.get('construction')} construction"),
            ("Equipment items", len(W.get("equipment", []))),
            ("Raw materials", len(W.get("materials", []))),
            ("Selling price", "MSP to be calculated" if W.get("price") is None else
             f"{W['price']:,.2f} OMR/{base_unit}"),
            ("Discount rate", f"{W.get('disc', 0):.1%}"), ("Debt share", f"{W.get('debt', 0):.0%}"),
            ("Incentives claimed", ", ".join(W.get("claimed", [])) or "none")]
    st.table(pd.DataFrame(rows, columns=["Item", "Answer"]).astype(str))
    st.caption("Secondary assumptions (maintenance %, insurance, overheads, depreciation, working "
               "capital) start from documented published values and are listed, with their basis, "
               "on the Project Overview page, where everything can be edited.")
    if st.button("Create assessment and calculate", type="primary"):
        p = new_project(W.get("name") or f"{W.get('product')} plant")
        p.meta.industry, p.meta.product = W.get("industry", ""), W.get("product", "")
        p.meta.description, p.meta.technology = W.get("description", ""), W.get("technology", "")
        sp = p.spec
        sp.capacity_value, sp.capacity_unit = float(W["capacity"]), W["cap_unit"]
        sp.hours_per_day, sp.days_per_year = float(W["hours"]), float(W["days"])
        sp.utilization = float(W["util"])
        sp.ramp_up = {"None": [], "2 years (60 %, 80 %)": [0.6, 0.8],
                      "3 years (50 %, 70 %, 85 %)": [0.5, 0.7, 0.85]}[W.get("ramp", "None")]
        sp.lifetime_years, sp.construction_years = int(W["life"]), int(W["construction"])
        sp.compare_locations = W.get("compare", [])
        sp.saleable_yield = float(W.get("saleable", 1.0))
        sp.density_kg_m3 = W.get("density") or None
        p.capex.factor_preset = W.get("plant_type", "solid_fluid")
        p.capex.construction_profile = [1 / sp.construction_years] * sp.construction_years
        p.capex.location_infrastructure = float(W.get("infra", 0.0))
        p.capex.equipment = [EquipmentItem(r["name"] or f"Item {i+1}", float(r["cost"]),
                                           r.get("currency", "OMR"), int(r.get("quantity", 1)),
                                           bool(r.get("imported", True)))
                             for i, r in enumerate(W["equipment"]) if float(r["cost"]) > 0]
        p.opex.materials = [MaterialLine(r["name"], float(r["consumption"]), r.get("unit", "t"),
                                         float(r["price"]), bool(r.get("imported", False)))
                            for r in W.get("materials", [])]
        for i, m in enumerate(p.opex.materials):
            p.provenance[f"opex.materials[{i}].price"] = "user_supplied"
        for cat, key, unit in [("Electricity", "elec", "kWh"), ("Water", "water", "m3"),
                               ("Natural gas", "gas", "MMBtu")]:
            if W.get(key, 0) > 0:
                p.opex.materials.append(MaterialLine(cat, float(W[key]), unit, 0.0, category=cat))
        p.opex.staff = [StaffLine(r["role"], float(r["headcount"]), float(r["salary"]),
                                  on_cost_pct=float(r.get("oncost", 0)))
                        for r in W.get("staff", []) if float(r.get("headcount", 0)) > 0]
        p.opex.land_area_m2 = float(W.get("land_m2", 0.0))
        p.land_use_class = W.get("land_class", "heavy")
        p.revenue.price = W.get("price")
        p.revenue.byproducts = [ByProduct(r["name"], float(r["yield"]), r.get("unit", "t"),
                                          float(r["price"])) for r in W.get("byproducts", [])]
        f = p.financing
        f.discount_rate = float(W["disc"])
        f.debt_share = float(W.get("debt", 0))
        if f.debt_share > 0:
            f.interest_rate, f.tenor_years = float(W["rate"]), int(W["tenor"])
            f.grace_years, f.cost_of_equity = int(W["grace"]), float(W["ke"])
        else:
            f.cost_of_equity = float(W["disc"])
        p.incentives_claimed = {W["location"]: W.get("claimed", [])}
        for path in ["revenue.price", "financing.discount_rate", "spec.capacity_value"]:
            p.provenance[path] = "user_supplied"
        p.spec.location_id = W["location"]
        set_project(p)
        st.session_state["wiz_step"] = 0
        st.switch_page("pages/3_Results_Dashboard.py")

# ======================================================================== navigation
st.divider()
c1, c2, c3, _ = st.columns([1, 1, 1, 3])
if step > 0 and c1.button("← Back"):
    st.session_state["wiz_step"] -= 1
    st.rerun()
if s != "Review":
    if missing:
        st.warning(missing)
    if c2.button("Next →", type="primary", disabled=bool(missing)):
        st.session_state["wiz_step"] += 1
        st.rerun()
    if not STEPS[step][1] and c3.button("Skip"):
        st.session_state["wiz_step"] += 1
        st.rerun()
