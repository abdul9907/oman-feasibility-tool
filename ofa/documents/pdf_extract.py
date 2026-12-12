"""Extract candidate cost, capacity and utility values from a PDF, with the page they came from.

How it works (simple and explainable on purpose):
1. **Text layer**: each page's text is read with pdfplumber. Most PDFs made from Word/Excel or by vendors'
   systems have one.
2. **OCR**: a page with (almost) no text is a scan; if the optional OCR package ``rapidocr_onnxruntime`` is
   installed, the page is rendered to an image (pypdfium2) and read by OCR. OCR can misread digits, so OCR
   values are marked and must be checked against the page.
3. **Pattern matching**: each line is searched for numbers followed by a unit the tool understands
   (currency amounts, t/day, t/yr, kWh/t, m³/t, MMBtu/t, GJ/t, %, m², years). Keywords on the same line
   (e.g. "kiln", "power", "utilization") suggest where the value belongs.

Nothing is imported automatically. The user sees every candidate with its page number and the line it came
from, ticks the ones that are right (correcting the value if needed), and only then are they written into the
project, tagged ``document:<file> p.<page>`` so the report shows where each number came from.
The extractor does not interpret tables across lines or guess missing units: anything without a unit is ignored.
"""
from __future__ import annotations

import io
import re
from dataclasses import asdict, dataclass

GJ_TO_MMBTU = 0.947817          # 1 GJ = 0.947817 MMBtu (exact definition: 1 MMBtu = 1.055056 GJ)
MIN_TEXT_CHARS = 25             # fewer characters than this on a page -> treat as a scan


@dataclass
class PageText:
    page: int                   # 1-based
    text: str
    method: str                 # "text layer" | "OCR" | "no text (OCR not available)"


@dataclass
class Candidate:
    page: int
    kind: str                   # see TARGETS
    value: float
    unit: str
    line: str
    method: str
    target: str                 # suggested import target (key of TARGETS) or "" (do not import)
    name: str = ""              # suggested item name (equipment / material)
    note: str = ""

    def to_dict(self):
        return asdict(self)


# Import targets the user can choose from: key -> (label, expected unit description)
TARGETS = {
    "": ("Do not import", ""),
    "equipment": ("Add equipment item (purchased cost)", "currency amount"),
    "capacity": ("Production capacity", "rate, e.g. t/day"),
    "price": ("Product selling price", "OMR or USD per unit of product"),
    "material_price": ("Raw material price (named line)", "OMR or USD per unit"),
    "elec": ("Electricity consumption per unit of product", "kWh/t"),
    "water": ("Water consumption per unit of product", "m³/t"),
    "gas": ("Natural gas consumption per unit of product", "MMBtu/t"),
    "utilization": ("Capacity utilization", "%"),
    "discount_rate": ("Discount rate", "%"),
    "interest_rate": ("Loan interest rate", "%"),
    "land": ("Land area", "m²"),
    "lifetime": ("Project lifetime", "years"),
    "infra": ("Site infrastructure / connection cost (one-off)", "currency amount"),
}

# ------------------------------------------------------------------------------------------- reading


def ocr_available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        import pypdfium2  # noqa: F401
        return True
    except ImportError:
        return False


_OCR = None


def _ocr_image(img) -> str:
    """OCR one PIL image; boxes on the same row are joined into one line (left to right)."""
    global _OCR
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR
    if _OCR is None:
        _OCR = RapidOCR()
    res, _ = _OCR(np.array(img.convert("RGB")))
    if not res:
        return ""
    boxes = []
    for box, txt, _conf in res:
        ys = [pt[1] for pt in box]
        xs = [pt[0] for pt in box]
        boxes.append(((min(ys) + max(ys)) / 2, max(ys) - min(ys), min(xs), txt))
    boxes.sort()
    lines, cur, cur_y, cur_h = [], [], None, None
    for y, h, x, txt in boxes:
        if cur and abs(y - cur_y) > 0.6 * max(h, cur_h):
            lines.append(" ".join(t for _, t in sorted(cur)))
            cur = []
        if not cur:
            cur_y, cur_h = y, h
        cur.append((x, txt))
    if cur:
        lines.append(" ".join(t for _, t in sorted(cur)))
    return "\n".join(lines)


class PdfReaderMissing(ImportError):
    """No PDF text reader is installed."""


INSTALL_HINT = "pip install pdfplumber pypdf"


def _text_pages(data: bytes, max_pages: int) -> list[str]:
    """Text layer of each page: pdfplumber if installed, otherwise pypdf, otherwise pypdfium2."""
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None
    if pdfplumber is not None:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return [p.extract_text() or "" for p in pdf.pages[:max_pages]]
    try:
        from pypdf import PdfReader
    except ImportError:
        PdfReader = None
    if PdfReader is not None:
        reader = PdfReader(io.BytesIO(data))
        out = []
        for p in reader.pages[:max_pages]:
            try:
                t = p.extract_text(extraction_mode="layout") or ""   # keeps a table row on one line
            except TypeError:
                t = p.extract_text() or ""
            lines = (re.sub(r"[ \t]+", " ", ln).strip() for ln in t.splitlines())
            out.append("\n".join(ln for ln in lines if ln))
        return out
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise PdfReaderMissing(
            "No PDF reader is installed in this Python environment. Run: " + INSTALL_HINT
            + " (then restart the app). Excel, CSV, Word and text files can be read without it.") from None
    doc = pdfium.PdfDocument(data)
    try:
        return [doc[i].get_textpage().get_text_range() or "" for i in range(min(len(doc), max_pages))]
    finally:
        doc.close()


def read_pdf(data: bytes, use_ocr: bool = True, max_pages: int = 60) -> list[PageText]:
    """Text of each page (1-based page numbers), OCR for pages without a text layer."""
    out = []
    for i, txt in enumerate(_text_pages(data, max_pages)):
        if len(txt.strip()) >= MIN_TEXT_CHARS:
            out.append(PageText(i + 1, txt, "text layer"))
        elif use_ocr and ocr_available():
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(data)
            img = doc[i].render(scale=2.5).to_pil()
            out.append(PageText(i + 1, _ocr_image(img), "OCR"))
            doc.close()
        else:
            out.append(PageText(i + 1, txt, "no text (OCR not available)" if use_ocr else "no text"))
    return out

# ------------------------------------------------------------------------------------------- patterns


NUM = r"(\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
MULT = r"(?:\s*(million|mn|m(?![a-z³0-9/])|thousand|k(?![a-z])))?"
CUR = r"(usd|us\$|\$|omr|r\.?o\.?|eur|€)"
_MULT = {"million": 1e6, "mn": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}

RE_MONEY_BEFORE = re.compile(CUR + r"\s*" + NUM + MULT, re.I)
RE_MONEY_AFTER = re.compile(NUM + MULT + r"\s*" + CUR + r"(?![a-z])", re.I)
RE_PER_UNIT = re.compile(r"\s*(?:/|per)\s*(t|tonne|ton|mt|kg|m3|m³|unit|bottle|bag)\b", re.I)
RE_RATE = re.compile(NUM + r"\s*(t|tonnes?|tons?|mt|kg|m3|m³|units?|bottles?)\s*(?:/|per\s+)\s*"
                     r"(day|d|year|yr|y|annum|a|hour|h)\b|" + NUM + r"\s*(tpd|tpa|tph)\b", re.I)
RE_SPECIFIC = re.compile(NUM + r"\s*(kwh|m3|m³|mmbtu|gj)\s*(?:/|per\s+)\s*(t|tonne|ton|mt|unit|bottle|m3|m³)\b",
                         re.I)
RE_PCT = re.compile(NUM + r"\s*(%|percent)", re.I)
RE_AREA = re.compile(NUM + r"\s*(m2|m²|sq\.?\s?m|square met(?:re|er)s?|ha|hectares?)\b", re.I)
RE_YEARS = re.compile(NUM + r"\s*(years?|yrs?)\b", re.I)

KW = {
    "utilization": r"utili[sz]ation|capacity factor|availability|operating rate",
    "discount_rate": r"discount|hurdle|required return|marr|wacc",
    "interest_rate": r"interest|loan rate|financing rate|bank rate",
    "lifetime": r"life|lifetime|operating period|project duration",
    "price": r"selling price|sales price|product price|market price|ex-works price of (?:the )?product",
    "infra": r"connection|infrastructure|site preparation|utility connection",
    "material": r"limestone|quicklime|raw material|feedstock|preform|resin|price of|delivered",
}


def _num(s: str) -> float:
    return float(s.replace(",", "").replace(" ", ""))


def _cur(s: str) -> str:
    s = s.lower().replace(".", "")
    return {"usd": "USD", "us$": "USD", "$": "USD", "omr": "OMR", "ro": "OMR", "eur": "EUR", "€": "EUR"}[s]


def _label(line: str, start: int) -> str:
    """The words before a value, as a suggested item name."""
    lab = re.sub(r"[:=\-–—\s]+$", "", line[:start]).strip(" .:-–—\t")
    lab = re.sub(r"^\s*(?:\d+[.)]|[-•*])\s*", "", lab)
    return lab[-60:] if lab else line[:60]


def _has(kind: str, line: str) -> bool:
    return re.search(KW[kind], line, re.I) is not None


def extract(pages: list[PageText]) -> list[Candidate]:
    out: list[Candidate] = []
    for pg in pages:
        for raw in pg.text.splitlines():
            line = " ".join(raw.split())
            if not line:
                continue
            taken: list[tuple[int, int]] = []

            def free(m):
                return all(m.end() <= a or m.start() >= b for a, b in taken)

            def add(m, **kw):
                taken.append((m.start(), m.end()))
                out.append(Candidate(page=pg.page, line=line, method=pg.method, **kw))

            for m in RE_SPECIFIC.finditer(line):
                v, u, per = _num(m.group(1)), m.group(2).lower().replace("m³", "m3"), m.group(3).lower()
                per = {"tonne": "t", "ton": "t", "mt": "t", "bottle": "unit", "m³": "m3"}.get(per, per)
                if u == "kwh":
                    add(m, kind="specific", value=v, unit=f"kWh/{per}", target="elec")
                elif u == "m3":
                    add(m, kind="specific", value=v, unit=f"m3/{per}", target="water")
                elif u == "mmbtu":
                    add(m, kind="specific", value=v, unit=f"MMBtu/{per}", target="gas")
                else:
                    add(m, kind="specific", value=round(v * GJ_TO_MMBTU, 4), unit=f"MMBtu/{per}", target="gas",
                        note=f"converted from {v:g} GJ/{per} (× {GJ_TO_MMBTU})")
            for m in RE_RATE.finditer(line):
                if not free(m):
                    continue
                if m.group(1):
                    v, what, per = _num(m.group(1)), m.group(2).lower(), m.group(3).lower()
                else:
                    v, short = _num(m.group(4)), m.group(5).lower()
                    what, per = "t", {"tpd": "day", "tpa": "year", "tph": "hour"}[short]
                what = {"tonne": "t", "tonnes": "t", "ton": "t", "tons": "t", "mt": "t", "m³": "m3", "unit": "units",
                        "bottle": "units", "bottles": "units"}.get(what, what)
                per = {"d": "day", "yr": "year", "y": "year", "annum": "year", "a": "year", "hour": "h"}.get(per, per)
                add(m, kind="capacity", value=v, unit=f"{what}/{per}", target="capacity")
            for rx, before in ((RE_MONEY_BEFORE, True), (RE_MONEY_AFTER, False)):
                for m in rx.finditer(line):
                    if not free(m):
                        continue
                    if before:
                        cur, v, mult = _cur(m.group(1)), _num(m.group(2)), m.group(3)
                    else:
                        v, mult, cur = _num(m.group(1)), m.group(2), _cur(m.group(3))
                    v *= _MULT.get((mult or "").lower(), 1.0)
                    per = RE_PER_UNIT.match(line, m.end())
                    name = _label(line, m.start())
                    if per:
                        unit_ = per.group(1).lower()
                        unit_ = {"tonne": "t", "ton": "t", "mt": "t", "m³": "m3", "bottle": "unit"}.get(unit_, unit_)
                        tgt = "price" if _has("price", line) else ("material_price" if _has("material", line) else "")
                        add(m, kind="unit price", value=v, unit=f"{cur}/{unit_}", target=tgt, name=name)
                    else:
                        tgt = "infra" if _has("infra", line) else "equipment"
                        add(m, kind="amount", value=v, unit=cur, target=tgt, name=name,
                            note="EUR needs an exchange rate in the project before import" if cur == "EUR" else "")
            for m in RE_PCT.finditer(line):
                if not free(m):
                    continue
                v = _num(m.group(1)) / 100
                tgt = next((k for k in ("utilization", "discount_rate", "interest_rate") if _has(k, line)), "")
                add(m, kind="percentage", value=v, unit="fraction", target=tgt)
            for m in RE_AREA.finditer(line):
                if not free(m):
                    continue
                v, u = _num(m.group(1)), m.group(2).lower()
                if u.startswith("ha") or u.startswith("hectare"):
                    add(m, kind="area", value=v * 10_000, unit="m2", target="land", note=f"converted from {v:g} ha")
                else:
                    add(m, kind="area", value=v, unit="m2", target="land")
            for m in RE_YEARS.finditer(line):
                if not free(m):
                    continue
                if _has("lifetime", line):
                    add(m, kind="duration", value=_num(m.group(1)), unit="years", target="lifetime")
    return out

# ------------------------------------------------------------------------------------------- import


def _to_omr(value: float, unit_cur: str, fx: dict) -> float:
    if unit_cur == "OMR":
        return value
    if unit_cur not in fx:
        raise ValueError(f"No exchange rate for {unit_cur} in the project: add it, or convert the value to OMR")
    return value * fx[unit_cur]


def apply_approved(p, rows: list[dict], source: str):
    """Write the user-approved rows into a copy of the project.

    Each row: target, value, unit, page, name (optional), material (index, for material_price).
    Returns (project, log lines). Each written input is tagged ``document:<source> p.<page>``.
    """
    from ..models import EquipmentItem, MaterialLine
    from ..units import CAPACITY_UNITS
    q = p.copy()
    log = []
    for r in rows:
        t, v, unit, pg = r["target"], float(r["value"]), str(r.get("unit", "")), int(r["page"])
        tag = f"document:{source} p.{pg}"
        if t == "equipment":
            cur = unit.split("/")[0]
            if cur not in ("OMR",) and cur not in q.fx_rates:
                raise ValueError(f"No exchange rate for {cur}: add it on Review and edit inputs first")
            q.capex.equipment.append(EquipmentItem(r.get("name") or f"Item from {source} p.{pg}", v, cur,
                                                   imported=cur != "OMR"))
            q.provenance[f"capex.equipment[{len(q.capex.equipment) - 1}].cost"] = tag
            log.append(f"Equipment '{q.capex.equipment[-1].name}': {v:,.0f} {cur} ({tag})")
        elif t == "infra":
            q.capex.location_infrastructure = _to_omr(v, unit.split("/")[0], q.fx_rates)
            q.provenance["capex.location_infrastructure"] = tag
            log.append(f"Site infrastructure: {q.capex.location_infrastructure:,.0f} OMR ({tag})")
        elif t == "capacity":
            if unit not in CAPACITY_UNITS:
                raise ValueError(f"Capacity unit '{unit}' is not supported; use one of {', '.join(CAPACITY_UNITS)}")
            q.spec.capacity_value, q.spec.capacity_unit = v, unit
            q.provenance["spec.capacity_value"] = tag
            log.append(f"Capacity: {v:,.2f} {unit} ({tag})")
        elif t in ("price", "material_price"):
            cur = unit.split("/")[0]
            omr = _to_omr(v, cur, q.fx_rates)
            if t == "price":
                q.revenue.price = omr
                q.provenance["revenue.price"] = tag
                log.append(f"Selling price: {omr:,.3f} OMR per unit ({tag})")
            else:
                i = int(r.get("material", -1))
                if not 0 <= i < len(q.opex.materials):
                    raise ValueError(f"Choose the raw material line for the price on page {pg}")
                q.opex.materials[i].price = omr
                q.provenance[f"opex.materials[{i}].price"] = tag
                log.append(f"Price of '{q.opex.materials[i].name}': {omr:,.3f} OMR/{q.opex.materials[i].unit} ({tag})")
        elif t in ("elec", "water", "gas"):
            cat, mu = {"elec": ("Electricity", "kWh"), "water": ("Water", "m3"), "gas": ("Natural gas", "MMBtu")}[t]
            line = next((m for m in q.opex.materials if m.category == cat), None)
            if line is None:
                q.opex.materials.append(MaterialLine(cat, v, mu, 0.0, category=cat))
                line = q.opex.materials[-1]
            line.specific_consumption = v
            idx = q.opex.materials.index(line)
            q.provenance[f"opex.materials[{idx}].specific_consumption"] = tag
            log.append(f"{cat} consumption: {v:g} {mu} per unit of product ({tag})")
        elif t in ("utilization", "discount_rate", "interest_rate"):
            if not 0 <= v <= 1:
                raise ValueError(f"{TARGETS[t][0]} must be a fraction between 0 and 1 (page {pg})")
            path = {"utilization": "spec.utilization", "discount_rate": "financing.discount_rate",
                    "interest_rate": "financing.interest_rate"}[t]
            obj, attr = path.split(".")
            setattr(getattr(q, obj), attr, v)
            q.provenance[path] = tag
            log.append(f"{TARGETS[t][0]}: {v:.1%} ({tag})")
        elif t == "land":
            q.opex.land_area_m2 = v
            q.provenance["opex.land_area_m2"] = tag
            log.append(f"Land area: {v:,.0f} m² ({tag})")
        elif t == "lifetime":
            q.spec.lifetime_years = int(round(v))
            q.provenance["spec.lifetime_years"] = tag
            log.append(f"Lifetime: {int(round(v))} years ({tag})")
    q.notes.setdefault("documents", "")
    q.notes["documents"] = (q.notes["documents"] + "\n" if q.notes["documents"] else "") + "\n".join(log)
    return q, log
