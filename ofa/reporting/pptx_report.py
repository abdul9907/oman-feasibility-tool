"""PowerPoint version of the report: 16:9 slides with native, editable tables and charts.

Reads the same ``ReportBundle`` as the PDF and the Excel workbook, so the three files always agree.
"""
from __future__ import annotations

import io

from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from .. import APP_NAME
from ..ai.drafter import process_for
from ..analysis.evidence import CLASSES, recommendation
from . import bfd
from .assumptions import register
from .bundle import ReportBundle

INK, TEAL, AMBER, GREY = (RGBColor.from_string(x) for x in ("17322F", "11615C", "C8873A", "5B6F6C"))
PALE, WHITE, LINE = (RGBColor.from_string(x) for x in ("EAF2F1", "FFFFFF", "D5E0DE"))
FONT = "Calibri"
LEFT, WIDTH = 0.6, 12.13
MILLION = "#,##0.0,,"


def _omr(x, unit="OMR"):
    if x is None:
        return "n/a"
    return f"{x / 1e6:,.2f} M {unit}" if abs(x) >= 1e6 else f"{x:,.0f} {unit}"


def _pct(x):
    return "n/a" if x is None else f"{x * 100:.1f} %"


def _yr(x):
    return "Not recovered" if x is None else f"{x:.1f} years"


def _short(t, n):
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0] + "…"


class Deck:
    def __init__(self, footer: str):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(13.333), Inches(7.5)
        self.footer = footer
        self.n = 0

    def text(self, s, x, y, w, h, paras, size=16, color=INK, bold=False, align=None, anchor=None, bullet=False):
        tf = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        self._fill(tf, paras, size, color, bold, align, bullet)
        if anchor:
            tf.vertical_anchor = anchor
        return tf

    @staticmethod
    def _fill(tf, paras, size, color, bold=False, align=None, bullet=False):
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, t in enumerate([paras] if isinstance(paras, str) else paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if bullet:
                pr = p._p.get_or_add_pPr()
                pr.set("marL", "228600")
                pr.set("indent", "-228600")
                el = pr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}buChar", {"char": "•"})
                pr.append(el)
                p.space_after = Pt(8)
            r = p.add_run()
            r.text = str(t)
            r.font.size, r.font.color.rgb, r.font.bold, r.font.name = Pt(size), color, bold, FONT
            if align:
                p.alignment = align

    def slide(self, title: str):
        """A titled slide. The title is a real title placeholder, so outline view and screen readers see it."""
        s = self.prs.slides.add_slide(self.prs.slide_layouts[5])
        self.n += 1
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(LEFT), Inches(0.4), Inches(WIDTH), Inches(0.95)
        t.text_frame.text = ""
        self._fill(t.text_frame, title, 26, TEAL, True, PP_ALIGN.LEFT)
        t.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        self.text(s, LEFT, 7.02, 11, 0.3, self.footer, 10, GREY)
        self.text(s, 12.03, 7.02, 0.7, 0.3, str(self.n + 1), 10, GREY, align=PP_ALIGN.RIGHT)
        return s

    def table(self, s, rows, x, y, w, widths, size=12, row_h=0.34, first_left=1):
        shp = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(row_h * len(rows)))
        tb = shp.table
        tot = sum(widths)
        for j, k in enumerate(widths):
            tb.columns[j].width = Inches(w * k / tot)
        for i, row in enumerate(rows):
            tb.rows[i].height = Inches(row_h)
            for j, v in enumerate(row):
                c = tb.cell(i, j)
                c.margin_top = c.margin_bottom = Inches(0.03)
                c.margin_left = c.margin_right = Inches(0.08)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                c.fill.solid()
                c.fill.fore_color.rgb = TEAL if i == 0 else (PALE if i % 2 == 0 else WHITE)
                tf = c.text_frame
                tf.word_wrap = True
                r = tf.paragraphs[0].add_run()
                r.text = "n/a" if v is None else str(v)
                r.font.size, r.font.name, r.font.bold = Pt(size), FONT, i == 0
                r.font.color.rgb = WHITE if i == 0 else INK
                if j >= first_left:
                    tf.paragraphs[0].alignment = PP_ALIGN.RIGHT
        return tb

    def chart(self, s, kind, cats, series, x, y, w, h, colors, legend=True, fmt="#,##0", gap=60, overlap=None,
              low_labels=True, reverse=False):
        cd = CategoryChartData()
        cd.categories = cats
        for name, vals in series:
            cd.add_series(name, vals)
        ch = s.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
        ch.has_title = False
        ch.font.size, ch.font.name, ch.font.color.rgb = Pt(12), FONT, INK
        ch.has_legend = legend
        if legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
        va, ca = ch.value_axis, ch.category_axis
        va.tick_labels.number_format, va.tick_labels.number_format_is_linked = fmt, False
        va.major_gridlines.format.line.color.rgb = LINE
        va.format.line.fill.background()
        ca.format.line.color.rgb = GREY
        ca.has_major_gridlines = False
        if low_labels:
            ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
        if reverse:
            ca.reverse_order = True
            va.tick_label_position = XL_TICK_LABEL_POSITION.HIGH
        line = kind == XL_CHART_TYPE.LINE
        if not line:
            ch.plots[0].gap_width = gap
            if overlap is not None:
                ch.plots[0].overlap = overlap
        for sr, col in zip(ch.plots[0].series, colors):
            if line:
                sr.smooth = False
                sr.format.line.color.rgb, sr.format.line.width = col, Pt(2.5)
            else:
                sr.format.fill.solid()
                sr.format.fill.fore_color.rgb = col
                sr.invert_if_negative = False
        return ch


def build_pptx(b: ReportBundle) -> bytes:
    p, r, ev, E = b.project, b.results, b.evidence, b.env
    v, u, df = r.value, r.base_unit, r.table
    loc = b.registry.location(p.spec.location_id) if p.spec.location_id else None
    place = loc["name"] if loc else "Location not specified"
    d = Deck(f"{_short(p.meta.name, 70)} · screening-level estimate (AACE Class 4 to 5) · {APP_NAME}")
    d.prs.core_properties.title, d.prs.core_properties.author = f"Feasibility assessment: {p.meta.name}", APP_NAME

    # 1 cover
    s = d.prs.slides.add_slide(d.prs.slide_layouts[5])
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = TEAL
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(0.9), Inches(2.0), Inches(11.5), Inches(1.7)
    t.text_frame.text = ""
    d._fill(t.text_frame, _short(p.meta.name, 110), 38, WHITE, True, PP_ALIGN.LEFT)
    t.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
    d.text(s, 0.9, 3.95, 11.5, 0.5, "Preliminary techno-economic feasibility assessment", 20, WHITE)
    d.text(s, 0.9, 4.5, 11.5, 0.9, [f"{p.meta.product} · {p.spec.capacity_value:,.6g} {p.spec.capacity_unit}",
                                     f"{place}, Oman · {b.generated}"], 16, PALE)
    s.notes_slide.notes_text_frame.text = ("Figures come from the tool's calculation engine and match the PDF report and "
                                           "Excel workbook generated at the same time.")

    # 2 result
    npv = v("npv")
    head = (f"The product must sell for at least {v('msp'):,.2f} OMR/{u}" if npv is None and v("msp") is not None else
            "Result: no verdict until the placeholder costs are replaced" if ev.positive is None else
            f"Result: NPV of {_omr(npv)} at a {p.financing.discount_rate:.0%} discount rate")
    s = d.slide(head)
    cards = [("NPV (project)", _omr(npv)), ("IRR (project)", _pct(v("irr"))), ("Payback after start-up", "n/a" if npv is None else _yr(v("payback"))),
             ("Total capital investment", _omr(v("tci"))), ("Annual operating cost", _omr(v("opex_total"), "OMR/yr")),
             ("Annual net profit", _omr(v("net_profit"), "OMR/yr")),
             ("Minimum selling price", "n/a" if v("msp") is None else f"{v('msp'):,.2f} OMR/{u}"),
             ("Unit production cost", "n/a" if v("unit_cost") is None else f"{v('unit_cost'):,.2f} OMR/{u}")]
    cw = (WIDTH - 0.6) / 4
    for i, (k, val) in enumerate(cards):
        x, y = LEFT + (i % 4) * (cw + 0.2), 1.6 + (i // 4) * 1.5
        box = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(cw), Inches(1.3))
        box.fill.solid()
        box.fill.fore_color.rgb = PALE
        box.line.fill.background()
        box.shadow.inherit = False
        d.text(s, x + 0.18, y + 0.16, cw - 0.36, 0.3, k, 13, GREY)
        d.text(s, x + 0.18, y + 0.55, cw - 0.36, 0.6, val, 21, TEAL, True)
    d.text(s, LEFT, 4.8, WIDTH, 2, [ev.verdict] + ([recommendation(ev)] if npv is not None else []), 16, bullet=True)

    # 3 project and process
    s = d.slide("Project and process")
    sp = p.spec
    row = df[df.operating_year == r.steady_year].iloc[0]
    d.table(s, [["Item", "Value"], ["Industry", p.meta.industry], ["Product", p.meta.product],
                ["Capacity", f"{sp.capacity_value:,.6g} {sp.capacity_unit}"],
                ["Schedule", f"{sp.hours_per_day:g} h/day, {sp.days_per_year:g} days/yr"],
                ["Saleable output", f"{row.saleable_production:,.0f} {u}/yr"],
                ["Construction and life", f"{sp.construction_years} + {sp.lifetime_years} years"],
                ["Location", place], ["Technology", _short(p.meta.technology or "Not specified", 90)]],
            LEFT, 1.6, 5.3, [2, 3.4], 13, 0.46, first_left=9)
    try:
        data = bfd.png(process_for(p), dpi=170)
        iw, ih = Image.open(io.BytesIO(data)).size
        k = min(6.5 / iw, 5.0 / ih)
        pic = s.shapes.add_picture(io.BytesIO(data), Inches(6.2 + (6.5 - iw * k) / 2), Inches(1.6), Inches(iw * k), Inches(ih * k))
        pic._element.nvPicPr.cNvPr.set("descr", "Block flow diagram of the process")
    except ValueError:
        d.text(s, 6.4, 1.7, 6, 1, "No process steps recorded for this project.", 14, GREY)

    # 4 plant and main equipment
    picture = b.plant.image()
    if picture:
        s = d.slide(f"Plant: {_short(b.plant.name[:1].lower() + b.plant.name[1:], 80)}")
        iw, ih = Image.open(io.BytesIO(picture)).size
        k = min(7.4 / iw, 4.7 / ih)
        pic = s.shapes.add_picture(io.BytesIO(picture), Inches(LEFT), Inches(1.55), Inches(iw * k), Inches(ih * k))
        pic._element.nvPicPr.cNvPr.set("descr", "Preliminary three-dimensional layout of the plant with numbered machines")
        d.text(s, LEFT, 6.4, 7.4, 0.5, "Machines at their listed size, numbered as in the equipment list of the PDF and Excel reports. "
               "The arrangement is indicative.", 12, GREY)
        costed = sorted((x for x in b.plant.table.to_dict("records") if x["Delivered cost (OMR)"] == x["Delivered cost (OMR)"]
                         and x["Delivered cost (OMR)"]), key=lambda x: -x["Delivered cost (OMR)"])[:9]
        tb = d.table(s, [["No.", "Largest equipment costs", "Size of one", "OMR"]] +
                     [[x["No."], _short(f"{x['Equipment']} ×{x['Number']}" if x["Number"] > 1 else x["Equipment"], 44),
                       x["Size of one"], f"{x['Delivered cost (OMR)']:,.0f}"] for x in costed], 8.2, 1.6, 4.53, [0.5, 2.6, 1.35, 1.05], 11, 0.46,
                     first_left=3)
        for i in range(1, len(costed) + 1):
            tb.cell(i, 0).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT

    # 5 evidence
    s = d.slide(f"Evidence behind the inputs: {ev.grade.lower()}")
    d.table(s, [["Evidence behind the annual cost", "Share"]] + [[c, f"{ev.shares[c]:.0%}"] for c in CLASSES],
            LEFT, 1.6, 4.3, [3, 1], 14, 0.44)
    d.text(s, LEFT, 4.05, 4.3, 2.4, "Investment is spread over the project life with the capital recovery factor. "
           "For each item, the weaker of its price and quantity sets the class.", 13, GREY)
    areg = register(p, b.registry)
    rows = [["Key input", "Value", "Unit", "Basis"]]
    for x in list(areg.itertuples())[:12]:
        rows.append([_short(x.Input, 36), "n/a" if x.Value is None or x.Value != x.Value else f"{x.Value:,.4g}", x.Unit,
                     _short(x.Basis, 62)])
    tb = d.table(s, rows, 5.3, 1.6, 7.43, [2.6, 0.9, 1.2, 4], 11, 0.4)
    for i in range(len(rows)):
        for j in (2, 3):
            tb.cell(i, j).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT

    def bars(slide, data, unit, x, w):
        items = sorted(((k, val) for k, val in data.items() if val), key=lambda z: -z[1])
        if len(items) > 8:
            items = items[:7] + [("Other", sum(val for _, val in items[7:]))]
        ch = d.chart(slide, XL_CHART_TYPE.BAR_CLUSTERED, [_short(k, 34) for k, _ in items],
                     [(unit, [val for _, val in items])], x, 1.95, w, 4.8, [TEAL], legend=False, reverse=True)
        pl = ch.plots[0]
        pl.has_data_labels = True
        pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "#,##0", False
        pl.data_labels.font.size = Pt(11)
        ch.value_axis.visible = False
        ch.value_axis.has_major_gridlines = False
        return items
    # 6 costs
    cap = {k: x for k, x in r.capex.categories.items() if x}
    opx = {k: x for k, x in r.opex_breakdown.items() if x}
    s = d.slide(f"Costs: {_omr(v('tci'))} to build, {_omr(v('opex_total'), 'OMR/yr')} to run")
    d.text(s, LEFT, 1.5, 5.9, 0.4, "Capital investment (OMR)", 15, INK, True)
    d.text(s, 6.85, 1.5, 5.9, 0.4, f"Operating cost in year {r.steady_year} (OMR/yr)", 15, INK, True)
    bars(s, cap, "OMR", LEFT, 5.9)
    bars(s, opx, "OMR/yr", 6.85, 5.9)

    # 7 cash flow (without a price there is no revenue, and the curve would mislead)
    if npv is not None:
        pb = v("payback")
        s = d.slide(f"Investment is recovered {pb:.1f} years after start-up" if pb is not None else
                    "Investment is not recovered within the project life")
        ch = d.chart(s, XL_CHART_TYPE.LINE, [str(int(y)) for y in df.year],
                     [("Cumulative cash flow", list(df.cumulative_project_cf)),
                      ("Cumulative discounted cash flow", list(df.cumulative_discounted_project_cf))],
                     LEFT, 1.5, WIDTH, 5.3, [TEAL, AMBER], fmt=MILLION)
        ax = ch.category_axis
        ax.has_title = True
        ax.axis_title.text_frame.text = "End of year (0 = project start), values in million OMR"
        ax.axis_title.text_frame.paragraphs[0].runs[0].font.size = Pt(12)
        ax.axis_title.text_frame.paragraphs[0].runs[0].font.bold = False

    # 8 scenarios and sensitivity
    if not b.tornado.empty:
        tor = b.tornado.head(8)
        s = d.slide(f"NPV is most sensitive to {tor.iloc[0].parameter.lower()}")
        d.text(s, LEFT, 1.5, 7.4, 0.4, f"NPV when one input changes by ±{b.tornado_swing:.0%} (million OMR)", 15, INK, True)
        d.chart(s, XL_CHART_TYPE.BAR_CLUSTERED, [_short(x, 34) for x in tor.parameter],
                [(f"−{b.tornado_swing:.0%}", list(tor.low_value)), (f"+{b.tornado_swing:.0%}", list(tor.high_value))],
                LEFT, 1.9, 7.4, 4.95, [AMBER, TEAL], reverse=True, gap=50, fmt=MILLION)
        stb = b.scenario_table
        rows = [["Scenario", "NPV", "IRR"]]
        for name in stb.index:
            x, y = stb.loc[name].get("NPV (OMR)"), stb.loc[name].get("IRR")
            rows.append([name, _omr(None if x is None or x != x else x), _pct(None if y is None or y != y else y)])
        d.text(s, 8.4, 1.5, 4.3, 0.4, "Several inputs at once", 15, INK, True)
        d.table(s, rows, 8.4, 2.0, 4.33, [1.6, 1.7, 1], 13, 0.44)
        lines = [f"{k.replace('_', ' ')}: {a:+.0%} / {c:+.0%}" for k, (a, c) in b.scenario_variations.items()]
        d.text(s, 8.4, 4.0, 4.33, 2.8, ["Optimistic / pessimistic changes"] + lines[:9], 12, GREY)

    # 9 locations
    if b.location_table is not None:
        lt = b.location_table
        s = d.slide("Location comparison")
        cols = [c for c in ["Land rent (OMR/m²/yr)", "Electricity (OMR/kWh)", "Tax holiday applied (yr)", "TCI (OMR)",
                            "Annual OPEX (OMR/yr)", "NPV (OMR)", "IRR", "Payback (yr)"] if c in lt]

        def cell(c, x):
            if x is None or x != x:
                return "n/a"
            if c == "IRR":
                return _pct(x)
            if not isinstance(x, (int, float)):
                return _short(x, 30)
            return f"{x:,.3f}" if abs(x) < 10 and isinstance(x, float) else f"{x:,.0f}"
        lt4 = lt.head(5)
        d.table(s, [["Item"] + [_short(x, 32) for x in lt4.Location]] + [[c] + [cell(c, x) for x in lt4[c]] for c in cols],
                LEFT, 1.6, WIDTH, [2.2] + [2] * len(lt4), 13, 0.42)
        d.text(s, LEFT, 5.75, WIDTH, 1.1, _short(b.location_text, 420), 13)

    # 10 fuel
    if b.fuel_table is not None:
        recs = b.fuel_table.to_dict("records")
        s = d.slide(f"{'LPG' if recs[0]['Use unit'] == 't' else 'Natural gas'} costs "
                    f"{sum(x['Cost (OMR/yr)'] for x in recs):,.0f} OMR per year, "
                    f"{sum(x['Share of operating cost'] for x in recs):.0%} of the operating cost" if len({x['Use unit'] for x in recs}) == 1
                    else "Fuel prices and yearly cost")
        rows = [["Fuel", "Price", "Per unit of heat", "Use per year", "Cost per year"]]
        for x in recs:
            rows.append([_short(x["Fuel"], 32), f"{x['Price']:,.2f} {x['Price unit']}", f"{x['Price (OMR/MMBtu)']:,.2f} OMR/MMBtu",
                         f"{x['Use per year']:,.0f} {x['Use unit']}", f"{x['Cost (OMR/yr)']:,.0f} OMR"])
        d.table(s, rows, LEFT, 1.6, WIDTH, [2.4, 1.8, 1.8, 1.8, 1.8], 14, 0.46)
        d.text(s, LEFT, 2.5 + 0.46 * len(rows), WIDTH, 3, b.fuel_basis, 14, bullet=True)

    # 11 environment
    pm = E["permit"]
    s = d.slide(f"Environment: {E['co2_t_yr']:,.0f} t CO₂ per year, permit route: {pm['category'][:1].lower() + pm['category'][1:]}")
    top = sorted(E["register"], key=lambda x: -x["score"])[:7]
    d.table(s, [["Aspect", "Before", "After", "Main mitigation"]] +
            [[_short(x["aspect"], 44), f"{x['band']} ({x['score']})", f"{x['residual_band']} ({x['residual']})",
              _short(x["mitigation"], 72)] for x in top], LEFT, 1.6, 8.2, [2.6, 1.15, 1.15, 3.8], 11.5, 0.5, first_left=9)
    over = [x for x in E["air"] if x["status"] == "Exceeds limit"]
    d.text(s, 9.1, 1.6, 3.63, 5.2, [
        f"Direct {E['co2_direct']:,.0f} t/yr; purchased electricity {E['co2_indirect']:,.0f} t/yr.",
        f"{len(over)} of {len(E['air'])} air limits exceeded before treatment." if E["air"] else "No air limits matched this process.",
        _short(f"Permit: {pm['submit']}.", 170)] + [_short("Not known yet: " + t, 130) for t in E["gaps"][:2]], 13, bullet=True)

    # 12 risks and next steps
    s = d.slide("Risks and what to obtain next")
    d.text(s, LEFT, 1.5, 5.8, 0.4, "Risks", 16, TEAL, True)
    d.text(s, LEFT, 2.0, 5.8, 4.8, [_short(x, 150) for x in b.insights.get("Risks", [])[:6]], 14, bullet=True)
    d.text(s, 6.9, 1.5, 5.8, 0.4, "Before a detailed study", 16, TEAL, True)
    d.text(s, 6.9, 2.0, 5.8, 4.8, [_short(x, 150) for x in b.insights.get("Before a detailed study, obtain", [])[:6]], 14,
           bullet=True)

    # 13 sources
    s = d.slide("Main sources and limits of this assessment")
    seen, rows = set(), [["Input", "Source", "Date"]]
    for x in areg.itertuples():
        if x.Source and x.Source not in seen and len(rows) < 9:
            seen.add(x.Source)
            rows.append([_short(x.Input, 40), _short(x.Source, 80), x.Date or ""])
    if len(rows) > 1:
        d.table(s, rows, LEFT, 1.6, WIDTH, [2.4, 5, 1.2], 12, 0.4, first_left=9)
    d.text(s, LEFT, 5.45, WIDTH, 1.4, ["Factored capital cost, no detailed engineering; tariffs, taxes and incentives change "
                                       "and must be confirmed with the authority.",
                                       "Full source list, links and formulas are in the PDF report and the Excel workbook."],
           13, bullet=True)
    buf = io.BytesIO()
    d.prs.save(buf)
    return buf.getvalue()
