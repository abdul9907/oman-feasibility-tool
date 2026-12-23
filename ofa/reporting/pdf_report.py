"""Preliminary techno-economic feasibility report (PDF, ReportLab + Matplotlib figures).

All numbers are read from the ReportBundle (engine results), never re-computed here.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,  # noqa: E402
                                Spacer, Table, TableStyle)

from xml.sax.saxutils import escape  # noqa: E402

from .. import APP_NAME, __version__  # noqa: E402
from ..data import lpg  # noqa: E402
from ..data.registry import STATUS_LABEL  # noqa: E402
from ..costing.factors import PRESET_NAMES, reference as factor_reference  # noqa: E402
from ..ai.drafter import process_for  # noqa: E402
from . import bfd  # noqa: E402
from ..analysis.evidence import recommendation  # noqa: E402
from .bundle import ReportBundle  # noqa: E402
from .assumptions import register  # noqa: E402
from .cashflow_statement import COMPONENT_COLOR, COMPONENTS, long_table  # noqa: E402
import numpy as np  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEAL = colors.HexColor("#0F5C6E")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], textColor=TEAL, fontSize=15, spaceBefore=10, spaceAfter=6)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=TEAL, fontSize=12, spaceBefore=8, spaceAfter=4)
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=9.2, leading=12.5)
SM = ParagraphStyle("SM", parent=B, fontSize=7.8, leading=10, textColor=colors.HexColor("#444444"))
TITLE = ParagraphStyle("T", parent=ss["Title"], textColor=TEAL, fontSize=22, leading=27)


def omr(x, unit="OMR"):
    return "n/a" if x is None else f"{x:,.0f} {unit}".strip()


def pct(x):
    return "n/a" if x is None else f"{x * 100:.1f} %"


def num(x, d=2):
    return "n/a" if x is None else f"{x:,.{d}f}"


def P(t, st=B):
    return Paragraph(t, st)


FRAME_W = 17.4 * cm


def _auto_widths(rows):
    n = max(len(r) for r in rows)
    lens = [0] * n
    for r in rows:
        for i, c in enumerate(r):
            lens[i] = max(lens[i], min(len(str(c)), 45))
    lens = [max(x, 6) for x in lens]
    tot = sum(lens)
    return [FRAME_W * x / tot for x in lens]


def table(rows, widths=None, header=True, font=8):
    """Every cell becomes a wrapping Paragraph, so long text never spills into the next column."""
    body = ParagraphStyle("cell", parent=B, fontSize=font, leading=font * 1.25)
    head = ParagraphStyle("cellh", parent=body, fontName="Helvetica-Bold", textColor=colors.white)
    data = []
    for i, r in enumerate(rows):
        st = head if (header and i == 0) else body
        data.append([c if hasattr(c, "wrap") else Paragraph(escape("" if c is None else str(c)), st) for c in r])
    t = Table(data, colWidths=widths or _auto_widths(rows), repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C9D3DA")),
             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3),
             ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), TEAL)]
    t.setStyle(TableStyle(style))
    return t


def fig_img(fig, width=16 * cm):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    img.drawWidth, img.drawHeight = width, width * img.imageHeight / img.imageWidth
    return img


def _ticks(axis):
    """Thousands separators, in millions (M) once the numbers would run into each other."""
    axis.set_major_locator(matplotlib.ticker.MaxNLocator(7))
    big = max(abs(v) for v in axis.get_view_interval()) >= 1e7
    axis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1e6:,.6g} M" if big and v else f"{v:,.0f}"))


def _ax(title, ylabel=""):
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.set_title(title, loc="left", fontsize=11)
    ax.set_ylabel(ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#E6EAED")
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    return fig, ax


def _hbar(data: dict, title, unit):
    items = sorted(((k, v) for k, v in data.items() if v), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(8, 0.33 * len(items) + 1.2))
    ax.barh([k for k, _ in items], [v for _, v in items], color=SERIES[0])
    ax.set_title(title, loc="left", fontsize=11)
    ax.set_xlabel(unit)
    ax.spines[["top", "right"]].set_visible(False)
    _ticks(ax.xaxis)
    return fig


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#666666"))
    canvas.drawString(1.8 * cm, 1.1 * cm, f"{APP_NAME} v{__version__} · Preliminary assessment, not "
                      "investment advice")
    canvas.drawRightString(A4[0] - 1.8 * cm, 1.1 * cm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(b: ReportBundle) -> bytes:
    p, r, I = b.project, b.results, b.results.indicators
    u = r.base_unit
    v = r.value
    df = r.table
    story = []
    loc = b.registry.location(p.spec.location_id) if p.spec.location_id else None
    locname = loc["name"] if loc else "not specified"

    # ---- cover
    story += [Spacer(1, 3 * cm), P("Preliminary Techno-Economic Feasibility Assessment", TITLE),
              Spacer(1, 0.4 * cm), P(f"<b>{p.meta.name}</b>", H1),
              P(f"{p.meta.product} · {p.meta.industry} · {locname}, Oman", B),
              Spacer(1, 0.6 * cm),
              P(f"Generated {b.generated} with the {APP_NAME} (v{__version__}). All figures are "
                "produced by the tool's deterministic calculation engine.", B), Spacer(1, 0.4 * cm),
              P("<b>Status:</b> screening-level (AACE Class 4–5) estimate for a potential investor. "
                "It is not a detailed feasibility study, a bankable report, or investment advice.", B),
              PageBreak()]

    # ---- 1 Executive summary
    npv = v("npv")
    ev = b.evidence
    verdict = ev.verdict
    story += [P("1. Executive summary", H1), P(verdict, B), Spacer(1, 4)]
    story.append(table([["Indicator", "Value", "Indicator", "Value"],
                        ["Total capital investment", omr(v("tci")), "NPV (project)", omr(npv)],
                        ["Annual revenue", omr(v("revenue"), "OMR/yr"), "IRR (project)", pct(v("irr"))],
                        ["Annual operating cost", omr(v("opex_total"), "OMR/yr"), "ROI", pct(v("roi")) + "/yr"],
                        ["Annual net profit", omr(v("net_profit"), "OMR/yr"), "Simple payback",
                         "n/a" if v("payback") is None else f"{v('payback'):.1f} yr"],
                        ["Unit production cost", f"{num(v('unit_cost'))} OMR/{u}", "Discounted payback",
                         "n/a" if v("discounted_payback") is None else f"{v('discounted_payback'):.1f} yr"],
                        ["Minimum selling price", f"{num(v('msp'))} OMR/{u}", "Break-even capacity",
                         pct(v("breakeven_fraction")) + " of nameplate"],
                        ["EBITDA", omr(v("ebitda"), "OMR/yr"), "EBITDA margin", pct(v("ebitda_margin"))]],
                       [4.2 * cm, 4.2 * cm, 4.2 * cm, 4.2 * cm]))
    for k in ("Result", "Key drivers"):
        for line in b.insights.get(k, []):
            story.append(P("• " + line, B))

    # ---- 2-3 Project description and specs
    s = p.spec
    story += [P("2. Project description", H1),
              P(f"{p.meta.description or 'Manufacture of ' + p.meta.product + '.'} "
                f"Technology / route: {p.meta.technology or 'not specified'}.", B)]
    proc = process_for(p)
    try:
        story += [KeepTogether([fig_img(bfd.figure(proc), width=14.5 * cm),
                                P(f"Figure: block flow diagram ({escape(proc.get('source', 'project inputs'))}). "
                                  "Screening-level diagram, not a process design.", SM)])]
    except ValueError:
        pass
    for view, title, more in (("site", "preliminary plant layout", " Machines are drawn at their listed size and carry the numbers of the "
                               "equipment table in section 6. The arrangement is indicative, not a plot plan."),
                              ("process", "the process area alone", "")):
        picture = b.plant.image(view=view)
        if picture:
            img = Image(io.BytesIO(picture))
            k = min(16.6 * cm / img.imageWidth, 9.5 * cm / img.imageHeight)
            img.drawWidth, img.drawHeight = k * img.imageWidth, k * img.imageHeight
            story.append(KeepTogether([img, P(f"Figure: {title}, {escape(b.plant.name)}.{more}", SM)]))
    story += [P("3. Project specifications", H1)]
    row = df[df.operating_year == r.steady_year].iloc[0]
    story.append(table([["Item", "Value"], ["Industry", p.meta.industry], ["Product", p.meta.product],
                        ["Production capacity (nameplate)", f"{s.capacity_value:,.2f} {s.capacity_unit} "
                         f"= {r.nameplate_annual:,.0f} {u}/yr"],
                        ["Operating schedule", f"{s.hours_per_day:g} h/day × {s.days_per_year:g} days/yr "
                         f"= {s.hours_per_day * s.days_per_year:,.0f} h/yr"],
                        ["Capacity utilization", f"{s.utilization:.0%} steady state; ramp-up "
                         + (", ".join(f"{x:.0%}" for x in s.ramp_up) or "none")],
                        ["Actual / saleable production (steady state)",
                         f"{row.actual_production:,.0f} / {row.saleable_production:,.0f} {u}/yr"],
                        ["Project timeline (end-of-year basis)",
                         f"EOY 0 project start; construction EOY 1–{s.construction_years}; "
                         f"operation EOY {s.construction_years + 1}–{s.construction_years + s.lifetime_years} "
                         f"({s.lifetime_years} operating years)" if s.construction_years else
                         f"Investment at EOY 0; operation EOY 1–{s.lifetime_years}"],
                        ["Location", locname]], [6 * cm, 10.8 * cm]))

    # ---- 4 Location and site assumptions
    story += [P("4. Location and site assumptions", H1),
              P(f"Plot area {p.opex.land_area_m2:,.0f} m²; land rent "
                f"{num(p.opex.land_rent_omr_m2_yr, 3)} OMR/m²/yr. Values applied from the Oman "
                "database for this location:", B)]
    if b.location_report:
        story.append(table([["Item", "Value", "Unit", "Status", "Source"]] +
                           [[x["item"], "n/a" if x["value"] is None else f"{x['value']:g}",
                             x["unit"], x["status"], x["source"]] for x in b.location_report],
                           [4.4 * cm, 1.6 * cm, 2.6 * cm, 3.6 * cm, 4.6 * cm], font=7))

    # ---- 5 Technical and economic assumptions
    story += [P("5. Technical and economic assumptions", H1),
              P("Assumptions register: basis of each key external input. Only values read from the "
                "responsible authority's own publication are labelled 'Official source'.", B)]
    areg = register(p, b.registry)
    story.append(table([["Input", "Value", "Unit", "Basis", "Source", "Date"]] +
                       [[x.Input, "n/a" if x.Value is None else f"{x.Value:,.4g}", x.Unit, x.Basis,
                         x.Source, x.Date] for x in areg.itertuples()],
                       [3.4 * cm, 1.6 * cm, 1.9 * cm, 3.6 * cm, 4.2 * cm, 2.1 * cm], font=6.5))
    story.append(Spacer(1, 4))
    story.append(P("How well supported the costs are (share of annual cost, investment spread over the project life): "
                   + "; ".join(f"{k.lower()} {x:.0%}" for k, x in ev.shares.items()) + f". Evidence grade: <b>{ev.grade}</b>.", B))
    if ev.to_replace:
        story.append(P("Placeholders that matter most: " + "; ".join(
            f"{escape(x['item'])} ({x['share']:.0%})" for x in ev.to_replace) + ".", B))
    story.append(Spacer(1, 4))
    mats = [["Input", "Category", "Consumption per unit product", "Price (OMR/unit)", "Provenance"]]
    for i, m in enumerate(p.opex.materials):
        mats.append([m.name, m.category, f"{m.specific_consumption:g} {m.unit}",
                     num(m.price, 4), p.provenance.get(f"opex.materials[{i}].price", "")])
    story.append(table(mats, [4.2 * cm, 2.6 * cm, 3.6 * cm, 2.6 * cm, 3.8 * cm], font=7))
    story.append(Spacer(1, 4))
    story.append(table([["Assumption", "Value"],
                        ["Maintenance", f"{p.opex.maintenance_pct_fci:.1%} of FCI/yr"],
                        ["Insurance", f"{p.opex.insurance_pct_fci:.2%} of FCI/yr"],
                        ["Plant overheads", f"{p.opex.overhead_pct_labour_maint:.0%} of labour + maintenance"],
                        ["CAPEX factor preset", f"{PRESET_NAMES.get(p.capex.factor_preset, p.capex.factor_preset)} ({factor_reference(p.capex.factor_preset)})"],
                        ["Working capital method", p.capex.wc_method],
                        ["Depreciation (plant / buildings)", f"{p.tax.dep_method_plant} / {p.tax.dep_method_buildings}"],
                        ["Price / cost escalation", f"{p.revenue.price_escalation:.1%} / {p.revenue.cost_escalation:.1%} per yr"]],
                       [6 * cm, 10.8 * cm]))
    if p.notes:
        for k, n in p.notes.items():
            story.append(P(f"<i>Note ({k}):</i> {n}", SM))

    # ---- 6 CAPEX
    story += [PageBreak(), P("6. Capital investment (CAPEX) breakdown", H1)]
    cap = r.capex.categories
    story.append(table([["Category", "OMR", "% of TCI"]] +
                       [[k, f"{val:,.0f}", f"{val / r.capex.tci:.1%}"] for k, val in cap.items() if val] +
                       [["Total capital investment (TCI)", f"{r.capex.tci:,.0f}", "100 %"]],
                       [8 * cm, 4 * cm, 3 * cm]))
    story.append(P(f"Recoverable input VAT on CAPEX ({omr(r.capex.vat_recoverable)}) is a timing item "
                   "and is excluded from TCI; non-recoverable VAT and customs duty are capitalised.", SM))
    story.append(fig_img(_hbar(cap, "CAPEX breakdown", "OMR"), 15 * cm))
    if len(b.plant.table):
        t = b.plant.table
        story += [P("Main equipment", H2), P(b.plant.note, B),
                  table([["No.", "Equipment", "Size of one", "Number", "Delivered cost, OMR", "Cost basis"]] +
                        [[x["No."], x["Equipment"], x["Size of one"], x["Number"],
                          "" if x["Delivered cost (OMR)"] is None or x["Delivered cost (OMR)"] != x["Delivered cost (OMR)"]
                          else f"{x['Delivered cost (OMR)']:,.0f}", x["Cost basis"]] for x in t.to_dict("records")],
                        [1 * cm, 5.9 * cm, 3 * cm, 1.5 * cm, 2.6 * cm, 3.4 * cm], font=7.5),
                  P("Published equation: Seider et al. (2017) as coded in BioSTEAM, or OpenPyTEA, ±25-40 %. Screening estimate: written "
                    "for this tool because no open equation was found, about ±50 %; replace it with a vendor quotation. Inside the plant "
                    "factors: utilities and civil items that the cost factors already hold. The Excel workbook gives the source and the "
                    "sizing rule of every machine.", SM)]

    # ---- 7 OPEX
    story += [P(f"7. Operating cost (OPEX) breakdown, steady-state year {r.steady_year}", H1)]
    total_opex = sum(r.opex_breakdown.values()) or 1
    rows = [["Category", "Type", "OMR/yr", "OMR/" + u, "% of OPEX"]]
    for k, val in r.variable_breakdown.items():
        if val:
            rows.append([k, "variable", f"{val:,.0f}", num(val / row.saleable_production, 3), f"{val / total_opex:.1%}"])
    for k, val in r.fixed_breakdown.items():
        if val:
            rows.append([k, "fixed", f"{val:,.0f}", num(val / row.saleable_production, 3), f"{val / total_opex:.1%}"])
    rows.append(["Total", "", f"{total_opex:,.0f}", num(total_opex / row.saleable_production, 3), "100 %"])
    story.append(table(rows, [5.5 * cm, 2 * cm, 3 * cm, 3 * cm, 2.5 * cm]))
    story.append(fig_img(_hbar(r.opex_breakdown, "OPEX breakdown", "OMR/yr"), 15 * cm))

    if b.fuel_table is not None:
        story.append(P("Fuel price and cost", H2))
        story.append(table([["Fuel", "Price", "Price (OMR/MMBtu)", "Use per year", "Cost (OMR/yr)", "% of OPEX"]] +
                           [[x["Fuel"], f"{num(x['Price'])} {x['Price unit']}", num(x["Price (OMR/MMBtu)"]),
                             f"{num(x['Use per year'], 0)} {x['Use unit']}", num(x["Cost (OMR/yr)"], 0),
                             f"{x['Share of operating cost']:.1%}"] for x in b.fuel_table.to_dict("records")], font=8))
        story += [P(t, SM) for t in b.fuel_basis]

    # ---- 8 Revenue
    story += [P("8. Revenue estimation", H1),
              P(f"Saleable production {row.saleable_production:,.0f} {u}/yr × price "
                f"{num(p.revenue.price)} OMR/{u} = main-product revenue {omr(row.revenue_main, 'OMR/yr')}; "
                f"by-products {omr(row.revenue_byproducts, 'OMR/yr')}. Output VAT is not revenue.", B)]
    fig, ax = _ax("Annual revenue vs operating costs", "OMR/yr")
    op = df[df.operating_year > 0]
    w = 0.28
    ax.bar(op.year - w, op.revenue, w, label="Revenue", color=SERIES[0])
    ax.bar(op.year, op.variable_opex, w, label="Variable OPEX", color=SERIES[1])
    ax.bar(op.year + w, op.fixed_opex, w, label="Fixed OPEX", color=SERIES[2])
    ax.set_xlabel("End of year (EOY)")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.18))
    story.append(fig_img(fig))

    # ---- 9 Financing
    f = p.financing
    story += [P("9. Financing assumptions", H1),
              table([["Item", "Value"], ["Debt share of TCI", pct(f.debt_share)],
                     ["Loan amount", omr(f.debt_share * r.capex.tci)],
                     ["Interest rate / tenor / grace", f"{pct(f.interest_rate)} / {f.tenor_years} yr / {f.grace_years} yr"],
                     ["Repayment", f.repayment], ["Project discount rate", pct(f.discount_rate)],
                     ["Cost of equity", pct(f.cost_of_equity)],
                     ["Corporate income tax / tax holiday", f"{pct(p.tax.cit_rate)} / {p.tax.tax_holiday_years} yr"],
                     ["VAT / customs duty", f"{pct(p.tax.vat_rate)} / {pct(p.tax.customs_duty_rate)}"],
                     ["Loss carry-forward", f"{p.tax.loss_carryforward_years} yr"]], [6 * cm, 10.8 * cm])]

    # ---- 10 Methodology
    story += [PageBreak(), P("10. Economic calculation methodology", H1)]
    for t in [
        f"Timeline: discrete end-of-year (EOY) cash flows (Sullivan et al., Engineering Economy). EOY 0 = project start; construction year k spends at EOY k (k = 1…c); working capital at start-up (EOY c); operating year j at EOY c + j; salvage and working-capital recovery at the last EOY. NPV is the present worth at EOY 0.",
        "Production: nameplate (capacity × schedule) → actual (× utilization) → saleable (× saleable share).",
        f"CAPEX: ratio-factor method on delivered equipment cost ({factor_reference(p.capex.factor_preset)}); customs duty and non-recoverable VAT capitalised; recoverable VAT excluded from TCI.",
        "Profit: EBITDA − depreciation (non-cash) − interest = EBT; corporate tax with tax holiday and loss carry-forward; net profit = EBT − tax.",
        "Project cash flow (unlevered): revenue − OPEX − tax on EBIT − capital spend − Δworking capital − recoverable VAT paid + VAT refunded + salvage. Used for NPV, IRR, paybacks and MSP.",
        "Equity cash flow (levered): project CF + interest tax shield − interest − principal + debt drawn. Loan principal is never an expense; incentives reduce tax or cost, never add revenue.",
        "IRR: grid bracketing + Brent's method; reports no IRR or multiple IRRs where applicable. MSP: price giving project NPV = 0 (Brent's method on the full model). ROI = average net profit ÷ TCI. Paybacks counted from start-up with interpolation; the whole-year textbook payback EOY (θ) is also given. Break-even: (fixed OPEX + depreciation) ÷ (unit revenue − unit variable cost)."]:
        story.append(P("• " + t, B))

    # ---- 11 Indicators
    story += [P("11. Financial performance indicators", H1)]
    rows = [["Indicator", "Value", "Unit", "Formula"]]
    for k, ind in I.items():
        val = ind.value
        sval = pct(val) if ind.unit.startswith("fraction") else ("n/a" if val is None else f"{val:,.2f}")
        rows.append([ind.name, sval, ind.unit, ind.formula])
    story.append(table(rows, [4.3 * cm, 2.6 * cm, 2.6 * cm, 7.3 * cm], font=7))

    # ---- 12 Cash-flow table
    story += [PageBreak(), P("12. Annual cash-flow table (OMR, end-of-year basis)", H1)]
    lt = long_table(df)
    inv = (lt["Fixed capital investment"] + lt["Working capital investment"]
           + lt["Recoverable VAT paid / refunded"])
    term = lt["Terminal: salvage (market) value"] + lt["Terminal: working-capital recovery"]
    short = {"Project start": "Start", "Investment": "Invest.", "Construction": "Constr.",
             "Commissioning & ramp-up": "Ramp-up", "Operation": "Operation"}
    hdr = ["EOY", "Phase", "Investment", "Op. CF pre-tax", "Income tax", "Terminal", "Net CF",
           "Cum. CF", "Cum. PW", "Depr. (memo)", "Net profit"]
    story.append(table([hdr] + [[int(lt.EOY[i]), short.get(lt.Phase[i], lt.Phase[i]),
                                 f"{inv[i]:,.0f}",
                                 f"{lt['Operating cash flow before tax (revenue − OPEX)'][i]:,.0f}",
                                 f"{lt['Income tax (project basis)'][i]:,.0f}", f"{term[i]:,.0f}",
                                 f"{lt['Net project cash flow'][i]:,.0f}",
                                 f"{lt['Cumulative cash flow'][i]:,.0f}",
                                 f"{lt['Cumulative present worth'][i]:,.0f}",
                                 f"{lt['Depreciation (non-cash, memo)'][i]:,.0f}",
                                 f"{df.net_profit.iloc[i]:,.0f}"] for i in range(len(lt))], font=6.2))
    story.append(P("Investment = fixed capital + working capital + recoverable VAT timing (negative = "
                   "outflow). Income tax is on the project (unlevered) basis used for NPV/IRR; net "
                   "profit is after interest and tax. Depreciation is not a cash flow: it only "
                   "reduces taxable income.", SM))
    fig, ax = _ax("Annual and cumulative project cash flow", "OMR")
    bottom_pos = np.zeros(len(df))
    bottom_neg = np.zeros(len(df))
    for name, f_, _k in COMPONENTS:
        y = f_(df).astype(float).values
        if np.all(np.abs(y) < 1e-6):
            continue
        pos, neg = np.clip(y, 0, None), np.clip(y, None, 0)
        ax.bar(df.year, pos, bottom=bottom_pos, color=COMPONENT_COLOR[name], label=name, width=0.7)
        ax.bar(df.year, neg, bottom=bottom_neg, color=COMPONENT_COLOR[name], width=0.7)
        bottom_pos += pos
        bottom_neg += neg
    ax.plot(df.year, df.cumulative_project_cf, color=SERIES[1], lw=2, marker="o", ms=3, label="Cumulative")
    ax.plot(df.year, df.cumulative_discounted_project_cf, color=SERIES[6], lw=2, marker="o", ms=3,
            label="Cumulative discounted")
    ax.axhline(0, color="#555", lw=0.8)
    ax.set_xlabel("End of year (EOY 0 = project start)")
    ax.legend(frameon=False, fontsize=6.5, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.18))
    story.append(fig_img(fig))

    # ---- 13 Scenarios
    story += [PageBreak(), P("13. Scenario analysis", H1),
              P("Optimistic and pessimistic cases change several assumptions at once (relative changes):", B)]
    story.append(table([["Lever", "Optimistic", "Pessimistic"]] +
                       [[k, f"{a * 100:+.0f} %", f"{c * 100:+.0f} %"] for k, (a, c) in b.scenario_variations.items()],
                       [6 * cm, 3 * cm, 3 * cm]))
    st_ = b.scenario_table
    keys = ["NPV (OMR)", "IRR", "ROI", "Payback (yr)", "Annual net profit (OMR/yr)", "Unit cost (OMR/unit)", "MSP (OMR/unit)"]
    rows = [["Metric"] + list(st_.index)]
    for k in keys:
        if k in st_:
            rows.append([k] + [("n/a" if val is None or val != val else
                                (f"{val * 100:.1f} %" if k in ("IRR", "ROI") else f"{val:,.2f}"))
                               for val in st_[k]])
    story.append(Spacer(1, 4))
    story.append(table(rows))
    if "NPV (OMR)" in st_ and st_["NPV (OMR)"].notna().all():
        fig, ax = _ax("NPV by scenario", "OMR")
        ax.bar(list(st_.index), st_["NPV (OMR)"], color=[SERIES[2], SERIES[0], SERIES[1]])
        story.append(fig_img(fig, 12 * cm))

    # ---- 14 Sensitivity
    story += [P("14. Sensitivity analysis", H1)]
    if not b.tornado.empty:
        story.append(P(f"One-at-a-time changes of ±{b.tornado_swing:.0%}; base NPV {omr(b.tornado_base)}.", B))
        story.append(table([["Parameter", f"NPV at −{b.tornado_swing:.0%}", f"NPV at +{b.tornado_swing:.0%}", "Swing"]] +
                           [[x.parameter, f"{x.low_value:,.0f}", f"{x.high_value:,.0f}", f"{x.swing:,.0f}"]
                            for x in b.tornado.itertuples()], [7.5 * cm, 3 * cm, 3 * cm, 3 * cm]))
        d = b.tornado.iloc[::-1]
        fig, ax = plt.subplots(figsize=(8, 0.42 * len(d) + 1.2))
        ax.barh(d.parameter, d.low_value - b.tornado_base, left=b.tornado_base, color=SERIES[1], label="Parameter decreased")
        ax.barh(d.parameter, d.high_value - b.tornado_base, left=b.tornado_base, color=SERIES[0], label="Parameter increased")
        ax.axvline(b.tornado_base, color="#222", lw=0.8)
        ax.set_title("Tornado diagram: project NPV (OMR)", loc="left", fontsize=11)
        ax.spines[["top", "right"]].set_visible(False)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda val, _: f"{val:,.0f}"))
        ax.legend(frameon=False, fontsize=8, ncol=2, loc="upper left", bbox_to_anchor=(0, -0.08))
        story.append(fig_img(fig))
    else:
        story.append(P("Not available (no selling price).", B))

    # ---- 15 Location comparison
    story += [PageBreak(), P("15. Location comparison", H1), P(b.location_text, B)]
    if b.location_table is not None:
        lt = b.location_table
        cols = [c for c in ["Land rent (OMR/m²/yr)", "Electricity (OMR/kWh)", "Tax holiday applied (yr)",
                            "TCI (OMR)", "Annual OPEX (OMR/yr)", "NPV (OMR)", "IRR", "Payback (yr)", "Data gaps"] if c in lt]
        rows = [["Item"] + list(lt.Location)]
        for c in cols:
            rows.append([c] + [("n/a" if x is None or x != x else (f"{x * 100:.1f} %" if c == "IRR" else
                                (f"{x:,.3f}" if isinstance(x, float) and abs(x) < 10 else
                                 (f"{x:,.0f}" if isinstance(x, (int, float)) else str(x)))))
                               for x in lt[c]])
        story.append(table(rows, font=7))

    # ---- Environmental screening
    E_ = b.env
    pm = E_["permit"]
    story += [P("Environmental screening", H1),
              P(f"CO₂: {E_['co2_direct']:,.0f} t/yr direct and {E_['co2_indirect']:,.0f} t/yr from purchased electricity"
                + (f", {E_['co2_per_unit']:,.3g} t per {E_['base_unit']} of product" if E_["co2_per_unit"] else "")
                + f". Permit route: <b>{pm['category']}</b> ({pm['authority']}). {pm['basis']}. To submit: {pm['submit']}.", B)]
    if E_["air"]:
        story.append(table([["Pollutant", "Expected (mg/m³)", "Limit (mg/m³)", "Before control", "With typical control"]] +
                           [[x["pollutant"], "n/a" if x["value_mg_m3"] is None else f"{x['value_mg_m3']:,.0f}", f"{x['limit_mg_m3']:,.0f}", x["status"],
                             "" if x["value_after"] is None else f"{x['value_after']:,.0f}: {x['after_status'].lower()}"]
                            for x in E_["air"]], [5 * cm, 2.8 * cm, 2.6 * cm, 3 * cm, 3.8 * cm], font=7))
        story.append(Spacer(1, 4))
    story.append(table([["Aspect", "Before", "Mitigation", "After"]] +
                       [[x["aspect"], f"{x['band']} ({x['score']})", x["mitigation"],
                         f"{x['residual_band']} ({x['residual']})"] for x in E_["register"]],
                       [4.6 * cm, 2 * cm, 8.4 * cm, 2 * cm], font=7))
    for t in E_["gaps"]:
        story.append(P("• Not known yet: " + escape(t), SM))
    story.append(P("Scores are likelihood × severity (1 to 25), a screening judgement and not an EIA. Limits: "
                   + "; ".join(sorted({x["title"] for x in E_["sources"].values()})) + ".", SM))

    # ---- 16 Risks
    story += [P("16. Project risks and uncertainties", H1)]
    for line in b.insights.get("Risks", []):
        story.append(P("• " + line, B))
    for line in b.insights.get("Missing or weak inputs", []):
        story.append(P("• " + line, B))

    # ---- 17 References
    story += [P("17. Oman-specific economic and regulatory references", H1)]
    used = {x["url"]: x for x in b.location_report if x.get("url")}
    rows = [["Parameter", "Value", "Source", "Retrieved", "Status"]]
    for prm in lpg.relevant_parameters(p, b.registry):
        if prm["location"] in ("oman", p.spec.location_id, "madayn") or prm["source_url"] in used:
            rows.append([prm["name"], "n/a" if prm["value"] is None else f"{prm['value']:g} {prm['unit']}",
                         f"{prm['source_org']} – {prm['source_url']}", prm["date_retrieved"],
                         STATUS_LABEL.get(prm["status"], prm["status"])])
    story.append(table(rows, [4 * cm, 2.6 * cm, 6.2 * cm, 1.8 * cm, 2.4 * cm], font=6.5))
    story.append(P(f"Engineering cost factors: {factor_reference(p.capex.factor_preset)}. Estimate classification: "
                   "AACE International Recommended Practice 18R-97.", SM))

    # ---- 18 Conclusion
    story += [P("18. Conclusion and preliminary investment recommendation", H1)]
    if npv is not None:
        story.append(P(f"{verdict} <b>Preliminary recommendation:</b> {recommendation(ev)}", B))
    story.append(P("Before a detailed study, obtain:", B))
    for line in b.insights.get("Before a detailed study, obtain", []):
        story.append(P("• " + line, B))

    # ---- 19 Limitations
    story += [P("19. Limitations and assumptions", H1)]
    for t in ["Screening-level accuracy (AACE Class 4–5); factored CAPEX; no detailed engineering.",
              "Oman data are taken from the sources listed in section 17 on the retrieval dates shown; tariffs, taxes and incentives change and must be confirmed. Values marked unavailable, dated or user-supplied are not verified.",
              "Incentives are applied only where the investor declared expected eligibility.",
              "Interest during multi-year construction is treated as non-deductible; tax depreciation uses simplified asset classes; no inflation unless escalation is entered.",
              "Logistics costs are not location-specific in the database.",
              "Results are not investment advice and do not guarantee outcomes."]:
        story.append(P("• " + t, B))

    # ---- Ethics
    story += [P("Ethical integrity and responsible use of AI", H1)]
    for t in ["AI disclosure: the tool can use an AI assistant (Anthropic Claude via API) for explanation and decision support. The AI cannot calculate or change results; any AI-proposed assumption enters the assessment only after explicit user approval and is labelled 'ai_proposed_approved'. AI tools were also used in developing the software; the authors reviewed and tested the code.",
              "Data traceability: every Oman parameter carries its source organisation, URL, retrieval date and status; no value is presented as official unless sourced.",
              "Transparency: formulas, inputs and methods are reported for every indicator; calculations are verified by an automated test suite against independent closed-form and numpy-financial results.",
              "Privacy: project data stay in the user's session or files; only when the AI assistant is used are the current project's inputs and results sent to the AI provider.",
              "Responsibility: the users remain responsible for checking inputs, assumptions and conclusions before any investment decision."]:
        story.append(P("• " + t, B))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.8 * cm,
                            title=f"Feasibility assessment – {p.meta.name}", author=APP_NAME)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
