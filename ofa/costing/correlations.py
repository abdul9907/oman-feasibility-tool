"""Purchased-equipment cost correlations from a published textbook, with their sources and validity ranges.

Source of every coefficient: Seider, W. D.; Lewin, D. R.; Seader, J. D.; Widagdo, S.; Gani, R.; Ng, K. M. (2017).
*Product and Process Design Principles*, 4th ed., Wiley, chapter 16 (cost accounting and capital cost estimation),
as implemented and cited in the open-source, peer-reviewed BioSTEAM package (v2.56.1, MIT licence; Cortes-Pena et
al., ACS Sustainable Chem. Eng. 2020, 8, 3302). The file and function given for each entry can be opened to check
the numbers. Units inside each correlation are the textbook's (ft², gpm, ft, hp, lb, gal); the user enters SI units
and the conversion is shown.

What the numbers mean (state this whenever a cost is shown):
* f.o.b. purchase cost of carbon-steel equipment at base conditions, US Gulf Coast, at the correlation's cost index
  (CE = 567, i.e. 2013, unless stated), escalated with CEPCI to the target year;
* NOT delivered, NOT installed: the tool adds delivery (Peters et al. 2003: about 10 % of purchased cost) and then
  the usual Table 6-9 installation factors;
* no Oman location factor is applied (none published was found): treat as an order-of-magnitude (Class 4-5) value
  and replace with vendor quotations when you have them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import equipment_types
from .cepci import DEFAULT_TARGET

SEIDER = ("Seider et al. (2017) Product and Process Design Principles, 4th ed., ch. 16; "
          "as implemented in BioSTEAM 2.56.1")
DELIVERY_FACTOR = 1.10        # Peters, Timmerhaus & West (2003): delivery about 10 % of purchased cost

M2_TO_FT2 = 10.7639
M3H_TO_GPM = 4.402868
M_TO_FT = 3.28084
KW_TO_HP = 1 / 0.745700
M3_TO_GAL = 264.172
M3H_TO_FT3H = 35.3147
KG_TO_LB = 2.20462
KW_TO_BTUH = 3412.14
STEEL_LB_IN3 = 0.284          # carbon steel density, lb/in³ (7,860 kg/m³)


@dataclass
class Correlation:
    id: str
    name: str
    kind: str                       # 3D shape family
    category: str
    params: list                    # [(key, label, SI unit, default)]
    func: Callable[[dict], tuple]   # (params SI) -> (USD at base CE, size in correlation units, formula text)
    base_ce: float
    source: str
    where: str                      # file / function in BioSTEAM for checking
    size_range: Optional[tuple] = None   # (min, max) of the correlation's size variable, its units
    size_unit: str = ""
    notes: str = ""
    basis: str = "published"        # published | screening | factor (inside the plant factors, no cost of its own)
    dims: str = ""                  # overall dimensions for the 3D layout, see equipment_types
    unit_range: Optional[tuple] = None   # smallest and largest single unit, in the first parameter's unit


def _hx(c0, c1, c2):
    def f(p):
        A = p["area"] * M2_TO_FT2
        return (math.exp(c0 - c1 * math.log(A) + c2 * math.log(A) ** 2), A,
                f"exp({c0} − {c1}·lnA + {c2}·(lnA)²), A = {A:,.0f} ft²")
    return f


def _vessel_weight(D_m, L_m, P_barg):
    """Seider: W = π (Di + ts)(L + 0.8 Di) ts ρ, 2:1 elliptical heads; ts from the ASME shell formula with
    design pressure max(P + 30 psi, 1.1 P), S = 15,000 psi, E = 0.85, 1/8 in corrosion allowance, and at least
    the minimum wall 0.03125 D[ft] + 0.125 in."""
    D, L = D_m * M_TO_FT, L_m * M_TO_FT
    Pg = max(P_barg, 0.0) * 14.5038
    PT = max(Pg + 30.0, 1.1 * Pg)
    ts = PT * D * 12 / (2 * 15000 * 0.85 - 1.2 * PT) + 0.125
    ts = max(ts, 0.03125 * D + 0.125)
    W = math.pi * (D * 12 + ts) * (L * 12 + 0.8 * D * 12) * ts * STEEL_LB_IN3
    return W, ts, D, L


def _vertical(p):
    W, ts, D, L = _vessel_weight(p["diameter"], p["height"], p.get("pressure", 0.0))
    cv = math.exp(7.1390 + 0.18255 * math.log(W) + 0.02297 * math.log(W) ** 2)
    cpl = 410 * D ** 0.7396 * L ** 0.70684
    return cv + cpl, W, (f"shell exp(7.1390 + 0.18255·lnW + 0.02297·(lnW)²) + platforms 410·D^0.7396·L^0.70684; "
                         f"W = {W:,.0f} lb (wall {ts:.2f} in), D = {D:.1f} ft, L = {L:.1f} ft")


def _horizontal(p):
    W, ts, D, L = _vessel_weight(p["diameter"], p["length"], p.get("pressure", 0.0))
    cv = math.exp(5.6336 + 0.4599 * math.log(W) + 0.00582 * math.log(W) ** 2)
    cpl = 2275 * D ** 0.20294
    return cv + cpl, W, (f"shell exp(5.6336 + 0.4599·lnW + 0.00582·(lnW)²) + platforms 2275·D^0.20294; "
                         f"W = {W:,.0f} lb (wall {ts:.2f} in), D = {D:.1f} ft")


def _reactor(p):
    c, W, txt = _vertical(p)
    hp = p.get("agitator_kw", 0.0) * KW_TO_HP
    ca = 4105 * hp ** 0.57 if hp > 0 else 0.0
    return c + ca, W, txt + (f"; agitator (closed vessel turbine) 4105·P^0.57, P = {hp:.0f} hp" if hp else "")


def _column(p):
    W, ts, D, L = _vessel_weight(p["diameter"], p["height"], p.get("pressure", 0.0))
    n = max(int(p.get("trays", 0)), 0)
    shell = math.exp(7.2756 + 0.18255 * math.log(W) + 0.02297 * math.log(W) ** 2)
    pl = 300.9 * D ** 0.63316 * L ** 0.80161
    fnt = 2.25 / 1.0414 ** n if n < 20 else 1.0
    trays = n * fnt * 412.6985 * math.exp(0.1482 * D)
    return shell + pl + trays, W, (f"tower exp(7.2756 + 0.18255·lnW + 0.02297·(lnW)²) + platforms "
                                   f"300.9·D^0.63316·L^0.80161 + {n} sieve trays × F_NT × 412.70·e^(0.1482·D); "
                                   f"W = {W:,.0f} lb, D = {D:.1f} ft, L = {L:.1f} ft (CE 500 basis)")


def _pump(p):
    q = p["flow"] * M3H_TO_GPM
    h = p["head"] * M_TO_FT
    S = q * h ** 0.5
    Sn = max(S, 400.0)
    c = math.exp(12.1656 - 1.1448 * math.log(Sn) + 0.0862 * math.log(Sn) ** 2) * S / Sn
    return c, S, f"exp(12.1656 − 1.1448·lnS + 0.0862·(lnS)²), S = Q·H^0.5 = {q:,.0f} gpm × ({h:,.0f} ft)^0.5 = {S:,.0f}"


def _motor(p):
    hp = p["power"] * KW_TO_HP
    l = math.log(hp)
    c = math.exp(5.9332 + 0.16829 * l - 0.110056 * l ** 2 + 0.071413 * l ** 3 - 0.0063788 * l ** 4)
    return c, hp, f"exp(5.9332 + 0.16829·lnP − 0.110056·(lnP)² + 0.071413·(lnP)³ − 0.0063788·(lnP)⁴), P = {hp:,.0f} hp"


def _power_law(a, n, conv, unit, label):
    def f(p):
        x = list(p.values())[0] * conv
        return a * x ** n, x, f"{a}·{label}^{n}, {label} = {x:,.1f} {unit}"
    return f


def _exp_ln(c0, c1, conv, unit, label):
    def f(p):
        x = list(p.values())[0] * conv
        return math.exp(c0 + c1 * math.log(x)), x, f"exp({c0} + {c1}·ln{label}), {label} = {x:,.0f} {unit}"
    return f


def _spray(p):
    W = p["evaporation"] * KG_TO_LB
    l = math.log(W)
    return math.exp(8.5133 + 0.9847 * l - 0.0561 * l * l), W, f"exp(8.5133 + 0.9847·lnW − 0.0561·(lnW)²), W = {W:,.0f} lb/h water evaporated"


HXF = "biosteam/units/heat_exchange.py"
VES = "biosteam/units/design_tools/flash_vessel_design.py"
COL = "biosteam/units/design_tools/column_design.py"

_C = [
    Correlation("hx_fixed_head", "Shell-and-tube heat exchanger, fixed head", "heat_exchanger", "Heat transfer",
                [("area", "Heat-transfer area", "m²", 100.0)], _hx(11.4185, 0.9228, 0.09861), 567, SEIDER,
                f"{HXF}: compute_fixed_head_purchase_cost", (150, None), "ft²",
                "Used for A ≥ 150 ft² (14 m²); below that BioSTEAM switches to a double-pipe exchanger."),
    Correlation("hx_floating_head", "Shell-and-tube heat exchanger, floating head", "heat_exchanger", "Heat transfer",
                [("area", "Heat-transfer area", "m²", 100.0)], _hx(12.0310, 0.8709, 0.09005), 567, SEIDER,
                f"{HXF}: compute_floating_head_purchase_cost", (150, None), "ft²",
                "Used for A ≥ 150 ft² (14 m²)."),
    Correlation("hx_u_tube", "Shell-and-tube heat exchanger, U-tube", "heat_exchanger", "Heat transfer",
                [("area", "Heat-transfer area", "m²", 100.0)], _hx(11.5510, 0.9186, 0.09790), 567, SEIDER,
                f"{HXF}: compute_u_tube_purchase_cost", (150, None), "ft²", "Used for A ≥ 150 ft² (14 m²)."),
    Correlation("hx_kettle", "Kettle vaporizer / reboiler", "heat_exchanger", "Heat transfer",
                [("area", "Heat-transfer area", "m²", 50.0)], _hx(12.3310, 0.8709, 0.09005), 567, SEIDER,
                f"{HXF}: compute_kettle_vaporizer_purchase_cost", (150, None), "ft²", ""),
    Correlation("hx_double_pipe", "Double-pipe heat exchanger", "heat_exchanger", "Heat transfer",
                [("area", "Heat-transfer area", "m²", 5.0)],
                lambda p: (math.exp(7.2718 + 0.16 * math.log(p["area"] * M2_TO_FT2)), p["area"] * M2_TO_FT2,
                           f"exp(7.2718 + 0.16·lnA), A = {p['area'] * M2_TO_FT2:,.0f} ft²"),
                567, SEIDER, f"{HXF}: compute_double_pipe_purchase_cost", (2.1718, 150), "ft²",
                "For small duties (A < 150 ft²)."),
    Correlation("fired_heater", "Fired heater / furnace", "furnace", "Heat transfer",
                [("duty", "Heat duty", "kW", 5000.0)], _exp_ln(-0.15241, 0.785, KW_TO_BTUH, "Btu/h", "Q"), 567,
                SEIDER, f"{HXF}: compute_furnace_purchase_cost", None, "Btu/h",
                "Pressure factor not applied (atmospheric-pressure tubes assumed)."),
    Correlation("pump_centrifugal", "Centrifugal pump (without motor)", "pump", "Fluid moving",
                [("flow", "Flow rate", "m³/h", 50.0), ("head", "Head", "m", 40.0)], _pump, 567, SEIDER,
                "biosteam/units/_pump.py: Pump._cost (centrifugal)", (400, None), "S = gpm·ft^0.5",
                "Single-stage type factor; add the motor as its own item. Below S = 400 the cost is pro-rated."),
    Correlation("electric_motor", "Electric motor", "motor", "Fluid moving",
                [("power", "Shaft power", "kW", 30.0)], _motor, 567, SEIDER,
                "biosteam/units/design_tools/mechanical.py: electric_motor_cost", None, "hp", ""),
    Correlation("compressor_centrifugal", "Centrifugal compressor (without driver)", "compressor", "Fluid moving",
                [("power", "Power", "kW", 1000.0)], _exp_ln(9.1553, 0.63, KW_TO_HP, "hp", "P"), 567, SEIDER,
                "biosteam/units/compressor.py: baseline_cost_algorithms['Centrifugal']", (200, 30000), "hp", ""),
    Correlation("compressor_screw", "Screw compressor (without driver)", "compressor", "Fluid moving",
                [("power", "Power", "kW", 200.0)], _exp_ln(8.2496, 0.7243, KW_TO_HP, "hp", "P"), 567, SEIDER,
                "biosteam/units/compressor.py: baseline_cost_algorithms['Screw']", (10, 750), "hp", ""),
    Correlation("compressor_reciprocating", "Reciprocating compressor (without driver)", "compressor",
                "Fluid moving", [("power", "Power", "kW", 500.0)], _exp_ln(4.6762, 1.23, KW_TO_HP, "hp", "P"), 567,
                SEIDER, "biosteam/units/compressor.py: baseline_cost_algorithms['Reciprocating']", (100, 20000), "hp",
                ""),
    Correlation("vessel_vertical", "Vertical pressure vessel / drum", "vessel_vertical", "Vessels",
                [("diameter", "Inside diameter", "m", 2.0), ("height", "Tangent-to-tangent height", "m", 6.0),
                 ("pressure", "Design pressure", "barg", 5.0)], _vertical, 567, SEIDER,
                f"{VES}: compute_vertical_vessel_purchase_cost (+ platform and ladders)", None, "lb",
                "Carbon steel; wall from the ASME shell formula used by BioSTEAM; internals not included."),
    Correlation("vessel_horizontal", "Horizontal pressure vessel / drum", "vessel_horizontal", "Vessels",
                [("diameter", "Inside diameter", "m", 2.0), ("length", "Tangent-to-tangent length", "m", 6.0),
                 ("pressure", "Design pressure", "barg", 5.0)], _horizontal, 567, SEIDER,
                f"{VES}: compute_horizontal_vessel_purchase_cost (+ platform and ladders)", None, "lb", "Carbon steel."),
    Correlation("reactor_agitated", "Stirred-tank reactor (vessel + agitator)", "reactor", "Reactors",
                [("diameter", "Inside diameter", "m", 2.5), ("height", "Height", "m", 4.0),
                 ("pressure", "Design pressure", "barg", 5.0), ("agitator_kw", "Agitator power", "kW", 30.0)],
                _reactor, 567, SEIDER, f"{VES} + biosteam/units/design_tools/agitator.py "
                "(closed-vessel turbine 4105·hp^0.57)", None, "lb",
                "Jacket, coils and catalyst not included. A fixed-bed catalytic reactor can be costed as a vertical "
                "vessel plus a quoted catalyst charge."),
    Correlation("column_trayed", "Distillation / absorption column with sieve trays", "column", "Separation",
                [("diameter", "Inside diameter", "m", 1.5), ("height", "Height", "m", 20.0),
                 ("pressure", "Design pressure", "barg", 2.0), ("trays", "Number of trays", "-", 30.0)],
                _column, 500, SEIDER, f"{COL}: compute_empty_tower_cost, compute_purchase_cost_of_trays, "
                "compute_plaform_ladder_cost", None, "lb", "Carbon steel shell and trays; condenser and reboiler "
                "are separate heat exchangers."),
    Correlation("tank_cone_roof", "Atmospheric storage tank, cone roof", "tank", "Storage",
                [("volume", "Volume", "m³", 500.0)], _power_law(265, 0.513, M3_TO_GAL, "gal", "V"), 567, SEIDER,
                "biosteam/units/design_tools/tank_design.py: storage_tank_purchase_cost_algorithms['Cone roof']",
                (1e4, 1e6), "gal", "Carbon steel."),
    Correlation("tank_floating_roof", "Atmospheric storage tank, floating roof", "tank", "Storage",
                [("volume", "Volume", "m³", 2000.0)], _power_law(475, 0.507, M3_TO_GAL, "gal", "V"), 567, SEIDER,
                "tank_design.py: storage_tank_purchase_cost_algorithms['Floating roof']", (3e4, 1e6), "gal",
                "Carbon steel; volatile liquids."),
    Correlation("sphere_lowp", "Spherical storage tank, 0-30 psig", "sphere", "Storage",
                [("volume", "Volume", "m³", 1000.0)], _power_law(68, 0.72, M3_TO_GAL, "gal", "V"), 567, SEIDER,
                "tank_design.py: storage_tank_purchase_cost_algorithms['Spherical; 0-30 psig']", (1e4, 1e6), "gal",
                ""),
    Correlation("mix_tank", "Mixing tank (stainless steel)", "tank", "Storage",
                [("volume", "Volume", "m³", 10.0)], _power_law(12080, 0.525, 1.0, "m³", "V"), 525.4,
                "Apostolakou et al. (2009) Fuel Process. Technol. 90, 1023; as implemented in BioSTEAM 2.56.1",
                "tank_design.py: mix_tank_purchase_cost_algorithms['Conventional']", (0.1, 30), "m³",
                "Stainless steel, CE 525.4 basis."),
    Correlation("hammer_mill", "Hammer mill / crusher", "crusher", "Solids",
                [("throughput", "Throughput", "t/h", 20.0)], _power_law(4310, 0.78, 1.10231, "ton/h", "F"), 567,
                SEIDER, "biosteam/units/size_reduction.py: HammerMill", (2, 200), "short ton/h", ""),
    Correlation("vibrating_screen", "Vibrating screen (3-deck)", "screen", "Solids",
                [("area", "Screen area", "m²", 10.0)], _power_law(1010, 0.91, M2_TO_FT2, "ft²", "A"), 567, SEIDER,
                "biosteam/units/_vibrating_screen.py", (None, 200), "ft²", ""),
    Correlation("belt_conveyor", "Belt conveyor (40 ft)", "conveyor", "Solids",
                [("flow", "Volumetric flow", "m³/h", 40.0)], _power_law(813, 0.38, M3H_TO_FT3H, "ft³/h", "Q"), 567,
                SEIDER, "biosteam/units/_conveying_belt.py", (None, 2000), "ft³/h", ""),
    Correlation("screw_feeder", "Screw conveyor / feeder (30 ft)", "conveyor", "Solids",
                [("flow", "Volumetric flow", "m³/h", 50.0)], _power_law(1096, 0.22, M3H_TO_FT3H, "ft³/h", "Q"), 567,
                SEIDER, "biosteam/units/_screw_feeder.py", (400, 1e5), "ft³/h", ""),
    Correlation("spray_dryer", "Spray dryer", "dryer", "Solids",
                [("evaporation", "Water evaporated", "kg/h", 500.0)], _spray, 567, SEIDER,
                "biosteam/units/drying.py: SprayDryer", (30, 3000), "lb/h", ""),
    Correlation("clarifier", "Clarifier / thickener", "clarifier", "Separation",
                [("area", "Settling area", "m²", 200.0)], _power_law(2720, 0.58, M2_TO_FT2, "ft²", "A"), 567, SEIDER,
                "biosteam/units/_clarifier.py", None, "ft²", ""),
]
_BASE = {c.id: c for c in _C}
TYPES: list = equipment_types.build(Correlation, _vertical, _horizontal, _column, _BASE)
CORRELATIONS: dict[str, Correlation] = {**_BASE, **{c.id: c for c in TYPES}}

# Equipment kinds the 3D sketch can draw but for which no published correlation is in the database.
QUOTE_ONLY_KINDS = {
    "kiln": "Rotary or shaft kiln", "cooling_tower": "Cooling tower", "boiler": "Steam boiler package",
    "electrolyser": "Electrolyser", "extruder": "Extruder", "packaging": "Filling / packaging line",
    "silo": "Silo", "filter": "Filter / centrifuge", "membrane": "Membrane / RO unit",
    "granulator": "Granulator / prilling tower", "other": "Other equipment",
}


@dataclass
class Estimate:
    correlation: str
    name: str
    base_usd: float
    usd: float                    # f.o.b. purchase cost at the target CEPCI
    delivered_usd: float
    base_ce: float
    target_ce: float
    size_value: float
    size_unit: str
    formula: str
    source: str
    where: str
    warnings: list = field(default_factory=list)

    @property
    def in_range(self) -> bool:
        return not self.warnings


def estimate(cid: str, params: dict, target_ce: float = DEFAULT_TARGET) -> Estimate:
    c = CORRELATIONS[cid]
    vals = {}
    for key, label, unit, default in c.params:
        v = params.get(key, default)
        if v is None or (key != "pressure" and key != "agitator_kw" and key != "trays" and v <= 0):
            raise ValueError(f"{c.name}: {label} must be a positive number ({unit})")
        vals[key] = float(v)
    base, size, formula = c.func(vals)
    warn = []
    if c.size_range:
        lo, hi = c.size_range
        if lo is not None and size < lo:
            warn.append(f"Size {size:,.1f} {c.size_unit} is below the correlation's range (≥ {lo:,g} {c.size_unit}).")
        if hi is not None and size > hi:
            warn.append(f"Size {size:,.1f} {c.size_unit} is above the correlation's range (≤ {hi:,g} "
                        f"{c.size_unit}): use several units in parallel or a quotation.")
    usd = base * target_ce / c.base_ce
    return Estimate(cid, c.name, base, usd, usd * DELIVERY_FACTOR, c.base_ce, target_ce, size, c.size_unit,
                    formula, c.source, c.where, warn)


def catalogue():
    """Rows for the 'cost database' table."""
    return [{"id": c.id, "Equipment": c.name, "Category": c.category,
             "Size inputs": ", ".join(f"{lab} ({u})" for _, lab, u, _ in c.params),
             "Valid range": ("—" if not c.size_range else
                             f"{c.size_range[0] or '…'} – {c.size_range[1] or '…'} {c.size_unit}"),
             "Cost basis": f"CE {c.base_ce:g}", "Source": c.source, "Check in": c.where, "Notes": c.notes}
            for c in CORRELATIONS.values() if c.basis != "factor"]
