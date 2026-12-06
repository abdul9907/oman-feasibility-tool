"""Assumptions register: where each key external economic input of a project comes from.

Shown on the dashboard and in the PDF so a reader can see at a glance which numbers are official,
which are secondary or dated, and which are the user's own estimates or placeholders.
"""
from __future__ import annotations

import pandas as pd

from ..data.guidance import how_to_obtain
from ..data.registry import STATUS_LABEL, Registry
from ..models import Project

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
    if tag.startswith("incentive:"):
        return "Incentive claimed by the user (eligibility to confirm)", tag.split(":", 1)[1], "", ""
    return TAG_LABEL.get(tag, tag), "", "", ""


def register(p: Project, reg: Registry) -> pd.DataFrame:
    rows = []

    def add(item, value, unit, path):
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
        if m.category in ("Electricity", "Water", "Natural gas") or i < 3:
            add(f"{m.name} price", m.price, f"OMR/{m.unit}", f"opex.materials[{i}].price")
    if p.opex.land_area_m2:
        add("Land rent", p.opex.land_rent_omr_m2_yr, "OMR/m²/yr", "opex.land_rent_omr_m2_yr")
    add("Product selling price", p.revenue.price, "OMR per unit", "revenue.price")
    add("Discount rate (MARR)", f.discount_rate, "fraction", "financing.discount_rate")
    if f.debt_share:
        add("Loan interest rate", f.interest_rate, "fraction", "financing.interest_rate")
    return pd.DataFrame(rows)


def unverified_count(df: pd.DataFrame) -> int:
    official = {STATUS_LABEL["verified"]}
    return int((~df.Basis.isin(official)).sum())


__all__ = ["register", "unverified_count", "how_to_obtain"]
