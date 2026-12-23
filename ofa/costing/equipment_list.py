"""Cost a typed equipment list and turn it into the project's equipment lines.

Each costed row keeps its trace: correlation id, formula with the numbers used, source, where to check it,
CEPCI basis and target, and any range warning. Items with no correlation get no cost unless the user enters a
quotation; ``apply_to_project`` refuses to write a list that still has such gaps (it would understate CAPEX).

Three kinds of cost are kept apart in the status: a published correlation, a screening reference cost (special machines
for which no open equation was found) and an allowance (share of the list for equipment not named one by one). Utility and
civil items are drawn but carry no cost of their own: the plant factors already hold them.
"""
from __future__ import annotations

from ofa.costing.cepci import DEFAULT_TARGET, LATEST_YEAR
from ofa.costing.correlations import CORRELATIONS, DELIVERY_FACTOR, QUOTE_ONLY_KINDS, estimate

STATUS_CORR, STATUS_QUOTE, STATUS_MISSING, STATUS_ERROR = (
    "Correlation", "Your quotation", "Quotation needed", "Check sizes")
STATUS_SCREEN, STATUS_ALLOWANCE, STATUS_FACTOR = "Screening reference cost", "Allowance", "Inside the plant factors"
COSTED = (STATUS_CORR, STATUS_SCREEN, STATUS_ALLOWANCE)       # statuses with a cost worked out by the tool


def has_cost(item: dict) -> bool:
    """False for utility and civil items, whose cost is inside the plant factors."""
    c = CORRELATIONS.get(item.get("correlation") or "")
    return not (c and c.basis == "factor")


def cost_items(items: list[dict], target_ce: float = DEFAULT_TARGET) -> list[dict]:
    rows = []
    for i, it in enumerate(items):
        q = max(int(it.get("quantity", 1) or 1), 1)
        row = dict(idx=i, name=it["name"], kind=it.get("kind", "other"), correlation=it.get("correlation"),
                   quantity=q, step=int(it.get("step", 0)), include=bool(it.get("include", True)),
                   size_basis=it.get("size_basis", ""), size_rule=it.get("size_rule", ""), note=it.get("note", ""),
                   params=dict(it.get("params") or {}), usd_each=None, delivered_usd=None, formula="", source="",
                   where="", warnings=[], status="")
        quote = it.get("quote_usd")
        if quote not in (None, "") and float(quote) > 0:
            row.update(usd_each=float(quote), delivered_usd=float(quote) * q, status=STATUS_QUOTE,
                       source="Quotation entered by the user (delivered cost, USD per unit)")
        elif it.get("allowance"):
            row.update(status=STATUS_ALLOWANCE, allowance=float(it["allowance"]))      # worked out below, needs the others
        elif row["correlation"] in CORRELATIONS:
            c = CORRELATIONS[row["correlation"]]
            try:
                e = estimate(row["correlation"], row["params"], target_ce)
                if c.basis == "factor":
                    row.update(status=STATUS_FACTOR, source=c.source)
                else:
                    row.update(usd_each=e.usd, delivered_usd=e.delivered_usd * q, formula=e.formula,
                               source=f"{e.source}; CEPCI {e.base_ce:g} → {e.target_ce:g}; delivery × {DELIVERY_FACTOR}",
                               where=e.where, warnings=list(e.warnings),
                               status=STATUS_SCREEN if c.basis == "screening" else STATUS_CORR)
            except (ValueError, KeyError) as exc:
                row.update(status=STATUS_ERROR, warnings=[str(exc)])
        else:
            row.update(status=STATUS_MISSING,
                       source=f"No published correlation in the database for "
                              f"'{QUOTE_ONLY_KINDS.get(row['kind'], row['kind'])}': enter a vendor quotation")
        rows.append(row)
    # units priced complete with their own pumps and piping (LPG storage) get no share for small equipment
    listed = sum(r["delivered_usd"] or 0 for r, it in zip(rows, items) if r["include"] and not it.get("complete"))
    for r in rows:
        if r["status"] == STATUS_ALLOWANCE:
            cost = r["allowance"] * listed
            r.update(quantity=1, usd_each=cost / DELIVERY_FACTOR, delivered_usd=cost,
                     formula=f"{r['allowance']:.0%} × {listed:,.0f} USD of listed equipment",
                     source="Allowance written for this tool so that the installed cost agrees with the usual investment of "
                            "this kind of plant (engineering estimate)")
    return rows


def totals(rows: list[dict]) -> dict:
    inc = [r for r in rows if r["include"]]
    return dict(n=len(inc),
                correlation_usd=sum(r["delivered_usd"] or 0 for r in inc if r["status"] == STATUS_CORR),
                screening_usd=sum(r["delivered_usd"] or 0 for r in inc if r["status"] in (STATUS_SCREEN, STATUS_ALLOWANCE)),
                quote_usd=sum(r["delivered_usd"] or 0 for r in inc if r["status"] == STATUS_QUOTE),
                missing=[r["name"] for r in inc if r["status"] in (STATUS_MISSING, STATUS_ERROR)],
                out_of_range=[r["name"] for r in inc if r["warnings"] and r["status"] in COSTED])


def apply_to_project(p, rows: list[dict], target_ce: float = DEFAULT_TARGET) -> list[str]:
    """Replace the project's equipment lines with the costed list. Returns the names written.
    Raises ValueError while an included item still has no cost."""
    from ofa.models import EquipmentItem
    t = totals(rows)
    if "USD" not in p.fx_rates:
        raise ValueError("The project has no USD exchange rate; open Project inputs → Location data first")
    if t["missing"]:
        raise ValueError("These items still need a quotation (or untick them): " + ", ".join(t["missing"]))
    p.capex.equipment = []
    p.provenance = {k: v for k, v in p.provenance.items() if not k.startswith("capex.equipment[")}
    names = []
    for r in [r for r in rows if r["include"] and r["status"] != STATUS_FACTOR]:
        i = len(p.capex.equipment)
        each = r["delivered_usd"] / r["quantity"]
        # cost is fixed by the stated size; no automatic six-tenths rescaling (ref_capacity None)
        p.capex.equipment.append(EquipmentItem(r["name"], round(each, 0), "USD", quantity=r["quantity"],
                                               imported=True))
        if r["status"] in COSTED:
            p.provenance[f"capex.equipment[{i}].cost"] = (f"correlation:{r['correlation']}" if r["status"] == STATUS_CORR else
                                                          f"screening:{r['correlation'] or 'allowance'}")
            p.notes[f"capex.equipment[{i}].cost"] = (
                f"{r['formula']}. {r['source']}. Size: {r['size_basis'] or 'user'} ({r['size_rule']}).")
        else:
            p.provenance[f"capex.equipment[{i}].cost"] = "user_supplied"
            p.notes[f"capex.equipment[{i}].cost"] = "Vendor quotation entered on the Equipment & 3D page."
        names.append(r["name"])
    p.equipment_design = dict(p.equipment_design or {}, target_ce=target_ce, applied=True)
    return names


def cepci_label(target_ce: float) -> str:
    return (f"CEPCI {target_ce:g} (annual average {LATEST_YEAR}, the latest value verified for this tool)"
            if target_ce == DEFAULT_TARGET else f"CEPCI {target_ce:g} (entered by you)")
