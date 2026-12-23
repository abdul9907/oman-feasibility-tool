"""Plant routes: the process steps and main machines behind each kind of factory.

One route per block in the ``*.txt`` files of this folder::

    @id|Name|phase key=value ...          phase = fluid | solid | solid_fluid
    > step 1|step 2|...|step 6
    step-number equipment name: type size-expression [xN parallel or successive units]

``type`` is an id of :mod:`ofa.costing.equipment_types`. The size is a duty in that type's unit, written with
P product t/h, V product m³/h, F raw materials t/h, H process heat kW, EL electric load kW, VD product m³/day, SD bulk
product m³/day, PD product t/day, FD raw materials m³/day (bulk); ``=x`` is a fixed size. ``xN``: N identical units,
each with that size (tanks: each holds the stated days). All size factors are screening rules of thumb for this tool
(residence times, days of storage, specific power and area), to be confirmed by the detailed design.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).resolve().parent
_VAR = re.compile(r"\b(VD|SD|PD|FD|EL|P|V|F|H)\b")


@dataclass
class Route:
    id: str
    name: str
    phase: str
    steps: list
    equipment: list                 # (step index, name, type id, expression, count)
    env: str = ""                   # equipment family used by the environment module
    rho: float = 1.0                # product density t/m³ (liquid or solid)
    bulk: float = 0.0               # bulk density of the stored product t/m³
    solid: bool = False
    staff: tuple = (50, 5, 30, 6)   # reference kt/yr, engineers, operators, administration
    land: tuple = (50, 20000)       # reference kt/yr, m²
    inv: tuple = (50, 20)           # reference kt/yr, typical investment M USD (screening cross-check)
    build: int = 2
    life: int = 20
    hours: float = 24.0
    days: float = 330.0
    pct: float = 0.01               # selling and packaging cost, share of revenue
    logi: float = 4.0               # OMR/t delivery
    util: list = field(default_factory=list)
    bop: float = 0.0                # equipment not listed one by one (exchangers, drums, pumps, spares), share of the list
    lines: bool = False             # ready-built machinery lines: lighter capital-cost factors than a process plant


def _pair(v: str) -> list:
    a, b = v.split(":")
    return [float(a)] + [float(x) for x in b.split("/")]


def parse(text: str) -> list:
    out, r = [], None
    for ln in text.splitlines():
        ln = ln.split(" #")[0].strip()
        if not ln or ln.startswith("#"):
            continue
        if ln.startswith("@"):
            rid, name, meta = ln[1:].split("|")
            tok = meta.split()
            r = Route(rid.strip(), name.strip(), tok[0], [], [])
            for t in tok[1:]:
                k, v = t.split("=", 1)
                if k in ("staff", "land"):
                    setattr(r, k, tuple(_pair(v)))
                elif k == "inv":
                    a, b = v.split("@")
                    r.inv = (float(b), float(a))
                elif k == "util":
                    r.util = v.split(",")
                elif k == "env":
                    r.env = v
                elif k in ("solid", "lines"):
                    setattr(r, k, v == "1")
                elif k in ("build", "life"):
                    setattr(r, k, int(v))
                else:
                    setattr(r, k, float(v))
            out.append(r)
        elif ln.startswith(">"):
            r.steps = [s.strip() for s in ln[1:].split("|")]
        else:
            m = re.match(r"^(\d)\s+(.+):\s+(\w+)\s+(\S+)(?:\s+x(\d+))?$", ln)
            if not m:
                raise ValueError(f"route {r.id}: cannot read line '{ln}'")
            r.equipment.append((int(m[1]), m[2].strip(), m[3], m[4], int(m[5] or 1)))
    return out


@lru_cache(maxsize=1)
def routes() -> dict:
    out = {}
    for f in sorted(_DIR.glob("*.txt")):
        for r in parse(f.read_text(encoding="utf-8")):
            if r.id in out:
                raise ValueError(f"route {r.id} is written twice")
            out[r.id] = r
    return out


def evaluate(expr: str, ctx: dict) -> float:
    """Value of a size expression: products of numbers and duty names only."""
    e = expr.lstrip("=")
    val = 1.0
    for part in e.split("*"):
        val *= ctx[part] if _VAR.fullmatch(part) else float(part)
    return val
