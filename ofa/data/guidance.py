"""How a user can find or request the correct value for each Oman-specific input.

Guidance only: it names the responsible authority or provider and what to ask for. Links are
limited to official pages already recorded in the database (source_url) plus the Government of
Oman portal entry for the electricity regulator. Nothing here is a tariff value.
"""
from __future__ import annotations

APSR_PORTAL = "https://gov.om/en/authority-for-public-services-regulation"

# parameter id -> (who to ask, what to ask for / how to read it)
HOW_TO_OBTAIN: dict[str, tuple[str, str]] = {
    "cit_standard_rate": ("Oman Tax Authority (taxoman.gov.om)",
                          "Income Tax Law, Royal Decree 28/2009 as amended. A tax adviser can "
                          "confirm whether any reduced rate or exemption applies to the activity."),
    "cit_sme_rate": ("Oman Tax Authority",
                     "Check the small-company conditions (capital, income, staff) against your plan; "
                     "most industrial plants do not qualify."),
    "loss_carryforward_years": ("Oman Tax Authority", "Income Tax Law, article on carry-forward of losses."),
    "dep_permanent_buildings": ("Oman Tax Authority", "Executive Regulations: tax depreciation rates by "
                                "asset class."),
    "dep_other_machinery": ("Oman Tax Authority", "Executive Regulations: tax depreciation rates by "
                            "asset class."),
    "dep_heavy_machinery": ("Oman Tax Authority", "Executive Regulations: which equipment counts as "
                            "heavy machinery."),
    "vat_standard_rate": ("Oman Tax Authority (VAT)",
                          "VAT Law, Royal Decree 121/2020. Ask whether your inputs and outputs are "
                          "standard-rated, zero-rated or exempt; this decides how much input VAT is "
                          "recoverable."),
    "customs_duty_general": ("Oman Customs (Royal Oman Police)",
                             "The GCC Common Customs Tariff rate for each HS code of the equipment "
                             "and imported raw materials."),
    "customs_industrial_exemption": ("Oman Customs / Ministry of Commerce, Industry and Investment "
                                     "Promotion",
                                     "Apply for the industrial exemption for machinery, spare parts and "
                                     "raw materials once the industrial licence is issued."),
    "manufacturing_tax_exemption": ("Oman Tax Authority / Invest Oman",
                                    "Eligibility for the manufacturing exemption depends on the "
                                    "licence and the activity; ask for written confirmation."),
    "employer_social_insurance_omani": ("Social Protection Fund",
                                        "Employer contribution rates for Omani staff under the "
                                        "Social Protection Law."),
    "fx_usd_omr": ("Central Bank of Oman", "The OMR is pegged to the USD; the CBO publishes the rate."),
    "elec_nonresidential_flat": ("Authority for Public Services Regulation (APSR) / your electricity "
                                 "supply company",
                                 "APSR Decision 44/2024 (effective 1 Jan 2025) sets the flat rate for "
                                 "non-residential accounts up to 100 MWh/yr. A production plant almost "
                                 "always uses more: use the Cost Reflective Tariff instead."),
    "elec_cost_reflective": ("Nama Electricity Supply (or the zone's licensed supplier, e.g. in Duqm "
                             "or Dhofar) under APSR rules",
                             "Ask for the current-year CRT statement of charges for your connection "
                             "voltage and the tariff option (variable, fixed seasonal or fixed "
                             "non-seasonal). Give your expected annual MWh and peak load; convert "
                             "baisa/kWh to OMR/kWh (÷ 1000)."),
    "elec_bst_2026": ("Nama Power & Water Procurement (OPWP)",
                      "OPWP publishes the bulk supply tariff for the year (MIS and Dhofar tables by "
                      "month and time band). It is the generation part of the CRT only: add the "
                      "network and supply charge from your supplier."),
    "elec_crt_network_charge": ("Nama Electricity Supply (or the zone's licensed supplier)",
                                "Read the transmission, distribution and supply charges for your "
                                "connection voltage from the current CRT statement of charges or "
                                "your supply offer; convert baisa/kWh to OMR/kWh (÷ 1000)."),
    "water_commercial": ("Nama Water Services, or the zone water provider (e.g. Majis in Sohar)",
                         "Ask for the industrial or commercial water tariff and connection charge at "
                         "your plot; zone providers may price process water differently."),
    "wastewater_commercial": ("Nama Water Services / zone operator",
                              "Ask for wastewater tariff and trade-effluent conditions."),
    "natural_gas_industrial": ("Ministry of Energy and Minerals (gas allocation) / Integrated Gas "
                               "Company",
                               "Industrial gas is allocated by agreement. Submit a gas-allocation "
                               "request with annual and peak demand; use the price in the offer "
                               "(USD/MMBtu)."),
    "lpg_industrial": ("Licensed LPG distributors in Oman",
                       "Ask for a delivered bulk price in OMR/t for your monthly tonnage, and whether storage "
                       "vessels and the vaporiser are included."),
    "lpg_oman_bulk": ("National Gas Company, Muscat Gases or another licensed LPG distributor",
                      "Ask for the delivered bulk price in OMR/t for your monthly tonnage; it is negotiated."),
    "lpg_cp_propane": ("Saudi Aramco contract price (monthly)", "Read the month's propane price (USD/t) from a trade "
                       "publication; it is an export reference, not an Oman tariff."),
    "lpg_cp_butane": ("Saudi Aramco contract price (monthly)", "As above, butane."),
    "lpg_filler_2017": ("Ministry of Energy and Minerals", "Ask whether the 2017 price to cylinder-filling companies "
                        "still applies and whether factories can buy at it."),
    "land_sezad_heavy": ("SEZAD (Duqm)", "Ask the zone for the current land lease rate for your "
                         "land-use class and plot size; the published figure is dated."),
    "land_sezad_medium": ("SEZAD (Duqm)", "As above, medium-industry class."),
    "land_sezad_light": ("SEZAD (Duqm)", "As above, light-industry class."),
    "land_madayn_industrial": ("Madayn (Public Establishment for Industrial Estates)",
                               "Ask the estate for the current usufruct rent and any service charges."),
    "land_sohar_fz": ("OPAZ / Sohar Freezone", "Request a land-lease quotation for your plot area."),
    "land_salalah_fz": ("OPAZ / Salalah Free Zone", "Request a land-lease quotation for your plot area."),
    "land_mazunah_fz": ("OPAZ / Al Mazunah Free Zone", "Request a land-lease quotation for your plot area."),
    "fz_tax_exemption_base_years": ("OPAZ one-stop shop / Tax Authority",
                                    "Read the Law of Special Economic Zones and Free Zones (RD 38/2025) and its "
                                    "Executive Regulation (OPAZ Decision 81/2026) in the Official Gazette; ask "
                                    "the one-stop shop which period applies to your licence."),
    "fz_tax_exemption_extension_years": ("OPAZ one-stop shop / Ministry of Finance",
                                         "Ask whether your activity is of a special nature (Art. 41) and the "
                                         "conditions for an extension."),
    "fz_tax_exemption_max_extensions": ("OPAZ one-stop shop", "As above."),
    "fz_strategic_min_investment": ("OPAZ (Board of Directors)",
                                    "Ask whether the project can be classed as a strategic enterprise "
                                    "(Executive Regulation Art. 37) and which benefits the Board would propose."),
    "fz_strategic_rent_exemption_years": ("OPAZ (Board) / Council of Ministers",
                                          "Ask for the land-rent exemption period that could be proposed."),
    "fz_strategic_omanisation_exemption_years": ("OPAZ (Board) / Council of Ministers",
                                                 "Ask for the Omanisation exception period that could be proposed."),
    "omanisation_min_sohar_fz": ("SOHAR Port and Freezone (one-stop shop)",
                                 "Confirm the Omanisation percentages in the current Freezone Rules & "
                                 "Regulations and how they apply to new licences under the 2025 law."),
    "omanisation_sohar_fz_ext1": ("SOHAR Port and Freezone", "As above (25 % tier)."),
    "omanisation_sohar_fz_ext2": ("SOHAR Port and Freezone", "As above (35 % tier)."),
    "omanisation_sohar_fz_ext3": ("SOHAR Port and Freezone", "As above (50 % tier)."),
    "omanisation_min_salalah_fz": ("Salalah Free Zone Company", "Ask for the required Omanisation percentage in "
                                   "writing (sources quote 10 % and 20 %)."),
    "omanisation_min_mazunah_fz": ("OPAZ / Al Mazunah Free Zone", "Confirm the required Omanisation percentage."),
    "omanisation_min_sezad": ("SEZAD / OPAZ", "Confirm the Omanisation percentage required in the Duqm SEZ."),
    "elec_sezad_industrial_2019": ("SEZAD / the Duqm electricity supplier",
                                   "The published 2019 rate is dated; ask for the current tariff."),
}

CATEGORY_DEFAULT = ("The authority or provider named as the source",
                    "Ask for the current published figure in writing and note the date.")

BASIS_EXPLAINED = {
    "verified": "Official: taken from the responsible authority's own published page or document.",
    "verified_secondary": "Published secondary summary (e.g. a Big-4 tax guide or a newspaper report "
                          "of an official decision). Credible, but not the official text: confirm it.",
    "outdated": "Official but dated: the authority published it, but it may have changed. Confirm.",
    "unavailable": "Not published: no public figure was found. The tool will not guess it; you must "
                   "enter your own value (quotation, offer or estimate).",
    "user_supplied": "Entered by the user: an estimate or quotation, not an official figure.",
}


def how_to_obtain(param: dict) -> dict:
    who, what = HOW_TO_OBTAIN.get(param["id"], CATEGORY_DEFAULT)
    link = param.get("source_url") or ""
    if param["id"].startswith("elec_") and not link:
        link = APSR_PORTAL
    return {"who": who, "what": what, "link": link}
