"""Bridge between the Oman database and a project: fill location-dependent inputs.

Rules
* A value the user entered themselves (provenance ``user_supplied``) is never overwritten.
* Incentives are applied only if the user has claimed them for that location
  (``project.incentives_claimed[location_id]``); otherwise they are reported as available.
* If the database has no value (status ``unavailable``) and the user has not supplied one in
  ``project.user_values``, the input is left empty so the engine asks for it instead of guessing.
"""
from __future__ import annotations

from ..models import Project
from ..units import OperatingSchedule, rate_to_annual
from .estimates import crt_initial, gas_estimate
from .electricity import crt_estimate, pattern_label
from . import lpg, zone_rules
from .registry import STATUS_LABEL, Registry

CRT_THRESHOLD_KWH = 100_000      # APSR: non-residential > 100 MWh/yr use the Cost Reflective Tariff


def _user_set(p: Project, path: str) -> bool:
    t = p.provenance.get(path) or ""
    return t == "user_supplied" or t.startswith("document:")     # never overwrite the user's own values


def _value(reg: Registry, p: Project, pid: str):
    """Return (value, param, source_tag). User value wins for unavailable/outdated params."""
    prm = reg.get(pid)
    if prm is None:
        return None, None, "missing"
    if pid in p.user_values and prm["status"] in ("unavailable", "outdated", "user_supplied"):
        return p.user_values[pid], prm, "user_value:" + pid   # refreshed on every apply
    if prm["value"] is None:
        return None, prm, "unavailable"
    return prm["value"], prm, "sourced:" + pid


# units accepted for utility lines, as a factor to the tariff unit (kWh, MMBtu, m³)
UNIT_FACTORS = {
    "Electricity": {"kwh": 1.0, "mwh": 1000.0, "gwh": 1e6, "gj": 277.778, "mj": 0.277778},
    "Natural gas": {"mmbtu": 1.0, "gj": 0.947817, "mwh": 3.41214, "therm": 0.1},
    # tariff unit: tonne; energy units on net calorific value (IPCC 2006: 47.3 GJ/t)
    "LPG": {"t": 1.0, "kg": 0.001, "gj": 1 / 47.3, "mmbtu": 1.055056 / 47.3, "mwh": 3.6 / 47.3},
    "Water": {"m3": 1.0, "m³": 1.0, "t": 1.0, "l": 0.001, "litre": 0.001, "kl": 1.0},
}


def unit_factor(category: str, unit: str) -> float | None:
    """Tariff units per material unit (e.g. 1000 kWh per MWh); None if the unit is not convertible."""
    return UNIT_FACTORS.get(category, {}).get((unit or "").strip().lower())


def annual_electricity_kwh(p: Project) -> float:
    try:
        sched = OperatingSchedule(p.spec.hours_per_day, p.spec.days_per_year)
        nameplate, _ = rate_to_annual(p.spec.capacity_value or 0, p.spec.capacity_unit, sched)
    except Exception:  # noqa: BLE001 - estimate only
        return 0.0
    actual = nameplate * p.spec.utilization
    return sum((m.specific_consumption * actual + m.fixed_annual_consumption) * (unit_factor("Electricity", m.unit) or 1.0)
               for m in p.opex.materials if m.category == "Electricity")


def apply_location(project: Project, reg: Registry, location_id: str | None) -> tuple[Project, list[dict]]:
    p = project.copy()
    p.spec.location_id = location_id
    report: list[dict] = []

    def log(item, value, unit, tag, prm=None, note=""):
        if tag == "estimate:crt_bst_plus_network":
            status = "Estimate: published 2026 bulk tariff + your network charge"
        elif tag.startswith("estimate"):
            status = "Estimate from published figures: replace with your value"
        elif prm and not tag.startswith("user"):
            status = STATUS_LABEL.get(prm["status"], tag)
        else:
            status = "User-supplied" if tag.startswith("user") else tag
        report.append({"item": item, "value": value, "unit": unit, "status": status,
                       "source": (prm or {}).get("source_org", ""),
                       "url": (prm or {}).get("source_url", ""), "note": note})

    # --- national tax parameters -------------------------------------------------------
    for path, pid, scale, label in [("tax.cit_rate", "cit_standard_rate", 0.01, "Corporate income tax"),
                                    ("tax.vat_rate", "vat_standard_rate", 0.01, "VAT"),
                                    ("tax.customs_duty_rate", "customs_duty_general", 0.01, "Customs duty"),
                                    ("tax.loss_carryforward_years", "loss_carryforward_years", 1, "Loss carry-forward")]:
        if _user_set(p, path):
            log(label, None, "", "user_supplied", note="kept user value")
            continue
        v, prm, tag = _value(reg, p, pid)
        if v is None:
            log(label, None, "", tag, prm, "no value: enter it manually")
            continue
        obj, attr = path.split(".")
        setattr(getattr(p, obj), attr, int(v) if scale == 1 else v * scale)
        p.provenance[path] = tag
        log(label, v, prm["unit"], tag, prm)

    v, prm, tag = _value(reg, p, "fx_usd_omr")
    if v is not None and not _user_set(p, "fx_rates.USD"):
        p.fx_rates["USD"] = v
        p.provenance["fx_rates.USD"] = tag
        log("USD exchange rate", v, prm["unit"], tag, prm)

    loc = reg.location(location_id) if location_id else None

    # --- incentives ----------------------------------------------------------------------
    zone_rules.clear(p)
    ev = zone_rules.evaluate(loc, p.zone_terms, reg, p.spec.lifetime_years) if loc else None
    by_rules = bool(ev and ev["applies"])
    if loc:
        claimed = set(p.incentives_claimed.get(location_id, []))
        for inc in loc.get("incentives", []):
            if by_rules and inc["kind"] == "tax_holiday":
                continue                       # decided by the zone rules below, not by a claim
            applied = inc["id"] in claimed
            if applied and inc["kind"] == "tax_holiday":
                p.tax.tax_holiday_years = int(min(inc["value"], p.spec.lifetime_years))
                p.tax.losses_cf_from_holiday = True
                p.provenance["tax.tax_holiday_years"] = f"incentive:{location_id}"
            if applied and inc["kind"] == "customs_exempt":
                p.tax.customs_duty_rate = 0.0
                p.provenance["tax.customs_duty_rate"] = f"incentive:{location_id}"
            report.append({"item": f"Incentive: {inc['name']}", "value": inc["value"],
                           "unit": inc["unit"],
                           "status": "Applied (user expects to qualify)" if applied
                           else "Available, not applied (eligibility not confirmed)",
                           "source": inc["source_org"], "url": inc["source_url"],
                           "note": inc["conditions"]})
        if not claimed:
            p.tax.tax_holiday_years = 0 if not _user_set(p, "tax.tax_holiday_years") \
                else p.tax.tax_holiday_years
        if by_rules:
            zone_rules.apply(p, loc, reg)
            report.append({"item": "Corporate tax holiday (zone rules, set automatically)",
                           "value": p.tax.tax_holiday_years, "unit": "years",
                           "status": "Set by the zone's rules from your licence date and Omanisation",
                           "source": ev["regime"], "url": (ev["sources"] or [""])[0],
                           "note": " ".join(ev["lines"])})
            if ev["rent_free_years"]:
                report.append({"item": "Land rent exemption (strategic enterprise)", "value": ev["rent_free_years"],
                               "unit": "years", "status": "Applied (you expect the approval)",
                               "source": "Executive Regulation (OPAZ Decision 81/2026), Art. 39",
                               "url": "", "note": "Council of Ministers decision; not automatic."})
        elif ev and ev["status"] == "incomplete":
            report.append({"item": "Corporate tax holiday (zone rules)", "value": None, "unit": "years",
                           "status": "Waiting for licence date and Omanisation", "source": "", "url": "",
                           "note": ev["lines"][0]})

    # --- land rental ---------------------------------------------------------------------
    if loc and not _user_set(p, "opex.land_rent_omr_m2_yr"):
        pid = loc.get("land_param")
        if location_id == "sezad_duqm":
            pid = {"heavy": "land_sezad_heavy", "medium": "land_sezad_medium",
                   "light": "land_sezad_light"}.get(p.land_use_class, "land_sezad_heavy")
        if pid is None:
            pid = {"sohar_fz": "land_sohar_fz", "salalah_fz": "land_salalah_fz",
                   "mazunah_fz": "land_mazunah_fz"}.get(location_id)
        if pid:
            v, prm, tag = _value(reg, p, pid)
            p.opex.land_rent_omr_m2_yr = v
            if v is not None:
                p.provenance["opex.land_rent_omr_m2_yr"] = tag
            log("Industrial land rental", v, (prm or {}).get("unit", "OMR/m²/yr"), tag, prm,
                "" if v is not None else "Obtain a quotation from the zone operator and enter it")

    # --- utilities -----------------------------------------------------------------------
    kwh = annual_electricity_kwh(p)
    elec_pid = "elec_nonresidential_flat" if kwh <= CRT_THRESHOLD_KWH else "elec_cost_reflective"
    ev, eprm, etag = _value(reg, p, elec_pid)
    crt_note = ""
    if kwh > CRT_THRESHOLD_KWH:
        est = crt_estimate(location_id, p.spec.hours_per_day,
                           p.user_values.get("elec_crt_network_charge") or 0.0)
        crt_note = (f"; 2026 bulk supply tariff ({est['system']}, {pattern_label(est['pattern']).lower()}): "
                    f"{est['bst_omr_kwh'] * 1000:.2f} RO/MWh averaged over your operating hours")
        if ev is None and "elec_crt_network_charge" in p.user_values:
            ev, etag = est["crt_omr_kwh"], "estimate:crt_bst_plus_network"
            crt_note += (f" + network/supply charge {est['network_omr_kwh'] * 1000:.2f} RO/MWh (yours) = "
                         f"{ev * 1000:.2f} RO/MWh estimated CRT")
        elif ev is None:
            flat = (reg.get("elec_nonresidential_flat") or {}).get("value")
            ini = crt_initial(location_id, p.spec.hours_per_day, flat)
            ev, etag = ini["value"], "estimate:crt_initial"
            crt_note += (". " + ini["basis"] + " Enter your CRT rate, or the network and supply charge to add to "
                         "the bulk tariff (Location data tab)")
    wv, wprm, wtag = _value(reg, p, "water_commercial")
    gv, gprm, gtag = _value(reg, p, "natural_gas_industrial")
    gas_note = ""
    lp = lpg.price(p, reg) if lpg.uses(p, "LPG") else None
    if gv is None:
        g = gas_estimate()
        gv, gtag, gas_note = g["value"], "estimate:gas_2015_escalated", g["basis"]
    usd = p.fx_rates.get("USD")
    for i, m in enumerate(p.opex.materials):
        path = f"opex.materials[{i}].price"
        if _user_set(p, path):
            continue
        fct = unit_factor(m.category, m.unit)
        if m.category == "Electricity":
            m.price = ev * fct if (ev is not None and fct) else None
            p.provenance[path] = etag
        elif m.category == "Water":
            m.price = wv * fct if (wv is not None and fct) else None
            p.provenance[path] = wtag
        elif m.category == "Natural gas":
            if gv is not None and fct and usd:
                m.price = gv * usd * fct
                p.provenance[path] = gtag
            else:
                m.price = None
        elif m.category == "LPG":
            m.price = lp["value"] * fct if (lp["value"] is not None and fct) else None
            p.provenance[path] = lp["tag"]
        if m.category in UNIT_FACTORS and fct is None:
            log(f"{m.name}: unit", None, m.unit, "unit_not_convertible", None,
                f"Use one of {', '.join(UNIT_FACTORS[m.category])} for {m.category.lower()} so the tariff can be applied")
    if any(m.category == "Electricity" for m in p.opex.materials):
        note = (f"Estimated use {kwh/1000:,.0f} MWh/yr "
                + ("≤ 100 MWh: flat non-residential tariff" if kwh <= CRT_THRESHOLD_KWH else
                   "> 100 MWh: Cost Reflective Tariff applies") + crt_note)
        log("Electricity tariff", ev, (eprm or {}).get("unit", "OMR/kWh"), etag, eprm, note)
    if any(m.category == "Water" for m in p.opex.materials):
        log("Water tariff", wv, (wprm or {}).get("unit", "OMR/m³"), wtag, wprm)
    if any(m.category == "Natural gas" for m in p.opex.materials):
        log("Natural gas price", gv, (gprm or {}).get("unit", "USD/MMBtu"), gtag, gprm,
            (gas_note + " " if gas_note else "") + "Gas lines may use MMBtu, GJ, MWh or therm")
    if lp:
        log("LPG price", lp["value"], "OMR/t", lp["tag"], lp["param"], lp["note"])
    return p, report
