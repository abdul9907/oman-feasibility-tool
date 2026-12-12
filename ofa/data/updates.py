"""Update the Oman database from an uploaded file, so new regulations and tariffs reach every assessment.

Supported uploads
* **Update workbook** (``.xlsx``) made by :func:`update_workbook` (current values pre-filled; type the new value
  and its source), or any sheet/CSV with an ``id`` or ``name`` column and a ``value`` / ``new value`` column.
* **CSV** (``.csv``) with the same columns.
* **JSON**: a full database export from this tool, or ``{"parameters": [{"id": ..., "value": ...}, ...]}``.
* **PDF or text** (a circular, decision, tariff schedule): each line is searched for the parameters the tool
  knows (keywords + a value in the right unit). These are proposals with the page and line they came from; the
  user ticks the ones to apply.

Every change passes the database integrity rules (an official status needs a source organisation, URL and
retrieval date) and is written to the change log. Units are converted where the meaning is unambiguous
(fraction ↔ %, baisa ↔ OMR, RO/MWh → OMR/kWh). A value with a unit that cannot be converted is refused.
"""
from __future__ import annotations

import csv
import datetime as _dt
import difflib
import io
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Optional

from .registry import STATUSES, DataIntegrityError, Registry, check_integrity

META = ("status", "source_org", "source_url", "date_retrieved", "effective", "conditions", "limitations")


@dataclass
class Change:
    target: str                    # "param" | "incentive"
    id: str                        # parameter id, or "<location_id>/<incentive_id>"
    name: str
    old_value: Optional[float]
    new_value: Optional[float]
    unit: str
    fields: dict = field(default_factory=dict)    # all fields to write (value + metadata)
    origin: str = ""               # "row 5" / "p.2: <line>"
    note: str = ""                 # conversion done, warnings
    error: str = ""                # why it cannot be applied (integrity, unit)
    confidence: str = "exact"      # exact | name match | document

    def to_dict(self):
        return asdict(self)


# ------------------------------------------------------------------------------------------- units
def _norm_unit(u: str) -> str:
    return (u or "").strip().lower().replace(" ", "").replace("³", "3").replace("²", "2").replace("ro/", "omr/")


def convert(value: float, from_unit: str, to_unit: str) -> tuple[Optional[float], str]:
    """Convert ``value`` from the uploaded unit to the database unit. Returns (value, note); value None if the
    units are incompatible. A blank ``from_unit`` means "same as the database"."""
    a, b = _norm_unit(from_unit), _norm_unit(to_unit)
    if not a or a == b or b.startswith(a) or a.startswith(b):
        return value, ""
    if a in ("fraction", "decimal") and b.startswith("%"):
        return value * 100, "converted fraction → %"
    if a.startswith("%") and b in ("fraction", "decimal"):
        return value / 100, "converted % → fraction"
    if a.startswith("baisa/") and b.startswith("omr/") and b.split("/", 1)[1].startswith(a.split("/", 1)[1]):
        return value / 1000, "converted baisa → OMR (÷ 1000)"
    if a.startswith("omr/mwh") and b.startswith("omr/kwh"):
        return value / 1000, "converted RO/MWh → OMR/kWh (÷ 1000)"
    if a.startswith("baisa/kwh") and b.startswith("ro/mwh"):
        return value, ""
    if a.startswith("omr/kwh") and b.startswith("omr/mwh"):
        return value * 1000, "converted OMR/kWh → RO/MWh (× 1000)"
    return None, f"unit '{from_unit}' cannot be converted to '{to_unit}'"


# ------------------------------------------------------------------------------------------- matching
def _match_param(reg: Registry, pid: str, name: str) -> tuple[Optional[dict], str]:
    if pid:
        prm = reg.get(pid.strip())
        if prm:
            return prm, "exact"
    if name:
        key = name.strip().lower()
        params = reg.parameters()
        for prm in params:
            if prm["name"].lower() == key:
                return prm, "exact"
        names = {prm["name"].lower(): prm for prm in params}
        best = difflib.get_close_matches(key, list(names), n=1, cutoff=0.85)
        if best:
            return names[best[0]], "name match"
    return None, ""


def _num(x) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return None if x != x else float(x)
    s = str(x).strip().replace(",", "")
    if s == "" or s.lower() in ("none", "nan", "n/a", "-"):
        return None
    m = re.match(r"^[-+]?\d+(\.\d+)?", s)
    if not m:
        raise ValueError(f"'{x}' is not a number")
    return float(m.group(0))


def _clean(x) -> str:
    return "" if x is None or (isinstance(x, float) and x != x) else str(x).strip()


ALIASES = {"source_org": ("source_org", "source org", "source organisation", "source organization", "source"),
           "source_url": ("source_url", "source url", "source link", "link", "url"),
           "date_retrieved": ("date_retrieved", "date retrieved", "retrieved"),
           "effective": ("effective", "effective date"), "conditions": ("conditions",),
           "limitations": ("limitations", "notes"), "status": ("status",)}


def _meta(low: dict, k: str) -> str:
    for a in ALIASES.get(k, (k,)):
        v = _clean(low.get(a))
        if v:
            return v
    return ""


def _status_for(cur: dict, given: str, has_source: bool) -> str:
    if given in STATUSES:
        return given
    label = {"official source": "verified", "official": "verified", "secondary": "verified_secondary",
             "user": "user_supplied", "estimate": "user_supplied", "outdated": "outdated"}
    for k, v in label.items():
        if given and given.lower().startswith(k):
            return v
    if not has_source:
        return "user_supplied"
    return cur["status"] if cur["status"] in ("verified", "verified_secondary") else "verified_secondary"


def change_from_row(reg: Registry, row: dict, origin: str) -> Optional[Change]:
    """One uploaded row → a proposed change (None when the row changes nothing)."""
    low = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    pid = _clean(low.get("id") or low.get("parameter id"))
    name = _clean(low.get("name") or low.get("parameter"))
    if not pid and not name:
        return None
    loc_id, inc_id = _clean(low.get("location_id")), _clean(low.get("incentive_id"))
    if loc_id and inc_id:
        return _incentive_change(reg, loc_id, inc_id, low, origin)
    prm, how = _match_param(reg, pid, name)
    if prm is None:
        return Change("param", pid or name, name or pid, None, None, "", origin=origin,
                      error="No parameter with this id or name in the database")
    raw = low.get("new value", low.get("new_value", low.get("value")))
    try:
        v = _num(raw)
    except ValueError as e:
        return Change("param", prm["id"], prm["name"], prm["value"], None, prm["unit"], origin=origin, error=str(e))
    unit_in = _clean(low.get("new unit") or low.get("unit"))
    note = ""
    if v is not None:
        v, note = convert(v, unit_in, prm["unit"])
        if v is None:
            return Change("param", prm["id"], prm["name"], prm["value"], None, prm["unit"], origin=origin,
                          error=note, confidence=how)
    f = {}
    if v is not None and v != prm["value"]:
        f["value"] = v
    for k in META:
        nv = _meta(low, k)
        if nv and nv != (prm.get(k) or ""):
            f[k] = nv
    if not f:
        return None
    has_src = bool((f.get("source_org") or prm.get("source_org")) and (f.get("source_url") or prm.get("source_url")))
    if "value" in f and "status" not in f:
        f["status"] = _status_for(prm, "", bool(f.get("source_url") or f.get("source_org")) and has_src)
    elif "status" in f:
        f["status"] = _status_for(prm, f["status"], has_src)
    if "value" in f and prm["status"] == "unavailable" and "limitations" not in f:
        f["limitations"] = (f"Value supplied by a database update file on {_dt.date.today().isoformat()} "
                            "(no published figure existed before).")
    if "value" in f and "date_retrieved" not in f and f.get("status") != "user_supplied":
        f["date_retrieved"] = _dt.date.today().isoformat()
    ch = Change("param", prm["id"], prm["name"], prm["value"], f.get("value", prm["value"]), prm["unit"], f,
                origin, note, confidence=how)
    try:
        check_integrity({**prm, **f})
    except DataIntegrityError as e:
        ch.error = str(e)
    return ch


def _incentive_change(reg: Registry, loc_id: str, inc_id: str, low: dict, origin: str) -> Change:
    loc = reg.location(loc_id)
    inc = next((i for i in (loc or {}).get("incentives", []) if i["id"] == inc_id), None)
    if inc is None:
        return Change("incentive", f"{loc_id}/{inc_id}", inc_id, None, None, "", origin=origin,
                      error="No such location / incentive")
    try:
        v = _num(low.get("new value", low.get("value")))
    except ValueError as e:
        return Change("incentive", f"{loc_id}/{inc_id}", inc["name"], inc["value"], None, inc["unit"], origin=origin,
                      error=str(e))
    f = {}
    if v is not None and v != inc["value"]:
        f["value"] = v
    for k in ("conditions", "source_org", "source_url", "date_retrieved"):
        nv = _meta(low, k)
        if nv and nv != inc.get(k):
            f[k] = nv
    if "value" in f and "date_retrieved" not in f:
        f["date_retrieved"] = _dt.date.today().isoformat()
    return Change("incentive", f"{loc_id}/{inc_id}", f"{loc['name']}: {inc['name']}", inc["value"],
                  f.get("value", inc["value"]), inc["unit"], f, origin) if f else None


# ------------------------------------------------------------------------------------------- readers
def _rows_xlsx(data: bytes) -> list[tuple[str, dict]]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        if ws.title.lower().startswith(("instruction", "read me", "readme")):
            continue
        rows = list(ws.iter_rows(values_only=True))
        hdr_i = next((i for i, r in enumerate(rows[:10])
                      if r and any(str(c or "").strip().lower() in ("id", "name", "parameter") for c in r)), None)
        if hdr_i is None:
            continue
        hdr = [str(c or "").strip() for c in rows[hdr_i]]
        for j, r in enumerate(rows[hdr_i + 1:], start=hdr_i + 2):
            if r and any(c not in (None, "") for c in r):
                out.append((f"{ws.title} row {j}", dict(zip(hdr, r))))
    return out


def _rows_csv(text: str) -> list[tuple[str, dict]]:
    rd = csv.DictReader(io.StringIO(text))
    return [(f"row {i}", r) for i, r in enumerate(rd, start=2)]


def _changes_json(reg: Registry, text: str) -> list[Change]:
    data = json.loads(text)
    params = data.get("parameters") if isinstance(data, dict) else data
    if not isinstance(params, list):
        raise ValueError("JSON must hold a 'parameters' list (a database export) or a list of {id, value}")
    out = []
    for i, prm in enumerate(params):
        if not isinstance(prm, dict):
            continue
        row = dict(prm)
        ch = change_from_row(reg, row, f"parameter {i + 1}")
        if ch is not None:
            out.append(ch)
    if isinstance(data, dict):
        for loc in data.get("locations") or []:
            cur = reg.location(loc.get("id", ""))
            for inc in loc.get("incentives") or []:
                ch = change_from_row(reg, {"id": "x", "location_id": loc.get("id"), "incentive_id": inc.get("id"),
                                           **{k: inc.get(k) for k in ("value", "conditions", "source_org",
                                                                      "source_url", "date_retrieved")}},
                                     f"location {loc.get('id')}") if cur else None
                if ch is not None:
                    out.append(ch)
    return out


def read_update_file(reg: Registry, data: bytes, filename: str) -> list[Change]:
    """Changes proposed by an uploaded update file (xlsx, csv, json). PDFs go through :func:`scan_document`."""
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext in ("xlsx", "xlsm"):
        rows = _rows_xlsx(data)
    elif ext == "csv":
        rows = _rows_csv(data.decode("utf-8-sig"))
    elif ext == "json":
        return _changes_json(reg, data.decode("utf-8"))
    else:
        raise ValueError(f"Unsupported file type '.{ext}': use .xlsx, .csv, .json or .pdf")
    out = []
    for origin, row in rows:
        ch = change_from_row(reg, row, origin)
        if ch is not None:
            out.append(ch)
    return out


# ------------------------------------------------------------------------------------------- documents
NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
UNIT_RX = {
    "%": re.compile(NUM + r"\s*(%|per\s?cent)", re.I),
    "years": re.compile(NUM + r"\s*(years?|yrs?)\b", re.I),
    "OMR/kWh": re.compile(NUM + r"\s*(baisa|bz|omr|r\.?o\.?)\s*(?:/|per)\s*(kwh|mwh)\b", re.I),
    "OMR/m³": re.compile(NUM + r"\s*(baisa|omr|r\.?o\.?)\s*(?:/|per)\s*(m3|m³|cubic\s+met(?:re|er))", re.I),
    "OMR/m²/yr": re.compile(NUM + r"\s*(baisa|omr|r\.?o\.?)\s*(?:/|per)\s*(m2|m²|sq\.?\s?m|square\s+met(?:re|er))",
                            re.I),
    "USD/MMBtu": re.compile(r"(?:usd|us\$|\$)\s*" + NUM + r"\s*(?:/|per)\s*mmbtu|" + NUM +
                            r"\s*(?:usd|us\$|\$)\s*(?:/|per)\s*mmbtu", re.I),
    "OMR per USD": re.compile(r"\b(0\.38\d*)\b"),
}
# parameter id -> (keyword regex that must appear on the line, unit pattern key)
DOC_RULES = {
    "cit_standard_rate": (r"corporate (income )?tax|income tax rate", "%"),
    "vat_standard_rate": (r"\bvat\b|value[- ]added tax", "%"),
    "customs_duty_general": (r"customs dut", "%"),
    "loss_carryforward_years": (r"loss(es)?\b.*carr(y|ied)[- ]forward|carr(y|ied)[- ]forward.*loss", "years"),
    "employer_social_insurance_omani": (r"employer.*(social|contribution)|social (insurance|protection).*employer",
                                        "%"),
    "fx_usd_omr": (r"(usd|us dollar).*(omr|rial)|(omr|rial).*(usd|dollar)", "OMR per USD"),
    "elec_nonresidential_flat": (r"non[- ]residential|commercial", "OMR/kWh"),
    "elec_cost_reflective": (r"cost[- ]reflective|\bcrt\b", "OMR/kWh"),
    "elec_crt_network_charge": (r"network|transmission|distribution charge", "OMR/kWh"),
    "water_commercial": (r"\bwater\b(?!.*waste)", "OMR/m³"),
    "wastewater_commercial": (r"waste ?water|sewage", "OMR/m³"),
    "natural_gas_industrial": (r"natural gas|gas price", "USD/MMBtu"),
    "land_sezad_heavy": (r"(duqm|sezad).*heavy|heavy.*(duqm|sezad)", "OMR/m²/yr"),
    "land_sezad_medium": (r"(duqm|sezad).*medium|medium.*(duqm|sezad)", "OMR/m²/yr"),
    "land_sezad_light": (r"(duqm|sezad).*light|light.*(duqm|sezad)", "OMR/m²/yr"),
    "land_madayn_industrial": (r"madayn|industrial (city|estate)", "OMR/m²/yr"),
    "land_sohar_fz": (r"sohar\s*free\s*zone|sohar freezone", "OMR/m²/yr"),
    "land_salalah_fz": (r"salalah free ?zone", "OMR/m²/yr"),
    "land_mazunah_fz": (r"mazunah|mazyounah", "OMR/m²/yr"),
    "omanisation_min_sohar_fz": (r"sohar.*omani[sz]ation|omani[sz]ation.*sohar", "%"),
    "omanisation_min_salalah_fz": (r"salalah.*omani[sz]ation|omani[sz]ation.*salalah", "%"),
    "omanisation_min_mazunah_fz": (r"mazunah.*omani[sz]ation|omani[sz]ation.*mazunah", "%"),
    "omanisation_min_sezad": (r"(duqm|sezad).*omani[sz]ation|omani[sz]ation.*(duqm|sezad)", "%"),
    "fz_tax_exemption_base_years": (r"(free zone|economic zone|sez).*exempt|exempt.*(free zone|economic zone)",
                                    "years"),
    "manufacturing_tax_exemption": (r"manufactur.*exempt|exempt.*manufactur", "years"),
}


def _doc_value(kind: str, m: re.Match) -> tuple[float, str]:
    g = [x for x in m.groups() if x is not None]
    v = float(g[0].replace(",", ""))
    if kind in ("OMR/kWh", "OMR/m³", "OMR/m²/yr"):
        cur, per = g[1].lower().replace(".", ""), (g[2].lower() if len(g) > 2 else "")
        unit = ("baisa" if cur in ("baisa", "bz") else "OMR") + "/" + (per.replace("³", "3").replace("²", "2"))
        return v, unit
    if kind == "%":
        return v, "%"
    if kind == "years":
        return v, "years"
    if kind == "USD/MMBtu":
        return v, "USD/MMBtu"
    return v, kind


def scan_document(reg: Registry, pages) -> list[Change]:
    """Proposals from a PDF/text document (pages: objects with .page and .text). One proposal per parameter and
    value found; the user approves them."""
    out, seen = [], set()
    for pg in pages:
        for raw in (pg.text or "").splitlines():
            line = " ".join(raw.split())
            if not line:
                continue
            for pid, (kw, kind) in DOC_RULES.items():
                if not re.search(kw, line, re.I):
                    continue
                prm = reg.get(pid)
                if prm is None:
                    continue
                m = UNIT_RX[kind].search(line)
                if not m:
                    continue
                v, unit = _doc_value(kind, m)
                conv, note = convert(v, unit, prm["unit"])
                if conv is None:
                    if unit.lower().endswith("mwh") and prm["unit"].lower().startswith("omr/kwh"):
                        conv, note = v / (1000 if unit.startswith("OMR") else 1e6), f"converted {unit} → OMR/kWh"
                    else:
                        continue
                if unit.startswith("baisa/") and unit.lower().endswith("kwh") and prm["unit"].lower().startswith("omr/kwh"):
                    conv, note = v / 1000, "converted baisa/kWh → OMR/kWh (÷ 1000)"
                key = (pid, round(conv, 9))
                if key in seen:
                    continue
                seen.add(key)
                f = {"value": conv}
                if prm["status"] == "unavailable":
                    f["status"] = "user_supplied"
                ch = Change("param", pid, prm["name"], prm["value"], conv, prm["unit"], f,
                            f"p.{pg.page}: {line[:160]}", note, confidence="document")
                if conv == prm["value"]:
                    ch.note = (ch.note + "; " if ch.note else "") + "same as the database"
                out.append(ch)
    return out


def document_fields(ch: Change, source_org: str, source_url: str, filename: str, page_line: str = "") -> Change:
    """Attach the document's source to a proposal (an official status needs an organisation and a URL)."""
    f = dict(ch.fields)
    if source_org:
        f["source_org"] = source_org
    if source_url:
        f["source_url"] = source_url
    if source_org and source_url:
        f["status"] = "verified"
        f["date_retrieved"] = _dt.date.today().isoformat()
    else:
        f["status"] = "user_supplied"
    f["limitations"] = f"Updated from uploaded document '{filename}' ({ch.origin.split(':')[0]})."
    ch.fields = f
    return ch


# ------------------------------------------------------------------------------------------- apply
def apply_changes(reg: Registry, changes: list[Change], note: str) -> tuple[list[str], list[str]]:
    """Write the changes. Returns (applied lines, errors). Each change is checked on its own: a bad row does not
    stop the others."""
    done, errors = [], []
    for ch in changes:
        if ch.error:
            errors.append(f"{ch.name}: {ch.error}")
            continue
        try:
            if ch.target == "param":
                reg.update(ch.id, ch.fields, note)
            else:
                lid, iid = ch.id.split("/", 1)
                loc = reg.location(lid)
                incs = [dict(i, **ch.fields) if i["id"] == iid else i for i in loc.get("incentives", [])]
                reg.update_location(lid, {"incentives": incs}, note)
            done.append(f"{ch.name}: {ch.old_value} → {ch.new_value} {ch.unit}".strip())
        except (DataIntegrityError, KeyError, ValueError) as e:
            errors.append(f"{ch.name}: {e}")
    return done, errors


# ------------------------------------------------------------------------------------------- template
def update_workbook(reg: Registry) -> bytes:
    """An .xlsx with every parameter and incentive and its current value; fill the 'New value' column."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Instructions"
    for line in [
        "Oman database update workbook",
        "1. On the 'Parameters' sheet type the new figure in 'New value' (same unit as 'Unit', or give another unit in "
        "'New unit': %, fraction, baisa/kWh, OMR/kWh, RO/MWh are converted).",
        "2. Give the source: organisation, link and date. Without them the value is stored as a user-supplied estimate.",
        "3. Leave rows you do not change as they are; empty 'New value' = no change.",
        "4. 'Incentives' sheet: the same for zone incentives (e.g. tax-holiday years).",
        "5. Upload the file on the Oman database page → Update from a file. Every change is checked and logged, and "
        "open assessments pick up the new values.",
    ]:
        ws.append([line])
    ws["A1"].font = Font(bold=True, size=13)
    ws.column_dimensions["A"].width = 120
    hdr = ["id", "name", "current value", "unit", "new value", "new unit", "status", "source organisation",
           "source link", "date retrieved", "effective", "conditions", "limitations"]
    ws = wb.create_sheet("Parameters")
    ws.append(hdr)
    for prm in reg.parameters():
        ws.append([prm["id"], prm["name"], prm["value"], prm["unit"], None, None, prm["status"], prm["source_org"],
                   prm["source_url"], prm["date_retrieved"], prm["effective"], prm["conditions"], prm["limitations"]])
    ws2 = wb.create_sheet("Incentives")
    ws2.append(["id", "location_id", "incentive_id", "name", "current value", "unit", "new value", "conditions",
                "source organisation", "source link", "date retrieved"])
    for loc in reg.locations():
        for inc in loc.get("incentives", []):
            ws2.append([f"{loc['id']}/{inc['id']}", loc["id"], inc["id"], f"{loc['name']}: {inc['name']}",
                        inc["value"], inc["unit"], None, inc.get("conditions"), inc.get("source_org"),
                        inc.get("source_url"), inc.get("date_retrieved")])
    fill = PatternFill("solid", fgColor="FFF2CC")
    for sh, col in ((ws, 5), (ws2, 7)):
        for c in sh[1]:
            c.font = Font(bold=True)
        for r in range(2, sh.max_row + 1):
            sh.cell(r, col).fill = fill
        for i, w in enumerate([28, 48, 14, 14, 14, 12, 18, 30, 40, 14, 14, 50, 50][:sh.max_column], start=1):
            sh.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
