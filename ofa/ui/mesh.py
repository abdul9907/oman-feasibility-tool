"""Small solid-geometry kit for the 3D plant: boxes, tubes, domes and prisms merged into one coloured triangle mesh.

Lengths are metres. ``Mesh`` keeps vertices, triangles with a colour each, and edge lines, so one machine (or a row of
identical machines) becomes a single Plotly trace.
"""
from __future__ import annotations

import math

STEEL, WHITE, LIGHT, GREY, DARK = "#B9C6CF", "#EEF1F3", "#DCE3E7", "#93A1AB", "#46535F"
BLUE, TEAL, GREEN, ORANGE, YELLOW = "#4C7EA8", "#3F8F89", "#6A9A62", "#DE8A3C", "#EDBE4A"
RED, BRICK, CONCRETE, SAND, WATER, GLASS = "#B9483E", "#B26A4C", "#C6C4BC", "#D9C7A0", "#6FB1CE", "#A9D3E2"
WOOD, BLACK, SALT = "#B98A56", "#2F3840", "#F4F1E8"


class Mesh:
    def __init__(self):
        self.v: list = []           # (x, y, z)
        self.f: list = []           # (i, j, k)
        self.c: list = []           # colour of each triangle
        self.e: list = []           # polylines [(x, y, z), ...]

    # ------------------------------------------------------------------ assembling
    def add(self, verts, faces, color, edges=()):
        n = len(self.v)
        self.v += verts
        self.f += [(a + n, b + n, c + n) for a, b, c in faces]
        self.c += [color] * len(faces)
        self.e += list(edges)

    def place(self, other: "Mesh", dx: float, dy: float, dz: float = 0.0, turn: bool = False, flip: bool = False):
        """Copy another mesh here; ``turn`` swaps its length to the y axis, ``flip`` mirrors it end to end."""
        s = -1.0 if flip else 1.0

        def t(p):
            x, y, z = p[0] * s, p[1], p[2]
            return (dx - y, dy + x, dz + z) if turn else (dx + x, dy + y, dz + z)
        n = len(self.v)
        self.v += [t(p) for p in other.v]
        self.f += [(a + n, b + n, c + n) for a, b, c in other.f]
        self.c += other.c
        self.e += [[t(p) for p in line] for line in other.e]

    def bounds(self):
        xs, ys, zs = zip(*self.v)
        return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)

    # ------------------------------------------------------------------ solids
    def box(self, x, y, z, l, w, h, color, edge=True):
        """Box centred on (x, y) standing on z."""
        a, b, c, d = x - l / 2, x + l / 2, y - w / 2, y + w / 2
        lo = [(a, c, z), (b, c, z), (b, d, z), (a, d, z)]
        hi = [(p[0], p[1], z + h) for p in lo]
        faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7)]
        for i in range(4):
            j = (i + 1) % 4
            faces += [(i, j, j + 4), (i, j + 4, i + 4)]
        self.add(lo + hi, faces, color, [lo + lo[:1], hi + hi[:1]] + [[lo[i], hi[i]] for i in range(4)] if edge else ())

    def prism(self, x, y, z, length, outline, color, edge=True, along="x"):
        """``outline`` [(across, up)] (convex, counter-clockwise) extruded over ``length`` along x (or y)."""
        n, h = len(outline), length / 2

        def p(t, q):
            return (x + t, y + q[0], z + q[1]) if along == "x" else (x + q[0], y + t, z + q[1])
        a, b = [p(-h, q) for q in outline], [p(h, q) for q in outline]
        faces = [(0, i + 1, i) for i in range(1, n - 1)] + [(n, n + i, n + i + 1) for i in range(1, n - 1)]
        for i in range(n):
            j = (i + 1) % n
            faces += [(i, j, j + n), (i, j + n, i + n)]
        self.add(a + b, faces, color, [a + a[:1], b + b[:1]] + [[a[i], b[i]] for i in range(n)] if edge else ())

    def tube(self, p0, p1, r0, r1, color, n=16, caps=True, edge=True):
        """Cylinder or cone between two points."""
        d = [p1[i] - p0[i] for i in range(3)]
        ln = math.sqrt(sum(q * q for q in d))
        if ln < 1e-6:                                    # nothing to draw
            return
        d = [q / ln for q in d]
        ref = (0.0, 0.0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0)
        u = (d[1] * ref[2] - d[2] * ref[1], d[2] * ref[0] - d[0] * ref[2], d[0] * ref[1] - d[1] * ref[0])
        lu = math.sqrt(sum(q * q for q in u))
        u = [q / lu for q in u]
        w = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
        rings = []
        for c, r in ((p0, r0), (p1, r1)):
            rings.append([tuple(c[k] + r * (math.cos(2 * math.pi * i / n) * u[k] + math.sin(2 * math.pi * i / n) * w[k])
                                for k in range(3)) for i in range(n)])
        verts = rings[0] + rings[1]
        faces = []
        for i in range(n):
            j = (i + 1) % n
            faces += [(i, j, j + n), (i, j + n, i + n)]
        if caps:
            verts += [tuple(p0), tuple(p1)]
            faces += [(2 * n, (i + 1) % n, i) for i in range(n)] + [(2 * n + 1, i + n, (i + 1) % n + n) for i in range(n)]
        lines = [r + r[:1] for r, rad in zip(rings, (r0, r1)) if rad > 0.02] if edge else ()
        self.add(verts, faces, color, lines)

    def vcyl(self, x, y, z, r, h, color, n=18, edge=True):
        self.tube((x, y, z), (x, y, z + h), r, r, color, n, edge=edge)

    def cone(self, x, y, z, r0, r1, h, color, n=18, edge=True):
        self.tube((x, y, z), (x, y, z + h), r0, r1, color, n, edge=edge)

    def hcyl(self, x, y, z, length, r, color, n=16, along="x"):
        """Horizontal cylinder centred on (x, y), axis at height z."""
        h = length / 2
        a, b = ((x - h, y, z), (x + h, y, z)) if along == "x" else ((x, y - h, z), (x, y + h, z))
        self.tube(a, b, r, r, color, n)

    def dome(self, c, r, h, color, axis=(0, 0, 1), n=18, m=4):
        """Half ellipsoid of radius ``r`` rising ``h`` from its base centre ``c`` along ``axis`` (z or ±x)."""
        verts, faces = [], []
        for i in range(m):
            t = math.pi / 2 * i / m
            for k in range(n):
                a = 2 * math.pi * k / n
                q, up = r * math.cos(t), h * math.sin(t)
                if axis[2]:
                    verts.append((c[0] + q * math.cos(a), c[1] + q * math.sin(a), c[2] + up * axis[2]))
                else:
                    verts.append((c[0] + up * axis[0], c[1] + q * math.cos(a), c[2] + q * math.sin(a)))
        for i in range(m - 1):
            for k in range(n):
                a, b = i * n + k, i * n + (k + 1) % n
                faces += [(a, b, b + n), (a, b + n, a + n)]
        top = len(verts)
        verts.append((c[0] + h * axis[0], c[1], c[2] + h * axis[2]))
        faces += [((m - 1) * n + k, (m - 1) * n + (k + 1) % n, top) for k in range(n)]
        self.add(verts, faces, color)

    def ball(self, x, y, z, r, color):
        self.dome((x, y, z), r, r, color)
        self.dome((x, y, z), r, r, color, (0, 0, -1))

    # ------------------------------------------------------------------ parts used by many machines
    def pipe(self, pts, r, color=GREY, n=8):
        for a, b in zip(pts, pts[1:]):
            if math.dist(a, b) > 1e-3:
                self.tube(a, b, r, r, color, n, caps=False, edge=False)

    def line(self, *pts):
        self.e.append(list(pts))

    def legs(self, x, y, z, l, w, h, t=0.12, color=DARK):
        for sx in (-1, 1):
            for sy in (-1, 1):
                self.box(x + sx * (l / 2 - t), y + sy * (w / 2 - t), z, t, t, h, color, edge=False)

    def deck(self, x, y, z, l, w, rail=1.0):
        """Steel walkway with a handrail."""
        self.box(x, y, z - 0.08, l, w, 0.08, GREY)
        c = [(x - l / 2, y - w / 2), (x + l / 2, y - w / 2), (x + l / 2, y + w / 2), (x - l / 2, y + w / 2)]
        self.line(*[(a, b, z + rail) for a, b in c + c[:1]])
        for a, b in c:
            self.line((a, b, z), (a, b, z + rail))

    def ladder(self, x, y, z0, z1):
        for d in (-0.22, 0.22):
            self.line((x + d, y, z0), (x + d, y, z1))
        k = max(int((z1 - z0) / 0.9), 1)
        for i in range(1, k + 1):
            z = z0 + (z1 - z0) * i / (k + 1)
            self.line((x - 0.22, y, z), (x + 0.22, y, z))

    def frame(self, x, y, z, l, w, h, levels=1, t=0.18, color=BLUE):
        """Open steel structure with floors as beams."""
        self.legs(x, y, z, l, w, h, t, color)
        for i in range(1, levels + 1):
            zz = z + h * i / levels - t
            for sy in (-1, 1):
                self.box(x, y + sy * (w / 2 - t), zz, l, t, t, color, edge=False)
            for sx in (-1, 1):
                self.box(x + sx * (l / 2 - t), y, zz, t, w, t, color, edge=False)

    def motor(self, x, y, z, s=0.5, color=ORANGE, along="x"):
        self.hcyl(x, y, z + s * 0.45, s * 1.3, s * 0.42, color, 10, along)

    def belt(self, x, y, z, l, w, top=DARK):
        """Flat conveyor: frame, belt and legs, its top at z."""
        self.box(x, y, z - 0.18, l, w, 0.14, GREY)
        self.box(x, y, z - 0.04, l * 0.99, w * 0.84, 0.05, top, edge=False)
        k = max(int(l / 3), 1)
        for i in range(k + 1):
            px = x - l / 2 + 0.15 + (l - 0.3) * i / k
            for sy in (-1, 1):
                self.box(px, y + sy * w * 0.42, 0, 0.08, 0.08, z - 0.18, DARK, edge=False)

    def cabinet(self, x, y, z, l, w, h, color, window=True, panel=True):
        """Machine housing with plinth, inspection window and control panel."""
        self.box(x, y, z, l, w, 0.12, DARK, edge=False)
        self.box(x, y, z + 0.12, l, w, h - 0.12, color)
        if window:
            self.box(x - l * 0.08, y - w / 2 - 0.012, z + h * 0.45, l * 0.5, 0.03, h * 0.35, GLASS)
        if panel:
            self.box(x + l * 0.36, y - w / 2 - 0.05, z + h * 0.4, min(l * 0.16, 0.8), 0.1, min(h * 0.32, 0.9), BLACK, edge=False)

    def stack(self, x, y, z, r, h, color=GREY):
        self.vcyl(x, y, z, r, h, color, 12)

    def saddles(self, x, y, l, r, z):
        """Two concrete saddles under a horizontal vessel whose axis is at height z."""
        for s in (-0.3, 0.3):
            self.box(x + s * l, y, 0, max(r * 0.35, 0.15), r * 1.7, max(z - r * 0.75, 0.05), CONCRETE)
