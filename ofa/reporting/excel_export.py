"""Excel workbook with inputs, assumptions, calculations and an in-sheet NPV cross-check."""
from __future__ import annotations

import io
import json

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .bundle import ReportBundle
from .cashflow_statement import statement

HDR = PatternFill("solid", fgColor="0F5C6E")


def _flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict) and k not in ("provenance", "notes", "user_values", "incentives_claimed",
                                             "fx_rates", "factors", "overrides"):
            out.update(_flatten(v, key))
        elif isinstance(v, (list, dict)):
            out[key] = json.dumps(v)
        else:
            out[key] = v
    return out


def _sheet(wb, title, df: pd.DataFrame):
    ws = wb.create_sheet(title[:31])
    ws.append(list(df.columns))
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HDR
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(x, float) and x != x) else x for x in row])
    for i, col in enumerate(df.columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = min(45, max(12, len(str(col)) + 2))
    return ws


def build_xlsx(b: ReportBundle) -> bytes:
    p, r = b.project, b.results
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "Indicators", pd.DataFrame([{"key": k, "indicator": i.name, "value": i.value,
                                            "unit": i.unit, "formula": i.formula, "method": i.method}
                                           for k, i in r.indicators.items()]))
    _sheet(wb, "Inputs", pd.DataFrame(list(_flatten(p.to_dict()).items()), columns=["input", "value"]))
    _sheet(wb, "Provenance", pd.DataFrame(sorted(p.provenance.items()), columns=["input", "source tag"]))
    _sheet(wb, "CAPEX", pd.DataFrame(list(r.capex.categories.items()) + [("TCI", r.capex.tci)],
                                      columns=["category", "OMR"]))
    _sheet(wb, "OPEX (steady year)", pd.DataFrame(
        [(k, "variable", v) for k, v in r.variable_breakdown.items()] +
        [(k, "fixed", v) for k, v in r.fixed_breakdown.items()], columns=["category", "type", "OMR/yr"]))
    ws = _sheet(wb, "Cash flows", r.table.drop(columns=[c for c in r.table.columns if c.startswith(("var:", "fix:"))]))
    # independent in-sheet NPV check: SUMPRODUCT(CF, (1+r)^-year)
    cols = list(r.table.drop(columns=[c for c in r.table.columns if c.startswith(("var:", "fix:"))]).columns)
    n = len(r.table) + 1
    yc = get_column_letter(cols.index("year") + 1)
    cc = get_column_letter(cols.index("project_cash_flow") + 1)
    ws[f"A{n + 2}"], ws[f"B{n + 2}"] = "Discount rate", p.financing.discount_rate
    ws[f"A{n + 3}"] = "NPV recomputed by Excel"
    ws[f"B{n + 3}"] = f"=SUMPRODUCT({cc}2:{cc}{n},(1+B{n + 2})^(-{yc}2:{yc}{n}))"
    ws[f"A{n + 4}"], ws[f"B{n + 4}"] = "NPV from engine", r.value("npv")
    _sheet(wb, "Cash-flow statement (EOY)", statement(r.table).reset_index().rename(
        columns={"index": "Item (OMR; EOY 0 = project start)"}))
    _sheet(wb, "Scenarios", b.scenario_table.reset_index())
    if not b.tornado.empty:
        _sheet(wb, "Sensitivity", b.tornado)
    if b.location_table is not None:
        _sheet(wb, "Locations", b.location_table)
    _sheet(wb, "Oman data sources", pd.DataFrame(b.registry.parameters()).drop(columns=["secondary_sources"]))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
