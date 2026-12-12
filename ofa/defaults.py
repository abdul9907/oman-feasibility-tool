"""Starting assumptions for a new project, each with a stated basis.

Only *secondary* assumptions get defaults (maintenance %, insurance %, overheads, working capital,
depreciation, contingency). Critical economic values (capacity, price, equipment cost, raw
material prices, discount rate, interest rate) have NO default: the wizard asks for them.
"""
from __future__ import annotations

import datetime as dt

from .models import CAPEX_FACTOR_REFERENCE, Project

PETERS = "Peters, Timmerhaus & West (2003), Plant Design and Economics for Chemical Engineers, 5th ed."

# path -> (value, basis shown to the user)
DEFAULT_ASSUMPTIONS = {
    "opex.maintenance_pct_fci": (0.03, f"Maintenance & repairs: published range 2–10 % of FCI/yr ({PETERS}, Table 6-17); lower-middle value chosen. Edit for your process."),
    "opex.insurance_pct_fci": (0.005, f"Insurance: published range 0.4–1 % of FCI/yr ({PETERS}, Table 6-17)."),
    "opex.overhead_pct_labour_maint": (0.50, f"Plant overhead: published range 50–70 % of labour + supervision + maintenance ({PETERS}, Table 6-17); lower bound chosen."),
    "capex.factor_preset": ("solid_fluid", f"Capital-cost ratio factors: {CAPEX_FACTOR_REFERENCE}; plant type selectable."),
    "capex.wc_method": ("factor_pec", "Working capital: ratio factor on delivered equipment cost (same table); can be changed to months of operating cost."),
    "tax.dep_method_plant": ("declining_balance", "Machinery tax depreciation: 15 %/yr on net book value (Oman, 'third pool'; PwC Worldwide Tax Summaries, deductions)."),
    "tax.dep_rate_plant": (0.15, "As above."),
    "tax.dep_method_buildings": ("straight_line", "Industrial buildings: 4 %/yr straight line, doubled for industrial buildings = 8 %/yr (PwC Worldwide Tax Summaries, deductions)."),
    "tax.dep_life_buildings": (12.5, "8 %/yr straight line = 12.5 years."),
    "tax.salvage_pct": (0.0, "No salvage value assumed (conservative); edit if you expect resale value."),
    "tax.vat_recoverable_share": (1.0, "VAT-registered manufacturer making taxable (incl. zero-rated) supplies can recover input VAT. Set lower if part of your sales are VAT-exempt."),
    "tax.vat_refund_lag_years": (1, "Recoverable VAT on construction spending refunded one year later (timing assumption)."),
    "spec.days_per_year": (330, "330 operating days/yr is a common continuous-plant assumption (≈ 90 % on-stream); the wizard asks you to confirm."),
}

INDUSTRIES = {
    "Chemicals and petrochemicals": ["Methanol", "Ammonia", "Green ammonia", "Sulphuric acid", "Caustic soda / chlorine",
                                     "Hydrogen peroxide", "Surfactants / detergents", "Paints and coatings"],
    "Food and beverage": ["Bottled drinking water", "Dairy products", "Date processing / date syrup",
                          "Edible oil refining", "Fish processing", "Juice and soft drinks", "Bakery products"],
    "Pharmaceuticals": ["Generic tablets", "IV fluids", "Medical disposables", "Nutraceuticals"],
    "Metals and minerals": ["Aluminium products", "Steel rebar", "Copper cathode", "Gypsum", "Limestone / lime",
                            "Silica sand processing"],
    "Plastics and polymers": ["PET preforms and bottles", "HDPE pipes", "Plastic film / bags",
                              "Polypropylene products", "Recycled PET flakes"],
    "Building materials": ["Cement", "Ready-mix concrete", "Concrete blocks", "Ceramic tiles", "Glass",
                           "Gypsum board"],
    "Fertilizers": ["Urea", "NPK blends", "Ammonium sulphate", "Organic fertilizer / compost"],
    "Industrial gases": ["Oxygen / nitrogen (air separation)", "Carbon dioxide", "Hydrogen", "Argon"],
    "Other manufacturing industries": ["Green hydrogen derivatives", "Solar panel assembly", "Batteries",
                                       "Textiles", "Paper and packaging"],
}

GLOSSARY = {
    "capacity utilization": "Actual output as a share of nameplate capacity. Plants rarely run at 100 % because of maintenance, demand and start-up.",
    "nameplate capacity": "The design output of the plant when running at full rate for the planned operating hours.",
    "CAPEX": "Capital expenditure: one-off spending to build the plant (equipment, installation, buildings, infrastructure, contingency) plus working capital.",
    "OPEX": "Operating expenditure: recurring yearly costs (materials, utilities, staff, maintenance, logistics, rent...).",
    "working capital": "Money tied up in raw-material and product inventory and in customer credit, recovered when the plant closes.",
    "contingency": "An allowance for costs that are expected but not yet identified at this early stage.",
    "discount rate": "The minimum annual return the investor requires; future cash is worth less than cash today at this rate.",
    "NPV": "Net present value: all future cash flows converted to today's money at the discount rate, minus the investment. Positive = earns more than required.",
    "IRR": "Internal rate of return: the discount rate at which NPV is exactly zero.",
    "EBITDA": "Earnings before interest, tax, depreciation and amortisation: revenue minus cash operating costs. It shows whether the plant covers its running costs before financing and tax.",
    "MSP": "Minimum selling price: the product price at which NPV is exactly zero.",
    "payback": "How many years after start-up the cumulative cash flow becomes positive.",
    "break-even": "The production level at which revenue just covers all costs, including depreciation.",
    "tax holiday": "A period in which a qualifying company pays no corporate income tax.",
    "recoverable VAT": "VAT paid on purchases that is refunded/offset by the tax authority: a timing effect, not a cost.",
}


def new_project(name: str = "New assessment") -> Project:
    p = Project()
    p.meta.name = name
    p.meta.created = dt.datetime.now().isoformat(timespec="seconds")
    from .models import set_path
    for path, (value, _) in DEFAULT_ASSUMPTIONS.items():
        set_path(p, path, value)
        p.provenance[path] = "default"
    return p
