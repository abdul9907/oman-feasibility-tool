"""Initial estimates for Oman prices that are not published in a form the tool can read.

When the official figure is unavailable, the tool starts from an estimate built ONLY from published figures,
labels it "Estimate" with its basis everywhere it appears, and lets the user overwrite it (Location data tab,
or the Quick Start review). It is never presented as the official price.

* Electricity CRT (> 100 MWh/yr): the higher of (a) the OPWP 2026 bulk supply tariff averaged over the plant's
  operating hours and (b) the published non-residential tariff of 25 baisa/kWh. The real CRT adds transmission,
  distribution and supply charges that are not published here, so this is a LOW starting point.
* Industrial natural gas: 3.00 USD/MMBtu from 1 Jan 2015 (price agreed between the Government and industrial
  users, reported by Reuters / Gulf News and in Oman Cement and Raysut Cement disclosures), escalated at the
  3 %/yr increase Raysut Cement reported, to the assessment year.
"""
from __future__ import annotations

from .electricity import crt_estimate, pattern_label

GAS_BASE_USD_MMBTU = 3.00
GAS_BASE_YEAR = 2015
GAS_ESCALATION = 0.03
GAS_SOURCES = [
    "https://gulfnews.com/business/energy/oman-to-double-natural-gas-prices-for-some-industrial-users-by-2015-1.1129077",
    "https://gulfnews.com/business/energy/oman-to-double-gas-prices-for-cement-firms-from-january-1-1.1423375",
]
ESTIMATE_YEAR = 2026
FLAT_NONRES_OMR_KWH = 0.025   # elec_nonresidential_flat in the seed database (APSR, sourced)


def gas_estimate(year: int = ESTIMATE_YEAR) -> dict:
    n = max(year - GAS_BASE_YEAR, 0)
    v = round(GAS_BASE_USD_MMBTU * (1 + GAS_ESCALATION) ** n, 2)
    return dict(value=v, unit="USD/MMBtu", url=GAS_SOURCES[0],
                basis=(f"Estimate: {GAS_BASE_USD_MMBTU:.2f} USD/MMBtu industrial gas price from 1 Jan {GAS_BASE_YEAR} "
                       f"(reported, Gulf News/Reuters) × 1.03^{n} (3 %/yr increase reported by Raysut Cement) = "
                       f"{v:.2f} USD/MMBtu. Gas is allocated by agreement: replace it with your offer."))


def crt_initial(location_id: str | None, hours_per_day: float, flat_omr_kwh: float | None = None) -> dict:
    est = crt_estimate(location_id, hours_per_day, 0.0)
    flat = FLAT_NONRES_OMR_KWH if flat_omr_kwh is None else flat_omr_kwh
    bst = est["bst_omr_kwh"]
    v = round(max(bst, flat), 4)
    which = "bulk supply tariff" if bst >= flat else "published non-residential tariff (25 baisa/kWh)"
    return dict(value=v, unit="OMR/kWh", url="https://omanpwp.om/public/BST/MISen.html",
                basis=(f"Estimate: higher of the OPWP 2026 bulk supply tariff for your hours ({est['system']}, "
                       f"{pattern_label(est['pattern']).lower()}: {bst * 1000:.2f} RO/MWh) and the published "
                       f"non-residential tariff ({flat * 1000:.0f} RO/MWh) = {v * 1000:.2f} RO/MWh, the {which}. "
                       "The real CRT adds network and supply charges, so this is a low starting point: enter "
                       "your Nama CRT rate when you have it."))
