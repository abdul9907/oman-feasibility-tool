"""Assumptions register: where each key external economic input of a project comes from.

Shown on the dashboard and in the PDF so a reader can see at a glance which numbers are official,
which are secondary or dated, and which are the user's own estimates or placeholders.
"""
from __future__ import annotations

import pandas as pd

from ..data.guidance import how_to_obtain
from ..data.registry import STATUS_LABEL, Registry
from ..models import Project, get_path

TAG_LABEL = {
    "user_supplied": "User-supplied estimate",
    "default": "Default assumption (typical textbook value), editable",
    "illustrative": "Illustrative placeholder: replace with a quotation",
    "ai_proposed_approved": "AI-drafted engineering estimate, approved by the user",
    "published_reference": "Published reference (textbook / literature)",
}


def _basis(tag: str | None, reg: Registry) -> tuple[str, str, str, str]:
    """(basis, source, date, link) for a provenance tag."""
    if not tag:
        return "User assumption (no source recorded)", "", "", ""
    if tag.startswith("sourced:"):
        prm = reg.get(tag.split(":", 1)[1])
        if prm:
            return (STATUS_LABEL.get(prm["status"], prm["status"]), prm["source_org"],
                    prm["date_retrieved"] or prm["effective"], prm["source_url"])
    if tag.startswith("document:"):
        src, _, pg = tag.split(":", 1)[1].rpartition(" p.")
        return "From an uploaded document, checked and approved by the user", src, f"page {pg}", ""
    if tag == "estimate:crt_initial":
        return ("Initial estimate from published tariffs (higher of OPWP 2026 bulk tariff and the 25 baisa/kWh "
                "non-residential tariff); the real CRT is higher. Replace with your Nama CRT rate",
                "OPWP BST 2026; APSR non-residential tariff", "2026-12-07", "https://omanpwp.om/public/BST/MISen.html")
    if tag.startswith("estimate:gas"):
        from ofa.data.estimates import gas_estimate
        g = gas_estimate()
        return (g["basis"], "Gulf News / Reuters (2012, 2014)", "2026-12-13", g["url"])
    if tag == "estimate:lpg_oman_bulk":
        return ("Estimate: bulk LPG price to industry in Oman stated by the chief executive of National Gas Company; "
                "subsidised and negotiated, not an official tariff. Confirm with your supplier",
                "National Gas Company SAOG results call, 26 August 2026 (transcript)", "2026-12-23",
                "https://allmind.ai/earnings/event/2957422")
    if tag == "estimate:lpg_aramco_cp":
        from ofa.data.lpg import CP_URL
        return ("Estimate: Gulf export reference price (50/50 propane and butane). Oman publishes no industrial LPG "
                "tariff. Replace with a supplier's quotation", "Saudi Aramco contract price, December 2026",
                "2026-12-23", CP_URL)
    if tag.startswith("estimate:crt"):
        return ("Estimate: OPWP 2026 bulk supply tariff for your operating hours (published) + your network and "
                "supply charge", "OPWP Bulk Supply Tariff 2026", "2026-12-07", "https://omanpwp.om/public/BST/MISen.html")
    if tag.startswith("trade:"):
        _, code, flow, country, year, date = (tag.split(":") + [""] * 6)[:6]
        return (f"Trade statistics: average {'import' if flow == 'M' else 'export'} value of {country} in {year}, HS {code}. "
                "Mixed grades, not a quotation", "UN Comtrade", date,
                f"https://comtradeplus.un.org/TradeFlow?Frequency=A&Flows={flow}&CommodityCodes={code}&Partners=0"
                f"&Reporters=all&period={year}")
    if tag.startswith("ai_draft_approved:") and "UN Comtrade" in tag:
        return ("Price inside the usual import values of its HS code (mixed grades, several countries, 2023-2024), not a quotation",
                "UN Comtrade", "2026-12-23", "https://comtradeplus.un.org")
    if tag.startswith("ai_draft_approved:"):
        return "AI-drafted, approved by the user: " + tag.split(":", 1)[1], "", "", ""
    if tag.startswith("screening:"):
        return ("Screening reference cost of this tool (no open published equation; size is an assumption to confirm). "
                "Replace it with a quotation", "Engineering estimate, CEPCI-escalated", "", "")
    if tag.startswith("correlation:"):
        from ofa.costing.correlations import CORRELATIONS
        c = CORRELATIONS.get(tag.split(":", 1)[1])
        return ("Published cost correlation (size is an assumption to confirm), CEPCI-escalated",
                c.source if c else tag, "", "https://pypi.org/project/openpytea/" if c and "OpenPyTEA" in c.where + c.source else
                "https://github.com/BioSTEAMDevelopmentGroup/biosteam")
    if tag.startswith("user_value:"):
        prm = reg.get(tag.split(":", 1)[1])
        return ("User-supplied value (no official figure available)", "Your quotation / estimate",
                "", (prm or {}).get("source_url", ""))
    if tag.startswith("incentive:"):
        return "Incentive claimed by the user (eligibility to confirm)", tag.split(":", 1)[1], "", ""
    return TAG_LABEL.get(tag, tag), "", "", ""


def register(p: Project, reg: Registry) -> pd.DataFrame:
    rows, seen = [], set()

    def add(item, value, unit, path):
        seen.add(path)
        basis, src, date, link = _basis(p.provenance.get(path), reg)
        rows.append({"Input": item, "Value": value, "Unit": unit, "Basis": basis, "Source": src,
                     "Date": date, "Link": link})

    t, f = p.tax, p.financing
    add("Corporate income tax rate", t.cit_rate, "fraction", "tax.cit_rate")
    add("Tax holiday", t.tax_holiday_years, "years", "tax.tax_holiday_years")
    add("VAT rate", t.vat_rate, "fraction", "tax.vat_rate")
    add("Customs duty rate", t.customs_duty_rate, "fraction", "tax.customs_duty_rate")
    add("Loss carry-forward", t.loss_carryforward_years, "years", "tax.loss_carryforward_years")
    if "USD" in p.fx_rates:
        add("Exchange rate", p.fx_rates["USD"], "OMR per USD", "fx_rates.USD")
    for i, m in enumerate(p.opex.materials):
        if m.category in ("Electricity", "Water", "Natural gas", "LPG") or i < 3:
            add(f"{m.name} price", m.price, f"OMR/{m.unit}", f"opex.materials[{i}].price")
    if p.opex.land_area_m2:
        add("Land rent", p.opex.land_rent_omr_m2_yr, "OMR/m²/yr", "opex.land_rent_omr_m2_yr")
    add("Product selling price", p.revenue.price, "OMR per unit", "revenue.price")
    add("Discount rate (MARR)", f.discount_rate, "fraction", "financing.discount_rate")
    if f.debt_share:
        add("Loan interest rate", f.interest_rate, "fraction", "financing.interest_rate")
    for path, tag in sorted(p.provenance.items()):     # anything else imported from a document
        if tag.startswith("document:") and path not in seen:
            try:
                val = get_path(p, path)
            except (AttributeError, IndexError, KeyError, ValueError):
                continue
            item = path.replace("capex.equipment", "Equipment").replace("opex.materials", "Material") \
                .replace("spec.", "").replace("opex.", "").replace("capex.", "").replace("_", " ")
            if path.startswith("capex.equipment["):
                item = f"Equipment: {get_path(p, path.rsplit('.', 1)[0] + '.name')}"
                unit = get_path(p, path.rsplit('.', 1)[0] + '.currency')
            elif path.startswith("opex.materials["):
                m = get_path(p, path.rsplit('.', 1)[0] + '.name')
                item, unit = f"{m}: {path.rsplit('.', 1)[1].replace('_', ' ')}", "per unit of product"
            else:
                unit = ""
            add(item, val, unit, path)
    return pd.DataFrame(rows)


def unverified_count(df: pd.DataFrame) -> int:
    official = {STATUS_LABEL["verified"]}
    return int((~df.Basis.isin(official)).sum())


__all__ = ["register", "unverified_count", "how_to_obtain"]
