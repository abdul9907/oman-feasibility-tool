"""Location comparison: the same technical case evaluated at several Omani locations.

Only location-dependent inputs change (tariffs, land rent, taxes, incentives claimed for that
location). Production, technology and all other assumptions stay identical.
"""
from __future__ import annotations

import pandas as pd

from ..data.apply import apply_location
from ..data.registry import Registry
from ..engine import evaluate
from ..models import InputError, Project

GAP_STATUSES = ("Unavailable", "Official but dated", "User-supplied")


def compare(project: Project, reg: Registry, location_ids: list[str]) -> tuple[pd.DataFrame, dict]:
    rows, results = [], {}
    for lid in location_ids:
        loc = reg.location(lid)
        p, report = apply_location(project, reg, lid)
        gaps = [f"{x['item']} ({x['status']})" for x in report
                if any(x["status"].startswith(g) for g in GAP_STATUSES)]
        row = {"id": lid, "Location": loc["name"],
               "Land rent (OMR/m²/yr)": p.opex.land_rent_omr_m2_yr,
               "Electricity (OMR/kWh)": next((m.price for m in p.opex.materials
                                              if m.category == "Electricity"), None),
               "Water (OMR/m³)": next((m.price for m in p.opex.materials if m.category == "Water"), None),
               **({"Gas (OMR/MMBtu)": next(m.price for m in p.opex.materials if m.category == "Natural gas")}
                  if any(m.category == "Natural gas" for m in p.opex.materials) else {}),
               **({"LPG (OMR/t)": next(m.price for m in p.opex.materials if m.category == "LPG")}
                  if any(m.category == "LPG" for m in p.opex.materials) else {}),
               "Tax holiday applied (yr)": p.tax.tax_holiday_years,
               "Customs duty": p.tax.customs_duty_rate,
               "Incentives claimed": ", ".join(p.incentives_claimed.get(lid, [])) or "none",
               "Nearest port": loc["nearest_port"], "Data gaps": "; ".join(gaps) or "none"}
        try:
            r = evaluate(p)
            results[lid] = r
            row.update({"TCI (OMR)": r.value("tci"), "Annual OPEX (OMR/yr)": r.value("opex_total"),
                        "Land rental (OMR/yr)": r.opex_breakdown.get("Land rental", 0.0),
                        "NPV (OMR)": r.value("npv"), "IRR": r.value("irr"),
                        "Payback (yr)": r.value("payback"), "MSP (OMR/unit)": r.value("msp"),
                        "Unit cost (OMR/unit)": r.value("unit_cost")})
        except InputError as exc:
            row["error"] = str(exc)
        rows.append(row)
    return pd.DataFrame(rows), results


def recommendation(df: pd.DataFrame) -> str:
    ok = df[df.get("error").isna()] if "error" in df else df
    if ok.empty or "NPV (OMR)" not in ok or ok["NPV (OMR)"].isna().all():
        return ("No location could be fully evaluated: complete the missing inputs listed in the "
                "table first.")
    ok = ok.sort_values("NPV (OMR)", ascending=False)
    best, rest = ok.iloc[0], ok.iloc[1:]
    msg = [f"On the data available, **{best['Location']}** gives the highest project NPV "
           f"({best['NPV (OMR)']:,.0f} OMR)."]
    if not rest.empty:
        second = rest.iloc[0]
        msg.append(f"The margin over {second['Location']} is {best['NPV (OMR)'] - second['NPV (OMR)']:,.0f} OMR.")
        drivers = []
        for col, label in [("Annual OPEX (OMR/yr)", "annual operating cost"), ("TCI (OMR)", "investment"),
                           ("Land rental (OMR/yr)", "land rental")]:
            d = second[col] - best[col]
            if abs(d) > 1:
                drivers.append(f"{label} {'lower' if d > 0 else 'higher'} by {abs(d):,.0f} OMR")
        if best["Tax holiday applied (yr)"] != second["Tax holiday applied (yr)"]:
            drivers.append(f"tax holiday {best['Tax holiday applied (yr)']} vs "
                           f"{second['Tax holiday applied (yr)']} years")
        if drivers:
            msg.append("Main differences: " + "; ".join(drivers) + ".")
    gaps = df[df["Data gaps"] != "none"]
    if not gaps.empty:
        msg.append("**Limitation:** the comparison relies on dated, user-supplied or missing data "
                   f"for {', '.join(gaps['Location'])}. It is not a conclusive ranking until those "
                   "values are confirmed with the zone operators.")
    if "error" in df and df["error"].notna().any():
        msg.append("Locations that could not be evaluated are excluded from the ranking.")
    return " ".join(msg)
