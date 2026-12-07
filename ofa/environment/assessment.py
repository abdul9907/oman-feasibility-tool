"""Environmental screening for a project: annual emissions and waste, comparison with Oman limits, and
corrective measures whenever a limit is exceeded.

How the check works (screening level, explained on the page):
1. The inventory is computed from the project's own inputs: CO₂ from the natural gas it burns (IPCC default
   factor), CO₂ from purchased electricity (only if you enter a grid emission factor: there is no verified Oman
   value in the database), and the process emissions and wastes of the process template (stoichiometric or
   drafted, as labelled there).
2. The applicable MD 118/2004 categories are chosen from the process family and fuel use.
3. For each pollutant the stack concentration is compared with the limit. Until you enter your design value
   (vendor guarantee after abatement), a typical *uncontrolled* concentration is used: an AI draft, unverified,
   meant only to show whether abatement is needed and how much removal it must achieve.
4. Exceedances get corrective measures (rule-based, with the removal they must achieve).
"""
from __future__ import annotations

from typing import Optional

from ..data.apply import unit_factor
from ..units import OperatingSchedule, rate_to_annual
from .regulations import AIR_LIMITS, MARINE_LIMITS, SOURCES, STACK_MIN_M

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
CO2_NOTE = ("Printed as 5 g/m³ in the translation. Any natural-gas flue gas (about 8-10 % CO₂) is far above it, "
            "so this looks like a unit or translation issue: confirm the CO₂ condition with the Environment Authority.")
SOLID_FAMILIES = {"glass", "ceramics", "metals", "pharma_solid", "polymer_processing", "minerals", "concrete",
                  "fertilizer_granulation", "paper_packaging", "food_processing"}


def _key(k: str) -> str:
    return "dust" if k.startswith("dust") else k


def family_of(p) -> str:
    fam = (getattr(p, "equipment_design", None) or {}).get("family") or (p.process or {}).get("family")
    if fam:
        return fam
    from ..knowledge.equipment import recognize
    return recognize(p.meta.product, p.meta.industry, p.meta.technology, p.meta.description)["family"]


def actual_output(p) -> tuple[float, str]:
    try:
        annual, base = rate_to_annual(p.spec.capacity_value or 0, p.spec.capacity_unit,
                                      OperatingSchedule(p.spec.hours_per_day, p.spec.days_per_year))
    except Exception:  # noqa: BLE001
        return 0.0, "t"
    return annual * p.spec.utilization, base


def inventory(p, settings: Optional[dict] = None) -> list[dict]:
    """Annual emissions and wastes: [{item, kind (air/ghg/water/solid), amount, unit, basis, note}]."""
    from ..knowledge.processes import TEMPLATES
    st = settings if settings is not None else (getattr(p, "environment", None) or {})
    out_qty, base = actual_output(p)
    rows = []
    gas_mmbtu = 0.0
    for m in p.opex.materials:
        if m.category == "Natural gas":
            f = unit_factor("Natural gas", m.unit) or 0.0
            gas_mmbtu += (m.specific_consumption * out_qty + m.fixed_annual_consumption) * f
    tid = (p.process or {}).get("template")
    T = TEMPLATES.get(tid) if tid in TEMPLATES and tid != "generic" else None
    if gas_mmbtu > 0:
        co2 = gas_mmbtu * NG_TCO2_PER_MMBTU
        note = "All gas carbon assumed burnt to CO₂ (IPCC 2006 default 56,100 kg/TJ)"
        if T and T.get("carbon_in_product"):
            co2 -= T["carbon_in_product"] * out_qty
            note += f"; minus {T['carbon_in_product']} t CO₂-equivalent carbon bound in each t of product"
        rows.append(dict(item="CO₂ from natural gas", kind="ghg", amount=max(co2, 0.0), unit="t/yr",
                         basis="IPCC 2006 default factor", note=note))
    kwh = sum((m.specific_consumption * out_qty + m.fixed_annual_consumption) * (unit_factor("Electricity", m.unit) or 1)
              for m in p.opex.materials if m.category == "Electricity")
    gf = st.get("grid_factor")
    if kwh > 0:
        rows.append(dict(item="CO₂ from purchased electricity (indirect, scope 2)", kind="ghg",
                         amount=kwh * gf / 1000 if gf else None, unit="t/yr",
                         basis="Your grid factor" if gf else "Needs your grid emission factor",
                         note=f"{kwh / 1000:,.0f} MWh/yr" + (f" × {gf} kg CO₂/kWh" if gf else
                                                              ": no verified Oman grid factor in the database")))
    if T:
        gas_fed = any(m["category"] == "Natural gas" and "feed" in m["name"].lower() for m in T["materials"])
        for e in T.get("emissions", []):
            name, val, unit, basis = e[0], e[1], e[2], (e[3] if len(e) > 3 else DRAFT)
            low = name.lower()
            if "co₂" in low and (("flue" in low and gas_mmbtu > 0) or (gas_fed and gas_mmbtu > 0)):
                continue        # already counted in the natural-gas CO₂ above
            per = unit.split("/")[0]
            kind = "ghg" if "co₂" in low else ("water" if any(w in low for w in ("water", "brine", "purge"))
                                                else "air")
            rows.append(dict(item=name, kind=kind, amount=val * out_qty, unit=f"{per}/yr",
                             basis=basis, note=f"{val} {unit} × {out_qty:,.0f} {base}/yr"))
    for w in st.get("wastes", []) or []:
        rows.append(dict(item=w.get("name", "Waste"), kind="solid", amount=w.get("amount"), unit=w.get("unit", "t/yr"),
                         basis="User", note=w.get("note", "")))
    return rows


def categories(p) -> list[str]:
    fam = family_of(p)
    cats = list(FAMILY_CATEGORIES.get(fam, []))
    if any(m.category == "Natural gas" for m in p.opex.materials) and "gas_firing" not in cats:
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
            rows.append(dict(key=k, category=AIR_LIMITS[cat]["label"], pollutant=label, limit_mg_m3=limit,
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
                "boiler_gas" if any(m.category == "Natural gas" for m in p.opex.materials) else "other")
    label, minimum = STACK_MIN_M[kind]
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
    co2 = sum(r["amount"] or 0 for r in inv if r["kind"] == "ghg" and "co₂" in r["item"].lower())
    return dict(inventory=inv, air=air, stack=stack, marine=marine, exceedances=exceed, co2_t_yr=co2,
                sources=SOURCES, categories=categories(p))
