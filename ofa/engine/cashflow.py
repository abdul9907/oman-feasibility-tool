"""Year-by-year cash-flow model and the single public entry point :func:`evaluate`.

Timeline: construction years t = −(c−1)..0, operating years t = 1..N.

Accounting (levered P&L, used for net profit and ROI)
    EBITDA = revenue − operating costs (cash)
    EBIT   = EBITDA − depreciation (+ salvage gain in year N)
    EBT    = EBIT − interest
    Net profit = EBT − corporate tax (holiday and loss carry-forward applied)

Project cash flow (unlevered, free cash flow to the firm)  -> NPV, IRR, paybacks, MSP
    CF_t = revenue − opex − tax on EBIT − fixed-capital spend − ΔWC
           − recoverable VAT paid + VAT refunded + salvage

Equity cash flow (levered, free cash flow to equity)  -> equity NPV and IRR
    CFE_t = CF_t + (tax on EBIT − tax on EBT) − interest − principal + debt drawn
            − interest during construction
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from ..models import InputError, Project
from ..units import OperatingSchedule, UnitError, rate_to_annual
from .capex import CapexResult, compute_capex, working_capital
from .financing import loan_schedule
from .indicators import IRRResult, discount_factors, irr, npv, payback
from .operations import FIXED_ORDER, VARIABLE_ORDER, operating_year, utilization_for_year
from .tax import corporate_tax, depreciation_schedule
from .validation import validate


@dataclass
class Indicator:
    key: str
    name: str
    value: Optional[float]
    unit: str
    formula: str
    method: str
    inputs: dict = field(default_factory=dict)
    interpretation: str = ""


@dataclass
class Results:
    project_name: str
    base_unit: str
    nameplate_annual: float
    steady_year: int
    capex: CapexResult
    table: pd.DataFrame                    # one row per year (construction + operation)
    opex_breakdown: dict[str, float]       # steady-state year, by category
    variable_breakdown: dict[str, float]
    fixed_breakdown: dict[str, float]
    unit_cost: dict[str, float]            # OMR per saleable base unit, by component
    indicators: dict[str, Indicator]
    irr_project: IRRResult
    irr_equity: Optional[IRRResult]
    warnings: list[str] = field(default_factory=list)

    def value(self, key: str) -> Optional[float]:
        ind = self.indicators.get(key)
        return None if ind is None else ind.value

    def summary(self) -> dict[str, Optional[float]]:
        return {k: i.value for k, i in self.indicators.items()}


# ----------------------------------------------------------------------------------------------
def _profile(project: Project) -> list[float]:
    c = project.spec.construction_years
    prof = list(project.capex.construction_profile or [])
    if len(prof) != c or sum(prof) <= 0:
        prof = [1.0 / c] * c
    s = sum(prof)
    return [x / s for x in prof]


def _core(p: Project, price: Optional[float]) -> dict:
    spec, tx, fin = p.spec, p.tax, p.financing
    sched = OperatingSchedule(spec.hours_per_day, spec.days_per_year)
    try:
        nameplate, base_unit = rate_to_annual(spec.capacity_value, spec.capacity_unit, sched)
    except UnitError as exc:
        raise InputError(str(exc)) from exc
    capex = compute_capex(p, nameplate)
    N, c = spec.lifetime_years, spec.construction_years
    prof = _profile(p)
    price_used = 0.0 if price is None else price

    util = np.array([utilization_for_year(p, t) for t in range(1, N + 1)])
    actual = nameplate * util
    saleable = actual * spec.saleable_yield
    esc_p = (1 + p.revenue.price_escalation) ** np.arange(N)
    esc_c = (1 + p.revenue.cost_escalation) ** np.arange(N)
    ops = [operating_year(p, actual[i], saleable[i], price_used, capex.fci, esc_p[i], esc_c[i])
           for i in range(N)]
    steady = min(len(spec.ramp_up or []) + 1, N)          # 1-based
    s_ops = ops[steady - 1]

    wc_base = working_capital(p, capex, s_ops["opex_total"])
    capex.finalize(wc_base)
    if p.capex.wc_method == "months_cash_opex":
        wc_req = np.array([p.capex.wc_value / 12.0 * o["opex_total"] for o in ops])
    else:
        ref = actual[steady - 1]
        wc_req = wc_base * (actual / ref if ref > 0 else np.ones(N))

    L = c + N
    years = np.arange(-(c - 1), N + 1)
    op = slice(c, L)
    capex_out = np.zeros(L)
    capex_out[:c] = np.array(prof) * capex.fixed_capital
    vat_paid = np.zeros(L)
    vat_refund = np.zeros(L)
    if tx.model_vat_timing and capex.vat_recoverable > 0:
        for i in range(c):
            amt = prof[i] * capex.vat_recoverable
            vat_paid[i] += amt
            vat_refund[min(i + tx.vat_refund_lag_years, L - 1)] += amt
    wc_flow = np.zeros(L)
    wc_flow[c - 1] = wc_req[0]
    for t in range(1, N):
        wc_flow[c + t - 1] = wc_req[t] - wc_req[t - 1]
    wc_flow[L - 1] += -wc_req[N - 1]

    dep_plant = depreciation_schedule(capex.plant_base, tx.dep_method_plant, N,
                                      tx.dep_life_plant, tx.dep_rate_plant)
    dep_bld = depreciation_schedule(capex.buildings_base, tx.dep_method_buildings, N,
                                    tx.dep_life_buildings, tx.dep_rate_buildings)
    dep = dep_plant + dep_bld
    book_end = capex.depreciable_base - dep.sum()
    salvage = tx.salvage_pct * capex.depreciable_base
    salvage_gain = salvage - book_end

    # financing
    D = fin.debt_share * capex.tci
    draws = np.zeros(L)
    draws[:c] = np.array(prof) * D
    idc = np.zeros(L)
    bal = 0.0
    for i in range(c):
        idc[i] = fin.interest_rate * bal
        bal += draws[i]
    loan = loan_schedule(D, fin.interest_rate, fin.tenor_years, fin.grace_years, N,
                         fin.repayment)

    revenue = np.array([o["revenue"] for o in ops])
    opex = np.array([o["opex_total"] for o in ops])
    ebitda = revenue - opex
    ebit = ebitda - dep
    ebit[-1] += salvage_gain
    ebt = ebit - loan["interest"]
    cit = tx.cit_rate or 0.0
    tax_lev, taxable_lev = corporate_tax(ebt, cit, tx.tax_holiday_years,
                                         tx.loss_carryforward_years, tx.losses_cf_from_holiday)
    tax_unlev, _ = corporate_tax(ebit, cit, tx.tax_holiday_years, tx.loss_carryforward_years,
                                 tx.losses_cf_from_holiday)
    net_profit = ebt - tax_lev

    def full(x):
        z = np.zeros(L)
        z[op] = x
        return z

    salvage_row = np.zeros(L)
    salvage_row[-1] = salvage
    project_cf = (full(revenue) - full(opex) - full(tax_unlev) - capex_out - wc_flow
                  - vat_paid + vat_refund + salvage_row)
    equity_cf = (project_cf + full(tax_unlev) - full(tax_lev) - full(loan["interest"])
                 - full(loan["principal"]) + draws - idc)

    df = pd.DataFrame({
        "year": years,
        "phase": ["construction"] * c + ["operation"] * N,
        "utilization": full(util),
        "nameplate_production": full(np.full(N, nameplate)),
        "actual_production": full(actual),
        "saleable_production": full(saleable),
        "revenue_main": full([o["revenue_main"] for o in ops]),
        "revenue_byproducts": full([o["revenue_byproducts"] for o in ops]),
        "revenue": full(revenue),
        "variable_opex": full([o["variable_total"] for o in ops]),
        "fixed_opex": full([o["fixed_total"] for o in ops]),
        "opex": full(opex),
        "ebitda": full(ebitda),
        "depreciation": full(dep),
        "salvage_gain": full(np.r_[np.zeros(N - 1), salvage_gain]),
        "ebit": full(ebit),
        "interest": full(loan["interest"]),
        "ebt": full(ebt),
        "taxable_income": full(taxable_lev),
        "corporate_tax": full(tax_lev),
        "net_profit": full(net_profit),
        "fixed_capital_spend": capex_out,
        "vat_paid_recoverable": vat_paid,
        "vat_refund": vat_refund,
        "working_capital_change": wc_flow,
        "salvage_value": salvage_row,
        "tax_unlevered": full(tax_unlev),
        "project_cash_flow": project_cf,
        "debt_drawdown": draws,
        "interest_during_construction": idc,
        "principal_repayment": full(loan["principal"]),
        "debt_balance_end": np.r_[np.cumsum(draws[:c]), loan["closing"]],
        "equity_cash_flow": equity_cf,
    })
    for cat in VARIABLE_ORDER:
        df["var: " + cat] = full([o["variable"][cat] for o in ops])
    for cat in FIXED_ORDER:
        df["fix: " + cat] = full([o["fixed"][cat] for o in ops])
    return {"df": df, "capex": capex, "nameplate": nameplate, "base_unit": base_unit,
            "steady": steady, "ops": ops, "years": years, "project_cf": project_cf,
            "equity_cf": equity_cf, "dep": dep, "interest": loan["interest"]}


def project_npv_at_price(p: Project, price: float) -> float:
    core = _core(p, price)
    return npv(p.financing.discount_rate, core["project_cf"], core["years"])


def minimum_selling_price(p: Project) -> tuple[Optional[float], str]:
    """Main-product price giving project NPV = 0 at the project discount rate."""
    f = lambda x: project_npv_at_price(p, x)  # noqa: E731
    f0 = f(0.0)
    if f0 >= 0:
        return 0.0, "By-product revenue alone gives NPV ≥ 0; MSP is zero or negative"
    hi = 1.0
    for _ in range(80):
        if f(hi) > 0:
            break
        hi *= 2.0
    else:
        return None, "No price up to the search limit gives NPV ≥ 0 (no saleable output?)"
    return float(brentq(f, 0.0, hi, xtol=1e-9, rtol=1e-12, maxiter=300)), ""


# ----------------------------------------------------------------------------------------------
def _fmt_pct(x):
    return "n/a" if x is None else f"{x:.2%}"


def evaluate(project: Project, compute_msp: bool = True) -> Results:
    """Run the full deterministic assessment. Raises InputError if inputs are invalid."""
    errors, warnings = validate(project)
    if errors:
        raise InputError("; ".join(errors))
    p = project
    price = p.revenue.price
    core = _core(p, price)
    df, capex = core["df"], core["capex"]
    r = p.financing.discount_rate
    years = core["years"]
    s = core["steady"]
    srow = df[df.year == s].iloc[0]
    oprows = df[df.phase == "operation"]
    sops = core["ops"][s - 1]
    unit = core["base_unit"]
    has_price = price is not None
    saleable_s = srow.saleable_production

    # --- unit cost (steady state) -------------------------------------------------------
    unit_cost = {}
    if saleable_s > 0:
        for k, v in {**sops["variable"], **sops["fixed"]}.items():
            if v:
                unit_cost[k] = v / saleable_s
        unit_cost["Depreciation"] = srow.depreciation / saleable_s
        unit_cost["Interest"] = srow.interest / saleable_s
    cash_cost = srow.opex / saleable_s if saleable_s > 0 else None
    prod_cost = (srow.opex + srow.depreciation) / saleable_s if saleable_s > 0 else None
    total_cost = (srow.opex + srow.depreciation + srow.interest) / saleable_s \
        if saleable_s > 0 else None

    # --- DCF -------------------------------------------------------------------------------
    pcf = df.project_cash_flow.values
    npv_p = npv(r, pcf, years) if has_price else None
    irr_p = irr(pcf, years) if has_price else IRRResult(None, [], "none", "No selling price")
    df["discount_factor"] = discount_factors(r, years)
    df["discounted_project_cf"] = pcf * df.discount_factor
    df["cumulative_project_cf"] = np.cumsum(pcf)
    df["cumulative_discounted_project_cf"] = np.cumsum(df.discounted_project_cf)
    pb = payback(pcf, years) if has_price else None
    dpb = payback(df.discounted_project_cf.values, years) if has_price else None
    ke = p.financing.cost_of_equity
    ecf = df.equity_cash_flow.values
    df["cumulative_equity_cf"] = np.cumsum(ecf)
    npv_e = npv(ke, ecf, years) if (has_price and ke is not None) else None
    irr_e = irr(ecf, years) if has_price else None

    avg_np = float(oprows.net_profit.mean())
    roi = avg_np / capex.tci if (has_price and capex.tci > 0) else None

    msp, msp_note = (minimum_selling_price(p) if compute_msp else (None, "not computed"))
    if msp_note:
        warnings.append("MSP: " + msp_note)

    # --- break-even (steady state, linear cost model) -------------------------------------
    F_acc = srow.fixed_opex + srow.depreciation
    F_cash = srow.fixed_opex
    be_q = be_frac = be_cash_frac = None
    if has_price and saleable_s > 0:
        p_eff = srow.revenue / saleable_s
        v = srow.variable_opex / saleable_s
        margin = p_eff - v
        if margin > 0:
            be_q = F_acc / margin
            cap_saleable = core["nameplate"] * p.spec.saleable_yield
            be_frac = be_q / cap_saleable
            be_cash_frac = (F_cash / margin) / cap_saleable
        else:
            warnings.append("Break-even not achievable: unit revenue ≤ unit variable cost")

    sy = f"steady-state year {s}"
    I = {}

    def add(key, name, value, unit_, formula, method, inputs, interp):
        I[key] = Indicator(key, name, None if value is None else float(value), unit_, formula,
                           method, inputs, interp)

    c = capex
    add("tci", "Total capital investment (TCI)", c.tci, "OMR",
        "TCI = FCI + non-recoverable VAT + land premium + working capital",
        "Factored estimate on delivered equipment cost; recoverable VAT excluded (timing only)",
        {"PEC": c.pec, "FCI (ex-VAT)": c.fci, "Non-recoverable VAT": c.vat_non_recoverable,
         "Land premium": c.land_premium, "Working capital": c.working_capital},
        "Total money committed before the plant reaches steady operation.")
    add("fci", "Fixed capital investment (FCI)", c.fci, "OMR",
        "FCI = direct + indirect + contingency + customs duty + start-up", "See CAPEX breakdown",
        {"Direct": c.direct, "Indirect": c.indirect, "Contingency": c.contingency,
         "Customs duty": c.customs_duty, "Start-up": c.startup}, "")
    add("revenue", "Annual revenue", srow.revenue if has_price else None, "OMR/year",
        "Saleable production × price + Σ by-product output × price", sy,
        {"Saleable production": saleable_s, "Price": price}, "Excludes output VAT (pass-through).")
    add("opex_fixed", "Annual fixed operating cost", srow.fixed_opex, "OMR/year",
        "Σ fixed cost categories", sy, sops["fixed"], "Costs incurred regardless of output.")
    add("opex_variable", "Annual variable operating cost", srow.variable_opex, "OMR/year",
        "Σ consumption × unit price", sy, sops["variable"], "Costs proportional to output.")
    add("opex_total", "Annual operating cost", srow.opex, "OMR/year",
        "Fixed + variable operating costs (cash, excl. depreciation and interest)", sy, {}, "")
    add("net_profit", "Annual net profit", srow.net_profit if has_price else None, "OMR/year",
        "(Revenue − OPEX − depreciation − interest) − corporate tax", sy,
        {"EBITDA": srow.ebitda, "Depreciation": srow.depreciation, "Interest": srow.interest,
         "Tax": srow.corporate_tax}, "Accounting (levered) profit after tax.")
    add("avg_net_profit", "Average annual net profit", avg_np if has_price else None, "OMR/year",
        "Σ net profit / N", "Over all operating years", {}, "")
    add("unit_cash_cost", "Unit cash production cost", cash_cost, f"OMR/{unit}",
        "Annual OPEX / saleable production", sy, {}, "")
    add("unit_cost", "Unit production cost", prod_cost, f"OMR/{unit}",
        "(Annual OPEX + depreciation) / saleable production", sy, unit_cost,
        "Full production cost per unit sold, before financing and tax.")
    add("unit_total_cost", "Unit total cost incl. financing", total_cost, f"OMR/{unit}",
        "(OPEX + depreciation + interest) / saleable production", sy, {}, "")
    add("msp", "Minimum selling price (MSP)", msp, f"OMR/{unit}",
        "Price P* such that project NPV(P*) = 0 at the project discount rate",
        "Brent root-finding on the full cash-flow model (by-products, taxes, WC held as entered)",
        {"Discount rate": r, "Lifetime": p.spec.lifetime_years},
        "Lowest price that recovers all costs, taxes and the required return on capital.")
    add("npv", "Net present value (project)", npv_p, "OMR",
        "NPV = Σ CF_t / (1 + r)^t, t from construction to year N", f"Unlevered project cash flow, "
        f"r = {_fmt_pct(r)}, valued at start of operation", {"r": r},
        "" if npv_p is None else ("Positive: the project earns more than the required return."
                                  if npv_p > 0 else "Negative: the project does not earn the "
                                  "required return at these assumptions."))
    add("irr", "Internal rate of return (project)", irr_p.value, "fraction",
        "r* such that Σ CF_t / (1 + r*)^t = 0", "Grid bracketing + Brent's method; "
        + (irr_p.message or irr_p.status), {"roots": irr_p.roots},
        "" if irr_p.value is None else ("Above the discount rate: acceptable." if irr_p.value > r
                                        else "Below the discount rate: not acceptable."))
    add("npv_equity", "Net present value (equity)", npv_e, "OMR",
        "Σ CFE_t / (1 + k_e)^t", f"Levered equity cash flow, k_e = {_fmt_pct(ke)}", {}, "")
    add("irr_equity", "Internal rate of return (equity)",
        None if irr_e is None else irr_e.value, "fraction", "r* such that Σ CFE_t/(1+r*)^t = 0",
        "" if irr_e is None else (irr_e.message or irr_e.status), {}, "")
    add("roi", "Return on investment (ROI)", roi, "fraction/year",
        "ROI = average annual net profit / TCI", "Net profit after interest and tax",
        {"Average net profit": avg_np, "TCI": c.tci}, "")
    add("payback", "Simple payback period", pb, "years from start-up",
        "Years until cumulative undiscounted project CF ≥ 0", "Linear interpolation", {},
        "" if has_price and pb is None else "")
    add("discounted_payback", "Discounted payback period", dpb, "years from start-up",
        "Years until cumulative discounted project CF ≥ 0", "Linear interpolation", {}, "")
    add("breakeven_fraction", "Break-even production capacity", be_frac,
        "fraction of nameplate",
        "Q_BE = (fixed OPEX + depreciation) / (unit revenue − unit variable cost)",
        sy + "; linear cost-volume-profit model, price and unit costs constant",
        {"Fixed costs incl. depreciation": F_acc, "Q_BE (saleable)": be_q}, "")
    add("breakeven_quantity", "Break-even production", be_q, f"{unit}/year (saleable)",
        "Q_BE as above", sy, {}, "")
    add("cash_breakeven_fraction", "Cash break-even capacity", be_cash_frac,
        "fraction of nameplate", "Q = fixed OPEX / (unit revenue − unit variable cost)", sy, {},
        "")

    if price is None:
        warnings.append("Selling price not given: revenue-based indicators are not shown; the "
                        "MSP tells you the price the product must fetch.")
    return Results(project_name=p.meta.name, base_unit=unit, nameplate_annual=core["nameplate"],
                   steady_year=s, capex=capex, table=df, opex_breakdown={**sops["variable"],
                                                                         **sops["fixed"]},
                   variable_breakdown=sops["variable"], fixed_breakdown=sops["fixed"],
                   unit_cost=unit_cost, indicators=I, irr_project=irr_p, irr_equity=irr_e,
                   warnings=warnings)
