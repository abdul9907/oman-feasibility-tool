"""Interactive 3D view of a plant: every machine at its own size, set out like a real site.

Raw-material stores stand on the left, the process in the middle in the order of the process steps (light machines in a hall
drawn cut open, tall and hot equipment outdoors behind it), product stores on the right and the utilities at the back. Pipes
(liquids and gases) or belts (solids) show the way of the material. A lorry and people give the scale.

It is a screening layout, not a plot plan: sizes follow the equipment list, distances are normal walkways. Items drawn in
sand colour have no cost yet. The view is isometric and can be turned and zoomed; hovering shows size, cost and source.
"""
from __future__ import annotations

import math

import numpy as np
import plotly.graph_objects as go

from ..costing.equipment_list import STATUS_ERROR, STATUS_FACTOR, STATUS_MISSING
from . import machines
from .mesh import BLACK, CONCRETE, DARK, GREY, LIGHT, ORANGE, SAND, WHITE, YELLOW, Mesh

EDGE, PIPE, UTIL, GROUND, SLAB, ROAD = "#55626C", "#D9822B", "#3F7CAC", "#E7ECE4", "#DDE1E1", "#A7ADB1"
MAX_UNITS = 8

STORES = {"tank", "silo", "silo_c", "bullet", "cryo", "sphere", "dome", "building", "coldroom", "coldroom_s", "pile", "yard", "tankrow",
          "cylrack", "loadbay", "hopper"}
FLUID_STORES = {"tank", "bullet", "cryo", "sphere", "tankrow"}      # piped, also in a plant that moves its product on belts
# machines that stand in a hall, and equipment that stands in the open; the others follow the majority
INDOOR = {"disperser", "beadmill", "rollerfloor", "ribbon", "drumblend", "planetary", "doser", "hopper_s", "packline", "vffs", "bottling",
          "bfs", "tabletpress", "bagging", "palletiser", "extruder", "extruder_s", "imm", "blowm", "filmtower", "printer", "converting", "loom",
          "loomrow", "winder", "washline", "paperm", "hotpress", "spinprep", "assembly", "overhead", "deboner", "kettle", "dough", "cooker_m",
          "vatline", "roaster", "press_line", "press", "cnc", "weld", "robot", "drawline", "extpress", "bathline", "crane", "rolling", "galv",
          "caster", "eaf", "ladle", "box_m", "box_s", "autoclave", "fbd_v", "tunnel", "fbd", "drumdryer", "filterpress", "centrifuge", "decanter",
          "screwpress", "plate_hx", "ro", "vessel_pair", "electrolyser", "gangsaw", "benches", "blockm", "racks", "pelletmill", "potline", "cells",
          "furnace_s", "conveyor_f", "baler", "pulper", "glassfurn", "screwc", "reactor_m", "coater"}
OUTDOOR = {"column", "column_p", "furnace", "reformer", "preheater", "kiln", "kiln_s", "shaftkiln", "prill", "spray", "coldbox", "cooling", "flare",
           "clarifier", "pond", "basin", "windrow", "vrm", "multitube", "fluidbed", "sphere", "aircooler", "baghouse", "flash", "solvext",
           "batchplant", "jig", "flotation", "dome", "pile", "yard", "bullet", "cryo", "building", "tankrow", "ahu"}
# helpers beside the main line: the product does not pass through them
AUX = {"baghouse", "blower", "compressor_s", "crane", "ahu", "cooling", "boiler", "boiler_h", "genset", "transformer", "flare", "chiller", "skid",
       "cyclone", "carbon_bed", "clar_rect", "basin", "hopper"}
SOLID_WAY = {"crusher", "ballmill", "vrm", "screen", "conveyor", "kiln", "kiln_s", "shaftkiln", "preheater", "press_line", "press", "assembly", "imm",
             "extruder", "loom", "loomrow", "paperm", "bagging", "tunnel", "blockm", "gangsaw", "racks", "rolling", "caster", "eaf", "cnc", "weld",
             "overhead", "dough", "deboner", "hotpress", "winder", "spinprep", "washline", "conveyor_f", "roaster", "printer", "converting",
             "drumblend", "pelletmill", "pan", "elevator", "pile", "yard", "silo_c", "batchplant", "benches", "jig", "windrow", "baler", "fbd",
             "filmtower", "blowm", "extpress", "drawline", "bathline", "galv", "robot", "furnace_s", "crane", "ribbon", "vffs", "tabletpress"}


class Block:
    """All drawn units of one line of the equipment list, as one mesh standing on (0, 0)."""

    def __init__(self, row: dict, number: int):
        self.row, self.no, self.kind = row, number, row.get("kind") or "other"
        self.step = int(row.get("step", 0) or 0)
        unit, (self.l, self.w, self.h, self.scale) = machines.draw(row)
        n = max(int(row.get("quantity") or 1), 1)
        self.drawn = min(n, MAX_UNITS if len(unit.f) < 1500 else 4)
        x0, x1, y0, y1, _, top = unit.bounds()
        ul, uw = x1 - x0, y1 - y0
        gap = min(max(0.3 * min(ul, uw), 0.9), 4.0)
        cols = self._columns(ul + gap, uw + gap)
        rows = math.ceil(self.drawn / cols)
        self.mesh = Mesh()
        self.bl, self.bw, self.top = cols * (ul + gap) - gap, rows * (uw + gap) - gap, top
        for i in range(self.drawn):
            cx, cy = i % cols, i // cols
            self.mesh.place(unit, -self.bl / 2 + ul / 2 + cx * (ul + gap) - (x0 + x1) / 2, -self.bw / 2 + uw / 2 + cy * (uw + gap) - (y0 + y1) / 2)
        self.bund = self.kind in ("tank", "bullet") and self.l > 2.2
        if self.bund:                                                # spill wall around the tanks
            e = min(max(0.18 * self.w, 0.8), 3.0)
            self.bl, self.bw = self.bl + 2 * e, self.bw + 2 * e
            for s in (-1, 1):
                self.mesh.box(0, s * self.bw / 2, 0, self.bl, 0.2, 0.7, CONCRETE)
                self.mesh.box(s * self.bl / 2, 0, 0, 0.2, self.bw, 0.7, CONCRETE)
        self.x = self.y = 0.0
        self.aisle = 0.0
        self.zone = ""

    def _columns(self, a, b):
        best, choice = None, 1
        for c in range(1, self.drawn + 1):
            r = math.ceil(self.drawn / c)
            l, w = c * a, r * b
            cost = max(l / w, w / l) + 0.6 * (c * r - self.drawn)
            if best is None or cost < best - 1e-9:
                best, choice = cost, c
        return choice

    def label(self) -> str:
        name = self.row["name"]
        name = name if len(name) < 30 else name[:28].rstrip() + "…"
        n = int(self.row.get("quantity") or 1)
        return f"{self.no}. {name}" + (f" ×{n}" if n > 1 else "")


# ------------------------------------------------------------------------------------------------ layout
def _pack(blocks: list, width: float, aisle: float, serpentine: bool = True):
    """Rows of blocks from the back (large y) to the front; returns (width, depth) with the origin at the front-left corner."""
    rows, cur, used = [], [], 0.0
    for b in blocks:
        need = b.bl + (aisle if cur else 0)
        if cur and used + need > width:
            rows.append(cur)
            cur, used, need = [], 0.0, b.bl
        cur.append(b)
        used += need
    if cur:
        rows.append(cur)
    wide = max(sum(b.bl for b in r) + aisle * (len(r) - 1) for r in rows)
    depth = sum(max(b.bw for b in r) + aisle for r in rows)
    y = depth
    for k, r in enumerate(rows):
        d = max(b.bw for b in r)
        seq = r if k % 2 == 0 or not serpentine else r[::-1]
        free = (wide - sum(b.bl for b in r) - aisle * (len(r) - 1))
        x = 0.0 if k % 2 == 0 or not serpentine else free
        for b in seq:
            b.x, b.y, b.aisle = x + b.bl / 2, y - d / 2, y - d - aisle / 2
            x += b.bl + aisle
        y -= d + aisle
    return wide, depth


def _fit(blocks: list, aisle: float, depth: float = 0.0, aspect: float = 1.7):
    """Pack to about ``aspect`` (length to depth), or into a given depth."""
    if not blocks:
        return 0.0, 0.0
    lo, area = max(b.bl for b in blocks), sum((b.bl + aisle) * (b.bw + aisle) for b in blocks)
    if not depth:
        return _pack(blocks, max(lo, math.sqrt(area * aspect)), aisle)
    w, out = lo, None
    for _ in range(30):
        out = _pack(blocks, w, aisle)
        if out[1] <= depth * 1.05:
            break
        w *= 1.2
    return out


def _shift(blocks, dx, dy, zone):
    for b in blocks:
        b.x, b.y, b.aisle, b.zone = b.x + dx, b.y + dy, b.aisle + dy, zone


def arrange(rows: list[dict], view: str = "site") -> dict:
    """Blocks with positions, the hall rectangle and the site limits."""
    blocks = [Block(r, i + 1) for i, r in enumerate(rows)]
    main = [b for b in blocks if b.step >= 0]
    last = max((b.step for b in main), default=0)
    first = min((b.step for b in main), default=0)
    raw = [b for b in main if b.kind in STORES and b.step == first and last > first]
    goods = [b for b in main if b.kind in STORES and b.step == last and last > first]
    process = [b for b in main if b not in raw and b not in goods]
    if not process:
        process, raw = raw or goods, [] if raw else raw
        goods = [b for b in goods if b not in process]
    utility = [b for b in blocks if b.step < 0]
    if view == "process":
        raw, goods, utility, blocks = [], [], [], process
    ins = [b for b in process if b.kind in INDOOR]
    outs = [b for b in process if b.kind in OUTDOOR or b.top > 11]
    ins = [b for b in ins if b not in outs]
    if len(ins) >= len(outs):
        ins = [b for b in process if b not in outs]
    else:
        outs = [b for b in process if b not in ins]
    sizes = sorted(min(b.bl, b.bw) for b in blocks)
    aisle = min(max(0.35 * sizes[len(sizes) // 2], 2.4), 7.0)
    gap = max(2.0 * aisle, 7.0)
    span = math.sqrt(sum((b.bl + aisle) * (b.bw + aisle) for b in process) * 1.8)
    span = max([span] + [b.bl for b in process])
    iw, idp = _pack(ins, span, aisle) if ins else (0.0, 0.0)
    ow, od = _pack(outs, max(span, iw), aisle) if outs else (0.0, 0.0)
    depth = idp + od + (gap if ins and outs else 0)
    pw = max(iw, ow)
    area = sum((b.bl + aisle) * (b.bw + aisle) for b in raw + goods) + pw * depth
    deep = max(depth, math.sqrt(area / 1.6))                         # stores may reach further back than the process, to keep the site compact
    rw, rd = _fit(raw, aisle, deep)
    gw, gd = _fit(goods, aisle, deep)
    uw = rw + pw + gw + gap * ((1 if raw else 0) + (1 if goods else 0))
    if utility:
        uw0, ud = _pack(utility, max([uw] + [b.bl for b in utility]), aisle, serpentine=False)
    else:
        uw0, ud = 0.0, 0.0
    total = max(uw, uw0)
    x0 = (total - uw) / 2
    front = 0.0
    dep = max(depth, rd, gd)
    px = x0 + (rw + gap if raw else 0)
    _shift(raw, x0, front + (dep - rd) / 2, "raw")
    _shift(ins, px + (pw - iw) / 2, front + (dep - depth) / 2, "hall")
    _shift(outs, px + (pw - ow) / 2, front + (dep - depth) / 2 + idp + (gap if ins and outs else 0), "open")
    _shift(goods, px + pw + gap, front + (dep - gd) / 2, "goods")
    _shift(utility, (total - uw0) / 2, front + dep + gap * 0.7, "utility")
    hall = None
    if ins:
        hx, hy = px + (pw - iw) / 2, front + (dep - depth) / 2
        hall = (hx - 2.0, hx + iw + 2.0, hy - 1.0, hy + idp + 1.5, min(max(max(b.top for b in ins) + 1.2, 5.0), 16.0))
    ylim = front + dep + (gap * 0.7 + ud if utility else 0)
    return dict(blocks=blocks, raw=raw, process=process, goods=goods, utility=utility, hall=hall, size=(total, ylim), aisle=aisle, gap=gap,
                lanes=[px - gap / 2, px + pw + gap / 2], dep=dep)


# ------------------------------------------------------------------------------------------------ connections
def _path(a: Block, b: Block, lanes: list, z: float) -> list:
    """Way from one block to another along the aisles, at height z."""
    if abs(a.aisle - b.aisle) < 0.5:
        return [(a.x, a.y - a.bw / 2, z), (a.x, a.aisle, z), (b.x, b.aisle, z), (b.x, b.y - b.bw / 2, z)]
    lane = min(lanes, key=lambda q: abs(a.x - q) + abs(b.x - q))
    return [(a.x, a.y - a.bw / 2, z), (a.x, a.aisle, z), (lane, a.aisle, z), (lane, b.aisle, z), (b.x, b.aisle, z), (b.x, b.y - b.bw / 2, z)]


def _main(blocks):
    m = [b for b in blocks if b.kind not in AUX]
    return m or blocks


def _links(lay: dict) -> list:
    chain = _main(sorted(lay["process"], key=lambda b: (b.step, b.no)))
    out = [(r, chain[0]) for r in _main(lay["raw"])[:6]] if lay["raw"] else []
    out += list(zip(chain, chain[1:]))
    if lay["goods"]:
        out += [(chain[-1], g) for g in _main(lay["goods"])[:4]]
    return out


def _connect(m: Mesh, lay: dict, belts: bool):
    tall = sorted(b.top for b in lay["process"])[len(lay["process"]) // 2]
    r = min(max(0.022 * tall, 0.07), 0.3)
    broad = min(max(0.009 * lay["size"][0], 0.6), 1.8)
    plant_moves_solids = belts
    for a, b in _links(lay):
        belts = plant_moves_solids and not {a.kind, b.kind} & FLUID_STORES
        z = 0.75 if belts else min(max(tall * 0.9, 2.6), 6.0)
        way = _path(a, b, lay["lanes"], z)
        pts = way[:1] + [q for p, q in zip(way, way[1:]) if math.dist(p, q) > 0.05]
        if belts:
            for p, q in zip(pts, pts[1:]):
                lx, ly = abs(q[0] - p[0]), abs(q[1] - p[1])
                m.box((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, z, lx + broad, ly + broad, 0.14, DARK, edge=False)
                for t in np.arange(1.0, max(lx, ly), 5.0):
                    f = t / max(lx, ly)
                    m.box(p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, 0, 0.16, 0.16, z, GREY, edge=False)
        else:
            lo = 1.2
            m.pipe([(pts[0][0], pts[0][1], min(lo, a.top))] + pts + [(pts[-1][0], pts[-1][1], min(lo, b.top))], r, PIPE)
            for p, q in zip(pts, pts[1:]):
                d = math.dist(p, q)
                for t in np.arange(4.0, d, 12.0):
                    f = t / d
                    m.box(p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, 0, 0.2, 0.2, z - r, GREY, edge=False)
        segs = sorted(zip(pts, pts[1:]), key=lambda s: -math.dist(*s))
        p, q = segs[0]
        d = math.dist(p, q)
        if d > 1.5:                                                  # flow arrow on the longest stretch
            c = [(p[i] + q[i]) / 2 for i in range(3)]
            u = [(q[i] - p[i]) / d for i in range(3)]
            s = min(max(3.2 * r, 0.35) if not belts else 1.1 * broad, d / 3)
            zz = c[2] + (0.2 + 0.55 * s if belts else r + 0.45)
            m.tube((c[0] - u[0] * s, c[1] - u[1] * s, zz), (c[0] + u[0] * s, c[1] + u[1] * s, zz), s * 0.55, 0.03, ORANGE if belts else PIPE, 10)
    if lay["utility"] and not plant_moves_solids:                                 # utility header from the back strip into the plant
        y = min(b.y - b.bw / 2 for b in lay["utility"]) - 1.5
        xs = [b.x for b in lay["utility"]]
        t = max(lay["process"], key=lambda b: b.y)
        z = 5.0
        m.pipe([(min(xs), y, z), (max(xs + [t.x]), y, z)], r, UTIL)
        m.pipe([(t.x, y, z), (t.x, t.y + t.bw / 2, z), (t.x, t.y + t.bw / 2, 2.0)], r, UTIL)
        for b in lay["utility"]:
            m.pipe([(b.x, y, z), (b.x, y, 1.5), (b.x, b.y - b.bw / 2, 1.5)], r, UTIL)
        for x in np.arange(min(xs), max(xs) + 0.1, 9.0):
            m.box(x, y, 0, 0.2, 0.2, z, GREY, edge=False)


# ------------------------------------------------------------------------------------------------ surroundings
def _hall(m: Mesh, hall):
    x0, x1, y0, y1, h = hall
    l, w = x1 - x0, y1 - y0
    m.box((x0 + x1) / 2, (y0 + y1) / 2, 0, l, w, 0.06, "#EFF1EE")
    wall = min(2.6, h * 0.45)
    m.box((x0 + x1) / 2, y1, 0, l, 0.25, wall, LIGHT)                # back and side wall, cut open
    m.box(x1, (y0 + y1) / 2, 0, 0.25, w, wall, WHITE)
    n = max(round(l / 9), 1)
    rise = min(w * 0.12, 3.0)
    for i in range(n + 1):
        x = x0 + l * i / n
        m.box(x, y1, 0, 0.3, 0.3, h, GREY, edge=False)
        m.line((x, y0, h), (x, (y0 + y1) / 2, h + rise), (x, y1, h))
        m.line((x, y0, 0), (x, y0, h))
    for y, z in ((y0, h), ((y0 + y1) / 2, h + rise), (y1, h)):
        m.line((x0, y, z), (x1, y, z))


def _person(m: Mesh, x, y):
    m.box(x, y, 0, 0.3, 0.25, 0.85, BLACK, edge=False)
    m.box(x, y, 0.85, 0.42, 0.28, 0.6, ORANGE, edge=False)
    m.ball(x, y, 1.62, 0.15, YELLOW)


def _site(m: Mesh, lay: dict, view: str = "site"):
    w, d = lay["size"]
    e = max(lay["gap"] * 0.8, 6.0)
    if view == "process":
        m.box(w / 2, d / 2, -0.12, w + lay["gap"] + 1.5, d + 5, 0.12, SLAB)
        _person(m, w * 0.2, -1.2)
        e = lay["gap"] / 2 + 1.0
        return -e, w + e, -3.0, d + 3.0
    road = 7.0
    x0, x1, y0, y1 = -e, w + e, -e - road - 3, d + e * 0.6
    m.box((x0 + x1) / 2, (y0 + y1) / 2, -0.32, x1 - x0, y1 - y0, 0.2, GROUND, edge=False)
    m.box(w / 2, d / 2 - 0.5, -0.12, w + 5, d + 5, 0.12, SLAB)
    ry = -e - road / 2 + 0.5
    m.box((x0 + x1) / 2, ry, -0.12, x1 - x0, road, 0.09, ROAD, edge=False)
    n = max(int((x1 - x0) / 6), 2)
    for i in range(n):
        m.box(x0 + (x1 - x0) * (i + 0.5) / n, ry, -0.03, 2.4, 0.16, 0.02, WHITE, edge=False)
    t = Mesh()
    machines.truck(t)
    m.place(t, x0 + (x1 - x0) * 0.62, ry - 1.7, 0)
    ox = x0 + 7
    m.box(ox, y1 + 0.5 - 4, 0, 11, 6, 3.4, WHITE)                    # office at the back-left corner
    m.box(ox, y1 + 0.5 - 7.03, 1.2, 9.6, 0.05, 1.1, "#7FA9C2", edge=False)
    m.box(ox, y1 + 0.5 - 4, 3.4, 11.5, 6.5, 0.25, GREY)
    _person(m, w * 0.3, -e * 0.45)
    _person(m, w * 0.3 + 1.3, -e * 0.55)
    if lay["hall"]:
        hx0, hx1, hy0, hy1, _ = lay["hall"]
        _person(m, hx0 + (hx1 - hx0) * 0.45, hy0 + 0.9)
    k = max(int((x1 - x0) / 14), 3)
    for i in range(k):                                               # a row of trees along the road
        x = x0 + (x1 - x0) * (i + 0.5) / k
        m.vcyl(x, y0 + 1.4, -0.1, 0.16, 1.5, "#8A6B4A", 6, edge=False)
        m.dome((x, y0 + 1.4, 1.3), 1.25, 1.9, "#7FA36B", n=9, m=3)
    return x0, x1, y0, y1


# ------------------------------------------------------------------------------------------------ drawing
def _shade(v: np.ndarray, f: np.ndarray, colors: list) -> list:
    """Flat isometric shading worked into the colours: tops light, fronts medium, sides darker."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    n *= np.where(n @ np.array([-0.55, -0.62, 0.56]) < 0, -1.0, 1.0)[:, None]      # as seen from the usual view point
    k = np.clip(0.60 + 0.46 * (n @ np.array([-0.22, -0.55, 0.80])), 0.55, 1.04)
    k = (np.round(k * 25) / 25)
    cache: dict = {}
    out = []
    for col, s in zip(colors, k):
        key = (col, float(s))
        if key not in cache:
            rgb = [min(int(int(col[i:i + 2], 16) * s), 255) for i in (1, 3, 5)]
            cache[key] = "#%02x%02x%02x" % tuple(rgb)
        out.append(cache[key])
    return out


def _trace(m: Mesh, hover: str = "", name: str = "") -> go.Mesh3d:
    v, f = np.array(m.v, dtype=np.float32), np.array(m.f, dtype=np.int32)
    return go.Mesh3d(x=v[:, 0], y=v[:, 1], z=v[:, 2], i=f[:, 0], j=f[:, 1], k=f[:, 2], facecolor=_shade(v, f, m.c), flatshading=True,
                     lighting=dict(ambient=1.0, diffuse=0.0, specular=0.0, fresnel=0.0), name=name, showlegend=False,
                     text=hover or None, hoverinfo="text" if hover else "skip")


def _lines(lines: list) -> go.Scatter3d:
    pts = []
    for ln in lines:
        pts += ln
        pts.append((np.nan, np.nan, np.nan))
    a = np.array(pts or [(np.nan,) * 3], dtype=np.float32)
    return go.Scatter3d(x=a[:, 0], y=a[:, 1], z=a[:, 2], mode="lines", line=dict(color=EDGE, width=1.3), hoverinfo="skip", showlegend=False,
                        name="edges")


def _hover(b: Block, steps) -> str:
    r = b.row
    p = ", ".join(f"{k} {v:,.4g}" for k, v in (r.get("params") or {}).items())
    out = [f"<b>{b.no}. {r['name']}</b>"]
    if b.step >= 0 and steps and b.step < len(steps):
        out.append(f"Step {b.step + 1}: {steps[b.step]}")
    elif b.step < 0:
        out.append("Utilities")
    if r.get("allowance"):
        out.append("Drawn as one example skid")
    else:
        out.append(f"{int(r.get('quantity') or 1)} unit(s)" + (f", {p} each" if p else ""))
        out.append(f"Drawn about {b.l:.3g} × {b.w:.3g} m, {b.h:.3g} m high" + ("" if b.scale else " (larger in reality)"))
    if r.get("delivered_usd"):
        out.append(f"Delivered cost USD {r['delivered_usd']:,.0f}")
    elif r.get("status") == STATUS_FACTOR:
        out.append("Cost is inside the plant cost factors")
    else:
        out.append("No cost yet: quotation needed")
    if r.get("size_rule"):
        out.append(str(r["size_rule"])[:90])
    return "<br>".join(out)


def _needs_quote(r: dict) -> bool:
    return r.get("status") in (STATUS_MISSING, STATUS_ERROR)


# usual view: orthographic from the front left; screen axes of that view, used to fit the site and to spread the labels
EYE = (-0.86, -1.42, 0.98)
_H = math.hypot(EYE[0], EYE[1])
RIGHT = (-EYE[1] / _H, EYE[0] / _H, 0.0)
_E = math.sqrt(sum(q * q for q in EYE))
UP = (-EYE[0] / _H * EYE[2] / _E, -EYE[1] / _H * EYE[2] / _E, _H / _E)
VISIBLE = (2.55, 1.95)         # width and height of the drawing in scene units at this eye distance, on a 1300-pixel screen
PX_PER_UNIT = 320.0


def _screen(p, k: float) -> tuple:
    return tuple(k * sum(a * b for a, b in zip(p, ax)) for ax in (RIGHT, UP))


def _labels(blocks: list, k: float, names: bool) -> tuple[list, list]:
    """Label positions: raised until they no longer cover each other and moved towards the viewer until no machine hides them."""
    out, lines, placed = [], [], []
    boxes = []
    for b in blocks:                                             # outline of each block on the screen and its nearest depth
        cs = [(b.x + sx * b.bl / 2, b.y + sy * b.bw / 2, z) for sx in (-1, 1) for sy in (-1, 1) for z in (0, b.top)]
        pts = [_screen(c, k) for c in cs]
        boxes.append((min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts),
                      max(sum(a * q for a, q in zip(c, EYE)) / _E for c in cs)))
    for b in sorted(blocks, key=lambda q: _screen((q.x, q.y, q.top), k)[1]):
        text = b.label() if names else str(b.no)
        half, tall = len(text) * 6.0 / PX_PER_UNIT / 2 + 0.01, 13.0 / PX_PER_UNIT
        z = b.top + 0.045 / k
        for _ in range(60):
            sx, sy = _screen((b.x, b.y, z), k)
            if all(abs(sx - px) > half + ph or abs(sy - py) > tall for px, py, ph in placed):
                break
            z += 0.012 / k
        placed.append((sx, sy, half))
        depth = (b.x * EYE[0] + b.y * EYE[1] + z * EYE[2]) / _E
        over = [q[4] for q in boxes if q[0] < sx + half and q[1] > sx - half and q[2] < sy + tall and q[3] > sy - tall]
        t = max([d - depth for d in over] + [0.0]) / _E * 1.02
        out.append((b.x + t * EYE[0], b.y + t * EYE[1], z + t * EYE[2], text, sx, sy, half))
        lines.append([(b.x, b.y, b.top), (b.x, b.y, z - 0.018 / k)])
    return out, lines


def figure(rows: list[dict], step_names: list[str] | None = None, title: str = "", height: int = 640, names: bool = True,
           view: str = "site") -> go.Figure:
    """The plant of the included equipment rows. ``view`` "site" shows everything; "process" only the process machines, larger."""
    rows = [r for r in rows if r.get("include", True)]
    fig = go.Figure()
    if not rows:
        return fig
    lay = arrange(rows, view)
    blocks = lay["blocks"]
    line = _main(lay["process"])
    belts = sum(b.kind in SOLID_WAY for b in line) * 2 >= len(line)
    base, ways, edges = Mesh(), Mesh(), []
    x0, x1, y0, y1 = _site(base, lay, view)
    if lay["hall"]:
        _hall(base, lay["hall"])
    _connect(ways, lay, belts)
    fig.add_trace(_trace(base, name="site"))
    if ways.f:
        fig.add_trace(_trace(ways, name="connections"))
    edges += base.e + ways.e
    top = max(b.top for b in blocks) + 1
    # one scale for the three axes, so that the whole site fills the picture
    corners = [_screen((x, y, 0), 1.0) for x in (x0, x1) for y in (y0, y1)] + [_screen((b.x, b.y, b.top), 1.0) for b in blocks]
    seen, k = corners, 1.0
    for _ in range(3):
        wide, tall = (max(c[i] for c in seen) - min(c[i] for c in seen) for i in (0, 1))
        k = min(VISIBLE[0] / wide, VISIBLE[1] / tall) * 0.95
        labels, leaders = _labels(blocks, k, names)
        seen = corners + [((q[4] + s * q[6]) / k, (q[5] + 0.03) / k) for q in labels for s in (-1, 1)]
    corners = seen
    for b in blocks:
        m = Mesh()
        m.place(b.mesh, b.x, b.y)
        if _needs_quote(b.row):
            m.c = [SAND] * len(m.c)
        fig.add_trace(_trace(m, _hover(b, step_names), b.row["name"]))
        edges += m.e
    fig.add_trace(_lines(edges))
    fig.add_trace(go.Scatter3d(x=[q[0] for q in labels], y=[q[1] for q in labels], z=[q[2] for q in labels], mode="text",
                               text=[q[3] for q in labels], textfont=dict(size=11, color="#14222D"), hoverinfo="skip", showlegend=False,
                               name="labels"))
    fig.add_trace(_lines(leaders))
    x0, x1 = min([x0] + [q[0] for q in labels]) - 0.5, max([x1] + [q[0] for q in labels]) + 0.5
    y0, y1 = min([y0] + [q[1] for q in labels]) - 0.5, max([y1] + [q[1] for q in labels]) + 0.5
    ztop = max([top] + [q[2] for q in labels] + [lay["hall"][4] + 3.2 if lay["hall"] else 0]) + 0.5
    ex, ey, ez = x1 - x0, y1 - y0, ztop + 0.4
    # the camera looks at the middle of the axes box: shift it so that the drawing, not the box, is centred
    mid = [(max(c[i] for c in corners) + min(c[i] for c in corners)) / 2 for i in (0, 1)]
    box = _screen(((x0 + x1) / 2, (y0 + y1) / 2, ztop / 2 - 0.2), 1.0)
    dx, dy = (mid[0] - box[0]) * k, (mid[1] - box[1]) * k
    c = [dx * RIGHT[i] + dy * UP[i] for i in range(3)]
    fig.update_layout(
        title=dict(text=title, font=dict(size=16)), height=height, showlegend=False, margin=dict(l=0, r=0, t=40 if title else 8, b=0),
        paper_bgcolor="rgba(0,0,0,0)", hoverlabel=dict(bgcolor="white", font_size=12, align="left"),
        scene=dict(aspectmode="manual", aspectratio=dict(x=ex * k, y=ey * k, z=ez * k), xaxis=dict(visible=False, range=[x0, x1]),
                   yaxis=dict(visible=False, range=[y0, y1]), zaxis=dict(visible=False, range=[-0.4, ztop]), bgcolor="rgba(0,0,0,0)",
                   camera=dict(projection=dict(type="orthographic"), up=dict(x=0, y=0, z=1), center=dict(x=c[0], y=c[1], z=c[2]),
                               eye=dict(x=EYE[0] + c[0], y=EYE[1] + c[1], z=EYE[2] + c[2]))))
    return fig
