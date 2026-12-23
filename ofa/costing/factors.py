"""Capital-cost factors for plants built from ready-made machinery lines.

The three presets of Peters, Timmerhaus & West (Table 6-9) describe process plants whose vessels, columns and pipework are
erected on site. A bottling hall, a pipe-extrusion shop or a sewing factory buys complete machines instead: little
piping and instrumentation is left to do, so the Peters factors would roughly double its investment. The ``lines`` preset
holds lighter screening factors for that case. They are this tool's own estimate, not from Peters, and are labelled so.

The preset is added to the table here, not in ``ofa.models``: that module stays loaded when the app is updated in place.
"""
from __future__ import annotations

from ..models import CAPEX_FACTOR_PRESETS, CAPEX_FACTOR_REFERENCE

LINES_FACTORS = dict(installation=0.15, instrumentation=0.05, piping=0.08, electrical=0.08, buildings=0.30, yard_improvements=0.05,
                     service_facilities=0.15, engineering=0.08, construction_expenses=0.08, legal=0.02, contractor_fee=0.04,
                     contingency=0.12, working_capital=0.35)
LINES_REFERENCE = ("Screening factors of this tool for plants made of ready-built machinery lines (total 2.2 × delivered equipment "
                   "cost before working capital); not a published table")
CAPEX_FACTOR_PRESETS.setdefault("lines", LINES_FACTORS)
PRESET_NAMES = {"solid": "Solids process plant", "solid_fluid": "Solid-fluid process plant", "fluid": "Fluid process plant",
                "lines": "Ready-built machinery lines", "custom": "Custom"}


def reference(preset: str) -> str:
    """Where the factors of a preset come from."""
    return LINES_REFERENCE if preset == "lines" else CAPEX_FACTOR_REFERENCE
