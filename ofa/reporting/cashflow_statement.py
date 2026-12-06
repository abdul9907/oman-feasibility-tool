"""Cash-flow statement on the end-of-year (EOY) timeline, split into clearly named components.

Used by the dashboard, the cash-flow diagram, the PDF report and the Excel workbook, so all of
them show the same numbers with the same year numbering. The components add up exactly to the
engine's project (unlevered) cash flow; a test checks the identity.
"""
from __future__ import annotations

import pandas as pd

# (column name in the statement, how it is derived from the engine table, kind)
COMPONENTS = [
    ("Fixed capital investment", lambda d: -d.fixed_capital_spend, "investment"),
    ("Working capital investment", lambda d: -d.working_capital_investment, "investment"),
    ("Recoverable VAT paid / refunded", lambda d: d.vat_refund - d.vat_paid_recoverable, "investment"),
    ("Operating cash flow before tax (revenue − OPEX)", lambda d: d.operating_cash_flow_pre_tax,
     "operating"),
    ("Income tax (project basis)", lambda d: -d.tax_unlevered, "tax"),
    ("Terminal: salvage (market) value", lambda d: d.salvage_value, "terminal"),
    ("Terminal: working-capital recovery", lambda d: d.working_capital_recovery, "terminal"),
]
KIND_COLOR = {"investment": "#ec4647", "operating": "#257de0", "tax": "#f2a600",
              "terminal": "#00b894"}
COMPONENT_COLOR = {
    "Fixed capital investment": "#ec4647",
    "Working capital investment": "#ee7fac",
    "Recoverable VAT paid / refunded": "#9aa5ad",
    "Operating cash flow before tax (revenue − OPEX)": "#257de0",
    "Income tax (project basis)": "#f2a600",
    "Terminal: salvage (market) value": "#00b894",
    "Terminal: working-capital recovery": "#008a17",
}


def long_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per EOY: phase, each component, depreciation memo, net, discounted, cumulative."""
    out = pd.DataFrame({"EOY": df.year.astype(int), "Operating year": df.operating_year.astype(int),
                        "Phase": df.phase})
    for name, f, _ in COMPONENTS:
        out[name] = f(df).astype(float) + 0.0          # avoid printing "-0"
    out["Depreciation (non-cash, memo)"] = df.depreciation
    out["Net project cash flow"] = df.project_cash_flow
    if "discount_factor" in df:
        out["Discount factor (P/F, r, EOY)"] = df.discount_factor
        out["Present worth at EOY 0"] = df.discounted_project_cf
        out["Cumulative cash flow"] = df.cumulative_project_cf
        out["Cumulative present worth"] = df.cumulative_discounted_project_cf
    return out


def statement(df: pd.DataFrame) -> pd.DataFrame:
    """Textbook layout: items as rows, EOY 0..n as columns."""
    t = long_table(df).drop(columns=["Operating year", "Phase"]).set_index("EOY").T
    t.columns = [f"EOY {c}" for c in t.columns]
    return t


def phase_spans(df: pd.DataFrame) -> list[tuple[str, int, int]]:
    """Consecutive EOY ranges with the same phase label: [(phase, first EOY, last EOY)]."""
    spans: list[tuple[str, int, int]] = []
    for eoy, ph in zip(df.year.astype(int), df.phase):
        if spans and spans[-1][0] == ph:
            spans[-1] = (ph, spans[-1][1], eoy)
        else:
            spans.append((ph, eoy, eoy))
    return spans
