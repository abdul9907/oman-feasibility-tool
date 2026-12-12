"""Vector artwork for the interface: a process-plant skyline drawn in code (no photographs, no regional motifs).

Everything is plain SVG built from rectangles, ellipses and lines, so it stays sharp at any zoom, adds no image
files and can be recoloured from the theme constants.
"""
from __future__ import annotations

import base64
import random

STEEL_DARK, STEEL, STEEL_LIGHT, AMBER, GRAPHITE = "#1F4E6B", "#3D6F8F", "#9FB6C6", "#E39B12", "#1B252E"


def _uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(" ".join(svg.split()).encode()).decode()


def _column(x, base, w, h, fill, rail):
    """Distillation column with platforms and a top head."""
    out = [f"<rect x='{x}' y='{base - h}' width='{w}' height='{h}' rx='{w / 2.6:.1f}' fill='{fill}'/>",
           f"<rect x='{x + w * .35:.1f}' y='{base - h - 14}' width='{w * .3:.1f}' height='16' fill='{fill}'/>"]
    for k in range(1, int(h // 38) + 1):
        y = base - k * 38
        out.append(f"<rect x='{x - 6}' y='{y}' width='{w + 12}' height='2.2' fill='{rail}'/>")
        out.append(f"<rect x='{x - 6}' y='{y - 7}' width='1.4' height='7' fill='{rail}'/>"
                   f"<rect x='{x + w + 4.6:.1f}' y='{y - 7}' width='1.4' height='7' fill='{rail}'/>")
    return "".join(out)


def _tank(x, base, w, h, fill, roof):
    return (f"<rect x='{x}' y='{base - h}' width='{w}' height='{h}' fill='{fill}'/>"
            f"<ellipse cx='{x + w / 2}' cy='{base - h}' rx='{w / 2}' ry='{h * .12:.1f}' fill='{roof}'/>"
            f"<rect x='{x}' y='{base - h * .55:.1f}' width='{w}' height='1.6' fill='{roof}' opacity='.6'/>")


def _rack(x0, x1, y, fill):
    out = [f"<rect x='{x0}' y='{y}' width='{x1 - x0}' height='4' fill='{fill}'/>",
           f"<rect x='{x0}' y='{y + 12}' width='{x1 - x0}' height='3' fill='{fill}' opacity='.8'/>"]
    for x in range(int(x0), int(x1) + 1, 34):
        out.append(f"<rect x='{x}' y='{y}' width='3' height='{400}' fill='{fill}'/>")
    return "".join(out)


def plant(width=800, height=455, base=380, seed=7, sky=True, lights=True, shrink=1.0) -> str:
    """The skyline SVG (string). ``sky`` adds the gradient and blueprint grid behind it."""
    rnd = random.Random(seed)
    s = [f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='{width}' height='{height}' "
         "preserveAspectRatio='xMaxYMid slice'>",
         "<defs><linearGradient id='sky' x1='0' y1='0' x2='0' y2='1'>"
         "<stop offset='0' stop-color='#DCE6EC'/><stop offset='.62' stop-color='#EEF2F4'/>"
         "<stop offset='1' stop-color='#F6F4EE'/></linearGradient>"
         "<linearGradient id='steel' x1='0' y1='0' x2='1' y2='0'><stop offset='0' stop-color='#7E99AC'/>"
         "<stop offset='.45' stop-color='#C9D6DF'/><stop offset='1' stop-color='#6F8A9D'/></linearGradient>"
         "<linearGradient id='steel2' x1='0' y1='0' x2='1' y2='0'><stop offset='0' stop-color='#4F6F86'/>"
         "<stop offset='.5' stop-color='#8FA8BA'/><stop offset='1' stop-color='#46657B'/></linearGradient>"
         "<pattern id='grid' width='28' height='28' patternUnits='userSpaceOnUse'>"
         "<path d='M28 0H0V28' fill='none' stroke='#1F4E6B' stroke-opacity='.07' stroke-width='1'/></pattern>"
         "</defs>"]
    if sky:
        s.append(f"<rect width='{width}' height='{height}' fill='url(#sky)'/>"
                 f"<rect width='{width}' height='{height}' fill='url(#grid)'/>")
    k = shrink
    s.append(f"<g transform='translate({width * (1 - k):.1f} {base * (1 - k):.1f}) scale({k})'>")
    # far layer: pale silhouettes
    far = "#B9C8D3"
    x = width * .28
    while x < width:
        h = rnd.choice([60, 90, 120, 150])
        w = rnd.choice([16, 22, 30])
        s.append(f"<rect x='{x:.0f}' y='{base - h}' width='{w}' height='{h}' fill='{far}'/>")
        x += w + rnd.choice([10, 18, 26])
    # chimney with steam
    cx = width * .80
    s.append(f"<rect x='{cx:.0f}' y='{base - 250}' width='18' height='250' fill='url(#steel2)'/>"
             f"<rect x='{cx:.0f}' y='{base - 236}' width='18' height='8' fill='{AMBER}'/>"
             f"<rect x='{cx:.0f}' y='{base - 214}' width='18' height='8' fill='#F4F1EA'/>")
    for i, (dx, dy, r) in enumerate([(9, -268, 14), (24, -290, 19), (44, -316, 25), (70, -340, 30)]):
        s.append(f"<circle cx='{cx + dx:.0f}' cy='{base + dy}' r='{r}' fill='#FFFFFF' opacity='{.75 - i * .15:.2f}'/>")
    # flare stack
    fx = width * .44
    s.append(f"<rect x='{fx:.0f}' y='{base - 300}' width='6' height='300' fill='{GRAPHITE}' opacity='.75'/>"
             f"<path d='M{fx + 3:.0f} {base - 330} q 9 14 0 30 q -9 -14 0 -30z' fill='{AMBER}'/>")
    # pipe rack behind the units
    s.append(_rack(width * .36, width * .98, base - 70, "#5C7A90"))
    # columns
    for x, w, h in [(.40, 30, 215), (.47, 24, 165), (.53, 36, 255), (.60, 22, 140), (.66, 28, 195)]:
        s.append(_column(width * x, base, w, h, "url(#steel)", "#5C7A90"))
    # sphere and storage tanks
    sx = width * .73
    s.append(f"<circle cx='{sx:.0f}' cy='{base - 48}' r='40' fill='url(#steel)'/>"
             f"<rect x='{sx - 30:.0f}' y='{base - 18}' width='4' height='18' fill='#5C7A90'/>"
             f"<rect x='{sx + 26:.0f}' y='{base - 18}' width='4' height='18' fill='#5C7A90'/>")
    for x, w, h in [(.86, 64, 70), (.94, 54, 58)]:
        s.append(_tank(width * x, base, w, h, "url(#steel)", "#E6ECF0"))
    if lights:
        for x, y in [(.41, 110), (.53, 150), (.55, 60), (.67, 120), (.47, 90), (.62, 40)]:
            s.append(f"<circle cx='{width * x:.0f}' cy='{base - y}' r='2.2' fill='{AMBER}'/>")
    s.append("</g>")
    # foreground: ground, hazard stripe
    s.append(f"<rect x='0' y='{base}' width='{width}' height='{height - base}' fill='#D5DCE1'/>"
             f"<rect x='0' y='{base}' width='{width}' height='3' fill='{GRAPHITE}' opacity='.5'/>")
    stripe = "".join(f"<path d='M{x} {base + 3} l10 0 l-8 8 l-10 0z' fill='{AMBER}'/>"
                     for x in range(int(width * (.35 if shrink == 1.0 else 1 - .62 * shrink)), width, 22))
    s.append(stripe)
    s.append("</svg>")
    return "".join(s)


def hero_uri() -> str:
    return _uri(plant(shrink=0.8))


def skyline_uri() -> str:
    """Small skyline for the foot of the sidebar (no sky, transparent background)."""
    return _uri(plant(width=520, height=300, base=290, seed=3, sky=False, lights=False))


def brand_uri(title1: str, title2: str, tagline: str, ink: str = GRAPHITE, muted: str = "#5B6873") -> str:
    """Sidebar brand block: a plant icon and the app name as vector text."""
    icon = (f"<g transform='translate(98 14)'>"
            f"<rect x='0' y='0' width='64' height='64' rx='12' fill='{STEEL_DARK}'/>"
            f"<rect x='12' y='22' width='9' height='32' rx='3' fill='#C9D6DF'/>"
            f"<rect x='25' y='12' width='11' height='42' rx='3.5' fill='#E6ECF0'/>"
            f"<rect x='40' y='30' width='13' height='24' fill='#9FB6C6'/>"
            f"<ellipse cx='46.5' cy='30' rx='6.5' ry='2.2' fill='#E6ECF0'/>"
            f"<rect x='8' y='54' width='48' height='3' fill='{AMBER}'/>"
            f"<circle cx='30.5' cy='8' r='3' fill='{AMBER}'/></g>")
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='260' height='170' viewBox='0 0 260 170'>{icon}"
           f"<text x='130' y='108' text-anchor='middle' font-family='Segoe UI, Helvetica, Arial, sans-serif' "
           f"font-size='17.5' font-weight='700' fill='{ink}'>{title1}</text>"
           f"<text x='130' y='130' text-anchor='middle' font-family='Segoe UI, Helvetica, Arial, sans-serif' "
           f"font-size='17.5' font-weight='700' fill='{ink}'>{title2}</text>"
           f"<text x='130' y='154' text-anchor='middle' font-family='Segoe UI, Helvetica, Arial, sans-serif' "
           f"font-size='12' letter-spacing='1.5' fill='{muted}'>{tagline}</text></svg>")
    return _uri(svg)
