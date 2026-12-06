"""Manufacture vs trade: compare building the plant with importing the same product and reselling it.

Like-for-like basis (stated to the user):
* same yearly saleable volume, selling price, lifetime, discount rate and income-tax rules as the
  manufacturing case, on the same end-of-year timeline (trading starts when the plant would);
* trading needs a smaller investment (warehouse, handling equipment) at the start-up EOY, inventory
  working capital, and pays the landed cost of the product instead of manufacturing it;
* landed cost = purchase price (CIF) × (1 + customs duty, if dutiable) + handling/logistics per unit;
* recoverable VAT is a pass-through in both cases and is left out.

Every number comes from the user's trading inputs and the manufacturing engine results; the
indicator functions (NPV, IRR, payback, tax) are the same ones the engine uses.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

import numpy as np
from scipy.optimize import brentq

from ..engine import Results, evaluate
from ..engine.indicators import irr, npv, payback
from ..engine.tax import corporate_tax
from ..models import Project


@dataclass
class TradingInputs:
    purchase_price: Optional[float] = None   # OMR per unit of product, CIF Oman
    dutiable: bool = True                     # customs duty on the imported product
    handling_per_unit: float = 0.0            # port, inland transport, storage, OMR/unit
    fixed_costs: float = 0.0                  # staff, warehouse rent, admin, OMR/yr
    investment: float = 0.0                   # warehouse / handling equipment, OMR
    inventory_months: float = 2.0             # stock held, months of purchase cost
    same_tax_holiday: bool = False            # manufacturing incentives usually do not apply

    @classmethod
    def from_project(cls, p: Project) -> "TradingInputs":
        return cls(**{k: v for k, v in (p.trading or {}).items() if k in cls.__dataclass_fields__})

    def to_dict(self) -> dict:
        return asdict(self)


def _cash_flows(p: Project, r: Results, ti: TradingInputs, purchase_price: float) -> dict:
    df = r.table
    c, N = p.spec.construction_years, p.spec.lifetime_years
    L = len(df)
    op = df.operating_year.values > 0
    volume = df.saleable_production.values[op]
    price = p.revenue.price or 0.0
    esc_p = (1 + p.revenue.price_escalation) ** np.arange(N)
    esc_c = (1 + p.revenue.cost_escalation) ** np.arange(N)
    duty = (p.tax.customs_duty_rate or 0.0) if ti.dutiable else 0.0
    landed = purchase_price * (1 + duty) + ti.handling_per_unit
    revenue = volume * price * esc_p
    purchases = volume * landed * esc_c
    opex = purchases + ti.fixed_costs * esc_c
    dep = np.full(N, ti.investment / N)
    ebit = revenue - opex - dep
    hol = p.tax.tax_holiday_years if ti.same_tax_holiday else 0
    tax, _ = corporate_tax(ebit, p.tax.cit_rate or 0.0, hol, p.tax.loss_carryforward_years,
                           p.tax.losses_cf_from_holiday)
    wc_req = ti.inventory_months / 12.0 * volume * purchase_price * (1 + duty) * esc_c
    cf = np.zeros(L)
    cf[c] -= ti.investment + wc_req[0]
    for t in range(1, N):
        cf[c + t] -= wc_req[t] - wc_req[t - 1]
    cf[L - 1] += wc_req[-1]
    cf[c + 1:] += revenue - opex - tax
    return {"cf": cf, "years": df.year.values, "revenue": revenue, "opex": opex, "tax": tax,
            "net_profit": ebit - tax, "landed": landed, "wc": wc_req[0]}


def compare(p: Project, ti: TradingInputs, r: Optional[Results] = None) -> dict:
    if ti.purchase_price is None or ti.purchase_price < 0:
        raise ValueError("Enter the purchase price of the imported product")
    r = r or evaluate(p)
    rate = p.financing.discount_rate
    t = _cash_flows(p, r, ti, ti.purchase_price)
    c = p.spec.construction_years
    s = r.steady_year - 1
    trade = {"Investment (OMR)": ti.investment + t["wc"],
             "Unit cost of product sold (OMR/unit)": t["landed"]
             + ti.fixed_costs / max(r.table.saleable_production[r.table.operating_year == r.steady_year].iloc[0], 1e-9),
             "Average annual net profit (OMR/yr)": float(np.mean(t["net_profit"])),
             "NPV (OMR)": npv(rate, t["cf"], t["years"]) if p.revenue.price else None,
             "IRR": irr(t["cf"], t["years"]).value if p.revenue.price else None,
             "Payback after start-up (yr)": payback(t["cf"], t["years"], c) if p.revenue.price else None}
    make = {"Investment (OMR)": r.value("tci"),
            "Unit cost of product sold (OMR/unit)": r.value("unit_cost"),
            "Average annual net profit (OMR/yr)": r.value("avg_net_profit"),
            "NPV (OMR)": r.value("npv"), "IRR": r.value("irr"),
            "Payback after start-up (yr)": r.value("payback")}
    parity = None
    if p.revenue.price and r.value("npv") is not None:
        f = lambda x: npv(rate, _cash_flows(p, r, ti, x)["cf"], t["years"]) - r.value("npv")  # noqa: E731
        hi = max(ti.purchase_price, p.revenue.price, 1.0) * 4
        if f(0.0) > 0 > f(hi):
            parity = float(brentq(f, 0.0, hi, xtol=1e-6))
    incr = r.table.project_cash_flow.values - t["cf"]
    incr_irr = irr(incr, t["years"]) if p.revenue.price else None
    verdict = None
    if make["NPV (OMR)"] is not None and trade["NPV (OMR)"] is not None:
        better = "Manufacturing" if make["NPV (OMR)"] >= trade["NPV (OMR)"] else "Trading"
        verdict = (f"{better} has the higher NPV at these inputs "
                   f"({make['NPV (OMR)']:,.0f} vs {trade['NPV (OMR)']:,.0f} OMR).")
    return {"make": make, "trade": trade, "parity_purchase_price": parity, "verdict": verdict,
            "incremental_irr": None if incr_irr is None else incr_irr.value,
            "incremental_irr_note": "" if incr_irr is None else incr_irr.message,
            "trade_cash_flow": t["cf"], "years": t["years"], "landed_cost": t["landed"],
            "steady_index": s}
