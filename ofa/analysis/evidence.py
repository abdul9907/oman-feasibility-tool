"""How well supported is this assessment? Shares of the annual cost by type of evidence, and a verdict that
stays silent when the answer depends on placeholder numbers.

Each cost item (materials, utilities, equipment, staff, land) is weighted by what it costs per year; the capital
investment is spread over the project life with the capital recovery factor. The provenance tag of the price and
of the quantity decide the class, and the weaker of the two counts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from ..engine import Results, evaluate
from ..models import Project

CLASSES = ["Published or quoted", "Entered by the user", "Estimate to confirm", "Placeholder"]
LOW, HIGH = 0.7, 1.5             # range tested on placeholder costs: 30 % lower to 50 % higher
WEAK_SHARE = 0.40                # above this share of placeholders no verdict is given
ODD_IRR = 0.50                   # an IRR above this on mostly unconfirmed costs usually means a cost is missing


def classify(tag: Optional[str]) -> int:
    """Index into CLASSES for a provenance tag."""
    t = tag or ""
    if "Placeholder" in t or t == "illustrative":
        return 3
    if t.startswith(("ai_", "default")) and "Stoichiometric" not in t and "Your recipe" not in t:
        return 2
    if t.startswith(("sourced:", "document:", "published_reference", "incentive:")) or "Stoichiometric" in t:
        return 0
    if t.startswith(("estimate:", "correlation:", "screening:", "trade:")):
        return 2
    return 1                     # user_supplied, user_value, a recipe, or typed without a note


@dataclass
class Evidence:
    shares: dict                 # class -> share of annual cost
    items: list                  # dicts: item, annual, share, cls, path
    grade: str
    npv: Optional[float]
    npv_low_cost: Optional[float] = None
    npv_high_cost: Optional[float] = None
    verdict: str = ""
    positive: Optional[bool] = None      # None when the tool declines to say
    to_replace: list = field(default_factory=list)


def _items(p: Project, r: Results) -> list[dict]:
    row = r.table[r.table.operating_year == r.steady_year].iloc[0]
    out, prov, rows = float(row.actual_production), p.provenance, []
    for i, m in enumerate(p.opex.materials):
        path = f"opex.materials[{i}]"
        cost = (m.specific_consumption * out + m.fixed_annual_consumption) * (m.price or 0.0)
        cls = max(classify(prov.get(path + ".price")),
                  classify(prov.get(path + ".specific_consumption")))
        rows.append(dict(item=m.name, annual=cost, cls=cls, path=path, kind="material"))
    n, i_ = max(p.spec.lifetime_years, 1), p.financing.discount_rate or 0.0
    crf = i_ / (1 - (1 + i_) ** -n) if i_ > 0 else 1 / n
    eq = [(k, e, e.cost * e.quantity * (1.0 if e.currency == "OMR" else p.fx_rates.get(e.currency, 1.0)))
          for k, e in enumerate(p.capex.equipment)]
    tot = sum(c for *_, c in eq)
    for k, e, c in eq:
        path = f"capex.equipment[{k}]"
        rows.append(dict(item=f"Investment: {e.name}", annual=r.capex.tci * crf * c / tot if tot else 0.0,
                         cls=classify(prov.get(path + ".cost")), path=path, kind="equipment"))
    if not tot and r.capex.tci:
        rows.append(dict(item="Investment", annual=r.capex.tci * crf, cls=1, path="capex", kind="equipment"))
    for k, s in enumerate(p.opex.staff):
        path = f"opex.staff[{k}]"
        rows.append(dict(item=f"Staff: {s.role}", annual=s.headcount * s.monthly_salary * 12 * (1 + s.on_cost_pct),
                         cls=max(classify(prov.get(path + ".monthly_salary")), classify(prov.get(path + ".headcount"))),
                         path=path, kind="staff"))
    if p.opex.land_area_m2 and p.opex.land_rent_omr_m2_yr:
        rows.append(dict(item="Land rent", annual=p.opex.land_area_m2 * p.opex.land_rent_omr_m2_yr,
                         cls=classify(prov.get("opex.land_rent_omr_m2_yr")), path="opex.land", kind="land"))
    total = sum(x["annual"] for x in rows) or 1.0
    for x in rows:
        x["share"] = x["annual"] / total
    return sorted(rows, key=lambda x: -x["annual"])


def _scaled(p: Project, items: list[dict], factor: float) -> Optional[float]:
    q = p.copy()
    for x in items:
        if x["cls"] != 3 or "[" not in x["path"]:
            continue
        k = int(x["path"].split("[")[1][:-1])
        if x["kind"] == "material":
            q.opex.materials[k].price = (q.opex.materials[k].price or 0.0) * factor
        elif x["kind"] == "equipment":
            q.capex.equipment[k].cost *= factor
        elif x["kind"] == "staff":
            q.opex.staff[k].monthly_salary *= factor
    return evaluate(q).value("npv")


def assess(p: Project, r: Results) -> Evidence:
    items = _items(p, r)
    shares = {c: sum(x["share"] for x in items if x["cls"] == i) for i, c in enumerate(CLASSES)}
    ph, npv = shares["Placeholder"], r.value("npv")
    grade = ("Not enough evidence for a verdict" if ph > WEAK_SHARE else
             "Indicative" if ph > 0.10 or shares["Estimate to confirm"] > 0.5 else "Screening level")
    ev = Evidence(shares, items, grade, npv,
                  to_replace=[x for x in items if x["cls"] == 3 and x["share"] >= 0.01][:6])
    if npv is None:
        ev.verdict = ("No selling price was given, so there is no verdict. The minimum selling price shows what the "
                      "product must earn.")
        return ev
    irr = r.value("irr")
    if ph <= WEAK_SHARE and irr is not None and irr > ODD_IRR and ph + shares["Estimate to confirm"] > 0.5:
        ev.verdict = (f"No verdict yet: an IRR of {irr:.0%} on mostly unconfirmed costs is too good to rely on. It usually "
                      "means that a cost is missing or the selling price is too high. Check the recipe, the equipment "
                      "list and the price against quotations.")
        return ev
    if ph > 0.01:
        ev.npv_low_cost, ev.npv_high_cost = _scaled(p, items, LOW), _scaled(p, items, HIGH)
        rng = (f"With the placeholder costs 30 % lower or 50 % higher, NPV runs from {ev.npv_high_cost:,.0f} to "
               f"{ev.npv_low_cost:,.0f} OMR")
        if ph > WEAK_SHARE:
            ev.verdict = (f"No verdict yet: {ph:.0%} of the annual cost rests on placeholder numbers. {rng}. "
                          "Replace the placeholders listed under the evidence check first.")
        elif (ev.npv_low_cost > 0) != (ev.npv_high_cost > 0):
            ev.verdict = f"Undecided: the sign of NPV depends on placeholder numbers. {rng}."
        else:
            ev.positive = npv > 0
            ev.verdict = (("NPV is positive" if npv > 0 else "NPV is negative") +
                          f" at these assumptions, and the sign holds over the placeholder range. {rng}.")
        return ev
    ev.positive = npv > 0
    ev.verdict = ("The project appears economically attractive at the stated assumptions (positive NPV)." if npv > 0 else
                  "The project does not earn the required return at the stated assumptions (NPV is not positive).")
    return ev


def recommendation(ev: Evidence) -> str:
    if ev.positive is None:
        return ("Do not decide on this result yet. Obtain quotations for the items that carry the cost, enter them, "
                "and run the assessment again.")
    return ("Proceed to a detailed feasibility study, prioritising the information still missing." if ev.positive else
            "Do not proceed on the current assumptions; revisit the main cost drivers, price and scale, or the location.")
