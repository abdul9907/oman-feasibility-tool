"""Unit handling with dimension checking.

Production capacities are entered as *rates* such as ``t/year``, ``kg/day``, ``t/day``,
``units/year`` or ``m3/day``. The engine works internally with **annual amounts in a base unit**
for each dimension:

    mass   -> tonne (t)
    volume -> cubic metre (m3)
    count  -> unit
    energy -> kWh

Time-basis convention (documented in METHODOLOGY.md):
    * "/year"  = per year of operation, used as entered.
    * "/day"   = per *operating* day; annual = rate x operating days per year.
    * "/h"     = per operating hour; annual = rate x hours/day x operating days per year.

Mass <-> volume conversion is allowed only when a density (kg/m3) is supplied; otherwise a
``UnitError`` is raised instead of guessing.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


class UnitError(ValueError):
    """Raised for unknown units, dimension mismatches or invalid numerical values."""


# amount unit -> (dimension, factor to base unit)
_AMOUNT_UNITS: dict[str, tuple[str, float]] = {
    # mass (base: tonne)
    "kg": ("mass", 1e-3),
    "t": ("mass", 1.0),
    "tonne": ("mass", 1.0),
    "tonnes": ("mass", 1.0),
    "kt": ("mass", 1e3),
    # volume (base: m3)
    "l": ("volume", 1e-3),
    "m3": ("volume", 1.0),
    "m³": ("volume", 1.0),
    # count (base: unit)
    "unit": ("count", 1.0),
    "units": ("count", 1.0),
    "thousand units": ("count", 1e3),
    # energy (base: kWh)
    "kwh": ("energy", 1.0),
    "mwh": ("energy", 1e3),
    "gj": ("energy", 1e3 / 3.6),  # 1 GJ = 277.78 kWh
}

BASE_UNIT = {"mass": "t", "volume": "m3", "count": "unit", "energy": "kWh"}

_TIME_BASIS = {"year": "year", "yr": "year", "y": "year", "day": "day", "d": "day", "h": "hour",
               "hr": "hour", "hour": "hour"}

# Units offered in the setup wizard
CAPACITY_UNITS = ["t/year", "t/day", "kg/day", "kg/h", "t/h", "m3/day", "m3/year", "units/year",
                  "units/day"]


@dataclass(frozen=True)
class OperatingSchedule:
    hours_per_day: float = 24.0
    days_per_year: float = 330.0

    def __post_init__(self):
        if not (0 < self.hours_per_day <= 24):
            raise UnitError(f"hours_per_day must be in (0, 24], got {self.hours_per_day}")
        if not (0 < self.days_per_year <= 366):
            raise UnitError(f"days_per_year must be in (0, 366], got {self.days_per_year}")

    @property
    def annual_hours(self) -> float:
        return self.hours_per_day * self.days_per_year


def _norm(u: str) -> str:
    return u.strip().lower().replace("³", "3")


def amount_dimension(unit: str) -> str:
    key = _norm(unit)
    if key not in _AMOUNT_UNITS:
        raise UnitError(f"Unknown amount unit '{unit}'")
    return _AMOUNT_UNITS[key][0]


def parse_rate_unit(rate_unit: str) -> tuple[str, str]:
    """Split ``'kg/day'`` into ``('kg', 'day')`` and validate both parts."""
    if "/" not in rate_unit:
        raise UnitError(f"'{rate_unit}' is not a rate unit (expected amount/time, e.g. t/year)")
    amount, time = rate_unit.rsplit("/", 1)
    amount_dimension(amount)
    if _norm(time) not in _TIME_BASIS:
        raise UnitError(f"Unknown time basis '{time}' in '{rate_unit}'")
    return amount.strip(), _TIME_BASIS[_norm(time)]


def _check_number(x: float, name: str = "value", allow_negative: bool = False) -> float:
    if x is None or isinstance(x, bool):
        raise UnitError(f"{name} is missing")
    try:
        x = float(x)
    except (TypeError, ValueError) as exc:
        raise UnitError(f"{name} must be a number, got {x!r}") from exc
    if not math.isfinite(x):
        raise UnitError(f"{name} must be finite, got {x}")
    if x < 0 and not allow_negative:
        raise UnitError(f"{name} must be non-negative, got {x}")
    return x


def convert_amount(value: float, from_unit: str, to_unit: str,
                   density_kg_m3: float | None = None) -> float:
    """Convert an amount between units, using density for mass<->volume if provided."""
    value = _check_number(value, allow_negative=True)
    fd, ff = _AMOUNT_UNITS.get(_norm(from_unit), (None, None))
    td, tf = _AMOUNT_UNITS.get(_norm(to_unit), (None, None))
    if fd is None:
        raise UnitError(f"Unknown unit '{from_unit}'")
    if td is None:
        raise UnitError(f"Unknown unit '{to_unit}'")
    base = value * ff
    if fd != td:
        if {fd, td} == {"mass", "volume"}:
            if density_kg_m3 is None or density_kg_m3 <= 0:
                raise UnitError("Mass/volume conversion needs a positive density (kg/m3)")
            rho_t_m3 = density_kg_m3 / 1000.0
            base = base * rho_t_m3 if fd == "volume" else base / rho_t_m3
        else:
            raise UnitError(f"Cannot convert {fd} ({from_unit}) to {td} ({to_unit})")
    return base / tf


def rate_to_annual(value: float, rate_unit: str, schedule: OperatingSchedule) -> tuple[float, str]:
    """Convert a production rate to an annual amount in the dimension's base unit.

    Returns ``(annual_amount, base_unit)``, e.g. ``(33000.0, 't')`` for 100 t/day at 330 days.
    """
    value = _check_number(value, "capacity")
    amount_unit, basis = parse_rate_unit(rate_unit)
    dim = amount_dimension(amount_unit)
    per_basis = convert_amount(value, amount_unit, BASE_UNIT[dim])
    if basis == "year":
        annual = per_basis
    elif basis == "day":
        annual = per_basis * schedule.days_per_year
    else:  # hour
        annual = per_basis * schedule.annual_hours
    return annual, BASE_UNIT[dim]


def annual_to_rate(annual_base: float, rate_unit: str, schedule: OperatingSchedule) -> float:
    """Inverse of :func:`rate_to_annual` (annual base amount -> value in ``rate_unit``)."""
    annual_base = _check_number(annual_base, "annual amount")
    amount_unit, basis = parse_rate_unit(rate_unit)
    dim = amount_dimension(amount_unit)
    divisor = {"year": 1.0, "day": schedule.days_per_year, "hour": schedule.annual_hours}[basis]
    return convert_amount(annual_base / divisor, BASE_UNIT[dim], amount_unit)
