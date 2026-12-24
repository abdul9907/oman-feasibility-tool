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
     "CH3OH": 32.04, "O2": 32.00, "N2": 28.01, "Ar": 39.95, "CaOH2": 74.09, "H2O": 18.02,
     "H2": 2.016, "S": 32.06, "H2SO4": 98.08, "NaCl": 58.44, "NaOH": 40.00, "Cl2": 70.90}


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
        product="Bottled drinking water (0.5 L)", unit="unit", per_unit={"t": 0.000525, "m3": 0.0005}, aliases=["bottled drinking water", "bottled water"],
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
        # 1 % of the 25 g preforms is rejected (saleable yield 99 %)
        byproducts=[dict(name="PET scrap", yield_per_unit=0.00025, unit="kg", price=0.12, basis=PLACEHOLDER)],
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
        carbon_in_product=round(M["CO2"] / M["CH3OH"], 3),     # carbon leaving in methanol, as t CO₂ per t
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

    "ammonia": dict(
        product="Ammonia (natural-gas based)", unit="t", aliases=["ammonia", "grey ammonia", "anhydrous ammonia"],
        exclude=["green", "renewable", "sulphate", "sulfate", "nitrate"],
        technology="Steam methane reforming, shift and CO₂ removal, Haber-Bosch synthesis loop", preset="fluid",
        hours=24, days=340, lifetime=25, construction_years=3,
        reaction="CH₄ + H₂O → CO + 3H₂ ; CO + H₂O → CO₂ + H₂ ; N₂ + 3H₂ → 2NH₃",
        steps=["Gas desulphurisation", "Primary & secondary reforming", "Shift & CO₂ removal",
               "Syngas compression", "Ammonia synthesis loop", "Refrigeration & storage"],
        materials=[
            mat("Natural gas (feed + fuel)", "Natural gas", "MMBtu", 30.0, DRAFT,
                "Feed + fuel for a modern SMR plant (about 28-33 MMBtu/t in screening studies); confirm with the licensor",
                step=0),
            mat("Electricity", "Electricity", "kWh", 100, DRAFT, "Pumps, fans, auxiliaries (main compressors on steam)",
                step=3),
            mat("Water (cooling & boiler make-up)", "Water", "m3", 2.0, DRAFT, "Make-up only", step=1),
            mat("Catalysts & chemicals", "Raw materials", "t", 0.0003, DRAFT, "Average replacement rate", 8000,
                PLACEHOLDER, imported=True, step=4),
        ],
        emissions=[("CO₂ (process, from shift; often sold for urea)", 1.2, "t/t", DRAFT),
                   ("CO₂ (reformer flue gas)", 0.6, "t/t", DRAFT)],
        byproducts=[], ref_capacity=660_000,
        equipment=[("Reformers & heat recovery", 110_000_000), ("Shift & CO₂ removal", 50_000_000),
                   ("Compression", 60_000_000), ("Synthesis loop & refrigeration", 55_000_000),
                   ("Ammonia storage & utilities", 35_000_000)],
        staff=[("Management & engineers", 25, 2500), ("Operators & maintenance", 110, 800),
               ("Administration", 20, 900)],
        land_m2=200_000, logistics=6.0, pct_revenue=0.0),

    "green_ammonia": dict(
        product="Green ammonia", unit="t",
        aliases=["green ammonia", "renewable ammonia", "e-ammonia", "electrolytic ammonia", "power-to-ammonia",
                 "green hydrogen derivatives"],
        technology="Water electrolysis (hydrogen) + cryogenic air separation (nitrogen) + Haber-Bosch synthesis loop",
        preset="fluid", hours=24, days=340, lifetime=25, construction_years=3,
        reaction="2H₂O → 2H₂ + O₂ (electrolysis) ; N₂ + 3H₂ → 2NH₃ (Haber-Bosch)",
        steps=["Water treatment", "Electrolysis (hydrogen)", "Air separation (nitrogen)", "Syngas compression",
               "Ammonia synthesis loop", "Refrigeration & storage"],
        materials=[
            mat("Demineralised water (electrolysis feed)", "Water", "m3",
                round(3 * M["H2O"] / (2 * M["NH3"]) * 1.0, 3), STOICH,
                "3 × 18.02 / (2 × 17.03) t water per t NH₃ for the hydrogen (100 % yield); treatment losses not included",
                step=0),
            mat("Water (cooling make-up)", "Water", "m3", 3.0, DRAFT, "Cooling tower make-up", step=4),
            mat("Electricity (electrolysis, ASU, compression)", "Electricity", "kWh", 10_000, DRAFT,
                "About 9-10 MWh/t NH₃ in published screening studies; electrolysis is ≈ 90 % of it. "
                "Hydrogen needed: 3 × 2.016 / (2 × 17.03) = 0.178 t H₂/t NH₃ (stoichiometric)", step=1),
            mat("Catalyst & chemicals", "Raw materials", "t", 0.0002, DRAFT, "Average replacement rate", 8000,
                PLACEHOLDER, imported=True, step=4),
        ],
        emissions=[("Oxygen vent (electrolysis)", round(1.5 * M["O2"] / M["NH3"], 3), "t/t", STOICH),
                   ("Purge gas (H₂/N₂/Ar, flared or recycled)", 0.01, "t/t", DRAFT)],
        byproducts=[dict(name="Oxygen (if sold)", yield_per_unit=0.0, unit="t", price=40, basis=PLACEHOLDER)],
        ref_capacity=330_000,
        equipment=[("Electrolyser plant (stacks, power electronics, balance of plant)", 180_000_000),
                   ("Air separation unit (nitrogen)", 25_000_000),
                   ("Syngas compression", 30_000_000), ("Ammonia synthesis loop & refrigeration", 60_000_000),
                   ("Refrigerated ammonia storage", 25_000_000), ("Water treatment & cooling", 15_000_000)],
        staff=[("Management & engineers", 20, 2500), ("Operators & maintenance", 80, 800),
               ("Administration", 15, 900)],
        land_m2=300_000, logistics=6.0, pct_revenue=0.0),

    "sulphuric_acid": dict(
        product="Sulphuric acid (98 %)", unit="t",
        aliases=["sulphuric acid", "sulfuric acid", "sulphuric acid (98 %)", "h2so4"],
        technology="Sulphur burning, double-contact double-absorption (DCDA)", preset="fluid",
        hours=24, days=330, lifetime=25, construction_years=2,
        reaction="S + O₂ → SO₂ ; SO₂ + ½O₂ → SO₃ ; SO₃ + H₂O → H₂SO₄",
        steps=["Sulphur melting & filtration", "Sulphur burning", "Waste heat boiler",
               "SO₂ converter (catalyst beds)", "Absorption towers", "Acid cooling & storage"],
        materials=[
            mat("Sulphur", "Raw materials", "t", round(M["S"] / M["H2SO4"], 4), STOICH,
                "32.06 / 98.08 t S per t H₂SO₄ (100 % yield)", 100, PLACEHOLDER, step=0),
            mat("Electricity", "Electricity", "kWh", 60, DRAFT, "Air blower, pumps", step=1),
            mat("Water (process + cooling make-up)", "Water", "m3", 2.0, DRAFT,
                "Includes 18.02/98.08 = 0.18 t/t reaction water", step=4),
            mat("Vanadium catalyst", "Raw materials", "t", 0.00005, DRAFT, "Screening/replacement", 15000,
                PLACEHOLDER, imported=True, step=3),
        ],
        emissions=[("SO₂ in tail gas (before limits check)", 0.002, "t/t", DRAFT)],
        byproducts=[dict(name="Export steam", yield_per_unit=1.2, unit="t", price=3, basis=PLACEHOLDER)],
        ref_capacity=330_000,
        equipment=[("Sulphur handling & burner", 8_000_000), ("Waste heat boiler", 7_000_000),
                   ("Converter & catalyst", 9_000_000), ("Absorption, cooling & storage", 10_000_000)],
        staff=[("Management & engineers", 8, 2200), ("Operators & maintenance", 40, 700),
               ("Administration", 8, 800)],
        land_m2=50_000, logistics=8.0, pct_revenue=0.0),

    "hydrogen": dict(
        product="Hydrogen (electrolytic)", unit="t",
        aliases=["hydrogen", "green hydrogen", "electrolytic hydrogen", "hydrogen (electrolytic)"],
        exclude=["peroxide", "derivative", "ammonia"],
        technology="Water electrolysis (alkaline or PEM) with purification and compression", preset="fluid",
        hours=24, days=340, lifetime=20, construction_years=2,
        reaction="2H₂O → 2H₂ + O₂",
        steps=["Water treatment", "Electrolysis", "Gas-liquid separation", "Deoxo & drying",
               "Compression", "Storage & dispatch"],
        materials=[
            mat("Demineralised water", "Water", "m3", round(M["H2O"] / M["H2"], 2), STOICH,
                "18.02 / 2.016 t water per t H₂ (100 % yield); treatment losses not included", step=0),
            mat("Electricity", "Electricity", "kWh", 55_000, DRAFT,
                "About 50-55 kWh/kg H₂ at system level for current electrolysers; confirm with the vendor", step=1),
            mat("Water (cooling make-up)", "Water", "m3", 10.0, DRAFT, "Cooling tower make-up", step=1),
        ],
        emissions=[("Oxygen vent", round(M["O2"] / (2 * M["H2"]), 2), "t/t", STOICH)],
        byproducts=[dict(name="Oxygen (if sold)", yield_per_unit=0.0, unit="t", price=40, basis=PLACEHOLDER)],
        ref_capacity=20_000,
        equipment=[("Electrolyser plant (stacks, power electronics, balance of plant)", 60_000_000),
                   ("Purification & compression", 15_000_000), ("Storage, water treatment & cooling", 10_000_000)],
        staff=[("Management & engineers", 8, 2500), ("Operators & maintenance", 30, 800),
               ("Administration", 6, 900)],
        land_m2=60_000, logistics=40.0, pct_revenue=0.0),

    "caustic_soda": dict(
        product="Caustic soda (with chlorine)", unit="t",
        aliases=["caustic soda / chlorine", "caustic soda", "chlor-alkali", "sodium hydroxide", "chlorine"],
        technology="Membrane-cell chlor-alkali electrolysis", preset="fluid",
        hours=24, days=340, lifetime=25, construction_years=2,
        reaction="2NaCl + 2H₂O → 2NaOH + Cl₂ + H₂",
        steps=["Salt dissolving & brine purification", "Membrane electrolysis", "Caustic evaporation",
               "Chlorine drying & compression", "Hydrogen handling", "Storage & dispatch"],
        materials=[
            mat("Salt (NaCl)", "Raw materials", "t", round(M["NaCl"] / M["NaOH"], 4), STOICH,
                "58.44 / 40.00 t NaCl per t NaOH (100 % yield)", 25, PLACEHOLDER, step=0),
            mat("Electricity", "Electricity", "kWh", 2_500, DRAFT,
                "Membrane cells ≈ 2.2-2.5 MWh/t NaOH plus auxiliaries; confirm with the licensor", step=1),
            mat("Natural gas (evaporation steam)", "Natural gas", "MMBtu", 2.0, DRAFT, "Caustic concentration", step=2),
            mat("Water (process + cooling)", "Water", "m3", 3.0, DRAFT, "Brine make-up and cooling", step=0),
        ],
        emissions=[("Brine purge (to treatment)", 0.1, "t/t", DRAFT)],
        byproducts=[dict(name="Chlorine", yield_per_unit=round(M["Cl2"] / (2 * M["NaOH"]), 4), unit="t", price=50,
                         basis=PLACEHOLDER),
                    dict(name="Hydrogen", yield_per_unit=round(M["H2"] / (2 * M["NaOH"]), 4), unit="t", price=500,
                         basis=PLACEHOLDER)],
        ref_capacity=100_000,
        equipment=[("Brine purification", 8_000_000), ("Membrane electrolysers", 30_000_000),
                   ("Evaporation", 6_000_000), ("Chlorine & hydrogen treatment", 10_000_000),
                   ("Storage & utilities", 6_000_000)],
        staff=[("Management & engineers", 10, 2200), ("Operators & maintenance", 45, 700),
               ("Administration", 8, 800)],
        land_m2=60_000, logistics=8.0, pct_revenue=0.0),

    # Course case (CHPE5412): typed by the user, not offered in the product lists and not a stored case study.
    "calcium_carbonate_marble": dict(
        product="Precipitated calcium carbonate (PCC) from marble waste powder", unit="t",
        aliases=["calcium carbonate production from marble waste powder", "calcium carbonate from marble waste powder",
                 "calcium carbonate from marble waste", "calcium carbonate from marble", "caco3 from marble waste",
                 "precipitated calcium carbonate", "pcc", "marble waste", "marble waste powder", "marble powder",
                 "marble sludge", "calcium carbonate", "caco3"],
        exclude=["ground calcium carbonate", "gcc"],
        technology="Calcination of marble waste powder, slaking to milk of lime and carbonation with the kiln's own "
                   "CO₂ (PCC route); filtration, drying and classification",
        preset="solid", hours=24, days=330, lifetime=20, construction_years=2,
        reaction="CaCO₃ (marble) → CaO + CO₂ (≈ 900-1000 °C) ; CaO + H₂O → Ca(OH)₂ ; "
                 "Ca(OH)₂ + CO₂ → CaCO₃↓ + H₂O",
        steps=["Marble waste receiving, drying & screening", "Calcination (kiln / flash calciner)",
               "Slaking (milk of lime)", "Carbonation with kiln CO₂", "Filtration & drying",
               "Classification, silos & bagging"],
        materials=[
            mat("Marble waste powder (dry basis, delivered)", "Raw materials", "t", round(1 / 0.95 / 0.90, 4), STOICH,
                "1 t CaCO₃ per t PCC (same molecule) ÷ 0.95 CaCO₃ in the waste ÷ 0.90 overall calcium recovery; "
                "0.95 and 0.90 are draft assumptions (published marble-waste analyses report 95-99.5 % CaCO₃)",
                3.0, PLACEHOLDER, step=0),
            mat("Natural gas (calcination + drying)", "Natural gas", "MMBtu", 5.9, DRAFT,
                "≈ 2.8 GJ calcination (4.5 GJ/t CaO × 0.62 t CaO) + 0.9 GJ drying the wet feed (20 % moisture) + "
                "2.5 GJ drying the filter cake (55 % solids) ≈ 6.2 GJ/t", step=1),
            mat("Electricity", "Electricity", "kWh", 180, DRAFT,
                "Kiln fans, CO₂ blower, agitators, filter press, dryer fan, classifier and conveying", step=3),
            mat("Water (slaking and slurry make-up)", "Water", "m3", 1.5, DRAFT,
                "Slaking water returns in carbonation; make-up covers cake moisture, dryer and wash losses", step=2),
        ],
        emissions=[("CO₂ from calcination not taken up in carbonation (minimum, full uptake)",
                    round(M["CO2"] / M["CaCO3"] * (1 / 0.90 - 1), 3), "t/t", STOICH),
                   ("Grit and insoluble residue (landfill or filler use)", 0.17, "t/t", DRAFT)],
        byproducts=[], ref_capacity=33_000,
        equipment=[("Marble waste receiving, dryer & screening", 1_200_000),
                   ("Rotary kiln / flash calciner with gas cleaning", 6_000_000),
                   ("Slaker and milk-of-lime system", 900_000),
                   ("Carbonation reactors with CO₂ blower", 2_200_000),
                   ("Filter press & flash dryer", 1_800_000),
                   ("Classifier, product silos & bagging", 1_100_000)],
        staff=[("Management & engineers", 6, 1800), ("Operators & maintenance", 30, 600),
               ("Laboratory & quality control", 4, 900), ("Administration & sales", 6, 700)],
        land_m2=25_000, logistics=5.0, pct_revenue=0.0,
        references=[
            "Raw material: Oman generates an estimated 5-6 million tonnes of marble waste a year (Oman Observer, "
            "3 Mar 2025, research presented at Oman Climate Week; https://www.omanobserver.om/article/1167140).",
            "Market prices (not used as your price; get offtake quotes): ChemAnalyst quarterly averages Q3 2026, "
            "calcium carbonate industrial grade FOB Spain 294 USD/t, GCC industrial FOB Malaysia 86 USD/t, food "
            "grade FOB US Gulf 721 USD/t (https://chemanalyst.com/Pricing-data/calcium-carbonate-1158). PCC "
            "normally sells above ground calcium carbonate.",
            "Process: lime-kiln carbonation route (calcination ≈ 900-1000 °C, slaking 30-50 °C, carbonation "
            "≈ 45 °C) as summarised in the METU MSc thesis 'Production of precipitated calcium carbonate from "
            "marble' (https://etd.lib.metu.edu.tr/upload/12616347/index.pdf), which reports marble waste of "
            "≥ 99.5 % CaCO₃.",
        ]),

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


# Plant route (ofa.knowledge.routes) and catalogue entry behind each hand-written template: they give its machines, their
# sizes and the 3D layout. ``keep_costs``: the template's own equipment budget stays in the assessment, because the course
# cases were built on it.
TEMPLATE_ROUTE = {
    "hydrated_lime": ("lime_hydration", "cat_hydrated_lime"), "quicklime": ("lime_calcination", "cat_limestone_lime"),
    "bottled_water": ("bottled_water", "cat_bottled_drinking_water"), "methanol": ("syngas_methanol", "cat_methanol"),
    "urea": ("urea", "cat_urea"), "hdpe_pipe": ("polymer_processing", "cat_hdpe_pipes"),
    "air_separation": ("air_separation", "cat_oxygen_and_nitrogen"), "ammonia": ("ammonia", "cat_ammonia"),
    "green_ammonia": ("green_ammonia", "cat_green_ammonia"), "sulphuric_acid": ("sulfuric_acid", "cat_sulphuric_acid"),
    "hydrogen": ("hydrogen_elec", "cat_green_hydrogen"), "caustic_soda": ("chlor_alkali", "cat_caustic_soda_and_chlorine"),
    "calcium_carbonate_marble": ("pcc_marble", "cat_precipitated_calcium_carbonate_from_marble_waste")}
KEEP_COSTS = ("quicklime", "hydrated_lime", "calcium_carbonate_marble")
for _tid, (_route, _cat) in TEMPLATE_ROUTE.items():
    TEMPLATES[_tid].update(route=_route, process_id=_cat, keep_costs=_tid in KEEP_COSTS)
_TWIN = {c: t for t, (_, c) in TEMPLATE_ROUTE.items()}


def get_template(tid: str) -> dict | None:
    """The template with this id: hand-written, or drafted from the process catalogue (``cat_…``). None for others."""
    if tid in TEMPLATES:
        return TEMPLATES[tid] if tid != "generic" else None
    from . import catalog, plant
    return plant.template(tid) if tid in catalog.processes() else None


def find_template(product: str, industry: str = "") -> tuple[str, dict]:
    """Return (template id, template) for a product name.

    Order: an exact alias of a hand-written template; an exact name or alias of the process catalogue; then the name that
    covers most of the typed text, from either list (a template's ``exclude`` words veto it). A catalogue process that has
    a hand-written twin gives the twin. Falls back to the generic template."""
    import re
    from . import catalog
    key = (product or "").strip().lower()
    if not key:
        return "generic", TEMPLATES["generic"]
    for tid, t in TEMPLATES.items():
        if key in t["aliases"] or key == t["product"].lower():
            return tid, t
    hit, share = catalog.match(product)
    if hit and share >= 1.0:
        tid = _TWIN.get(hit.id, hit.id)
        return tid, get_template(tid)
    best = None
    for tid, t in TEMPLATES.items():
        if any(x in key for x in t.get("exclude", [])):
            continue
        for a in t["aliases"]:
            if a and re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", key):
                if best is None or len(a) > best[0]:
                    best = (len(a), tid)
    if hit and (best is None or share > best[0] / len(key)):
        tid = _TWIN.get(hit.id, hit.id)
        return tid, get_template(tid)
    if best:
        return best[1], TEMPLATES[best[1]]
    return "generic", TEMPLATES["generic"]


def covered_products() -> list[str]:
    return [t["product"] for k, t in TEMPLATES.items() if k != "generic"]


# Texts that change when LPG replaces natural gas as raw material and fuel. LPG is an established reformer feed with a
# pre-reformer in front (Johnson Matthey, Principles of pre-reforming technology, 2024).
LPG_ROUTES = {
    "methanol": dict(
        product="Methanol", technology="Pre-reforming and steam reforming of LPG, low-pressure methanol synthesis",
        reaction="C₃H₈ + 3H₂O → 3CO + 7H₂ (butane alike) ; CO + 2H₂ → CH₃OH",
        steps=["LPG vaporising & desulphurisation", "Pre-reforming & steam reforming", "Syngas cooling & compression",
               "Methanol synthesis loop", "Distillation", "Storage & export"]),
    "ammonia": dict(
        product="Ammonia (LPG based)",
        technology="Pre-reforming and steam reforming of LPG, shift and CO₂ removal, Haber-Bosch synthesis loop",
        reaction="C₃H₈ + 3H₂O → 3CO + 7H₂ (butane alike) ; CO + H₂O → CO₂ + H₂ ; N₂ + 3H₂ → 2NH₃",
        steps=["LPG vaporising & desulphurisation", "Pre-reforming, primary & secondary reforming", "Shift & CO₂ removal",
               "Syngas compression", "Ammonia synthesis loop", "Refrigeration & storage"]),
}
