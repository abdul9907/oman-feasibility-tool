"""Oman environmental limits used by the Environmental Assessment panel, with their sources.

Every limit below was read from the cited document on 7 Dec 2026. The English texts on FAOLEX and oman.om are
unofficial translations: the Arabic text in the Official Gazette prevails, and the Environment Authority
(established by Royal Decree 106/2020; formerly the Ministry of Environment and Climate Affairs) issues the
permit conditions for each plant, which can be stricter. Values here are for screening only.
"""
from __future__ import annotations

RETRIEVED = "2026-12-07"

SOURCES = {
    "MD118_2004": dict(
        title="Ministerial Decision 118/2004, Regulations for Air Pollution Control from Stationary Sources "
              "(issued 7 Aug 2004), Annex: maximum allowable emission limits and minimum stack heights",
        url="https://faolex.fao.org/docs/pdf/oma097375E.pdf",
        alt_url=("https://oman.om/docs/default-source/environment-strategies-and-policies/"
                 "ministerial-decision-no-11804-on-the-control-of-air-pollution.pdf?sfvrsn=efe65942_2"),
        status="Sourced (unofficial English translation)",
        note="Limits are given in g/m³ without stated reference conditions; the translator's note says 0 °C "
             "may be used. Confirm reference O₂ and moisture basis with the Environment Authority."),
    "MD159_2005": dict(
        title="Ministerial Decision 159/2005, Bylaws for discharging liquid waste to the marine environment "
              "(19 June 2005), Annex 1",
        url="https://faolex.fao.org/docs/pdf/oma097378E.pdf", alt_url="",
        status="Sourced (unofficial English translation)", note=""),
    "MD41_2017": dict(
        title="Ministerial Decision 41/2017, ambient air quality standards (as quoted in the SEZAD Duqm technical "
              "note ENV/ADV/2018/01)",
        url="https://duqm.gov.om/upload/files/air-quality-protection.pdf", alt_url="",
        status="Sourced (secondary: SEZAD technical note quoting the decision)",
        note="Ambient standards apply to ground-level air quality and need a dispersion study (EIA) to check."),
    "RD114_2001": dict(
        title="Royal Decree 114/2001, Law on the Conservation of the Environment and Pollution Prevention",
        url="https://www.iea.org/policies/12294-royal-decree-1142001-the-law-on-the-conservation-of-the-"
            "environment-and-pollution-prevention", alt_url="",
        status="Framework law (text not read here)",
        note="Requires environmental permits before construction and operation."),
    "RD106_2020": dict(
        title="Royal Decree 106/2020, establishing the Environment Authority",
        url="https://faolex.fao.org/en/documents/LEX-FAOC203181/royal-decree-no-106-2020-establishing-the-environment-author-omn-2020",
        alt_url="", status="Sourced (FAOLEX record)", note=""),
    "IPCC_2006": dict(
        title="2006 IPCC Guidelines for National Greenhouse Gas Inventories, Vol. 2 Energy, Ch. 2, Table 2.2: "
              "default CO₂ emission factor for natural gas 56,100 kg/TJ",
        url="https://www.ipcc-nggip.iges.or.jp/public/2006gl/pdf/2_Volume2/V2_2_Ch2_Stationary_Combustion.pdf",
        alt_url="", status="International default factor",
        note="Also used for LPG: 63,100 kg/TJ and 47.3 TJ/Gg (IPCC 2006, Tables 2.2 and 1.2)."),
    "PWP_2025": dict(
        title="Nama Power and Water Procurement, 7-Year Statement 2025-2031 (issue 19), section 2.4, p. 25: "
              "0.386 t CO₂/MWh for power generation in 2024",
        url="https://www.omanpwp.om/storage/files/1/7-year-statement/69e47d33d1c1d.pdf", alt_url="",
        status="Official source",
        note="Generation only: network losses are not included. The company projects 0.253 t/MWh by 2031 as "
             "renewable power grows."),
    "MD48_2017": dict(
        title="Ministerial Decision 48/2017, Regulations for Organizing Environmental Permitting (Art. 3 and Annex 1)",
        url="https://faolex.fao.org/docs/pdf/oma130995E.pdf", alt_url="",
        status="Sourced (unofficial English translation)",
        note="Category A needs an environmental impact assessment (EIA) study; category B needs the application "
             "form only, if the site is in an industrial estate, free zone or industrial port. A permit is valid "
             "for up to three years."),
    "OPAZ17_2021": dict(
        title="OPAZ Decision 17/2021, Controls Regulating Environmental Permits in Special Economic Zones and Free "
              "Zones (18 March 2021)",
        url="https://opaz.gov.om/upload/files/en-regulations-for-the-regulation-of-issuance-of-environmental-permits.pdf",
        alt_url="", status="Sourced (official English text)",
        note="First category: environmental and social impact assessment (ESIA). Second: environmental management "
             "plan. Third: general conditions. The zone can ask for an ESIA for any project it judges high risk."),
}

GRID_TCO2_PER_MWH = 0.386        # PWP 7-Year Statement 2025-2031, p. 25 (generation, 2024)

# MD 48/2017 Annex 1: activities found in the published lists, by process family -> (category, wording in the Annex).
# A family that is not listed here gets no category: the tool then says so instead of guessing.
MD48_CATEGORY = {
    "cement": ("A", "Manufacture of all kinds of cements"),
    "concrete": ("A", "Manufacture of other articles of concrete or cement"),
    "urea": ("A", "Manufacture of urea"), "ammonia": ("A", "Manufacture of nitrogenous fertilizers"),
    "green_ammonia": ("A", "Manufacture of nitrogenous fertilizers"),
    "ammonium_sulphate": ("A", "Manufacture of nitrogenous fertilizers"),
    "sulfuric_acid": ("A", "Manufacture of inorganic acids except nitric acid"),
    "syngas_methanol": ("A", "Manufacture of basic organic chemicals"),
    "refining_distillation": ("A", "Refineries and fuel production"),
    "air_separation": ("A", "Manufacture of industrial gases"), "hydrogen": ("A", "Manufacture of industrial gases"),
    "co2_recovery": ("A", "Manufacture of industrial gases"),
    "agro_dry_formulation": ("A", "Manufacture of fungicides and herbicides"),
    "agro_liquid_formulation": ("A", "Manufacture of insecticides, fungicides and herbicides"),
    "chlor_alkali": ("A", "Manufacture of alkalis"),
    "pharma_solid": ("A", "Manufacture of pharmaceuticals for human use"),
    "sterile_liquids": ("A", "Manufacture of pharmaceuticals for human use"),
    "metals": ("A", "Iron and steel production, non-ferrous smelting and casting"),
    "lime_calcination": ("B", "Manufacture of quicklime, slaked lime and hydraulic lime"),
    "lime_hydration": ("B", "Manufacture of quicklime, slaked lime and hydraulic lime"),
    "bottling": ("B", "Production and bottling of mineral water"),
    "polymer_processing": ("B", "Manufacture of plastic products"),
}
# OPAZ Decision 17/2021 Appendix 1, first category: "oil refineries and chemical/petrochemical industries"
OPAZ_FIRST = {"urea", "ammonia", "green_ammonia", "ammonium_sulphate", "sulfuric_acid", "syngas_methanol",
              "refining_distillation", "chlor_alkali", "hydrogen_peroxide", "agro_dry_formulation",
              "agro_liquid_formulation", "biodiesel"}
OPAZ_ZONES = {"sezad_duqm", "sohar_fz", "salalah_fz", "mazunah_fz"}

# MD 118/2004 Annex, maximum allowable emission limits at the stack, g/m³ (stored as mg/m³ = g/m³ × 1000)
# category -> [(pollutant key, label, limit mg/m³, note)]
AIR_LIMITS: dict[str, dict] = {
    "general": dict(label="All sources (general)", rows=[
        ("dust", "Grit and dust (< 76 µm)", 50.0, ""),
    ], note="Dark smoke: not darker than Ringelmann shade 1 (20 % opacity)."),
    "lime": dict(label="Lime manufacture", rows=[
        ("dust_kiln", "Particulates, kiln", 100.0, ""),
        ("dust_slaking", "Particulates, slaking (hydration)", 100.0, ""),
        ("co", "Carbon monoxide", 50.0, ""),
        ("dust_ancillary", "Particulates, ancillary (crushing, handling)", 50.0, ""),
    ]),
    "cement": dict(label="Cement manufacture", rows=[
        ("dust_kiln", "Particulates", 100.0, ""),
        ("so2", "Sulphur dioxide", 35.0, ""),
    ]),
    "fertilizer": dict(label="Fertilizer (urea / ammonia) plants", rows=[
        ("nh3", "Ammonia", 20.0, ""),
        ("dust_urea", "Urea particulates", 50.0, ""),
        ("no2", "Nitrogen dioxide", 150.0, ""),
        ("co2", "Carbon dioxide", 5000.0, "5 g/m³ as printed in the Annex"),
        ("hc", "Unburned hydrocarbons", 10.0, ""),
    ]),
    "gas_firing": dict(label="Firing sources burning natural gas (boilers, heaters, kilns, turbines)", rows=[
        ("no2", "Nitrogen dioxide", 150.0, ""),
        ("dust", "Particulates", 50.0, ""),
        ("hc", "Unburned hydrocarbons", 10.0, ""),
        ("co2", "Carbon dioxide", 5000.0, "5 g/m³ as printed in the Annex"),
    ]),
    "petrochemicals": dict(label="Petrochemical plants", rows=[
        ("hc", "Hydrocarbons", 10.0, ""),
        ("nox", "Nitrogen oxides", 150.0, ""),
        ("co", "Carbon monoxide", 50.0, ""),
        ("dust", "Total particulates", 100.0, ""),
        ("so2", "Sulphur dioxide", 35.0, ""),
    ]),
    "desalination": dict(label="Desalination plants", rows=[
        ("cl2", "Chlorine (fugitive)", 5.0, ""),
    ]),
    "aggregates": dict(label="Crushers and aggregates", rows=[
        ("dust", "Particulates", 50.0, ""),
    ]),
}

# MD 118/2004 Annex: minimum stack heights, m ("other": 2.5 × the tallest nearby building)
STACK_MIN_M = {"power_gas": ("Power plant, natural gas", 26.0), "power_diesel": ("Power plant, diesel", 35.0),
               "boiler_gas": ("Boiler, natural gas", 15.0), "boiler_diesel": ("Boiler, diesel", 20.0),
               "cement_kiln": ("Cement kiln", 40.0), "ceramic_kiln": ("Ceramic kiln", 20.0),
               "smelter": ("Smelter", 45.0), "incinerator": ("Incinerator", 15.0),
               "other": ("Other sources: 2.5 × the tallest building", None)}

# MD 159/2005 Annex 1: discharge to the marine environment (mg/L unless stated)
MARINE_LIMITS = [
    ("ph", "pH", None, (6.0, 9.0), "-"),
    ("dt", "Temperature rise above ambient", 10.0, None, "°C"),
    ("bod5", "BOD₅", 20.0, None, "mg/L"),
    ("cod", "COD", 200.0, None, "mg/L"),
    ("tss", "Total suspended solids", 30.0, None, "mg/L"),
    ("oil", "Oil and grease", 15.0, None, "mg/L"),
    ("tn", "Total nitrogen", 15.0, None, "mg/L"),
    ("no3n", "Nitrate-N", 15.0, None, "mg/L"),
    ("nh3n", "Ammoniacal nitrogen", 1.0, None, "mg/L"),
    ("tp", "Total phosphorus", 2.0, None, "mg/L"),
    ("cd", "Cadmium", 0.010, None, "mg/L"),
    ("hg", "Mercury", 0.001, None, "mg/L"),
    ("pb", "Lead", 0.08, None, "mg/L"),
    ("cu", "Copper", 0.200, None, "mg/L"),
    ("zn", "Zinc", 1.0, None, "mg/L"),
    ("fc", "Faecal coliform", 1000.0, None, "per L"),
]

# MD 41/2017 ambient air quality standards (reference only: checking them needs a dispersion study)
AMBIENT = [("SO₂", "350 µg/m³ (1 h); 150 µg/m³ (24 h)"), ("NO₂", "250 µg/m³ (1 h); 130 µg/m³ (24 h)"),
           ("O₃", "120 µg/m³ (8 h)"), ("PM10", "150 µg/m³ (24 h)"), ("PM2.5", "65 µg/m³ (24 h)"),
           ("CO", "30 mg/m³ (1 h); 10 mg/m³ (8 h)"), ("H₂S", "30 µg/m³ (1 h)"),
           ("Non-methane hydrocarbons", "160 µg/m³ (3 h)"), ("NH₃", "200 µg/m³ (24 h)")]
