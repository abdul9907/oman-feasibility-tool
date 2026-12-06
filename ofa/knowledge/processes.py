"""Process templates: the offline knowledge base behind AI-drafted inputs and block flow diagrams.

HONESTY RULES (enforced by tests):
* Every number carries a ``basis`` saying where it comes from:
  - ``STOICH``: derived from the reaction equation shown (traceable, exact at 100 % yield/purity);
  - ``DRAFT``: an engineering order-of-magnitude draft written for this tool. It is NOT taken from a
    cited source and must be confirmed (vendor quote, licensor data, plant data);
  - ``PLACEHOLDER``: a commercial price that changes with the market; it only lets the model run and
    must be replaced by a quotation.
* Oman tariffs, taxes and land rents are NOT stored here: they come from the sourced Oman database.
* Product selling prices are NOT drafted: the tool reports the minimum selling price until the
  investor enters a market price.
"""
from __future__ import annotations

STOICH, DRAFT, PLACEHOLDER = "Stoichiometric", "AI draft – unverified", "Placeholder – replace with a quote"

M = {"CaCO3": 100.09, "CaO": 56.08, "CO2": 44.01, "NH3": 17.03, "urea": 60.06, "CH4": 16.04,
     "CH3OH": 32.04, "O2": 32.00, "N2": 28.01, "Ar": 39.95, "CaOH2": 74.09, "H2O": 18.02}


def mat(name, category, unit, sc, basis, note, price=0.0, price_basis=None, imported=False, step=0):
    return dict(name=name, category=category, unit=unit, sc=sc, basis=basis, note=note, price=price,
                price_basis=price_basis, imported=imported, step=step)


TEMPLATES: dict[str, dict] = {
    "hydrated_lime": dict(
        product="Hydrated lime (Ca(OH)₂)", unit="t",
        aliases=["hydrated lime", "slaked lime", "calcium hydroxide", "hydrated lime (ca(oh)2)"],
        technology="Atmospheric hydration of purchased quicklime, air classification", preset="solid",
        hours=24, days=330, lifetime=20, construction_years=1,
        reaction="CaO + H₂O → Ca(OH)₂ (exothermic, about 1.1 GJ/t CaO released)",
        steps=["Quicklime receiving & storage", "Crushing / sizing", "Hydrator", "Air classification",
               "Milling of rejects", "Silo storage, bagging & bulk dispatch"],
        materials=[
            mat("Quicklime (92 % available CaO, delivered)", "Raw materials", "t",
                round(M["CaO"] / M["CaOH2"] / 0.92, 4), STOICH,
                "56.08/74.09 t CaO per t Ca(OH)₂, ÷ 0.92 available CaO (0.92 is a draft assumption)",
                40.0, PLACEHOLDER, step=0),
            mat("Water (hydration + evaporation)", "Water", "m3", 0.35, DRAFT,
                f"{M['H2O'] / M['CaOH2']:.3f} t/t is chemically bound; the rest leaves as steam", step=2),
            mat("Electricity", "Electricity", "kWh", 25, DRAFT, "Hydrator drive, classifier fan, conveying",
                step=3),
        ],
        emissions=[("Water vapour from hydrator (dedusted)", 0.1, "t/t", DRAFT)],
        byproducts=[], ref_capacity=49_500,
        equipment=[("Hydrator with dust scrubber", 1_200_000), ("Air classifier & reject mill", 800_000),
                   ("Product silos, bagging & bulk loading", 900_000)],
        staff=[("Management & engineers", 3, 1800), ("Operators & maintenance", 16, 600),
               ("Administration & sales", 5, 700)],
        land_m2=15_000, logistics=3.0, pct_revenue=0.0),

    "quicklime": dict(
        product="Quicklime (CaO)", unit="t", aliases=["limestone / lime", "quicklime", "lime", "quicklime (cao)"],
        technology="Limestone calcination in a gas-fired shaft kiln", preset="solid",
        hours=24, days=330, lifetime=20, construction_years=2,
        reaction="CaCO₃ → CaO + CO₂ (about 900 °C)",
        steps=["Limestone receiving & crushing", "Screening", "Calcination (shaft kiln)", "Lime cooling",
               "Milling & storage", "Bulk / bag dispatch"],
        materials=[
            mat("Limestone (95 % CaCO₃, delivered)", "Raw materials", "t", round(M["CaCO3"] / M["CaO"] / 0.95, 4),
                STOICH, "100.09/56.08 t CaCO₃ per t CaO, ÷ 0.95 purity (purity is a draft assumption)",
                4.0, PLACEHOLDER, step=0),
            mat("Natural gas (kiln fuel)", "Natural gas", "MMBtu", 4.0, DRAFT, "Kiln fuel, about 4.2 GJ/t", step=2),
            mat("Electricity", "Electricity", "kWh", 45, DRAFT, "Crushing, fans, conveying", step=0),
            mat("Water", "Water", "m3", 0.2, DRAFT, "Dust suppression, cooling make-up", step=3),
        ],
        emissions=[("CO₂ from calcination", round(M["CO2"] / M["CaO"], 3), "t/t", STOICH)],
        byproducts=[], ref_capacity=198_000,
        equipment=[("Shaft kiln with burners", 9_000_000), ("Crushing & screening", 2_500_000),
                   ("Storage, conveying, dedusting", 2_000_000)],
        staff=[("Management & engineers", 8, 1800), ("Operators & maintenance", 40, 600),
               ("Administration & sales", 10, 700)],
        land_m2=60_000, logistics=3.0, pct_revenue=0.0),

    "bottled_water": dict(
        product="Bottled drinking water (0.5 L)", unit="unit", aliases=["bottled drinking water", "bottled water"],
        technology="RO treatment, ozonation, blow-fill-cap PET line", preset="fluid",
        hours=16, days=300, lifetime=15, construction_years=1, reaction="Physical treatment and packaging",
        steps=["Raw water intake", "Filtration & reverse osmosis", "Ozonation / UV", "Preform blow moulding",
               "Filling & capping", "Labelling & packing", "Storage & dispatch"],
        materials=[
            mat("PET preform 25 g", "Raw materials", "unit", 1.0, STOICH, "One preform per bottle",
                0.012, PLACEHOLDER, imported=True, step=3),
            mat("Cap", "Raw materials", "unit", 1.0, STOICH, "One cap per bottle", 0.002, PLACEHOLDER,
                imported=True, step=4),
            mat("Label", "Raw materials", "unit", 1.0, STOICH, "One label per bottle", 0.001, PLACEHOLDER, step=5),
            mat("Shrink film & carton (per bottle)", "Raw materials", "unit", 1.0, DRAFT, "Secondary packaging",
                0.003, PLACEHOLDER, step=5),
            mat("Water (incl. RO reject)", "Water", "m3", 0.0025, DRAFT,
                "0.5 L product ÷ about 20 % RO recovery loss", step=0),
            mat("Electricity", "Electricity", "kWh", 0.04, DRAFT, "RO pumps, blower, compressors", step=1),
        ],
        emissions=[("RO reject brine", 0.002, "m³/unit", DRAFT)],
        byproducts=[dict(name="PET scrap", yield_per_unit=0.0002, unit="t", price=120, basis=PLACEHOLDER)],
        ref_capacity=36_000_000,
        equipment=[("RO + ozonation water treatment", 450_000), ("Blow-fill-cap line", 1_200_000),
                   ("Labelling, packing, palletising", 350_000)],
        staff=[("Manager & QA", 3, 1500), ("Operators", 18, 450), ("Drivers & sales", 10, 450)],
        land_m2=8_000, logistics=0.01, pct_revenue=0.03),

    "methanol": dict(
        product="Methanol", unit="t", aliases=["methanol"],
        technology="Steam methane reforming and low-pressure methanol synthesis", preset="fluid",
        hours=24, days=340, lifetime=25, construction_years=3,
        reaction="CH₄ + H₂O → CO + 3H₂ ; CO + 2H₂ → CH₃OH",
        steps=["Gas desulphurisation", "Steam reforming", "Syngas cooling & compression", "Methanol synthesis loop",
               "Distillation", "Storage & export"],
        materials=[
            mat("Natural gas (feed + fuel)", "Natural gas", "MMBtu", 30.0, DRAFT,
                "Feed + fuel; stoichiometric feed minimum is 0.50 t CH₄/t (about 26 MMBtu/t)", step=0),
            mat("Electricity", "Electricity", "kWh", 60, DRAFT, "Compressors, pumps", step=2),
            mat("Water (cooling & boiler make-up)", "Water", "m3", 1.5, DRAFT, "Make-up only", step=1),
            mat("Catalysts & chemicals", "Raw materials", "t", 0.0005, DRAFT, "Average replacement rate",
                8000, PLACEHOLDER, imported=True, step=3),
        ],
        emissions=[("CO₂ (flue gas)", 0.5, "t/t", DRAFT)],
        byproducts=[], ref_capacity=1_000_000,
        equipment=[("Reformer & heat recovery", 90_000_000), ("Compression", 45_000_000),
                   ("Synthesis loop", 35_000_000), ("Distillation & storage", 30_000_000)],
        staff=[("Management & engineers", 25, 2500), ("Operators & maintenance", 120, 800),
               ("Administration", 20, 900)],
        land_m2=200_000, logistics=5.0, pct_revenue=0.0),

    "urea": dict(
        product="Urea (granular)", unit="t", aliases=["urea"],
        technology="Urea synthesis from purchased ammonia and CO₂, with granulation", preset="fluid",
        hours=24, days=330, lifetime=25, construction_years=3,
        reaction="2NH₃ + CO₂ → CO(NH₂)₂ + H₂O",
        steps=["Ammonia & CO₂ receiving", "Urea synthesis (high pressure)", "Decomposition & recovery",
               "Evaporation", "Granulation", "Cooling, screening & storage"],
        materials=[
            mat("Ammonia", "Raw materials", "t", round(2 * M["NH3"] / M["urea"], 4), STOICH,
                "2 × 17.03 / 60.06 t NH₃ per t urea (100 % yield)", 150, PLACEHOLDER, step=0),
            mat("Carbon dioxide", "Raw materials", "t", round(M["CO2"] / M["urea"], 4), STOICH,
                "44.01 / 60.06 t CO₂ per t urea (100 % yield)", 10, PLACEHOLDER, step=0),
            mat("Natural gas (steam generation)", "Natural gas", "MMBtu", 3.0, DRAFT, "Process steam", step=2),
            mat("Electricity", "Electricity", "kWh", 120, DRAFT, "CO₂ compression, pumps, granulator fans", step=1),
            mat("Water (cooling make-up)", "Water", "m3", 1.0, DRAFT, "Make-up only", step=3),
        ],
        emissions=[("Process water (to treatment)", round(18.02 / M["urea"], 3), "t/t", STOICH)],
        byproducts=[], ref_capacity=330_000,
        equipment=[("Synthesis & recovery section", 22_000_000), ("Evaporation & granulation", 12_000_000),
                   ("Storage, handling & utilities", 6_000_000)],
        staff=[("Management & engineers", 15, 2200), ("Operators & maintenance", 70, 700),
               ("Administration", 12, 800)],
        land_m2=100_000, logistics=6.0, pct_revenue=0.0),

    "hdpe_pipe": dict(
        product="HDPE pipes", unit="t", aliases=["hdpe pipes", "hdpe pipe", "plastic pipes"],
        technology="Single-screw extrusion lines with vacuum sizing", preset="solid",
        hours=24, days=320, lifetime=15, construction_years=1, reaction="Physical processing (melt extrusion)",
        steps=["Resin receiving & drying", "Extrusion", "Vacuum sizing & cooling", "Haul-off & cutting",
               "Coiling / stacking", "QC & dispatch"],
        materials=[
            mat("HDPE resin (PE100)", "Raw materials", "t", 1.02, DRAFT, "About 2 % start-up and trim loss",
                450, PLACEHOLDER, step=0),
            mat("Carbon-black masterbatch", "Raw materials", "t", 0.025, DRAFT, "About 2.5 % dosing", 900,
                PLACEHOLDER, imported=True, step=1),
            mat("Electricity", "Electricity", "kWh", 450, DRAFT, "Extruders, chillers, vacuum pumps", step=1),
            mat("Water (cooling make-up)", "Water", "m3", 0.5, DRAFT, "Closed-loop cooling make-up", step=2),
        ],
        emissions=[],
        byproducts=[dict(name="Regrind scrap", yield_per_unit=0.015, unit="t", price=200, basis=PLACEHOLDER)],
        ref_capacity=12_000,
        equipment=[("Extrusion lines (3)", 2_400_000), ("Cooling, haul-off & cutting", 700_000),
                   ("Material handling & QC lab", 400_000)],
        staff=[("Management & QA", 4, 1500), ("Operators", 24, 500), ("Sales & logistics", 6, 600)],
        land_m2=15_000, logistics=8.0, pct_revenue=0.02),

    "air_separation": dict(
        product="Oxygen (with nitrogen and argon)", unit="t",
        aliases=["oxygen / nitrogen (air separation)", "oxygen", "nitrogen", "air separation"],
        technology="Cryogenic air separation unit", preset="fluid",
        hours=24, days=350, lifetime=20, construction_years=2,
        reaction="Air (78 % N₂, 21 % O₂, 0.93 % Ar by volume) separated by distillation",
        steps=["Air filtration", "Main air compression", "Pre-purification (molecular sieves)",
               "Main heat exchanger & cold box", "Distillation columns", "Product compression / liquefaction & storage"],
        materials=[
            mat("Electricity", "Electricity", "kWh", 300, DRAFT, "Mostly air compression; liquid products need more",
                step=1),
            mat("Water (cooling make-up)", "Water", "m3", 2.0, DRAFT, "Cooling tower make-up", step=1),
        ],
        emissions=[("Waste nitrogen vent", 1.0, "t/t", DRAFT)],
        byproducts=[dict(name="Nitrogen (sold share)", yield_per_unit=0.5, unit="t", price=40, basis=PLACEHOLDER),
                    dict(name="Argon", yield_per_unit=0.03, unit="t", price=300, basis=PLACEHOLDER)],
        ref_capacity=33_000,
        equipment=[("Compressors", 5_000_000), ("Pre-purification & cold box", 5_000_000),
                   ("Storage & filling", 2_000_000)],
        staff=[("Management & engineers", 4, 2000), ("Operators & maintenance", 16, 700),
               ("Distribution & sales", 8, 600)],
        land_m2=15_000, logistics=15.0, pct_revenue=0.0),

    "generic": dict(
        product="Manufactured product", unit="t", aliases=[],
        technology="Generic process (no built-in template for this product)", preset="solid_fluid",
        hours=24, days=330, lifetime=20, construction_years=2, reaction="Not specified",
        steps=["Raw material receiving", "Preparation", "Conversion / processing", "Separation / purification",
               "Finishing & packaging", "Storage & dispatch"],
        materials=[
            mat("Main raw material", "Raw materials", "t", 1.1, PLACEHOLDER, "Generic 10 % process loss",
                100, PLACEHOLDER, step=0),
            mat("Electricity", "Electricity", "kWh", 150, PLACEHOLDER, "Generic draft", step=2),
            mat("Water", "Water", "m3", 1.0, PLACEHOLDER, "Generic draft", step=2),
        ],
        emissions=[], byproducts=[], ref_capacity=50_000,
        equipment=[("Main process equipment", 8_000_000), ("Handling, storage & packaging", 2_000_000)],
        staff=[("Management & engineers", 6, 1800), ("Operators & maintenance", 30, 600),
               ("Administration & sales", 8, 700)],
        land_m2=30_000, logistics=5.0, pct_revenue=0.0),
}


def find_template(product: str, industry: str = "") -> tuple[str, dict]:
    """Return (template id, template). Falls back to the generic template."""
    key = (product or "").strip().lower()
    for tid, t in TEMPLATES.items():
        if key and (key in t["aliases"] or key == t["product"].lower()):
            return tid, t
    for tid, t in TEMPLATES.items():
        if key and any(a and (a in key or key in a) for a in t["aliases"]):
            return tid, t
    return "generic", TEMPLATES["generic"]


def covered_products() -> list[str]:
    return [t["product"] for k, t in TEMPLATES.items() if k != "generic"]
