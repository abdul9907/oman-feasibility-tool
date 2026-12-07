"""Oman electricity cost for large consumers: published bulk supply tariffs, seasonal and time-of-use.

What is published and verified (retrieved 7 Dec 2026):
* Nama Power & Water Procurement (OPWP), **Bulk Supply Tariff (BST) 2026**, applicable 1 Jan–31 Dec 2026, in
  RO/MWh by month and time band, for the Main Interconnected System (MIS) and the Dhofar Power System (DPS).
  Pages: https://omanpwp.om/public/BST/MISen.html and https://omanpwp.om/public/BST/DPSen.html
* APSR Decision 44/2024 (effective 1 Jan 2025): non-residential accounts above 100 MWh/yr pay the Cost Reflective
  Tariff (CRT), calculated as the bulk supply (generation) cost **plus transmission, distribution and supply
  costs** (Oman Observer, 29 Dec 2024). Customers may choose a variable, fixed seasonal or fixed non-seasonal CRT.

What is NOT available here: the 2026 CRT statement of charges (Nama Electricity Supply PDF) could not be
retrieved, so the transmission, distribution and supply charges (and OPWP's tariff balancing charge, whose value is
not on the BST page) are unknown. The tool therefore never presents the BST alone as the CRT. It offers:
  1. your CRT rate from the Nama statement or your supply offer (best), or
  2. an estimate = consumption-weighted BST for your operating hours + the network and supply charge you enter.

The weighting is exact for a flat load during the plant's operating hours: each operating hour of the year is
priced at its BST band, and days are spread evenly over the year (Sunday–Thursday weekday, Friday–Saturday weekend).
"""
from __future__ import annotations

from dataclasses import dataclass

RETRIEVED = "2026-12-07"
MIS_URL = "https://omanpwp.om/public/BST/MISen.html"
DPS_URL = "https://omanpwp.om/public/BST/DPSen.html"
CRT_EQUATION_URL = ("https://www.omanobserver.om/article/1164082/oman/community/"
                    "new-cost-reflective-electricity-tariff-system-announced")
DUQM_MIS_URL = ("https://www.omanobserver.om/article/1145009/business/energy/"
                "oetc-wraps-up-phase-1-of-omans-power-interconnection-project")

MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _months(spec: dict) -> list[dict]:
    """Expand {(first, last): {band: rate}} to a 12-month list (months 1-based)."""
    out = [None] * 12
    for (a, b), rates in spec.items():
        for m in range(a, b + 1):
            out[m - 1] = rates
    assert all(out)
    return out


# OPWP BST 2026, Main Interconnected System, RO/MWh (Table 2). Bands (Table 1): off-peak 03:00-12:59 and
# 16:00-21:59 all days; night-peak 22:00-02:59 all days; day-peak 13:00-15:59, weekday (Sun-Thu) / weekend (Fri-Sat).
MIS_2026 = _months({
    (1, 3): {"off": 12, "night": 12, "day_wd": 12, "day_we": 12},
    (4, 4): {"off": 13, "night": 13, "day_wd": 13, "day_we": 13},
    (5, 7): {"off": 19, "night": 45, "day_wd": 35, "day_we": 32},
    (8, 9): {"off": 15, "night": 27, "day_wd": 18, "day_we": 17},
    (10, 10): {"off": 13, "night": 13, "day_wd": 13, "day_we": 13},
    (11, 12): {"off": 12, "night": 12, "day_wd": 12, "day_we": 12},
})

# OPWP BST 2026, Dhofar Power System, RO/MWh. Bands: night-peak 00:00-02:59 & 20:00-23:59 (weekday / weekend);
# off-peak morning 03:00-09:59; day-peak 10:00-15:59 (weekday / weekend); off-peak afternoon 16:00-19:59.
DPS_2026 = _months({
    (1, 3): {"night_wd": 12, "night_we": 12, "off_am": 12, "day_wd": 12, "day_we": 12, "off_pm": 12},
    (4, 4): {"night_wd": 30, "night_we": 23, "off_am": 18, "day_wd": 18, "day_we": 24, "off_pm": 20},
    (5, 6): {"night_wd": 45, "night_we": 30, "off_am": 26, "day_wd": 40, "day_we": 24, "off_pm": 25},
    (7, 8): {"night_wd": 16, "night_we": 15, "off_am": 14, "day_wd": 14, "day_we": 14, "off_pm": 14},
    (9, 10): {"night_wd": 18, "night_we": 15, "off_am": 14, "day_wd": 15, "day_we": 15, "off_pm": 15},
    (11, 12): {"night_wd": 12, "night_we": 12, "off_am": 12, "day_wd": 12, "day_we": 12, "off_pm": 12},
})

SYSTEMS = {
    "MIS": dict(name="Main Interconnected System", table=MIS_2026, url=MIS_URL),
    "DPS": dict(name="Dhofar Power System", table=DPS_2026, url=DPS_URL),
}

# Which bulk-supply system serves each location in the database.
LOCATION_SYSTEM = {
    "sezad_duqm": ("MIS", "The MIS extends to Duqm SEZ since phase 1 of the north-south interconnection (OETC, "
                          "Oman Observer, 31 Oct 2023)."),
    "sohar_fz": ("MIS", "North Batinah, on the MIS."), "sohar_ic": ("MIS", "North Batinah, on the MIS."),
    "rusayl_ic": ("MIS", "Muscat, on the MIS."),
    "salalah_fz": ("DPS", "Dhofar Governorate: Dhofar Power System."),
    "raysut_ic": ("DPS", "Dhofar Governorate: Dhofar Power System."),
    "mazunah_fz": ("DPS", "Dhofar Governorate: Dhofar Power System (confirm the supply arrangement with the zone)."),
}


def _band_mis(hour: int, weekend: bool) -> str:
    if 13 <= hour <= 15:
        return "day_we" if weekend else "day_wd"
    if hour >= 22 or hour <= 2:
        return "night"
    return "off"


def _band_dps(hour: int, weekend: bool) -> str:
    if hour <= 2 or hour >= 20:
        return "night_we" if weekend else "night_wd"
    if 3 <= hour <= 9:
        return "off_am"
    if 10 <= hour <= 15:
        return "day_we" if weekend else "day_wd"
    return "off_pm"


HIGH_RATE_THRESHOLD = 13.5      # RO/MWh: separates the flat 12-13 RO/MWh months from summer pricing

PATTERNS = {
    "continuous": ("Continuous, 24 h/day", list(range(24))),
    "two_shift": ("Two shifts, 06:00-22:00", list(range(6, 22))),
    "day_shift": ("Day shift, 07:00-15:00", list(range(7, 15))),
}


DEFAULT_START_HOUR = 6          # a plant that does not run 24 h is assumed to start its day at 06:00


def pattern_for_hours(hours_per_day: float, start_hour: int = DEFAULT_START_HOUR) -> str:
    """Operating pattern for any number of hours per day: continuous, the two named shift patterns, or a
    contiguous window of whole hours starting at ``start_hour`` (wrapping past midnight)."""
    h = max(1, min(24, int(round(hours_per_day or 24))))
    if h >= 24:
        return "continuous"
    if h == 16 and start_hour == 6:
        return "two_shift"
    if h == 8 and start_hour in (6, 7):
        return "day_shift"
    return f"window_{int(start_hour) % 24:02d}_{h}"


def pattern_hours(pattern: str) -> list[int]:
    if pattern in PATTERNS:
        return PATTERNS[pattern][1]
    _, start, n = pattern.split("_")
    return [(int(start) + k) % 24 for k in range(int(n))]


def pattern_label(pattern: str) -> str:
    if pattern in PATTERNS:
        return PATTERNS[pattern][0]
    hrs = pattern_hours(pattern)
    end = (hrs[-1] + 1) % 24
    return f"{len(hrs)} h/day, {hrs[0]:02d}:00-{end:02d}:00"


def system_for(location_id: str | None) -> tuple[str, str]:
    return LOCATION_SYSTEM.get(location_id or "", ("MIS", "Location not mapped: MIS assumed."))


@dataclass
class TariffProfile:
    system: str
    pattern: str
    monthly: list[dict]          # month, days, rate RO/MWh (load-weighted), share of annual energy
    annual_ro_mwh: float         # consumption-weighted average, RO/MWh
    summer_ro_mwh: float         # months with any rate above the January rate
    winter_ro_mwh: float
    summer_months: list[str]     # "higher-rate months": weighted rate above 13.5 RO/MWh

    @property
    def annual_omr_kwh(self) -> float:
        return self.annual_ro_mwh / 1000.0


def profile(system: str, pattern: str = "continuous") -> TariffProfile:
    table = SYSTEMS[system]["table"]
    band = _band_mis if system == "MIS" else _band_dps
    hours = pattern_hours(pattern)
    monthly, tot_e, tot_c = [], 0.0, 0.0
    for m in range(12):
        rates = table[m]
        # weekdays 5/7 of days, weekend 2/7; one unit of energy per operating hour
        day_cost = sum(5 / 7 * rates[band(h, False)] + 2 / 7 * rates[band(h, True)] for h in hours)
        e = MONTH_DAYS[m] * len(hours)
        c = MONTH_DAYS[m] * day_cost
        monthly.append({"month": MONTHS[m], "days": MONTH_DAYS[m], "rate": c / e, "energy": e})
        tot_e += e
        tot_c += c
    for row in monthly:
        row["share"] = row["energy"] / tot_e
    base = monthly[0]["rate"]
    summer = [r for r in monthly if r["rate"] > HIGH_RATE_THRESHOLD]   # months with summer peak pricing
    winter = [r for r in monthly if r["rate"] <= HIGH_RATE_THRESHOLD]

    def avg(rows):
        return sum(r["rate"] * r["energy"] for r in rows) / sum(r["energy"] for r in rows) if rows else base
    return TariffProfile(system, pattern, monthly, tot_c / tot_e, avg(summer), avg(winter),
                         [r["month"] for r in summer])


def crt_estimate(location_id: str | None, hours_per_day: float, network_charge_omr_kwh: float) -> dict:
    """CRT estimate = consumption-weighted 2026 BST for the plant's hours + network and supply charge."""
    sysid, note = system_for(location_id)
    prof = profile(sysid, pattern_for_hours(hours_per_day))
    return {"system": sysid, "system_note": note, "pattern": prof.pattern, "bst_omr_kwh": prof.annual_omr_kwh,
            "network_omr_kwh": network_charge_omr_kwh,
            "crt_omr_kwh": prof.annual_omr_kwh + network_charge_omr_kwh, "profile": prof}
