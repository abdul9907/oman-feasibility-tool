"""One price field for the fuel the user chose: calculated by the tool, editable by the user."""
from __future__ import annotations

from ..data import lpg


def price_field(col, fuel: str, reg, key: str, project=None, current: float | None = None) -> tuple[str, float | None]:
    """Show the price of ``fuel`` in ``col``. Returns (parameter id, the user's price), where the price is None
    while the calculated value is left as it is (or the field is cleared)."""
    t = lpg.tariff(fuel, reg, project)
    usd = (reg.get("fx_usd_omr") or {}).get("value")
    v = col.number_input(f"{fuel} price ({t['unit']})", min_value=0.0, value=t["value"] if current is None else float(current),
                         step=1.0 if fuel == "LPG" else 0.1, format="%.2f", key=key,
                         help="Calculated by the tool. Type over it to use your supplier's price; clear it to go back "
                              "to the calculated value.")
    own = None if v is None or t["value"] is not None and abs(v - t["value"]) < 1e-9 else float(v)
    used = t["value"] if own is None else own
    if used is not None:
        per = used / lpg.MMBTU_PER_T if fuel == "LPG" else used * usd if usd else None
        col.caption(("Your price" if own is not None else "Calculated price")
                    + (f" = {per:,.2f} OMR per MMBtu of heat. " if per is not None else ". ")
                    + (f"The tool's own estimate was {t['value']:,.2f} {t['unit']}." if own is not None and t["value"] is not None
                       else t["basis"]))
    return t["pid"], own
