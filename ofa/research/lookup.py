"""Look up a typed product in open, keyless sources and return what was found with its link.

* Trade statistics (UN Comtrade public preview): a customs unit value, i.e. value ÷ net weight of what a country
  really imported or exported under one HS code. It is an average over grades, not a quotation.
* Wikipedia: what the product is and how it is made (background reading, no numbers are taken from it).
* OpenAlex: published studies on producing it.

Nothing here writes to a project. A source that does not answer gives a message, never a made-up value.
"""
from __future__ import annotations

import datetime as dt
import html
import math
import re
from typing import Callable, Optional
from urllib.parse import quote

TIMEOUT = 12
UA = {"User-Agent": "feasibility-study-tool/1.0 (educational)"}
HS_URL = "https://comtradeapi.un.org/files/v1/app/reference/HS.json"
TRADE_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
REPORTERS = {512: "Oman", 784: "United Arab Emirates", 682: "Saudi Arabia"}
STOP = {"and", "or", "of", "the", "for", "with", "in", "other", "plant", "product", "production", "factory", "grade",
        "kg", "t", "delivered", "bulk", "main", "raw", "material", "industrial", "purchased", "from", "per"}


class LookupFailed(Exception):
    """The source could not be reached or gave an unexpected answer."""


def _get(url: str, params: Optional[dict] = None) -> dict:
    import requests
    try:
        r = requests.get(url, params=params, headers=UA, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except requests.HTTPError as e:
        why = "is busy, try again in a minute" if e.response.status_code == 429 else f"answered with error {e.response.status_code}"
        raise LookupFailed(f"{url.split('/')[2]} {why}") from e
    except (requests.RequestException, ValueError) as e:
        raise LookupFailed(f"{url.split('/')[2]} did not answer ({type(e).__name__})") from e


def words(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z]{3,}", (text or "").lower()):
        if w not in STOP and w not in out:
            out.append(w)
    return out


BRITISH = {"sulfur": "sulphur", "sulfuric": "sulphuric", "sulfate": "sulphate", "sulfide": "sulphide", "aluminum": "aluminium",
           "fiber": "fibre"}      # spelling used in the HS list


def _stem(w: str) -> str:
    w = BRITISH.get(w, w)
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


# --------------------------------------------------------------------------- trade statistics
def hs_table(get: Callable = _get) -> list[dict]:
    """All six-digit HS codes: [{code, text}]."""
    rows = get(HS_URL).get("results") or []
    out = []
    for r in rows:
        code = str(r.get("id", ""))
        if re.fullmatch(r"\d{6}", code):
            out.append(dict(code=code, text=re.sub(r"^\d+\s*-\s*", "", str(r.get("text", ""))).strip()))
    if not out:
        raise LookupFailed("The HS code list was empty")
    return out


def match_hs(product: str, table: list[dict], n: int = 8) -> list[dict]:
    """HS codes whose description shares words with the product, best first. The user picks one."""
    want = [_stem(w) for w in words(product)]
    if not want:
        return []
    scored = []
    for r in table:
        have = [_stem(w) for w in re.findall(r"[a-z]{3,}", r["text"].lower())]
        hit = [w for w in want if w in have]
        if hit:
            first = min(have.index(w) for w in hit)
            # "Sulphur; of all kinds" is the product itself, "Sulphur dioxide" another one; codes whose text starts
            # with a dash belong to old editions of the list
            own = re.match(r"[a-z]+\s*(?:[;,(]|and |of |$)", r["text"].lower()) is not None and first == 0
            scored.append((-len(hit), r["text"].startswith("-"), not own, first, len(have), r))
    scored.sort(key=lambda x: x[:5])
    return [dict(x[5], matched=-x[0], own=not x[2]) for x in scored[:n]]


def unit_value(code: str, flow: str = "M", get: Callable = _get, today: Optional[int] = None) -> dict:
    """Latest customs unit value (USD/t) for an HS code: Oman first, then its neighbours.

    ``flow``: "M" imports (value includes freight to the border) or "X" exports (value at the border)."""
    if not re.fullmatch(r"\d{6}", code) or flow not in ("M", "X"):
        raise ValueError("Use a six-digit HS code and flow M or X")
    year = today or dt.date.today().year
    for rep, country in REPORTERS.items():
        for y in range(year - 1, year - 5, -1):
            params = dict(reporterCode=rep, period=y, partnerCode=0, partner2Code=0, cmdCode=code, flowCode=flow,
                          customsCode="C00", motCode=0)
            rows = get(TRADE_URL, params).get("data") or []
            for r in rows:
                val, kg = r.get("primaryValue") or 0, r.get("netWgt") or 0
                if val > 0 and kg >= 1000:
                    return dict(code=code, flow=flow, country=country, year=y, usd_per_t=val / kg * 1000,
                                tonnes=kg / 1000, value_usd=val, retrieved=dt.date.today().isoformat(),
                                small=kg < 100_000,
                                url="https://comtradeplus.un.org/TradeFlow?" +
                                    f"Frequency=A&Flows={flow}&CommodityCodes={code}&Partners=0&Reporters={rep}"
                                    f"&period={y}&AggregateBy=none&BreakdownMode=plus")
    raise LookupFailed(f"No weight and value reported for HS {code} by Oman, the UAE or Saudi Arabia in the last four years")


def both_values(code: str, get: Callable = _get, today: Optional[int] = None) -> list[dict]:
    """Import and export values that exist, the larger quantity first: it is closer to a bulk price."""
    out, err = [], None
    for flow in ("M", "X"):
        try:
            out.append(unit_value(code, flow, get, today))
        except LookupFailed as e:
            err = e
    if not out:
        raise err
    home = [u for u in out if u["country"] == "Oman"]
    return sorted(home or out, key=lambda u: -u["tonnes"])


def trade_tag(u: dict) -> str:
    return f"trade:{u['code']}:{u['flow']}:{u['country']}:{u['year']}:{u['retrieved']}"


def describe_trade(u: dict) -> str:
    what = "import" if u["flow"] == "M" else "export"
    return (f"{u['country']}'s average {what} value in {u['year']}, HS {u['code']}: {u['usd_per_t']:,.0f} USD/t over "
            f"{u['tonnes']:,.0f} t" + (" (small quantity: treat with care)" if u["small"] else ""))


# --------------------------------------------------------------------------- reading
def _plain(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def wikipedia(product: str, get: Callable = _get, n: int = 3) -> list[dict]:
    d = get("https://en.wikipedia.org/w/api.php",
            dict(action="query", list="search", srsearch=f"{product} manufacturing process", srlimit=n, format="json"))
    want = {_stem(w) for w in words(product)}
    out = []
    for x in (d.get("query") or {}).get("search") or []:
        text = _plain(x.get("snippet", ""))
        title = str(x.get("title", ""))
        if want & {_stem(w) for w in words(title + " " + text)}:
            out.append(dict(kind="Encyclopedia", title=title, year="", note=text,
                            url="https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"))))
    return out


def studies(product: str, get: Callable = _get, n: int = 6) -> list[dict]:
    want, out, rows = {_stem(w) for w in words(product)}, [], []
    name = " ".join(words(product)) or product
    for q in (f"{name} production process techno-economic", f"{name} production", f"{name}"):
        d = get("https://api.openalex.org/works", {"search": q, "per-page": 25,
                                                   "select": "id,doi,title,publication_year,primary_location"})
        rows += d.get("results") or []
        if len(rows) >= 40:
            break
    for x in rows:
        title = _plain(x.get("title") or "")
        got = {_stem(w) for w in words(title)}
        hit = len(want & got)
        url = x.get("doi") or x.get("id") or ""
        # keep a study only if its title names the product, so unrelated search hits are not shown as evidence
        if not want or hit < (len(want) if len(want) <= 2 else math.ceil(len(want) * 2 / 3)) or not url.startswith("https://"):
            continue
        if any(o["url"] == url for o in out):
            continue
        src = ((x.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
        out.append(dict(kind="Study", title=title, year=x.get("publication_year") or "", note=src, url=url))
    return out[:n]


def reading(product: str, get: Callable = _get) -> tuple[list[dict], list[str]]:
    """(findings, messages about sources that did not answer)."""
    found, msgs = [], []
    for fn in (wikipedia, studies):
        try:
            found += fn(product, get)
        except LookupFailed as e:
            msgs.append(str(e))
    return found, msgs
