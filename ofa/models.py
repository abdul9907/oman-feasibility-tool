"""Project input model.

A :class:`Project` is a plain, JSON-serialisable description of a proposed plant. It holds
inputs only; all results come from :func:`ofa.engine.evaluate`.

Money is in Omani Rial (OMR) unless an item states another currency, in which case
``Project.fx_rates`` (OMR per unit of foreign currency) converts it. Rates and fractions are
stored as decimals (0.15 = 15 %).

Every input can carry a provenance tag in ``Project.provenance`` keyed by a dotted path, e.g.
``"revenue.price"``. Tags: ``sourced``, ``published_reference``, ``user_supplied``,
``illustrative``, ``ai_proposed_approved``, ``default``.
"""
from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from typing import Any, Optional

PROVENANCE_TAGS = ("sourced", "published_reference", "user_supplied", "user_value", "illustrative",
                   "ai_proposed_approved", "default")


class InputError(ValueError):
    """Raised when inputs are missing or invalid in a way that prevents calculation."""


# ----------------------------------------------------------------------------------------------
# Published capital-cost factor presets (ratio factors on delivered purchased-equipment cost).
# Source: Peters, M.S., Timmerhaus, K.D., West, R.E. (2003) "Plant Design and Economics for
# Chemical Engineers", 5th ed., McGraw-Hill, Table 6-9 (typical % of delivered equipment cost
# for solid, solid-fluid and fluid processing plants). Stored as published reference data;
# users should check against their edition and override with project-specific values.
# ----------------------------------------------------------------------------------------------
CAPEX_FACTOR_PRESETS: dict[str, dict[str, float]] = {
    "solid": dict(installation=0.45, instrumentation=0.18, piping=0.16, electrical=0.10,
                  buildings=0.25, yard_improvements=0.15, service_facilities=0.40,
                  engineering=0.33, construction_expenses=0.39, legal=0.04, contractor_fee=0.17,
                  contingency=0.35, working_capital=0.70),
    "solid_fluid": dict(installation=0.39, instrumentation=0.26, piping=0.31, electrical=0.10,
                        buildings=0.29, yard_improvements=0.12, service_facilities=0.55,
                        engineering=0.32, construction_expenses=0.34, legal=0.04,
                        contractor_fee=0.19, contingency=0.37, working_capital=0.75),
    "fluid": dict(installation=0.47, instrumentation=0.36, piping=0.68, electrical=0.11,
                  buildings=0.18, yard_improvements=0.10, service_facilities=0.70,
                  engineering=0.33, construction_expenses=0.41, legal=0.04, contractor_fee=0.22,
                  contingency=0.44, working_capital=0.89),
}
CAPEX_FACTOR_REFERENCE = ("Peters, Timmerhaus & West (2003), Plant Design and Economics for "
                          "Chemical Engineers, 5th ed., Table 6-9")

# Which factor belongs to which reported CAPEX category (guideline categories)
CAPEX_CATEGORY_OF_FACTOR = {
    "installation": "Installation",
    "instrumentation": "Installation",
    "piping": "Installation",
    "electrical": "Installation",
    "buildings": "Construction",
    "construction_expenses": "Construction",
    "yard_improvements": "Infrastructure",
    "service_facilities": "Infrastructure",
    "engineering": "Engineering & fees",
    "legal": "Engineering & fees",
    "contractor_fee": "Engineering & fees",
}
DIRECT_FACTORS = ("installation", "instrumentation", "piping", "electrical", "buildings",
                  "yard_improvements", "service_facilities")
INDIRECT_FACTORS = ("engineering", "construction_expenses", "legal", "contractor_fee")


# ----------------------------------------------------------------------------------------------
@dataclass
class EquipmentItem:
    name: str
    cost: float                       # purchased cost, ex-VAT, delivered (CIF basis if imported)
    currency: str = "OMR"
    quantity: int = 1
    imported: bool = True
    duty_exempt: bool = False
    # optional capacity scaling: cost = cost * (capacity / ref_capacity) ** exponent * index_ratio
    ref_capacity: Optional[float] = None   # annual base units at which ``cost`` applies
    scaling_exponent: float = 0.6
    cost_index_ratio: float = 1.0          # e.g. CEPCI(now)/CEPCI(quote year), user-supplied


@dataclass
class CapexInputs:
    equipment: list[EquipmentItem] = field(default_factory=list)
    factor_preset: str = "fluid"                       # key of CAPEX_FACTOR_PRESETS or "custom"
    factors: dict[str, float] = field(default_factory=dict)      # overrides preset factors
    overrides: dict[str, float] = field(default_factory=dict)    # absolute OMR replaces factor
    location_infrastructure: float = 0.0   # site-specific connection/infrastructure costs, OMR
    land_premium: float = 0.0              # one-off land/usufruct premium, capitalised, not depreciated
    contingency_pct: Optional[float] = None  # of (direct + indirect); None -> preset factor on PEC
    startup_pct_fci: float = 0.0           # start-up costs as fraction of FCI (capitalised)
    wc_method: str = "factor_pec"          # factor_pec | pct_fci | months_cash_opex | value
    wc_value: Optional[float] = None       # meaning depends on method; None -> preset factor
    construction_profile: list[float] = field(default_factory=lambda: [1.0])
    # Known fixed capital investment (ex-VAT, incl. duty, e.g. an EPC or vendor quote). When set it
    # replaces the factored estimate on equipment cost; depreciated as plant.
    fci_lump_sum: Optional[float] = None
    vat_applicable_share: float = 1.0      # share of FCI on which input VAT is charged


@dataclass
class MaterialLine:
    """Variable input consumed per base unit of *actual* (gross) production."""
    name: str
    specific_consumption: float            # e.g. 1.2 (t raw material per t product)
    unit: str                              # unit of the material, e.g. "t", "kWh", "m3"
    price: float                           # OMR per material unit (ex-VAT, CIF if imported)
    imported: bool = False
    duty_exempt: bool = False
    category: str = "Raw materials"        # Raw materials | Electricity | Water | Natural gas | LPG |
                                           # Other utilities | Packaging | Other variable
    fixed_annual_consumption: float = 0.0  # consumption independent of output (fixed cost)


@dataclass
class StaffLine:
    role: str
    headcount: float
    monthly_salary: float                  # OMR per person per month
    months_per_year: float = 12.0
    on_cost_pct: float = 0.0               # employer social insurance, allowances etc.


@dataclass
class CostLine:
    name: str
    annual_cost: float                     # OMR/year
    category: str = "Other fixed"


@dataclass
class OpexInputs:
    materials: list[MaterialLine] = field(default_factory=list)
    staff: list[StaffLine] = field(default_factory=list)
    maintenance_pct_fci: float = 0.0
    insurance_pct_fci: float = 0.0
    land_area_m2: float = 0.0
    land_rent_omr_m2_yr: Optional[float] = None
    land_rent_free_years: int = 0          # first operating years without land rent (e.g. zone exemption)
    logistics_per_unit: float = 0.0        # OMR per base unit of saleable product (variable)
    logistics_fixed: float = 0.0           # OMR/year
    overhead_pct_labour_maint: float = 0.0 # plant overhead as fraction of labour + maintenance
    variable_pct_revenue: float = 0.0      # e.g. sales commission / royalties
    other_fixed: list[CostLine] = field(default_factory=list)
    other_variable_per_unit: float = 0.0   # OMR per base unit of actual production
    vat_recoverable_on_opex: bool = True   # if False, input VAT on purchases is a cost


@dataclass
class ByProduct:
    name: str
    yield_per_unit: float                  # by-product units per base unit of actual production
    unit: str
    price: float                           # OMR per by-product unit


@dataclass
class RevenueInputs:
    price: Optional[float] = None          # OMR per base unit of main product; None = unknown
    byproducts: list[ByProduct] = field(default_factory=list)
    price_escalation: float = 0.0          # per year (0 for a real-terms analysis)
    cost_escalation: float = 0.0


@dataclass
class TaxInputs:
    cit_rate: Optional[float] = None
    tax_holiday_years: int = 0
    loss_carryforward_years: int = 0
    losses_cf_from_holiday: bool = False   # conservative default: holiday-year losses lapse
    vat_rate: Optional[float] = None
    vat_recoverable_share: float = 1.0     # share of input VAT the project can recover
    vat_refund_lag_years: int = 1          # timing of recoverable VAT refund on CAPEX
    model_vat_timing: bool = True
    customs_duty_rate: Optional[float] = None
    # depreciation by asset class
    dep_method_plant: str = "straight_line"      # straight_line | declining_balance
    dep_life_plant: float = 10.0                 # years (SL)
    dep_rate_plant: float = 0.15                 # (DB)
    dep_method_buildings: str = "straight_line"
    dep_life_buildings: float = 25.0
    dep_rate_buildings: float = 0.04
    salvage_pct: float = 0.0                     # end-of-life market value as fraction of depreciable FCI


@dataclass
class FinancingInputs:
    debt_share: float = 0.0               # fraction of TCI funded by debt
    interest_rate: float = 0.0
    tenor_years: int = 10                 # repayment period incl. grace
    grace_years: int = 0                  # interest-only years at start of operation
    repayment: str = "annuity"            # annuity | equal_principal
    discount_rate: Optional[float] = None # project (unlevered) discount rate
    cost_of_equity: Optional[float] = None


@dataclass
class ProjectSpec:
    capacity_value: Optional[float] = None
    capacity_unit: str = "t/year"
    hours_per_day: float = 24.0
    days_per_year: float = 330.0
    utilization: float = 0.9                  # steady-state capacity utilization
    ramp_up: list[float] = field(default_factory=list)  # utilization for first operating years
    saleable_yield: float = 1.0               # saleable / actual production
    lifetime_years: int = 20                  # operating years
    # Construction years before start-up (0 = equipment bought ready to run at EOY 0).
    # Timeline (end-of-year convention): EOY 0 = project start; construction year k spends at
    # EOY k; operating year j falls at EOY (construction_years + j).
    construction_years: int = 1
    location_id: Optional[str] = None
    compare_locations: list[str] = field(default_factory=list)
    density_kg_m3: Optional[float] = None


@dataclass
class ProjectMeta:
    name: str = "New project"
    industry: str = ""
    product: str = ""
    description: str = ""
    technology: str = ""
    created: str = ""
    modified: str = ""
    schema_version: int = 1


@dataclass
class Project:
    meta: ProjectMeta = field(default_factory=ProjectMeta)
    spec: ProjectSpec = field(default_factory=ProjectSpec)
    capex: CapexInputs = field(default_factory=CapexInputs)
    opex: OpexInputs = field(default_factory=OpexInputs)
    revenue: RevenueInputs = field(default_factory=RevenueInputs)
    tax: TaxInputs = field(default_factory=TaxInputs)
    financing: FinancingInputs = field(default_factory=FinancingInputs)
    fx_rates: dict[str, float] = field(default_factory=lambda: {"OMR": 1.0})
    provenance: dict[str, str] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    # user-supplied values for database parameters that are unavailable/outdated (param id -> value)
    user_values: dict[str, float] = field(default_factory=dict)
    # incentives the investor expects to qualify for, by location: {"sohar_fz": ["tax_holiday"]}
    incentives_claimed: dict[str, list] = field(default_factory=dict)
    land_use_class: str = "heavy"           # heavy | medium | light (zones with tiered land rent)
    # process description for the block flow diagram: steps, feeds, products, by-products, emissions
    process: dict = field(default_factory=dict)
    # optional "buy and resell instead of manufacturing" alternative (see ofa.analysis.trading)
    trading: dict = field(default_factory=dict)
    # alternatives compared with this (base) project, see ofa.analysis.alternatives:
    # [{"name", "kind": "variant" | "trading", "description", "basis", "project": {...} | "trading": {...}}]
    alternatives: list = field(default_factory=list)
    # typed main-equipment list for costing by published correlations and the 3D sketch (see
    # ofa.knowledge.equipment): {"family", "tph", "target_ce", "items": [{name, kind, correlation, params, ...}]}
    equipment_design: dict = field(default_factory=dict)
    # environmental screening settings (see ofa.environment): grid_factor, design concentrations, stack height,
    # discharge_to_sea, effluent values, wastes
    environment: dict = field(default_factory=dict)
    # free-zone / SEZ terms that decide the tax holiday and rent exemption (see ofa.data.zone_rules):
    # licence_date "YYYY-MM-DD", omanisation_pct (0-100), excluded_sector bool, special_activity str,
    # extensions_assumed 0-2, strategic bool, rent_free_years int
    zone_terms: dict = field(default_factory=dict)
    # fuel choice (see ofa.data.lpg): choice "Natural gas" | "LPG", lpg_basis, storage_days
    fuel: dict = field(default_factory=dict)
    # published references found for a typed product (see ofa.research): {"product", "retrieved", "sources": [...]}
    research: dict = field(default_factory=dict)

    # -- serialisation --------------------------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        return _from_dict(cls, d)

    @classmethod
    def from_json(cls, s: str) -> "Project":
        return cls.from_dict(json.loads(s))

    def copy(self) -> "Project":
        return copy.deepcopy(self)


_LIST_TYPES = {
    ("CapexInputs", "equipment"): EquipmentItem,
    ("OpexInputs", "materials"): MaterialLine,
    ("OpexInputs", "staff"): StaffLine,
    ("OpexInputs", "other_fixed"): CostLine,
    ("RevenueInputs", "byproducts"): ByProduct,
}


def _from_dict(cls, d: dict):
    if d is None:
        return cls()
    kwargs = {}
    for f in fields(cls):
        if f.name not in d:
            continue
        v = d[f.name]
        ftype = f.type if not isinstance(f.type, str) else eval(f.type, globals())  # noqa: S307
        if (cls.__name__, f.name) in _LIST_TYPES:
            item_cls = _LIST_TYPES[(cls.__name__, f.name)]
            v = [item_cls(**{k: x for k, x in item.items() if k in item_cls.__dataclass_fields__})
                 for item in (v or [])]
        elif is_dataclass(ftype):
            v = _from_dict(ftype, v)
        kwargs[f.name] = v
    return cls(**kwargs)


def get_path(obj: Any, path: str) -> Any:
    """Read ``obj.a.b`` or ``obj.a[2].b`` style dotted paths (used by scenarios/sensitivity)."""
    cur = obj
    for part in path.split("."):
        if "[" in part:
            name, idx = part[:-1].split("[")
            cur = getattr(cur, name)[int(idx)]
        else:
            cur = getattr(cur, part)
    return cur


def set_path(obj: Any, path: str, value: Any) -> None:
    parts = path.split(".")
    cur = obj
    for part in parts[:-1]:
        if "[" in part:
            name, idx = part[:-1].split("[")
            cur = getattr(cur, name)[int(idx)]
        else:
            cur = getattr(cur, part)
    last = parts[-1]
    if "[" in last:
        name, idx = last[:-1].split("[")
        getattr(cur, name)[int(idx)] = value
    else:
        setattr(cur, last, value)
