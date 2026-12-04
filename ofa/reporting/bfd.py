"""Block flow diagram (BFD) drawn from ``project.process`` with Matplotlib (used by the app and the PDF)."""
from __future__ import annotations

import io
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

TEAL, ORANGE, GREEN, GREY, INK = "#0F5C6E", "#D9732B", "#2E9C8F", "#8A979C", "#1B2A30"


def _box(ax, x, y, w, h, text, fc, ec, color=INK, size=9, bold=False, wrap=26):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=ec, lw=1.2))
    ax.text(x, y, "\n".join(textwrap.wrap(text, wrap)), ha="center", va="center", fontsize=size, color=color,
            fontweight="bold" if bold else "normal")


def _arrow(ax, a, b, color=INK, style="-", lw=1.2):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=11, color=color, lw=lw, linestyle=style,
                                 shrinkA=0, shrinkB=0))


def figure(process: dict, title: str = ""):
    steps = process.get("steps") or []
    if not steps:
        raise ValueError("no process steps to draw")
    n = len(steps)
    dy = 1.05
    H = n * dy + 2.2
    fig, ax = plt.subplots(figsize=(8.6, max(4.5, H * 0.62)))
    ax.set_xlim(0, 12)
    ax.set_ylim(-1.9, n * dy + 0.55)
    ax.axis("off")
    cx, bw, bh = 6.0, 3.4, 0.62
    ys = [n * dy - 0.3 - i * dy for i in range(n)]
    for i, (s, y) in enumerate(zip(steps, ys)):
        _box(ax, cx, y, bw, bh, s, "#E8F1F3", TEAL, bold=True)
        if i:
            _arrow(ax, (cx, ys[i - 1] - bh / 2), (cx, y + bh / 2), TEAL, lw=1.6)
    feeds = process.get("feeds") or []
    for side, kind, color, style in [("left", "raw", ORANGE, "-"), ("right", "utility", GREY, "--")]:
        used: dict[int, int] = {}
        for f in [f for f in feeds if f.get("kind") == kind]:
            k = min(max(int(f.get("step", 0)), 0), n - 1)
            j = used.get(k, 0)
            used[k] = j + 1
            y = ys[k] + 0.2 - 0.46 * j
            x = 1.75 if side == "left" else 10.25
            _box(ax, x, y, 3.3, 0.42, f["name"], "white", color, size=7.2, wrap=34)
            if side == "left":
                _arrow(ax, (x + 1.65, y), (cx - bw / 2, y), color, style)
            else:
                _arrow(ax, (x - 1.65, y), (cx + bw / 2, y), color, style)
    # outputs
    yb = ys[-1] - bh / 2
    _box(ax, cx, -1.35, 3.4, 0.55, process.get("product") or "Product", TEAL, TEAL, color="white", bold=True)
    _arrow(ax, (cx, yb), (cx, -1.35 + 0.275), TEAL, lw=2)
    side_out = [f"By-product: {b}" for b in process.get("byproducts", [])] + \
               [f"Emission: {e}" for e in process.get("emissions", [])]
    for j, t in enumerate(side_out[:4]):
        y = -0.5 - 0.5 * j
        _box(ax, 10.25, y, 3.3, 0.44, t, "#EAF6F4", GREEN, size=7.0, wrap=36)
        _arrow(ax, (cx + bw / 2, yb + 0.05 - 0.1 * j), (10.25 - 1.6, y), GREEN)
    ax.text(0.1, -1.85, "Orange: raw materials · grey dashed: utilities · green: by-products and emissions",
            fontsize=7, color=GREY)
    if process.get("reaction"):
        ax.text(0.1, n * dy + 0.38, process["reaction"], fontsize=8, color=INK, style="italic")
    if title:
        ax.set_title(title, fontsize=11, color=INK, loc="left")
    fig.tight_layout()
    return fig


def png(process: dict, title: str = "", dpi: int = 160) -> bytes:
    fig = figure(process, title)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi)
    plt.close(fig)
    return buf.getvalue()
