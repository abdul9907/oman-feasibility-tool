"""The plant of one product: the shared plant type with the machines this product does not need left out, renamed or added.

Several products use the same plant type (chlorobenzene and vinyl chloride are both chlorinations) but not every machine of
it. ``catalog/variants.txt`` holds the differences; its first lines explain the notation. A product without an entry has the
plant type as it stands. A name that does not exist in the catalogue or in the plant type raises an error, so an entry can
never go stale unnoticed.
"""
from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from . import catalog
from .routes import Route, routes

FILE = Path(__file__).resolve().parent / "catalog" / "variants.txt"
_MACHINE = re.compile(r"^(.+):\s+(\w+)\s+(\S+)(?:\s+x(\d+))?$")


def _machine(text: str) -> tuple:
    m = _MACHINE.match(text)
    if not m:
        raise ValueError(f"variants: cannot read machine '{text}'")
    return m[1].strip(), m[2], m[3], int(m[4] or 1)


@lru_cache(maxsize=1)
def changes() -> dict:
    """Process id to its list of (sign, text) changes."""
    out: dict = {}
    group: list = []
    for ln in FILE.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        sign, text = ln[0], ln[1:].strip()
        if sign == "=":
            if not group or out[group[-1]]:                 # the lines before belong to another group of products
                group = []
            pid = catalog.slug(text)
            if pid not in catalog.processes() or pid in out:
                raise ValueError(f"variants: '{text}' is not a process of the catalogue, or is written twice")
            out[pid] = []
            group.append(pid)
        elif sign in "-~+>" and group:
            for pid in group:
                out[pid].append((sign, text))
        else:
            raise ValueError(f"variants: cannot read line '{ln}'")
    return out


def apply(route: Route, lines: list) -> Route:
    """``route`` with the changes of one product. A step left without machines goes too, unless it was given a new name (work
    done by hand or on the machines of the step before)."""
    machines, steps = list(route.equipment), list(route.steps)
    named = set()

    def index(name: str) -> int:
        for i, e in enumerate(machines):
            if e[1] == name:
                return i
        raise ValueError(f"variants: plant type {route.id} has no machine '{name}'")
    for sign, text in lines:
        if sign == "-":
            for name in text.split(";"):
                del machines[index(name.strip())]
        elif sign == "~":
            old, new = (x.strip() for x in text.split(" => "))
            i = index(old)
            step, _, tid, size, count = machines[i]
            machines[i] = (step, *_machine(new)) if ": " in new else (step, new, tid, size, count)
        else:
            step, name = text.split(" ", 1)
            if not 0 <= int(step) < len(steps):
                raise ValueError(f"variants: plant type {route.id} has no step {step}")
            if sign == ">":
                steps[int(step)] = name.strip()
                named.add(int(step))
            else:
                machines.append((int(step), *_machine(name)))
    machines.sort(key=lambda e: e[0])                       # stable: the order inside a step stays
    keep = [i for i in range(len(steps)) if i in named or any(e[0] == i for e in machines)]
    return replace(route, equipment=[(keep.index(e[0]), *e[1:]) for e in machines], steps=[steps[i] for i in keep])


@lru_cache(maxsize=None)
def route_for(pid: str) -> Route:
    """The plant of a catalogue process."""
    route = routes()[catalog.processes()[pid].route]
    lines = changes().get(pid)
    return apply(route, lines) if lines else route
