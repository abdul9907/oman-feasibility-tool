"""Free-zone and SEZ rules: corporate tax holiday from the licence date and the Omanisation percentage,
and the strategic-enterprise rent exemption.

Which rules apply is decided by the date the zone licence / lease agreement is signed (or expected):

* **Before the new law came into force** (``regime_cutoff``, 13 April 2025, Royal Decree 38/2025): the zone's
  own regime. Sohar Freezone ties the holiday to Omanisation (Ministerial Decision 35/2016: 10 years at
  ≥ 15 %, extended to 15, 20 and 25 years at ≥ 25, 35 and 50 %). Salalah, Al Mazunah and Duqm granted a flat
  period (30 years) subject to the zone's minimum Omanisation.
* **On or after that date**: the Law of Special Economic Zones and Free Zones and its Executive Regulation
  (OPAZ Decision 81/2026): 10 years from the start of activity, if the zone's minimum Omanisation is met and
  the sector is not excluded; up to two 10-year extensions for activities of a special nature, on approval.

Once the licence date and the Omanisation percentage are entered, the holiday the investor is entitled to
is fixed by these rules: the tool applies it and the user cannot type another number. Only the
discretionary extensions (new law) and the strategic-enterprise rent exemption are the user's choice,
because they depend on an approval. Every number comes from the Oman database (zone-rules parameters), so
an updated database changes the result without code changes.
"""
from __future__ import annotations

import datetime as _dt
from typing import Optional

# Executive Regulation (OPAZ Decision 81/2026), Art. 41: activities of a special nature (extension possible)
SPECIAL_ACTIVITIES = [
    "Heavy manufacturing (petrochemicals, minerals, basic metals)",
    "Renewable energy, green industries, green hydrogen and derivatives",
    "Port logistics and cargo handling",
    "Advanced technology, data centres, AI and innovation",
    "Strategic infrastructure",
    "Food security",
    "Pharmaceuticals, medical industries, biotechnology",
    "Recycling",
    "Administrative offices, commercial representation, import-export",
]
# Law (RD 38/2025): sectors excluded from the income-tax exemption
EXCLUDED_SECTORS = ["Banks and financial institutions", "Insurance and reinsurance", "Telecommunications",
                    "Construction / contracting", "Land and maritime transport"]


def _date(x) -> Optional[_dt.date]:
    if not x:
        return None
    if isinstance(x, _dt.date):
        return x
    try:
        return _dt.date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def _param(reg, pid: str, default=None):
    prm = reg.get(pid) if reg is not None else None
    return default if prm is None or prm.get("value") is None else float(prm["value"])


def has_rules(loc: Optional[dict]) -> bool:
    return bool(loc and loc.get("zone_rules"))


def evaluate(loc: Optional[dict], terms: Optional[dict], reg, lifetime: Optional[int] = None) -> dict:
    """Tax-holiday and rent-exemption outcome for a zone and the investor's terms.

    Returns a dict: applies (bool: the rules decide the holiday), status (no_rules | incomplete | decided),
    regime, eligible, years (holiday applied), locked_years (fixed by the rules), extensions_allowed,
    extensions_used, min_omanisation, rent_free_years, lines (plain-language basis), sources.
    """
    out = dict(applies=False, status="no_rules", regime="", eligible=False, years=0, locked_years=0,
               extensions_allowed=0, extensions_used=0, min_omanisation=None, rent_free_years=0, lines=[],
               sources=[])
    if not has_rules(loc):
        return out
    R = loc["zone_rules"]
    t = terms or {}
    d, om = _date(t.get("licence_date")), t.get("omanisation_pct")
    min_om = _param(reg, R["omanisation_param"])
    out["min_omanisation"] = min_om
    if d is None or om is None:
        out.update(status="incomplete", lines=[
            "Enter the date of the zone licence / lease agreement and the planned Omanisation percentage: the "
            "tax holiday is then set by the zone's rules."])
        return out
    om = float(om)
    cutoff = _date(R.get("regime_cutoff")) or _dt.date(2025, 4, 13)
    lines, sources = [], []
    if t.get("excluded_sector"):
        out.update(applies=True, status="decided", regime="excluded sector", eligible=False, years=0,
                   locked_years=0, lines=["The activity is in a sector the law excludes from the income-tax "
                                          "exemption (" + ", ".join(EXCLUDED_SECTORS) + ")."],
                   sources=[R.get("new_law_url", "")])
        return out
    if d < cutoff:
        L = R["legacy"]
        regime = f"Zone regime before {cutoff:%d %b %Y} (licence dated {d:%d %b %Y})"
        sources.append(L.get("url", ""))
        if L["kind"] == "tiers":
            years = 0
            for pid, yrs in L["tiers"]:
                need = _param(reg, pid)
                if need is not None and om >= need:
                    years = int(yrs)
            tiers_txt = "; ".join(f"≥ {_param(reg, pid):g} % → {yrs} years" for pid, yrs in L["tiers"]
                                  if _param(reg, pid) is not None)
            lines.append(f"{L['basis']}: {tiers_txt}.")
            lines.append(f"Planned Omanisation {om:g} % → {years} years of tax exemption." if years else
                         f"Planned Omanisation {om:g} % is below the {min_om:g} % needed for any exemption.")
            if years:
                lines.append("The Omanisation level must be kept in every year of the extension; a year below it "
                             "is taxed and its losses cannot be carried forward.")
        else:
            ok = min_om is None or om >= min_om
            years = int(L["years"]) if ok else 0
            lines.append(f"{L['basis']}.")
            lines.append(f"Minimum Omanisation {min_om:g} %: planned {om:g} % → "
                         + (f"eligible, {years} years." if ok else "not eligible."))
        lines.append("Incentives granted under the earlier regime are kept until they expire (new law, "
                     "transitional provisions).")
        out.update(applies=True, status="decided", regime=regime, eligible=years > 0, locked_years=years,
                   years=years)
    else:
        base = int(_param(reg, "fz_tax_exemption_base_years", 10))
        ext_len = int(_param(reg, "fz_tax_exemption_extension_years", 10))
        ext_max = int(_param(reg, "fz_tax_exemption_max_extensions", 2))
        ok = min_om is None or om >= min_om
        regime = f"{R.get('new_law', 'New free-zone law')} (licence dated {d:%d %b %Y})"
        sources.append(R.get("new_law_url", ""))
        lines.append(f"New law: {base} years of income-tax exemption from the start of activity, if the zone's "
                     f"minimum Omanisation ({min_om:g} %) is met; planned {om:g} % → "
                     + ("eligible." if ok else "not eligible."))
        allowed = ext_max if (ok and t.get("special_activity")) else 0
        used = max(0, min(int(t.get("extensions_assumed") or 0), allowed))
        if t.get("special_activity"):
            lines.append(f"Activity of a special nature ({t['special_activity']}): up to {ext_max} extensions of "
                         f"{ext_len} years each on application and approval; assumed here: {used}.")
        else:
            lines.append("No extension: extensions are only for activities of a special nature (Executive "
                         "Regulation, Art. 41).")
        years = (base if ok else 0) + used * ext_len
        out.update(applies=True, status="decided", regime=regime, eligible=ok, locked_years=base if ok else 0,
                   years=years, extensions_allowed=allowed, extensions_used=used, ext_len=ext_len)
    if lifetime is not None and out["years"] > lifetime:
        lines.append(f"The holiday is longer than the {lifetime}-year operating life used in the assessment.")
    # strategic enterprise: rent exemption (discretionary)
    rmax = int(_param(reg, "fz_strategic_rent_exemption_years", 10))
    if t.get("strategic"):
        rf = max(0, min(int(t.get("rent_free_years") or 0), rmax))
        out["rent_free_years"] = rf
        lines.append(f"Strategic enterprise (expected approval): land rent waived for the first {rf} operating "
                     f"years (maximum {rmax}).")
    out.update(lines=lines, sources=[s for s in sources if s])
    return out


def apply(p, loc: Optional[dict], reg) -> Optional[dict]:
    """Write the rules' outcome into the project (in place). Returns the evaluation, or None if the zone has
    no rules or the terms are incomplete (then the older claim checkbox behaviour stays in force)."""
    ev = evaluate(loc, p.zone_terms, reg, p.spec.lifetime_years)
    if not ev["applies"]:
        return None
    p.tax.tax_holiday_years = int(min(ev["years"], p.spec.lifetime_years))
    p.tax.losses_cf_from_holiday = True
    p.provenance["tax.tax_holiday_years"] = f"rule:zone_tax_holiday:{loc['id']}"
    p.opex.land_rent_free_years = ev["rent_free_years"]
    p.provenance["opex.land_rent_free_years"] = f"rule:strategic_rent:{loc['id']}"
    return ev


def clear(p) -> None:
    """Undo values a previous location's rules set (called before another location is applied)."""
    if is_locked(p):
        p.provenance.pop("tax.tax_holiday_years", None)
        p.tax.tax_holiday_years = 0
    if (p.provenance.get("opex.land_rent_free_years") or "").startswith("rule:"):
        p.provenance.pop("opex.land_rent_free_years", None)
        p.opex.land_rent_free_years = 0


def is_locked(p) -> bool:
    """True when the tax holiday was set by the zone rules (the input is then read-only)."""
    return (p.provenance.get("tax.tax_holiday_years") or "").startswith("rule:")
