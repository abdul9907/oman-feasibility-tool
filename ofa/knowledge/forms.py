"""Read what a typed product physically is, and parse a short recipe, so that products the knowledge base
does not know still get a sensible draft.

* ``product_form`` looks at the product name (and optional technology / description) for formulation codes
  (WDG, WP, SC, EC ...), form words (granules, powder, liquid, emulsion ...) and use words (fungicide,
  herbicide ...). The result tells ``recognize`` whether the plant handles a solid or a fluid product, so a
  word in the industry name can no longer turn a granule plant into a distillation unit.
* ``parse_recipe`` turns "sulfur 80 %, lignosulfonate 10 %, kaolin 10 % @ 40" into raw-material lines per
  tonne of product. Everything it returns is labelled as the user's own recipe; prices not typed stay
  placeholders.

Both are rule based and work offline.
"""
from __future__ import annotations

import re

# CropLife / FAO formulation codes (Catalogue of pesticide formulation types, CropLife International
# Technical Monograph No. 2). Only codes that are unambiguous in a product name are listed.
DRY_CODES = {
    "WDG": "water-dispersible granules", "WG": "water-dispersible granules", "WP": "wettable powder",
    "DP": "dustable powder", "DF": "dry flowable", "GR": "granules", "SG": "water-soluble granules",
    "SP": "water-soluble powder", "WS": "powder for slurry seed treatment", "TB": "tablets",
}
LIQUID_CODES = {
    "SC": "suspension concentrate", "EC": "emulsifiable concentrate", "SL": "soluble concentrate",
    "EW": "oil-in-water emulsion", "ME": "micro-emulsion", "OD": "oil dispersion", "CS": "capsule suspension",
    "SE": "suspo-emulsion", "FS": "flowable concentrate for seed treatment", "ULV": "ultra-low-volume liquid",
    "DC": "dispersible concentrate",
}
SOLID_WORDS = ["granule", "granules", "granular", "granulated", "powder", "powdered", "pellet", "pellets",
               "flake", "flakes", "tablet", "tablets", "crystal", "crystals", "crystalline", "prill", "prills",
               "briquette", "briquettes", "block", "blocks", "brick", "bricks", "bar", "bars", "sheet", "sheets",
               "board", "boards", "dust", "flour", "meal", "cake", "chips", "beads", "wettable", "dispersible"]
FLUID_WORDS = ["liquid", "liquids", "solution", "solutions", "emulsion", "emulsions", "syrup", "juice", "oil",
               "oils", "concentrate", "suspension", "gas", "gases", "vinegar", "beverage", "drink", "drinks",
               "solvent", "lotion", "gel", "spray", "ink", "resin", "fuel", "milk", "water", "acid"]
AGRO_WORDS = ["fungicide", "insecticide", "herbicide", "pesticide", "acaricide", "nematicide", "miticide",
              "bactericide", "rodenticide", "agrochemical", "agrochemicals", "crop protection", "biopesticide",
              "plant protection", "weedkiller"]


def _has(word: str, text: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text) is not None


def _codes(name: str, table: dict) -> list[str]:
    # codes are matched case-sensitively in upper case (sc, ec... are common lower-case words), and may be
    # glued to the strength: "80WDG", "41%SL", "250 EC"
    # in lower case only right after a strength ("80 wdg", "41%sl") or for the long codes
    out = []
    for c in table:
        exact = re.search(r"(?<![A-Za-z])" + c + r"(?![A-Za-z])", name)
        loose = re.search(r"(?:\d\s*%?\s*|(?<![A-Za-z]))" + c + r"(?![A-Za-z])", name, re.I) if len(c) >= 3 else \
            re.search(r"\d\s*%?\s*" + c + r"(?![A-Za-z])", name, re.I)
        if exact or loose:
            out.append(c)
    return out


def product_form(product: str = "", technology: str = "", description: str = "") -> dict:
    """Return {phase: 'solid'|'fluid'|None, code, code_name, agro, evidence: [words]} for a product.

    The product name decides; technology and description only fill in when the name says nothing.
    A dry formulation code wins over form words ("80 % WDG of an oil" is still a granule)."""
    name = product or ""
    low = name.lower()
    dry, liq = _codes(name, DRY_CODES), _codes(name, LIQUID_CODES)
    agro = any(_has(w, low) for w in AGRO_WORDS)
    out = dict(phase=None, code=None, code_name=None, agro=agro, evidence=[])
    if dry or liq:
        code = (dry or liq)[0]
        out.update(phase="solid" if dry else "fluid", code=code,
                   code_name=(DRY_CODES if dry else LIQUID_CODES)[code], agro=True,
                   evidence=[f"formulation code {code} ({(DRY_CODES if dry else LIQUID_CODES)[code]})"])
        return out
    for text, where in ((low, "product name"), (f"{technology} {description}".lower(), "description")):
        s = [w for w in SOLID_WORDS if _has(w, text)]
        f = [w for w in FLUID_WORDS if _has(w, text)]
        if s or f:
            out["phase"] = "solid" if len(s) >= len(f) else "fluid"
            out["evidence"] = [f"'{w}' in the {where}" for w in (s if out["phase"] == "solid" else f)[:3]]
            return out
    return out


# ---------------------------------------------------------------------------------------------- recipes
_UNIT = r"(%|percent|wt ?%|w/w|kg|t|tonnes?|tons?)"
_LINE = re.compile(r"^\s*(?P<name>.*?[A-Za-z].*?)\s*[:=]?\s*(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>" + _UNIT + r")?"
                   r"\s*(?:@\s*(?P<price>\d+(?:[.,]\d+)?))?\s*$", re.I)


def parse_recipe(text: str, loss: float = 0.01) -> tuple[list[dict], list[str]]:
    """Parse a short recipe into raw-material lines per tonne of product.

    One ingredient per comma, semicolon or line: ``name amount [unit] [@ price]``.
    * ``%`` (or no unit when the amounts sum to about 100): mass share of the product; consumption =
      share / (1 − loss), loss = process loss (default 1 %).
    * ``kg`` or ``t``: kg or t of that material per tonne of product, used as typed.
    * ``@ price``: delivered price in OMR per tonne; otherwise the price stays a placeholder.
    Returns (lines, notes). Each line: {name, sc, unit 't', price or None, basis}."""
    parts = [x.strip() for x in re.split(r"[;\n]|,(?!\d)", text or "") if x.strip()]
    rows, notes = [], []
    for part in parts:
        m = _LINE.match(part)
        if not m:
            notes.append(f"Could not read '{part}': write it as 'name amount unit', e.g. 'kaolin 7 %'.")
            continue
        num = float(m["num"].replace(",", "."))
        unit = (m["unit"] or "").lower().replace(" ", "")
        price = float(m["price"].replace(",", ".")) if m["price"] else None
        rows.append(dict(name=m["name"].strip(" -:"), amount=num, unit=unit, price=price))
    if not rows:
        return [], notes
    unitless = [r for r in rows if not r["unit"]]
    pct_total = sum(r["amount"] for r in rows if r["unit"] in ("%", "percent", "wt%", "w/w") or not r["unit"])
    if unitless and not 90 <= pct_total <= 110:
        notes.append("Amounts without a unit were read as % of the product, but they do not add up to about "
                     "100 %: check them.")
    out = []
    for r in rows:
        u = r["unit"]
        if u in ("kg",):
            sc, basis = r["amount"] / 1000.0, f"{r['amount']:g} kg per t of product (your recipe)"
        elif u in ("t", "tonne", "tonnes", "ton", "tons"):
            sc, basis = r["amount"], f"{r['amount']:g} t per t of product (your recipe)"
        else:
            sc = r["amount"] / 100.0 / (1.0 - loss)
            basis = f"{r['amount']:g} % of the product ÷ (1 − {loss:.0%} process loss) (your recipe)"
        out.append(dict(name=r["name"][:1].upper() + r["name"][1:], sc=round(sc, 4), unit="t", price=r["price"],
                        basis=basis))
    pct = sum(r["amount"] for r in rows if r["unit"] in ("%", "percent", "wt%", "w/w") or not r["unit"])
    if pct and not 95 <= pct <= 105 and not unitless:
        notes.append(f"The percentages add up to {pct:g} %, not 100 %: the rest is assumed to be water or "
                     "volatile matter that leaves the process.")
    return out, notes
