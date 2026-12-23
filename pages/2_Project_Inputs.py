"""Module 1 (Project overview) and Module 2 (technical and economic inputs), all editable."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.data import electricity as elec
from ofa.data import lpg, zone_rules
from ofa.data.apply import annual_electricity_kwh
from ofa.defaults import DEFAULT_ASSUMPTIONS
from ofa.models import (CAPEX_FACTOR_PRESETS, ByProduct, CostLine,
                        EquipmentItem, MaterialLine, StaffLine, get_path, set_path)
from ofa.ui.fuel import price_field
from ofa.ui.state import badge, get_project, num, page, registry, require_project, results, set_project
from ofa.units import CAPACITY_UNITS, OperatingSchedule, rate_to_annual

page("Project overview and inputs", "Every input is editable. Values from the Oman database "
     "carry their source; values you type are tagged as user-supplied.", "📋")
p0 = require_project()
p = p0.copy()
changed: set[str] = set()


def nin(label, path, fmt="%.4f", minv=None, maxv=None, step=None, help=None, col=st, integer=False,
        disabled=False):
    cur = get_path(p, path)
    val = None if cur is None else (int(cur) if integer else float(cur))
    v = col.number_input(label, min_value=minv, max_value=maxv, value=val, step=step,
                         format=None if integer else fmt, help=help, key=f"in_{path}" + ("_locked" if disabled else ""),
                         disabled=disabled)
    if v != val:
        set_path(p, path, v)
        changed.add(path)


def prov(path):
    t = p.provenance.get(path, "")
    if t.startswith("sourced"):
        prm = registry().get(t.split(":", 1)[1])
        return badge(prm["status"]) + f" <small>{prm['source_org']}</small>" if prm else ""
    if t == "user_supplied" or t.startswith("user_value:"):
        return badge("user_supplied")
    if t == "estimate:crt_bst_plus_network":
        return '<span class="badge b-old">Estimate</span> <small>bulk tariff + your network charge</small>'
    if t == "estimate:crt_initial":
        return '<span class="badge b-old">Estimate</span> <small>from published tariffs: enter your CRT</small>'
    if t.startswith("estimate:gas"):
        return '<span class="badge b-old">Estimate</span> <small>2015 gas price + 3 %/yr: enter your offer</small>'
    if t.startswith("estimate:lpg"):
        return '<span class="badge b-old">Estimate</span> <small>LPG reference price: enter your quotation</small>'
    if t.startswith("correlation:"):
        return f'<span class="badge b-sec">Cost correlation</span> <small>{t.split(":", 1)[1]}</small>'
    if t.startswith("screening:"):
        return '<span class="badge b-old">Screening cost</span> <small>get a quotation</small>'
    if t.startswith("document:"):
        return f'<span class="badge b-usr">From document</span> <small>{t.split(":", 1)[1]}</small>'
    if t == "default":
        return '<span class="badge b-old">Default assumption</span>'
    if t.startswith("rule:"):
        return '<span class="badge b-ver">Set by zone rules</span>'
    if t.startswith("incentive"):
        return '<span class="badge b-sec">Incentive claimed</span>'
    return ""


tabs = st.tabs(["Overview", "CAPEX", "OPEX", "Revenue", "Financing & tax", "Location data",
                "Assumptions register"])

# ----------------------------------------------------------------------- Overview
with tabs[0]:
    c1, c2, c3 = st.columns(3)
    p.meta.name = c1.text_input("Project name", p.meta.name)
    p.meta.industry = c2.text_input("Industry", p.meta.industry)
    p.meta.product = c3.text_input("Product", p.meta.product)
    p.meta.technology = st.text_input("Technology / route", p.meta.technology)
    c1, c2, c3, c4 = st.columns(4)
    nin("Capacity", "spec.capacity_value", "%.2f", 0.0, col=c1)
    u = c2.selectbox("Capacity unit", CAPACITY_UNITS, index=CAPACITY_UNITS.index(p.spec.capacity_unit)
                     if p.spec.capacity_unit in CAPACITY_UNITS else 0)
    if u != p.spec.capacity_unit:
        p.spec.capacity_unit = u
        changed.add("spec.capacity_unit")
    nin("Hours per day", "spec.hours_per_day", "%.1f", 0.5, 24.0, col=c3)
    nin("Operating days per year", "spec.days_per_year", "%.0f", 1.0, 366.0, col=c4)
    c1, c2, c3, c4 = st.columns(4)
    nin("Steady-state utilization (fraction)", "spec.utilization", "%.3f", 0.0, 1.0, 0.05, col=c1)
    ramp = c2.text_input("Ramp-up utilizations (comma-separated fractions)",
                         ", ".join(f"{x:g}" for x in p.spec.ramp_up))
    try:
        new_ramp = [float(x) for x in ramp.split(",") if x.strip()]
        if new_ramp != p.spec.ramp_up:
            p.spec.ramp_up = new_ramp
            changed.add("spec.ramp_up")
    except ValueError:
        st.error("Ramp-up must be numbers separated by commas")
    nin("Operating lifetime (years)", "spec.lifetime_years", minv=1, maxv=60, integer=True, col=c3)
    nin("Construction period (years)", "spec.construction_years", minv=0, maxv=6, integer=True, col=c4,
        help="0 = equipment bought ready to run at EOY 0 (no construction phase)")
    cy, ly = p.spec.construction_years or 0, p.spec.lifetime_years or 0
    prof_txt = st.text_input(
        "Construction spending profile (share of fixed capital per construction year, comma-separated)",
        ", ".join(f"{x:g}" for x in p.capex.construction_profile), disabled=cy == 0,
        help="e.g. 0.4, 0.6 for a two-year build; normalised to 100 %")
    try:
        new_prof = [float(x) for x in prof_txt.split(",") if x.strip()]
        if cy and new_prof != p.capex.construction_profile:
            p.capex.construction_profile = new_prof
            changed.add("capex.construction_profile")
        if cy and len(new_prof) != cy:
            st.warning(f"Enter {cy} shares (one per construction year); an even split is used until then.")
    except ValueError:
        st.error("Spending profile must be numbers separated by commas")
    st.info(("**Timeline (end-of-year basis):** EOY 0 project start → construction spending at EOY "
             f"1–{cy} → start-up at EOY {cy} → operating years at EOY {cy + 1}–{cy + ly} → salvage and "
             f"working-capital recovery at EOY {cy + ly}.") if cy else
            (f"**Timeline (end-of-year basis):** investment at EOY 0 → operating years at EOY 1–{ly}."))
    nin("Saleable share of production", "spec.saleable_yield", "%.3f", 0.01, 1.0)
    try:
        sched = OperatingSchedule(p.spec.hours_per_day, p.spec.days_per_year)
        nameplate, bu = rate_to_annual(p.spec.capacity_value or 0, p.spec.capacity_unit, sched)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Annual operating hours", f"{sched.annual_hours:,.0f} h")
        c2.metric("Nameplate production", f"{nameplate:,.0f} {bu}/yr")
        c3.metric("Actual production (steady)", f"{nameplate * p.spec.utilization:,.0f} {bu}/yr")
        c4.metric("Saleable production", f"{nameplate * p.spec.utilization * p.spec.saleable_yield:,.0f} {bu}/yr")
    except Exception as exc:  # noqa: BLE001
        st.error(f"Production cannot be computed: {exc}")
    locs = {l["id"]: l["name"] for l in registry().locations()}
    ids = list(locs)
    lid = st.selectbox("Location", ids, index=ids.index(p.spec.location_id) if p.spec.location_id in ids else 0,
                       format_func=locs.get)
    if lid != p.spec.location_id:
        p.spec.location_id = lid
        changed.add("spec.location_id")
    p.spec.compare_locations = st.multiselect("Locations to compare", [i for i in ids if i != lid],
                                              [i for i in p.spec.compare_locations if i != lid],
                                              format_func=locs.get)

# ----------------------------------------------------------------------- CAPEX
with tabs[1]:
    known = st.toggle("I already have a total fixed-capital figure (e.g. an EPC or vendor quote)",
                      value=p.capex.fci_lump_sum is not None,
                      help="Replaces the factored estimate below. Use only with a quotation or a published "
                           "estimate; the factored method is the default for a screening study.")
    if known:
        nin("Known fixed capital investment, ex-VAT, incl. duty (OMR)", "capex.fci_lump_sum", "%.0f", 0.0)
        if p.capex.fci_lump_sum is None:
            st.caption("Enter the amount to use it.")
    elif p.capex.fci_lump_sum is not None:
        p.capex.fci_lump_sum = None
        changed.add("capex.fci_lump_sum")
    st.markdown("**Equipment list** (delivered, ex-VAT; CIF if imported)"
                + (" — not used while a known total is entered" if known else ""))
    eq = pd.DataFrame([vars(e) for e in p.capex.equipment] or
                      [vars(EquipmentItem("Item", 0.0))])[["name", "cost", "currency", "quantity",
                                                          "imported", "duty_exempt", "ref_capacity",
                                                          "scaling_exponent", "cost_index_ratio"]]
    eq = st.data_editor(eq, num_rows="dynamic", use_container_width=True, key="eq", column_config={
        "currency": st.column_config.SelectboxColumn(options=list(p.fx_rates)),
        "ref_capacity": st.column_config.NumberColumn("Ref. capacity (annual base units) for scaling"),
        "cost_index_ratio": st.column_config.NumberColumn("Cost-index ratio (e.g. CEPCI now/then)")})
    new_eq = [EquipmentItem(**{k: (None if pd.isna(v) else v) for k, v in r.items()})
              for r in eq.to_dict("records") if r.get("name")]
    for e in new_eq:
        e.quantity = int(e.quantity or 1)
        e.scaling_exponent = e.scaling_exponent if e.scaling_exponent is not None else 0.6
        e.cost_index_ratio = e.cost_index_ratio if e.cost_index_ratio is not None else 1.0
        e.imported, e.duty_exempt = bool(e.imported), bool(e.duty_exempt)
    if [vars(e) for e in new_eq] != [vars(e) for e in p.capex.equipment]:
        p.capex.equipment = new_eq
        changed.add("capex.equipment")
    from ofa.costing.factors import PRESET_NAMES, reference
    st.markdown("**Capital-cost factors** (fraction of delivered equipment cost). Source: "
                + (reference(p.capex.factor_preset) if p.capex.factor_preset != "custom" else "your own factors") + ".")
    presets = list(CAPEX_FACTOR_PRESETS) + ["custom"]
    pr = st.radio("Preset", presets, index=presets.index(p.capex.factor_preset), horizontal=True,
                  format_func=lambda k: PRESET_NAMES.get(k, k))
    if pr != p.capex.factor_preset:
        p.capex.factor_preset = pr
        changed.add("capex.factor_preset")
    base = dict(CAPEX_FACTOR_PRESETS.get(p.capex.factor_preset, {k: 0.0 for k in CAPEX_FACTOR_PRESETS["fluid"]}))
    fac = pd.DataFrame([{"factor": k, "preset": base.get(k, 0.0),
                         "your factor": p.capex.factors.get(k, base.get(k, 0.0)),
                         "or absolute OMR": p.capex.overrides.get(k)} for k in base])
    fac = st.data_editor(fac, disabled=["factor", "preset"], use_container_width=True, key="fac",
                         hide_index=True)
    nf = {r["factor"]: float(r["your factor"]) for r in fac.to_dict("records")
          if abs(float(r["your factor"]) - base.get(r["factor"], 0)) > 1e-12}
    no = {r["factor"]: float(r["or absolute OMR"]) for r in fac.to_dict("records")
          if r["or absolute OMR"] is not None and not pd.isna(r["or absolute OMR"])}
    if nf != p.capex.factors or no != p.capex.overrides:
        p.capex.factors, p.capex.overrides = nf, no
        changed.add("capex.factors")
    c1, c2, c3 = st.columns(3)
    nin("Site infrastructure (OMR)", "capex.location_infrastructure", "%.0f", 0.0, col=c1)
    nin("Land premium, one-off (OMR)", "capex.land_premium", "%.0f", 0.0, col=c2)
    nin("Start-up costs (fraction of FCI)", "capex.startup_pct_fci", "%.3f", 0.0, 1.0, col=c3)
    c1, c2 = st.columns(2)
    cp = c1.number_input("Contingency as fraction of (direct + indirect); blank = preset factor",
                         0.0, 1.0, p.capex.contingency_pct, format="%.3f")
    if cp != p.capex.contingency_pct:
        p.capex.contingency_pct = cp
        changed.add("capex.contingency_pct")
    wm = c2.selectbox("Working-capital method", ["factor_pec", "pct_fci", "months_cash_opex", "value"],
                      index=["factor_pec", "pct_fci", "months_cash_opex", "value"].index(p.capex.wc_method))
    if wm != p.capex.wc_method:
        p.capex.wc_method = wm
        changed.add("capex.wc_method")
    nin({"factor_pec": "WC factor on PEC (blank = preset)", "pct_fci": "WC as fraction of FCI",
         "months_cash_opex": "Months of cash operating cost", "value": "WC value (OMR)"}[p.capex.wc_method],
        "capex.wc_value", "%.3f", 0.0)

# ----------------------------------------------------------------------- OPEX
with tabs[2]:
    burnt = [m for m in p.opex.materials if m.category in lpg.FUEL_PRICES]
    if burnt:
        now = "LPG" if lpg.uses(p, "LPG") else "Natural gas"
        f1, f2 = st.columns([1, 1.4])
        f1.markdown(f"**Fuel: {now}**")
        with f1.expander("Change the fuel"):
            pick = st.radio("Fuel", ["Natural gas", "LPG"], index=["Natural gas", "LPG"].index(now), horizontal=True,
                            key=f"in_fuel_{now}", label_visibility="collapsed")
            st.caption("The other fuel supplies the same energy. LPG adds storage tanks to the equipment.")
        if pick != now:
            q, msgs = lpg.to_lpg(p, registry())[:2] if pick == "LPG" else lpg.to_gas(p, registry())
            st.session_state["fuel_notes"] = msgs
            set_project(q)
            st.rerun()
        for msg in st.session_state.pop("fuel_notes", []):
            st.warning(msg)
        better = lpg.gas_check(p, registry())
        if better:
            st.warning(better)
        for fu in [x for x in ("LPG", "Natural gas") if lpg.uses(p, x)]:
            pid0 = lpg.FUEL_PRICES[fu][0]
            idx = [i for i, m in enumerate(p.opex.materials) if m.category == fu]
            typed = [i for i in idx if p.provenance.get(f"opex.materials[{i}].price") == "user_supplied"]
            cur = p.user_values.get(pid0)
            if typed:
                f2.caption(f"The {fu} price was typed in the table below, and that value is used.")
                continue
            _, own = price_field(f2, fu, registry(), key=f"in_{pid0}_{cur}", project=p, current=cur)
            if own != cur:
                if own is None:
                    p.user_values.pop(pid0, None)
                else:
                    p.user_values[pid0] = own
                changed.add("user_values")
    else:
        with st.expander("This project uses no fuel. Add fuel for heat"):
            c1, c2, c3 = st.columns([1.2, 1.2, 1], vertical_alignment="bottom")
            q = c1.number_input("Heat needed per unit of product (MMBtu)", min_value=0.0, value=0.0, step=0.1, key="in_heat")
            chosen = c2.radio("Fuel", ["Natural gas", "LPG"], index=int((p.fuel or {}).get("choice") == "LPG"), horizontal=True,
                              key="in_heat_fuel")
            if c3.button("Add fuel", disabled=q <= 0):
                p.opex.materials.append(MaterialLine("Natural gas (process heat)", q, "MMBtu", 0.0, category="Natural gas"))
                p.provenance[f"opex.materials[{len(p.opex.materials) - 1}].specific_consumption"] = "user_supplied"
                p.fuel = dict(p.fuel or {}, choice=chosen)
                set_project(lpg.to_lpg(p, registry())[0] if chosen == "LPG" else p)
                st.rerun()
    st.markdown("**Variable inputs: materials and utilities** (consumption per unit of product × "
                "price). Electricity and water prices come from the location data and the "
                "fuel price from the field above, unless you edit them here.")
    cats = ["Raw materials", "Electricity", "Water", "Natural gas", "LPG", "Other utilities", "Packaging",
            "Other variable"]
    if lpg.uses(p, "LPG") and not lpg.uses(p, "Natural gas"):
        cats.remove("Natural gas")
    mt = pd.DataFrame([vars(m) for m in p.opex.materials] or [vars(MaterialLine("", 0, "t", 0))])
    mt = st.data_editor(mt, num_rows="dynamic", use_container_width=True, key="mt", column_config={
        "category": st.column_config.SelectboxColumn(options=cats),
        "specific_consumption": st.column_config.NumberColumn("Consumption per product unit", format="%.4f"),
        "price": st.column_config.NumberColumn("Price (OMR/unit)", format="%.4f"),
        "fixed_annual_consumption": st.column_config.NumberColumn("Fixed annual use")})
    new_m = []
    for r in mt.to_dict("records"):
        if not r.get("name"):
            continue
        r = {k: (None if (not isinstance(v, (list, dict)) and pd.isna(v)) else v) for k, v in r.items()}
        r["imported"], r["duty_exempt"] = bool(r.get("imported")), bool(r.get("duty_exempt"))
        r["fixed_annual_consumption"] = r.get("fixed_annual_consumption") or 0.0
        r["specific_consumption"] = r.get("specific_consumption") or 0.0
        new_m.append(MaterialLine(**r))
    for i, m in enumerate(new_m):
        old = p.opex.materials[i] if i < len(p.opex.materials) else None
        if old is None or old.price != m.price:
            p.provenance[f"opex.materials[{i}].price"] = "user_supplied"
    if [vars(m) for m in new_m] != [vars(m) for m in p.opex.materials]:
        p.opex.materials = new_m
        changed.add("opex.materials")
    st.markdown("**Manpower**")
    sf = pd.DataFrame([vars(s) for s in p.opex.staff] or [vars(StaffLine("", 0, 0))])
    sf = st.data_editor(sf, num_rows="dynamic", use_container_width=True, key="sf")
    new_s = [StaffLine(**{k: (0 if pd.isna(v) else v) for k, v in r.items()})
             for r in sf.to_dict("records") if r.get("role")]
    if [vars(s) for s in new_s] != [vars(s) for s in p.opex.staff]:
        p.opex.staff = new_s
        changed.add("opex.staff")
    st.markdown("**Other fixed and variable costs**")
    c1, c2, c3 = st.columns(3)
    nin("Maintenance (fraction of FCI/yr)", "opex.maintenance_pct_fci", "%.3f", 0.0, 1.0, col=c1)
    nin("Insurance (fraction of FCI/yr)", "opex.insurance_pct_fci", "%.4f", 0.0, 1.0, col=c2)
    nin("Plant overheads (fraction of labour + maintenance)", "opex.overhead_pct_labour_maint",
        "%.2f", 0.0, 3.0, col=c3)
    c1, c2, c3 = st.columns(3)
    nin("Land area (m²)", "opex.land_area_m2", "%.0f", 0.0, col=c1)
    nin("Land rent (OMR/m²/yr)", "opex.land_rent_omr_m2_yr", "%.3f", 0.0, col=c2)
    nin("Logistics (OMR per saleable unit)", "opex.logistics_per_unit", "%.3f", 0.0, col=c3)
    c1, c2, c3 = st.columns(3)
    nin("Fixed logistics (OMR/yr)", "opex.logistics_fixed", "%.0f", 0.0, col=c1)
    nin("Sales commission / royalties (fraction of revenue)", "opex.variable_pct_revenue", "%.3f",
        0.0, 1.0, col=c2)
    nin("Other variable (OMR per unit produced)", "opex.other_variable_per_unit", "%.3f", 0.0, col=c3)
    of = pd.DataFrame([vars(c) for c in p.opex.other_fixed] or [vars(CostLine("", 0.0))])
    of = st.data_editor(of, num_rows="dynamic", use_container_width=True, key="of")
    new_of = [CostLine(r["name"], float(r["annual_cost"] or 0), r.get("category") or "Other fixed")
              for r in of.to_dict("records") if r.get("name")]
    if [vars(c) for c in new_of] != [vars(c) for c in p.opex.other_fixed]:
        p.opex.other_fixed = new_of
        changed.add("opex.other_fixed")
    vr = st.checkbox("Input VAT on operating purchases is recoverable", p.opex.vat_recoverable_on_opex)
    if vr != p.opex.vat_recoverable_on_opex:
        p.opex.vat_recoverable_on_opex = vr
        changed.add("opex.vat_recoverable_on_opex")

# ----------------------------------------------------------------------- Revenue
with tabs[3]:
    c1, c2, c3 = st.columns(3)
    nin("Selling price (OMR per base unit, ex-VAT); clear to compute MSP only", "revenue.price",
        "%.3f", 0.0, col=c1)
    nin("Price escalation (fraction/yr; 0 = real terms)", "revenue.price_escalation", "%.3f", col=c2)
    nin("Cost escalation (fraction/yr)", "revenue.cost_escalation", "%.3f", col=c3)
    if p.revenue.price_escalation or p.revenue.cost_escalation:
        st.warning("With escalation the analysis is in nominal terms: use a nominal discount rate.")
    bp = pd.DataFrame([vars(b) for b in p.revenue.byproducts] or [vars(ByProduct("", 0, "t", 0))])
    bp = st.data_editor(bp, num_rows="dynamic", use_container_width=True, key="bp")
    new_b = [ByProduct(r["name"], float(r["yield_per_unit"] or 0), r.get("unit") or "t",
                       float(r["price"] or 0)) for r in bp.to_dict("records") if r.get("name")]
    if [vars(b) for b in new_b] != [vars(b) for b in p.revenue.byproducts]:
        p.revenue.byproducts = new_b
        changed.add("revenue.byproducts")
    r, _ = results()
    if r is not None:
        row = r.table[r.table.operating_year == r.steady_year].iloc[0]
        st.markdown(f"Steady-state year {r.steady_year}: nameplate **{num(row.nameplate_production)}**, "
                    f"actual **{num(row.actual_production)}**, saleable **{num(row.saleable_production)}** "
                    f"{r.base_unit}/yr.")

# ----------------------------------------------------------------------- Financing & tax
with tabs[4]:
    st.markdown("**Financing**")
    c1, c2, c3, c4 = st.columns(4)
    nin("Debt share of TCI", "financing.debt_share", "%.3f", 0.0, 0.99, col=c1)
    nin("Interest rate", "financing.interest_rate", "%.4f", 0.0, 1.0, col=c2)
    nin("Tenor (years)", "financing.tenor_years", minv=1, maxv=60, integer=True, col=c3)
    nin("Grace (years)", "financing.grace_years", minv=0, maxv=10, integer=True, col=c4)
    c1, c2, c3 = st.columns(3)
    rp = c1.selectbox("Repayment", ["annuity", "equal_principal"],
                      index=["annuity", "equal_principal"].index(p.financing.repayment))
    if rp != p.financing.repayment:
        p.financing.repayment = rp
        changed.add("financing.repayment")
    nin("Project discount rate", "financing.discount_rate", "%.4f", 0.0, 0.99, col=c2)
    nin("Cost of equity", "financing.cost_of_equity", "%.4f", 0.0, 0.99, col=c3)
    st.markdown("**Taxation**")
    for path, label in [("tax.cit_rate", "Corporate income tax rate"), ("tax.vat_rate", "VAT rate"),
                        ("tax.customs_duty_rate", "Customs duty rate")]:
        c1, c2 = st.columns([1, 2])
        nin(label, path, "%.4f", 0.0, 1.0, col=c1)
        c2.markdown("<br>" + prov(path), unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    locked = zone_rules.is_locked(p)
    nin("Tax holiday (years)", "tax.tax_holiday_years", minv=0, maxv=60, integer=True, col=c1, disabled=locked,
        help="Set by the free-zone rules from your licence date and Omanisation (Location data tab); it cannot "
             "be typed over." if locked else None)
    if locked:
        c1.markdown(prov("tax.tax_holiday_years"), unsafe_allow_html=True)
    nin("Loss carry-forward (years)", "tax.loss_carryforward_years", minv=0, maxv=99, integer=True, col=c2)
    nin("Recoverable share of input VAT", "tax.vat_recoverable_share", "%.2f", 0.0, 1.0, col=c3)
    nin("VAT refund lag (years)", "tax.vat_refund_lag_years", minv=0, maxv=5, integer=True, col=c4)
    st.markdown("**Depreciation**")
    c1, c2, c3 = st.columns(3)
    dm = c1.selectbox("Plant method", ["straight_line", "declining_balance"],
                      index=["straight_line", "declining_balance"].index(p.tax.dep_method_plant))
    if dm != p.tax.dep_method_plant:
        p.tax.dep_method_plant = dm
        changed.add("tax.dep_method_plant")
    nin("Plant life (SL, years)", "tax.dep_life_plant", "%.1f", 1.0, col=c2)
    nin("Plant rate (DB)", "tax.dep_rate_plant", "%.3f", 0.0, 1.0, col=c3)
    c1, c2, c3 = st.columns(3)
    dm = c1.selectbox("Buildings method", ["straight_line", "declining_balance"],
                      index=["straight_line", "declining_balance"].index(p.tax.dep_method_buildings))
    if dm != p.tax.dep_method_buildings:
        p.tax.dep_method_buildings = dm
        changed.add("tax.dep_method_buildings")
    nin("Buildings life (SL, years)", "tax.dep_life_buildings", "%.1f", 1.0, col=c2)
    nin("Salvage value (fraction of depreciable capital)", "tax.salvage_pct", "%.3f", 0.0, 1.0, col=c3)

# ----------------------------------------------------------------------- Location data
with tabs[5]:
    rep = st.session_state.get("location_report") or []
    st.markdown("Values taken from the Oman database for the selected location. "
                "To supply a value that is unavailable or dated, enter it below.")
    if rep:
        st.dataframe(pd.DataFrame(rep), use_container_width=True, hide_index=True,
                     column_config={"url": st.column_config.LinkColumn("Source link")})
    reg = registry()
    kwh_yr = annual_electricity_kwh(p)
    if kwh_yr > 0:
        with st.expander(f"⚡ Electricity: Oman 2026 tariffs for this plant ({kwh_yr / 1000:,.0f} MWh/yr)",
                         expanded=kwh_yr > 100_000):
            if kwh_yr <= 100_000:
                st.markdown("Below 100 MWh/yr: the flat non-residential tariff of 25 baisa/kWh applies "
                            "(APSR Decision 44/2024).")
            else:
                est = elec.crt_estimate(p.spec.location_id, p.spec.hours_per_day,
                                        p.user_values.get("elec_crt_network_charge") or 0.0)
                prof = est["profile"]
                st.markdown(
                    f"Above 100 MWh/yr the plant pays the **Cost Reflective Tariff** = bulk supply (generation) "
                    f"cost + transmission, distribution and supply charges. The bulk part is published: OPWP "
                    f"[Bulk Supply Tariff 2026]({elec.SYSTEMS[est['system']]['url']}), "
                    f"{elec.SYSTEMS[est['system']]['name']} ({est['system_note']}). Weighted over your operating "
                    f"hours (*{elec.pattern_label(est['pattern'])}*) and months it averages "
                    f"**{prof.annual_ro_mwh:.2f} RO/MWh** ({', '.join(prof.summer_months)}: "
                    f"{prof.summer_ro_mwh:.2f}; other months: {prof.winter_ro_mwh:.2f}).")
                mdf = pd.DataFrame(prof.monthly)
                fig = go.Figure(go.Bar(x=mdf.month, y=mdf.rate, marker_color=[
                    "#C8873A" if r > elec.HIGH_RATE_THRESHOLD else "#0F6B5C" for r in mdf.rate],
                    hovertemplate="%{x}: %{y:.2f} RO/MWh<extra></extra>"))
                fig.add_hline(y=prof.annual_ro_mwh, line_dash="dot",
                              annotation_text=f"annual average {prof.annual_ro_mwh:.2f}")
                fig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10),
                                  yaxis_title="Bulk supply tariff, RO/MWh")
                st.plotly_chart(fig, use_container_width=True)
                if "elec_cost_reflective" in p.user_values:
                    st.success(f"Using your CRT rate {p.user_values['elec_cost_reflective']:.4f} OMR/kWh.")
                elif "elec_crt_network_charge" in p.user_values:
                    st.info(f"Estimated CRT = {est['bst_omr_kwh']:.4f} (bulk, published) + "
                            f"{est['network_omr_kwh']:.4f} (your network/supply charge) = "
                            f"**{est['crt_omr_kwh']:.4f} OMR/kWh**.")
                else:
                    from ofa.data.estimates import crt_initial
                    ini = crt_initial(p.spec.location_id, p.spec.hours_per_day)
                    st.info(f"Using an initial estimate of **{ini['value']:.4f} OMR/kWh**. {ini['basis']}")
                    st.warning("The network and supply part is not published in a form the tool could retrieve. "
                               "Enter either your full CRT rate (*Electricity, Cost Reflective Tariff*) or the "
                               "*transmission, distribution and supply charges* below; the bulk tariff alone "
                               "would understate the cost.")
    need = [prm for prm in reg.parameters() if prm["status"] in ("unavailable", "outdated")
            and prm["location"] in ("oman", "madayn", p.spec.location_id, *p.spec.compare_locations)
            and prm["category"] not in lpg.FUEL_PRICES]
    if burnt:
        st.caption("The fuel price is at the top of the OPEX tab.")
    for prm in need:
        c1, c2 = st.columns([2, 1])
        c1.markdown(f"{badge(prm['status'])} **{prm['name']}** ({prm['unit']})<br><small>{prm['limitations']}</small>",
                    unsafe_allow_html=True)
        cur = p.user_values.get(prm["id"])
        v = c2.number_input("Your value", min_value=0.0, value=cur, format="%.4f",
                            key=f"uv_{prm['id']}")
        if v != cur:
            if v is None:
                p.user_values.pop(prm["id"], None)
            else:
                p.user_values[prm["id"]] = v
            changed.add("user_values")
    loc = reg.location(p.spec.location_id) if p.spec.location_id else None
    ev = None
    if zone_rules.has_rules(loc):
        st.markdown(f"**Free-zone terms: tax holiday and land rent ({loc['name']})**")
        st.caption("The corporate tax holiday in a free zone or SEZ depends on when the zone licence is signed and "
                   "on the share of Omani staff. Enter both: the tool then applies the holiday you are entitled to "
                   "and locks it. Rules and percentages come from the Oman database (Zone rules), so an updated "
                   "database changes the result.")
        zt = dict(p.zone_terms or {})
        c1, c2, c3 = st.columns(3)
        import datetime as _dt
        d0 = zone_rules._date(zt.get("licence_date"))
        has_d = c1.checkbox("I know the licence / lease date", d0 is not None, key="zt_hasd")
        dv = c1.date_input("Zone licence / lease agreement date (signed or expected)",
                           d0 or _dt.date.today(), disabled=not has_d, key="zt_date")
        zt["licence_date"] = dv.isoformat() if has_d else None
        om = c2.number_input("Planned Omanisation (% of staff who are Omani)", 0.0, 100.0,
                             None if zt.get("omanisation_pct") is None else float(zt["omanisation_pct"]),
                             step=1.0, key="zt_om")
        zt["omanisation_pct"] = om
        zt["excluded_sector"] = c3.checkbox("Activity is in an excluded sector (bank, insurance, telecom, "
                                            "construction, land/sea transport)", bool(zt.get("excluded_sector")),
                                            key="zt_exc")
        sa = c3.selectbox("Activity of a special nature (Art. 41; allows extensions)",
                          ["(none)"] + zone_rules.SPECIAL_ACTIVITIES,
                          index=(zone_rules.SPECIAL_ACTIVITIES.index(zt["special_activity"]) + 1)
                          if zt.get("special_activity") in zone_rules.SPECIAL_ACTIVITIES else 0, key="zt_sa")
        zt["special_activity"] = "" if sa == "(none)" else sa
        pre = zone_rules.evaluate(loc, {**zt, "extensions_assumed": 0}, reg, p.spec.lifetime_years)
        c1, c2, c3 = st.columns(3)
        if pre.get("extensions_allowed"):
            zt["extensions_assumed"] = c1.number_input(
                "Extensions you expect to be approved", 0, pre["extensions_allowed"],
                int(zt.get("extensions_assumed") or 0), key="zt_ext",
                help="Extensions are granted on application; the initial period is fixed by the rules.")
        else:
            zt["extensions_assumed"] = 0
        zt["strategic"] = c2.checkbox("Strategic enterprise (≥ OMR 10 million, approval expected)",
                                      bool(zt.get("strategic")), key="zt_str",
                                      help="Executive Regulation Art. 37-39: the Council of Ministers may waive land "
                                           "rent for up to 10 years and Omanisation for up to 4 years.")
        rmax = int((reg.get("fz_strategic_rent_exemption_years") or {}).get("value") or 10)
        zt["rent_free_years"] = c3.number_input("Rent-free operating years", 0, rmax,
                                                int(zt.get("rent_free_years") or 0), disabled=not zt["strategic"],
                                                key="zt_rf")
        res, _err = results()
        tci = res.value("tci") if res is not None else None
        smin = (reg.get("fz_strategic_min_investment") or {}).get("value")
        if zt["strategic"] and tci is not None and smin and tci < smin:
            st.warning(f"Total investment {tci:,.0f} OMR is below the OMR {smin:,.0f} strategic threshold; the "
                       "rent exemption needs a Board waiver.")
        if zt != (p.zone_terms or {}):
            p.zone_terms = zt
            changed.add("zone_terms")
        ev = zone_rules.evaluate(loc, zt, reg, p.spec.lifetime_years)
        if ev["status"] == "decided":
            (st.success if ev["years"] else st.error)(
                f"Tax holiday: **{ev['years']} years**" + (f" (fixed by the rules: {ev['locked_years']}; "
                f"extensions you assume: {ev['extensions_used']})" if ev.get("extensions_used") else "")
                + f" · {ev['regime']}")
            for line in ev["lines"]:
                st.markdown(f"- {line}")
            for u in ev["sources"]:
                st.caption(f"Source: {u}")
        else:
            st.info(ev["lines"][0])
    st.markdown("**Incentives you expect to qualify for**")
    if loc:
        claimed = set(p.incentives_claimed.get(loc["id"], []))
        new = []
        for inc in loc["incentives"]:
            by_rules = ev is not None and ev["applies"] and inc["kind"] == "tax_holiday"
            if by_rules:
                st.checkbox(f"{inc['name']}: decided by the zone rules above ({ev['years']} years)",
                            ev["years"] > 0, disabled=True, key=f"cl_{inc['id']}_rule")
                if inc["id"] in claimed:
                    new.append(inc["id"])
                continue
            if st.checkbox(f"{inc['name']} ({inc['value']} {inc['unit']})", inc["id"] in claimed,
                           help=inc["conditions"], key=f"cl_{inc['id']}"):
                new.append(inc["id"])
        if set(new) != claimed:
            p.incentives_claimed[loc["id"]] = new
            changed.add("incentives")

# ----------------------------------------------------------------------- Assumptions register
with tabs[6]:
    rows = []
    for path, (val, basis) in DEFAULT_ASSUMPTIONS.items():
        rows.append({"Input": path, "Current value": str(get_path(p, path)),
                     "Status": "Default (edit to override)" if p.provenance.get(path) == "default"
                     else p.provenance.get(path, "edited"), "Basis": basis})
    for path, tag in sorted(p.provenance.items()):
        if path not in DEFAULT_ASSUMPTIONS and tag != "default":
            try:
                v = get_path(p, path)
            except Exception:  # noqa: BLE001
                v = p.fx_rates.get("USD") if path == "fx_rates.USD" else ""
            rows.append({"Input": path, "Current value": str(v), "Status": tag, "Basis": ""})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

# ----------------------------------------------------------------------- apply
if changed:
    for path in changed:
        if path in DEFAULT_ASSUMPTIONS or path.startswith(("tax.", "financing.", "revenue.price")):
            p.provenance[path] = "user_supplied"
    set_project(p)
    st.rerun()
