"""Independent recalculation of the case studies.

This script does NOT import the tool's engine or data model. It reads the saved case-study JSON
files with the standard library, recomputes the economics spreadsheet-style from the formulas in
docs/METHODOLOGY.md, values the cash flows with numpy-financial, and compares the result with the
engine. Only the features used by the two cases are implemented; anything else is refused.

Run:  python -m validation.independent_check
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import numpy_financial as npf

ROOT = Path(__file__).resolve().parents[1]
# Cases A and B only: C and D use features (stored alternatives, wizard build) checked by the unit tests.
CASES = sorted((ROOT / "samples").glob("case_[ab]_*.json"))

# Peters, Timmerhaus & West (2003), Table 6-9 (fractions of delivered equipment cost), typed in again
TABLE_6_9 = {
    "solid": [0.45, 0.18, 0.16, 0.10, 0.25, 0.15, 0.40, 0.33, 0.39, 0.04, 0.17, 0.35, 0.70],
    "solid_fluid": [0.39, 0.26, 0.31, 0.10, 0.29, 0.12, 0.55, 0.32, 0.34, 0.04, 0.19, 0.37, 0.75],
    "fluid": [0.47, 0.36, 0.68, 0.11, 0.18, 0.10, 0.70, 0.33, 0.41, 0.04, 0.22, 0.44, 0.89],
    # ready-built machinery lines: this tool's own screening factors, not in Peters
    "lines": [0.15, 0.05, 0.08, 0.08, 0.30, 0.05, 0.15, 0.08, 0.08, 0.02, 0.04, 0.12, 0.35],
}
# order: installation, instrumentation, piping, electrical, buildings, yard, service facilities,
#        engineering, construction expenses, legal, contractor fee, contingency, working capital


def _refuse_unsupported(d: dict) -> None:
    c, s, r = d["capex"], d["spec"], d["revenue"]
    assert not c["factors"] and not c["overrides"], "custom factors not covered by this check"
    assert c["contingency_pct"] is None and c["startup_pct_fci"] == 0 and c["land_premium"] == 0
    assert c["wc_method"] == "factor_pec" and c["wc_value"] is None
    assert s["capacity_unit"].endswith("/day")
    assert r["price_escalation"] == 0 and r["cost_escalation"] == 0
    assert all(e["ref_capacity"] is None and e["cost_index_ratio"] == 1.0 for e in c["equipment"])
    assert d["tax"]["salvage_pct"] == 0 and d["tax"]["tax_holiday_years"] == 0
    assert d["tax"]["vat_recoverable_share"] == 1.0 and d["opex"]["vat_recoverable_on_opex"]


def recompute(d: dict) -> dict:
    _refuse_unsupported(d)
    cx, sp, ox, rv, tx, fn = d["capex"], d["spec"], d["opex"], d["revenue"], d["tax"], d["financing"]
    fx = d["fx_rates"]
    (inst, instr, pip, elec, bld, yard, serv, eng, cons, legal, fee, cont, wcf) = TABLE_6_9[cx["factor_preset"]]

    # ---- capital
    pec = sum(e["cost"] * e["quantity"] * fx[e["currency"]] for e in cx["equipment"])
    pec_dutiable = sum(e["cost"] * e["quantity"] * fx[e["currency"]] for e in cx["equipment"]
                       if e["imported"] and not e["duty_exempt"])
    direct = pec * (1 + inst + instr + pip + elec + bld + yard + serv) + cx["location_infrastructure"]
    indirect = pec * (eng + cons + legal + fee)
    contingency = cont * pec
    duty = tx["customs_duty_rate"] * pec_dutiable
    fci = direct + indirect + contingency + duty
    vat = tx["vat_rate"] * cx["vat_applicable_share"] * fci          # fully recoverable: timing only
    wc = wcf * pec
    tci = fci + wc

    # ---- production
    N, c = sp["lifetime_years"], sp["construction_years"]
    nameplate = sp["capacity_value"] * sp["days_per_year"]
    util = [sp["ramp_up"][t] if t < len(sp["ramp_up"]) else sp["utilization"] for t in range(N)]
    actual = np.array([nameplate * u for u in util])
    saleable = actual * sp["saleable_yield"]

    # ---- revenue and operating cost
    revenue = saleable * rv["price"] + actual * sum(b["yield_per_unit"] * b["price"] for b in rv["byproducts"])
    var = np.zeros(N)
    for m in ox["materials"]:
        duty_mult = 1 + (tx["customs_duty_rate"] if m["imported"] and not m["duty_exempt"] else 0)
        var += m["specific_consumption"] * actual * m["price"] * duty_mult
    var += ox["logistics_per_unit"] * saleable + ox["variable_pct_revenue"] * revenue
    labour = sum(s["headcount"] * s["monthly_salary"] * s["months_per_year"] * (1 + s["on_cost_pct"])
                 for s in ox["staff"])
    maint = ox["maintenance_pct_fci"] * fci
    fixed = (labour + maint + ox["insurance_pct_fci"] * fci + ox["land_area_m2"] * ox["land_rent_omr_m2_yr"]
             + ox["overhead_pct_labour_maint"] * (labour + maint) + ox["logistics_fixed"]
             + sum(x["annual_cost"] for x in ox["other_fixed"]))
    opex = var + fixed

    # ---- tax depreciation: buildings straight line, plant declining balance, remainder written off in year N
    bld_base = (fci - duty) * (pec * bld) / direct
    plant_base = fci - bld_base
    dep = np.zeros(N)
    b_left, p_book = bld_base, plant_base
    for t in range(N):
        db = min(bld_base / tx["dep_life_buildings"], b_left)
        dp = tx["dep_rate_plant"] * p_book
        b_left -= db
        p_book -= dp
        dep[t] = db + dp
    dep[-1] += b_left + p_book                               # salvage 0: book value written off
    ebit = revenue - opex - dep

    # ---- unlevered tax with FIFO loss carry-forward that expires after k years
    k = tx["loss_carryforward_years"]
    pool: list[list[float]] = []                             # [year incurred, amount]
    tax = np.zeros(N)
    for t in range(N):
        pool = [x for x in pool if t - x[0] <= k]
        if ebit[t] < 0:
            pool.append([t, -ebit[t]])
            continue
        taxable = ebit[t]
        for x in pool:
            use = min(x[1], taxable)
            x[1] -= use
            taxable -= use
        tax[t] = tx["cit_rate"] * taxable

    # ---- project cash flow on the EOY timeline: index k = EOY k
    #      EOY 0 project start, construction year k pays at EOY k, start-up at EOY c,
    #      operating year j at EOY c + j
    L = c + N + 1
    cf = np.zeros(L)
    prof = cx["construction_profile"]
    for k in range(1, c + 1):
        cf[k] -= prof[k - 1] * fci + prof[k - 1] * vat
        cf[min(k + tx["vat_refund_lag_years"], L - 1)] += prof[k - 1] * vat
    wc_req = wc * actual / actual[min(len(sp["ramp_up"]), N - 1)]
    cf[c] -= wc_req[0]
    for t in range(1, N):
        cf[c + t] -= wc_req[t] - wc_req[t - 1]
    cf[L - 1] += wc_req[-1]
    cf[c + 1:] += revenue - opex - tax

    r = fn["discount_rate"]
    npv = npf.npv(r, cf)                                     # numpy-financial: first value at t = 0
    irr = npf.irr(cf)
    cum = np.cumsum(cf)
    i = c + 1 + int(np.argmax(cum[c + 1:] >= 0))            # first operating EOY with cum ≥ 0
    payback = (i - c - 1) + (-cum[i - 1] / cf[i]) if cum[-1] >= 0 else None   # years after start-up
    steady = min(len(sp["ramp_up"]), N - 1)
    return {"pec": pec, "fci": fci, "tci": tci, "revenue": revenue[steady], "opex_total": opex[steady],
            "npv": npv, "irr": irr, "payback": payback}


def engine_values(path: Path) -> dict:
    from ofa.engine.cashflow import evaluate        # imported only to compare, after the recalculation
    from ofa.storage.projects import load
    res = evaluate(load(path), compute_msp=False)
    return {"pec": res.capex.pec, "fci": res.value("fci"), "tci": res.value("tci"),
            "revenue": res.value("revenue"), "opex_total": res.value("opex_total"),
            "npv": res.value("npv"), "irr": res.value("irr"), "payback": res.value("payback")}


def compare() -> list[dict]:
    rows = []
    for path in CASES:
        d = json.loads(path.read_text(encoding="utf-8"))
        ind, eng = recompute(d), engine_values(path)
        for k in ind:
            a, b = ind[k], eng[k]
            rows.append({"case": d["meta"]["name"], "quantity": k, "independent": a, "engine": b,
                         "rel_diff": abs(a - b) / max(abs(b), 1e-12)})
    return rows


if __name__ == "__main__":
    for r in compare():
        print(f"{r['case'][:28]:28s} {r['quantity']:11s} {r['independent']:>18,.4f} {r['engine']:>18,.4f} "
              f"{r['rel_diff']:.2e}")
