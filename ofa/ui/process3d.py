"""Interactive 3D isometric process flow diagram (Plotly): main equipment drawn as flat-shaded solids with
outlines, on concrete pads, connected by an overhead pipe rack, laid out in process order.

It is a screening sketch, not a plot plan: shapes show what each item is (column, reactor, exchanger...),
vessel and column dimensions follow their size inputs, other items use nominal sizes. Hovering an item shows
its size, cost and source. Items without a cost (quotation needed) are drawn in sand colour.
The view is an orthographic (isometric) projection; it can be rotated with the mouse.
"""
from __future__ import annotations

import math

import numpy as np
import plotly.graph_objects as go

STEEL, TEAL, SAND, DARK, PIPE = "#9FB3B0", "#0F6B5C", "#E3A857", "#3E4A48", "#C8873A"
GROUND, PAD, EDGE, UTIL = "#EEF3F1", "#D6DFDC", "#2F3B39", "#3F7CAC"
# flat, vector-like shading: strong ambient light, no specular highlights
FLAT = dict(ambient=0.78, diffuse=0.45, specular=0.0, roughness=1.0, fresnel=0.0)
LIGHT_POS = dict(x=-1000, y=-2000, z=3000)
_EDGES: list = []          # outline segments collected while drawing; added as one trace per figure


def _edge(pts, closed=False):
    P = [tuple(map(float, q)) for q in pts]
    if closed:
        P.append(P[0])
    _EDGES.extend(P + [(None, None, None)])
KIND_COLOR = {"column": "#7FA7A0", "reactor": "#4E8C7F", "heat_exchanger": "#5FA6B8", "furnace": "#B5654A",
              "pump": "#3F7CAC", "motor": "#3F7CAC", "compressor": "#2E6E9E", "tank": "#A9BDB9",
              "sphere": "#C9D6D3", "vessel_vertical": "#8FAAA5", "vessel_horizontal": "#8FAAA5",
              "crusher": "#8C7A6B", "screen": "#8C7A6B", "conveyor": "#6E6E6E", "dryer": "#B8A98F",
              "clarifier": "#7BA7B7", "kiln": "#A0522D", "cooling_tower": "#B0BEC5", "boiler": "#B5654A",
              "electrolyser": "#3D8B7D", "extruder": "#5B7F95", "packaging": "#7E8C8A", "silo": "#BFC8C6",
              "filter": "#6D8F89", "membrane": "#5FA6B8", "granulator": "#A08060", "other": "#9AA5A3"}


# ---------------------------------------------------------------------------------------------- primitives
def _frustum(p0, p1, r0, r1, color, n=24, name="", opacity=1.0, outline=True):
    """Closed truncated cone between points p0 and p1 (any axis)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    ax = p1 - p0
    ax = ax / (np.linalg.norm(ax) or 1.0)
    ref = np.array([0, 0, 1.0]) if abs(ax[2]) < 0.9 else np.array([1.0, 0, 0])
    u = np.cross(ax, ref)
    u /= np.linalg.norm(u)
    v = np.cross(ax, u)
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    ring0 = p0 + r0 * (np.outer(np.cos(t), u) + np.outer(np.sin(t), v))
    ring1 = p1 + r1 * (np.outer(np.cos(t), u) + np.outer(np.sin(t), v))
    pts = np.vstack([ring0, ring1, p0, p1])
    I, J, K = [], [], []
    for k in range(n):
        a, b = k, (k + 1) % n
        I += [a, b]
        J += [b, n + b]
        K += [n + a, n + a]
        I += [2 * n, 2 * n + 1]
        J += [b, n + a]
        K += [a, n + b]
    if outline and opacity >= 1.0:
        if r0 > 0.12:
            _edge(ring0, closed=True)
        if r1 > 0.12:
            _edge(ring1, closed=True)
    return go.Mesh3d(x=pts[:, 0], y=pts[:, 1], z=pts[:, 2], i=I, j=J, k=K, color=color, opacity=opacity,
                     flatshading=True, hoverinfo="skip", name=name, showscale=False,
                     lighting=FLAT, lightposition=LIGHT_POS)


def _cyl(p0, p1, r, color, **kw):
    return _frustum(p0, p1, r, r, color, **kw)


def _sphere(c, r, color, n=14):
    th, ph = np.meshgrid(np.linspace(0, 2 * math.pi, n), np.linspace(0, math.pi, n // 2 + 1))
    x = c[0] + r * np.cos(th) * np.sin(ph)
    y = c[1] + r * np.sin(th) * np.sin(ph)
    z = c[2] + r * np.cos(ph)
    return go.Mesh3d(x=x.ravel(), y=y.ravel(), z=z.ravel(), alphahull=0, color=color, hoverinfo="skip",
                     flatshading=True, lighting=FLAT, lightposition=LIGHT_POS, showscale=False)


def _box(c, dx, dy, dz, color, z0=None, outline=True):
    x0, y0 = c[0] - dx / 2, c[1] - dy / 2
    z0 = c[2] if z0 is None else z0
    X = [x0, x0 + dx, x0 + dx, x0, x0, x0 + dx, x0 + dx, x0]
    Y = [y0, y0, y0 + dy, y0 + dy, y0, y0, y0 + dy, y0 + dy]
    Z = [z0] * 4 + [z0 + dz] * 4
    if outline:
        V = list(zip(X, Y, Z))
        _edge(V[:4], closed=True)
        _edge(V[4:], closed=True)
        for q in range(4):
            _edge([V[q], V[q + 4]])
    return go.Mesh3d(x=X, y=Y, z=Z, i=[7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2], j=[3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3],
                     k=[0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6], color=color, flatshading=True, hoverinfo="skip",
                     lighting=FLAT, lightposition=LIGHT_POS, showscale=False)


def _beam(p0, p1, w, color):
    """Thin inclined slab (conveyor belt) from p0 to p1."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    side = np.cross(d, [0, 0, 1.0])
    side = side / (np.linalg.norm(side) or 1.0) * w / 2
    up = np.array([0, 0, 0.12])
    pts = [p0 - side, p1 - side, p1 + side, p0 + side]
    pts += [q + up for q in pts]
    P = np.array(pts)
    _edge(P[4:], closed=True)
    return go.Mesh3d(x=P[:, 0], y=P[:, 1], z=P[:, 2], i=[7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2],
                     j=[3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3], k=[0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6], color=color,
                     flatshading=True, lighting=FLAT, lightposition=LIGHT_POS, hoverinfo="skip", showscale=False)


def _line(pts, color=PIPE, width=5, dash=None):
    P = np.array(pts, float)
    return go.Scatter3d(x=P[:, 0], y=P[:, 1], z=P[:, 2], mode="lines", hoverinfo="skip", showlegend=False,
                        line=dict(color=color, width=width, dash=dash))


# ---------------------------------------------------------------------------------------------- shapes per kind
def _dims(item) -> tuple[float, float]:
    """(diameter, height) in metres for vessels/columns/tanks from their size inputs, else nominal."""
    p = item.get("params") or {}
    if "diameter" in p:
        d = float(p["diameter"])
        h = float(p.get("height", p.get("length", 3 * d)))
        return min(max(d, 0.5), 8.0), min(max(h, 1.0), 60.0)
    if "volume" in p:
        v = float(p["volume"])
        d = (4 * v / (math.pi * 0.8)) ** (1 / 3)            # height = 0.8 diameter (squat storage tank)
        return min(max(d, 1.2), 16.0), min(max(0.8 * d, 1.2), 13.0)
    return 0.0, 0.0


def shape(item, x, y, color):
    """List of traces for one item at (x, y); returns (traces, top z, footprint radius)."""
    k = item.get("kind", "other")
    d, h = _dims(item)
    T = []
    if k == "column":
        r = d / 2 or 0.8
        h = h or 18
        T += [_cyl((x, y, 0), (x, y, h), r, color), _sphere((x, y, h), r, color)]
        for z in np.arange(1.5, h, max(h / 8, 1.5)):                       # platforms
            T.append(_cyl((x, y, z), (x, y, z + 0.08), r * 1.35, DARK, n=20, opacity=0.6))
        return T, h + r, r * 1.4
    if k in ("reactor", "vessel_vertical", "dryer", "filter"):
        r, h = (d / 2 or 1.0), (h or 3.5)
        z0 = 1.0
        T += [_cyl((x, y, z0), (x, y, z0 + h), r, color), _sphere((x, y, z0 + h), r * 0.98, color),
              _sphere((x, y, z0), r * 0.98, color)]
        for a in (0, 2.1, 4.2):                                             # legs
            T.append(_line([(x + r * math.cos(a), y + r * math.sin(a), 0), (x + r * math.cos(a), y + r * math.sin(a), z0)],
                           DARK, 4))
        if k == "reactor":
            T += [_box((x, y, z0 + h + r), 0.6, 0.6, 0.7, DARK), _line([(x, y, z0 + h + r), (x, y, z0 + 0.4)], DARK, 3)]
        if k == "dryer":
            T.append(_frustum((x, y, z0), (x, y, z0 - 0.9), r, 0.2, color))
        return T, z0 + h + r + 0.8, r
    if k in ("vessel_horizontal", "boiler"):
        r = d / 2 or 1.0
        L = h or 5.0
        zc = r + 0.6
        T += [_cyl((x - L / 2, y, zc), (x + L / 2, y, zc), r, color), _sphere((x - L / 2, y, zc), r * 0.98, color),
              _sphere((x + L / 2, y, zc), r * 0.98, color)]
        T += [_box((x - L / 3, y, 0), 0.4, 2 * r, zc, DARK), _box((x + L / 3, y, 0), 0.4, 2 * r, zc, DARK)]
        if k == "boiler":
            T.append(_cyl((x + L / 2 - 0.5, y, zc), (x + L / 2 - 0.5, y, zc + 6), 0.35, DARK))
        return T, 2 * r + 0.6 + (6 if k == "boiler" else 0), L / 2 + r
    if k == "heat_exchanger":
        zc, L = 1.2, 5.0
        T += [_cyl((x - L / 2, y, zc), (x + L / 2, y, zc), 0.55, color),
              _cyl((x - L / 2 - 0.6, y, zc), (x - L / 2, y, zc), 0.65, TEAL),
              _cyl((x + L / 2, y, zc), (x + L / 2 + 0.4, y, zc), 0.62, TEAL),
              _cyl((x - 1.5, y, zc), (x - 1.5, y, zc + 1.0), 0.15, DARK),
              _cyl((x + 1.5, y, zc), (x + 1.5, y, zc - 1.2), 0.15, DARK)]
        return T, zc + 1.2, L / 2 + 0.8
    if k == "furnace":
        T += [_box((x, y, 0), 4.5, 3.0, 5.0, color), _cyl((x, y, 5.0), (x, y, 14.0), 0.5, DARK)]
        return T, 14.5, 2.8
    if k in ("pump", "motor"):
        T += [_box((x, y, 0), 1.6, 0.8, 0.3, DARK), _cyl((x - 0.6, y, 0.65), (x + 0.1, y, 0.65), 0.35, color),
              _cyl((x + 0.1, y, 0.65), (x + 0.75, y, 0.65), 0.28, "#2E5C8A")]
        return T, 1.3, 1.0
    if k == "compressor":
        T += [_box((x, y, 0), 5.0, 2.4, 0.6, DARK), _cyl((x - 2.0, y, 1.6), (x + 0.6, y, 1.6), 1.0, color),
              _box((x + 1.6, y, 0.6), 1.6, 1.6, 1.8, "#2E5C8A")]
        return T, 3.0, 2.8
    if k == "tank":
        r, hh = (d / 2 or 3.0), (h or 5.0)
        if not (item.get("params") or {}).get("volume"):
            r, hh = 3.0, 5.0
        T += [_cyl((x, y, 0), (x, y, hh), r, color), _frustum((x, y, hh), (x, y, hh + r * 0.25), r, 0.05, color)]
        return T, hh + r * 0.25 + 0.5, r
    if k == "sphere":
        r = (d / 2 if d else 5.0)
        for a in np.linspace(0, 2 * math.pi, 6, endpoint=False):
            T.append(_line([(x + r * 0.8 * math.cos(a), y + r * 0.8 * math.sin(a), 0),
                            (x + r * 0.8 * math.cos(a), y + r * 0.8 * math.sin(a), r)], DARK, 4))
        T.append(_sphere((x, y, r + 1.0), r, color))
        return T, 2 * r + 1.0, r
    if k == "crusher":
        T += [_box((x, y, 0), 2.4, 2.0, 2.0, color), _frustum((x, y, 3.4), (x, y, 2.0), 1.6, 0.6, DARK)]
        return T, 3.6, 1.6
    if k == "screen":
        T += [_box((x, y, 0), 0.3, 1.8, 1.0, DARK), _beam((x - 2.0, y, 2.0), (x + 2.0, y, 1.2), 1.8, color)]
        return T, 2.3, 2.2
    if k == "conveyor":
        T += [_beam((x - 3.5, y, 0.6), (x + 3.5, y, 4.0), 1.0, color), _box((x + 3.0, y, 0), 0.3, 1.0, 3.8, DARK)]
        return T, 4.3, 3.7
    if k == "clarifier":
        r = 6.0
        if (item.get("params") or {}).get("area"):
            r = min(max(math.sqrt(float(item["params"]["area"]) / math.pi), 2.0), 15.0)
        T += [_cyl((x, y, 0), (x, y, 2.5), r, color), _cyl((x, y, 2.5), (x, y, 3.0), 0.5, DARK)]
        return T, 3.2, r
    if k in ("kiln", "granulator"):
        L, r = (14.0, 1.4) if k == "kiln" else (8.0, 1.6)
        T += [_cyl((x - L / 2, y, r + 1.4), (x + L / 2, y, r + 0.6), r, color)]
        for xx in (-L / 3, L / 3):
            T.append(_box((x + xx, y, 0), 0.8, 2 * r + 0.4, r + 0.6, DARK))
        T.append(_box((x - L / 2 - 1.0, y, 0), 1.6, 2.4, 2 * r + 2.0, "#7A6A5A"))
        return T, 2 * r + 2.2, L / 2 + 1.5
    if k == "cooling_tower":
        T += [_frustum((x, y, 0), (x, y, 3.5), 3.2, 2.6, color), _cyl((x, y, 3.5), (x, y, 4.6), 2.4, "#90A4AE"),
              _cyl((x, y, 4.6), (x, y, 4.9), 1.2, DARK)]
        return T, 5.2, 3.3
    if k == "silo":
        r, hh = 2.2, 9.0
        T += [_cyl((x, y, 3.0), (x, y, 3.0 + hh), r, color), _frustum((x, y, 3.0), (x, y, 1.0), r, 0.3, color),
              _frustum((x, y, 3.0 + hh), (x, y, 3.8 + hh), r, 0.3, color)]
        for a in (0.8, 2.4, 3.9, 5.5):
            T.append(_line([(x + r * math.cos(a), y + r * math.sin(a), 0), (x + r * math.cos(a), y + r * math.sin(a), 3.0)],
                           DARK, 5))
        return T, 4.3 + hh, r
    if k == "electrolyser":
        for j in range(4):                                                   # stack modules
            T.append(_box((x - 4.2 + 2.8 * j, y, 0), 2.2, 3.2, 2.8, color))
            T.append(_box((x - 4.2 + 2.8 * j, y, 2.8), 1.6, 2.6, 0.35, "#2F6F63"))
        T.append(_box((x, y + 2.6, 0), 11.0, 0.7, 0.8, DARK))                 # DC busbar / headers
        T.append(_box((x + 6.6, y, 0), 1.8, 2.4, 2.6, "#5E6E6C"))             # rectifier / transformer
        return T, 3.6, 6.0
    if k == "extruder":
        T += [_box((x, y, 0), 7.0, 1.4, 1.0, DARK), _cyl((x - 3.0, y, 1.5), (x + 3.0, y, 1.5), 0.4, color),
              _frustum((x - 2.6, y, 3.4), (x - 2.6, y, 1.9), 0.9, 0.25, "#7E8C8A")]
        return T, 3.6, 3.6
    if k == "packaging":
        T += [_box((x, y, 0), 8.0, 2.0, 1.2, color), _box((x - 2.5, y, 1.2), 1.6, 1.6, 1.4, DARK),
              _box((x + 2.0, y, 1.2), 1.2, 1.4, 0.9, "#5E6E6C")]
        return T, 2.8, 4.1
    if k == "membrane":
        for j in range(3):
            for m in range(2):
                T.append(_cyl((x - 3, y - 0.5 + m, 0.6 + 0.6 * j), (x + 3, y - 0.5 + m, 0.6 + 0.6 * j), 0.22, color))
        T.append(_box((x, y, 0), 6.4, 1.8, 0.3, DARK))
        return T, 2.6, 3.4
    T.append(_box((x, y, 0), 3.0, 2.4, 2.4, color))
    return T, 2.8, 1.8


# ---------------------------------------------------------------------------------------------- figure
def _hover(r) -> str:
    p = r.get("params") or {}
    size = ", ".join(f"{k} {v:g}" for k, v in p.items()) or "size by supplier"
    if r.get("delivered_usd"):
        cost = f"{r['delivered_usd']:,.0f} USD delivered ({r.get('status', '')})"
    else:
        cost = "No cost yet: quotation needed"
    src = (r.get("source") or "")[:110]
    return (f"<b>{r['name']}</b> × {r.get('quantity', 1)}<br>Type: {r.get('kind', '')}<br>Size: {size}"
            f"<br>Cost: {cost}<br><i>{src}</i>")


def layout_positions(rows: list[dict]) -> list[tuple[float, float]]:
    """Process order along x (one bay per step), items of the same step side by side along y."""
    steps = sorted({int(r.get("step", 0)) for r in rows})
    pos, bay = [], {s: 0 for s in steps}
    xs = {s: i * 16.0 for i, s in enumerate(steps)}
    for r in rows:
        s = int(r.get("step", 0))
        pos.append((xs[s], bay[s] * 11.0))
        bay[s] += 1
    return pos


def _aspect(gx, gy, zmax, k=2.6):
    """True-scale aspect ratio, enlarged so the orthographic view fills the frame."""
    ex, ey, ez = gx[1] - gx[0], gy[1] - gy[0], max(zmax, 1.0)
    m = max(ex, ey)
    return dict(x=k * ex / m, y=k * ey / m, z=k * ez / m)


def figure(rows: list[dict], step_names: list[str] | None = None, title: str = "", height: int = 620) -> go.Figure:
    """Isometric, flat-shaded 3D process flow diagram of the included equipment rows."""
    rows = [r for r in rows if r.get("include", True)]
    fig = go.Figure()
    if not rows:
        return fig
    _EDGES.clear()
    pos = layout_positions(rows)
    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    pad = 10
    rack_y, rack_z = max(ys) + 8.0, 7.5
    gx = [min(xs) - pad, max(xs) + pad]
    gy = [min(ys) - 12, rack_y + 5]
    fig.add_trace(go.Mesh3d(x=[gx[0], gx[1], gx[1], gx[0]], y=[gy[0], gy[0], gy[1], gy[1]], z=[-0.06] * 4,
                            i=[0, 0], j=[1, 2], k=[2, 3], color=GROUND, opacity=1.0, hoverinfo="skip",
                            flatshading=True, lighting=FLAT, showscale=False))
    # light site grid (8 m)
    grid = []
    for gxv in np.arange(math.ceil(gx[0] / 8) * 8, gx[1], 8):
        grid += [(gxv, gy[0], -0.04), (gxv, gy[1], -0.04), (None, None, None)]
    for gyv in np.arange(math.ceil(gy[0] / 8) * 8, gy[1], 8):
        grid += [(gx[0], gyv, -0.04), (gx[1], gyv, -0.04), (None, None, None)]
    G = np.array(grid, dtype=object)
    fig.add_trace(go.Scatter3d(x=G[:, 0], y=G[:, 1], z=G[:, 2], mode="lines", hoverinfo="skip", showlegend=False,
                               line=dict(color="#D3DDDA", width=1)))
    tops, hx, hy, hz, text, labels, foots = [], [], [], [], [], [], []
    for r, (x, y) in zip(rows, pos):
        base = KIND_COLOR.get(r.get("kind", "other"), STEEL)
        color = base if r.get("delivered_usd") else SAND
        traces, top, foot = shape(r, x, y, color)
        fp = min(foot, 7.5) * 2 + 1.2
        fig.add_trace(_box((x, y, -0.04), fp, min(fp, 9.0), 0.18, PAD))           # concrete pad
        for t in traces:
            fig.add_trace(t)
        tops.append(top)
        foots.append(foot)
        hx.append(x)
        hy.append(y)
        hz.append(top / 2)
        text.append(_hover(r))
        nm = r["name"] if len(r["name"]) < 26 else r["name"][:24] + "…"
        labels.append(nm + (f" ×{r['quantity']}" if r.get("quantity", 1) > 1 else ""))
    by_step: dict[int, list[int]] = {}
    for i, r in enumerate(rows):
        by_step.setdefault(int(r.get("step", 0)), []).append(i)
    order = sorted(by_step)
    # overhead pipe rack: process line (copper) and utility header (blue) on steel supports
    x0, x1 = min(xs) - 4, max(xs) + 4
    fig.add_trace(_cyl((x0, rack_y, rack_z), (x1, rack_y, rack_z), 0.28, PIPE, n=10))
    fig.add_trace(_cyl((x0, rack_y + 1.0, rack_z), (x1, rack_y + 1.0, rack_z), 0.22, UTIL, n=10))
    for sx in np.arange(x0, x1 + 0.1, 8.0):
        fig.add_trace(_line([(sx, rack_y - 0.6, 0), (sx, rack_y - 0.6, rack_z - 0.35), (sx, rack_y + 1.6, rack_z - 0.35),
                             (sx, rack_y + 1.6, 0)], DARK, 4))
    # flow arrows along the rack, one between each pair of consecutive steps
    for a, b in zip(order, order[1:]):
        cx = (hx[by_step[a][0]] + hx[by_step[b][0]]) / 2
        fig.add_trace(_frustum((cx - 0.9, rack_y, rack_z + 1.0), (cx + 0.9, rack_y, rack_z + 1.0), 0.55, 0.04, PIPE,
                               n=12))
    # every item: side nozzle, riser and branch to the rack (process items) or utility header (cooling tower etc.)
    for i, r in enumerate(rows):
        x, y, foot = hx[i], hy[i], foots[i]
        zc = min(max(tops[i] * 0.35, 0.9), 3.5)
        side = y + min(foot, 4.0)
        fig.add_trace(_cyl((x + 0.9, side - 0.35, zc), (x + 0.9, side + 0.45, zc), 0.2, DARK, n=10))   # nozzle
        util = r.get("kind") in ("cooling_tower", "boiler")
        col, ry = (UTIL, rack_y + 1.0) if util else (PIPE, rack_y)
        fig.add_trace(_line([(x + 0.9, side + 0.45, zc), (x + 0.9, side + 1.2, zc), (x + 0.9, side + 1.2, rack_z),
                             (x + 0.9, ry, rack_z)], col, 5))
    # step names on the ground, in front of the rack
    if step_names:
        sx = {s_: hx[by_step[s_][0]] for s_ in order}
        fig.add_trace(go.Scatter3d(x=[sx[s_] for s_ in order], y=[min(ys) - 8.5] * len(order), z=[0.1] * len(order),
                                   mode="text", text=[f"{s_ + 1}. {step_names[s_]}" if s_ < len(step_names) else f"Step {s_ + 1}"
                                                      for s_ in order],
                                   textfont=dict(size=11, color=TEAL), hoverinfo="skip", showlegend=False))
    # all outlines in one trace (vector-illustration look)
    if _EDGES:
        E_ = np.array(_EDGES, dtype=object)
        fig.add_trace(go.Scatter3d(x=E_[:, 0], y=E_[:, 1], z=E_[:, 2], mode="lines", hoverinfo="skip", showlegend=False,
                                   line=dict(color=EDGE, width=1.6)))
        _EDGES.clear()
    # hover markers + labels
    fig.add_trace(go.Scatter3d(x=hx, y=hy, z=hz, mode="markers", marker=dict(size=14, color="rgba(0,0,0,0)"),
                               hovertext=text, hoverinfo="text", showlegend=False, name="equipment"))
    fig.add_trace(go.Scatter3d(x=hx, y=hy, z=[t + 1.2 for t in tops], mode="text", text=labels,
                               textfont=dict(size=10, color=DARK), hoverinfo="skip", showlegend=False))
    fig.update_layout(
        title=dict(text=title, font=dict(color=TEAL, size=16)), height=height, showlegend=False,
        margin=dict(l=0, r=0, t=40 if title else 10, b=0), paper_bgcolor="rgba(0,0,0,0)",
        scene=dict(aspectmode="manual", aspectratio=_aspect(gx, gy, max(tops + [rack_z + 2])), xaxis=dict(visible=False), yaxis=dict(visible=False),
                   zaxis=dict(visible=False), bgcolor="rgba(0,0,0,0)",
                   camera=dict(projection=dict(type="orthographic"), eye=dict(x=-0.62, y=-0.62, z=0.5),
                               up=dict(x=0, y=0, z=1))),
        hoverlabel=dict(bgcolor="white", font_size=12))
    return fig
