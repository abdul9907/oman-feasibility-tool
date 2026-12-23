"""What open sources say about a typed product that is not in the process library.

``investigate`` reads the encyclopedia article, the published studies and the trade statistics of the product (no key
needed) and turns them into three suggestions, each with its reason and link: the library process that works most like it,
the machines the article names, and a trade price. The user confirms or changes the process; no number of the article is
used. A source that does not answer gives a message, never a made-up value.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

from ..knowledge import catalog, equipment
from . import lookup

WIKI = "https://en.wikipedia.org/w/api.php"
MAKING = re.compile(r"^=+\s*(?:[^=]*\b)?(production|manufactur\w*|synthesis|preparation|process\w*|making|industrial)\b[^=]*=+$", re.I | re.M)
BROAD = {"28", "29", "30", "38", "39", "73", "84", "85", "90"}        # customs chapters whose products are made in very different ways
# words of an article -> kind of machine, in the order a plant uses them
MACHINES = {
    "crush": "crusher", "grind": "grinding mill", "mill": "grinding mill", "ball mill": "ball mill", "jet mill": "jet mill",
    "kiln": "kiln", "calcin": "calciner", "furnace": "furnace", "roast": "roaster", "reactor": "reactor", "autoclave": "autoclave",
    "ferment": "fermenter", "electroly": "electrolysis cells", "distill": "distillation column", "absor": "absorption column",
    "extract": "extractor", "crystalli": "crystalliser", "precipitat": "precipitation tank", "evaporat": "evaporator",
    "filter": "filter", "filtration": "filter", "centrifug": "centrifuge", "spray dr": "spray dryer", "dried": "dryer", "drying": "dryer",
    "granulat": "granulator", "extru": "extruder", "injection mo": "injection moulding machine", "mould": "moulds",
    "mold": "moulds", "press": "press", "sinter": "sintering furnace", "mix": "mixer", "blend": "blender", "coat": "coating machine",
    "weav": "loom", "spinning": "spinning machine", "weld": "welding station", "pasteur": "pasteuriser", "steril": "steriliser"}


def article(product: str, get: Optional[Callable] = None) -> Optional[dict]:
    """The encyclopedia article that names the product: {title, url, intro, making}, or None."""
    get = get or lookup._get
    hits = lookup.wikipedia(product, get)
    want = {lookup._stem(w) for w in lookup.words(product)}
    hits.sort(key=lambda h: -len(want & {lookup._stem(w) for w in lookup.words(h["title"])}))
    if not hits or not want & {lookup._stem(w) for w in lookup.words(hits[0]["title"])}:
        return None
    d = get(WIKI, dict(action="query", prop="extracts", explaintext=1, redirects=1, titles=hits[0]["title"], format="json"))
    pages = list(((d.get("query") or {}).get("pages") or {}).values())
    text = (pages[0].get("extract") if pages else "") or ""
    m = MAKING.search(text)
    return dict(title=hits[0]["title"], url=hits[0]["url"], intro=text.split("\n=")[0][:1500], making=text[m.start():m.start() + 5000] if m else "")


def machines(text: str) -> list[str]:
    """Kinds of machine the text speaks of, most often named first."""
    low, n = (text or "").lower(), {}
    for word, name in MACHINES.items():
        k = len(re.findall(r"\b" + re.escape(word), low))
        if k:
            n[name] = n.get(name, 0) + k
    return [name for name, _ in sorted(n.items(), key=lambda x: -x[1])]


def customs_neighbours(codes: list[dict]) -> list[tuple[str, str]]:
    """[(process id, why)] of library products in the customs group of the typed product, when the customs text names it."""
    best = codes[0] if codes else None
    if not best or not best.get("own"):
        return []
    text = best["text"].split(";")[0].strip()
    for n, group in ((4, "heading"), (2, "chapter")):
        if n == 2 and best["code"][:2] in BROAD:
            break
        near = [p for p in catalog.processes().values() if p.hs[:n] == best["code"][:n]]
        if near:
            near.sort(key=lambda p: -sum(a == b for a, b in zip(p.hs, best["code"])))
            return [(p.id, f"customs {group} {best['code'][:n]}, {text}") for p in near[:2]]
    return []


def closest(product: str, industry: str, art: Optional[dict], codes: tuple = ()) -> list[dict]:
    """Library processes that work most like the product, best first: [{id, name, why}]."""
    out, P = [], catalog.processes()

    def add(pid, why):
        if pid in P and all(x["id"] != pid for x in out):
            out.append(dict(id=pid, name=P[pid].name, why=why))
    rec = equipment.recognize(product, industry)
    # "Titanium sponge" is no foam rubber: customs files it under titanium, a word the recognised process does not have
    head, own = (codes[0], codes[0].get("own")) if codes else ({}, False)
    if own and rec["process"]:
        p = P[rec["process"]]
        first = lookup.words(head["text"])[:1]
        if p.hs[:2] != head["code"][:2] and first and not catalog.coverage(first[0], p):
            for pid, why in customs_neighbours(list(codes)):
                add(pid, why)
    sure = rec["sure"] and not out
    if sure:
        add(rec["process"], "the product name")
    if art:
        text = " ".join([art["intro"], art["making"]])
        first = re.split(r"(?<=[.!?])\s", art["intro"])[0]
        r2 = equipment.recognize(product, industry, technology=first)
        if r2["score"] >= 1:
            add(r2["process"], f"the first line of the article '{art['title']}'")
        low = " " + catalog.norm(text) + " "
        named = []
        for p in P.values():
            keys = [k for k in {catalog.norm(a) for a in [p.name] + p.aliases} if len(k) > 5]
            k = sum(low.count(" " + a + " ") for a in keys)
            if k:
                named.append((k, p.id))
        for k, pid in sorted(named, key=lambda x: -x[0])[:3]:
            add(pid, f"named {k} time{'s' if k > 1 else ''} in the article '{art['title']}'")
    for pid, why in customs_neighbours(list(codes)):
        add(pid, why)
    for p in catalog.search(product, 3):
        add(p.id, "similar name")
    if not sure:
        add(rec["process"], "the industry" if "industry" in rec["how"] else "the product name")
    return out[:6]


def investigate(product: str, industry: str = "", get: Optional[Callable] = None) -> dict:
    """{product, article, readings, processes, machines, codes, trade, messages} for a product that is not in the library."""
    get = get or lookup._get
    out = dict(product=product, article=None, readings=[], processes=[], machines=[], codes=[], trade=None, messages=[])
    try:
        out["article"] = article(product, get)
    except lookup.LookupFailed as e:
        out["messages"].append(str(e))
    out["readings"], msgs = lookup.reading(product, get)
    out["messages"] += msgs
    a = out["article"]
    out["machines"] = machines(a["making"] or a["intro"]) if a else []
    try:
        out["codes"] = lookup.match_hs(product, lookup.hs_table(get), 6)
        need = len(lookup.words(product))
        best = out["codes"][0] if out["codes"] else None
        if best and best["matched"] >= max(1, round(0.6 * need)):       # most words of the name stand in the HS text
            out["trade"] = lookup.both_values(best["code"], get)[0]
    except lookup.LookupFailed as e:
        out["messages"].append(str(e))
    out["processes"] = closest(product, industry, a, tuple(out["codes"]))
    out["messages"] = list(dict.fromkeys(out["messages"]))
    return out
