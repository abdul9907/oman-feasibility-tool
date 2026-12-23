"""Industrial process catalogue: every process the app lists, each with its own route, inputs, energy and price reference.

One line per process in the ``NN_sector.txt`` files::

    Name; other names | route id | typical size kt/yr | raw materials t per t | kWh, MMBtu, m³ water per t | HS@USD/t | options

``options`` (separated by ``;``): ``rx=`` reaction; ``by=name:t per t@USD/t`` by-product; ``co2=`` process CO₂ t/t;
``rho=``/``bulk=`` density; ``solid``; ``x=`` multiplier on the size of special machines (a simpler or heavier plant than
the route's reference); ``st=`` multiplier on the operators; ``pk=`` packaging multiplier; one capital letter = packaging type; ``logi=`` delivery OMR/t;
``note=`` remark; ``tolling`` service price; ``unlisted`` found by typing only, not shown in the lists.

Consumptions are screening figures written for this tool from general process knowledge (stoichiometry, typical yields and
published ranges). They are engineering estimates, labelled as such in the app, never measured plant data. Prices come from
UN Comtrade (see :mod:`ofa.data.trade_prices`); the USD/t written here is the fallback and the plausibility check.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).resolve().parent
PACKAGING = {   # code: (name, USD per t of product for a normal pack)
    "B": ("Packaging: 25-50 kg bags and pallets", 12.0), "J": ("Packaging: big bags", 8.0),
    "D": ("Packaging: drums and IBCs", 90.0), "L": ("Packaging: bottles or jars, caps, labels, cartons", 220.0),
    "C": ("Packaging: cans or pails and cartons", 300.0), "U": ("Packaging: pouches, sachets and cartons", 250.0),
    "X": ("Packaging: cartons and wrapping", 60.0), "V": ("Packaging: blisters, vials, leaflets and cartons", 6000.0),
    "P": ("Packaging: pallets and stretch wrap", 10.0)}


@dataclass
class Material:
    id: str
    name: str
    usd: float
    hs: str = ""
    local: bool = False


@dataclass
class Process:
    id: str
    name: str
    aliases: list
    industry: str
    route: str
    kty: float                      # typical plant size, thousand t/yr
    raws: list                      # (material id, t/t)
    kwh: float
    mmbtu: float
    water: float
    hs: str
    usd: float                      # screening price USD/t (fallback)
    rx: list = field(default_factory=list)
    byproducts: list = field(default_factory=list)      # (name, t/t, USD/t)
    co2: float = 0.0
    rho: float = 0.0
    bulk: float = 0.0
    solid: object = None
    x: float = 1.0
    st: float = 1.0                 # multiplier on the route's operators (more or less automated than usual)
    packs: str = ""
    pk: float = 1.0
    logi: float = -1.0
    note: str = ""
    flags: tuple = ()


def slug(name: str) -> str:
    s = re.sub(r"\(.*?\)", "", name.lower())
    return "cat_" + re.sub(r"[^a-z0-9]+", "_", s).strip("_")


@lru_cache(maxsize=1)
def materials() -> dict:
    out = {}
    for ln in (_DIR / "materials.txt").read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        mid, name, usd, hs, local = [x.strip() for x in ln.split("|")]
        if mid in out:
            raise ValueError(f"material {mid} is written twice")
        out[mid] = Material(mid, name, float(usd), "" if hs == "-" else hs, local == "L")
    return out


def _parse(ln: str, industry: str) -> Process:
    parts = [x.strip() for x in ln.split("|")]
    if len(parts) == 6:
        parts.append("")
    name, _, other = (x.strip() for x in parts[0].partition(";"))
    aliases = [x.strip() for x in other.split(",")]
    raws = [(k, float(v)) for k, v in (r.split(":") for r in parts[3].split(",") if r.strip())]
    kwh, mm, w = (float(x) for x in parts[4].split(","))
    hs, usd = parts[5].split("@")
    p = Process(slug(name), name, [a.lower() for a in aliases if a], industry, parts[1], float(parts[2]), raws, kwh, mm, w,
                "" if hs == "-" else hs, float(usd))
    flags = []
    options: list = []
    for o in (x.strip() for x in parts[6].split(";")):
        if "->" in o and "=" not in o:          # a further reaction step of the same ``rx=``
            options[-1] += " ; " + o
        elif o:
            options.append(o)
    for o in options:
        if o in PACKAGING:
            p.packs += o
        elif "=" not in o:
            if o == "solid":
                p.solid = True
            else:
                flags.append(o)
        else:
            k, v = o.split("=", 1)
            if k == "rx":
                p.rx = [r.strip() for r in v.split(" ; ")]
            elif k == "by":
                n, _, r = v.rpartition(":")
                t, u = r.split("@")
                p.byproducts.append((n.strip(), float(t), float(u)))
            elif k in ("note", "unitnote"):
                p.note = v
            elif k in ("co2", "rho", "bulk", "x", "st", "pk", "logi"):
                setattr(p, k, float(v))
            else:
                raise ValueError(f"{name}: unknown option {o}")
    if not p.packs and "pk=" in parts[6] and p.pk > 0:
        p.packs = "L"
    p.flags = tuple(flags)
    return p


@lru_cache(maxsize=1)
def processes() -> dict:
    out = {}
    for f in sorted(_DIR.glob("[0-9]*.txt")):
        industry = ""
        for ln in f.read_text(encoding="utf-8").splitlines():
            if ln.startswith("# industry:"):
                industry = ln.split(":", 1)[1].strip()
            elif ln.strip() and not ln.startswith("#"):
                p = _parse(ln, industry)
                if p.id in out:
                    raise ValueError(f"process {p.name} is written twice")
                out[p.id] = p
    return out


@lru_cache(maxsize=1)
def _names() -> dict:
    """Every name and alias (lower case, no punctuation) to its process id. A process's own name wins over an alias."""
    out = {}
    for p in processes().values():
        for a in p.aliases + [re.sub(r"\(.*?\)", "", p.name)]:
            out.setdefault(norm(a), p.id)
    for p in processes().values():
        out[norm(p.name)] = p.id
    return out


def norm(text: str) -> str:
    t = text.lower().replace("%", " ").replace("sulfur", "sulphur").replace("aluminum", "aluminium").replace("fiber", "fibre").replace("tire", "tyre")
    t = re.sub(r"[^a-z0-9.]+", " ", t)
    return " ".join(w for w in t.split() if w not in ("the", "a", "of", "and", "plant", "factory", "production", "manufacturing",
                                                      "manufacture", "project", "unit", "industry", "process", "for", "in", "oman"))


def _sing(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def match(product: str) -> tuple:
    """(process, share of the typed text its name covers) or (None, 0). 1.0 means an exact name or alias."""
    q = norm(product or "")
    if not q:
        return None, 0.0
    names, P = _names(), processes()
    for t in (q, norm(re.sub(r"\(.*?\)", " ", product))):       # as typed, then without what stands in brackets
        if t in names:
            return P[names[t]], 1.0
    qs = " ".join(_sing(w) for w in q.split())
    head, made_from, feed = qs.partition(" from ")               # "biodiesel from used cooking oil" is biodiesel
    best = None
    for n, pid in names.items():
        ns = " ".join(_sing(w) for w in n.split())
        if ns == qs:
            return P[pid], 1.0
        if made_from and re.search(rf"\b{re.escape(ns)}\b", feed) and not re.search(rf"\b{re.escape(ns)}\b", head):
            continue                                             # names the raw material, not the product
        # the typed text holds a whole alias of two words or more, or most of it: the longest one wins
        if ns and re.search(rf"\b{re.escape(ns)}\b", qs):
            share = len(ns) / len(qs)
            if (share >= 0.6 or (" " in ns and share >= 0.45)) and (best is None or share > best[0]):
                best = (min(share, 0.99), pid)
    if best is None and made_from:
        p, share = match(head)
        return p, min(share, 0.99)
    return (P[best[1]], best[0]) if best else (None, 0.0)


def find(product: str) -> Process | None:
    """The catalogue process a product name means, or None."""
    return match(product)[0]


@lru_cache(maxsize=1)
def _rarity() -> dict:
    """word -> how much it tells processes apart (log of processes per process that uses it)."""
    n: dict = {}
    for p in processes().values():
        for w in {_sing(w) for a in [p.name] + p.aliases for w in norm(a).split()}:
            n[w] = n.get(w, 0) + 1
    return {w: math.log(len(processes()) / k) for w, k in n.items()}


def scored(text: str) -> list:
    """[(score 0-1, process)] by words shared with the name and the aliases, best first. A rare word counts more than a
    common one ("sodium"), a word the library never uses counts against the match, and the last word of the typed name
    (the thing itself: "quinoa flour") counts half as much again."""
    q = [_sing(w) for w in norm(text).split() if len(w) > 2 and not w.isdigit()]
    if not q:
        return []
    rare = _rarity()
    unseen = math.log(2 * len(processes()))
    want = {w: rare.get(w, unseen) * (1.5 if w == q[-1] else 1.0) for w in q}
    total = sum(want.values()) or 1.0
    out = []
    for p in processes().values():
        best = 0.0
        for a in [p.name] + p.aliases:
            aw = {_sing(w) for w in norm(a).split()}
            both = want.keys() & aw
            if both:
                best = max(best, 0.7 * sum(want[w] for w in both) / total
                           + 0.3 * sum(rare[w] for w in both) / max(sum(rare[w] for w in aw), 0.1))
        if best:
            out.append((best, p))
    out.sort(key=lambda t: (-t[0], t[1].name))
    return out


def coverage(text: str, p: Process, also: str = "", skip=frozenset()) -> float:
    """Share (0-1) of what the typed name says that this process, or the words ``also``, says too. "Titanium sponge" is covered
    less than half by a sponge factory: the metal is missing. Words in ``skip`` (powder, tablets...) do not count."""
    q = {_sing(w) for w in norm(text).split() if len(w) > 2 and not w.isdigit() and w not in skip}
    rare, unseen = _rarity(), math.log(2 * len(processes()))
    known = {_sing(w) for a in [p.name, also] + p.aliases for w in norm(a).split()}
    total = sum(rare.get(w, unseen) for w in q)
    return sum(rare.get(w, unseen) for w in q & known) / total if total else 0.0


def search(text: str, limit: int = 6) -> list:
    """The catalogue processes closest to a typed text."""
    return [p for _, p in scored(text)[:limit]]


def by_industry() -> dict:
    """Processes to choose from, per industry. One flagged ``unlisted`` is only found by typing its name."""
    out: dict = {}
    for p in processes().values():
        if "unlisted" not in p.flags:
            out.setdefault(p.industry, []).append(p)
    return out


def typical_capacity(p: Process) -> tuple[float, str]:
    """Usual plant size as a capacity the user can start from: t/day, or t/year for small plants."""
    from ..routes import routes
    t_year = p.kty * 1000
    per_day = t_year / routes()[p.route].days
    if per_day >= 20:
        return float(f"{per_day:.2g}"), "t/day"
    return float(f"{t_year:.3g}"), "t/year"
