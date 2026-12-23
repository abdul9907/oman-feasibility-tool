"""How each kind of machine looks: one drawing function per shape, at the machine's own length, width and height.

``overall(item)`` gives the outside dimensions of one unit in metres from its size (volume, area, throughput) through the
dimension code of :mod:`ofa.costing.equipment_types`; ``draw(item)`` returns the mesh of one unit, standing on the origin
with its length along x. Proportions follow the usual build of each machine; they are screening sizes, not vendor drawings.
"""
from __future__ import annotations

import math
import re

from .mesh import (BLACK, BLUE, BRICK, CONCRETE, DARK, GLASS, GREEN, GREY, LIGHT, ORANGE, RED, SALT, SAND, STEEL, TEAL, WATER, WHITE,
                   WOOD, YELLOW, Mesh)

pi = math.pi
MAX_SIDE = 130.0                # larger ponds and yards are drawn at this length and marked "not to scale"
# machines without their own dimension code: length, width, height in m
NOMINAL = {
    "heat_exchanger": (5, 1, 1.6), "furnace": (6, 4, 14), "pump": (1.8, 0.8, 1.1), "motor": (1.6, 0.9, 1.0), "compressor": (6, 3, 3),
    "vessel_vertical": (2, 2, 6), "vessel_horizontal": (6, 2, 2.8), "reactor": (2.6, 2.6, 4.5), "column": (2, 2, 22), "tank": (8, 8, 6),
    "sphere": (12, 12, 14), "crusher": (3, 2.4, 3), "screen": (4, 2, 2.4), "conveyor": (12.2, 1.2, 4), "dryer": (7, 7, 14),
    "clarifier": (12, 12, 3), "skid": (7, 4, 3.5), "bottling": (30, 8, 3), "kiln": (45, 3.6, 8), "electrolyser": (12, 5, 3),
    "coldbox": (6, 6, 32), "other": (4, 3, 3)}


def _d(vol: float, slender: float) -> float:
    """Diameter of a cylinder holding ``vol`` with height = slender × diameter."""
    return (4 * max(vol, 0.02) / (pi * slender)) ** (1 / 3)


def overall(item: dict) -> tuple[float, float, float, bool]:
    """(length, width, height in m, drawn to scale) of one unit."""
    from ..costing.correlations import CORRELATIONS
    kind, p = item.get("kind") or "other", item.get("params") or {}
    c = CORRELATIONS.get(item.get("correlation") or "")
    size = float(p.get(c.params[0][0], 0) or 0) if c else 0.0
    dims = c.dims if c else ""
    if "@" in dims:
        lwh, ref = dims.split("@")
        l, w, h = (float(v) for v in lwh.split(","))
        k = min(max((size / float(ref)) ** 0.36, 0.45), 2.4) if size > 0 else 1.0
        # long lines grow in length first, compact machines in every direction
        k2, k3 = min(max(k ** 0.55, 0.65), 1.7), min(max(k ** 0.45, 0.72), 1.55)
        return _cap(l * k, w * k2, h * k3)
    if dims == "v" or (not dims and "volume" in p):
        return _cap(*_by_volume(kind, size if dims else float(p["volume"])))
    if dims == "a" or (not dims and "area" in p and kind in ("heat_exchanger", "hx")):
        a = size or float(p.get("area", 50))
        d = 0.28 + 0.027 * math.sqrt(a)
        return _cap(min(2.4 + 0.16 * math.sqrt(a), 7.5), d * 1.5, d + 0.9)
    if dims == "a3":
        d = 0.8 + 0.045 * math.sqrt(size)
        return _cap(d * 7, d * 2, 4.5 + 0.16 * math.sqrt(size))
    if dims == "r":                                         # rotary dryer: shell area = π·D·L with L = 6 D
        d = math.sqrt(max(size, 10) / (6 * pi))
        return _cap(6 * d + 2.5, d * 1.6, d * 1.9)
    if dims == "b":
        a = max(size / 4.0, 8)
        return _cap(math.sqrt(2 * a), math.sqrt(a / 2), 2.2)
    if dims == "w":
        a = max(size / 1.0, 30)
        return _cap(math.sqrt(2.2 * a), math.sqrt(a / 2.2), 1.8)
    if dims == "p":
        a = max(size, 400)
        return _cap(math.sqrt(1.7 * a), math.sqrt(a / 1.7), 0.8)
    if dims == "c":
        n = min(max(math.ceil(size / 600), 1), 8)
        s = min(3 + 0.16 * math.sqrt(size / n), 7.5)
        return _cap(s * n, s, s * 1.05)
    if dims == "a_circ" or kind == "clarifier":
        a = size or float(p.get("area", 100))
        d = math.sqrt(4 * a / pi)
        return _cap(d, d, 2.6)
    if dims == "a_el":
        a = max(0.42 * size, 14)
        return _cap(math.sqrt(3 * a), math.sqrt(a / 3), 3.2)
    l, w, h = NOMINAL.get(kind, NOMINAL["other"])
    if "diameter" in p:                                     # vessels and columns typed by the user
        d = float(p["diameter"])
        long = float(p.get("height") or p.get("length") or (float(p["trays"]) * 0.6 + 4 if "trays" in p else 3 * d))
        return _cap(long, d, d + 0.9) if kind == "vessel_horizontal" else _cap(d, d, long + 1.2)
    if size > 0 and c:                                      # other published types: scaled from their default size
        base = float(c.params[0][3] or size)
        k = min(max((size / base) ** 0.35, 0.5), 2.2)
        return _cap(l * k, w * k, h * k)
    return _cap(l, w, h)


def _cap(l, w, h):
    big = max(l, w)
    if big <= MAX_SIDE:
        return l, w, h, True
    return l * MAX_SIDE / big, w * MAX_SIDE / big, h, False


def _by_volume(kind: str, v: float) -> tuple:
    v = max(v, 0.05)
    if kind == "tank":
        d = _d(v, 0.85)
        h = min(0.85 * d, 16.0)
        d = math.sqrt(4 * v / (pi * h))
        return d, d, h * 1.12
    if kind in ("silo", "silo_c"):
        d = _d(v, 2.2)
        h = min(2.2 * d, 40.0)
        d = math.sqrt(4 * v / (pi * h))
        return d, d, h * 1.1 + (3.0 if kind == "silo" else 0)
    if kind in ("bullet", "bullet_s"):
        d = _d(v, 4.5)
        return 4.5 * d + d * 0.5, d * 1.05, d + 1.0
    if kind == "cryo":
        d = _d(v, 3.8)
        return d * 1.5, d, 3.8 * d + 1.0
    if kind == "sphere":
        d = (6 * v / pi) ** (1 / 3)
        return d, d, d * 1.2
    if kind == "dome":
        d = (v / 0.42) ** (1 / 3)
        return d, d, d * 0.62
    if kind == "hopper":
        a = v ** (1 / 3) * 1.25
        return a, a, a + 1.8
    if kind in ("building", "coldroom"):                    # goods stacked about 3 m high (5 m on racks in a cold store)
        a = max(v / (3.0 if kind == "building" else 5.0), 40)
        return math.sqrt(1.6 * a), math.sqrt(a / 1.6), 7.5 if a > 300 else 5.5
    if kind == "pile":
        w = (v / 0.9) ** (1 / 3) * 1.1
        return 2 * w, w, max(0.55 * w, 1.5)
    if kind == "yard":
        a = max(v / 1.6, 40)
        return math.sqrt(1.8 * a), math.sqrt(a / 1.8), 2.4
    slender = {"reactor": 1.35, "fermenter": 2.4, "tank_mix": 1.1, "vessel_v": 3.0, "column": 11.0, "column_p": 7.0, "spray": 1.4,
               "multitube": 1.6, "fluidbed": 2.8}.get(kind, 1.5)
    d = _d(v, slender)
    base = {"reactor": 1.6, "tank_mix": 1.0, "vessel_v": 1.4, "spray": 4.0, "column": 1.5, "column_p": 1.2}.get(kind, 1.2)
    return d, d, slender * d + base


# ------------------------------------------------------------------------------------------------ tanks, vessels
def tank(m, L, W, H):
    r, h = L / 2, H / 1.12
    m.vcyl(0, 0, 0, r, h, WHITE, 28)
    m.cone(0, 0, h, r * 1.01, 0.15, h * 0.12, LIGHT, 28)
    m.ladder(0, -r - 0.05, 0, h)
    k = max(int(h / 2.5), 1)
    for i in range(1, k):
        z = h * i / k
        m.line(*[(r * math.cos(a * pi / 12), r * math.sin(a * pi / 12), z) for a in range(25)])


def silo(m, L, W, H):
    r, leg = L / 2, 3.0
    h = (H - leg) / 1.1
    m.legs(0, 0, 0, r * 1.7, r * 1.7, leg + 0.3, max(0.14, r * 0.09), GREY)
    m.cone(0, 0, leg - min(leg * 0.75, r), 0.25, r, min(leg * 0.75, r), GREY)
    m.vcyl(0, 0, leg, r, h, LIGHT)
    m.cone(0, 0, leg + h, r * 1.02, 0.2, h * 0.07 + 0.2, STEEL)
    m.ladder(0, -r - 0.05, 0, leg + h)


def silo_c(m, L, W, H):
    r = L / 2
    m.vcyl(0, 0, 0, r, H * 0.93, CONCRETE, 24)
    m.box(0, 0, H * 0.93, r * 1.1, r * 0.8, H * 0.07, STEEL)
    m.ladder(0, -r - 0.05, 0, H * 0.93)


def bullet(m, L, W, H):
    r = W / 2.1
    z, body = H - r, L - 2 * r * 0.5
    m.hcyl(0, 0, z, body, r, WHITE)
    m.dome((body / 2, 0, z), r, r * 0.5, WHITE, (1, 0, 0), 16)
    m.dome((-body / 2, 0, z), r, r * 0.5, WHITE, (-1, 0, 0), 16)
    m.saddles(0, 0, body, r, z)
    m.vcyl(body * 0.2, 0, z + r, 0.12, 0.35, GREY, 8)


def cryo(m, L, W, H):
    r = W / 2
    m.vcyl(-L * 0.15, 0, 1.0, r, H - 1.0 - r * 0.5, WHITE)
    m.dome((-L * 0.15, 0, H - r * 0.5), r, r * 0.5, WHITE)
    m.legs(-L * 0.15, 0, 0, r * 1.7, r * 1.7, 1.1, 0.16)
    for i in range(4):
        m.box(L * 0.36, -W * 0.36 + W * 0.24 * i, 0, L * 0.18, 0.08, min(H * 0.35, 3), STEEL)


def sphere(m, L, W, H):
    r = L / 2
    m.ball(0, 0, H - r, r, WHITE)
    for i in range(8):
        a = i * pi / 4
        m.vcyl(r * 0.92 * math.cos(a), r * 0.92 * math.sin(a), 0, 0.22, H - r, GREY, 6, edge=False)


def dome(m, L, W, H):
    r = L / 2
    m.vcyl(0, 0, 0, r, H * 0.45, CONCRETE, 26)
    m.dome((0, 0, H * 0.45), r, H * 0.55, GREEN, n=26)


def hopper(m, L, W, H):
    top = L * 0.55
    m.legs(0, 0, 0, L, W, H - top * 0.5)
    m.tube((0, 0, H - L), (0, 0, H - top * 0.4), 0.2, L * 0.68, STEEL, 4)
    m.box(0, 0, H - top * 0.4, L, W, top * 0.4, STEEL)


def _roof(m, L, W, z, rise, color, over=0.4):
    m.prism(0, 0, z, L + over, [(-W / 2 - over / 2, 0), (W / 2 + over / 2, 0), (0, rise)], color)


def building(m, L, W, H):
    wall = H * 0.8
    m.box(0, 0, 0, L, W, wall, LIGHT)
    _roof(m, L, W, wall, H - wall, BLUE)
    n = max(int(L / 9), 1)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.box(x, -W / 2 - 0.03, 0, min(4.0, L / n * 0.6), 0.08, min(4.0, wall * 0.7), DARK)


def coldroom(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.9, WHITE)
    n = max(int(L / 10), 1)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.box(x, -W / 2 - 0.04, 0, min(3.0, L / n * 0.5), 0.1, min(3.2, H * 0.6), TEAL)
        m.box(x, 0, H * 0.9, 1.8, 1.2, H * 0.1, GREY)


def pile(m, L, W, H):
    for i, k in enumerate((-0.25, 0.25)):
        m.tube((L * k, 0, 0), (L * k, 0, H * 0.72), W * 0.46, 0.3, (SAND, "#C9B58A")[i], 16)
    for sx in (-1, 0, 1):
        for sy in (-1, 1):
            m.box(sx * L * 0.48, sy * W * 0.5, 0, 0.2, 0.2, H * 0.95, GREY, edge=False)
    for sy in (-1, 1):
        m.line((-L * 0.5, sy * W * 0.5, H * 0.95), (L * 0.5, sy * W * 0.5, H * 0.95))
    for sx in (-1, 0, 1):
        m.line((sx * L * 0.48, -W * 0.5, H * 0.95), (sx * L * 0.48, 0, H * 1.12), (sx * L * 0.48, W * 0.5, H * 0.95))
    m.line((-L * 0.5, 0, H * 1.12), (L * 0.5, 0, H * 1.12))


def yard(m, L, W, H):
    m.box(0, 0, 0, L, W, 0.12, CONCRETE)
    nx, ny = max(min(int(L / 5), 9), 1), max(min(int(W / 4), 6), 1)
    for i in range(nx):
        for j in range(ny):
            m.box(-L / 2 + L * (i + 0.5) / nx, -W / 2 + W * (j + 0.5) / ny, 0.12, L / nx * 0.62, W / ny * 0.6,
                  H * (0.45 + 0.5 * ((i * 7 + j * 3) % 3) / 2), (WOOD, STEEL, "#C9A06C")[(i + j) % 3])


def vessel_v(m, L, W, H):
    r, z = L / 2, min(1.2, H * 0.2)
    h = H - z - r * 0.9
    m.vcyl(0, 0, 0, r * 0.82, z, GREY)
    m.vcyl(0, 0, z, r, h, STEEL)
    m.dome((0, 0, z + h), r, r * 0.55, STEEL)
    m.vcyl(0, 0, z + h + r * 0.5, 0.12, 0.4, GREY, 8)
    if H > 5:
        m.deck(0, 0, z + h * 0.92, 2 * r + 1.4, 2 * r + 1.4)
        m.ladder(0, -r - 0.6, 0, z + h * 0.92)


def reactor(m, L, W, H, color=STEEL):
    r, z = L / 2, min(1.4, H * 0.3)
    h = max(H - z - r * 0.7 - 0.9, r)
    m.legs(0, 0, 0, r * 1.75, r * 1.75, z + h * 0.35, max(0.1, r * 0.1))
    m.dome((0, 0, z), r, r * 0.45, color, (0, 0, -1))
    m.vcyl(0, 0, z, r * 1.05, h * 0.75, TEAL)
    m.vcyl(0, 0, z + h * 0.75, r, h * 0.25, color)
    m.dome((0, 0, z + h), r, r * 0.4, color)
    m.vcyl(0, 0, z + h + r * 0.38, r * 0.16, 0.35, DARK, 10)
    m.vcyl(0, 0, z + h + r * 0.38 + 0.35, max(r * 0.2, 0.14), 0.55, ORANGE, 10)
    m.vcyl(r * 0.55, 0, z + h + r * 0.2, max(r * 0.1, 0.06), 0.4, GREY, 8)


def fermenter(m, L, W, H):
    r = L / 2
    z = r * 0.4 + 0.5
    h = H - z - r * 0.9
    m.legs(0, 0, 0, r * 1.75, r * 1.75, z + 0.3, max(0.12, r * 0.08))
    m.dome((0, 0, z), r, r * 0.4, STEEL, (0, 0, -1))
    m.vcyl(0, 0, z, r, h, STEEL)
    for i in range(1, 6):
        zz = z + h * i / 6
        m.tube((0, 0, zz - h * 0.03), (0, 0, zz + h * 0.03), r * 1.04, r * 1.04, TEAL, 18, edge=False)
    m.dome((0, 0, z + h), r, r * 0.4, STEEL)
    m.vcyl(0, 0, z + h + r * 0.38, max(r * 0.15, 0.12), 0.6, ORANGE, 10)
    if H > 6:
        m.deck(0, 0, z + h, 2 * r + 1.2, 2 * r + 1.2)


def tank_mix(m, L, W, H):
    r = L / 2
    h = H - 1.0
    m.vcyl(0, 0, 0, r * 1.04, 0.2, CONCRETE)
    m.vcyl(0, 0, 0.2, r, h - 0.2, STEEL)
    m.dome((0, 0, h), r, r * 0.25, STEEL)
    m.box(0, 0, h + r * 0.2, r * 1.1, 0.25, 0.15, DARK)
    m.vcyl(0, 0, h + r * 0.2 + 0.15, max(r * 0.16, 0.12), 0.6, ORANGE, 10)
    m.ladder(0, -r - 0.05, 0, h)


def column(m, L, W, H, packed=False):
    r = max(L / 2, 0.25)
    m.vcyl(0, 0, 0, r * 1.15, 1.2, CONCRETE)
    m.vcyl(0, 0, 1.2, r, H - 1.2 - r * 0.6, STEEL if not packed else LIGHT)
    m.dome((0, 0, H - r * 0.6), r, r * 0.6, STEEL)
    n = max(int(H / 7), 1)
    for i in range(1, n + 1):
        z = 1.2 + (H - 2) * i / (n + 0.25)
        m.deck(r * 0.5, 0, min(z, H - r), 2 * r + 1.2, 2 * r + 1.0)
    m.ladder(r + 0.9, 0, 0, H - r)
    m.pipe([(0, 0, H - 0.1), (0, 0, H + 0.5), (-r - 0.5, 0, H + 0.5), (-r - 0.5, 0, 1.0)], max(r * 0.12, 0.06), GREY)


def column_p(m, L, W, H):
    column(m, L, W, H, True)


def multitube(m, L, W, H):
    r = L / 2
    m.vcyl(0, 0, 0, r * 0.8, H * 0.12, GREY)
    m.vcyl(0, 0, H * 0.12, r, H * 0.12, STEEL)
    m.vcyl(0, 0, H * 0.24, r * 1.08, H * 0.52, BRICK)
    m.vcyl(0, 0, H * 0.76, r, H * 0.08, STEEL)
    m.dome((0, 0, H * 0.84), r, H * 0.13, STEEL)
    m.deck(0, 0, H * 0.78, 2 * r + 1.8, 2 * r + 1.6)
    m.pipe([(r, 0, H * 0.66), (r + 0.8, 0, H * 0.66), (r + 0.8, 0, H * 0.34), (r, 0, H * 0.34)], r * 0.12)


def fluidbed(m, L, W, H):
    r = L / 2
    m.frame(0, 0, 0, L * 1.15, W * 1.15, H * 0.62, 2, 0.16)
    m.cone(0, 0, H * 0.1, r * 0.3, r * 0.75, H * 0.18, STEEL)
    m.vcyl(0, 0, H * 0.28, r * 0.75, H * 0.34, STEEL)
    m.cone(0, 0, H * 0.62, r * 0.75, r, H * 0.1, STEEL)
    m.vcyl(0, 0, H * 0.72, r, H * 0.18, STEEL)
    m.dome((0, 0, H * 0.9), r, H * 0.08, STEEL)
    m.pipe([(0, 0, H * 0.97), (0, 0, H), (r * 1.3, 0, H), (r * 1.3, 0, H * 0.72)], r * 0.14)


def spray(m, L, W, H):
    r = L / 2
    m.frame(0, 0, 0, L * 1.08, W * 1.08, H * 0.45, 1, 0.2)
    m.cone(0, 0, H * 0.12, 0.25, r, H * 0.33, STEEL)
    m.vcyl(0, 0, H * 0.45, r, H * 0.45, STEEL)
    m.cone(0, 0, H * 0.9, r, r * 0.3, H * 0.07, STEEL)
    m.vcyl(0, 0, H * 0.97, 0.3, H * 0.05, ORANGE, 10)
    m.pipe([(r * 0.3, 0, H * 0.3), (r * 1.25, 0, H * 0.35), (r * 1.25, 0, H * 0.75)], r * 0.13)


def cryst(m, L, W, H):
    r = L * 0.3
    m.frame(0, 0, 0, L, W, H * 0.6, 2, 0.16)
    m.cone(0, 0, H * 0.22, r * 0.25, r, H * 0.2, STEEL)
    m.vcyl(0, 0, H * 0.42, r, H * 0.42, STEEL)
    m.dome((0, 0, H * 0.84), r, H * 0.1, STEEL)
    m.pipe([(0, 0, H * 0.22), (0, 0, 0.6), (L * 0.42, 0, 0.6), (L * 0.42, 0, H * 0.55), (r, 0, H * 0.55)], r * 0.2)
    m.vcyl(L * 0.42, 0, H * 0.15, r * 0.38, H * 0.3, TEAL)
    m.motor(L * 0.2, 0, 0.2, 0.7)


# ------------------------------------------------------------------------------------------------ pumps, heat
def pump(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.14, DARK)
    m.hcyl(-L * 0.27, 0, H * 0.5, W * 0.4, H * 0.36, BLUE, 14, "y")
    m.hcyl(-L * 0.08, 0, H * 0.5, L * 0.18, H * 0.12, GREY, 8)
    m.hcyl(L * 0.22, 0, H * 0.5, L * 0.42, H * 0.3, ORANGE, 12)
    m.vcyl(-L * 0.27, 0, H * 0.78, H * 0.12, H * 0.22, GREY, 8)


def compressor(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.12, CONCRETE)
    m.hcyl(-L * 0.24, 0, H * 0.45, L * 0.3, H * 0.3, BLUE)
    m.hcyl(-L * 0.24, 0, H * 0.45, L * 0.36, H * 0.16, DARK)
    m.box(0, 0, H * 0.12, L * 0.1, W * 0.35, H * 0.45, GREY)
    m.box(L * 0.27, 0, H * 0.12, L * 0.34, W * 0.52, H * 0.62, ORANGE)
    m.pipe([(-L * 0.32, 0, H * 0.7), (-L * 0.32, 0, H), (-L * 0.32, W * 0.5, H)], H * 0.08)
    m.pipe([(-L * 0.16, 0, H * 0.7), (-L * 0.16, 0, H * 0.9), (-L * 0.16, -W * 0.5, H * 0.9)], H * 0.06)


def compressor_s(m, L, W, H):
    m.cabinet(0, 0, 0, L, W, H * 0.85, BLUE, window=False)
    for i in (-1, 1):
        m.hcyl(i * L * 0.22, 0, H * 0.92, 0.1, 0.01, DARK, 6)
        m.vcyl(i * L * 0.22, 0, H * 0.85, W * 0.28, H * 0.08, DARK, 12)


def blower(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.1, DARK)
    m.hcyl(-L * 0.18, 0, H * 0.5, W * 0.4, H * 0.4, TEAL, 18, "y")
    m.box(-L * 0.18, 0, H * 0.7, L * 0.22, W * 0.36, H * 0.3, TEAL)
    m.motor(L * 0.28, 0, H * 0.1, min(W, H) * 0.42)


def genset(m, L, W, H):
    m.box(0, 0, 0.2, L, W, H * 0.8, GREEN)
    m.box(-L * 0.51, 0, 0.5, 0.06, W * 0.7, H * 0.55, BLACK)
    m.stack(L * 0.25, 0, H * 0.8, 0.22, H * 0.9)
    m.box(-L * 0.2, 0, H * 0.86, L * 0.35, W * 0.7, 0.35, GREY)


def hx(m, L, W, H):
    r = W / 3
    z = H - r - 0.1
    m.hcyl(0, 0, z, L * 0.76, r, STEEL)
    for s in (-1, 1):
        m.hcyl(s * L * 0.39, 0, z, L * 0.025, r * 1.28, DARK)
        m.hcyl(s * L * 0.44, 0, z, L * 0.09, r, TEAL)
    m.saddles(0, 0, L * 0.7, r, z)
    m.vcyl(-L * 0.25, 0, z + r * 0.9, r * 0.25, r * 0.6, GREY, 8)
    m.vcyl(L * 0.25, 0, z + r * 0.9, r * 0.25, r * 0.6, GREY, 8)


def plate_hx(m, L, W, H):
    for s in (-1, 1):
        m.box(s * L * 0.42, 0, 0.1, L * 0.06, W, H * 0.92, BLUE)
    for i in range(6):
        m.box(-L * 0.3 + L * 0.1 * i, 0, 0.2, L * 0.07, W * 0.85, H * 0.78, STEEL)
    m.box(0, 0, 0, L, W * 0.7, 0.1, DARK)
    m.pipe([(-L * 0.42, 0, H * 0.75), (-L * 0.75, 0, H * 0.75), (-L * 0.75, 0, 0.3)], min(W, H) * 0.07)


def aircooler(m, L, W, H):
    m.frame(0, 0, 0, L, W, H * 0.7, 1, 0.2, GREY)
    m.box(0, 0, H * 0.7, L, W, H * 0.12, STEEL)
    n = max(round(L / max(W, 1)), 1)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.cone(x, 0, H * 0.82, min(L / n, W) * 0.44, min(L / n, W) * 0.36, H * 0.16, BLUE)


def reformer(m, L, W, H):
    m.box(0, 0, 1.2, L * 0.66, W, H * 0.62, BRICK)
    m.legs(0, 0, 0, L * 0.66, W, 1.2, 0.3)
    for i in range(1, 6):
        x = -L * 0.33 + L * 0.66 * i / 6
        m.box(x, 0, 1.2, 0.16, W + 0.16, H * 0.62, DARK, edge=False)
    m.box(0, 0, 1.2 + H * 0.62, L * 0.5, W * 0.6, H * 0.14, GREY)
    m.box(L * 0.4, 0, H * 0.3, L * 0.16, W * 0.5, H * 0.35, STEEL)
    m.stack(L * 0.44, 0, 0, W * 0.1, H * 1.5, STEEL)
    m.deck(-L * 0.02, 0, 1.2 + H * 0.62, L * 0.72, W * 1.08)


def furnace(m, L, W, H):
    r = min(L, W) * 0.42
    m.legs(0, 0, 0, r * 1.7, r * 1.7, H * 0.12, 0.25)
    m.vcyl(0, 0, H * 0.1, r, H * 0.42, BRICK, 20)
    m.cone(0, 0, H * 0.52, r, r * 0.55, H * 0.08, BRICK, 20)
    m.box(0, 0, H * 0.6, r * 1.1, r * 1.1, H * 0.14, GREY)
    m.stack(0, 0, H * 0.74, r * 0.24, H * 0.36, STEEL)
    m.deck(0, 0, H * 0.52, 2 * r + 1.4, 2 * r + 1.4)
    m.ladder(0, -r - 0.6, 0, H * 0.52)


def furnace_s(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.12, CONCRETE)
    m.box(0, 0, H * 0.12, L * 0.86, W * 0.86, H * 0.62, BRICK)
    m.box(-L * 0.435, 0, H * 0.2, 0.08, W * 0.5, H * 0.38, BLACK)
    m.box(0, 0, H * 0.74, L * 0.7, W * 0.6, H * 0.1, GREY)
    m.stack(L * 0.3, 0, H * 0.8, min(W, L) * 0.08, H * 0.9, STEEL)


def boiler(m, L, W, H):
    r = min(W, H) * 0.4
    m.hcyl(0, 0, r + 0.5, L * 0.8, r, RED, 18)
    m.saddles(0, 0, L * 0.7, r, r + 0.5)
    m.hcyl(-L * 0.44, 0, r + 0.5, L * 0.1, r * 0.5, ORANGE, 12)
    m.hcyl(0, 0, H * 0.92, L * 0.4, r * 0.28, GREY, 12)
    m.stack(L * 0.3, 0, r * 1.8, r * 0.22, H * 1.6, STEEL)


def boiler_h(m, L, W, H):
    boiler(m, L * 0.92, W, H * 0.9)
    m.box(L * 0.5, W * 0.6, 0, L * 0.16, W * 0.4, H * 0.5, WHITE)


def evap(m, L, W, H):
    r = L / 14
    for i in range(3):
        x = -L / 3 + i * L / 3
        m.legs(x, 0, 0, r * 1.8, r * 1.8, H * 0.22, 0.12)
        m.cone(x, 0, H * 0.12, r * 0.2, r, H * 0.12, STEEL)
        m.vcyl(x, 0, H * 0.24, r, H * 0.42, STEEL)
        m.vcyl(x + r * 1.7, 0, H * 0.2, r * 0.7, H * 0.5, TEAL)
        m.dome((x, 0, H * 0.66), r, r * 0.5, STEEL)
        m.pipe([(x, 0, H * 0.7), (x, 0, H * (0.9 + 0.03 * i)), (x + L / 3 - r, 0, H * (0.9 + 0.03 * i)), (x + L / 3 - r, 0, H * 0.6)],
               r * 0.22)
    m.deck(0, 0, H * 0.4, L, W * 1.3)


def chiller(m, L, W, H):
    m.box(0, 0, 0, L, W, 0.15, DARK)
    for s in (-1, 1):
        m.hcyl(0, s * W * 0.24, H * 0.32, L * 0.86, W * 0.2, TEAL if s < 0 else BLUE)
    m.box(-L * 0.1, 0, H * 0.55, L * 0.4, W * 0.45, H * 0.35, STEEL)
    m.box(L * 0.34, -W * 0.36, H * 0.3, L * 0.16, W * 0.16, H * 0.6, WHITE)


def cooling(m, L, W, H):
    n = min(max(round(L / W), 1), 8)
    s = L / n
    for i in range(n):
        x = -L / 2 + s * (i + 0.5)
        m.box(x, 0, 0, s * 0.98, W, H * 0.12, CONCRETE)
        m.box(x, 0, H * 0.3, s * 0.94, W * 0.94, H * 0.45, LIGHT)
        for z in (0.16, 0.22):
            m.box(x, 0, H * z, s * 0.94, W * 0.94, H * 0.03, GREY, edge=False)
        m.cone(x, 0, H * 0.75, s * 0.4, s * 0.34, H * 0.13, TEAL)
        m.cone(x, 0, H * 0.88, s * 0.34, s * 0.4, H * 0.12, TEAL)


def coldbox(m, L, W, H):
    m.box(0, 0, 0, L * 0.7, W * 0.7, H, WHITE)
    m.box(L * 0.42, 0, 0, L * 0.22, W * 0.5, H * 0.45, WHITE)
    for i in range(1, 6):
        m.deck(0, -W * 0.44, H * i / 6, L * 0.7, W * 0.2)
    m.ladder(L * 0.2, -W * 0.36, 0, H)


# ------------------------------------------------------------------------------------------------ kilns, metals
def preheater(m, L, W, H):
    m.frame(0, 0, 0, L, W, H * 0.92, 5, max(L * 0.05, 0.3), CONCRETE)
    for i in range(1, 6):
        z, s = H * 0.92 * i / 5, -1 if i % 2 else 1
        m.box(0, 0, z - 0.25, L, W, 0.2, LIGHT)
        r = L * 0.17
        m.cone(s * L * 0.2, 0, z - H * 0.13, r * 0.25, r, H * 0.07, ORANGE)
        m.vcyl(s * L * 0.2, 0, z - H * 0.06, r, H * 0.055, ORANGE)
    m.pipe([(-L * 0.2, 0, H * 0.9), (0, 0, H), (L * 0.6, 0, H), (L * 0.6, 0, 1)], L * 0.06)


def kiln(m, L, W, H):
    r, a, b = W / 2, (-L * 0.46, 0, H * 0.84), (L * 0.44, 0, H * 0.6)
    m.tube(a, b, r, r, BRICK, 20)
    for t in (0.15, 0.5, 0.85):
        x, z = a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t
        m.tube((x - r * 0.25, 0, z), (x + r * 0.25, 0, z), r * 1.18, r * 1.18, DARK, 20)
        m.box(x, 0, 0, r * 1.6, W * 1.5, z - r * 1.15, CONCRETE)
    m.tube((-L * 0.06, 0, H * 0.735), (L * 0.0, 0, H * 0.72), r * 1.3, r * 1.3, ORANGE, 20)
    m.box(L * 0.47, 0, 0, L * 0.07, W * 1.5, H * 0.95, LIGHT)
    m.box(-L * 0.48, 0, H * 0.35, L * 0.05, W * 1.3, H * 0.75, LIGHT)


def kiln_s(m, L, W, H, color=TEAL):
    r = W * 0.36
    a, b = (-L * 0.42, 0, H * 0.62), (L * 0.4, 0, H * 0.52)
    m.tube(a, b, r, r, color, 18)
    for t in (0.2, 0.8):
        x, z = a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t
        m.tube((x - 0.12, 0, z), (x + 0.12, 0, z), r * 1.15, r * 1.15, DARK, 18)
        m.box(x, 0, 0, max(r * 0.6, 0.3), W * 0.9, max(z - r * 1.1, 0.2), CONCRETE)
    m.tube((-0.15, 0, H * 0.57), (0.15, 0, H * 0.567), r * 1.25, r * 1.25, ORANGE, 18)
    m.motor(0, -W * 0.45, 0, min(W * 0.22, 0.9))
    m.box(-L * 0.45, 0, H * 0.3, L * 0.07, W * 0.8, H * 0.62, GREY)
    m.box(L * 0.44, 0, 0.1, L * 0.08, W * 0.85, H * 0.85, GREY)


def shaftkiln(m, L, W, H):
    r = L * 0.3
    m.legs(0, 0, 0, L * 0.75, W * 0.75, H * 0.16, 0.35, CONCRETE)
    m.cone(0, 0, H * 0.06, r * 0.4, r, H * 0.1, GREY, 20)
    m.vcyl(0, 0, H * 0.16, r, H * 0.62, BRICK, 20)
    m.cone(0, 0, H * 0.78, r, r * 0.6, H * 0.08, GREY, 20)
    m.box(0, 0, H * 0.86, r * 1.4, r * 1.4, H * 0.1, STEEL)
    for i in range(1, 4):
        m.deck(0, 0, H * (0.16 + 0.2 * i), 2 * r + 1.8, 2 * r + 1.8)
    m.tube((-L * 0.75, 0, 0.5), (-r * 0.6, 0, H * 0.9), 0.35, 0.35, GREY, 4)


def tunnel(m, L, W, H, color=ORANGE):
    n = max(int(L / 6), 2)
    m.belt(0, 0, min(1.0, H * 0.35), L, W * 0.6)
    for i in range(n):
        x = -L * 0.42 + L * 0.84 * (i + 0.5) / n
        m.box(x, 0, H * 0.22, L * 0.84 / n * 0.97, W, H * 0.68, color if i % 3 else LIGHT)
        if i % 2 == 0:
            m.vcyl(x, 0, H * 0.9, min(W * 0.1, 0.3), H * 0.5, GREY, 8)
    m.box(-L * 0.42 - 0.02, 0, H * 0.3, 0.05, W * 0.6, H * 0.35, BLACK)


def glassfurn(m, L, W, H):
    m.box(0, 0, 0, L * 0.9, W * 0.8, H * 0.12, CONCRETE)
    m.box(-L * 0.08, 0, H * 0.12, L * 0.6, W * 0.5, H * 0.32, BRICK)
    m.prism(-L * 0.08, 0, H * 0.44, L * 0.6, [(-W * 0.25, 0), (W * 0.25, 0), (W * 0.15, H * 0.11), (-W * 0.15, H * 0.11)], BRICK)
    for s in (-1, 1):
        m.box(-L * 0.08, s * W * 0.38, H * 0.12, L * 0.44, W * 0.18, H * 0.5, "#9C5B41")
    m.box(L * 0.33, 0, H * 0.14, L * 0.24, W * 0.2, H * 0.18, ORANGE)
    m.stack(-L * 0.46, W * 0.3, 0, W * 0.06, H * 2.4, CONCRETE)


def press_line(m, L, W, H, color=BLUE):
    n = max(min(int(L / 4.5), 8), 2)
    m.belt(0, 0, 0.95, L, W * 0.32)
    for i in range(n):
        x = -L * 0.44 + L * 0.88 * (i + 0.5) / n
        w = L * 0.88 / n * 0.55
        for s in (-1, 1):
            m.box(x, s * W * 0.32, 0, w, W * 0.16, H * 0.72, color)
        m.box(x, 0, H * 0.72, w, W * 0.8, H * 0.24, color)
        m.vcyl(x, 0, H * 0.5, W * 0.08, H * 0.24, STEEL, 10)


def press(m, L, W, H):
    m.box(0, 0, 0, L * 0.9, W * 0.8, H * 0.2, DARK)
    for sx in (-1, 1):
        m.box(sx * L * 0.36, 0, H * 0.2, L * 0.16, W * 0.6, H * 0.56, BLUE)
    m.box(0, 0, H * 0.76, L * 0.9, W * 0.75, H * 0.2, BLUE)
    m.vcyl(0, 0, H * 0.45, min(L, W) * 0.14, H * 0.32, STEEL, 12)
    m.box(0, 0, H * 0.4, L * 0.5, W * 0.55, H * 0.06, GREY)
    m.box(L * 0.52, -W * 0.3, 0, L * 0.12, W * 0.2, H * 0.4, WHITE)


def eaf(m, L, W, H):
    r = min(L, W) * 0.36
    m.box(0, 0, 0, L, W, H * 0.1, CONCRETE)
    m.cone(0, 0, H * 0.14, r * 0.85, r, H * 0.28, BRICK, 22)
    m.dome((0, 0, H * 0.42), r, H * 0.1, GREY, n=22)
    for a in (90, 210, 330):
        x, y = r * 0.3 * math.cos(math.radians(a)), r * 0.3 * math.sin(math.radians(a))
        m.vcyl(x, y, H * 0.48, r * 0.09, H * 0.5, BLACK, 10)
        m.tube((x, y, H * 0.86), (L * 0.46, y * 0.6, H * 0.8), r * 0.05, r * 0.05, ORANGE, 6)
    m.box(L * 0.46, 0, H * 0.1, L * 0.1, W * 0.5, H * 0.75, DARK)
    m.pipe([(-r * 0.6, 0, H * 0.46), (-r * 0.8, 0, H * 0.75), (-L * 0.55, 0, H * 0.75), (-L * 0.55, 0, 0.5)], r * 0.17)


def ladle(m, L, W, H):
    r = min(L, W) * 0.34
    for s in (-1, 1):
        m.box(0, s * W * 0.42, 0, L * 0.35, W * 0.1, H * 0.6, DARK)
    m.cone(0, 0, H * 0.18, r * 0.82, r, H * 0.5, BRICK, 20)
    m.tube((0, -W * 0.4, H * 0.5), (0, W * 0.4, H * 0.5), r * 0.12, r * 0.12, GREY, 8)
    m.dome((0, 0, H * 0.68), r, H * 0.08, GREY)
    m.box(L * 0.42, 0, 0, L * 0.14, W * 0.5, H * 0.42, BLUE)


def caster(m, L, W, H):
    m.frame(-L * 0.28, 0, 0, L * 0.4, W, H * 0.8, 3, 0.3)
    m.box(-L * 0.28, 0, H * 0.8, L * 0.2, W * 0.4, H * 0.12, BRICK)
    for s in (-0.25, 0, 0.25):
        pts = [(-L * 0.28 + L * 0.36 * math.sin(t * pi / 10), s * W, 1.2 + H * 0.62 * (1 - math.sin(t * pi / 10)) * 0.98) for t in range(6)]
        m.pipe(pts, W * 0.045, ORANGE, 4)
    m.belt(L * 0.3, 0, 1.2, L * 0.4, W * 0.7, ORANGE)


def rolling(m, L, W, H):
    n = max(min(int(L / 8), 9), 3)
    m.belt(0, 0, 1.1, L, W * 0.22, ORANGE)
    for i in range(n):
        x = -L * 0.42 + L * 0.6 * i / (n - 1)
        for s in (-1, 1):
            m.box(x, s * W * 0.17, 0, min(L / n * 0.4, 2.2), W * 0.1, H * 0.85, BLUE)
        m.box(x, 0, H * 0.72, min(L / n * 0.4, 2.2), W * 0.42, H * 0.13, BLUE)
        for z in (0.7, 1.6):
            m.hcyl(x, 0, z, W * 0.3, 0.32, STEEL, 12, "y")
        m.box(x, -W * 0.38, 0, min(L / n * 0.35, 1.8), W * 0.16, H * 0.35, TEAL)
    m.box(L * 0.38, 0, 0, L * 0.2, W * 0.55, 0.9, GREY)


def galv(m, L, W, H):
    m.belt(0, 0, 1.0, L, W * 0.35, STEEL)
    for x, k in ((-0.42, 0.18), (0.44, 0.18)):
        m.hcyl(x * L, 0, 1.4, W * 0.4, W * 0.14, STEEL, 16, "y")
    m.box(-L * 0.18, 0, 0, L * 0.22, W * 0.6, H * 0.28, BRICK)
    m.frame(L * 0.08, 0, 0, L * 0.07, W * 0.7, H, 4, 0.3)
    m.box(L * 0.08, 0, H * 0.35, L * 0.03, W * 0.4, H * 0.5, STEEL)
    m.box(L * 0.27, 0, 0, L * 0.12, W * 0.6, H * 0.25, TEAL)


def bathline(m, L, W, H):
    n = max(int(L / 5), 4)
    for i in range(n):
        x = -L * 0.46 + L * 0.92 * (i + 0.5) / n
        m.box(x, 0, 0, L * 0.92 / n * 0.86, W * 0.5, 1.6, (TEAL, GREY)[i % 2] if i < n - 2 else BRICK)
        m.box(x, 0, 1.55, L * 0.92 / n * 0.74, W * 0.42, 0.08, WATER if i < n - 2 else STEEL, edge=False)
    crane(m, L, W * 0.85, H)


def crane(m, L, W, H):
    for sx in (-1, 0, 1):
        for sy in (-1, 1):
            m.box(sx * L * 0.48, sy * W * 0.5, 0, 0.3, 0.3, H * 0.86, GREY, edge=False)
    for sy in (-1, 1):
        m.box(0, sy * W * 0.5, H * 0.86, L, 0.25, 0.3, YELLOW)
    m.box(L * 0.1, 0, H * 0.9, 0.7, W * 1.05, 0.5, YELLOW)
    m.box(L * 0.1, W * 0.1, H * 0.9 + 0.5, 0.9, 0.9, 0.4, DARK)
    m.line((L * 0.1, W * 0.1, H * 0.9), (L * 0.1, W * 0.1, H * 0.45))


def drawline(m, L, W, H):
    n = max(int(L / 2.2), 3)
    m.box(0, 0, 0, L * 0.86, W * 0.5, 0.7, BLUE)
    for i in range(n):
        m.vcyl(-L * 0.38 + L * 0.76 * i / (n - 1), 0, 0.7, min(L / n * 0.3, W * 0.22), 0.7, STEEL, 14)
    for s in (-1, 1):
        m.hcyl(s * L * 0.46, 0, H * 0.4, W * 0.4, H * 0.35, ORANGE, 16, "y")


def extpress(m, L, W, H):
    m.box(-L * 0.32, 0, 0, L * 0.3, W * 0.4, H * 0.2, DARK)
    m.hcyl(-L * 0.4, 0, H * 0.45, L * 0.12, H * 0.28, BLUE)
    m.box(-L * 0.28, 0, H * 0.2, L * 0.06, W * 0.36, H * 0.55, ORANGE)
    m.box(-L * 0.2, 0, H * 0.12, L * 0.05, W * 0.4, H * 0.75, BLUE)
    m.belt(L * 0.14, 0, 1.0, L * 0.62, W * 0.25, STEEL)
    m.belt(L * 0.2, W * 0.32, 1.0, L * 0.5, W * 0.25, STEEL)
    m.box(-L * 0.44, W * 0.34, 0, L * 0.1, W * 0.2, H * 0.4, BRICK)


def potline(m, L, W, H):
    n = max(min(int(L / 8), 24), 6)
    for i in range(n):
        x = -L * 0.48 + L * 0.96 * (i + 0.5) / n
        m.box(x, 0, 0, L * 0.96 / n * 0.62, W * 0.5, 1.4, BRICK)
        m.box(x, 0, 1.4, L * 0.96 / n * 0.4, W * 0.42, 1.1, GREY)
    for s in (-1, 1):
        for i in range(n // 2 + 1):
            m.box(-L * 0.49 + L * 0.98 * i / (n // 2), s * W * 0.48, 0, 0.4, 0.4, H * 0.8, GREY, edge=False)
    for i in range(n // 2 + 1):
        x = -L * 0.49 + L * 0.98 * i / (n // 2)
        m.line((x, -W * 0.48, H * 0.8), (x, 0, H), (x, W * 0.48, H * 0.8))
    m.line((-L * 0.49, 0, H), (L * 0.49, 0, H))


def cells(m, L, W, H):
    nx, ny = max(min(int(L / 4), 14), 3), max(min(int(W / 5), 4), 1)
    for i in range(nx):
        for j in range(ny):
            x, y = -L / 2 + L * (i + 0.5) / nx, -W / 2 + W * (j + 0.5) / ny
            m.box(x, y, 0.4, L / nx * 0.8, W / ny * 0.78, H * 0.45, CONCRETE)
            m.box(x, y, 0.4 + H * 0.45, L / nx * 0.7, W / ny * 0.68, 0.08, (WATER, TEAL)[(i + j) % 2], edge=False)
    m.box(0, 0, 0, L, W, 0.4, GREY)


# ------------------------------------------------------------------------------------------------ general machines
def box_m(m, L, W, H, color=BLUE):
    m.cabinet(0, 0, 0, L, W, H * 0.86, color)
    m.box(-L * 0.2, 0, H * 0.86, L * 0.3, W * 0.4, H * 0.14, GREY)


def box_s(m, L, W, H):
    for i in (-0.25, 0.25):
        m.box(i * L, 0, 0, L * 0.4, W * 0.7, H * 0.8, STEEL)
        m.box(i * L, 0, H * 0.8, L * 0.24, W * 0.4, H * 0.2, DARK)


def cnc(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.9, LIGHT)
    m.box(-L * 0.12, -W / 2 - 0.02, H * 0.32, L * 0.5, 0.05, H * 0.42, BLACK)
    m.box(L * 0.34, -W / 2 - 0.1, H * 0.35, L * 0.2, 0.2, H * 0.4, BLUE)
    m.box(L * 0.1, W * 0.1, H * 0.9, L * 0.35, W * 0.5, H * 0.1, GREY)


def weld(m, L, W, H):
    n = max(min(int(L / 3.5), 5), 2)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.box(x, 0, 0.75, L / n * 0.62, W * 0.36, 0.12, STEEL)
        m.legs(x, 0, 0, L / n * 0.6, W * 0.34, 0.75, 0.1)
        m.box(x + L / n * 0.2, W * 0.32, 0, 0.7, 0.5, 1.1, RED)
        m.line((x + L / n * 0.2, W * 0.3, 1.1), (x, 0.1, 1.4), (x, 0, 0.9))
        m.box(x, W * 0.47, 0, L / n * 0.9, 0.06, min(H * 0.75, 2.2), YELLOW)


def robot(m, L, W, H):
    for y in (-W / 2, W / 2):
        m.box(0, y, 0, L, 0.05, 1.8, YELLOW)
    m.box(-L * 0.2, 0, 0, L * 0.35, W * 0.4, 0.9, STEEL)
    m.vcyl(L * 0.2, 0, 0, 0.4, 0.7, DARK, 12)
    m.tube((L * 0.2, 0, 0.7), (L * 0.26, 0, H * 0.6), 0.24, 0.18, ORANGE, 8)
    m.tube((L * 0.26, 0, H * 0.6), (-L * 0.1, 0, H * 0.55), 0.17, 0.1, ORANGE, 8)
    m.tube((-L * 0.1, 0, H * 0.55), (-L * 0.12, 0, 1.0), 0.08, 0.05, DARK, 6)


def crusher(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.12, CONCRETE)
    m.box(0, 0, H * 0.12, L * 0.6, W * 0.75, H * 0.42, ORANGE)
    m.tube((0, 0, H * 0.54), (0, 0, H), min(L, W) * 0.24, min(L, W) * 0.52, GREY, 4)
    m.hcyl(0, -W * 0.44, H * 0.34, W * 0.1, H * 0.2, DARK, 16, "y")
    m.motor(L * 0.4, 0, H * 0.12, min(W, H) * 0.24)


def ballmill(m, L, W, H):
    r = min(W, H) * 0.42
    z = H * 0.55
    m.hcyl(0, 0, z, L * 0.66, r, STEEL, 22)
    for s in (-1, 1):
        m.tube((s * L * 0.33, 0, z), (s * L * 0.42, 0, z), r, r * 0.35, GREY, 22)
        m.box(s * L * 0.44, 0, 0, L * 0.09, W * 0.6, z - r * 0.2, CONCRETE)
    m.hcyl(L * 0.27, 0, z, L * 0.04, r * 1.16, ORANGE, 22)
    m.motor(L * 0.3, -W * 0.55, 0, H * 0.25)


def vrm(m, L, W, H):
    r = min(L, W) * 0.27
    m.box(0, 0, 0, L * 0.8, W * 0.7, H * 0.08, CONCRETE)
    m.vcyl(0, 0, H * 0.08, r, H * 0.3, TEAL, 20)
    for a in (0, 120, 240):
        x, y = r * 1.1 * math.cos(math.radians(a)), r * 1.1 * math.sin(math.radians(a))
        m.box(x, y, H * 0.1, r * 0.5, r * 0.5, H * 0.18, ORANGE)
    m.cone(0, 0, H * 0.38, r, r * 1.2, H * 0.14, TEAL, 20)
    m.vcyl(0, 0, H * 0.52, r * 1.2, H * 0.16, TEAL, 20)
    m.pipe([(0, 0, H * 0.68), (0, 0, H * 0.94), (L * 0.42, 0, H * 0.94), (L * 0.42, 0, H * 0.2)], r * 0.3)
    m.deck(0, 0, H * 0.4, 2 * r + 2, 2 * r + 2)


def beadmill(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.4, BLUE)
    m.hcyl(-L * 0.12, 0, H * 0.62, L * 0.62, H * 0.2, STEEL)
    m.box(L * 0.32, 0, H * 0.4, L * 0.24, W * 0.7, H * 0.55, BLUE)
    m.box(L * 0.32, -W * 0.52, H * 0.5, L * 0.14, 0.08, H * 0.3, BLACK)


def rollerfloor(m, L, W, H):
    n = max(min(int(L / 2.6), 12), 2)
    m.box(0, 0, H * 0.42, L, W, 0.15, GREY)
    m.legs(0, 0, 0, L, W, H * 0.42, 0.2)
    for i in range(n):
        x = -L * 0.47 + L * 0.94 * (i + 0.5) / n
        for y in ((-W * 0.24, W * 0.24) if W > 4 else (0,)):
            m.cabinet(x, y, H * 0.42 + 0.15, L * 0.94 / n * 0.66, min(W * 0.3, 1.8), H * 0.3, RED if i % 2 else BLUE, panel=False)
            m.vcyl(x, y, H * 0.76, 0.12, H * 0.24, STEEL, 8, edge=False)


def classifier(m, L, W, H):
    r = min(L, W) * 0.36
    m.frame(0, 0, 0, L * 0.9, W * 0.9, H * 0.55, 1, 0.16)
    m.cone(0, 0, H * 0.18, r * 0.2, r, H * 0.36, TEAL)
    m.vcyl(0, 0, H * 0.54, r, H * 0.22, TEAL)
    m.vcyl(0, 0, H * 0.76, r * 0.5, H * 0.1, DARK)
    m.motor(0, 0, H * 0.86, 0.6)
    m.pipe([(r, 0, H * 0.66), (L * 0.55, 0, H * 0.66), (L * 0.55, 0, 0.6)], r * 0.2)


def jig(m, L, W, H):
    m.frame(0, 0, 0, L, W, H * 0.5, 1, 0.18)
    for i in (-1, 0, 1):
        m.tube((i * L * 0.3, 0, H * 0.15), (i * L * 0.3, 0, H * 0.52), 0.2, min(L * 0.2, W * 0.4), GREY, 4)
        m.box(i * L * 0.3, 0, H * 0.52, L * 0.28, W * 0.7, H * 0.2, BLUE)
        m.box(i * L * 0.3, 0, H * 0.72, L * 0.24, W * 0.6, 0.06, WATER, edge=False)
    m.deck(0, -W * 0.45, H * 0.6, L, 0.9)


def flotation(m, L, W, H):
    n = max(min(int(L / max(W * 0.75, 1.5)), 8), 3)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.box(x, 0, 0.6, L / n * 0.94, W, H * 0.55, BLUE)
        m.box(x, 0, 0.6 + H * 0.55, L / n * 0.84, W * 0.88, 0.06, "#D8D2BE", edge=False)
        m.vcyl(x, 0, 0.6 + H * 0.6, 0.16, H * 0.2, DARK, 8)
        m.vcyl(x, 0, 0.6 + H * 0.8, 0.3, 0.6, ORANGE, 10)
    m.box(0, 0, 0, L, W * 0.8, 0.6, CONCRETE)
    m.deck(0, -W * 0.62, H * 0.62, L, 1.0)


def screen(m, L, W, H):
    m.legs(0, 0, 0, L * 0.9, W, H * 0.5, 0.14, BLUE)
    m.tube((-L * 0.46, 0, H * 0.8), (L * 0.46, 0, H * 0.55), W * 0.5, W * 0.5, GREEN, 4)
    m.box(-L * 0.4, 0, H * 0.86, L * 0.16, W * 0.6, H * 0.14, GREY)
    m.motor(0, -W * 0.6, H * 0.5, 0.4)


def conveyor(m, L, W, H):
    a, b = (-L / 2, 0, 0.7), (L / 2, 0, max(H - 0.3, 1.2))
    s = W * 0.42
    m.add([(a[0], -s, a[2]), (a[0], s, a[2]), (b[0], s, b[2]), (b[0], -s, b[2]), (a[0], -s, a[2] + 0.22), (a[0], s, a[2] + 0.22),
           (b[0], s, b[2] + 0.22), (b[0], -s, b[2] + 0.22)],
          [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 3, 7), (0, 7, 4), (1, 5, 6), (1, 6, 2)], DARK,
          [[(a[0], y, a[2] + 0.22), (b[0], y, b[2] + 0.22)] for y in (-s, s)])
    k = max(int(L / 5), 1)
    for i in range(k + 1):
        t = i / k
        x, z = a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t
        for y in (-s, s):
            m.box(min(max(x, -L / 2 + 0.1), L / 2 - 0.1), y, 0, 0.12, 0.12, z, GREY, edge=False)
    for p in (a, b):
        m.hcyl(p[0], 0, p[2] + 0.1, W, 0.24, ORANGE, 12, "y")


def conveyor_f(m, L, W, H):
    m.belt(0, 0, 1.0, L, W * 0.5)
    for i, x in enumerate((-0.3, 0.05, 0.36)):
        m.box(x * L, 0, 0.95, min(L * 0.12, 2.6), W * 0.7, max(H * 0.45, 0.8), (BLUE, TEAL, GREY)[i])


def screwc(m, L, W, H):
    m.hcyl(0, 0, H * 0.62, L * 0.86, W * 0.4, STEEL, 12)
    m.motor(L * 0.48, 0, H * 0.45, W * 0.7)
    m.box(-L * 0.36, 0, H * 0.75, L * 0.12, W * 0.8, H * 0.25, GREY)
    for s in (-0.35, 0.3):
        m.box(s * L, 0, 0, 0.12, W * 0.7, H * 0.5, DARK, edge=False)


def elevator(m, L, W, H):
    m.box(0, 0, 0, L, W, 1.2, GREEN)
    m.box(-L * 0.2, 0, 1.2, L * 0.3, W * 0.6, H - 2.4, STEEL)
    m.box(L * 0.2, 0, 1.2, L * 0.3, W * 0.6, H - 2.4, STEEL)
    m.box(0, 0, H - 1.2, L, W, 1.2, GREEN)
    m.motor(0, -W * 0.7, H - 1.2, 0.5)
    m.ladder(0, -W * 0.5, 0, H - 1.2)


def pneu(m, L, W, H):
    blower(m, L * 0.4, W * 0.6, H * 0.3)
    r = min(W, L) * 0.18
    m.legs(L * 0.32, 0, 0, r * 2, r * 2, H * 0.5, 0.12)
    m.cone(L * 0.32, 0, H * 0.35, r * 0.2, r, H * 0.2, STEEL)
    m.vcyl(L * 0.32, 0, H * 0.55, r, H * 0.35, STEEL)
    m.pipe([(-L * 0.15, 0, H * 0.25), (-L * 0.15, 0, H), (L * 0.32, 0, H), (L * 0.32, 0, H * 0.9)], 0.12)


def doser(m, L, W, H):
    n = max(min(int(L / 1.5), 6), 3)
    m.frame(0, 0, 0, L, W, H * 0.55, 1, 0.14)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        r = L / n * 0.42
        m.cone(x, 0, H * 0.36, r * 0.2, r, H * 0.24, STEEL, 14)
        m.vcyl(x, 0, H * 0.6, r, H * 0.34, STEEL, 14)
    m.belt(0, 0, H * 0.24, L, W * 0.35)
    m.box(L * 0.46, -W * 0.45, 0, 0.6, 0.4, 1.7, WHITE)


def hopper_s(m, L, W, H):
    m.frame(0, 0, 0, L, W, H, 1, 0.12, YELLOW)
    m.box(0, 0, H * 0.52, L * 0.6, W * 0.6, H * 0.34, WHITE)
    m.tube((0, 0, H * 0.2), (0, 0, H * 0.46), 0.15, L * 0.42, STEEL, 4)
    m.box(0, 0, 0, L * 0.5, W * 0.4, H * 0.16, GREY)


def baghouse(m, L, W, H):
    n = max(min(int(L / 3), 8), 1)
    m.legs(0, 0, 0, L, W, H * 0.34, 0.18, BLUE)
    m.box(0, 0, H * 0.34, L, W, H * 0.44, LIGHT)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.tube((x, 0, H * 0.1), (x, 0, H * 0.34), 0.15, min(L / n, W) * 0.62, GREY, 4)
    m.deck(0, 0, H * 0.78, L, W)
    m.hcyl(L * 0.5 + 0.9, 0, 0.9, 0.7, 0.8, TEAL, 16, "y")
    m.stack(L * 0.5 + 0.9, W * 0.34, 0, min(W * 0.1, 0.8), H * 1.25, STEEL)
    m.pipe([(-L * 0.5, 0, H * 0.5), (-L * 0.5 - 1.0, 0, H * 0.5), (-L * 0.5 - 1.0, 0, 1.0)], min(W * 0.09, 0.7))


def cyclone(m, L, W, H):
    r = min(L, W) * 0.36
    m.frame(0, 0, 0, L * 0.9, W * 0.9, H * 0.55, 1, 0.12)
    m.cone(0, 0, H * 0.12, r * 0.25, r, H * 0.42, STEEL)
    m.vcyl(0, 0, H * 0.54, r, H * 0.3, STEEL)
    m.vcyl(0, 0, H * 0.84, r * 0.45, H * 0.16, GREY)
    m.box(-r, r * 0.6, H * 0.66, r * 1.4, r * 0.6, H * 0.14, GREY)


def flare(m, L, W, H):
    m.vcyl(0, 0, 0, 0.6, 1.0, CONCRETE, 12)
    m.vcyl(0, 0, 0, 0.28, H, GREY, 10)
    m.cone(0, 0, H, 0.35, 0.05, 2.2, ORANGE, 10, edge=False)
    for a in range(3):
        m.line((0, 0, H * 0.7), (H * 0.22 * math.cos(a * 2.09), H * 0.22 * math.sin(a * 2.09), 0))
    m.hcyl(2.2, 0, 1.2, 3.0, 0.7, WHITE, 14)


def ribbon(m, L, W, H):
    m.legs(0, 0, 0, L * 0.8, W * 0.8, H * 0.45, 0.16)
    m.hcyl(-L * 0.06, 0, H * 0.62, L * 0.74, W * 0.42, STEEL, 16)
    m.box(-L * 0.06, 0, H * 0.62, L * 0.74, W * 0.84, H * 0.26, STEEL)
    m.box(L * 0.42, 0, H * 0.35, L * 0.15, W * 0.5, H * 0.45, BLUE)
    m.box(-L * 0.2, 0, H * 0.88, L * 0.2, W * 0.4, H * 0.1, GREY)


def drumblend(m, L, W, H):
    r = min(L * 0.32, H * 0.3)
    z = H * 0.55
    for s in (-1, 1):
        m.box(s * L * 0.42, 0, 0, L * 0.12, W * 0.55, z + 0.2, BLUE)
    m.cone(0, 0, z - r * 1.2, r * 0.25, r, r * 0.9, STEEL)
    m.vcyl(0, 0, z - r * 0.3, r, r * 0.6, STEEL)
    m.cone(0, 0, z + r * 0.3, r, r * 0.25, r * 0.9, STEEL)
    m.hcyl(0, 0, z, L * 0.8, r * 0.12, DARK, 8)


def planetary(m, L, W, H):
    m.box(L * 0.28, 0, 0, L * 0.35, W * 0.7, H * 0.8, BLUE)
    m.box(-L * 0.02, 0, H * 0.8, L * 0.9, W * 0.6, H * 0.2, BLUE)
    r = min(L, W) * 0.27
    m.vcyl(-L * 0.2, 0, H * 0.12, r, H * 0.42, STEEL)
    m.vcyl(-L * 0.2, 0, H * 0.54, r * 0.2, H * 0.26, DARK, 8)


def disperser(m, L, W, H):
    r = min(L * 0.3, W * 0.42)
    m.box(L * 0.32, 0, 0, L * 0.26, W * 0.4, H * 0.76, BLUE)
    m.box(L * 0.08, 0, H * 0.76, L * 0.75, W * 0.36, H * 0.16, BLUE)
    m.motor(L * 0.3, 0, H * 0.88, min(W, H) * 0.2)
    m.vcyl(-L * 0.18, 0, H * 0.06, r, H * 0.42, STEEL)
    m.vcyl(-L * 0.18, 0, H * 0.48, 0.07, H * 0.28, DARK, 8)
    m.legs(-L * 0.18, 0, 0, r * 1.7, r * 1.7, H * 0.06, 0.1)


def pan(m, L, W, H):
    r = min(L, W) * 0.46
    m.box(0, 0, 0, L * 0.5, W * 0.5, H * 0.3, BLUE)
    m.tube((0, 0, H * 0.46), (-r * 0.45, 0, H * 0.62), r, r, TEAL, 22)
    m.tube((-r * 0.42, 0, H * 0.61), (-r * 0.46, 0, H * 0.625), r * 0.92, r * 0.92, SAND, 22)
    m.motor(L * 0.3, 0, H * 0.3, 0.6)


def pelletmill(m, L, W, H):
    m.box(0, 0, 0, L, W * 0.7, H * 0.15, DARK)
    m.hcyl(-L * 0.2, 0, H * 0.4, L * 0.22, H * 0.22, GREEN, 18)
    m.box(L * 0.22, 0, H * 0.15, L * 0.42, W * 0.5, H * 0.38, ORANGE)
    m.hcyl(-L * 0.1, 0, H * 0.75, L * 0.7, W * 0.16, STEEL, 12)
    m.tube((-L * 0.3, 0, H * 0.82), (-L * 0.3, 0, H), 0.15, W * 0.3, GREY, 4)


def prill(m, L, W, H):
    r = L * 0.42
    m.vcyl(0, 0, 0, r, H * 0.88, CONCRETE, 28)
    m.vcyl(0, 0, H * 0.88, r * 1.08, H * 0.07, LIGHT, 28)
    m.box(r * 0.2, 0, H * 0.95, r, r * 0.8, H * 0.05, STEEL)
    m.box(r + 1.1, 0, 0, 2.2, 2.6, H * 0.96, LIGHT)
    m.belt(-r * 1.2, 0, 1.4, r * 1.6, 1.2)


def drumdryer(m, L, W, H):
    r = min(W, H) * 0.36
    for s in (-1, 1):
        m.box(s * L * 0.42, 0, 0, L * 0.1, W * 0.9, H * 0.72, BLUE)
    m.hcyl(0, 0, H * 0.52, L * 0.74, r, STEEL, 22)
    m.box(0, 0, H * 0.9, L * 0.8, W * 0.8, H * 0.1, GREY)
    m.box(0, W * 0.44, H * 0.1, L * 0.7, W * 0.12, H * 0.2, ORANGE)


def fbd(m, L, W, H):
    m.legs(0, 0, 0, L * 0.92, W * 0.8, H * 0.24, 0.16)
    m.box(0, 0, H * 0.2, L, W * 0.62, H * 0.2, BLUE)
    m.prism(0, 0, H * 0.4, L, [(-W * 0.31, 0), (W * 0.31, 0), (W * 0.42, H * 0.3), (-W * 0.42, H * 0.3)], STEEL)
    m.box(0, 0, H * 0.7, L * 0.8, W * 0.3, H * 0.1, GREY)
    m.pipe([(L * 0.2, 0, H * 0.8), (L * 0.2, 0, H), (L * 0.55, 0, H), (L * 0.55, 0, H * 0.3)], W * 0.1)
    m.motor(-L * 0.35, -W * 0.5, 0, 0.7)


def flash(m, L, W, H):
    m.pipe([(-L * 0.4, 0, 1.5), (-L * 0.4, 0, H * 0.95), (0, 0, H * 0.95), (0, 0, H * 0.8)], min(W * 0.08, 0.5), STEEL, 12)
    m.box(-L * 0.42, 0, 0, L * 0.2, W * 0.35, 2.2, BRICK)
    r = min(L, W) * 0.17
    for s in (-1, 1):
        m.vcyl(0, s * r * 1.1, H * 0.62, r, H * 0.18, TEAL, 14)
        m.cone(0, s * r * 1.1, H * 0.34, r * 0.2, r, H * 0.28, TEAL, 14)
    m.frame(0, 0, 0, L * 0.3, W * 0.8, H * 0.5, 2, 0.16)
    m.legs(L * 0.36, 0, 0, L * 0.24, W * 0.5, H * 0.2, 0.15)
    m.box(L * 0.36, 0, H * 0.2, L * 0.24, W * 0.5, H * 0.35, LIGHT)


def autoclave(m, L, W, H):
    r = min(W, H) * 0.42
    m.hcyl(0, 0, H * 0.52, L * 0.88, r, STEEL, 20)
    m.dome((L * 0.44, 0, H * 0.52), r, r * 0.4, STEEL, (1, 0, 0), 20)
    m.hcyl(-L * 0.45, 0, H * 0.52, 0.18, r * 1.12, ORANGE, 20)
    m.saddles(0, 0, L * 0.8, r, H * 0.52)
    for y in (-r * 0.4, r * 0.4):
        m.line((-L * 0.75, y, 0.05), (-L * 0.44, y, 0.05))
    m.box(-L * 0.4, -W * 0.6, 0, 0.7, 0.4, 1.8, WHITE)


def fbd_v(m, L, W, H):
    r = min(L, W) * 0.36
    m.vcyl(0, 0, 0, r * 0.7, H * 0.16, GREY)
    m.cone(0, 0, H * 0.16, r * 0.7, r, H * 0.2, STEEL)
    m.vcyl(0, 0, H * 0.36, r, H * 0.46, STEEL)
    m.dome((0, 0, H * 0.82), r, H * 0.08, STEEL)
    m.box(L * 0.42, 0, 0, L * 0.14, W * 0.4, H * 0.6, WHITE)
    m.pipe([(0, 0, H * 0.88), (0, 0, H), (L * 0.5, 0, H)], r * 0.16)


def filterpress(m, L, W, H):
    for s in (-1, 1):
        m.box(s * L * 0.44, 0, 0, L * 0.06, W, H * 0.95, BLUE)
        m.box(0, s * W * 0.42, H * 0.55, L * 0.9, 0.12, 0.2, BLUE)
    n = 12
    for i in range(n):
        m.box(-L * 0.32 + L * 0.6 * i / (n - 1), 0, H * 0.18, L * 0.6 / n * 0.75, W * 0.72, H * 0.68, WHITE)
    m.hcyl(L * 0.54, 0, H * 0.6, L * 0.16, H * 0.1, ORANGE, 12)


def drumfilter(m, L, W, H):
    r = min(W, H) * 0.42
    m.hcyl(0, 0, H * 0.55, L * 0.7, r, LIGHT, 24)
    m.prism(0, 0, 0, L * 0.76, [(-r * 0.7, 0), (r * 0.7, 0), (r * 1.2, H * 0.42), (-r * 1.2, H * 0.42)], TEAL)
    m.box(L * 0.42, 0, 0, L * 0.1, W * 0.4, H * 0.7, BLUE)
    m.pipe([(-L * 0.36, 0, H * 0.55), (-L * 0.5, 0, H * 0.55), (-L * 0.5, 0, 0.3)], 0.14)


def bullet_s(m, L, W, H):
    r = min(W, H) * 0.42
    m.hcyl(0, 0, H * 0.55, L * 0.8, r, STEEL, 18)
    m.dome((L * 0.4, 0, H * 0.55), r, r * 0.45, STEEL, (1, 0, 0), 18)
    m.hcyl(-L * 0.42, 0, H * 0.55, L * 0.05, r * 1.1, DARK, 18)
    m.saddles(0, 0, L * 0.7, r, H * 0.55)
    m.box(-L * 0.1, -W * 0.52, H * 0.3, L * 0.14, 0.2, H * 0.4, WHITE)


def cartridge(m, L, W, H):
    n = max(min(int(L / max(W, 0.8) * 2), 6), 2)
    m.box(0, 0, 0, L, W * 0.8, 0.15, DARK)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        r = min(L / n, W) * 0.36
        m.vcyl(x, 0, 0.35, r, H * 0.6, STEEL, 14)
        m.dome((x, 0, 0.35 + H * 0.6), r, r * 0.4, STEEL, n=14)
    m.pipe([(-L / 2, -W * 0.4, 0.4), (L / 2, -W * 0.4, 0.4)], 0.08)
    m.pipe([(-L / 2, -W * 0.4, H * 0.95), (L / 2, -W * 0.4, H * 0.95)], 0.08)


def centrifuge(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.2, DARK)
    m.vcyl(-L * 0.12, 0, H * 0.2, min(L * 0.34, W * 0.46), H * 0.5, STEEL)
    m.dome((-L * 0.12, 0, H * 0.7), min(L * 0.34, W * 0.46), H * 0.14, STEEL)
    m.vcyl(L * 0.36, 0, H * 0.2, min(L, W) * 0.14, H * 0.5, ORANGE, 12)


def decanter(m, L, W, H):
    m.box(0, 0, 0, L, W * 0.8, H * 0.28, DARK)
    m.hcyl(-L * 0.05, 0, H * 0.58, L * 0.6, H * 0.26, STEEL, 18)
    m.tube((L * 0.25, 0, H * 0.58), (L * 0.4, 0, H * 0.58), H * 0.26, H * 0.12, STEEL, 18)
    m.motor(-L * 0.42, 0, H * 0.28, H * 0.42)


def screwpress(m, L, W, H):
    m.box(0, 0, 0, L, W * 0.6, H * 0.25, GREEN)
    m.hcyl(-L * 0.08, 0, H * 0.42, L * 0.55, W * 0.24, STEEL, 14)
    m.box(L * 0.34, 0, H * 0.25, L * 0.26, W * 0.7, H * 0.4, GREEN)
    m.tube((L * 0.1, 0, H * 0.58), (L * 0.1, 0, H), 0.15, W * 0.4, GREY, 4)


def ro(m, L, W, H):
    m.frame(0, 0, 0, L * 0.8, W, H, 1, 0.12)
    rows, cols = max(int(H / 0.55), 3), max(min(int(W / 0.5), 8), 2)
    for i in range(rows):
        for j in range(cols):
            m.hcyl(0, -W * 0.42 + W * 0.84 * j / max(cols - 1, 1), 0.4 + (H - 0.7) * i / rows, L * 0.78, 0.12, WHITE, 8)
    m.motor(L * 0.44, 0, 0.1, 0.7)
    m.box(L * 0.46, W * 0.34, 0, 0.5, 0.5, 1.7, BLUE)


def vessel_pair(m, L, W, H):
    r = min(L * 0.21, W * 0.46)
    for s in (-1, 1):
        x = s * L * 0.24
        m.legs(x, 0, 0, r * 1.6, r * 1.6, H * 0.2, 0.1)
        m.dome((x, 0, H * 0.24), r, r * 0.4, BLUE, (0, 0, -1))
        m.vcyl(x, 0, H * 0.24, r, H * 0.52, BLUE)
        m.dome((x, 0, H * 0.76), r, r * 0.4, BLUE)
    m.pipe([(-L * 0.24, 0, H * 0.84), (-L * 0.24, 0, H * 0.96), (L * 0.24, 0, H * 0.96), (L * 0.24, 0, H * 0.84)], 0.07)
    m.pipe([(-L * 0.45, -W * 0.45, 0.3), (L * 0.45, -W * 0.45, 0.3)], 0.08)


def electrolyser(m, L, W, H):
    n = max(min(int(L / 3.2), 10), 2)
    k = max(min(int(W / 5), 4), 1)
    for j in range(k):
        y = -W / 2 + W * (j + 0.5) / k
        for i in range(n):
            x = -L / 2 + L * (i + 0.4) / n
            m.box(x, y, 0, L / n * 0.7, W / k * 0.6, 0.3, DARK)
            m.box(x, y, 0.3, L / n * 0.62, W / k * 0.46, H * 0.4, TEAL)
            for q in (-0.2, 0, 0.2):
                m.line((x + q * L / n, y - W / k * 0.235, 0.3), (x + q * L / n, y - W / k * 0.235, 0.3 + H * 0.4))
            m.hcyl(x, y + W / k * 0.12, H * 0.62, L / n * 0.55, H * 0.1, STEEL, 10)
        m.pipe([(-L / 2, y, H * 0.85), (L / 2, y, H * 0.85)], 0.12)


def transformer(m, L, W, H):
    m.box(0, 0, 0, L, W, 0.25, CONCRETE)
    m.box(0, 0, 0.25, L * 0.5, W * 0.6, H * 0.5, GREEN)
    for s in (-1, 1):
        for i in range(4):
            m.box(-L * 0.18 + L * 0.12 * i, s * W * 0.4, 0.35, L * 0.03, W * 0.16, H * 0.42, GREY, edge=False)
    for i in (-1, 0, 1):
        m.cone(i * L * 0.15, 0, 0.25 + H * 0.5, 0.14, 0.05, H * 0.22, BRICK, 8)
    m.hcyl(L * 0.05, W * 0.2, H * 0.82, L * 0.35, W * 0.08, GREY, 10)
    m.box(L * 0.4, 0, 0.25, L * 0.16, W * 0.6, H * 0.45, LIGHT)


# ------------------------------------------------------------------------------------------------ plastics, paper, textiles
def extruder(m, L, W, H):
    m.box(-L * 0.4, 0, 0, L * 0.18, W * 0.5, 0.9, BLUE)
    m.hcyl(-L * 0.31, 0, 1.1, L * 0.24, min(W * 0.09, 0.3), STEEL, 12)
    m.tube((-L * 0.4, 0, 1.3), (-L * 0.4, 0, min(H * 0.85, 2.8)), 0.12, min(W * 0.24, 0.8), GREY, 4)
    m.box(-L * 0.17, 0, 0.6, L * 0.03, W * 0.4, 0.9, ORANGE)
    m.box(0, 0, 0.55, L * 0.28, W * 0.32, 0.65, TEAL)
    m.legs(0, 0, 0, L * 0.26, W * 0.3, 0.55, 0.1)
    m.box(0, 0, 1.2, L * 0.27, W * 0.24, 0.04, WATER, edge=False)
    m.box(L * 0.22, 0, 0, L * 0.08, W * 0.4, 1.6, BLUE)
    m.box(L * 0.32, 0, 0, L * 0.06, W * 0.45, 1.5, ORANGE)
    m.belt(L * 0.43, 0, 0.9, L * 0.12, W * 0.45, STEEL)


def filmtower(m, L, W, H):
    m.frame(L * 0.12, 0, 0, L * 0.6, W * 0.7, H * 0.95, 3, 0.18)
    m.box(-L * 0.36, 0, 0, L * 0.2, W * 0.3, 1.2, BLUE)
    m.tube((-L * 0.36, 0, 1.2), (-L * 0.36, 0, 2.6), 0.15, 0.7, GREY, 4)
    m.vcyl(L * 0.12, 0, 0, min(W, L) * 0.1, 1.3, DARK, 14)
    m.cone(L * 0.12, 0, 1.3, min(W, L) * 0.08, min(W, L) * 0.17, H * 0.14, GLASS, 18)
    m.vcyl(L * 0.12, 0, 1.3 + H * 0.14, min(W, L) * 0.17, H * 0.45, GLASS, 18)
    m.hcyl(L * 0.12, 0, H * 0.86, W * 0.5, 0.18, STEEL, 10, "y")
    m.hcyl(L * 0.46, 0, 0.9, W * 0.5, 0.6, WHITE, 16, "y")


def imm(m, L, W, H):
    m.box(0, 0, 0, L * 0.96, W * 0.62, H * 0.38, LIGHT)
    for x in (-0.4, -0.24, -0.08):
        m.box(x * L, 0, H * 0.38, L * 0.045, W * 0.62, H * 0.36, BLUE)
    for y in (-1, 1):
        for z in (0.44, 0.68):
            m.hcyl(-L * 0.24, y * W * 0.24, H * z, L * 0.34, H * 0.025, STEEL, 6)
    m.box(L * 0.17, 0, H * 0.38, L * 0.34, W * 0.3, H * 0.18, STEEL)
    m.box(L * 0.4, 0, H * 0.38, L * 0.14, W * 0.42, H * 0.28, BLUE)
    m.tube((L * 0.24, 0, H * 0.56), (L * 0.24, 0, H), 0.08, W * 0.26, ORANGE, 4)
    m.box(-L * 0.02, -W * 0.42, H * 0.3, L * 0.08, 0.1, H * 0.42, BLACK, edge=False)


def blowm(m, L, W, H):
    m.box(0, 0, 0, L, W * 0.8, H * 0.26, DARK)
    m.box(-L * 0.1, 0, H * 0.26, L * 0.55, W * 0.7, H * 0.42, BLUE)
    m.box(-L * 0.1, -W * 0.36, H * 0.32, L * 0.4, 0.04, H * 0.28, GLASS)
    m.hcyl(L * 0.18, 0, H * 0.8, L * 0.5, H * 0.08, STEEL, 12)
    m.tube((L * 0.34, 0, H * 0.86), (L * 0.34, 0, H), 0.1, W * 0.22, ORANGE, 4)


def printer(m, L, W, H):
    n = max(min(int(L / 2.4), 8), 3)
    m.hcyl(-L * 0.46, 0, H * 0.28, W * 0.5, H * 0.18, WHITE, 16, "y")
    for i in range(n):
        x = -L * 0.36 + L * 0.72 * (i + 0.5) / n
        m.box(x, 0, 0, L * 0.72 / n * 0.6, W * 0.72, H * 0.55, (BLUE, TEAL, ORANGE, RED, GREEN)[i % 5])
        m.hcyl(x, 0, H * 0.62, W * 0.6, H * 0.08, STEEL, 12, "y")
    m.box(0, 0, H * 0.76, L * 0.7, W * 0.6, H * 0.16, LIGHT)
    m.hcyl(L * 0.46, 0, H * 0.28, W * 0.5, H * 0.18, WHITE, 16, "y")


def converting(m, L, W, H):
    m.hcyl(-L * 0.42, 0, H * 0.4, W * 0.7, H * 0.28, WHITE, 18, "y")
    m.box(-L * 0.16, 0, 0, L * 0.24, W * 0.8, H * 0.7, BLUE)
    m.belt(L * 0.06, 0, 0.9, L * 0.4, W * 0.6, STEEL)
    m.box(L * 0.16, 0, 0.9, L * 0.14, W * 0.75, H * 0.45, TEAL)
    m.hcyl(L * 0.42, 0, H * 0.34, W * 0.7, H * 0.2, WHITE, 18, "y")


def loom(m, L, W, H):
    r = min(L, W) * 0.36
    m.legs(0, 0, 0, L * 0.7, W * 0.7, H * 0.4, 0.14, BLUE)
    m.vcyl(0, 0, H * 0.4, r, H * 0.12, STEEL, 20)
    m.cone(0, 0, H * 0.52, r * 0.55, r * 0.35, H * 0.26, WHITE, 16)
    for sx in (-1, 1):
        for i in range(4):
            m.hcyl(sx * L * 0.45, 0, H * (0.15 + 0.17 * i), W * 0.6, 0.12, ORANGE, 8, "y")
    m.hcyl(0, 0, H * 0.94, W * 0.5, 0.18, WHITE, 12, "y")
    m.legs(0, 0, H * 0.4, L * 0.7, W * 0.6, H * 0.55, 0.08, BLUE)


def loomrow(m, L, W, H):
    k = max(min(int(W / 2.4), 4), 1)
    for j in range(k):
        y = -W / 2 + W * (j + 0.5) / k
        w = W / k * 0.7
        m.box(0, y, 0, L * 0.9, w * 0.6, H * 0.32, BLUE)
        m.box(0, y, H * 0.85, L * 0.9, w * 0.4, H * 0.08, GREY)
        for s in (-1, 1):
            m.box(s * L * 0.47, y, 0, L * 0.05, w, H * 0.95, TEAL)
        n = max(min(int(L / 1.6), 16), 4)
        for i in range(n):
            m.cone(-L * 0.42 + L * 0.84 * i / (n - 1), y, H * 0.32, 0.14, 0.07, H * 0.3, WHITE if i % 2 else YELLOW, 6, edge=False)


def winder(m, L, W, H):
    for s in (-1, 1):
        m.box(s * L * 0.38, 0, 0, L * 0.1, W * 0.6, H * 0.6, BLUE)
    m.hcyl(0, 0, H * 0.45, L * 0.68, min(W * 0.3, H * 0.3), WHITE, 20)
    m.box(0, -W * 0.45, 0, L * 0.7, 0.3, 0.3, DARK)
    m.box(L * 0.05, -W * 0.42, 0.3, L * 0.1, W * 0.2, H * 0.5, ORANGE)


def washline(m, L, W, H):
    m.belt(0, 0, 1.0, L, W * 0.55, STEEL)
    m.tube((-L * 0.44, 0, 1.0), (-L * 0.44, 0, H), W * 0.14, W * 0.4, GREY, 4)
    m.box(-L * 0.24, 0, 0.3, L * 0.18, W * 0.7, 0.9, BLUE)
    m.box(-L * 0.24, 0, 1.2, L * 0.17, W * 0.6, 0.05, WATER, edge=False)
    m.hcyl(0, 0, min(H * 0.62, 1.9), L * 0.18, min(W * 0.28, H * 0.28), TEAL, 16)
    m.box(L * 0.24, 0, 0.9, L * 0.16, W * 0.7, H * 0.4, LIGHT)
    m.box(L * 0.24, -W * 0.36, 1.1, L * 0.1, 0.05, H * 0.2, GLASS)


def pulper(m, L, W, H):
    r = min(L, W) * 0.45
    m.box(0, 0, 0, L * 0.6, W * 0.6, H * 0.18, CONCRETE)
    m.cone(0, 0, H * 0.18, r * 0.7, r, H * 0.7, STEEL, 22)
    m.vcyl(0, 0, H * 0.86, r * 0.9, 0.05, SALT, 22, edge=False)
    m.motor(L * 0.42, 0, 0, H * 0.2)
    m.deck(r * 0.9, 0, H * 0.7, 1.4, W * 0.6)


def paperm(m, L, W, H):
    m.box(0, 0, 0, L, W * 0.7, 0.4, CONCRETE)
    m.box(-L * 0.45, 0, 0.4, L * 0.06, W * 0.6, H * 0.4, TEAL)
    m.belt(-L * 0.31, 0, H * 0.32, L * 0.2, W * 0.55, WHITE)
    for i in range(2):
        for z in (0.24, 0.46):
            m.hcyl(-L * 0.17 + i * L * 0.05, 0, H * z, W * 0.6, H * 0.1, STEEL, 16, "y")
    n = max(min(int(L * 0.4 / max(H * 0.2, 0.8)), 14), 4)
    for i in range(n):
        m.hcyl(-L * 0.06 + L * 0.4 * i / (n - 1), 0, H * (0.26 if i % 2 else 0.5), W * 0.62, H * 0.13, ORANGE, 14, "y")
    m.box(L * 0.14, 0, H * 0.72, L * 0.44, W * 0.8, H * 0.2, LIGHT)
    m.hcyl(L * 0.44, 0, H * 0.32, W * 0.62, H * 0.24, WHITE, 20, "y")


def hotpress(m, L, W, H):
    m.belt(0, 0, 1.0, L, W * 0.5, WOOD)
    m.box(-L * 0.38, 0, 0.9, L * 0.12, W * 0.8, H * 0.6, TEAL)
    n = max(min(int(L * 0.42 / 1.6), 16), 5)
    for i in range(n):
        m.box(-L * 0.16 + L * 0.42 * i / (n - 1), 0, 0.2, L * 0.42 / n * 0.55, W * 0.85, H * 0.72, RED)
    m.box(L * 0.05, 0, H * 0.72 + 0.2, L * 0.44, W * 0.5, H * 0.12, DARK)
    m.box(L * 0.42, 0, 0.9, L * 0.05, W * 0.8, H * 0.4, BLUE)


def spinprep(m, L, W, H):
    for i in range(3):
        m.box(-L * 0.42, -W * 0.3 + W * 0.3 * i, 0, L * 0.12, W * 0.2, H * 0.4, SALT)
    m.box(-L * 0.22, 0, 0, L * 0.12, W * 0.5, H * 0.75, TEAL)
    m.pipe([(-L * 0.22, 0, H * 0.75), (-L * 0.22, 0, H), (L * 0.45, 0, H)], 0.22)
    n = max(min(int(W / 3), 5), 2)
    for i in range(n):
        y = -W * 0.42 + W * 0.84 * i / (n - 1)
        for x in (0.05, 0.32):
            m.hcyl(x * L, y, H * 0.3, W / n * 0.6, H * 0.2, STEEL, 14, "y")
            m.box(x * L + L * 0.08, y, 0, L * 0.08, W / n * 0.6, H * 0.4, BLUE)


def assembly(m, L, W, H):
    m.belt(0, 0, 0.9, L, W * 0.24, STEEL)
    n = max(min(int(L / 3), 14), 3)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        for s in (-1, 1):
            m.box(x, s * W * 0.32, 0.75, L / n * 0.62, W * 0.2, 0.08, WOOD if i % 2 else LIGHT)
            m.legs(x, s * W * 0.32, 0, L / n * 0.6, W * 0.18, 0.75, 0.07)
        if i % 3 == 1:
            m.cabinet(x, 0, 0.9, L / n * 0.7, W * 0.32, H * 0.55, BLUE, panel=False)
        else:
            m.box(x, 0, 0.92, L / n * 0.3, W * 0.13, 0.35, TEAL)
    m.box(0, 0, max(H * 0.9, 2.3), L, 0.2, 0.1, YELLOW)


def overhead(m, L, W, H):
    for s in (-1, 1):
        m.box(0, s * W * 0.32, H * 0.86, L, 0.15, 0.15, GREY)
        n = max(min(int(L / 1.6), 26), 6)
        for i in range(n):
            x = -L * 0.48 + L * 0.96 * i / (n - 1)
            m.line((x, s * W * 0.32, H * 0.86), (x, s * W * 0.32, H * 0.72))
            m.vcyl(x, s * W * 0.32, H * 0.42, 0.18, H * 0.3, "#E9C9B8", 6, edge=False)
    for i in range(3):
        m.box(-L * 0.3 + L * 0.3 * i, 0, 0, L * 0.1, W * 0.32, H * 0.4, STEEL)
    for sx in (-1, 0, 1):
        for sy in (-1, 1):
            m.box(sx * L * 0.48, sy * W * 0.42, 0, 0.15, 0.15, H * 0.88, GREY, edge=False)


def deboner(m, L, W, H):
    for i in range(3):
        x = -L * 0.33 + L * 0.33 * i
        m.box(x, 0, 0, L * 0.22, W * 0.5, H * 0.5, STEEL)
        m.tube((x, 0, H * 0.5), (x, 0, H * 0.95), 0.15, min(L * 0.11, W * 0.35), LIGHT, 4)
        m.hcyl(x + L * 0.1, 0, H * 0.35, L * 0.12, H * 0.1, GREY, 10)
    m.belt(0, -W * 0.38, 0.8, L, W * 0.2, WHITE)


def kettle(m, L, W, H):
    n = max(min(round(L / max(W, 1) + 0.4), 5), 2)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        r = min(L / n, W) * 0.4
        m.legs(x, 0, 0, r * 1.7, r * 1.7, H * 0.4, 0.1)
        m.dome((x, 0, H * 0.45), r, r * 0.8, STEEL, (0, 0, -1))
        m.vcyl(x, 0, H * 0.45, r, H * 0.25, STEEL)
        m.box(x, 0, H * 0.72, r * 2, 0.16, 0.12, DARK)
        m.vcyl(x, 0, H * 0.74, r * 0.18, H * 0.24, ORANGE, 10)


def dough(m, L, W, H):
    for i in range(2):
        m.box(-L * 0.42, -W * 0.25 + W * 0.5 * i, 0, L * 0.1, W * 0.3, H * 0.6, WHITE)
        m.vcyl(-L * 0.35, -W * 0.25 + W * 0.5 * i, 0, W * 0.12, H * 0.3, STEEL)
    m.tube((-L * 0.22, 0, 1.0), (-L * 0.22, 0, H * 0.9), W * 0.1, W * 0.28, STEEL, 4)
    m.belt(L * 0.08, 0, 1.0, L * 0.66, W * 0.45, SALT)
    m.box(-L * 0.08, 0, 1.0, L * 0.05, W * 0.55, H * 0.3, TEAL)
    m.box(L * 0.06, 0, 1.0, L * 0.05, W * 0.55, H * 0.3, TEAL)
    m.box(L * 0.32, 0, 0, L * 0.26, W * 0.8, H * 0.85, LIGHT)


def extruder_s(m, L, W, H):
    m.box(0, 0, 0, L, W * 0.7, H * 0.28, DARK)
    m.hcyl(-L * 0.02, 0, H * 0.45, L * 0.55, H * 0.13, STEEL, 14)
    m.box(L * 0.36, 0, H * 0.28, L * 0.24, W * 0.65, H * 0.35, BLUE)
    m.tube((L * 0.14, 0, H * 0.55), (L * 0.14, 0, H), 0.15, W * 0.36, GREY, 4)
    m.box(-L * 0.38, 0, H * 0.28, L * 0.14, W * 0.6, H * 0.35, ORANGE)


def solvext(m, L, W, H):
    m.box(-L * 0.15, 0, H * 0.12, L * 0.6, W * 0.6, H * 0.45, STEEL)
    m.legs(-L * 0.15, 0, 0, L * 0.58, W * 0.55, H * 0.12, 0.25)
    for i in range(5):
        m.vcyl(-L * 0.4 + L * 0.12 * i, 0, H * 0.57, 0.3, H * 0.08, GREY, 8)
    r = W * 0.25
    m.vcyl(L * 0.32, 0, 0, r, H * 0.8, STEEL)
    m.dome((L * 0.32, 0, H * 0.8), r, r * 0.4, STEEL)
    m.pipe([(L * 0.12, 0, H * 0.5), (L * 0.12, 0, H * 0.92), (L * 0.32, 0, H * 0.92)], 0.25)
    m.deck(0, -W * 0.4, H * 0.58, L * 0.9, 1.2)


def reactor_m(m, L, W, H):
    reactor(m, min(L, W), min(L, W), H)


def cooker_m(m, L, W, H):
    r = min(W * 0.36, H * 0.34)
    m.legs(0, 0, 0, L * 0.8, W * 0.7, H * 0.3, 0.12)
    m.hcyl(-L * 0.06, 0, H * 0.5, L * 0.7, r, STEEL, 18)
    m.tube((-L * 0.3, 0, H * 0.5 + r * 0.8), (-L * 0.3, 0, H), 0.2, W * 0.28, GREY, 4)
    m.box(L * 0.4, 0, 0, L * 0.18, W * 0.6, H * 0.75, BLUE)
    m.box(L * 0.4, -W * 0.33, H * 0.35, L * 0.1, 0.08, H * 0.25, BLACK, edge=False)


def vatline(m, L, W, H):
    n = max(min(int(L / 4), 4), 2)
    for i in range(n):
        x = -L * 0.32 + L * 0.5 * i / max(n - 1, 1)
        r = min(L * 0.5 / n, W) * 0.45
        m.vcyl(x, 0, 0.4, r, H * 0.4, STEEL, 20)
        m.vcyl(x, 0, 0.4 + H * 0.4, r * 0.92, 0.05, SALT, 20, edge=False)
        m.box(x, 0, H * 0.72, r * 2, 0.2, 0.2, DARK)
    m.box(L * 0.4, 0, 0, L * 0.16, W * 0.7, H * 0.7, STEEL)


def roaster(m, L, W, H):
    r = min(W * 0.42, H * 0.24)
    m.box(-L * 0.08, 0, 0, L * 0.6, W * 0.6, H * 0.26, DARK)
    m.hcyl(-L * 0.08, 0, H * 0.4, L * 0.46, r, RED, 20)
    m.vcyl(L * 0.36, 0, 0, W * 0.32, H * 0.2, STEEL)
    m.cone(-L * 0.28, 0, H * 0.68, W * 0.06, W * 0.22, H * 0.14, GREY)
    m.stack(L * 0.05, W * 0.2, H * 0.55, 0.14, H * 0.65, GREY)


def coldroom_s(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.92, WHITE)
    m.box(-L * 0.18, -W / 2 - 0.05, 0.1, L * 0.3, 0.12, H * 0.72, TEAL)
    m.box(L * 0.25, 0, H * 0.92, L * 0.3, W * 0.5, H * 0.16, GREY)


def tankrow(m, L, W, H):
    n, k = max(min(int(L / 5), 7), 3), 2 if W > 6 else 1
    for i in range(n):
        for j in range(k):
            x, y = -L / 2 + L * (i + 0.5) / n, (j - (k - 1) / 2) * W * 0.5
            r = min(L / n, W / k) * 0.42
            m.legs(x, y, 0, r * 1.5, r * 1.5, H * 0.18, 0.18)
            m.cone(x, y, H * 0.1, r * 0.2, r, H * 0.15, STEEL)
            m.vcyl(x, y, H * 0.25, r, H * 0.6, STEEL)
            m.cone(x, y, H * 0.85, r, 0.2, H * 0.08, LIGHT)
    m.deck(0, 0, H * 0.94, L, 1.2)


# ------------------------------------------------------------------------------------------------ pharma and packing
def tabletpress(m, L, W, H):
    m.box(0, 0, 0, L * 0.85, W * 0.85, H * 0.4, STEEL)
    m.box(0, 0, H * 0.4, L * 0.8, W * 0.8, H * 0.32, GLASS)
    m.vcyl(0, 0, H * 0.42, min(L, W) * 0.3, H * 0.2, STEEL)
    m.box(0, 0, H * 0.72, L * 0.85, W * 0.85, H * 0.1, STEEL)
    m.cone(0, 0, H * 0.82, 0.08, min(L, W) * 0.2, H * 0.18, STEEL)


def packline(m, L, W, H):
    m.belt(0, 0, 0.95, L, W * 0.28, STEEL)
    parts = ((-0.4, 0.13, 0.75, WHITE), (-0.18, 0.18, 1.0, BLUE), (0.1, 0.14, 0.8, TEAL), (0.32, 0.12, 0.9, WHITE))
    for x, l, h, c in parts:
        m.cabinet(x * L, 0, 0, L * l, W * 0.85, H * h * 0.95, c, panel=x > 0)
    m.vcyl(-L * 0.18, 0, H * 0.95, min(W, L) * 0.1, H * 0.16, STEEL)


def bfs(m, L, W, H):
    m.box(0, 0, 0, L, W * 0.8, H * 0.35, STEEL)
    m.box(-L * 0.08, 0, H * 0.35, L * 0.7, W * 0.7, H * 0.4, GLASS)
    m.box(L * 0.36, 0, H * 0.35, L * 0.24, W * 0.7, H * 0.5, BLUE)
    m.tube((L * 0.36, 0, H * 0.85), (L * 0.36, 0, H * 1.1), 0.15, W * 0.25, GREY, 4)
    m.belt(-L * 0.62, 0, 0.9, L * 0.25, W * 0.3)


def ahu(m, L, W, H):
    m.box(0, 0, 0.25, L, W * 0.55, H * 0.6, LIGHT)
    for i in range(1, 4):
        x = -L / 2 + L * i / 4
        m.line((x, -W * 0.276, 0.25), (x, -W * 0.276, 0.25 + H * 0.6))
    m.box(0, 0, 0, L, W * 0.5, 0.25, DARK)
    m.box(L * 0.3, W * 0.1, 0.25 + H * 0.6, L * 0.2, W * 0.35, H * 0.3, STEEL)
    m.box(-L * 0.05, W * 0.1, H * 0.95, L * 0.9, W * 0.3, H * 0.16, STEEL)


def bottling(m, L, W, H):
    pts = [(-L * 0.48, W * 0.25), (-L * 0.2, W * 0.25), (-L * 0.2, -W * 0.2), (L * 0.48, -W * 0.2)]
    m.belt(-L * 0.34, W * 0.25, 1.0, L * 0.3, min(W * 0.1, 0.8), STEEL)
    m.belt(L * 0.14, -W * 0.2, 1.0, L * 0.68, min(W * 0.1, 0.8), STEEL)
    for x, y, k in ((-0.36, 0.25, 0.16), (-0.2, 0.02, 0.24)):          # rinser and rotary filler
        r = min(W * k, L * 0.1)
        m.vcyl(x * L, y * W, 0, r, H * 0.35, STEEL, 22)
        m.vcyl(x * L, y * W, H * 0.35, r * 0.35, H * 0.35, STEEL, 12)
        m.vcyl(x * L, y * W, H * 0.7, r, H * 0.14, BLUE, 22)
        for i in range(12):
            a = i * pi / 6
            m.vcyl(x * L + r * 0.86 * math.cos(a), y * W + r * 0.86 * math.sin(a), H * 0.36, 0.06, H * 0.2, GLASS, 5, edge=False)
    m.cabinet(L * 0.05, -W * 0.2, 0, L * 0.1, W * 0.3, H * 0.75, WHITE)
    m.cabinet(L * 0.24, -W * 0.2, 0, L * 0.12, W * 0.34, H * 0.85, TEAL)
    m.box(L * 0.42, -W * 0.2, 0, L * 0.1, W * 0.3, 0.2, WOOD)
    m.box(L * 0.42, -W * 0.2, 0.2, L * 0.09, W * 0.28, H * 0.45, GLASS)
    del pts


def vffs(m, L, W, H):
    n = max(min(round(L / 2.2), 4), 1)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.box(x, 0, 0.8, min(L / n * 0.6, 1.3), W * 0.6, H * 0.4, BLUE)
        m.legs(x, 0, 0, min(L / n * 0.6, 1.3), W * 0.6, 0.8, 0.1)
        m.cone(x, 0, H * 0.62, 0.12, 0.45, H * 0.16, STEEL, 12)
        m.vcyl(x, 0, H * 0.8, 0.5, H * 0.14, STEEL, 10)
        m.belt(x, -W * 0.6, 0.7, 0.6, W * 0.7)


def cylrack(m, L, W, H):
    m.box(0, W * 0.4, 0, L, W * 0.14, H * 0.9, BLUE)
    n = max(min(int(L / 0.6), 22), 5)
    for j in range(2):
        for i in range(n):
            x = -L * 0.46 + L * 0.92 * i / (n - 1)
            m.vcyl(x, -W * 0.12 - W * 0.24 * j, 0, 0.14, min(H * 0.6, 1.5), (GREEN, YELLOW, WHITE)[(i + j) % 3], 8, edge=False)
    m.pipe([(-L * 0.48, W * 0.3, H * 0.75), (L * 0.48, W * 0.3, H * 0.75)], 0.06, YELLOW)


def bagging(m, L, W, H):
    m.frame(-L * 0.34, 0, 0, L * 0.2, W * 0.55, H * 0.55, 1, 0.16)
    m.cone(-L * 0.34, 0, H * 0.4, 0.2, min(L * 0.1, W * 0.26), H * 0.25, STEEL)
    m.vcyl(-L * 0.34, 0, H * 0.65, min(L * 0.1, W * 0.26), H * 0.3, STEEL)
    m.belt(-L * 0.04, 0, 0.9, L * 0.62, W * 0.2)
    for x in (-0.12, 0.02, 0.14):
        m.box(x * L, 0, 0.92, L * 0.06, W * 0.13, 0.22, SALT)
    m.frame(L * 0.34, 0, 0, L * 0.18, W * 0.6, H * 0.62, 1, 0.16, YELLOW)
    m.box(L * 0.34, 0, 0.12, L * 0.12, W * 0.34, H * 0.28, SALT)
    m.box(L * 0.34, 0, 0, L * 0.13, W * 0.36, 0.12, WOOD)


def palletiser(m, L, W, H):
    m.belt(-L * 0.26, 0, 0.9, L * 0.48, W * 0.18)
    m.frame(L * 0.1, 0, 0, L * 0.34, W * 0.6, H * 0.85, 1, 0.14, YELLOW)
    m.box(L * 0.1, 0, 0.14, L * 0.18, W * 0.3, H * 0.4, "#C9A06C")
    m.box(L * 0.1, 0, H * 0.6, L * 0.2, W * 0.32, H * 0.08, DARK)
    m.vcyl(L * 0.4, 0, 0, min(L, W) * 0.14, 0.2, STEEL)
    m.box(L * 0.4, 0, 0.2, L * 0.13, W * 0.22, H * 0.45, GLASS)


def truck(m, L=11.0, W=2.5, H=3.6, color=BLUE, tanker=False):
    """A lorry, for scale."""
    m.box(L * 0.41, 0, 0.7, L * 0.16, W, H * 0.62, color)
    m.box(L * 0.488, 0, 1.6, 0.05, W * 0.85, H * 0.24, BLACK, edge=False)
    if tanker:
        m.hcyl(-L * 0.1, 0, H * 0.62, L * 0.76, W * 0.46, WHITE, 16)
    else:
        m.box(-L * 0.1, 0, 1.1, L * 0.78, W, H - 1.1, WHITE)
    m.box(-0.05 * L, 0, 0.75, L * 0.88, W * 0.5, 0.3, DARK, edge=False)
    for x in (-0.42, -0.32, 0.18, 0.4):
        for s in (-1, 1):
            m.hcyl(x * L, s * W * 0.44, 0.5, 0.3, 0.5, BLACK, 10, "y")


def loadbay(m, L, W, H):
    m.frame(0, 0, 0, L, W * 1.2, H * 0.62, 1, 0.22)
    m.cone(0, 0, H * 0.5, 0.25, min(L, W) * 0.34, H * 0.16, STEEL)
    m.vcyl(0, 0, H * 0.66, min(L, W) * 0.34, H * 0.34, LIGHT)
    t = Mesh()
    truck(t, 9.0, 2.5, 3.4, RED)
    m.place(t, 0, 0)


def batchplant(m, L, W, H):
    for i in range(4):
        x = -L * 0.4 + L * 0.14 * i
        m.tube((x, 0, 1.2), (x, 0, 3.4), 0.3, min(L * 0.09, W * 0.3), GREY, 4)
        m.box(x, 0, 3.4, L * 0.13, W * 0.42, 1.0, ORANGE)
        m.legs(x, 0, 0, L * 0.12, W * 0.4, 2.4, 0.16)
    m.belt(-L * 0.2, 0, 1.0, L * 0.58, 1.0)
    m.frame(L * 0.28, 0, 0, L * 0.24, W * 0.55, H * 0.55, 2, 0.24)
    m.box(L * 0.28, 0, H * 0.34, L * 0.18, W * 0.42, H * 0.2, BLUE)
    for y in (-0.36, 0.36):
        m.vcyl(L * 0.44, y * W, 3.0, W * 0.13, H * 0.66, LIGHT)
        m.cone(L * 0.44, y * W, 1.4, 0.2, W * 0.13, 1.6, GREY)
        m.legs(L * 0.44, y * W, 0, W * 0.22, W * 0.22, 3.0, 0.16)
    m.tube((L * 0.05, 0, 1.0), (L * 0.24, 0, H * 0.6), 0.4, 0.4, DARK, 4)


def blockm(m, L, W, H):
    m.belt(L * 0.1, 0, 0.8, L * 0.8, W * 0.3)
    m.box(-L * 0.28, 0, 0, L * 0.18, W * 0.5, H * 0.7, YELLOW)
    m.tube((-L * 0.28, 0, H * 0.7), (-L * 0.28, 0, H), 0.4, W * 0.24, GREY, 4)
    for i in range(6):
        m.box(-L * 0.1 + L * 0.1 * i, 0, 0.82, L * 0.06, W * 0.24, 0.25, CONCRETE)
    m.frame(L * 0.44, 0, 0, L * 0.1, W * 0.6, H * 0.8, 1, 0.16, YELLOW)


def racks(m, L, W, H):
    n, k = max(min(int(L / 3), 10), 2), max(min(int(W / 3), 4), 1)
    lv = max(min(int(H / 0.9), 6), 3)
    for i in range(n):
        for j in range(k):
            x, y = -L / 2 + L * (i + 0.5) / n, -W / 2 + W * (j + 0.5) / k
            m.legs(x, y, 0, L / n * 0.86, W / k * 0.6, H * 0.92, 0.1, BLUE)
            for q in range(lv):
                m.box(x, y, H * 0.9 * (q + 0.5) / lv, L / n * 0.84, W / k * 0.56, H * 0.9 / lv * 0.4,
                      (CONCRETE, "#B9B6AB")[q % 2], edge=False)


def benches(m, L, W, H):
    n, k = max(min(int(L / 6), 9), 2), max(min(int(W / 4), 4), 1)
    for i in range(n):
        for j in range(k):
            x, y = -L / 2 + L * (i + 0.5) / n, -W / 2 + W * (j + 0.5) / k
            m.box(x, y, 0, L / n * 0.84, W / k * 0.6, H * 0.3, STEEL)
            m.box(x, y, H * 0.3, L / n * 0.76, W / k * 0.46, H * 0.3, (SALT, CONCRETE)[(i + j) % 2])
    m.box(0, 0, H * 1.6, 0.5, W, 0.4, YELLOW)
    for s in (-1, 1):
        m.box(0, s * W * 0.5, 0, 0.4, 0.3, H * 1.6, YELLOW)


def gangsaw(m, L, W, H):
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.box(sx * L * 0.4, sy * W * 0.42, 0, 0.5, 0.5, H * 0.95, BLUE)
    m.box(0, 0, H * 0.85, L * 0.9, W * 0.95, H * 0.12, BLUE)
    m.box(0, 0, 0.3, L * 0.42, W * 0.6, H * 0.4, SALT)
    for i in range(7):
        m.box(0, -W * 0.27 + W * 0.09 * i, H * 0.5, L * 0.72, 0.05, H * 0.1, DARK, edge=False)
    m.hcyl(L * 0.52, 0, H * 0.4, W * 0.14, H * 0.28, ORANGE, 20, "y")


# ------------------------------------------------------------------------------------------------ water, waste, ponds
def clarifier(m, L, W, H):
    r = L / 2
    m.vcyl(0, 0, 0, r, H * 0.8, CONCRETE, 30)
    m.vcyl(0, 0, H * 0.8 - 0.02, r * 0.95, 0.05, WATER, 30, edge=False)
    m.vcyl(0, 0, H * 0.8, max(r * 0.12, 0.3), H * 0.25, GREY, 12)
    m.box(r * 0.5, 0, H, r, 0.8, 0.15, GREY)
    m.line((0, -0.4, H + 0.9), (r, -0.4, H + 0.9))
    m.line((0, 0.4, H + 0.9), (r, 0.4, H + 0.9))


def clar_rect(m, L, W, H):
    m.box(0, 0, 0, L, W, H * 0.75, BLUE)
    m.box(0, 0, H * 0.75, L * 0.94, W * 0.88, 0.05, WATER, edge=False)
    for i in range(3):
        m.box(-L * 0.3 + L * 0.3 * i, 0, H * 0.8, 0.12, W, 0.12, DARK)
    m.vcyl(L * 0.42, W * 0.75, 0, W * 0.16, H * 0.9, STEEL)


def basin(m, L, W, H):
    t = 0.3
    for s in (-1, 1):
        m.box(0, s * (W / 2 - t / 2), 0, L, t, H * 0.6, CONCRETE)
        m.box(s * (L / 2 - t / 2), 0, 0, t, W, H * 0.6, CONCRETE)
    m.box(0, 0, 0, L - 2 * t, W - 2 * t, H * 0.45, WATER, edge=False)
    m.box(0, 0, H * 0.6, L, 0.9, 0.12, GREY)
    n = max(min(int(L / 8), 4), 1)
    for i in range(n):
        x = -L / 2 + L * (i + 0.5) / n
        m.vcyl(x, W * 0.24, H * 0.45, 0.5, 0.5, WHITE, 10)
        m.vcyl(x, -W * 0.24, H * 0.45, 0.5, 0.5, WHITE, 10)


def windrow(m, L, W, H):
    n = max(min(int(W / 5), 8), 1)
    m.box(0, 0, 0, L, W, 0.1, CONCRETE)
    for i in range(n):
        y = -W / 2 + W * (i + 0.5) / n
        m.prism(0, y, 0.1, L * 0.88, [(-W / n * 0.36, 0), (W / n * 0.36, 0), (0, H)], "#7A6242")
    m.box(L * 0.2, 0, 0.3, 2.6, 3.4, 2.2, YELLOW)


def baler(m, L, W, H):
    m.box(0, 0, 0, L * 0.6, W * 0.6, H * 0.5, GREEN)
    m.tube((-L * 0.1, 0, H * 0.5), (-L * 0.1, 0, H), W * 0.3, W * 0.52, GREY, 4)
    for i in range(2):
        m.box(L * 0.38 + L * 0.02 * i, 0, 0.02 + i * H * 0.3, L * 0.16, W * 0.44, H * 0.28, "#A9B7C0")


def pond(m, L, W, H, color="#9FCAD6"):
    m.box(0, 0, 0, L, W, 0.35, "#C8B48C")
    nx, ny = max(min(int(L / max(W, 1) * 3), 6), 2), 3
    for i in range(nx):
        for j in range(ny):
            x, y = -L / 2 + L * (i + 0.5) / nx, -W / 2 + W * (j + 0.5) / ny
            m.box(x, y, 0.35, L / nx * 0.92, W / ny * 0.92, 0.06, ("#7FBCD0", "#A9D2DA", "#D9DFD9", SALT)[min(i * 4 // nx, 3)])


def skid(m, L, W, H):
    m.box(0, 0, 0, L, W, 0.2, DARK)
    m.frame(0, 0, 0.2, L * 0.96, W * 0.92, H * 0.85, 1, 0.12, GREY)
    m.hcyl(-L * 0.12, W * 0.2, H * 0.62, L * 0.6, W * 0.12, STEEL, 14)
    m.vcyl(L * 0.3, W * 0.1, 0.2, W * 0.14, H * 0.6, STEEL, 14)
    for i in range(2):
        p = Mesh()
        pump(p, 1.5, 0.7, 0.9)
        m.place(p, -L * 0.28 + i * L * 0.26, -W * 0.25, 0.2)
    m.pipe([(-L * 0.4, -W * 0.1, H * 0.35), (L * 0.42, -W * 0.1, H * 0.35)], 0.08, TEAL)


def other(m, L, W, H):
    m.cabinet(0, 0, 0, L, W, H * 0.85, BLUE)
    m.vcyl(L * 0.25, 0, H * 0.85, min(L, W) * 0.14, H * 0.15, GREY)


# names used by the older published equations and by projects saved with earlier versions
ALIAS = {"cooling_tower": "cooling", "packaging": "packline", "filter": "filterpress", "membrane": "ro", "granulator": "kiln_s",
         "heat_exchanger": "hx", "vessel_vertical": "vessel_v", "vessel_horizontal": "bullet_s", "dryer": "spray", "motor": "pump",
         "coater": "drumblend"}


def machine(kind: str):
    """The drawing function of a kind of machine."""
    f = globals().get(ALIAS.get(kind, kind))
    return f if callable(f) and re.fullmatch(r"[a-z_]+", kind or "") and kind not in ("machine", "draw", "overall", "truck") else other


def draw(item: dict) -> tuple[Mesh, tuple]:
    """(mesh of one unit standing on the origin, (length, width, height, to scale))."""
    l, w, h, scale = overall(item)
    m = Mesh()
    machine(item.get("kind") or "other")(m, max(l, 0.5), max(w, 0.4), max(h, 0.5))
    return m, (l, w, h, scale)
