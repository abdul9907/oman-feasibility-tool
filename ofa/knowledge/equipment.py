"""Process intelligence: recognise the process family and draft a typed list of main equipment.

What is traceable and what is not (shown to the user on every row):
* The COST of an item with a correlation comes from a published equation (``ofa.costing.correlations``,
  Seider et al. 2017, as coded in BioSTEAM) escalated with CEPCI. That part is traceable.
* The SIZE of every item (area, volume, power, diameter...) is an "AI draft – unverified" screening estimate
  made from the plant capacity with the simple rules written next to each item. Sizes must be confirmed by a
  process design (mass and energy balance) or a vendor before the cost is relied on.
* Items with no published correlation in the database (kilns, electrolysers, packaging lines...) are
  marked "Quotation needed" and get NO cost until the user enters a quotation. Nothing is guessed.

Recognition is rule based (keyword scoring over the product, industry, technology and description), so it
works offline. Claude can optionally propose a list for an unusual process (``claude_equipment``); its
answer is validated against the correlation database and costed locally, never by the model.
"""
from __future__ import annotations

import json
import math
import re
from typing import Optional

from ofa.costing.correlations import CORRELATIONS, QUOTE_ONLY_KINDS

SIZE_DRAFT = "AI draft – unverified size"
CLAUDE_SIZE_DRAFT = "Claude draft – unverified size"

# shapes the 3D sketch can draw (correlation kinds + quote-only kinds)
SHAPES = sorted({c.kind for c in CORRELATIONS.values()} | set(QUOTE_ONLY_KINDS))


# ---------------------------------------------------------------------------------------------- sizing helpers
# Every helper takes ``c`` = {"tph": product t/h, "rho": liquid density t/m³, "bulk": solids bulk density t/m³}
# and returns (params, rule text). Rules are screening rules of thumb written for this tool (DRAFT).
def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def tank(days, what="product"):
    def f(c):
        v = c["tph"] * 24 * days / c["rho"]
        return {"volume": round(max(v, 1.0), 1)}, f"{days} days of {what} at {c['tph']:.1f} t/h ÷ {c['rho']} t/m³"
    return f


def pump(ratio=1.2, head=40):
    def f(c):
        q = c["tph"] * ratio / c["rho"]
        return ({"flow": round(max(q, 0.5), 1), "head": head},
                f"flow = {ratio} × product rate ÷ density; head {head} m")
    return f


def hx(m2_per_tph, lo=15.0):
    def f(c):
        return ({"area": round(max(c["tph"] * m2_per_tph, lo), 0)},
                f"{m2_per_tph} m² per t/h of product (screening ratio)")
    return f


def power(kw_per_tph, key="power", lo=10.0):
    def f(c):
        return ({key: round(max(c["tph"] * kw_per_tph, lo), 0)}, f"{kw_per_tph} kW per t/h of product")
    return f


def vessel(res_min, ratio=3.0, pressure=5.0, key="height"):
    def f(c):
        v = max(c["tph"] / c["rho"] * res_min / 60.0, 0.5)
        d = _clamp((4 * v / (math.pi * ratio)) ** (1 / 3), 0.6, 5.0)
        h = round(max(ratio * d, 1.5), 1)
        return ({"diameter": round(d, 2), key: h, "pressure": pressure},
                f"{res_min} min liquid hold-up, {key} = {ratio} × diameter, {pressure} barg")
    return f


def reactor(res_h, kw_per_m3=0.3, pressure=3.0):
    def f(c):
        v = max(c["tph"] / c["rho"] * res_h, 1.0)
        d = _clamp((4 * v / (math.pi * 1.5)) ** (1 / 3), 0.8, 6.0)
        return ({"diameter": round(d, 2), "height": round(1.5 * d, 1), "pressure": pressure,
                 "agitator_kw": round(max(kw_per_m3 * v, 1.0), 1)},
                f"{res_h} h residence time, height = 1.5 × diameter, agitator {kw_per_m3} kW/m³, {pressure} barg")
    return f


def column(d_coeff=0.45, trays=30, spacing=0.6, pressure=2.0):
    def f(c):
        d = round(_clamp(d_coeff * math.sqrt(c["tph"]), 0.5, 8.0), 2)
        h = round(trays * spacing + 4.0, 1)
        return ({"diameter": d, "height": h, "pressure": pressure, "trays": trays},
                f"diameter {d_coeff}·√(t/h); {trays} trays at {spacing} m + 4 m; {pressure} barg")
    return f


def solids(key, per_tph, unit, lo):
    def f(c):
        if key == "flow":
            v = c["tph"] * per_tph / c["bulk"]
            return {key: round(max(v, lo), 1)}, f"{per_tph} × solids rate ÷ bulk density {c['bulk']} t/m³"
        return {key: round(max(c["tph"] * per_tph, lo), 1)}, f"{per_tph} {unit} per t/h of product"
    return f


def evap(kg_per_t):
    def f(c):
        return {"evaporation": round(max(c["tph"] * kg_per_t, 50), 0)}, f"{kg_per_t} kg water evaporated per t of product"
    return f


def slurry_reactor(res_h, solids_frac, kw_per_m3=0.5, pressure=1.0):
    """Agitated vessel for a slurry: volume = product solids rate ÷ solids mass fraction ÷ slurry density × time."""
    def f(c):
        v = max(c["tph"] / solids_frac / 1.1 * res_h, 1.0)
        d = _clamp((4 * v / (math.pi * 1.5)) ** (1 / 3), 0.8, 6.0)
        return ({"diameter": round(d, 2), "height": round(1.5 * d, 1), "pressure": pressure,
                 "agitator_kw": round(max(kw_per_m3 * v, 1.0), 1)},
                f"{res_h} h residence of a {solids_frac:.0%} solids slurry (1.1 t/m³), height = 1.5 × diameter, "
                f"agitator {kw_per_m3} kW/m³, {pressure} barg")
    return f


def slurry_tank(hours, solids_frac):
    def f(c):
        v = max(c["tph"] / solids_frac / 1.1 * hours, 1.0)
        return {"volume": round(v, 1)}, f"{hours} h of a {solids_frac:.0%} solids slurry (1.1 t/m³)"
    return f


def fixed(rule="typical unit size for screening", **params):
    def f(c):
        return dict(params), rule
    return f


def none(c):
    return {}, "Size to be defined by the supplier"


def E(name, kind, corr, size, step=0, qty=1, note=""):
    if corr is not None and corr not in CORRELATIONS:
        raise KeyError(corr)
    return dict(name=name, kind=kind, correlation=corr, size=size, step=step, quantity=qty, note=note)


# ---------------------------------------------------------------------------------------------- process families
FAMILIES: dict[str, dict] = {
    "lime_calcination": dict(
        name="Mineral calcination (lime, dolime, calcined clay)", rho=1.0, bulk=1.5, solid=True,
        keywords=["quicklime", "calcination", "calcine", "kiln", "dolomite", "dolime", "burnt lime", "lime"],
        steps=["Raw material receiving & crushing", "Screening", "Calcination", "Cooling", "Milling & storage",
               "Dispatch"],
        equipment=[
            E("Primary crusher", "crusher", "hammer_mill", solids("throughput", 1.85, "t/h feed", 2), 0),
            E("Feed belt conveyor", "conveyor", "belt_conveyor", solids("flow", 1.85, "", 5), 0, 2),
            E("Vibrating screen", "screen", "vibrating_screen", solids("area", 0.4, "m²", 2), 1),
            E("Shaft / rotary kiln with burners", "kiln", None, none, 2, note="Main cost item: get a kiln vendor quote"),
            E("Lime cooler", "other", None, none, 3),
            E("Bag filter (kiln off-gas)", "filter", None, none, 2),
            E("Product mill", "crusher", "hammer_mill", solids("throughput", 1.0, "t/h", 2), 4),
            E("Product silos", "silo", None, none, 4, 2),
        ]),
    "lime_hydration": dict(
        name="Solids hydration / slaking (hydrated lime)", rho=1.0, bulk=0.9, solid=True,
        keywords=["hydrated lime", "slaked", "slaking", "hydrator", "calcium hydroxide", "milk of lime"],
        steps=["Quicklime receiving & storage", "Crushing / sizing", "Hydrator", "Air classification",
               "Milling of rejects", "Silo storage, bagging & bulk dispatch"],
        equipment=[
            E("Quicklime feed screw", "conveyor", "screw_feeder", solids("flow", 0.8, "", 12), 0),
            E("Quicklime crusher", "crusher", "hammer_mill", solids("throughput", 0.8, "t/h", 2), 1),
            E("Hydrator (paddle mixer type)", "reactor", None, none, 2, note="Proprietary unit: vendor quote"),
            E("Hydrator water tank", "tank", "mix_tank", tank(0.02, "water"), 2),
            E("Air classifier", "other", None, none, 3),
            E("Reject mill", "crusher", "hammer_mill", solids("throughput", 0.2, "t/h", 2), 4),
            E("Product bucket conveyor", "conveyor", "belt_conveyor", solids("flow", 1.0, "", 5), 5),
            E("Product silos", "silo", None, none, 5, 2),
            E("Bagging & bulk loading", "packaging", None, none, 5),
        ]),
    "bottling": dict(
        name="Water / beverage treatment and bottling", rho=1.0, bulk=0.5, solid=False,
        keywords=["bottled", "bottling", "drinking water", "mineral water", "juice", "beverage", "soft drink"],
        steps=["Raw water intake", "Filtration & reverse osmosis", "Disinfection", "Blow moulding", "Filling & capping",
               "Packing & dispatch"],
        equipment=[
            E("Raw water pump", "pump", "pump_centrifugal", pump(1.3, 30), 0),
            E("Raw water tank", "tank", "tank_cone_roof", tank(1.0, "raw water"), 0),
            E("Multimedia & cartridge filters", "filter", None, none, 1),
            E("Reverse osmosis unit", "membrane", None, none, 1),
            E("Treated water tank (stainless)", "tank", "mix_tank", tank(0.05, "treated water"), 2),
            E("Ozone / UV system", "other", None, none, 2),
            E("Air compressor (blow moulding)", "compressor", "compressor_screw", power(60, lo=40), 3),
            E("Blow-fill-cap line", "packaging", None, none, 4),
            E("Labelling & packing line", "packaging", None, none, 5),
        ]),
    "syngas_methanol": dict(
        name="Steam reforming and synthesis (methanol type)", rho=0.79, bulk=1.0, solid=False,
        keywords=["methanol", "syngas", "synthesis gas", "steam reforming", "smr", "dme", "gas to liquids"],
        steps=["Gas desulphurisation", "Steam reforming", "Syngas cooling & compression", "Synthesis loop",
               "Distillation", "Storage & export"],
        equipment=[
            E("Desulphuriser vessels", "vessel_vertical", "vessel_vertical", vessel(10, 3, 30), 0, 2),
            E("Steam reformer (fired heater)", "furnace", "fired_heater", power(1500, "duty", 1000), 1),
            E("Waste-heat boiler", "boiler", None, none, 2),
            E("Syngas cooler", "heat_exchanger", "hx_floating_head", hx(25), 2),
            E("Syngas compressor", "compressor", "compressor_centrifugal", power(250, lo=200), 2),
            E("Methanol converter", "reactor", "vessel_vertical", vessel(20, 3, 80), 3,
              note="Catalyst charge not included: quote separately"),
            E("Loop feed/effluent exchanger", "heat_exchanger", "hx_floating_head", hx(40), 3),
            E("Crude methanol separator", "vessel_vertical", "vessel_vertical", vessel(10, 3, 75), 3),
            E("Topping column", "column", "column_trayed", column(0.35, 40), 4),
            E("Refining column", "column", "column_trayed", column(0.55, 70), 4),
            E("Reboilers", "heat_exchanger", "hx_kettle", hx(20), 4, 2),
            E("Product pump", "pump", "pump_centrifugal", pump(1.2, 60), 5),
            E("Product storage tank", "tank", "tank_floating_roof", tank(15), 5, 2),
            E("Cooling tower", "cooling_tower", None, none, 4),
        ]),
    "ammonia": dict(
        name="Ammonia synthesis (Haber-Bosch)", rho=0.68, bulk=1.0, solid=False,
        keywords=["ammonia", "haber", "nh3"],
        steps=["Desulphurisation", "Reforming", "Shift & CO₂ removal", "Methanation & compression", "Ammonia synthesis",
               "Refrigeration & storage"],
        equipment=[
            E("Primary reformer", "furnace", "fired_heater", power(1800, "duty", 1000), 1),
            E("Secondary reformer", "vessel_vertical", "vessel_vertical", vessel(5, 3, 35), 1),
            E("Shift converters", "vessel_vertical", "vessel_vertical", vessel(8, 2.5, 30), 2, 2),
            E("CO₂ absorber", "column", "column_trayed", column(0.6, 25, 0.6, 30), 2),
            E("CO₂ stripper", "column", "column_trayed", column(0.6, 20, 0.6, 2), 2),
            E("Syngas compressor", "compressor", "compressor_centrifugal", power(300, lo=200), 3),
            E("Ammonia converter", "reactor", "vessel_vertical", vessel(15, 4, 150), 4,
              note="High-pressure converter: catalyst and internals need a quote"),
            E("Synthesis loop exchanger", "heat_exchanger", "hx_floating_head", hx(40), 4),
            E("Ammonia separator", "vessel_vertical", "vessel_vertical", vessel(5, 3, 150), 4),
            E("Refrigeration compressor", "compressor", "compressor_centrifugal", power(80, lo=200), 5),
            E("Refrigerated ammonia storage", "tank", None, none, 5, note="Refrigerated tank: vendor quote"),
            E("Waste-heat boiler", "boiler", None, none, 1),
            E("Cooling tower", "cooling_tower", None, none, 4),
        ]),
    "urea": dict(
        name="Urea synthesis and granulation", rho=1.2, bulk=0.75, solid=True,
        keywords=["urea", "carbamide"],
        steps=["Ammonia & CO₂ receiving", "Urea synthesis", "Decomposition & recovery", "Evaporation",
               "Granulation", "Cooling, screening & storage"],
        equipment=[
            E("CO₂ compressor", "compressor", "compressor_centrifugal", power(120, lo=200), 0),
            E("Ammonia feed pump", "pump", "pump_centrifugal", pump(0.6, 400), 0),
            E("Urea reactor", "reactor", "vessel_vertical", vessel(40, 6, 150), 1,
              note="High-pressure stainless/duplex reactor: get a licensor quote"),
            E("HP stripper", "heat_exchanger", "hx_floating_head", hx(30), 2),
            E("LP decomposer", "vessel_vertical", "vessel_vertical", vessel(10, 3, 4), 2),
            E("Evaporator", "heat_exchanger", "hx_kettle", hx(15), 3),
            E("Granulator", "granulator", None, none, 4),
            E("Product screens", "screen", "vibrating_screen", solids("area", 0.3, "m²", 2), 5, 2),
            E("Product belt conveyor", "conveyor", "belt_conveyor", solids("flow", 1.0, "", 5), 5, 2),
            E("Bulk storage / silos", "silo", None, none, 5),
            E("Cooling tower", "cooling_tower", None, none, 3),
        ]),
    "sulfuric_acid": dict(
        name="Sulfuric acid (contact process)", rho=1.83, bulk=1.0, solid=False,
        keywords=["sulfuric", "sulphuric", "h2so4", "oleum", "contact process"],
        steps=["Sulphur melting", "Sulphur burning", "Catalytic conversion", "Absorption", "Acid cooling",
               "Storage & dispatch"],
        equipment=[
            E("Sulphur melter", "tank", "mix_tank", tank(0.03, "sulphur"), 0),
            E("Main air blower", "compressor", "compressor_centrifugal", power(40, lo=200), 1),
            E("Sulphur furnace", "furnace", "fired_heater", power(600, "duty", 1000), 1),
            E("Waste-heat boiler", "boiler", None, none, 1),
            E("Converter (4 beds)", "reactor", "vessel_vertical", vessel(15, 1.5, 1), 2,
              note="Vanadium catalyst charge not included"),
            E("Gas-gas heat exchangers", "heat_exchanger", "hx_fixed_head", hx(60), 2, 2),
            E("Intermediate absorption tower", "column", "column_trayed", column(0.5, 10, 0.6, 1), 3,
              note="Packed tower in practice; costed as a trayed tower for screening"),
            E("Final absorption tower", "column", "column_trayed", column(0.5, 10, 0.6, 1), 3),
            E("Acid coolers", "heat_exchanger", "hx_fixed_head", hx(10), 4, 2),
            E("Acid pumps", "pump", "pump_centrifugal", pump(3, 30), 4, 2),
            E("Acid storage tanks", "tank", "tank_cone_roof", tank(15), 5, 2),
            E("Cooling tower", "cooling_tower", None, none, 4),
        ]),
    "fermentation": dict(
        name="Fermentation and distillation (ethanol, organic acids)", rho=0.79, bulk=0.6, solid=False,
        keywords=["ethanol", "fermentation", "bioethanol", "alcohol", "yeast", "lactic acid", "citric acid",
                  "brewery", "distillery", "dates"],
        steps=["Feed preparation & milling", "Liquefaction", "Fermentation", "Distillation", "Dehydration",
               "Storage"],
        equipment=[
            E("Feed hammer mill", "crusher", "hammer_mill", solids("throughput", 3.0, "t/h feed", 2), 0),
            E("Liquefaction tank", "tank", "mix_tank", tank(0.08, "mash"), 1),
            E("Fermenters", "reactor", "reactor_agitated", reactor(12, 0.1, 0.5), 2, 4),
            E("Mash cooler", "heat_exchanger", "hx_fixed_head", hx(30), 2),
            E("Beer column", "column", "column_trayed", column(0.7, 25), 3),
            E("Rectifier column", "column", "column_trayed", column(0.5, 40), 3),
            E("Reboilers", "heat_exchanger", "hx_kettle", hx(20), 3, 2),
            E("Molecular-sieve dehydration", "vessel_vertical", "vessel_vertical", vessel(10, 3, 3), 4, 2),
            E("Stillage centrifuge", "filter", None, none, 3),
            E("Product pump", "pump", "pump_centrifugal", pump(1.2, 40), 5),
            E("Product storage", "tank", "tank_floating_roof", tank(15), 5, 2),
        ]),
    "biodiesel": dict(
        name="Oil transesterification (biodiesel, esters)", rho=0.88, bulk=1.0, solid=False,
        keywords=["biodiesel", "fame", "transesterification", "used cooking oil", "ester", "glycerol", "glycerin"],
        steps=["Oil pre-treatment", "Transesterification", "Glycerol separation", "Methanol recovery", "Washing & drying",
               "Storage"],
        equipment=[
            E("Feed oil tank", "tank", "tank_cone_roof", tank(10, "oil"), 0),
            E("Pre-treatment reactor", "reactor", "reactor_agitated", reactor(1, 0.3, 1), 0),
            E("Transesterification reactors", "reactor", "reactor_agitated", reactor(1.5, 0.3, 2), 1, 2),
            E("Glycerol settler", "vessel_horizontal", "vessel_horizontal", vessel(60, 3, 1, "length"), 2),
            E("Methanol recovery column", "column", "column_trayed", column(0.3, 12), 3),
            E("Feed/product heat exchanger", "heat_exchanger", "hx_fixed_head", hx(15), 1),
            E("Wash tank", "tank", "mix_tank", tank(0.05), 4),
            E("Vacuum dryer", "vessel_vertical", "vessel_vertical", vessel(15, 2.5, 0), 4),
            E("Transfer pumps", "pump", "pump_centrifugal", pump(1.2, 30), 4, 3),
            E("Biodiesel storage", "tank", "tank_cone_roof", tank(10), 5, 2),
        ]),
    "chlor_alkali": dict(
        name="Brine electrolysis (chlor-alkali, sodium hypochlorite)", rho=1.5, bulk=1.2, solid=False,
        keywords=["chlor", "caustic soda", "sodium hydroxide", "chlorine", "hypochlorite", "naoh", "brine electrolysis"],
        steps=["Salt dissolving", "Brine purification", "Electrolysis", "Chlorine drying & compression",
               "Caustic evaporation", "Storage"],
        equipment=[
            E("Salt saturator", "tank", "mix_tank", tank(0.04, "brine"), 0),
            E("Brine clarifier", "clarifier", "clarifier", solids("area", 8, "m²", 20), 1),
            E("Brine polishing filters", "filter", None, none, 1),
            E("Membrane electrolyser cells", "electrolyser", None, none, 2,
              note="Main cost item: technology vendor quote"),
            E("Chlorine cooler", "heat_exchanger", "hx_fixed_head", hx(10), 3),
            E("Chlorine drying tower", "column", "column_trayed", column(0.4, 10, 0.6, 1), 3),
            E("Chlorine compressor", "compressor", "compressor_screw", power(40, lo=20), 3),
            E("Caustic evaporator", "heat_exchanger", "hx_kettle", hx(20), 4),
            E("Caustic pumps", "pump", "pump_centrifugal", pump(1.2, 30), 5, 2),
            E("Caustic storage", "tank", "tank_cone_roof", tank(10), 5),
            E("Rectifier & transformer", "other", None, none, 2),
        ]),
    "hydrogen": dict(
        name="Water electrolysis (green hydrogen)", rho=1.0, bulk=1.0, solid=False,
        keywords=["hydrogen", "electrolysis", "electrolyser", "electrolyzer", "green h2", "h2"],
        steps=["Water treatment", "Electrolysis", "Gas separation & purification", "Compression", "Storage",
               "Dispatch"],
        equipment=[
            E("Water treatment (RO + polishing)", "membrane", None, none, 0),
            E("Demineralised water tank", "tank", "mix_tank", tank(0.5, "water (≈9 t per t H₂)"), 0),
            E("Electrolyser stacks", "electrolyser", None, none, 1, note="Main cost item: vendor quote (USD/kW)"),
            E("Gas separators", "vessel_vertical", "vessel_vertical", vessel(5, 3, 30), 2, 2),
            E("Deoxo / dryer vessels", "vessel_vertical", "vessel_vertical", vessel(5, 3, 30), 2, 2),
            E("Hydrogen compressor", "compressor", "compressor_reciprocating", power(2500, lo=100), 3),
            E("Hydrogen storage bullets", "vessel_horizontal", "vessel_horizontal",
              fixed("typical bullet size; number of bullets depends on the buffer time you need",
                    diameter=2.5, length=12.0, pressure=50.0), 4, 3),
            E("Cooling tower", "cooling_tower", None, none, 1),
        ]),
    "pcc_marble": dict(
        name="Precipitated calcium carbonate from marble waste (calcination, slaking, carbonation)", rho=1.0,
        bulk=0.8, solid=True,
        keywords=["precipitated calcium carbonate", "pcc", "marble waste", "marble powder", "marble sludge",
                  "carbonation"],
        steps=["Marble waste receiving, drying & screening", "Calcination (kiln / flash calciner)",
               "Slaking (milk of lime)", "Carbonation with kiln CO₂", "Filtration & drying",
               "Classification, silos & bagging"],
        equipment=[
            E("Marble powder feed hopper & screw", "conveyor", "screw_feeder", solids("flow", 1.2, "", 12), 0),
            E("Feed dryer (rotary)", "dryer", None, none, 0, note="Dries the wet marble sludge: vendor quote"),
            E("Vibrating screen (grit removal)", "screen", "vibrating_screen", solids("area", 0.4, "m²", 2), 0),
            E("Rotary kiln / flash calciner with burners", "kiln", None, none, 1,
              note="Main cost item: fine marble powder needs a flash calciner or a kiln with pelletising"),
            E("Kiln gas bag filter & CO₂ gas cooler", "filter", None, none, 1),
            E("CO₂ gas blower", "compressor", "compressor_screw", power(35, lo=15), 3,
              note="Sends cleaned kiln gas (CO₂) to the carbonators"),
            E("Slaker", "reactor", "reactor_agitated", slurry_reactor(0.5, 0.15, 0.5, 1.0), 2),
            E("Milk-of-lime tank", "tank", "mix_tank", slurry_tank(1.0, 0.15), 2),
            E("Carbonation reactors", "reactor", "reactor_agitated", slurry_reactor(1.5, 0.15, 0.8, 1.0), 3, 2),
            E("Slurry transfer pump", "pump", "pump_centrifugal", pump(7.0, 30), 3,
              note="Flow = 15 % solids slurry ≈ 7 m³ per t of PCC"),
            E("Filter press", "filter", None, none, 4),
            E("Flash / spray dryer", "dryer", "spray_dryer", evap(820), 4,
              note="≈ 0.82 t water per t PCC from a 55 % solids filter cake"),
            E("Air classifier", "other", None, none, 5),
            E("Product silos", "silo", None, none, 5, 2),
            E("Bagging line", "packaging", None, none, 5),
        ]),
    "minerals": dict(
        name="Mineral processing (crushing, grinding, classifying)", rho=1.0, bulk=1.4, solid=True,
        keywords=["gypsum", "silica", "sand", "aggregate", "marble", "limestone powder", "calcium carbonate",
                  "gcc", "chromite", "copper concentrate", "ore", "mineral", "crushing", "grinding", "dolomite powder"],
        steps=["Raw material receiving", "Primary crushing", "Screening", "Grinding / milling", "Classification",
               "Storage & dispatch"],
        equipment=[
            E("Feed hopper & belt conveyor", "conveyor", "belt_conveyor", solids("flow", 1.1, "", 5), 0, 2),
            E("Primary crusher", "crusher", "hammer_mill", solids("throughput", 1.1, "t/h", 2), 1),
            E("Vibrating screen", "screen", "vibrating_screen", solids("area", 0.4, "m²", 2), 2),
            E("Grinding mill", "crusher", "hammer_mill", solids("throughput", 1.0, "t/h", 2), 3,
              note="Fine grinding often needs a ball/roller mill: quote if so"),
            E("Air classifier", "other", None, none, 4),
            E("Dust collector", "filter", None, none, 3),
            E("Product silos", "silo", None, none, 5, 2),
            E("Bagging line", "packaging", None, none, 5),
        ]),
    "fertilizer_granulation": dict(
        name="Fertiliser blending and granulation (NPK, SSP)", rho=1.0, bulk=0.95, solid=True,
        keywords=["npk", "fertilizer", "fertiliser", "compound fertilizer", "granulation", "superphosphate", "ssp",
                  "dap", "map", "potash"],
        steps=["Raw material dosing", "Mixing / reaction", "Granulation", "Drying", "Screening & crushing",
               "Coating, storage & bagging"],
        equipment=[
            E("Dosing screw feeders", "conveyor", "screw_feeder", solids("flow", 1.0, "", 12), 0, 3),
            E("Pre-neutraliser / mixer", "reactor", "reactor_agitated", reactor(0.5, 0.5, 1), 1),
            E("Rotary drum granulator", "granulator", None, none, 2),
            E("Rotary dryer", "kiln", None, none, 3, note="Drum dryer drawn as a rotary drum"),
            E("Product screens", "screen", "vibrating_screen", solids("area", 0.4, "m²", 2), 4, 2),
            E("Oversize crusher", "crusher", "hammer_mill", solids("throughput", 0.3, "t/h", 2), 4),
            E("Product belt conveyor", "conveyor", "belt_conveyor", solids("flow", 1.0, "", 5), 5),
            E("Bagging line", "packaging", None, none, 5),
            E("Scrubber", "column", "column_trayed", column(0.3, 6, 0.6, 0), 3),
        ]),
    "polymer_processing": dict(
        name="Polymer processing (extrusion, moulding)", rho=0.95, bulk=0.55, solid=True,
        keywords=["hdpe", "pvc", "pipe", "polymer", "plastic", "extrusion", "film", "moulding", "molding", "pet",
                  "polyethylene", "polypropylene", "masterbatch", "recycling", "preform", "disposables",
                  "syringe", "bags"],
        steps=["Resin receiving & drying", "Extrusion", "Sizing & cooling", "Haul-off & cutting", "Coiling / stacking",
               "QC & dispatch"],
        equipment=[
            E("Resin silos", "silo", None, none, 0, 2),
            E("Resin conveying screws", "conveyor", "screw_feeder", solids("flow", 1.0, "", 12), 0),
            E("Extrusion lines", "extruder", None, none, 1, 2, note="Main cost item: line vendor quote"),
            E("Cooling-water tank", "tank", "mix_tank", tank(0.1, "cooling water"), 2),
            E("Cooling-water pump", "pump", "pump_centrifugal", pump(10, 30), 2),
            E("Chiller cooler", "heat_exchanger", "hx_fixed_head", hx(20), 2),
            E("Haul-off, cutting & coiling", "packaging", None, none, 3),
            E("Cooling tower", "cooling_tower", None, none, 2),
        ]),
    "air_separation": dict(
        name="Cryogenic air separation (oxygen, nitrogen, argon)", rho=1.14, bulk=1.0, solid=False,
        keywords=["air separation", "oxygen", "nitrogen", "argon", "asu", "industrial gases", "cryogenic"],
        steps=["Air filtration", "Main air compression", "Pre-purification", "Cold box heat exchange",
               "Distillation", "Product storage"],
        equipment=[
            E("Main air compressor", "compressor", "compressor_centrifugal", power(450, lo=200), 1),
            E("Aftercooler", "heat_exchanger", "hx_fixed_head", hx(15), 1),
            E("Molecular-sieve adsorbers", "vessel_horizontal", "vessel_horizontal", vessel(10, 3, 6, "length"), 2, 2),
            E("Main heat exchanger (cold box)", "other", None, none, 3, note="Brazed aluminium: vendor quote"),
            E("High-pressure column", "column", "column_trayed", column(0.5, 40, 0.3, 5), 4,
              note="Structured packing in practice; trayed-tower cost used for screening"),
            E("Low-pressure column", "column", "column_trayed", column(0.6, 60, 0.3, 0.5), 4),
            E("Liquid oxygen tank (cryogenic)", "tank", None, none, 5),
            E("Cooling tower", "cooling_tower", None, none, 1),
        ]),
    "liquid_blending": dict(
        name="Liquid formulation and blending (detergents, lubricants, paints)", rho=1.0, bulk=1.0, solid=False,
        keywords=["detergent", "soap", "shampoo", "lubricant", "lube", "paint", "coating", "adhesive", "blending",
                  "formulation", "cosmetic", "disinfectant", "liquid fertilizer", "surfactant"],
        steps=["Raw material receiving", "Weighing & dosing", "Mixing", "Quality control", "Filling",
               "Storage & dispatch"],
        equipment=[
            E("Raw material tanks", "tank", "tank_cone_roof", tank(10, "raw materials"), 0, 2),
            E("Dosing pumps", "pump", "pump_centrifugal", pump(1.0, 20), 1, 3),
            E("Mixing vessels", "reactor", "reactor_agitated", reactor(2, 0.5, 0), 2, 2),
            E("Heating / cooling exchanger", "heat_exchanger", "hx_double_pipe", hx(1.0, 2), 2),
            E("Finished product tanks", "tank", "mix_tank", tank(0.5), 4, 2),
            E("Filling & packing line", "packaging", None, none, 4),
        ]),
    "food_processing": dict(
        name="Food and dairy processing (pasteurising, drying, refining)", rho=1.03, bulk=0.5, solid=False,
        keywords=["milk", "dairy", "yogurt", "cheese", "edible oil", "oil refining", "date paste", "date syrup",
                  "food", "sugar", "flour", "powder", "tomato", "fish", "honey", "camel", "bakery",
                  "bread", "biscuit"],
        steps=["Receiving", "Preparation & mixing", "Heat treatment", "Separation / concentration", "Drying / filling",
               "Cold storage & dispatch"],
        equipment=[
            E("Receiving tanks", "tank", "mix_tank", tank(0.3, "feed"), 0, 2),
            E("Transfer pumps", "pump", "pump_centrifugal", pump(1.2, 25), 1, 2),
            E("Process mixing tank", "reactor", "reactor_agitated", reactor(1, 0.3, 0), 1),
            E("Pasteuriser / heater", "heat_exchanger", "hx_double_pipe", hx(1.5, 2), 2),
            E("Separator / centrifuge", "filter", None, none, 3),
            E("Evaporator", "heat_exchanger", "hx_kettle", hx(10), 3),
            E("Spray dryer", "dryer", "spray_dryer", evap(300), 4,
              note="Only for powder products: delete for liquid products"),
            E("Filling & packing line", "packaging", None, none, 4),
            E("Cold store", "other", None, none, 5),
        ]),
    "refining_distillation": dict(
        name="Hydrocarbon and solvent distillation (refining, solvent recovery)", rho=0.8, bulk=1.0, solid=False,
        keywords=["refinery", "refining", "distillation", "solvent", "naphtha", "diesel", "kerosene", "condensate",
                  "base oil", "petrochemical", "benzene", "xylene", "re-refining", "used oil"],
        steps=["Feed storage", "Pre-heating", "Fired heating", "Fractionation", "Product cooling", "Product storage"],
        equipment=[
            E("Feed storage tanks", "tank", "tank_floating_roof", tank(15, "feed"), 0, 2),
            E("Feed pumps", "pump", "pump_centrifugal", pump(1.2, 80), 0, 2),
            E("Feed/effluent exchanger", "heat_exchanger", "hx_floating_head", hx(20), 1),
            E("Charge heater", "furnace", "fired_heater", power(250, "duty", 1000), 2),
            E("Fractionation column", "column", "column_trayed", column(0.5, 35), 3),
            E("Overhead condenser", "heat_exchanger", "hx_fixed_head", hx(15), 3),
            E("Reflux drum", "vessel_horizontal", "vessel_horizontal", vessel(10, 3, 3, "length"), 3),
            E("Product coolers", "heat_exchanger", "hx_fixed_head", hx(10), 4, 2),
            E("Product storage tanks", "tank", "tank_floating_roof", tank(15), 5, 2),
            E("Cooling tower", "cooling_tower", None, none, 4),
        ]),
    "green_ammonia": dict(
        name="Green ammonia (water electrolysis + air separation + Haber-Bosch loop)", rho=0.68, bulk=1.0, solid=False,
        keywords=["green ammonia", "renewable ammonia", "e-ammonia", "electrolytic ammonia", "power-to-ammonia"],
        steps=["Water treatment", "Electrolysis (hydrogen)", "Air separation (nitrogen)", "Syngas compression",
               "Ammonia synthesis loop", "Refrigeration & storage"],
        equipment=[
            E("Water treatment (RO + polishing)", "membrane", None, none, 0),
            E("Demineralised water tank", "tank", "mix_tank", tank(0.3, "water (≈1.6 t per t NH₃)"), 0),
            E("Electrolyser stacks", "electrolyser", None, none, 1,
              note="Main cost item: vendor quote in USD/kW (≈ 9-10 MWh electricity per t NH₃, draft)"),
            E("Hydrogen gas separators", "vessel_vertical", "vessel_vertical", vessel(5, 3, 30), 1, 2),
            E("Hydrogen compressor", "compressor", "compressor_reciprocating", power(450, lo=100), 1),
            E("ASU main air compressor", "compressor", "compressor_centrifugal", power(210, lo=200), 2),
            E("ASU cold box (main heat exchanger)", "other", None, none, 2, note="Brazed aluminium: vendor quote"),
            E("ASU nitrogen column", "column", "column_trayed", column(0.45, 50, 0.3, 5), 2,
              note="Packed in practice; trayed-tower cost used for screening"),
            E("Syngas (H₂/N₂) compressor", "compressor", "compressor_centrifugal", power(150, lo=200), 3),
            E("Ammonia converter", "reactor", "vessel_vertical", vessel(15, 4, 150), 4,
              note="High-pressure converter: catalyst and internals need a quote"),
            E("Loop feed/effluent exchanger", "heat_exchanger", "hx_floating_head", hx(40), 4),
            E("Ammonia separator", "vessel_vertical", "vessel_vertical", vessel(5, 3, 150), 4),
            E("Refrigeration compressor", "compressor", "compressor_centrifugal", power(80, lo=200), 5),
            E("Refrigerated ammonia storage", "tank", None, none, 5, note="Refrigerated tank: vendor quote"),
            E("Cooling tower", "cooling_tower", None, none, 4),
        ]),
    "cement": dict(
        name="Cement (clinker burning and grinding)", rho=1.0, bulk=1.4, solid=True,
        keywords=["cement", "clinker", "portland"],
        steps=["Quarrying & crushing", "Raw meal grinding", "Preheater & kiln", "Clinker cooling", "Cement grinding",
               "Storage & packing"],
        equipment=[
            E("Limestone crusher", "crusher", "hammer_mill", solids("throughput", 1.6, "t/h feed", 2), 0),
            E("Raw material belt conveyor", "conveyor", "belt_conveyor", solids("flow", 1.6, "", 5), 0, 2),
            E("Raw mill", "crusher", None, none, 1, note="Vertical roller / ball mill: vendor quote"),
            E("Preheater tower", "other", None, none, 2),
            E("Rotary kiln with burner", "kiln", None, none, 2, note="Main cost item: kiln vendor quote"),
            E("Clinker cooler", "other", None, none, 3),
            E("Kiln bag filter", "filter", None, none, 2),
            E("Cement mill", "crusher", None, none, 4, note="Ball mill: vendor quote"),
            E("Cement silos", "silo", None, none, 5, 2),
            E("Packing plant", "packaging", None, none, 5),
        ]),
    "glass": dict(
        name="Glass melting and forming", rho=2.5, bulk=1.3, solid=True,
        keywords=["glass", "float glass", "container glass", "glass bottles"],
        steps=["Batch house", "Melting furnace", "Forming", "Annealing", "Inspection & cutting", "Packing"],
        equipment=[
            E("Raw material silos", "silo", None, none, 0, 3),
            E("Batch feed screws", "conveyor", "screw_feeder", solids("flow", 1.2, "", 12), 0, 2),
            E("Cullet crusher", "crusher", "hammer_mill", solids("throughput", 0.25, "t/h", 2), 0),
            E("Glass melting furnace", "furnace", None, none, 1, note="Main cost item: furnace vendor quote"),
            E("Forming machine / float bath", "other", None, none, 2),
            E("Annealing lehr", "kiln", None, none, 3),
            E("Inspection & packing line", "packaging", None, none, 5),
            E("Cooling tower", "cooling_tower", None, none, 1),
        ]),
    "ceramics": dict(
        name="Ceramic tiles and sanitaryware", rho=1.0, bulk=1.2, solid=True,
        keywords=["ceramic", "tiles", "porcelain", "sanitaryware", "bricks"],
        steps=["Raw material preparation", "Wet milling", "Spray drying", "Pressing & glazing", "Kiln firing",
               "Sorting & packing"],
        equipment=[
            E("Clay crusher", "crusher", "hammer_mill", solids("throughput", 1.2, "t/h", 2), 0),
            E("Ball mill", "crusher", None, none, 1, note="Vendor quote"),
            E("Slip tank", "tank", "mix_tank", tank(0.05, "slip"), 1),
            E("Spray dryer", "dryer", "spray_dryer", evap(400), 2),
            E("Hydraulic presses & glazing line", "other", None, none, 3),
            E("Roller kiln", "kiln", None, none, 4, note="Main cost item: kiln vendor quote"),
            E("Sorting & packing line", "packaging", None, none, 5),
        ]),
    "metals": dict(
        name="Metals melting, casting and rolling (steel, aluminium, copper)", rho=7.0, bulk=2.0, solid=True,
        keywords=["steel", "rebar", "billet", "aluminium", "aluminum", "copper", "metal", "rolling mill", "foundry",
                  "cathode"],
        steps=["Scrap / feed handling", "Melting", "Refining & casting", "Reheating", "Rolling / forming",
               "Cutting, bundling & dispatch"],
        equipment=[
            E("Feed belt conveyor", "conveyor", "belt_conveyor", solids("flow", 1.1, "", 5), 0),
            E("Melting furnace (EAF / induction)", "furnace", None, none, 1, note="Main cost item: vendor quote"),
            E("Bag filter (melt shop)", "filter", None, none, 1),
            E("Continuous caster", "other", None, none, 2),
            E("Reheating furnace", "furnace", "fired_heater", power(400, "duty", 1000), 3),
            E("Rolling mill stands", "other", None, none, 4),
            E("Cooling water pump", "pump", "pump_centrifugal", pump(15, 30), 4),
            E("Cooling tower", "cooling_tower", None, none, 4),
            E("Cutting & bundling", "packaging", None, none, 5),
        ]),
    "pharma_solid": dict(
        name="Pharmaceutical solid dosage (tablets, capsules, nutraceuticals)", rho=1.0, bulk=0.5, solid=True,
        keywords=["tablet", "capsule", "nutraceutical", "pharmaceutical", "pharma", "vitamin"],
        steps=["Dispensing", "Granulation", "Drying", "Blending & compression", "Coating", "Blister packing"],
        equipment=[
            E("Binder solution vessel", "reactor", "reactor_agitated", reactor(0.5, 0.3, 0), 0),
            E("High-shear granulator", "granulator", None, none, 1),
            E("Fluid-bed dryer", "dryer", None, none, 2),
            E("Tablet press", "other", None, none, 3, note="GMP equipment: vendor quote"),
            E("Coating pan", "granulator", None, none, 4),
            E("Blister packing line", "packaging", None, none, 5),
            E("Purified water system", "membrane", None, none, 0),
        ]),
    "sterile_liquids": dict(
        name="Sterile liquids (IV fluids, injectables)", rho=1.0, bulk=1.0, solid=False,
        keywords=["iv fluid", "infusion", "saline", "injectable", "sterile", "dialysis"],
        steps=["Water for injection", "Compounding", "Sterile filtration", "Form-fill-seal", "Terminal sterilisation",
               "Inspection & packing"],
        equipment=[
            E("Water-for-injection system", "membrane", None, none, 0),
            E("WFI storage tank", "tank", "mix_tank", tank(0.1, "WFI"), 0),
            E("Compounding vessel", "reactor", "reactor_agitated", reactor(1, 0.2, 1), 1),
            E("Transfer pump", "pump", "pump_centrifugal", pump(1.2, 30), 1),
            E("Sterile filter housings", "filter", None, none, 2),
            E("Form-fill-seal machine", "packaging", None, none, 3),
            E("Autoclave", "vessel_horizontal", None, none, 4, note="GMP steriliser: vendor quote"),
            E("Inspection & packing line", "packaging", None, none, 5),
        ]),
    "assembly": dict(
        name="Assembly manufacturing (solar modules, batteries, electronics)", rho=1.0, bulk=0.5, solid=True,
        keywords=["solar panel", "solar module", "battery", "batteries", "assembly", "electronics", "pv module"],
        steps=["Component receiving", "Cell / part preparation", "Assembly", "Lamination / curing", "Testing",
               "Packing"],
        equipment=[
            E("Component storage racks", "other", None, none, 0),
            E("Preparation line (stringer / electrode line)", "other", None, none, 1),
            E("Assembly line", "packaging", None, none, 2),
            E("Laminator / formation equipment", "other", None, none, 3),
            E("Test stations", "other", None, none, 4),
            E("Packing line", "packaging", None, none, 5),
        ]),
    "paper_packaging": dict(
        name="Paper and packaging (pulping, paper machine, converting)", rho=1.0, bulk=0.6, solid=True,
        keywords=["paper", "carton", "corrugated", "tissue", "paperboard", "cardboard"],
        steps=["Waste paper / pulp receiving", "Pulping", "Cleaning & refining", "Paper machine", "Converting",
               "Packing & dispatch"],
        equipment=[
            E("Feed conveyor", "conveyor", "belt_conveyor", solids("flow", 1.2, "", 5), 0),
            E("Pulper", "reactor", "reactor_agitated", reactor(0.5, 0.5, 0), 1),
            E("Stock chest", "tank", "mix_tank", tank(0.02, "stock"), 2),
            E("Stock pump", "pump", "pump_centrifugal", pump(25, 30), 2),
            E("Paper machine", "other", None, none, 3, note="Main cost item: vendor quote"),
            E("Converting / corrugator line", "packaging", None, none, 4),
            E("White-water clarifier", "clarifier", "clarifier", solids("area", 4, "m²", 20), 3),
        ]),
    "textiles": dict(
        name="Textiles (spinning, weaving, dyeing)", rho=1.0, bulk=0.3, solid=True,
        keywords=["textile", "yarn", "fabric", "garment", "spinning", "weaving", "dyeing"],
        steps=["Fibre receiving", "Spinning", "Weaving / knitting", "Dyeing & finishing", "Drying", "Packing"],
        equipment=[
            E("Spinning frames", "other", None, none, 1),
            E("Looms / knitting machines", "other", None, none, 2),
            E("Dyeing vessels", "reactor", "reactor_agitated", reactor(1, 0.3, 2), 3, 2),
            E("Dye-house heat exchanger", "heat_exchanger", "hx_fixed_head", hx(10), 3),
            E("Stenter dryer", "kiln", None, none, 4),
            E("Effluent clarifier", "clarifier", "clarifier", solids("area", 20, "m²", 20), 3),
            E("Packing line", "packaging", None, none, 5),
        ]),
    "concrete": dict(
        name="Concrete products (ready-mix, blocks, precast)", rho=2.3, bulk=1.5, solid=True,
        keywords=["concrete", "ready-mix", "blocks", "precast", "pavers"],
        steps=["Aggregate receiving", "Storage bins & silos", "Weighing", "Mixing", "Forming / truck loading",
               "Curing & dispatch"],
        equipment=[
            E("Aggregate belt conveyor", "conveyor", "belt_conveyor", solids("flow", 0.8, "", 5), 0),
            E("Aggregate bins", "silo", None, none, 1, 2),
            E("Cement silo", "silo", None, none, 1),
            E("Cement screw feeder", "conveyor", "screw_feeder", solids("flow", 0.15, "", 12), 2),
            E("Concrete mixer", "other", None, none, 3),
            E("Block machine / truck loading", "packaging", None, none, 4),
            E("Water tank", "tank", "mix_tank", tank(0.02, "water"), 3),
        ]),
    "ammonium_sulphate": dict(
        name="Ammonium sulphate (neutralisation and crystallisation)", rho=1.0, bulk=0.9, solid=True,
        keywords=["ammonium sulphate", "ammonium sulfate"],
        steps=["Ammonia & acid receiving", "Neutralisation", "Crystallisation", "Centrifuging", "Drying",
               "Screening & bagging"],
        equipment=[
            E("Sulphuric acid tank", "tank", "tank_cone_roof", tank(7, "acid"), 0),
            E("Neutraliser / saturator", "reactor", "reactor_agitated", reactor(1, 0.3, 1), 1),
            E("Crystalliser", "reactor", "reactor_agitated", reactor(3, 0.2, 0), 2),
            E("Evaporator heater", "heat_exchanger", "hx_fixed_head", hx(15), 2),
            E("Centrifuge", "filter", None, none, 3),
            E("Rotary dryer", "kiln", None, none, 4),
            E("Product screens", "screen", "vibrating_screen", solids("area", 0.4, "m²", 2), 5),
            E("Scrubber", "column", "column_trayed", column(0.3, 6, 0.6, 0), 4),
            E("Bagging line", "packaging", None, none, 5),
        ]),
    "co2_recovery": dict(
        name="CO₂ recovery and liquefaction", rho=1.03, bulk=1.0, solid=False,
        keywords=["carbon dioxide", "co2", "dry ice", "liquid co2"],
        steps=["Gas intake & scrubbing", "Absorption", "Stripping", "Compression & drying", "Liquefaction", "Storage"],
        equipment=[
            E("Feed gas scrubber", "column", "column_trayed", column(0.5, 8, 0.6, 0.5), 0),
            E("CO₂ absorber", "column", "column_trayed", column(0.6, 20, 0.6, 0.5), 1),
            E("Solvent stripper", "column", "column_trayed", column(0.5, 20, 0.6, 1), 2),
            E("Reboiler", "heat_exchanger", "hx_kettle", hx(20), 2),
            E("CO₂ compressor", "compressor", "compressor_reciprocating", power(120, lo=100), 3),
            E("Dryer vessels", "vessel_vertical", "vessel_vertical", vessel(10, 3, 20), 3, 2),
            E("Liquefier (condenser)", "heat_exchanger", "hx_fixed_head", hx(15), 4),
            E("Liquid CO₂ storage tanks", "vessel_horizontal", "vessel_horizontal",
              fixed("typical 50 m³ insulated tank", diameter=3.0, length=8.0, pressure=22.0), 5, 2),
        ]),
    "hydrogen_peroxide": dict(
        name="Hydrogen peroxide (anthraquinone process)", rho=1.2, bulk=1.0, solid=False,
        keywords=["hydrogen peroxide", "h2o2"],
        steps=["Hydrogen supply", "Hydrogenation", "Oxidation", "Extraction", "Concentration", "Storage"],
        equipment=[
            E("Hydrogenator", "reactor", "reactor_agitated", reactor(0.5, 0.3, 3), 1),
            E("Oxidiser column", "column", "column_trayed", column(0.6, 15, 0.6, 3), 2),
            E("Extraction column", "column", "column_trayed", column(0.5, 30, 0.6, 1), 3),
            E("Working-solution heat exchanger", "heat_exchanger", "hx_fixed_head", hx(20), 2),
            E("Concentration column", "column", "column_trayed", column(0.4, 25, 0.6, 0), 4),
            E("Product pumps", "pump", "pump_centrifugal", pump(1.2, 30), 5, 2),
            E("Product storage (passivated)", "tank", "mix_tank", tank(0.3), 5, 2),
            E("Hydrogen supply (electrolyser or purchase)", "electrolyser", None, none, 0),
        ]),
    # Pesticide and other dry formulations (CropLife codes WDG/WG, WP, DF, SG...). Route drafted: wet bead
    # milling of a ~55 % solids slurry + spray granulation; an extrusion route also exists (less drying).
    "agro_dry_formulation": dict(
        name="Dry formulation: water-dispersible granules / wettable powders (pesticides, sulfur)", rho=1.1,
        bulk=0.6, solid=True,
        keywords=["wdg", "water dispersible granules", "water-dispersible granules", "dispersible granule",
                  "wettable powder", "wettable sulfur", "wettable sulphur", "dry flowable", "fungicide",
                  "insecticide", "herbicide", "pesticide", "acaricide", "agrochemical", "crop protection"],
        steps=["Raw material receiving & dosing", "Slurry premixing", "Wet milling (bead mills)",
               "Spray granulation / drying", "Screening", "Packing & storage"],
        utilities=[("Electricity", 250.0, "kWh", "Bead milling, drying fans, packing (screening estimate)"),
                   ("Water", 1.2, "m3", "Slurry water (about 0.82 t/t) + cleaning"),
                   ("Natural gas", 3.5, "MMBtu", "About 0.82 t water evaporated per t × ~4 MJ/kg")],
        equipment=[
            E("Dosing screw feeders", "conveyor", "screw_feeder", solids("flow", 1.0, "", 2), 0, 3),
            E("Slurry premix tanks", "tank", "mix_tank", slurry_tank(2, 0.55), 1, 2),
            E("Horizontal bead mills (N₂-inerted)", "crusher", None, none, 2,
              note="Main cost item: get a mill vendor quote"),
            E("Milled slurry holding tanks", "tank", "mix_tank", slurry_tank(8, 0.55), 2, 2),
            E("Spray dryer / granulator", "dryer", "spray_dryer", evap(818), 3),
            E("Drying-air heater", "furnace", "fired_heater", power(910, "duty", 100), 3),
            E("Bag filter, explosion venting, N₂ inerting", "filter", None, none, 3),
            E("Product screens", "screen", "vibrating_screen", solids("area", 2.4, "m²", 1), 4, 2),
            E("Bagging line", "packaging", None, none, 5),
        ]),
    # Liquid pesticide formulations (SC, EC, SL, EW, OD...): dissolving / emulsifying, wet milling for SC.
    "agro_liquid_formulation": dict(
        name="Liquid formulation: SC / EC / SL concentrates (pesticides)", rho=1.05, bulk=1.0, solid=False,
        keywords=["emulsifiable concentrate", "suspension concentrate", "soluble concentrate", "soluble liquid",
                  "oil dispersion", "suspo-emulsion", "micro-emulsion", "capsule suspension"],
        steps=["Raw material receiving & storage", "Dissolving / premixing", "Wet milling (SC only)",
               "Emulsifying & blending", "Filtration & QC", "Filling & packing"],
        utilities=[("Electricity", 60.0, "kWh", "Mixing, milling, filling (screening estimate)"),
                   ("Water", 0.6, "m3", "Process and cleaning water")],
        equipment=[
            E("Solvent / active ingredient tanks", "tank", "tank_cone_roof", tank(10, "raw materials"), 0, 2),
            E("Transfer pumps", "pump", "pump_centrifugal", pump(1.2, 25), 0, 3),
            E("Premix / dissolving vessels", "reactor", "reactor_agitated", reactor(2, 0.5, 0), 1, 2),
            E("Bead mill (suspension concentrates)", "crusher", None, none, 2),
            E("Blending vessels", "reactor", "reactor_agitated", reactor(2, 0.4, 0), 3, 2),
            E("Cartridge filters", "filter", None, none, 4),
            E("Finished product tanks", "tank", "mix_tank", tank(0.5), 4, 2),
            E("Filling & packing line (bottles, drums)", "packaging", None, none, 5),
        ]),
    "generic_fluid": dict(
        name="Generic liquid / gas chemical process", rho=1.0, bulk=1.0, solid=False, keywords=[],
        steps=["Raw material receiving", "Preparation", "Reaction", "Separation", "Purification", "Storage"],
        equipment=[
            E("Feed storage tank", "tank", "tank_cone_roof", tank(10, "feed"), 0),
            E("Feed pump", "pump", "pump_centrifugal", pump(1.2, 40), 0),
            E("Feed preheater", "heat_exchanger", "hx_fixed_head", hx(15), 1),
            E("Main reactor", "reactor", "reactor_agitated", reactor(2, 0.3, 5), 2),
            E("Flash / separator drum", "vessel_vertical", "vessel_vertical", vessel(10, 3, 5), 3),
            E("Purification column", "column", "column_trayed", column(0.45, 30), 4),
            E("Product cooler", "heat_exchanger", "hx_fixed_head", hx(10), 4),
            E("Product storage tank", "tank", "tank_cone_roof", tank(10), 5),
        ]),
    "generic_solid": dict(
        name="Generic solids process", rho=1.0, bulk=1.0, solid=True, keywords=[],
        steps=["Raw material receiving", "Size reduction", "Processing", "Drying / finishing", "Screening",
               "Storage & packing"],
        equipment=[
            E("Feed belt conveyor", "conveyor", "belt_conveyor", solids("flow", 1.1, "", 5), 0),
            E("Crusher / mill", "crusher", "hammer_mill", solids("throughput", 1.1, "t/h", 2), 1),
            E("Main processing unit", "other", None, none, 2),
            E("Dryer", "kiln", None, none, 3),
            E("Vibrating screen", "screen", "vibrating_screen", solids("area", 0.4, "m²", 2), 4),
            E("Product silos", "silo", None, none, 5),
            E("Packing line", "packaging", None, none, 5),
        ]),
}

# built-in Quick Start templates -> family
TEMPLATE_FAMILY = {"ammonia": "ammonia", "green_ammonia": "green_ammonia", "sulphuric_acid": "sulfuric_acid", "hydrogen": "hydrogen",
                   "caustic_soda": "chlor_alkali", "quicklime": "lime_calcination", "hydrated_lime": "lime_hydration", "bottled_water": "bottling",
                   "calcium_carbonate_marble": "pcc_marble", "methanol": "syngas_methanol", "urea": "urea", "hdpe_pipe": "polymer_processing",
                   "air_separation": "air_separation"}

_SOLID_HINTS = ["powder", "granul", "pellet", "mineral", "cement", "crush", "bag", "solid", "flake", "brick", "block"]


def _text(*parts) -> str:
    return " ".join(p for p in parts if p).lower()


def recognize(product: str = "", industry: str = "", technology: str = "", description: str = "") -> dict:
    """Return {family, name, how, matched, score, alternatives, form} for the described process.

    Order of evidence: a built-in template; then keywords (product name 2, technology/description 1,
    industry 0.5); a formulation code in the product name (WDG, WP, SC, EC...) adds 3 to the matching
    formulation family. The product's physical form (``forms.product_form``) then removes families of the
    wrong phase when they rest only on the industry name, so an industry word cannot turn a granule plant
    into a liquid one (a family named in the product text stays: milk powder is still dairy). A match that
    rests only on the industry name is reported as weak."""
    from ofa.knowledge.forms import product_form
    from ofa.knowledge.processes import find_template
    form = product_form(product, technology, description)
    tid, _ = find_template(product, industry)
    if tid in TEMPLATE_FAMILY:
        fid = TEMPLATE_FAMILY[tid]
        return dict(family=fid, name=FAMILIES[fid]["name"], how=f"built-in template '{tid}'", matched=[product],
                    score=10.0, alternatives=[], form=form)
    prod = _text(product)
    detail = _text(technology, description)
    ind = _text(industry)

    def hit(k, t):
        return re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?:s|es)?(?![a-z0-9])", t) is not None
    scores = []
    for fid, F in FAMILIES.items():
        hits = [k for k in F["keywords"] if hit(k, prod) or hit(k, detail) or hit(k, ind)]
        s = sum((2.0 if hit(k, prod) else 1.0 if hit(k, detail) else 0.5) + 0.15 * len(k.split()) for k in hits)
        strong = any(hit(k, prod) or hit(k, detail) for k in hits)
        if form["code"] and fid == ("agro_dry_formulation" if form["phase"] == "solid" else "agro_liquid_formulation"):
            s, strong = s + 3.0, True
            hits = [form["code"]] + hits
        if not hits:
            continue
        scores.append((s, fid, hits, strong))
    if form["phase"]:
        want = form["phase"] == "solid"
        # a family named in the product or technology text keeps its place (milk powder is still a dairy
        # process); one found only through the industry name, or beaten by a formulation code, does not
        def keep(x):
            return bool(FAMILIES[x[1]].get("solid")) == want or (x[3] and not form["code"])
        dropped = [x[1] for x in scores if not keep(x)]
        scores = [x for x in scores if keep(x)]
    else:
        dropped = []
    scores.sort(key=lambda x: -x[0])
    form_note = f"; product form: {form['phase']} ({', '.join(form['evidence'])})" if form["phase"] else ""
    if scores:
        s, fid, hits, strong = scores[0]
        how = "keyword match" if strong else "industry name only (weak match: check it)"
        return dict(family=fid, name=FAMILIES[fid]["name"], how=how + form_note, matched=hits, score=round(s, 2),
                    alternatives=[f for _, f, _, _ in scores[1:4]], form=form)
    text = _text(product, industry, technology, description)
    if form["phase"]:
        fid = "generic_solid" if form["phase"] == "solid" else "generic_fluid"
    else:
        fid = "generic_solid" if any(h in text for h in _SOLID_HINTS) else "generic_fluid"
    how = "no keyword matched: generic fallback" + form_note
    if dropped:
        how += f" (keyword families of the wrong phase set aside: {', '.join(FAMILIES[f]['name'] for f in dropped[:2])})"
    return dict(family=fid, name=FAMILIES[fid]["name"], how=how, matched=[], score=0.0,
                alternatives=[], form=form)


def product_rate_tph(capacity_t_per_year: float, hours_per_day: float = 24, days_per_year: float = 330) -> float:
    hours = max(hours_per_day * days_per_year, 1.0)
    return max(capacity_t_per_year / hours, 0.01)


def draft_equipment(family: str, tph: float) -> list[dict]:
    """Typed equipment list for a family at a product rate (t/h). Each item:
    {name, kind, correlation, params, quantity, step, size_basis, size_rule, note, include, quote_usd}.
    If a size is above a correlation's valid range, the duty is split over parallel units."""
    from ofa.costing.correlations import estimate
    F = FAMILIES[family]
    ctx = {"tph": tph, "rho": F["rho"], "bulk": F["bulk"]}
    out = []
    for e in F["equipment"]:
        params, rule = e["size"](ctx)
        qty = e["quantity"]
        if e["correlation"]:
            c = CORRELATIONS[e["correlation"]]
            est = estimate(e["correlation"], params)
            hi = c.size_range[1] if c.size_range else None
            if hi and est.size_value > hi:
                # large storage tanks: at most 4 in parallel, beyond that the range warning stays visible
                n = min(math.ceil(est.size_value / (0.95 * hi)), 4 if e["kind"] in ("tank", "sphere") else 8)
                k = c.params[0][0]
                params = dict(params, **{k: round(params[k] / n, 2)})
                qty *= n
                rule += f"; split into {n} parallel units to stay inside the correlation range"
        out.append(dict(name=e["name"], kind=e["kind"], correlation=e["correlation"], params=params, quantity=qty,
                        step=e["step"], size_basis=SIZE_DRAFT if e["correlation"] else "",
                        size_rule=rule, note=e["note"], include=True, quote_usd=None))
    return out


def design_for(p) -> dict:
    """Equipment design for a project: the stored one, or a fresh draft from the recognised family."""
    if getattr(p, "equipment_design", None) and p.equipment_design.get("items"):
        return p.equipment_design
    return new_design(p)


def annual_tonnes(p) -> float:
    """Nameplate production in t/yr from the project's capacity and unit (any rate unit the tool accepts)."""
    from ofa.units import OperatingSchedule, rate_to_annual
    s = p.spec
    if not s.capacity_value:
        return 0.0
    annual, base = rate_to_annual(s.capacity_value, s.capacity_unit or "t/year",
                                  OperatingSchedule(s.hours_per_day, s.days_per_year))
    if base == "t":
        return annual
    if base == "m3":
        return annual * (s.density_kg_m3 or 1000.0) / 1000.0
    if base == "unit":
        # count units: 0.5 kg per unit (a 0.5 L bottle of water) as a sizing basis, stated on the page
        return annual * 0.0005
    return annual


def new_design(p, family: Optional[str] = None) -> dict:
    rec = recognize(p.meta.product, p.meta.industry, p.meta.technology, p.meta.description)
    fam = family or rec["family"]
    tph = product_rate_tph(annual_tonnes(p), p.spec.hours_per_day, p.spec.days_per_year)
    return dict(family=fam, recognition=rec, tph=round(tph, 3), items=draft_equipment(fam, tph))


# ---------------------------------------------------------------------------------------------- optional Claude
CLAUDE_SCHEMA = """Return JSON only: {"family_name": str, "items": [{"name": str, "kind": one of %s,
"correlation": one of %s or null, "params": {size inputs in the SI units listed for that correlation},
"quantity": int, "step": int 0-5, "size_rule": "one sentence: how you sized it"}]}. 6-14 items.
Use null correlation for equipment that is not in the list (it will need a quotation). Do NOT give costs."""


def correlation_menu() -> str:
    return "; ".join(f"{c.id}({', '.join(f'{k} [{u}]' for k, _, u, _ in c.params)})" for c in CORRELATIONS.values())


def validate_items(raw: list) -> list[dict]:
    """Keep only well-formed items; correlations must exist and sizes must be positive numbers."""
    out = []
    for it in raw[:20]:
        try:
            name = str(it["name"])[:80]
            kind = it.get("kind") if it.get("kind") in SHAPES else "other"
            cid = it.get("correlation")
            params = {}
            if cid:
                if cid not in CORRELATIONS:
                    cid = None
                else:
                    for k, _, _, default in CORRELATIONS[cid].params:
                        v = float((it.get("params") or {}).get(k, default))
                        if not math.isfinite(v) or v < 0 or (v == 0 and k not in ("pressure", "agitator_kw", "trays")):
                            raise ValueError(k)
                        params[k] = v
                    kind = kind if kind != "other" else CORRELATIONS[cid].kind
            out.append(dict(name=name, kind=kind, correlation=cid, params=params,
                            quantity=int(_clamp(int(it.get("quantity", 1)), 1, 50)),
                            step=int(_clamp(int(it.get("step", 0)), 0, 5)),
                            size_basis=CLAUDE_SIZE_DRAFT if cid else "", size_rule=str(it.get("size_rule", ""))[:200],
                            note="", include=True, quote_usd=None))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def claude_equipment(description: str, tph: float, api_key: Optional[str] = None, model: Optional[str] = None,
                     client=None) -> list[dict]:
    """Ask Claude for a main-equipment list. Only the process text and rate are sent (no names or e-mails)."""
    from ofa.ai.assistant import configured_key, configured_model
    if client is None:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key or configured_key())
    prompt = (f"Process: {description}\nProduct rate: {tph:.2f} t/h\nCorrelations: {correlation_menu()}\n\n"
              + CLAUDE_SCHEMA % (SHAPES, list(CORRELATIONS)))
    resp = client.messages.create(
        model=model or configured_model(), max_tokens=4000,
        system="You are a process engineer listing the main equipment of a plant for a screening cost estimate. "
               "Size items realistically for the rate given. Output JSON only.",
        messages=[{"role": "user", "content": prompt}])
    if getattr(resp, "stop_reason", None) == "refusal":
        raise ValueError("The AI service declined the request")
    text = "".join(getattr(b, "text", "") for b in resp.content)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in the AI answer")
    items = validate_items(json.loads(m.group(0)).get("items", []))
    if not items:
        raise ValueError("the AI answer had no usable equipment items")
    return items


# Fuel each family needs per tonne of product, MMBtu (1 MMBtu = 1.055 GJ). Screening figures of usual plants, shown as
# "AI draft - unverified": without them a kiln, dryer or boiler would be drafted with no fuel cost at all.
FAMILY_HEAT = {
    "cement": (3.0, "Clinker kiln, about 3.4 GJ per t of clinker at 0.93 t clinker per t"),
    "glass": (5.7, "Melting furnace and annealing, about 6 GJ/t"),
    "ceramics": (4.7, "Spray drying and kiln firing, about 5 GJ/t"),
    "metals": (1.1, "Reheating furnace, about 1.2 GJ/t; melting is electric"),
    "lime_calcination": (4.0, "Kiln fuel, about 4.2 GJ/t"),
    "pcc_marble": (5.9, "Calcination and drying"),
    "food_processing": (2.0, "Steam for heat treatment and evaporation; spray-dried powders need several times more"),
    "pharma_solid": (0.6, "Hot air for granule drying, about 0.15 t water per t"),
    "sterile_liquids": (1.3, "Steam for water for injection and sterilisation, about 0.5 t steam per t"),
    "fertilizer_granulation": (0.4, "Rotary dryer"),
    "ammonium_sulphate": (1.0, "Steam for evaporation and product drying"),
    "co2_recovery": (4.1, "Solvent reboiler, about 3.7 GJ per t CO₂ at 85 % boiler efficiency"),
    "hydrogen_peroxide": (2.0, "Steam for concentrating the product"),
    "textiles": (4.7, "Hot washing and stenter drying, about 5 GJ/t"),
    "paper_packaging": (5.7, "Steam for drying the paper web, about 6 GJ/t"),
    "fermentation": (6.0, "Steam for distillation and dehydration"),
    "biodiesel": (1.5, "Steam for methanol recovery and drying"),
    "refining_distillation": (2.0, "Charge heater and reboiler duty"),
    "chlor_alkali": (2.0, "Caustic concentration"),
    "urea": (3.0, "Process steam"),
    "syngas_methanol": (30.0, "Feed and fuel of the reformer"),
    "ammonia": (30.0, "Feed and fuel of the reformer"),
}
# products recognised in a family without heat demand, but that do need it
PRODUCT_HEAT = {"gypsum board": (3.0, "Gypsum calcining and board drying"), "plasterboard": (3.0, "Gypsum calcining and board drying"),
                "plaster": (1.0, "Gypsum calcining")}


def heat_demand(family: str, product: str) -> tuple[float, str] | None:
    """(MMBtu per t of product, note) for a product without a template, or None when no heat is known to be needed."""
    low = (product or "").lower()
    return next((v for k, v in PRODUCT_HEAT.items() if k in low), None) or FAMILY_HEAT.get(family)
