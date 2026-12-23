"""Excel input template: download, fill in offline, upload, check, calculate.

Supported input: ONLY the workbook produced by :func:`build_template` (sheet and column names are
checked). Free-form PDFs, Word reports or other spreadsheets are not read: their layout is not
predictable, and guessing values from them would put unverified numbers into the assessment.

Rules when reading
* A filled cell becomes an input with provenance ``user_supplied``.
* A blank cell keeps the tool's starting value: published default assumptions for secondary
  items, and, for tax and tariffs, the Oman database value for the chosen location.
* Critical values (capacity, price list, equipment costs, discount rate...) have no default; if
  they are blank the check lists them as missing.
"""
from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from ..defaults import new_project
from ..engine.validation import validate
from ..models import (ByProduct, CostLine, EquipmentItem, MaterialLine, Project, StaffLine, get_path,
                      set_path)

HDR = PatternFill("solid", fgColor="0F5C6E")
REQ = PatternFill("solid", fgColor="FFF3D6")
VERSION = "OFA-template-1"

# (path, label, unit / allowed values, required, help)
SCALARS: list[tuple[str, str, str, bool, str]] = [
    ("meta.name", "Project name", "text", True, ""),
    ("meta.industry", "Industry", "text", False, ""),
    ("meta.product", "Product", "text", True, ""),
    ("meta.technology", "Process technology", "text", False, ""),
    ("spec.location_id", "Location id", "see sheet 'Locations'", True,
     "Fills tax rates, tariffs and land rent from the Oman database"),
    ("spec.capacity_value", "Production capacity", "number", True, ""),
    ("spec.capacity_unit", "Capacity unit", "e.g. t/day, t/year, m3/day", True, ""),
    ("spec.hours_per_day", "Operating hours per day", "h/day", False, "default 24"),
    ("spec.days_per_year", "Operating days per year", "days/yr", False, "default 330"),
    ("spec.utilization", "Steady-state capacity utilization", "fraction 0–1", True, "e.g. 0.85"),
    ("spec.ramp_up", "Ramp-up utilizations", "comma list, e.g. 0.6, 0.8", False, "first operating years"),
    ("spec.saleable_yield", "Saleable share of production", "fraction 0–1", False, "default 1"),
    ("spec.lifetime_years", "Operating lifetime", "years", True, ""),
    ("spec.construction_years", "Construction period", "years (0–6)", True, ""),
    ("capex.construction_profile", "Construction spending profile", "comma list, e.g. 0.4, 0.6", False,
     "share of fixed capital per construction year"),
    ("capex.factor_preset", "Plant type for capital-cost factors", "solid | solid_fluid | fluid | lines", False,
     "Peters et al. Table 6-9; lines = ready-built machinery (factors of this tool)"),
    ("capex.fci_lump_sum", "Known fixed capital investment (replaces factored estimate)", "OMR", False,
     "leave blank to estimate from the equipment list"),
    ("capex.location_infrastructure", "Site infrastructure / connection costs", "OMR", False, ""),
    ("capex.land_premium", "Land premium (one-off)", "OMR", False, ""),
    ("capex.wc_method", "Working-capital method", "factor_pec | pct_fci | months_cash_opex | value", False, ""),
    ("capex.wc_value", "Working-capital value", "per method", False, ""),
    ("opex.maintenance_pct_fci", "Maintenance", "fraction of FCI per year", False, "default 0.03"),
    ("opex.insurance_pct_fci", "Insurance", "fraction of FCI per year", False, "default 0.005"),
    ("opex.overhead_pct_labour_maint", "Plant overhead", "fraction of labour + maintenance", False,
     "default 0.5"),
    ("opex.land_area_m2", "Plot area", "m²", False, ""),
    ("opex.land_rent_omr_m2_yr", "Land rent (blank = Oman database)", "OMR/m²/yr", False, ""),
    ("opex.logistics_per_unit", "Product logistics", "OMR per unit sold", False, ""),
    ("opex.logistics_fixed", "Fixed logistics", "OMR/yr", False, ""),
    ("opex.variable_pct_revenue", "Sales commission / royalties", "fraction of revenue", False, ""),
    ("user_values.elec_cost_reflective", "Electricity Cost Reflective Tariff (your quote)", "OMR/kWh", False,
     "not published in the database; needed when the plant uses > 100 MWh/yr"),
    ("user_values.natural_gas_industrial", "Natural gas price (your offer)", "USD/MMBtu", False,
     "not published; from your gas-supply offer"),
    ("user_values.lpg_industrial", "LPG price, delivered (your quotation)", "OMR/t", False,
     "only if a material line has category LPG; blank = labelled estimate from the Aramco contract price"),
    ("incentives", "Incentives you expect to qualify for", "comma list: tax_holiday, customs", False,
     "applied only for the chosen location; eligibility must be confirmed"),
    ("revenue.price", "Selling price of main product", "OMR per unit", False,
     "blank = tool reports the minimum selling price instead of NPV"),
    ("revenue.price_escalation", "Price escalation", "fraction per year", False, "0 for real terms"),
    ("revenue.cost_escalation", "Cost escalation", "fraction per year", False, "0 for real terms"),
    ("tax.cit_rate", "Corporate income tax (blank = database)", "fraction", False, ""),
    ("tax.vat_rate", "VAT (blank = database)", "fraction", False, ""),
    ("tax.customs_duty_rate", "Customs duty (blank = database)", "fraction", False, ""),
    ("tax.salvage_pct", "Salvage value at end of life", "fraction of depreciable capital", False, ""),
    ("financing.discount_rate", "Project discount rate (MARR)", "fraction", True, "e.g. 0.10"),
    ("financing.debt_share", "Debt share of TCI", "fraction", False, "default 0"),
    ("financing.interest_rate", "Loan interest rate", "fraction", False, ""),
    ("financing.tenor_years", "Loan tenor", "years", False, ""),
    ("financing.grace_years", "Grace period", "years", False, ""),
    ("financing.cost_of_equity", "Cost of equity", "fraction", False, ""),
]
LISTS = {
    "Equipment": (EquipmentItem, ["name", "cost", "currency", "quantity", "imported", "duty_exempt"],
                  "capex.equipment"),
    "Materials and utilities": (MaterialLine, ["name", "category", "specific_consumption", "unit", "price",
                                               "imported", "duty_exempt", "fixed_annual_consumption"],
                                "opex.materials"),
    "Staff": (StaffLine, ["role", "headcount", "monthly_salary", "months_per_year", "on_cost_pct"],
              "opex.staff"),
    "Other fixed costs": (CostLine, ["name", "annual_cost", "category"], "opex.other_fixed"),
    "By-products": (ByProduct, ["name", "yield_per_unit", "unit", "price"], "revenue.byproducts"),
}
LIST_HELP = {
    "Materials and utilities": "category: Raw materials | Electricity | Water | Natural gas | LPG | Other utilities | "
                               "Packaging | Other variable. specific_consumption is per unit of product. Leave "
                               "price blank for Electricity / Water / Natural gas / LPG to use the Oman database.",
    "Equipment": "cost = purchased, delivered cost per item, ex-VAT; currency OMR or USD.",
    "Staff": "monthly_salary in OMR; on_cost_pct = employer social insurance etc. as a fraction.",
    "Other fixed costs": "annual_cost in OMR/yr.",
    "By-products": "yield_per_unit = by-product units per unit of main product; price in OMR per by-product unit.",
}


def _fmt(v: Any) -> Any:
    if isinstance(v, list):
        return ", ".join(f"{x:g}" if isinstance(x, (int, float)) else str(x) for x in v)
    return v


def _get(p: Project, path: str):
    if path.startswith("user_values."):
        return p.user_values.get(path.split(".", 1)[1])
    if path == "incentives":
        return p.incentives_claimed.get(p.spec.location_id or "", []) or None
    return get_path(p, path)


def build_template(p: Project | None = None, locations: list[dict] | None = None) -> bytes:
    """Blank template (p = None) or one pre-filled with an existing project's inputs."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    for line in [
        "Oman Industrial Feasibility Assistant: project input template (" + VERSION + ")",
        "",
        "1. Fill the sheet 'Project' (column D). Yellow rows are required.",
        "2. Fill the list sheets (Equipment, Materials and utilities, Staff, ...): one row per item.",
        "3. Leave a cell blank to use the tool's default or the Oman database value for your location.",
        "4. Upload the file on the page 'Upload template or PDF'. The tool lists missing or invalid inputs,",
        "   then runs the same calculation engine and can produce the PDF report.",
        "",
        "Only this template is read automatically. PDFs, Word files or other spreadsheets are not parsed.",
        "Money is in Omani rial (OMR); rates are fractions (0.15 = 15 %).",
    ]:
        ws.append([line])
    ws["A1"].font = Font(bold=True, size=13)
    ws.column_dimensions["A"].width = 110

    ws = wb.create_sheet("Project")
    ws.append(["Input", "Unit / allowed values", "Required", "Value", "Help", "path (do not edit)"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HDR
    for path, label, unit, req, hlp in SCALARS:
        v = _fmt(_get(p, path)) if p is not None else None
        ws.append([label, unit, "yes" if req else "", v, hlp, path])
        if req:
            for c in ws[ws.max_row][:4]:
                c.fill = REQ
    for col, w in zip("ABCDEF", (48, 34, 9, 22, 52, 30)):
        ws.column_dimensions[col].width = w

    for sheet, (_cls, cols, path) in LISTS.items():
        ws = wb.create_sheet(sheet)
        ws.append(cols)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), HDR
        if p is not None:
            for item in get_path(p, path):
                ws.append([getattr(item, k) for k in cols])
        ws.cell(row=1, column=len(cols) + 2, value=LIST_HELP.get(sheet, "")).font = Font(italic=True)
        for i in range(1, len(cols) + 1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = 22
        if sheet == "Materials and utilities":
            dv = DataValidation(type="list", formula1='"Raw materials,Electricity,Water,Natural gas,LPG,'
                                'Other utilities,Packaging,Other variable"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add("B2:B200")

    ws = wb.create_sheet("Locations")
    ws.append(["location id", "name"])
    for loc in locations or []:
        ws.append([loc["id"], loc["name"]])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 18, 60
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _num(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, (int, float)):
        return v
    return float(str(v).replace(",", "").strip())


def _bool(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "y")


def read_template(data: bytes) -> tuple[Project, list[str], list[str]]:
    """Return (project, problems, filled_paths). Problems = unreadable cells and missing inputs."""
    wb = load_workbook(io.BytesIO(data), data_only=True)
    if "Project" not in wb.sheetnames:
        raise ValueError("Not a template from this tool: sheet 'Project' is missing")
    p = new_project("Uploaded project")
    problems, filled = [], []
    incentives: list[str] = []
    known = {s[0]: s for s in SCALARS}
    ws = wb["Project"]
    header = [c.value for c in ws[1]]
    if "path (do not edit)" not in header or "Value" not in header:
        raise ValueError("Not a template from this tool: columns of sheet 'Project' were changed")
    ip, iv = header.index("path (do not edit)"), header.index("Value")
    for row in ws.iter_rows(min_row=2, values_only=True):
        path, val = row[ip], row[iv]
        if path not in known or val is None or (isinstance(val, str) and not val.strip()):
            continue
        if path.startswith("user_values."):
            try:
                p.user_values[path.split(".", 1)[1]] = float(_num(val))
                filled.append(path)
            except (TypeError, ValueError):
                problems.append(f"'{known[path][1]}': cannot read '{val}' as a number")
            continue
        if path == "incentives":
            incentives = [x.strip() for x in str(val).split(",") if x.strip()]
            filled.append(path)
            continue
        cur = get_path(p, path)
        try:
            if isinstance(cur, list) or path in ("spec.ramp_up", "capex.construction_profile"):
                v = [float(x) for x in str(val).replace(";", ",").split(",") if x.strip()]
            elif path in ("spec.lifetime_years", "spec.construction_years", "financing.tenor_years",
                          "financing.grace_years"):
                v = int(_num(val))
            elif path.startswith("meta.") or path in ("spec.capacity_unit", "spec.location_id",
                                                      "capex.factor_preset", "capex.wc_method"):
                v = str(val).strip()
            else:
                v = float(_num(val))
        except (TypeError, ValueError):
            problems.append(f"'{known[path][1]}': cannot read '{val}' as {known[path][2]}")
            continue
        set_path(p, path, v)
        p.provenance[path] = "user_supplied"
        filled.append(path)
    for sheet, (cls, cols, path) in LISTS.items():
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        hdr = [c.value for c in ws[1]][:len(cols)]
        if hdr != cols:
            problems.append(f"Sheet '{sheet}': column headings were changed; sheet skipped")
            continue
        items = []
        for n, row in enumerate(ws.iter_rows(min_row=2, max_col=len(cols), values_only=True), start=2):
            if all(x is None or str(x).strip() == "" for x in row):
                continue
            d = dict(zip(cols, row))
            try:
                kw = {}
                for k, x in d.items():
                    ftype = cls.__dataclass_fields__[k].type
                    if x is None or str(x).strip() == "":
                        continue
                    if "bool" in str(ftype):
                        kw[k] = _bool(x)
                    elif "int" in str(ftype) and "Optional" not in str(ftype):
                        kw[k] = int(_num(x))
                    elif "float" in str(ftype):
                        kw[k] = float(_num(x))
                    else:
                        kw[k] = str(x).strip()
                if sheet == "Materials and utilities" and "price" not in kw:
                    kw["price"] = None
                items.append(cls(**kw))
            except (TypeError, ValueError) as e:
                problems.append(f"Sheet '{sheet}', row {n}: {e}")
        set_path(p, path, items)
        base = path
        for i, it in enumerate(items):
            if sheet == "Materials and utilities" and it.price is not None:
                p.provenance[f"{base}[{i}].price"] = "user_supplied"
        if items:
            filled.append(path)
    if incentives and p.spec.location_id:
        p.incentives_claimed[p.spec.location_id] = incentives
    if p.capex.construction_profile and len(p.capex.construction_profile) != p.spec.construction_years:
        p.capex.construction_profile = [1.0 / max(p.spec.construction_years, 1)] * max(p.spec.construction_years, 1)
    for path, label, _u, req, _h in SCALARS:
        if req and path not in filled:
            problems.append(f"Required input missing: {label}")
    return p, problems, filled


def check(p: Project) -> tuple[list[str], list[str]]:
    """Engine validation of the uploaded project (errors block the calculation)."""
    return validate(p)
