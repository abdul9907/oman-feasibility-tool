"""Environmental screening for a project: annual emissions and waste, comparison with Oman limits, and
corrective measures whenever a limit is exceeded.

How the check works (screening level, explained on the page):
1. The inventory is computed from the project's own inputs: CO₂ from the natural gas or LPG it burns (IPCC
   default factors), CO₂ from purchased electricity (0.386 t/MWh, the 2024 generation figure published by Oman's
   power procurement company, unless you enter your own), and the process emissions and wastes of the process template (stoichiometric or
   drafted, as labelled there).
2. The applicable MD 118/2004 categories are chosen from the process family and fuel use.
3. For each pollutant the stack concentration is compared with the limit. Until you enter your design value
   (vendor guarantee after abatement), a typical *uncontrolled* concentration is used: an AI draft, unverified,
   meant only to show whether abatement is needed and how much removal it must achieve.
4. Exceedances get corrective measures, and the same check is repeated with the typical removal of the proposed
   equipment, to show whether one stage would be enough.
5. The permit route comes from the activity lists of MD 48/2017 or, inside a free zone or special economic zone,
   OPAZ Decision 17/2021. If the activity was not found in the lists, the tool says so.
6. The impact register scores each aspect (likelihood 1-5 × severity 1-5) before and after mitigation. The scores
   follow the rules printed next to them; they are a screening judgement, not an EIA.
"""
from __future__ import annotations

from typing import Optional

from ..data.apply import unit_factor
from ..units import OperatingSchedule, rate_to_annual
from .regulations import (AIR_LIMITS, GRID_TCO2_PER_MWH, MARINE_LIMITS, MD48_CATEGORY, OPAZ_FIRST, OPAZ_ZONES,
                          SOURCES, STACK_MIN_M)

DRAFT = "AI draft – unverified"
NG_TCO2_PER_MMBTU = 56_100 / 1e6 * 1.055056      # IPCC 2006 default 56,100 kg CO₂/TJ; 1 MMBtu = 1.055056 GJ

# typical uncontrolled stack concentrations, mg/m³: order of magnitude only (AI draft – unverified)
UNCONTROLLED = {
    ("lime", "dust_kiln"): 10_000, ("lime", "dust_slaking"): 5_000, ("lime", "co"): 2_000,
    ("lime", "dust_ancillary"): 3_000,
    ("cement", "dust_kiln"): 20_000, ("cement", "so2"): 300,
    ("fertilizer", "nh3"): 150, ("fertilizer", "dust_urea"): 300, ("fertilizer", "no2"): 200,
    ("fertilizer", "co2"): 80_000, ("fertilizer", "hc"): 20,
    ("gas_firing", "no2"): 250, ("gas_firing", "dust"): 5, ("gas_firing", "hc"): 5, ("gas_firing", "co2"): 100_000,
    ("petrochemicals", "hc"): 30, ("petrochemicals", "nox"): 250, ("petrochemicals", "co"): 100,
    ("petrochemicals", "dust"): 10, ("petrochemicals", "so2"): 5,
    ("desalination", "cl2"): 2, ("aggregates", "dust"): 3_000, ("general", "dust"): 2_000,
}

MEASURES = {
    "dust": ("Bag (fabric) filter on the dust source; or an electrostatic precipitator for hot kiln gas", 0.999),
    "co": ("Combustion control: excess-air trim, CO analyser on the kiln/burner, better fuel-air mixing", 0.9),
    "so2": ("Low-sulphur fuel or raw meal; dry lime injection or a wet scrubber", 0.95),
    "nh3": ("Acid (sulphuric) wet scrubber on vents; ammonia recovery from purge gas", 0.95),
    "no2": ("Low-NOx burners and flue-gas recirculation; SCR if a larger cut is needed", 0.9),
    "nox": ("Low-NOx burners and flue-gas recirculation; SCR if a larger cut is needed", 0.9),
    "hc": ("Leak detection and repair, closed vents to a flare or thermal oxidiser", 0.98),
    "co2": ("CO₂ cannot be filtered: improve energy efficiency, use CO₂ for urea/beverage grade, "
            "or capture; agree the CO₂ condition with the Environment Authority", 0.0),
    "cl2": ("Caustic scrubber on chlorine vents; enclosed dosing", 0.99),
}

FAMILY_CATEGORIES = {
    "lime_calcination": ["lime"], "lime_hydration": ["lime"], "cement": ["cement"],
    "urea": ["fertilizer"], "ammonia": ["fertilizer"], "green_ammonia": ["fertilizer"],
    "fertilizer_granulation": ["fertilizer"], "ammonium_sulphate": ["fertilizer"],
    "syngas_methanol": ["petrochemicals"], "refining_distillation": ["petrochemicals"],
    "biodiesel": ["petrochemicals"], "minerals": ["aggregates"], "concrete": ["aggregates"],
}
# rows of a category that apply to a family (others are left out: e.g. no kiln in a hydration plant)
FAMILY_ROWS = {"lime_hydration": {"dust_slaking", "dust_ancillary"},
               "lime_calcination": {"dust_kiln", "co", "dust_ancillary"},
               "urea": {"nh3", "dust_urea"}, "fertilizer_granulation": {"nh3", "dust_urea"},
               "ammonium_sulphate": {"nh3", "dust_urea"}, "green_ammonia": {"nh3"},
               "ammonia": {"nh3", "no2", "co2", "hc"}}
CO2_NOTE = ("Printed as 5 g/m³ in the translation. Any flue gas (about 8-10 % CO₂) is far above it, "
            "so this looks like a unit or translation issue: confirm the CO₂ condition with the Environment Authority.")
SOLID_FAMILIES = {"glass", "ceramics", "metals", "pharma_solid", "polymer_processing", "minerals", "concrete",
                  "fertilizer_granulation", "paper_packaging", "food_processing"}


def _key(k: str) -> str:
    return "dust" if k.startswith("dust") else k


def family_of(p) -> str:
    """The group of similar plants the project belongs to (keys of the tables above)."""
    from ..knowledge.equipment import group_of
    fam = (getattr(p, "equipment_design", None) or {}).get("family") or (p.process or {}).get("family")
    if fam:
        return group_of(fam)
    from ..knowledge.equipment import recognize
    return recognize(p.meta.product, p.meta.industry, p.meta.technology, p.meta.description)["group"]


def actual_output(p) -> tuple[float, str]:
    try:
        annual, base = rate_to_annual(p.spec.capacity_value or 0, p.spec.capacity_unit,
                                      OperatingSchedule(p.spec.hours_per_day, p.spec.days_per_year))
    except Exception:  # noqa: BLE001
        return 0.0, "t"
    return annual * p.spec.utilization, base


GRID_ITEM = "CO₂ from purchased electricity (indirect, scope 2)"


def _template(p):
    from ..knowledge.processes import get_template
    return get_template((p.process or {}).get("template") or "")


def _fuel_label(p, label: str) -> str:
    """MD 118/2004 names natural gas; an LPG plant is checked against the same rows, so name its own fuel."""
    if any(m.category == "LPG" for m in p.opex.materials):
        return label.replace("natural gas", "LPG (limits of gas firing)" if label.startswith("Firing") else "LPG-fired")
    return label


def _annual_use(p, category: str) -> float:
    """Annual use of a utility at steady output, in its tariff unit (kWh, MMBtu, t of LPG, m³)."""
    out, _ = actual_output(p)
    return sum((m.specific_consumption * out + m.fixed_annual_consumption) * (unit_factor(category, m.unit) or 0.0)
               for m in p.opex.materials if m.category == category)


def annual_kwh(p) -> float:
    return _annual_use(p, "Electricity")


def fuel_co2(p) -> list[dict]:
    """CO₂ from burning natural gas and LPG, IPCC 2006 default factors."""
    from ..data.lpg import LPG_TCO2_PER_T, MMBTU_PER_T
    out, _ = actual_output(p)
    T, rows = _template(p), []
    gas = _annual_use(p, "Natural gas")
    if gas > 0:
        co2, note = gas * NG_TCO2_PER_MMBTU, "All gas carbon assumed burnt to CO₂ (IPCC 2006 default 56,100 kg/TJ)"
        if T and T.get("carbon_in_product"):
            co2 -= T["carbon_in_product"] * out
            note += f"; minus {T['carbon_in_product']} t CO₂-equivalent carbon bound in each t of product"
        rows.append(dict(item="CO₂ from natural gas", kind="ghg", amount=max(co2, 0.0), unit="t/yr", scope=1,
                         basis="IPCC 2006 default factor", note=note, fuel="Natural gas", mmbtu=gas))
    lpg = _annual_use(p, "LPG")
    if lpg > 0:
        co2, bound = lpg * LPG_TCO2_PER_T, ""
        if T and T.get("carbon_in_product") and gas <= 0:
            co2 -= T["carbon_in_product"] * out
            bound = f"; minus {T['carbon_in_product']} t CO₂-equivalent carbon bound in each t of product"
        rows.append(dict(item="CO₂ from LPG", kind="ghg", amount=max(co2, 0.0), unit="t/yr", scope=1,
                         basis="IPCC 2006 default factor", fuel="LPG", mmbtu=lpg * MMBTU_PER_T,
                         note=f"{lpg:,.0f} t LPG/yr × 47.3 GJ/t × 63.1 kg CO₂/GJ" + bound))
    return rows


def inventory(p, settings: Optional[dict] = None) -> list[dict]:
    """Annual emissions and wastes: [{item, kind (air/ghg/water/solid), amount, unit, basis, note}]."""
    st = settings if settings is not None else (getattr(p, "environment", None) or {})
    out_qty, base = actual_output(p)
    rows = fuel_co2(p)
    burnt = sum(r["mmbtu"] for r in rows)
    T = _template(p)
    kwh = annual_kwh(p)
    gf = st.get("grid_factor")
    if kwh > 0:
        f = gf or GRID_TCO2_PER_MWH
        rows.append(dict(item=GRID_ITEM, kind="ghg", amount=kwh * f / 1000, unit="t/yr", scope=2,
                         basis="Your grid factor" if gf else "Official: PWP 7-Year Statement, 2024",
                         note=f"{kwh / 1000:,.0f} MWh/yr × {f:g} t CO₂/MWh"
                              + ("" if gf else " (generation only, network losses not included)")))
    if T:
        gas_fed = any(m["category"] == "Natural gas" and "feed" in m["name"].lower() for m in T["materials"])
        for e in T.get("emissions", []):
            name, val, unit, basis = e[0], e[1], e[2], (e[3] if len(e) > 3 else DRAFT)
            low = name.lower()
            if "co₂" in low and (("flue" in low and burnt > 0) or (gas_fed and burnt > 0)):
                continue        # already counted in the fuel and feed CO₂ above
            per = unit.split("/")[0]
            kind = "ghg" if "co₂" in low else ("water" if any(w in low for w in ("water", "brine", "purge"))
                                                else "air")
            rows.append(dict(item=name, kind=kind, scope=1 if kind == "ghg" else None, amount=val * out_qty, unit=f"{per}/yr",
                             basis=basis, note=f"{val} {unit} × {out_qty:,.0f} {base}/yr"))
    for w in st.get("wastes", []) or []:
        rows.append(dict(item=w.get("name", "Waste"), kind="solid", amount=w.get("amount"), unit=w.get("unit", "t/yr"),
                         basis="User", note=w.get("note", "")))
    return rows


def categories(p) -> list[str]:
    fam = family_of(p)
    cats = list(FAMILY_CATEGORIES.get(fam, []))
    if any(m.category in ("Natural gas", "LPG") for m in p.opex.materials) and "gas_firing" not in cats:
        cats.append("gas_firing")
    if fam in SOLID_FAMILIES and not any(c in cats for c in ("lime", "cement", "aggregates")):
        cats.append("general")
    if not cats:
        cats.append("general")
    return cats


def air_check(p, design: Optional[dict] = None) -> list[dict]:
    """Rows: category, pollutant, limit, value used, basis, status, required removal, measure."""
    design = design if design is not None else (getattr(p, "environment", None) or {}).get("design", {})
    rows = []
    fam = family_of(p)
    for cat in categories(p):
        for key, label, limit, note in AIR_LIMITS[cat]["rows"]:
            if cat in ("lime", "fertilizer") and fam in FAMILY_ROWS and key not in FAMILY_ROWS[fam]:
                continue
            k = f"{cat}.{key}"
            user = design.get(k)
            if user is not None:
                val, basis = float(user), "Your design value (after abatement)"
            else:
                val, basis = UNCONTROLLED.get((cat, key)), f"Typical uncontrolled ({DRAFT})"
            if val is None:
                status = "Not assessed"
            else:
                status = "Exceeds limit" if val > limit else "Within limit"
            if key == "co2" and status == "Exceeds limit":
                status, note = "Confirm with authority", CO2_NOTE
            need = max(0.0, 1 - limit / val) if (val and val > limit) else 0.0
            meas, typical = MEASURES.get(_key(key), ("Discuss abatement with the vendor", 0.0))
            if status == "Exceeds limit" and typical and need > typical:
                meas += f" (needs {need:.1%} removal: more than one stage may be needed)"
            after = val * (1 - typical) if (val is not None and status == "Exceeds limit") else None
            rows.append(dict(value_after=after, after_status="" if after is None else
                             ("Within limit" if after <= limit else "Still above: second stage needed"),
                             typical_removal=typical, key=k, category=_fuel_label(p, AIR_LIMITS[cat]["label"]), pollutant=label, limit_mg_m3=limit,
                             value_mg_m3=val, basis=basis, status=status, removal_needed=need,
                             measure=meas if status != "Within limit" else "", note=note,
                             source="MD 118/2004 Annex"))
    return rows


def stack_check(p, settings: Optional[dict] = None) -> Optional[dict]:
    st = settings if settings is not None else (getattr(p, "environment", None) or {})
    kind = st.get("stack_type")
    if not kind:
        fam = family_of(p)
        kind = ("cement_kiln" if fam == "cement" else "ceramic_kiln" if fam == "ceramics" else
                "boiler_gas" if any(m.category in ("Natural gas", "LPG") for m in p.opex.materials) else "other")
    label, minimum = STACK_MIN_M[kind]
    label = _fuel_label(p, label)
    if minimum is None:
        minimum = 2.5 * float(st.get("building_height_m") or 10.0)
        label += f" ({st.get('building_height_m') or 10.0:g} m building)"
    h = st.get("stack_height_m")
    status = "Not assessed" if h is None else ("Within limit" if float(h) >= minimum else "Exceeds limit")
    return dict(type=kind, label=label, minimum_m=minimum, height_m=h, status=status,
                measure=(f"Raise the stack to at least {minimum:.1f} m" if status == "Exceeds limit" else ""),
                source="MD 118/2004 Annex (minimum stack heights)")


def marine_check(values: dict) -> list[dict]:
    rows = []
    for key, label, lim, rng, unit in MARINE_LIMITS:
        v = values.get(key)
        if v is None:
            status = "Not assessed"
        elif rng:
            status = "Within limit" if rng[0] <= float(v) <= rng[1] else "Exceeds limit"
        else:
            status = "Within limit" if float(v) <= lim else "Exceeds limit"
        limit_txt = f"{rng[0]:g}–{rng[1]:g}" if rng else f"≤ {lim:g}"
        meas = ""
        if status == "Exceeds limit":
            meas = {"ph": "Neutralisation tank with pH control", "dt": "Cooling before discharge or a longer outfall "
                    "for mixing", "oil": "API/CPI oil separator, then dissolved-air flotation",
                    "tss": "Clarifier or filtration", "bod5": "Biological treatment", "cod": "Biological or "
                    "advanced oxidation treatment", "nh3n": "Air stripping or nitrification",
                    "tn": "Nitrification-denitrification", "no3n": "Denitrification", "tp": "Chemical precipitation",
                    "fc": "Disinfection"}.get(key, "Chemical precipitation / ion exchange for metals")
        rows.append(dict(key=key, parameter=label, limit=limit_txt, unit=unit, value=v, status=status,
                         measure=meas, source="MD 159/2005 Annex 1"))
    return rows


def summary(p) -> dict:
    st = getattr(p, "environment", None) or {}
    air = air_check(p)
    stack = stack_check(p)
    marine = marine_check(st.get("effluent", {})) if st.get("discharge_to_sea") else []
    inv = inventory(p)
    exceed = [r for r in air + marine if r["status"] == "Exceeds limit"] + \
             ([stack] if stack and stack["status"] == "Exceeds limit" else [])
    ghg = [r for r in inv if r["kind"] == "ghg" and "co₂" in r["item"].lower()]
    co2 = sum(r["amount"] or 0 for r in ghg)
    direct = sum(r["amount"] or 0 for r in ghg if r.get("scope") == 1)
    out, base = actual_output(p)
    return dict(inventory=inv, air=air, stack=stack, marine=marine, exceedances=exceed, co2_t_yr=co2, co2_direct=direct,
                co2_indirect=co2 - direct, co2_per_unit=co2 / out if out else None, base_unit=base,
                water_m3=_annual_use(p, "Water"), gaps=gaps(p), permit=permit_route(p),
                sources=SOURCES, categories=categories(p))


# --------------------------------------------------------------------------- what the screening does not know
def gaps(p) -> list[str]:
    """What is missing for this project, so that an empty line is never read as 'no emission'."""
    st, out = getattr(p, "environment", None) or {}, []
    if _template(p) is None:
        out.append(f"Process emissions of '{p.meta.product or 'this product'}' are not in the knowledge base. Only "
                   "fuel and electricity are counted: add the process emissions and wastes from your process data.")
    elif not (_template(p).get("emissions") or p.revenue.byproducts):
        out.append(f"The library lists no process emission or waste for '{p.meta.product}' beyond fuel and electricity. That means none "
                   "was recorded for this screening, not that there is none: check solvent vapour, dust, washings and rejects.")
    if not st.get("design"):
        out.append("No design values for stack concentrations: the air check uses typical uncontrolled values.")
    if st.get("stack_height_m") is None:
        out.append("Stack height not entered.")
    if not st.get("wastes"):
        out.append("No solid or hazardous waste quantities entered.")
    if not st.get("discharge_to_sea") and _annual_use(p, "Water") > 0:
        out.append("Wastewater route not stated: confirm whether it goes to a sewer, the zone network or the sea.")
    return out


def permit_route(p) -> dict:
    """Environmental permit category and what must be submitted, from the published activity lists."""
    fam, lid = family_of(p), p.spec.location_id
    if lid in OPAZ_ZONES:
        first = fam in OPAZ_FIRST
        return dict(authority="OPAZ / the zone's environment department", source="OPAZ17_2021",
                    category="First category" if first else "To be classified by the zone",
                    basis="Listed: chemical and petrochemical industries" if first else
                    "The activity was not found in Appendix 1 (first category). 'Heavy industries' are also listed "
                    "there, so ask the zone how it classes this plant.",
                    submit="Environmental and social impact assessment (ESIA), approved before the permit is issued"
                    if first else "An environmental management plan (second category) or general conditions (third), "
                    "unless the zone asks for an ESIA", eia=True if first else None)
    hit = MD48_CATEGORY.get(fam)
    if not hit:
        return dict(authority="Environment Authority", source="MD48_2017", category="Not determined", eia=None,
                    basis="The activity was not matched to the lists in MD 48/2017 Annex 1.",
                    submit="Ask the Environment Authority for the category before budgeting the studies")
    cat, text = hit
    return dict(authority="Environment Authority", source="MD48_2017", category=f"Category {cat}",
                basis=f"Closest listed activity: '{text}' (MD 48/2017, Annex 1)", eia=cat == "A",
                submit="Application form and an EIA study by an approved environmental consultancy" if cat == "A" else
                "Application form without an EIA study, because the site is in an industrial city")


# --------------------------------------------------------------------------- impact register
def _band(score: int) -> str:
    return "High" if score >= 15 else "Medium" if score >= 8 else "Low"


def _step(x: float, cuts: tuple) -> int:
    """1 + number of thresholds passed."""
    return 1 + sum(x >= c for c in cuts)


def impact_register(p, summ: Optional[dict] = None) -> list[dict]:
    """Aspects of construction and operation with likelihood × severity before and after mitigation."""
    s = summ or summary(p)
    st = getattr(p, "environment", None) or {}
    fam = family_of(p)
    rows = []

    def add(phase, aspect, like, sev, like2, sev2, rule, mitigation, monitor):
        rows.append(dict(phase=phase, aspect=aspect, likelihood=like, severity=sev, score=like * sev,
                         band=_band(like * sev), mitigation=mitigation, monitoring=monitor, rule=rule,
                         residual=like2 * sev2, residual_band=_band(like2 * sev2)))
    over = [r for r in s["air"] if r["status"] == "Exceeds limit"]
    if over:
        worst = max(over, key=lambda r: r["value_mg_m3"] / r["limit_mg_m3"])
        ratio = worst["value_mg_m3"] / worst["limit_mg_m3"]
        fixed = all(r["after_status"] == "Within limit" for r in over)
        add("Operation", "Stack emissions to air", 5, _step(ratio, (2, 10, 50)) + 1, 2 if fixed else 3, 3,
            f"Highest value is {ratio:,.0f} × its limit ({worst['pollutant'].lower()}); severity 2 to 5 at 1, 2, 10, 50 ×",
            "; ".join(dict.fromkeys(r["measure"] for r in over)),
            "Stack sampling of each limited pollutant; continuous dust or gas analyser on the main stack")
    else:
        add("Operation", "Stack emissions to air", 2, 3, 2, 3, "All checked values are within the limits",
            "Keep abatement equipment maintained", "Periodic stack sampling")
    c = s["co2_t_yr"]
    sev = _step(c, (1_000, 10_000, 100_000, 500_000))
    add("Operation", "Greenhouse gases", 5, sev, 5, max(sev - 1, 1),
        f"{c:,.0f} t CO₂/yr; severity steps at 1,000, 10,000, 100,000 and 500,000 t/yr",
        "Heat recovery, efficient motors, renewable power purchase, lower-carbon fuel", "Monthly fuel and power use, annual CO₂ total")
    w = s["water_m3"]
    if w > 0:
        sev = _step(w, (10_000, 100_000, 1_000_000)) + 1
        add("Operation", "Fresh water use", 4, sev, 3, max(sev - 1, 1),
            f"{w:,.0f} m³/yr in a water-scarce country; severity 2 to 5 at 0, 10,000, 100,000 and 1,000,000 m³/yr",
            "Closed cooling loops, reuse of treated water, leak checks", "Monthly water balance")
    sea = bool(st.get("discharge_to_sea"))
    bad = [r for r in s["marine"] if r["status"] == "Exceeds limit"]
    if sea or any(r["kind"] == "water" for r in s["inventory"]):
        add("Operation", "Wastewater or brine", 4, 4 if (bad or sea) else 3, 2, 3,
            "Discharge to sea" + (f", {len(bad)} parameter(s) above MD 159/2005" if bad else "") if sea else
            "The process produces a liquid effluent", "Treatment before discharge; no discharge to ground or wadis",
            "Flow, pH, temperature, suspended solids, oil")
    dusty = fam in SOLID_FAMILIES or fam.startswith("lime") or fam in ("cement", "pcc_marble")
    if dusty:
        add("Operation", "Fugitive dust (stockpiles, transfer, roads)", 4, 3, 2, 2, "Solids are handled",
            "Covered conveyors, enclosed stores, water sprays, paved roads", "Fence-line PM10")
    add("Operation", "Noise", 3, 3, 2, 2, "Rotating machinery; same score for every plant until a noise survey is made",
        "Enclosures and silencers; hearing protection", "Noise at the fence and at work stations")
    add("Operation", "Solid and hazardous waste", 3, 3, 2, 3, "Used oil, filters, off-specification product, packaging",
        "Segregate at source; licensed carrier and disposal site", "Waste register with transfer notes")
    haz = {"ammonia": "ammonia", "green_ammonia": "ammonia and hydrogen", "hydrogen": "hydrogen", "chlor_alkali": "chlorine",
           "sulfuric_acid": "SO₂/SO₃ and acid", "syngas_methanol": "syngas and methanol", "urea": "ammonia",
           "refining_distillation": "flammable liquids", "biodiesel": "methanol",
           "hydrogen_peroxide": "concentrated peroxide", "agro_dry_formulation": "pesticide and combustible dust",
           "agro_liquid_formulation": "pesticides and solvents"}.get(fam)
    names = ([haz] if haz else []) + (["stored LPG"] if any(m.category == "LPG" for m in p.opex.materials) else [])
    if names:
        add("Operation", f"Accidental release or fire: {', '.join(names)}", 3, 5, 1, 5, "Hazardous inventory on site",
            "Safety distances, gas and fire detection, bunds or deluge, emergency plan with civil defence",
            "Detector tests, drills, inspection of pressure vessels")
    add("Construction", "Dust, noise and traffic during construction", 4, 2, 3, 2, "Same score for every plant",
        "Water sprays, working hours, traffic plan", "Weekly site inspection")
    add("Construction", "Construction waste and spills", 3, 2, 2, 2, "Same score for every plant",
        "Waste skips, fuel storage on bunds", "Weekly site inspection")
    return sorted(rows, key=lambda x: (x["phase"] != "Operation", -x["score"]))


def reduction_options(p, solar_share: float = 0.3, fuel_saving: float = 0.1, summ: Optional[dict] = None) -> list[dict]:
    """Arithmetic effect of simple CO₂ options on this plant's own fuel and power use."""
    s = summ or summary(p)
    fuel = sum(r["amount"] for r in fuel_co2(p))
    rows = []
    if s["co2_indirect"] > 0:
        rows.append(dict(option=f"{solar_share:.0%} of electricity from solar or other renewable supply",
                         saving=-solar_share * s["co2_indirect"], note="Assumes no emissions from the renewable part"))
    if fuel > 0:
        rows.append(dict(option=f"{fuel_saving:.0%} less fuel (heat recovery, insulation, burner tuning)",
                         saving=-fuel_saving * fuel, note="Applied to the fuel burnt"))
    for r in rows:
        r["share"] = r["saving"] / s["co2_t_yr"] if s["co2_t_yr"] else None
    return rows
