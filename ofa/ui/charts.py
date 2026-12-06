"""Plotly figures. Categorical hues in fixed order (validated reference palette); a single
y-axis per chart; units in every axis title; hover tooltips on every mark."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
POS, NEG, NEUTRAL = "#257de0", "#ec4647", "#9aa5ad"
TEXT, GRID = "#191919", "#E6EAED"


def _layout(fig: go.Figure, title: str, ytitle: str = "", xtitle: str = "", height: int = 360,
            legend: bool = True) -> go.Figure:
    fig.update_layout(title=dict(text=title, font=dict(size=15, color=TEXT), x=0, xanchor="left"),
                      height=height, margin=dict(l=10, r=10, t=50, b=10),
                      paper_bgcolor="white", plot_bgcolor="white",
                      font=dict(family="Source Sans Pro, sans-serif", size=12, color=TEXT),
                      showlegend=legend, hoverlabel=dict(bgcolor="white"),
                      legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="left", x=0),
                      barcornerradius=4)
    fig.update_yaxes(title=ytitle, gridcolor=GRID, zerolinecolor="#B8C2C9", tickformat=",.0f")
    fig.update_xaxes(title=xtitle, gridcolor=GRID, showgrid=False)
    return fig


def breakdown_bar(data: dict, title: str, unit: str = "OMR") -> go.Figure:
    items = sorted(((k, v) for k, v in data.items() if v and abs(v) > 1e-9), key=lambda kv: kv[1])
    total = sum(v for _, v in items) or 1
    fig = go.Figure(go.Bar(x=[v for _, v in items], y=[k for k, _ in items], orientation="h",
                           marker_color=SERIES[0],
                           text=[f"{v/total:.0%}" for _, v in items], textposition="outside",
                           hovertemplate="%{y}: %{x:,.0f} " + unit + "<extra></extra>"))
    _layout(fig, title, xtitle=unit, height=max(260, 34 * len(items) + 80), legend=False)
    fig.update_xaxes(tickformat=",.0f", showgrid=True)
    fig.update_yaxes(title="")
    return fig


def revenue_vs_cost(df: pd.DataFrame) -> go.Figure:
    op = df[df.operating_year > 0]
    fig = go.Figure()
    fig.add_bar(x=op.year, y=op.revenue, name="Revenue", marker_color=SERIES[0],
                hovertemplate="Year %{x}<br>Revenue: %{y:,.0f} OMR<extra></extra>")
    fig.add_bar(x=op.year, y=op.variable_opex, name="Variable OPEX", marker_color=SERIES[1],
                hovertemplate="Year %{x}<br>Variable OPEX: %{y:,.0f} OMR<extra></extra>")
    fig.add_bar(x=op.year, y=op.fixed_opex, name="Fixed OPEX", marker_color=SERIES[2],
                hovertemplate="Year %{x}<br>Fixed OPEX: %{y:,.0f} OMR<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.05)
    return _layout(fig, "Annual revenue vs operating costs", "OMR per year", "End of year (EOY)")


def annual_cash_flow(df: pd.DataFrame, col: str = "project_cash_flow",
                     title: str = "Annual project cash flow") -> go.Figure:
    colors = [POS if v >= 0 else NEG for v in df[col]]
    fig = go.Figure(go.Bar(x=df.year, y=df[col], marker_color=colors, name="Cash flow",
                           hovertemplate="Year %{x}<br>%{y:,.0f} OMR<extra></extra>"))
    _layout(fig, title, "OMR", "End of year (EOY 0 = project start)", legend=False)
    fig.update_xaxes(dtick=1 if len(df) <= 30 else 2)
    return fig


def cumulative_cash_flow(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_scatter(x=df.year, y=df.cumulative_project_cf, name="Cumulative (undiscounted)",
                    mode="lines+markers", line=dict(color=SERIES[0], width=2), marker=dict(size=8),
                    hovertemplate="Year %{x}<br>%{y:,.0f} OMR<extra></extra>")
    fig.add_scatter(x=df.year, y=df.cumulative_discounted_project_cf,
                    name="Cumulative (discounted)", mode="lines+markers",
                    line=dict(color=SERIES[1], width=2), marker=dict(size=8),
                    hovertemplate="Year %{x}<br>%{y:,.0f} OMR<extra></extra>")
    fig.add_hline(y=0, line_color="#7A8894", line_width=1)
    _layout(fig, "Cumulative project cash flow (payback where lines cross zero)", "OMR",
            "End of year (EOY 0 = project start)")
    fig.update_xaxes(dtick=1 if len(df) <= 30 else 2)
    return fig


PHASE_FILL = {"Project start": "#F3F5F7", "Investment": "#FDECEC", "Construction": "#FDECEC",
              "Commissioning & ramp-up": "#FFF6E0", "Operation": "#EAF3FC"}


def cash_flow_diagram(df: pd.DataFrame) -> go.Figure:
    """Engineering-economy cash-flow diagram on the EOY timeline: each year's cash flow split into
    investment, operating, tax and terminal components (stacked bars), net cash flow as a line,
    and the construction / commissioning / operation phases shaded."""
    from ..reporting.cashflow_statement import COMPONENTS, COMPONENT_COLOR, phase_spans
    fig = go.Figure()
    for name, f, _ in COMPONENTS:
        y = f(df).astype(float)
        if (y.abs() < 1e-6).all():
            continue
        fig.add_bar(x=df.year, y=y, name=name, marker_color=COMPONENT_COLOR[name],
                    customdata=df.phase,
                    hovertemplate="EOY %{x} (%{customdata})<br>" + name
                    + ": %{y:,.0f} OMR<extra></extra>")
    fig.add_scatter(x=df.year, y=df.project_cash_flow, name="Net project cash flow",
                    mode="lines+markers", line=dict(color=TEXT, width=1.5),
                    marker=dict(size=7, symbol="diamond"),
                    hovertemplate="EOY %{x}<br>Net cash flow: %{y:,.0f} OMR<extra></extra>")
    short = {"Project start": "Start", "Commissioning & ramp-up": "Ramp-up"}
    for i, (ph, a, b) in enumerate(phase_spans(df)):
        fig.add_vrect(x0=a - 0.5, x1=b + 0.5, fillcolor=PHASE_FILL.get(ph, "#F3F5F7"),
                      line_width=0, layer="below")
        narrow = (b - a + 1) * 30 < len(df) * 4      # stagger labels of short phases
        fig.add_annotation(x=(a + b) / 2, y=1.02 + (0.06 if narrow and i % 2 else 0), yref="paper",
                           text=short.get(ph, ph) if narrow else ph, showarrow=False,
                           font=dict(size=11, color="#4A5A66"))
    fig.update_layout(barmode="relative", bargap=0.25)
    _layout(fig, "Cash-flow diagram (end-of-year convention)", "OMR",
            "End of year (EOY 0 = project start)", height=460)
    fig.update_layout(margin=dict(l=10, r=10, t=90, b=10))
    fig.update_xaxes(dtick=1 if len(df) <= 30 else 2, range=[-0.6, float(df.year.max()) + 0.6])
    fig.add_hline(y=0, line_color="#7A8894", line_width=1)
    return fig


def unit_cost_bar(unit_cost: dict, unit: str, price=None, msp=None) -> go.Figure:
    items = [(k, v) for k, v in unit_cost.items() if v > 1e-9]
    fig = go.Figure()
    for i, (k, v) in enumerate(items):
        fig.add_bar(x=["Unit cost"], y=[v], name=k, marker_color=SERIES[i % len(SERIES)],
                    marker_line=dict(color="white", width=2),
                    hovertemplate=k + ": %{y:,.2f} OMR/" + unit + "<extra></extra>")
    fig.update_layout(barmode="stack")
    if price is not None:
        fig.add_hline(y=price, line_dash="dash", line_color=TEXT,
                      annotation_text=f"Selling price {price:,.2f}", annotation_position="top left")
    if msp is not None:
        fig.add_hline(y=msp, line_dash="dot", line_color=SERIES[6],
                      annotation_text=f"MSP {msp:,.2f}", annotation_position="bottom left")
    _layout(fig, f"Unit cost build-up (OMR/{unit} saleable)", f"OMR/{unit}", height=420)
    fig.update_yaxes(tickformat=",.2f")
    fig.update_layout(legend=dict(orientation="v", x=1.02, y=1, xanchor="left", yanchor="top"))
    return fig


def _wrap(s: str, n: int = 18) -> str:
    words, lines, cur = str(s).split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return "<br>".join(lines)


def grouped_metric(labels, values, title, ytitle, fmt=",.0f", colors=None) -> go.Figure:
    labels = [_wrap(l) for l in labels]
    colors = colors or [SERIES[i % len(SERIES)] for i in range(len(labels))]
    fig = go.Figure(go.Bar(x=labels, y=values, marker_color=colors,
                           text=[("—" if v is None else format(v, fmt)) for v in values],
                           textposition="outside",
                           hovertemplate="%{x}: %{y:" + fmt + "}<extra></extra>"))
    _layout(fig, title, ytitle, legend=False)
    fig.update_yaxes(tickformat=fmt)
    return fig


def tornado(df: pd.DataFrame, base: float, metric_label: str, unit: str) -> go.Figure:
    """df columns: parameter, low_value, high_value, low_label, high_label (sorted by swing)."""
    d = df.iloc[::-1]
    fig = go.Figure()
    fig.add_bar(y=d.parameter, x=d.low_value - base, base=base, orientation="h",
                name="Parameter decreased", marker_color=SERIES[1],
                customdata=d.low_label, hovertemplate="%{y} (%{customdata})<br>"
                + metric_label + ": %{x:,.0f}<extra></extra>")
    fig.add_bar(y=d.parameter, x=d.high_value - base, base=base, orientation="h",
                name="Parameter increased", marker_color=SERIES[0],
                customdata=d.high_label, hovertemplate="%{y} (%{customdata})<br>"
                + metric_label + ": %{x:,.0f}<extra></extra>")
    fig.add_vline(x=base, line_color=TEXT, line_width=1,
                  annotation_text=f"Base {base:,.0f}", annotation_position="top")
    fig.update_layout(barmode="overlay")
    _layout(fig, f"Tornado diagram: {metric_label}", "", unit, height=max(360, 46 * len(d) + 160))
    fig.update_xaxes(tickformat=",.0f", showgrid=True)
    return fig


def spider(df: pd.DataFrame, metric_label: str, unit: str, fmt=",.0f") -> go.Figure:
    """df columns: parameter, change (fraction), value."""
    fig = go.Figure()
    for i, (name, g) in enumerate(df.groupby("parameter", sort=False)):
        fig.add_scatter(x=g.change * 100, y=g.value, name=name, mode="lines+markers",
                        line=dict(color=SERIES[i % len(SERIES)], width=2), marker=dict(size=8),
                        hovertemplate=name + "<br>%{x:+.0f} %: %{y:" + fmt + "}<extra></extra>")
    _layout(fig, f"Sensitivity of {metric_label}", unit, "Change in parameter (%)", height=460)
    fig.update_yaxes(tickformat=fmt)
    return fig
