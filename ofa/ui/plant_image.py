"""The 3D plant as a still picture for the PDF report and the slides.

The web view is drawn by the browser; a report needs an image and the server has no browser. This small renderer takes the
same figure, looks at it from the same view point and fills the triangles with a depth buffer.
"""
from __future__ import annotations

import io

import numpy as np

from . import plant3d

EDGE_RGB = tuple(int(plant3d.EDGE[i:i + 2], 16) for i in (1, 3, 5))


def _project(x, y, z, k, off, scale):
    """Screen position (pixels, y down) and depth (larger = nearer) of points in metres."""
    p = np.stack([np.asarray(x, float), np.asarray(y, float), np.asarray(z, float)], 1)
    sx, sy = p @ np.array(plant3d.RIGHT) * k, p @ np.array(plant3d.UP) * k
    depth = p @ np.array(plant3d.EYE) / np.linalg.norm(plant3d.EYE)
    return (sx - off[0]) * scale, (off[1] - sy) * scale, depth


def _fill(img, zbuf, px, py, pz, faces, colors):
    h, w = zbuf.shape
    for (a, b, c), col in zip(faces, colors):
        xa, ya, xb, yb, xc, yc = px[a], py[a], px[b], py[b], px[c], py[c]
        area = (xb - xa) * (yc - ya) - (xc - xa) * (yb - ya)
        if abs(area) < 1e-6:
            continue
        x0, x1 = max(int(min(xa, xb, xc)), 0), min(int(max(xa, xb, xc)) + 1, w - 1)
        y0, y1 = max(int(min(ya, yb, yc)), 0), min(int(max(ya, yb, yc)) + 1, h - 1)
        if x1 < x0 or y1 < y0:
            continue
        gx = np.arange(x0, x1 + 1) + 0.5
        gy = (np.arange(y0, y1 + 1) + 0.5)[:, None]
        u = ((xb - gx) * (yc - gy) - (xc - gx) * (yb - gy)) / area
        v = ((xc - gx) * (ya - gy) - (xa - gx) * (yc - gy)) / area
        t = 1.0 - u - v
        depth = u * pz[a] + v * pz[b] + t * pz[c]
        part = zbuf[y0:y1 + 1, x0:x1 + 1]
        hit = (u >= -1e-9) & (v >= -1e-9) & (t >= -1e-9) & (depth > part)
        if hit.any():
            part[hit] = depth[hit]
            img[y0:y1 + 1, x0:x1 + 1][hit] = col


def _strokes(img, zbuf, px, py, pz, bias):
    """Thin lines (parts separated by nan), hidden behind the machines in front of them."""
    ok = ~(np.isnan(px[:-1]) | np.isnan(px[1:]))
    a = np.flatnonzero(ok)
    if not len(a):
        return
    n = np.maximum(np.hypot(px[a + 1] - px[a], py[a + 1] - py[a]).astype(int) + 1, 1)
    seg = np.repeat(np.arange(len(a)), n)
    t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / np.maximum(n - 1, 1)[seg]
    i = a[seg]
    x, y = px[i] + (px[i + 1] - px[i]) * t, py[i] + (py[i + 1] - py[i]) * t
    z = pz[i] + (pz[i + 1] - pz[i]) * t + bias
    xi, yi = x.astype(int), y.astype(int)
    h, w = zbuf.shape
    inside = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
    xi, yi, z = xi[inside], yi[inside], z[inside]
    seen = z >= zbuf[yi, xi]
    img[yi[seen], xi[seen]] = EDGE_RGB


def png(rows: list[dict], view: str = "site", width: int = 1700, names: bool = False) -> bytes:
    """PNG of the plant from the usual view point; machines carry the numbers of the equipment table (or their names)."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont
    fig = plant3d.figure(rows, view=view, names=names)
    if not fig.data:
        return b""
    ratio = fig.layout.scene.aspectratio
    axis = fig.layout.scene.xaxis.range
    k = ratio.x / (axis[1] - axis[0])
    meshes = [t for t in fig.data if t.type == "mesh3d"]
    texts = next(t for t in fig.data if t.name == "labels")
    pts = [_project(t.x, t.y, t.z, k, (0, 0), 1.0)[:2] for t in meshes + [texts]]
    x0, x1 = min(p[0].min() for p in pts) - 0.03, max(p[0].max() for p in pts) + 0.03
    y0, y1 = min(p[1].min() for p in pts) - 0.05, max(p[1].max() for p in pts) + 0.02      # y is down here
    big = 2                                                        # drawn at twice the size, then reduced for smooth edges
    scale = width * big / (x1 - x0)
    off = (x0, -y0)
    w, h = width * big, int((y1 - y0) * scale)
    img = np.full((h, w, 3), 255, np.uint8)
    zbuf = np.full((h, w), -np.inf, np.float32)
    for t in meshes:
        px, py, pz = _project(t.x, t.y, t.z, k, off, scale)
        rgb = {c: tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in set(t.facecolor)}
        _fill(img, zbuf, px, py, pz, zip(t.i, t.j, t.k), [rgb[c] for c in t.facecolor])
    for t in fig.data:
        if t.type == "scatter3d" and t.mode == "lines":
            px, py, pz = _project(t.x, t.y, t.z, k, off, scale)
            _strokes(img, zbuf, px, py, pz, 0.12)
            _strokes(img, zbuf, px + 1, py, pz, 0.12)
    pic = Image.fromarray(img).resize((width, h // big), Image.LANCZOS)
    draw = ImageDraw.Draw(pic)
    size = round((11 if names else 13.5) * width / 1000)
    font = ImageFont.truetype(font_manager.findfont("DejaVu Sans" if names else "DejaVu Sans:bold"), size)
    px, py, _ = _project(texts.x, texts.y, texts.z, k, off, scale / big)
    for x, y, text in zip(px, py, texts.text):
        draw.text((x, y), text, font=font, fill="#14222D", anchor="mm", stroke_width=max(size // 7, 2), stroke_fill="white")
    out = io.BytesIO()
    pic.save(out, "PNG")
    return out.getvalue()
