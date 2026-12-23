"""Main equipment and plant picture for the reports, from the same list the Equipment page and the 3D view use."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from ..costing.cepci import DEFAULT_TARGET
from ..costing.correlations import CORRELATIONS
from ..costing.equipment_list import (STATUS_ALLOWANCE, STATUS_CORR, STATUS_ERROR, STATUS_FACTOR, STATUS_MISSING, STATUS_QUOTE,
                                      STATUS_SCREEN, cost_items)
from ..knowledge import equipment as eqk
from ..models import Project

BASIS = {STATUS_CORR: "Published equation", STATUS_SCREEN: "Screening estimate", STATUS_ALLOWANCE: "Allowance",
         STATUS_QUOTE: "Quotation", STATUS_FACTOR: "Inside the plant factors", STATUS_MISSING: "Quotation needed",
         STATUS_ERROR: "Check sizes"}


@dataclass
class PlantSection:
    name: str                                  # kind of plant
    rows: list = field(default_factory=list)   # costed items, as the 3D view takes them
    table: pd.DataFrame = field(default_factory=pd.DataFrame)
    note: str = ""
    _images: dict = field(default_factory=dict, repr=False)

    def image(self, view: str = "site") -> bytes:
        """PNG of the plant (drawn once, the three reports share it)."""
        from ..ui.plant_image import png
        if view not in self._images:
            self._images[view] = png(self.rows, view) if self.rows else b""
        return self._images[view]


def size_text(row: dict) -> str:
    """Size of one machine in words, e.g. "12 m³" or "35 % of the listed equipment"."""
    if row["status"] == STATUS_ALLOWANCE:
        return f"{row['allowance']:.0%} of the list"
    c = CORRELATIONS.get(row["correlation"] or "")
    if not c:
        return "by quotation"
    key, _, unit = c.params[0][:3]
    v = row["params"].get(key)
    return "" if v is None else f"{float(v):,.3g} {unit}" if float(v) < 100 else f"{float(v):,.0f} {unit}"


def section(p: Project, pec: float) -> PlantSection:
    """Equipment list of the project. ``pec`` is the delivered equipment cost the engine used, to say whether the two agree."""
    design = eqk.design_for(p)
    rows = [r for r in cost_items(design["items"], design.get("target_ce") or DEFAULT_TARGET) if r["include"]]
    fx = p.fx_rates.get("USD")
    out = [{"No.": r["idx"] + 1, "Equipment": r["name"], "Size of one": size_text(r), "Number": r["quantity"],
            "Delivered cost (OMR)": None if r["delivered_usd"] is None or not fx else round(r["delivered_usd"] * fx), "Cost basis": BASIS[r["status"]],
            "Source": r["source"], "How sized": r["size_rule"]} for r in rows]
    listed = sum(r["delivered_usd"] or 0 for r in rows) * (fx or 0)
    if pec and abs(listed / pec - 1) > 0.02:
        note = (f"The list is the tool's own sizing and adds up to {listed:,.0f} OMR delivered. The investment in this report uses the "
                f"equipment cost entered in the project instead, {pec:,.0f} OMR.")
    else:
        note = f"The list adds up to {listed:,.0f} OMR delivered, the equipment cost behind the investment."
    fam = eqk.FAMILIES[eqk.route_of(design["family"])]
    return PlantSection(fam["name"], rows, pd.DataFrame(out), note)
