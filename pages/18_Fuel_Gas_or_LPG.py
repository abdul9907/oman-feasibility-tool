"""Fuel choice: natural gas or LPG, with prices, sources, storage and the effect on the project."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.data import lpg
from ofa.models import MaterialLine
from ofa.ui.state import next_steps, page, registry, require_project, set_project

page("Fuel: natural gas or LPG", "Choose the fuel the plant burns. LPG replaces natural gas at equal heat; the tool "
     "prices it, adds storage and shows the effect on cost and CO₂.", "🔥")
p = require_project()
reg = registry()
u = p.spec.capacity_unit.split("/")[0]

lines = lpg.fuel_lines(p)
if not lines:
    st.info("This project burns no fuel. Add a heat demand here if the plant needs one.")
    c1, c2, c3 = st.columns([1, 1, 1], vertical_alignment="bottom")
    q = c1.number_input("Fuel use per unit of product (MMBtu)", min_value=0.0, value=0.0, step=0.1)
    f = c2.selectbox("Fuel", ["Natural gas", "LPG"])
    if c3.button("Add fuel", type="primary", disabled=q <= 0):
        n = p.copy()
        n.opex.materials.append(MaterialLine("Natural gas (fuel)", q, "MMBtu", 0.0, category="Natural gas"))
        n.provenance[f"opex.materials[{len(n.opex.materials) - 1}].specific_consumption"] = "user_supplied"
        set_project(lpg.to_lpg(n, reg)[0] if f == "LPG" else n)
        st.rerun()
    st.stop()

now = "LPG" if lpg.uses(p, "LPG") else "Natural gas"
switchable = now == "LPG" or any(not lpg.is_feedstock(p.opex.materials[i]) for i in lines)
for msg in st.session_state.pop("fuel_notes", []):
    st.warning(msg)

c1, c2, c3 = st.columns([1.2, 1.2, 1], vertical_alignment="bottom")
choice = c1.radio("Fuel for this project", ["Natural gas", "LPG"], index=["Natural gas", "LPG"].index(now),
                  horizontal=True, key="fuel_choice", disabled=not switchable)
days = c2.number_input("LPG storage on site (days of use)", 0.0, 30.0, float((p.fuel or {}).get("storage_days", 7.0)), 1.0,
                       help="Horizontal pressure vessels and a vaporiser are sized for this many days at full capacity "
                            "and added to the equipment cost. 0 = the supplier owns the storage.")
if not switchable:
    st.warning("In this process natural gas is also a raw material, so LPG cannot simply replace it. The comparison "
               "below is not available.")
label = "Use LPG" if choice == "LPG" else "Use natural gas"
same = choice == now and (now != "LPG" or days == (p.fuel or {}).get("storage_days", days if days == 0 else None))
if c3.button(label, type="primary", disabled=same or not switchable):
    if choice == "LPG" and now == "LPG":
        n = p.copy()
        lpg.remove_storage(n)
        if days:
            lpg.add_storage(n, days)
        n.fuel = dict(n.fuel or {}, storage_days=days)
        notes = []
    elif choice == "LPG":
        n, notes, _ = lpg.to_lpg(p, reg, days)
        n.fuel = dict(n.fuel or {}, storage_days=days)
    else:
        n, notes = lpg.to_gas(p, reg)
    st.session_state["fuel_notes"] = notes
    set_project(n)
    st.rerun()

t1, t2, t3 = st.tabs(["Compare the two fuels", "LPG price", "Method and sources"])
with t1:
    if switchable:
        with st.spinner("Running both fuels through the engine..."):
            df = lpg.compare(p, reg, days)
        a, b = df.iloc[0], df.iloc[1]
        if "error" in df and df["error"].notna().any():
            st.error("One of the fuels cannot be evaluated yet: " + "; ".join(df["error"].dropna()))
        else:
            d_cost = b["Fuel cost (OMR/yr)"] - a["Fuel cost (OMR/yr)"]
            m = st.columns(4)
            m[0].metric("Fuel cost with LPG (OMR)", f"{b['Fuel cost (OMR/yr)'] / 1e6:,.2f} M/yr", f"{d_cost:+,.0f} against gas",
                        delta_color="inverse")
            m[1].metric("Minimum selling price with LPG", f"{b['MSP (OMR/unit)']:,.2f}",
                        f"{b['MSP (OMR/unit)'] - a['MSP (OMR/unit)']:+,.2f} OMR per {u}", delta_color="inverse")
            if pd.notna(a["NPV (OMR)"]) and pd.notna(b["NPV (OMR)"]):
                m[2].metric("NPV with LPG (OMR)", f"{b['NPV (OMR)'] / 1e6:,.2f} M",
                            f"{(b['NPV (OMR)'] - a['NPV (OMR)']) / 1e6:+,.2f} M")
            m[3].metric("Fuel CO₂ with LPG", f"{b['Fuel CO₂ (t/yr)']:,.0f} t/yr",
                        f"{b['Fuel CO₂ (t/yr)'] - a['Fuel CO₂ (t/yr)']:+,.0f} t/yr", delta_color="inverse")
            show = df.drop(columns=["error"], errors="ignore").set_index("Fuel").T.reset_index().rename(columns={"index": "Item"})

            def fmt(item, v):
                return "" if v is None or pd.isna(v) else f"{v:.1%}" if item == "IRR" else \
                    f"{v:,.2f}" if "MMBtu" in item or "unit)" in item else f"{v:,.0f}"
            for col in ("Natural gas", "LPG"):
                show[col] = [fmt(i, v) for i, v in zip(show["Item"], show[col])]
            st.dataframe(show, hide_index=True, use_container_width=True)
            st.caption("Both columns are full engine runs of the same plant. The LPG column includes storage and the "
                       "vaporiser" + (f" for {days:g} days." if days else ": none, because storage is set to 0 days.")
                       + " Prices marked as estimates in the next tab decide this comparison: check them first.")
with t2:
    quote = p.user_values.get("lpg_industrial")
    info = lpg.price(p, reg)
    if info["value"] is not None:
        st.markdown(f"**Price in use: {info['value']:,.1f} OMR/t = {info['value'] / lpg.MMBTU_PER_T:,.2f} OMR/MMBtu**")
        (st.success if quote is not None else st.info)(info["note"])
    st.markdown("Oman publishes no LPG tariff for factories, so there is no official figure to load. The best input is "
                "a delivered price from an LPG distributor.")
    c1, c2, c3 = st.columns(3)
    basis = c1.selectbox("Reference while you have no quotation", list(lpg.BASES), format_func=lpg.BASES.get,
                         index=list(lpg.BASES).index((p.fuel or {}).get("lpg_basis", "aramco_cp")), key="lpg_basis")
    deliv = c2.number_input("Delivery charge added to the reference (OMR/t)", min_value=0.0,
                            value=p.user_values.get("lpg_delivery"), key="lpg_deliv")
    qv = c3.number_input("Your supplier's delivered price (OMR/t)", min_value=0.0, value=quote, key="lpg_quote",
                         help="When filled in, this replaces the reference and the delivery charge.")
    if st.button("Save LPG price"):
        n = p.copy()
        n.fuel = dict(n.fuel or {}, lpg_basis=basis)
        for k, v in (("lpg_delivery", deliv), ("lpg_industrial", qv)):
            if v is None:
                n.user_values.pop(k, None)
            else:
                n.user_values[k] = float(v)
        set_project(n)
        st.rerun()
    h = lpg.cp_history()
    fig = go.Figure()
    for col, color in (("propane", "#11615C"), ("butane", "#C8873A")):
        fig.add_scatter(x=h.month, y=h[col], name=col.capitalize(), mode="lines+markers", line=dict(color=color, width=2))
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=36, b=10), yaxis_title="USD/t", yaxis_rangemode="tozero",
                      title="Saudi Aramco contract prices", legend=dict(orientation="h", y=1.12, x=0.6))
    st.plotly_chart(fig, use_container_width=True)
    st.caption(f"Monthly prices from a [trading company's table]({lpg.CP_HISTORY_URL}); July 2026 is left out because its "
               "figures contradict each other. December 2026 is confirmed by two news reports. The price moved from "
               f"{h.mix.min():,.0f} to {h.mix.max():,.0f} USD/t (50/50 mix) over this period, so test it on the "
               "sensitivity page.")
with t3:
    rows = [reg.get(k) for k in lpg.PRICE_PARAMS]
    st.dataframe(pd.DataFrame([{"Price": r["name"], "Value": r["value"], "Unit": r["unit"], "Date": r["effective"],
                                "Source": r["source_org"], "Link": r["source_url"], "Limits": r["limitations"]}
                               for r in rows if r]), hide_index=True, use_container_width=True,
                 column_config={"Link": st.column_config.LinkColumn(display_text="open")})
    st.markdown(f"""
- **Equal heat.** LPG use (t) = natural gas use (MMBtu) ÷ {lpg.MMBTU_PER_T:.2f} MMBtu/t, from the IPCC 2006 net calorific
  value of 47.3 GJ/t. Burner efficiency is assumed the same for both fuels.
- **CO₂.** LPG {lpg.LPG_TCO2_PER_T:.2f} t CO₂ per tonne (63.1 kg/GJ); natural gas 56.1 kg/GJ.
- **Storage.** Vessels for the chosen days at full capacity, 85 % full, 3 m diameter, design pressure 17 barg, costed with
  the Seider (2017) correlations used elsewhere in the tool. The sizes are screening values, not a design.
- **Gas as a raw material** (methanol, ammonia) is never replaced by LPG.
- **Mix.** 50 % propane and 50 % butane, an assumption: ask your supplier for the real mix.
""")
next_steps([("pages/3_Results_Dashboard.py", "Results dashboard", "📊"),
            ("pages/5_Sensitivity.py", "Sensitivity analysis", "📈"),
            ("pages/16_Environmental_Assessment.py", "Environmental assessment", "🌿")])
