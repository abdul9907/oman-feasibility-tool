"""Read a vendor quotation and update machinery prices in an assessment.

Input files: PDF (text layer, or scanned pages by OCR), Excel (``.xlsx``), CSV, Word (``.docx``) or plain text.

What is read (rules, no guessing):
* **Header**: currency (``Currency: USD``, ``All prices in EUR``, a currency in the column headers, or the one most
  used in the document), quotation date, Incoterm (EXW, FOB, CIF, DAP, DDP ...), supplier, validity.
* **Item lines**: a description followed by money amounts. Numbers that belong to a technical specification
  (``45 kW``, ``250 t/day``, ``Ø 2.4 m``, ``10 bar``) are removed first. With three amounts where
  ``qty × unit price = total`` the line is read as quantity, unit price, total; with one amount it is the price of
  the line (quantity 1, or the quantity written as ``2 x`` / ``2 sets`` / ``qty 2``).
* **Summary lines** (sub-total, total, VAT, discount) are kept apart and used only to check the items add up;
  freight, packing, insurance, erection and commissioning lines are listed as extras the user may add.

Each item is matched to the assessment's equipment (cost lines and the typed equipment list on the Equipment page)
by its words, with common synonyms. Nothing changes until the user approves the table. Approved prices are
converted with the project's exchange rates, optionally escalated from the quotation year by the CEPCI ratio and
increased for freight when the Incoterm is ex-works / FOB, and tagged ``document:<file> p.<page> (quotation)``.
"""
from __future__ import annotations

import csv
import difflib
import io
import re
import zipfile
from dataclasses import asdict, dataclass, field
from typing import Optional

from .pdf_extract import PageText, read_pdf

CURRENCIES = {"usd": "USD", "us$": "USD", "$": "USD", "us dollars": "USD", "dollars": "USD", "omr": "OMR",
              "ro": "OMR", "r.o.": "OMR", "rial": "OMR", "rials": "OMR", "eur": "EUR", "€": "EUR", "euro": "EUR",
              "euros": "EUR", "gbp": "GBP", "£": "GBP", "aed": "AED", "sar": "SAR", "cny": "CNY", "rmb": "CNY",
              "inr": "INR", "jpy": "JPY"}
INCOTERMS = ("EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP")
FREIGHT_NEEDED = ("EXW", "FCA", "FAS", "FOB")          # price does not include transport to Oman
FREIGHT_FACTOR = 1.10                                   # Peters, Timmerhaus & West (2003): delivery ≈ 10 % of f.o.b.

_CUR_TOKEN = r"(?:usd|us\$|\$|omr|r\.o\.|\bro\b|eur|€|gbp|£|aed|sar|cny|rmb|inr|jpy)"
_AMOUNT = r"(\d{1,3}(?:[,\u00a0\u202f]\d{3})+(?:\.\d{1,2})?|\d{1,3}(?:\.\d{3})+,\d{1,2}|\d+(?:[.,]\d{1,2})?)"
RE_AMOUNT = re.compile(r"(?<![\w.,/])(" + _CUR_TOKEN + r")?\s*" + _AMOUNT +
                       r"(\s*(?:million|mn|m\b|k\b|thousand))?\s*(" + _CUR_TOKEN + r")?(?![\w%/])", re.I)
SPEC_UNITS = (r"kw|kva|mw|hp|kwh|v|hz|rpm|bar|barg|psi|mbar|pa|kpa|mpa|°c|deg\s?c|c\b|mm|cm|m|m2|m²|m3|m³|"
              r"m3/h|m³/h|t/h|tph|t/d|tpd|t/day|t/y|tpa|t/year|kg|kg/h|t|tonnes?|tons?|l|litres?|liters?|l/h|"
              r"ton/h|μm|micron|microns|mesh|%|inch|in\b|\"|ft")
SPEC_UNITS = "|".join(sorted(SPEC_UNITS.split("|"), key=len, reverse=True))
RE_SPEC = re.compile(r"(?:ø|dia\.?\s*)?\d+(?:[.,]\d+)?(?:\s*[x×]\s*\d+(?:[.,]\d+)?)*\s*(?:" + SPEC_UNITS +
                     r")(?![a-z0-9²³])", re.I)
RE_QTY_WORD = re.compile(r"(?:qty\.?|quantity)\s*[:=]?\s*(\d+)|(\d+)\s*(?:x\b|×|nos?\.?|pcs|units?|sets?|lots?)",
                         re.I)
SUMMARY = re.compile(r"\b(sub[- ]?total|grand total|total|vat|tax|discount|net amount|amount due|balance)\b", re.I)
EXTRAS = re.compile(r"\b(freight|shipping|packing|packaging charges|insurance|erection|installation|"
                    r"commissioning|supervision|training|spare parts|transport|delivery charges?)\b", re.I)
NOT_ITEM = re.compile(r"(tel\b|fax|phone|p\.?o\.? box|\bpage\b|quotation no|quote no|ref(?:erence)?\b|vat no|"
                      r"c\.?r\.? no|@|www\.|iban|account|swift|bank|valid|validity|payment|terms|delivery time|"
                      r"weeks|days|date\b|warranty|months)", re.I)
RE_DATE = re.compile(r"(?:date|dated)\s*[:\-]?\s*(\d{1,2}[./-]\d{1,2}[./-](\d{4})|(\d{4})-\d{2}-\d{2}|"
                     r"\d{1,2}\s+[a-z]+\s+(\d{4})|[a-z]+\s+\d{1,2},?\s+(\d{4}))", re.I)
RE_SUPPLIER = re.compile(r"\b(ltd|limited|gmbh|llc|l\.l\.c|inc|co\.|company|s\.a\.|s\.p\.a|spa|ag\b|plc|pvt|"
                         r"corporation|corp\b|b\.v\.)", re.I)


@dataclass
class QuoteLine:
    page: int
    text: str
    description: str
    quantity: float
    unit_price: Optional[float]
    total: Optional[float]
    currency: str
    kind: str = "item"            # item | extra | summary
    note: str = ""
    method: str = ""

    def to_dict(self):
        return asdict(self)


@dataclass
class Quotation:
    filename: str
    currency: str = ""
    currency_basis: str = ""
    date: str = ""
    year: Optional[int] = None
    incoterm: str = ""
    supplier: str = ""
    lines: list = field(default_factory=list)
    totals: list = field(default_factory=list)       # summary lines
    pages: list = field(default_factory=list)

    @property
    def items(self):
        return [x for x in self.lines if x.kind == "item"]

    @property
    def extras(self):
        return [x for x in self.lines if x.kind == "extra"]

    def check_total(self) -> Optional[str]:
        """Compare the sum of the item lines with a stated sub-total/total, if one was found."""
        s = sum((x.total or 0) for x in self.lines if x.kind in ("item", "extra"))
        stated = [t.total for t in self.totals if t.total and re.search(r"sub[- ]?total|total", t.description, re.I)
                  and not re.search(r"vat|tax", t.description, re.I)]
        if not stated or s <= 0:
            return None
        best = min(stated, key=lambda v: abs(v - s))
        if abs(best - s) <= 0.01 * best:
            return f"Items add up to the stated total ({best:,.2f} {self.currency})."
        return (f"Items add up to {s:,.2f} {self.currency}; the document states {best:,.2f}. Check for items the "
                "reader missed or read twice.")


# ------------------------------------------------------------------------------------------- reading files
def read_file(data: bytes, filename: str, use_ocr: bool = True) -> list[PageText]:
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext == "pdf":
        return read_pdf(data, use_ocr=use_ocr)
    if ext in ("xlsx", "xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        out = []
        for i, ws in enumerate(wb.worksheets, start=1):
            rows = []
            for r in ws.iter_rows(values_only=True):
                cells = [_cell(c) for c in r if c not in (None, "")]
                if cells:
                    rows.append("  ".join(cells))
            out.append(PageText(i, "\n".join(rows), f"sheet '{ws.title}'"))
        return out
    if ext == "csv":
        txt = data.decode("utf-8-sig", "replace")
        rows = ["  ".join(c for c in r if c.strip()) for r in csv.reader(io.StringIO(txt))]
        return [PageText(1, "\n".join(r for r in rows if r), "CSV")]
    if ext == "docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        xml = re.sub(r"</w:p>", "\n", xml)
        xml = re.sub(r"</w:tc>", "  ", xml)
        txt = re.sub(r"<[^>]+>", "", xml)
        import html
        return [PageText(1, html.unescape(txt), "Word document")]
    if ext in ("txt", "text"):
        return [PageText(1, data.decode("utf-8", "replace"), "text")]
    raise ValueError(f"Unsupported file type '.{ext}': use PDF, Excel, CSV, Word (.docx) or text")


def _cell(c) -> str:
    if isinstance(c, float):
        return f"{c:,.2f}" if c != int(c) else f"{int(c):,}"
    if isinstance(c, int):
        return f"{c:,}"
    return str(c).strip()


# ------------------------------------------------------------------------------------------- parsing
def _cur(tok: Optional[str]) -> str:
    if not tok:
        return ""
    return CURRENCIES.get(tok.strip().lower(), CURRENCIES.get(tok.strip().lower().replace(".", ""), ""))


def _amount(s: str) -> float:
    s = s.strip().replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    if re.match(r"^\d{1,3}(\.\d{3})+,\d{1,2}$", s):            # 1.234.567,50 (European)
        return float(s.replace(".", "").replace(",", "."))
    if re.match(r"^\d+,\d{1,2}$", s):                           # 1234,50
        return float(s.replace(",", "."))
    return float(s.replace(",", ""))


def _doc_currency(text: str) -> tuple[str, str]:
    m = re.search(r"(?:currency|all (?:prices|amounts|figures) (?:are )?(?:quoted )?in|prices (?:are )?in|amounts? in)"
                  r"\s*[:\-]?\s*(" + "|".join(re.escape(k) for k in sorted(CURRENCIES, key=len, reverse=True)) + r")",
                  text, re.I)
    if m:
        return _cur(m.group(1)), f"stated: '{m.group(0).strip()}'"
    m = re.search(r"(?:price|amount|total|value)[^\n]{0,20}\(\s*(" + _CUR_TOKEN + r")\s*\)", text, re.I)
    if m:
        return _cur(m.group(1)), "column header"
    counts: dict[str, int] = {}
    for t in re.findall(_CUR_TOKEN, text, re.I):
        c = _cur(t)
        if c:
            counts[c] = counts.get(c, 0) + 1
    if counts:
        c = max(counts, key=counts.get)
        return c, f"most used in the document ({counts[c]}×)"
    return "", "not stated"


def _amounts(line: str) -> list[tuple[float, str, tuple[int, int]]]:
    clean = RE_SPEC.sub(lambda m: " " * len(m.group(0)), line)
    out = []
    for m in RE_AMOUNT.finditer(clean):
        num = m.group(2)
        try:
            v = _amount(num)
        except ValueError:
            continue
        mult = (m.group(3) or "").strip().lower()
        v *= {"million": 1e6, "mn": 1e6, "m": 1e6, "k": 1e3, "thousand": 1e3}.get(mult, 1.0)
        cur = _cur(m.group(1)) or _cur(m.group(4))
        out.append((v, cur, (m.start(1) if m.group(1) else m.start(2), m.end())))
    return out


def _description(line: str, first_amount_start: int) -> str:
    d = line[:first_amount_start]
    d = re.sub(r"^\s*(?:item\s*)?\d{1,3}(?:\.\d{1,2})?[.)\s]\s*", "", d, flags=re.I)
    d = re.sub(_CUR_TOKEN + r"\s*$", "", d, flags=re.I)
    d = RE_QTY_WORD.sub("", d)
    return re.sub(r"[\s:=\-–—|]+$", "", d).strip(" .:-–—|\t")


def parse(pages: list[PageText], filename: str = "") -> Quotation:
    full = "\n".join(p.text or "" for p in pages)
    q = Quotation(filename=filename, pages=pages)
    q.currency, q.currency_basis = _doc_currency(full)
    m = RE_DATE.search(full)
    if m:
        q.date = m.group(1)
        yr = next((g for g in m.groups()[1:] if g), None)
        q.year = int(yr) if yr else None
    m = re.search(r"\b(" + "|".join(INCOTERMS) + r")\b", full)
    if m:
        q.incoterm = m.group(1)
    for ln in full.splitlines()[:12]:
        if RE_SUPPLIER.search(ln) and not re.search(r"\b(to|attn|attention|customer|client)\b", ln, re.I):
            q.supplier = " ".join(ln.split())[:80]
            break
    header_has_unit = bool(re.search(r"unit\s*price|rate", full, re.I))
    for pg in pages:
        for raw in (pg.text or "").splitlines():
            line = " ".join(raw.split())
            if len(line) < 4 or not re.search(r"[a-z]{3}", line, re.I):
                continue
            lead = re.match(r"^\s*(?:item\s*)?\d{1,3}(?:\.\d{1,2})?[.)]?\s+(?=[^\d\s])", line, re.I)
            off = lead.end() if lead else 0
            if lead and re.match(r"\s*(?:x\b|×|nos?\b|pcs\b|units?\b|sets?\b)", line[off:], re.I):
                off = 0                                        # "2 x Air classifier": a quantity, not an item no.
            am = [(v, c, (a + off, b + off)) for v, c, (a, b) in _amounts(line[off:])]
            if not am:
                continue
            vals = [v for v, _, _ in am]
            first = 0                                          # index of the first amount used for the price
            if len(vals) >= 3 and abs(vals[-3] * vals[-2] - vals[-1]) <= 0.01 * max(vals[-1], 1):
                first = len(vals) - 3
            elif len(vals) >= 2 and vals[-2] == int(vals[-2]) and vals[-2] <= 500 and vals[-1] >= 10 * vals[-2]:
                first = len(vals) - 2
            else:
                first = len(vals) - 1
            # a leading "2 x" quantity is not the description's end
            cut = am[first][2][0]
            pre = line[:cut]
            if len(re.sub(r"[^a-z]", "", pre.lower())) < 3 and re.match(r"^\s*\d+\s*(?:x\b|×)", line, re.I):
                pre = line[:am[-1][2][0]]
            desc = _description(pre[off:] if off else pre, len(pre) - off if off else len(pre))
            desc = re.sub(r"^(?:\d+\s*)?(?:x\b|×)\s*", "", desc, flags=re.I).strip()
            desc = re.sub(r"\b(?:lump\s*sum|l\.?s\.?|@|each|per unit)\b", "", desc, flags=re.I).strip(" .:-–—|=@,")
            desc = re.sub(r"\b(?:qty|quantity)\.?$", "", desc, flags=re.I).strip()
            desc = re.sub(r"[.\s]{3,}$", "", desc).strip(" .")
            if len(re.sub(r"[^a-z]", "", desc.lower())) < 3:
                continue
            if SUMMARY.search(desc):
                q.totals.append(QuoteLine(pg.page, line, desc, 1, None, am[-1][0], am[-1][1] or q.currency,
                                          "summary", method=pg.method))
                continue
            if NOT_ITEM.search(desc) and not any(c for _, c, _ in am):
                continue
            cur = next((c for _, c, _ in am if c), "") or q.currency
            qty, unit, total, note = 1.0, None, None, ""
            mq = RE_QTY_WORD.search(line[:am[first][2][0]])
            each = re.search(r"\b(each|per unit|/\s*unit|ea\.?|per piece|per set)\b", line[am[-1][2][0]:] + " "
                             + line[:am[-1][2][0]][-12:], re.I)
            if len(vals) - first == 3:
                qty, unit, total = vals[-3], vals[-2], vals[-1]
            elif len(vals) - first == 2:
                qty = vals[-2]
                if each or (header_has_unit and not re.search(r"total|amount", full, re.I)):
                    unit, total = vals[-1], vals[-1] * qty
                else:
                    total, unit = vals[-1], vals[-1] / qty
                    note = "read as quantity and line total"
            else:
                if mq:
                    qty = float(mq.group(1) or mq.group(2))
                if each:
                    unit, total = vals[-1], vals[-1] * qty
                else:
                    total = vals[-1]
                    unit = total / qty if qty else total
                if len(vals) > 1 and first > 0 and not (mq and len(vals) == 2):
                    note = "several numbers on the line: the last one was taken as the price"
            if total is not None and total < 50 and not any(c for _, c, _ in am):
                continue                                       # small bare numbers are not prices
            kind = "extra" if EXTRAS.search(desc) else "item"
            if not cur:
                note = (note + "; " if note else "") + "currency not stated: choose it"
            q.lines.append(QuoteLine(pg.page, line, desc[:90], qty, unit, total, cur, kind, note, pg.method))
    return q


# ------------------------------------------------------------------------------------------- matching
STOP = {"with", "and", "the", "for", "of", "incl", "including", "complete", "supply", "set", "unit", "package",
        "system", "type", "new", "a", "an", "to", "in", "on", "&", "x", "nos", "no", "pcs", "lot", "item", "model"}
SYN = {"grinder": "mill", "grinding": "mill", "crusher": "crusher", "crushing": "crusher", "calciner": "kiln",
       "furnace": "kiln", "baghouse": "filter", "bag": "filter", "dust": "filter", "collector": "filter",
       "separator": "classifier", "classifying": "classifier", "silos": "silo", "storage": "silo",
       "bagging": "packing", "packer": "packing", "packaging": "packing", "palletiser": "packing",
       "conveyors": "conveyor", "elevator": "conveyor", "screw": "conveyor", "belt": "conveyor",
       "drier": "dryer", "drying": "dryer", "exchanger": "heat", "hx": "heat", "tanks": "tank", "vessel": "tank",
       "pumps": "pump", "blower": "fan", "fans": "fan", "compressors": "compressor", "screens": "screen",
       "screening": "screen", "mills": "mill", "hydrators": "hydrator", "slaker": "hydrator",
       "filtration": "filter", "press": "filter", "reactors": "reactor", "carbonator": "reactor"}


def _tokens(s: str) -> set[str]:
    toks = re.findall(r"[a-z]+", (s or "").lower())
    out = set()
    for t in toks:
        if t in STOP or len(t) < 2:
            continue
        t = SYN.get(t, t)
        if t.endswith("s") and len(t) > 4:
            t = SYN.get(t[:-1], t[:-1])
        out.add(t)
    return out


def similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    jac = len(ta & tb) / len(ta | tb) if ta and tb else 0.0
    cover = len(ta & tb) / min(len(ta), len(tb)) if ta and tb else 0.0
    ratio = difflib.SequenceMatcher(None, (a or "").lower(), (b or "").lower()).ratio()
    return max(jac, 0.85 * cover, ratio)


def targets(p) -> list[dict]:
    """Equipment the quotation can update: assessment cost lines and the typed equipment list."""
    from ofa.costing.equipment_list import has_cost
    out = []
    for i, e in enumerate(p.capex.equipment):
        out.append(dict(key=f"capex:{i}", label=f"Cost line · {e.name}", name=e.name))
    for i, it in enumerate((p.equipment_design or {}).get("items") or []):
        if has_cost(it) and not any(e.name == it["name"] for e in p.capex.equipment):
            out.append(dict(key=f"design:{i}", label=f"Equipment list · {it['name']}", name=it["name"]))
    return out


def match(lines: list[QuoteLine], p, threshold: float = 0.45) -> list[dict]:
    """For each line: best target key and score ('' = add as a new cost line)."""
    tg = targets(p)
    out = []
    for ln in lines:
        best, score = "", 0.0
        for t in tg:
            s = similarity(ln.description, t["name"]) + (0.03 if t["key"].startswith("capex") else 0.0)
            if s > score:
                best, score = t["key"], s
        out.append(dict(key=best if score >= threshold else "", score=round(min(score, 1.0), 2)))
    return out


# ------------------------------------------------------------------------------------------- applying
def escalation_ratio(year: Optional[int], target_ce: Optional[float] = None) -> tuple[float, str]:
    from ofa.costing.cepci import CEPCI, DEFAULT_TARGET, LATEST_YEAR
    tgt = target_ce or DEFAULT_TARGET
    if not year or year not in CEPCI:
        return 1.0, (f"no CEPCI value for {year}" if year else "quotation year unknown")
    if CEPCI[year] == tgt:
        return 1.0, f"quotation year {year} = cost basis"
    return tgt / CEPCI[year], f"CEPCI {tgt:g} / {CEPCI[year]:g} ({year} → {LATEST_YEAR if tgt == DEFAULT_TARGET else 'target'})"


def apply_quote(p, rows: list[dict], q: Quotation, freight: bool = False, escalate: bool = False,
                target_ce: Optional[float] = None):
    """Write approved quotation rows into a copy of the project.

    Each row: key ('capex:i' | 'design:i' | 'new'), description, quantity, unit_price, currency, page.
    Returns (project, log lines). Prices are per unit; the line total is quantity × unit price.
    """
    from ofa.models import EquipmentItem
    p = p.copy()
    fx = p.fx_rates
    ratio, rnote = escalation_ratio(q.year, target_ce) if escalate else (1.0, "")
    fct = FREIGHT_FACTOR if freight else 1.0
    log = []
    design = p.equipment_design or {}
    # several quoted items for the same cost line are added together into that line
    grouped: dict[str, list] = {}
    for r in rows:
        grouped.setdefault(r["key"] if r["key"] != "new" else f"new:{id(r)}", []).append(r)
    merged = []
    for key, grp in grouped.items():
        if len(grp) == 1 or key.startswith("new:"):
            merged += grp
            continue
        curs = {g["currency"] for g in grp}
        if len(curs) > 1:
            raise ValueError(f"Items in different currencies ({', '.join(sorted(curs))}) are assigned to the same "
                             "equipment line; assign them to separate lines")
        merged.append(dict(key=key, description=" + ".join(g["description"] for g in grp), quantity=1,
                           unit_price=sum(float(g["unit_price"]) * max(int(round(float(g.get("quantity") or 1))), 1)
                                          for g in grp), currency=curs.pop(), page=grp[0].get("page", 1)))
    for r in merged:
        cur = r["currency"]
        if cur != "OMR" and cur not in fx:
            raise ValueError(f"No exchange rate for {cur} in the project: add it on Review and edit inputs "
                             "(Overview → exchange rates) first")
        qty = max(int(round(float(r.get("quantity") or 1))), 1)
        unit = float(r["unit_price"]) * fct
        tag = f"document:{q.filename} p.{r.get('page', 1)} (quotation)"
        extra = (f"; × {FREIGHT_FACTOR} freight to site ({q.incoterm or 'ex-works'} price)" if freight else "") + \
                (f"; escalated × {ratio:.3f} ({rnote})" if escalate and ratio != 1.0 else "")
        note = (f"Vendor quotation {q.supplier or ''} {q.date or ''} ({q.filename}, p.{r.get('page', 1)}): "
                f"{r['description']} = {float(r['unit_price']):,.2f} {cur} per unit{extra}.").replace("  ", " ")
        key = r["key"]
        if key.startswith("design:"):
            i = int(key.split(":")[1])
            it = design["items"][i]
            usd = unit * (fx.get(cur, 1.0) if cur != "OMR" else 1.0) / fx["USD"] if cur != "USD" else unit
            if cur == "OMR":
                usd = unit / fx["USD"]
            it["quote_usd"] = round(usd * ratio, 2)
            it["quantity"] = qty
            it["note"] = note
            log.append(f"Equipment list '{it['name']}': {it['quote_usd']:,.0f} USD per unit × {qty} ({tag})")
            j = next((k for k, e in enumerate(p.capex.equipment) if e.name == it["name"]), None)
            if j is not None:
                key = f"capex:{j}"
            else:
                continue
        if key.startswith("capex:"):
            i = int(key.split(":")[1])
            e = p.capex.equipment[i]
            e.cost, e.currency, e.quantity = round(unit, 2), cur, qty
            e.cost_index_ratio = ratio
            e.ref_capacity = None
            e.imported = cur != "OMR" or q.incoterm not in ("", "DDP")
        else:
            e = EquipmentItem(r["description"][:80] or "Quoted item", round(unit, 2), cur, quantity=qty,
                              imported=cur != "OMR" or q.incoterm not in ("", "DDP"), cost_index_ratio=ratio)
            p.capex.equipment.append(e)
            i = len(p.capex.equipment) - 1
        p.provenance[f"capex.equipment[{i}].cost"] = tag
        p.notes[f"capex.equipment[{i}].cost"] = note
        log.append(f"Cost line '{e.name}': {e.cost:,.2f} {cur} × {qty}"
                   + (f" × {ratio:.3f} (CEPCI)" if ratio != 1.0 else "") + f" ({tag})")
    hist = p.notes.get("quotations", "")
    p.notes["quotations"] = (hist + "\n" if hist else "") + \
        f"{q.filename} ({q.supplier or 'supplier not read'}, {q.date or 'date not read'}): {len(rows)} price(s) used"
    return p, log
