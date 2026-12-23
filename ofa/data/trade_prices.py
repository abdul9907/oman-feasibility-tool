"""Trade reference prices: import unit values from UN Comtrade for every HS code the process catalogue uses.

``python -m ofa.data.trade_prices`` downloads them again (public preview service, no key) and rewrites
``seed/trade_prices.json``. The value kept for a code is the median of (import value / net weight) over ten large or nearby
importers and the years listed. It is a CIF border price: a real market reference, not a quotation, and for "other products"
codes a mix of qualities.
"""
from __future__ import annotations

import json
import statistics
import time
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parent / "seed" / "trade_prices.json"
API = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
REPORTERS = {512: "Oman", 784: "UAE", 682: "Saudi Arabia", 699: "India", 156: "China", 842: "USA", 276: "Germany",
             792: "Türkiye", 528: "Netherlands", 380: "Italy"}
YEARS = (2023, 2024)


@lru_cache(maxsize=1)
def table() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {"codes": {}}


def price(hs: str) -> dict | None:
    """{usd, low, high, n, years, text} for an HS-6 code, or None."""
    return table()["codes"].get(hs)


def codes_needed() -> list:
    from ..knowledge.catalog import materials, processes
    return sorted({m.hs for m in materials().values() if m.hs} | {p.hs for p in processes().values() if p.hs})


def fetch(codes: list, years=YEARS, pause: float = 1.5, log=print) -> dict:
    import requests
    obs: dict = {}
    for year in years:
        for i in range(0, len(codes), 25):
            part = codes[i:i + 25]
            for attempt in range(5):
                r = requests.get(API, params={"reporterCode": ",".join(map(str, REPORTERS)), "cmdCode": ",".join(part), "flowCode": "M",
                                              "period": year, "partnerCode": 0, "partner2Code": 0, "customsCode": "C00", "motCode": 0},
                                 headers={"User-Agent": "feasibility-study-tool/1.0 (educational)"}, timeout=60)
                if r.status_code == 200:
                    break
                time.sleep(5 * (attempt + 1))
            r.raise_for_status()
            rows = r.json().get("data") or []
            for x in rows:
                if (x.get("netWgt") or 0) > 1000 and (x.get("primaryValue") or 0) > 0:
                    obs.setdefault(x["cmdCode"], []).append((x["reporterCode"], year, x["primaryValue"] / x["netWgt"] * 1000))
            log(year, i, len(rows))
            time.sleep(pause)
    return obs


def summarise(obs: dict, texts: dict | None = None) -> dict:
    out = {}
    for hs, v in sorted(obs.items()):
        u = sorted(x[2] for x in v)
        q = statistics.quantiles(u, n=4) if len(u) > 3 else [u[0], statistics.median(u), u[-1]]
        out[hs] = {"usd": float(f"{statistics.median(u):.4g}"), "low": float(f"{q[0]:.4g}"), "high": float(f"{q[2]:.4g}"), "n": len(u),
                   "years": sorted({x[1] for x in v}), "text": (texts or {}).get(hs, "")}
    return out


if __name__ == "__main__":
    old = table()["codes"]
    names = {k: v.get("text", "") for k, v in old.items()}
    result = summarise(fetch(codes_needed()), names)
    FILE.write_text(json.dumps({"source": "UN Comtrade public preview API, imports from the world, median unit value (CIF)",
                                "reporters": list(REPORTERS.values()), "retrieved": time.strftime("%Y-%m-%d"), "codes": result},
                               ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(result), "codes")
