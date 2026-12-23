"""Excel workbook: a formatted summary with charts, then every input, source and calculation, including an
in-sheet NPV cross-check."""
from __future__ import annotations

import io
import json

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.series import SeriesLabel
from openpyxl.drawing.image import Image as Picture
from openpyxl.styles import Alignment, Border, PatternFill, Side
from openpyxl.styles import Font as _Font
from openpyxl.utils import get_column_letter

from ..analysis.evidence import CLASSES, recommendation
from ..data import lpg
from .assumptions import register
from .bundle import ReportBundle
from .cashflow_statement import statement

def Font(**kw):
    return _Font(name="Calibri", **{"size": 11, **kw})


HDR = PatternFill("solid", fgColor="0F5C6E")
BAND = PatternFill("solid", fgColor="EAF2F1")
LINE = Border(bottom=Side(style="thin", color="D5E0DE"))
WRAP = Alignment(wrap_text=True, vertical="top")


def _flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict) and k not in ("provenance", "notes", "user_values", "incentives_claimed",
                                             "fx_rates", "factors", "overrides", "fuel", "research"):
            out.update(_flatten(v, key))
        elif isinstance(v, (list, dict)):
            out[key] = json.dumps(v)
        else:
            out[key] = v
    return out


def _clean(x):
    """A value Excel can hold; text that starts like a formula stays text."""
    if x is None or (isinstance(x, float) and x != x):
        return None
    if isinstance(x, (list, dict)):
        return json.dumps(x)
    if isinstance(x, str) and x[:1] in "=+-@" and len(x) > 1:
        return "'" + x
    return x


def _fmt(x, col=""):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    c = str(col).lower()
    if c in ("irr", "roi", "share", "equity irr"):
        return "0.0%"
    if c in ("year", "operating_year", "eoy"):
        return "0"
    a = abs(x)
    return "#,##0" if a >= 1000 or (isinstance(x, int) and a >= 1) else "#,##0.00" if a >= 10 else "0.0000" if a else "0"


def _sheet(wb, title, df: pd.DataFrame, widths: dict | None = None, wrap: tuple = ()):
    ws = wb.create_sheet(title[:31])
    ws.append([str(c) for c in df.columns])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HDR
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for row in df.itertuples(index=False):
        ws.append([_clean(x) for x in row])
    for i, col in enumerate(df.columns, 1):
        longest = max([len(str(col))] + [len(str(c.value)) if isinstance(c.value, str) else 12
                                         for c in ws[get_column_letter(i)][1:200]])
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(col, min(45, max(12, longest + 2)))
        for c in ws[get_column_letter(i)][1:]:
            f = _fmt(c.value, col)
            if f:
                c.number_format = f
            if col in wrap:
                c.alignment = WRAP
    ws.freeze_panes = "B2"
    if len(df):
        ws.auto_filter.ref = ws.dimensions
    return ws


def _summary(wb, b: ReportBundle):
    p, r, ev = b.project, b.results, b.evidence
    v, u = r.value, r.base_unit
    ws = wb.create_sheet("Summary")
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDEFG", (34, 20, 14, 4, 34, 20, 14)):
        ws.column_dimensions[col].width = w
    ws["A1"], ws["A2"] = p.meta.name, "Preliminary techno-economic feasibility assessment"
    ws["A1"].font, ws["A2"].font = Font(bold=True, size=18, color="0F5C6E"), Font(size=11, color="555555")
    loc = b.registry.location(p.spec.location_id) if p.spec.location_id else None
    ws["A3"] = (f"{p.meta.product} · {p.spec.capacity_value:,.6g} {p.spec.capacity_unit} · "
                f"{loc['name'] if loc else 'location not specified'} · {b.generated}")
    ws["A5"], ws["A5"].font = ev.verdict, Font(bold=True, size=11)
    ws.merge_cells("A5:G5")
    ws["A6"] = "Recommendation: " + recommendation(ev) if v("npv") is not None else ""
    ws.merge_cells("A6:G6")
    ws.row_dimensions[5].height, ws.row_dimensions[6].height = 48, 34
    ws["A5"].alignment = ws["A6"].alignment = WRAP
    left = [("Total capital investment", v("tci"), "OMR", "#,##0"), ("Annual revenue", v("revenue"), "OMR/yr", "#,##0"),
            ("Annual operating cost", v("opex_total"), "OMR/yr", "#,##0"), ("EBITDA", v("ebitda"), "OMR/yr", "#,##0"),
            ("Annual net profit", v("net_profit"), "OMR/yr", "#,##0"),
            ("Unit production cost", v("unit_cost"), f"OMR/{u}", "#,##0.00"),
            ("Minimum selling price", v("msp"), f"OMR/{u}", "#,##0.00")]
    right = [("NPV (project)", v("npv"), "OMR", "#,##0"), ("IRR (project)", v("irr"), "", "0.0%"),
             ("ROI", v("roi"), "per year", "0.0%"), ("Payback after start-up", v("payback"), "years", "0.0"),
             ("Discounted payback", v("discounted_payback"), "years", "0.0"),
             ("Break-even capacity", v("breakeven_fraction"), "of nameplate", "0.0%"),
             ("CO₂, direct and electricity", b.env["co2_t_yr"], "t/yr", "#,##0")]
    for start, rows in ((1, left), (5, right)):
        for k, h in enumerate(("Indicator", "Value", "Unit")):
            c = ws.cell(8, start + k, h)
            c.font, c.fill = Font(bold=True, color="FFFFFF"), HDR
        for i, (name, val, unit, f) in enumerate(rows, 9):
            ws.cell(i, start, name)
            c = ws.cell(i, start + 1, "n/a" if val is None else val)
            c.number_format, c.font, c.alignment = f, Font(bold=True), Alignment(horizontal="right")
            ws.cell(i, start + 2, unit)
            for k in range(3):
                ws.cell(i, start + k).border = LINE
    ws["A17"], ws["A17"].font = f"Evidence behind the costs: {ev.grade}", Font(bold=True, color="0F5C6E")
    for i, c in enumerate(CLASSES, 18):
        ws.cell(i, 1, c)
        ws.cell(i, 2, ev.shares[c]).number_format = "0%"
        ws.cell(i, 3, "of annual cost")
    ws["E17"], ws["E17"].font = "How to read this workbook", Font(bold=True, color="0F5C6E")
    for i, t in enumerate(("Values are results of the calculation engine, not live formulas.",
                           "'Cash flows' recomputes NPV with an Excel formula as a check.",
                           "'Assumptions' names the source of each key input.",
                           "Screening-level estimate (AACE Class 4 to 5)."), 18):
        ws.cell(i, 5, t)
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws


def _style_axes(ch, xt, yt, fmt="#,##0"):
    ch.x_axis.title, ch.y_axis.title = xt, yt
    ch.x_axis.delete = ch.y_axis.delete = False
    ch.y_axis.number_format = fmt
    ch.x_axis.tickLblPos = "low"
    ch.height, ch.width = 7.5, 13.2


def _picture(wb, after, b: ReportBundle):
    """The plant layout on a sheet of its own, next to the equipment list that holds the numbers."""
    data = b.plant.image()
    if not data:
        return
    ws = wb.create_sheet("Plant layout", wb.index(after) + 1)
    ws.sheet_view.showGridLines = False
    ws["A1"] = f"Preliminary plant layout: {b.plant.name}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = ("Machines are drawn at their listed size; the numbers are those of the Equipment sheet. The arrangement is indicative, "
                "not a plot plan.")
    img = Picture(io.BytesIO(data))
    k = 1050 / img.width
    img.width, img.height = 1050, round(img.height * k)
    ws.add_image(img, "A4")


def build_xlsx(b: ReportBundle) -> bytes:
    p, r = b.project, b.results
    wb = Workbook()
    wb.remove(wb.active)
    summ = _summary(wb, b)
    _sheet(wb, "Indicators", pd.DataFrame([{"key": k, "indicator": i.name, "value": i.value,
                                            "unit": i.unit, "formula": i.formula, "method": i.method}
                                           for k, i in r.indicators.items()]))
    _sheet(wb, "Inputs", pd.DataFrame(list(_flatten(p.to_dict()).items()), columns=["input", "value"]))
    areg = register(p, b.registry)
    _sheet(wb, "Assumptions", areg, widths={"Basis": 60, "Source": 36, "Link": 40}, wrap=("Basis", "Source"))
    _sheet(wb, "Provenance", pd.DataFrame(sorted(p.provenance.items()), columns=["input", "source tag"]))
    ev = b.evidence
    _sheet(wb, "Evidence", pd.DataFrame([{"Cost item": x["item"], "Annual cost (OMR/yr)": x["annual"], "Share": x["share"],
                                          "Evidence": CLASSES[x["cls"]]} for x in ev.items],
                                        columns=["Cost item", "Annual cost (OMR/yr)", "Share", "Evidence"]))
    _sheet(wb, "CAPEX", pd.DataFrame(list(r.capex.categories.items()) + [("TCI", r.capex.tci)],
                                      columns=["category", "OMR"]))
    if len(b.plant.table):
        wq = _sheet(wb, "Equipment", b.plant.table, widths={"Equipment": 40, "Source": 60, "How sized": 50}, wrap=("Source", "How sized"))
        _picture(wb, wq, b)
    opex = [(k, "variable", v) for k, v in r.variable_breakdown.items() if v] + \
           [(k, "fixed", v) for k, v in r.fixed_breakdown.items() if v]
    opex.sort(key=lambda x: -x[2])
    wo = _sheet(wb, "OPEX (steady year)", pd.DataFrame(opex, columns=["category", "type", "OMR/yr"]))
    tbl = r.table.drop(columns=[c for c in r.table.columns if c.startswith(("var:", "fix:"))])
    ws = _sheet(wb, "Cash flows", tbl)
    # independent in-sheet NPV check: SUMPRODUCT(CF, (1+r)^-year)
    cols = list(tbl.columns)
    n = len(tbl) + 1
    yc = get_column_letter(cols.index("year") + 1)
    cc = get_column_letter(cols.index("project_cash_flow") + 1)
    ws[f"A{n + 2}"], ws[f"B{n + 2}"] = "Discount rate", p.financing.discount_rate
    ws[f"A{n + 3}"] = "NPV recomputed by Excel"
    ws[f"B{n + 3}"] = f"=SUMPRODUCT({cc}2:{cc}{n},(1+B{n + 2})^(-{yc}2:{yc}{n}))"
    ws[f"A{n + 4}"], ws[f"B{n + 4}"] = "NPV from engine", r.value("npv")
    ws[f"B{n + 2}"].number_format = "0.0%"
    ws[f"B{n + 3}"].number_format = ws[f"B{n + 4}"].number_format = "#,##0"
    ws.column_dimensions["A"].width = 26
    _sheet(wb, "Cash-flow statement (EOY)", statement(r.table).reset_index().rename(
        columns={"index": "Item (OMR; EOY 0 = project start)"}))
    sc = _sheet(wb, "Scenarios", b.scenario_table.reset_index())
    if not b.tornado.empty:
        wt = _sheet(wb, "Sensitivity", b.tornado)
        tc = list(b.tornado.columns)
        ch = BarChart()
        ch.type, ch.title, ch.gapWidth = "bar", f"NPV when each input changes by ±{b.tornado_swing:.0%}", 60
        for name, label, colr in (("low_value", f"−{b.tornado_swing:.0%}", "C8873A"),
                                  ("high_value", f"+{b.tornado_swing:.0%}", "11615C")):
            ch.add_data(Reference(wt, min_col=tc.index(name) + 1, min_row=1, max_row=len(b.tornado) + 1), titles_from_data=True)
            ch.series[-1].tx = SeriesLabel(v=label)
            ch.series[-1].graphicalProperties.solidFill = colr
        ch.set_categories(Reference(wt, min_col=tc.index("parameter") + 1, min_row=2, max_row=len(b.tornado) + 1))
        _style_axes(ch, None, "OMR")
        ch.x_axis.scaling.orientation = "maxMin"
        ch.height, ch.width = 10, 20
        wt.add_chart(ch, f"A{len(b.tornado) + 4}")
    if b.location_table is not None:
        _sheet(wb, "Locations", b.location_table)
    if b.fuel_table is not None:
        _sheet(wb, "Fuel price", b.fuel_table)
    E = b.env
    pm = E["permit"]
    rows = [("CO₂, direct", E["co2_direct"], "t/yr"), ("CO₂, purchased electricity", E["co2_indirect"], "t/yr"),
            ("CO₂ per unit of product", E["co2_per_unit"], f"t/{E['base_unit']}"), ("Fresh water", E["water_m3"], "m³/yr"),
            ("Permit route", pm["category"], pm["authority"]), ("Why", pm["basis"], ""), ("To submit", pm["submit"], "")]
    rows += [(f"{x['pollutant']}: expected", x["value_mg_m3"], f"mg/m³, limit {x['limit_mg_m3']:,.0f}: {x['status'].lower()}")
             for x in E["air"]]
    rows += [("Not known yet", t, "") for t in E["gaps"]]
    _sheet(wb, "Environment", pd.DataFrame(rows, columns=["Item", "Value", "Unit or note"]),
           widths={"Item": 40, "Value": 60, "Unit or note": 44}, wrap=("Value", "Item"))
    _sheet(wb, "Impact register", pd.DataFrame([{
        "Phase": x["phase"], "Aspect": x["aspect"], "Likelihood": x["likelihood"], "Severity": x["severity"],
        "Score": x["score"], "Band": x["band"], "Mitigation": x["mitigation"], "Residual score": x["residual"],
        "Residual band": x["residual_band"], "Monitoring": x["monitoring"], "Why this score": x["rule"]}
        for x in E["register"]]), widths={"Mitigation": 50, "Monitoring": 45, "Why this score": 50},
        wrap=("Mitigation", "Monitoring", "Why this score", "Aspect"))
    _sheet(wb, "Oman data sources", pd.DataFrame(lpg.relevant_parameters(b.project, b.registry)).drop(columns=["secondary_sources"]))

    # charts on the summary, drawn from the sheets behind them
    lc = LineChart()
    lc.title = "Cumulative project cash flow (OMR)"
    for name, label, colr in (("cumulative_project_cf", "Cumulative", "11615C"),
                              ("cumulative_discounted_project_cf", "Cumulative, discounted", "C8873A")):
        if name in cols:
            lc.add_data(Reference(ws, min_col=cols.index(name) + 1, min_row=1, max_row=n), titles_from_data=True)
            s = lc.series[-1]
            s.tx = SeriesLabel(v=label)
            s.graphicalProperties.line.solidFill, s.graphicalProperties.line.width, s.smooth = colr, 24000, False
    lc.set_categories(Reference(ws, min_col=cols.index("year") + 1, min_row=2, max_row=n))
    _style_axes(lc, "End of year", None)
    lc.legend.position = "b"
    if lc.series:
        summ.add_chart(lc, "A24")
    bc = BarChart()
    bc.type, bc.title, bc.gapWidth, bc.legend = "bar", f"Operating cost in year {r.steady_year} (OMR/yr)", 50, None
    m = min(len(opex), 8) + 1
    bc.add_data(Reference(wo, min_col=3, min_row=1, max_row=m), titles_from_data=True)
    bc.series[0].graphicalProperties.solidFill = "11615C"
    bc.set_categories(Reference(wo, min_col=1, min_row=2, max_row=m))
    _style_axes(bc, None, None)
    bc.x_axis.scaling.orientation = "maxMin"
    summ.add_chart(bc, "E24")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
