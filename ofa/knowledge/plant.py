"""From a route and a capacity to a sized equipment list, and from a catalogue process to a full draft template.

``items`` sizes every machine of a route (:mod:`ofa.knowledge.routes`) for the duties of the project: product rate, raw
materials, heat and electric load. A duty above the largest single machine is split over parallel machines; below the
smallest one, the smallest is bought. ``template`` gives a catalogue process the same shape as the hand-written templates
in :mod:`ofa.knowledge.processes`, so the drafter, reports and environment page treat both alike.
"""
from __future__ import annotations

import math
from functools import lru_cache

from ..data import trade_prices
from . import catalog
from .routes import Route, evaluate, routes
from .variants import route_for

FX = 0.3845                     # OMR per USD (the rial is pegged)
KW_PER_MMBTU_H = 293.07
MMBTU_PER_T_GAS = 49.0          # natural gas, higher heating value about 51.7 GJ/t
DILUTE = ("seawater", "bittern")        # pumped straight through, never stored: outside the raw-material duty F
RAW_BULK = 0.8                  # t/m³, mean for stored raw materials
SIZE_DRAFT = "AI draft – unverified size"
DRAFT = "AI draft – unverified"
STOICH = "Stoichiometric"
TRADE = "Trade statistics (UN Comtrade)"
SCREEN_PRICE = "Screening price – unverified"
DUTY = {"P": "product {P:,.3g} t/h", "V": "product {V:,.3g} m³/h", "F": "raw materials {F:,.3g} t/h", "H": "process heat {H:,.4g} kW",
        "EL": "electric load {EL:,.4g} kW", "VD": "product {VD:,.4g} m³/day", "SD": "bulk product {SD:,.4g} m³/day",
        "PD": "product {PD:,.4g} t/day", "FD": "raw materials {FD:,.4g} m³/day"}
# service systems: (equipment type, name, duty from the context)
UTILITIES = {
    "power": ("u_power", "Electrical substation", lambda c: 1.3 * c["EL"]),
    "cooling": ("u_cooling", "Cooling tower", lambda c: (0.6 * c["H"] + 0.5 * c["EL"]) / 11.6),
    "boiler": ("u_boiler", "Steam boiler house", lambda c: 0.8 * c["H"]),
    "oilheat": ("u_oilheat", "Thermal-oil heater", lambda c: 0.5 * c["H"]),
    "water": ("u_water", "Water treatment and tank", lambda c: 1.2 * c["W"]),
    "air": ("u_air", "Compressed-air station", lambda c: 0.08 * c["EL"]),
    "chiller": ("u_chiller", "Chilled-water plant", lambda c: 0.35 * c["EL"]),
    "effluent": ("u_effluent", "Effluent treatment", lambda c: 24 * 0.6 * c["W"]),
    "flare": ("u_flare", "Flare", lambda c: 0.1 * c["P"]),
    "nitrogen": ("u_nitrogen", "Nitrogen unit", lambda c: 0.03 * c["P"])}
# how the head count follows the capacity: continuous plants hardly need more people, assembly halls do
STAFF_EXPONENT = {"fluid": 0.25, "solid_fluid": 0.35, "solid": 0.40, "lines": 0.65}


def context(tpy: float, hours: float = 24, days: float = 330, raw: float = 1.1, kwh: float = 100.0, mmbtu: float = 0.0,
            water: float = 0.5, rho: float = 1.0, bulk: float = 0.0) -> dict:
    """Duties of a plant making ``tpy`` t/yr; raw t, kWh, MMBtu and m³ of water are per tonne of product."""
    p = max(tpy, 0.001) / max(hours * days, 1.0)
    pd = max(tpy, 0.001) / max(days, 1.0)
    return dict(P=p, V=p / rho, F=p * raw, H=max(p * mmbtu * KW_PER_MMBTU_H, 1.0), EL=max(p * kwh, 1.0), W=p * water, PD=pd,
                VD=pd / rho, SD=pd / (bulk or 0.7), FD=pd * raw / RAW_BULK)


def items(route: Route, ctx: dict, x: float = 1.0) -> list[dict]:
    """Sized equipment of a route, machines first and the utility and civil items (cost inside the plant factors) last.
    ``x`` multiplies the size of the special machines (types without a published cost equation)."""
    from ..costing.correlations import CORRELATIONS
    main, factor = [], []
    for step, name, tid, expr, count in route.equipment:
        c = CORRELATIONS[tid]
        size = evaluate(expr, ctx)
        scale = x if x != 1.0 and c.basis == "screening" and not expr.startswith("=") else 1.0
        (factor if c.basis == "factor" else main).append(_item(name, c, size * scale, count, step, _rule(expr, ctx, count, scale)))
    for u in route.util:
        tid, name, duty = UTILITIES[u]
        size = duty(ctx)
        factor.append(_item(name, CORRELATIONS[tid], size, 1, -1, "from the plant's total load"))
    if route.bop:
        main.append(dict(name="Exchangers, drums, pumps and spares not listed", kind="skid", correlation=None, params={}, quantity=1,
                         step=min(3, len(route.steps) - 1), size_basis=SIZE_DRAFT, size_rule=f"{route.bop:.0%} of the listed equipment",
                         note="", include=True, quote_usd=None, allowance=route.bop))
    return main + factor


def _rule(expr: str, ctx: dict, count: int, x: float) -> str:
    if expr.startswith("="):
        return "typical fixed size for screening"
    parts = expr.split("*")
    names = [DUTY[p].format(**ctx) for p in parts if p in DUTY]
    nums = [p for p in parts if p not in DUTY]
    if x != 1.0:
        nums.append(f"{x:g} (this product)")
    return " × ".join(names + nums) + (f", {count} units each" if count > 1 else "")


def _item(name, c, size, count, step, rule) -> dict:
    lo, hi = c.unit_range
    n = 1
    if size > hi:
        n = math.ceil(size / hi * 0.999)
        size /= n
        rule += f"; split over {n} parallel units (largest single unit {hi:,g} {c.params[0][2]})"
    elif size < lo:
        rule += f"; smallest standard unit {lo:g} {c.params[0][2]} taken"
        size = lo
    return dict(name=name, kind=c.kind, correlation=c.id, params={c.params[0][0]: float(f"{size:.3g}")}, quantity=count * n,
                step=step, size_basis=SIZE_DRAFT, size_rule=rule, note="", include=True, quote_usd=None)


# ------------------------------------------------------------------------------------------------ route defaults
@lru_cache(maxsize=1)
def representatives() -> dict:
    """Route id to the catalogue process that stands for it (the one of median size among those using the route)."""
    by: dict = {}
    for p in catalog.processes().values():
        by.setdefault(p.route, []).append(p)
    return {r: sorted(ps, key=lambda p: p.kty)[len(ps) // 2] for r, ps in by.items()}


def stored_raw(p: catalog.Process) -> float:
    """Tonnes of raw materials handled and stored per tonne of product (without sea water and brines)."""
    return sum(q for mid, q in p.raws if mid not in DILUTE) or 1.0


def process_context(p: catalog.Process, tpy: float, hours: float = 0, days: float = 0) -> dict:
    r = routes()[p.route]
    return context(tpy, hours or r.hours, days or r.days, raw=stored_raw(p), kwh=p.kwh, mmbtu=p.mmbtu, water=p.water,
                   rho=p.rho or r.rho or 1.0, bulk=p.bulk or r.bulk)


def process_items(p: catalog.Process, tpy: float, hours: float = 0, days: float = 0) -> list[dict]:
    return items(route_for(p.id), process_context(p, tpy, hours, days), p.x)


# ------------------------------------------------------------------------------------------------ prices
def usd_price(hs: str, screening: float) -> tuple[float, str, str]:
    """(USD/t, status, basis). ``screening`` is the tool's own price for the grade meant here. It counts as confirmed by trade
    statistics when it lies inside the middle half of the import unit values of its HS code; a small distance (a third) is
    corrected to the nearest end. Further away the code mixes other grades or branded goods, so the screening price stands
    alone and says so."""
    t = trade_prices.price(hs) if hs else None
    if t and t["n"] >= 3 and screening / 3 <= t["usd"] <= screening * 3:
        usd = min(max(screening, t["low"]), t["high"])
        if screening / 1.35 <= usd <= screening * 1.35:
            return usd, TRADE, (f"{usd:,.0f} USD/t, inside the import unit values of HS {hs} in {min(t['years'])}-{max(t['years'])}: median "
                                f"{t['usd']:,.0f}, middle half {t['low']:,.0f} to {t['high']:,.0f} USD/t ({t['n']} country-years, UN "
                                "Comtrade). Border values of mixed grades, not a quotation")
    why = (f". The import values of HS {hs} (middle half {t['low']:,.0f} to {t['high']:,.0f} USD/t, UN Comtrade) cover other grades and "
           "branded goods too and were not used" if t else "")
    return screening, SCREEN_PRICE, f"Screening price of about {screening:,.0f} USD/t{why}. Replace it with a quotation"


def product_price(p: catalog.Process) -> dict:
    """Reference selling price of a catalogue product in OMR/t: {omr, status, basis}."""
    usd, status, basis = usd_price(p.hs, p.usd)
    return dict(omr=_sig(usd * FX), status=status, basis=basis)


def _sig(v: float, n: int = 3) -> float:
    return float(f"{v:.{n}g}")


# ------------------------------------------------------------------------------------------------ catalogue template
def factor_preset(r: Route) -> str:
    return "lines" if r.lines else r.phase


@lru_cache(maxsize=None)
def template(pid: str) -> dict:
    """A catalogue process in the shape of ``processes.TEMPLATES``. All consumptions are screening figures (DRAFT)."""
    p = catalog.processes()[pid]
    r = route_for(pid)
    M = catalog.materials()
    heat_step = next((e[0] for e in r.equipment if any(k in e[3] for k in ("H*", "H")) and e[3][0] == "H"), 2)
    mats = []
    for mid, q in p.raws:
        m = M[mid]
        if mid == "ng" and "rawgas" not in p.flags:
            mats.append(dict(name="Natural gas (feed)", category="Natural gas", unit="MMBtu", sc=_sig(q * MMBTU_PER_T_GAS), basis=DRAFT,
                             note=f"{q:g} t of gas as raw material per t × {MMBTU_PER_T_GAS:g} MMBtu/t", price=0.0, price_basis=None,
                             imported=False, step=0))
            continue
        name = "Raw field gas (feedstock)" if mid == "ng" else m.name
        if m.local:
            usd, status, why = m.usd, SCREEN_PRICE, f"Local screening price of about {m.usd:,.3g} USD/t delivered. Replace it with a quotation"
        else:
            usd, status, why = usd_price(m.hs, m.usd)
        mats.append(dict(name=name, category="Raw materials", unit="t", sc=q, basis=DRAFT,
                         note="Screening consumption from the recipe or reaction with usual losses", price=_sig(usd * FX),
                         price_basis=status, price_note=why, imported=not m.local, step=0))
    if p.packs:
        for k in p.packs:
            name, usd = catalog.PACKAGING[k]
            mats.append(dict(name=name, category="Packaging", unit="t", sc=1.0, basis=DRAFT, note="Per tonne of packed product",
                             price=_sig(usd * p.pk * FX), price_basis=SCREEN_PRICE,
                             price_note="Screening cost of the usual pack. Replace it with a quotation", imported=False, step=5))
    if p.kwh:
        mats.append(dict(name="Electricity", category="Electricity", unit="kWh", sc=p.kwh, basis=DRAFT,
                         note="Typical use of this kind of plant, machines and utilities", price=0.0, price_basis=None, imported=False, step=2))
    if p.mmbtu:
        mats.append(dict(name="Natural gas (process heat)", category="Natural gas", unit="MMBtu", sc=p.mmbtu, basis=DRAFT,
                         note=f"About {p.mmbtu * 1.055:.2g} GJ/t for heating, drying or steam", price=0.0, price_basis=None,
                         imported=False, step=heat_step))
    if p.water:
        mats.append(dict(name="Water", category="Water", unit="m3", sc=p.water, basis=DRAFT, note="Process and make-up water", price=0.0,
                         price_basis=None, imported=False, step=1))
    for m in mats:
        m["step"] = min(m["step"], len(r.steps) - 1)
    ref, eng, ops, adm = r.staff
    ops *= p.st
    land_exp = 1.0 if any(e[2].startswith("pond") for e in r.equipment) else 0.5        # ponds grow with the output
    feed = sum(q for mid, q in p.raws if mid == "ng" and "rawgas" not in p.flags)
    kgas = {} if not feed else {"carbon_in_product": 0.0 if p.route in ("hydrogen", "ammonia", "dri") else round(0.7 * feed * 2.74, 3)}
    return dict(
        product=p.name, unit="t", aliases=p.aliases, technology=r.name, preset=factor_preset(r), hours=r.hours, days=r.days,
        lifetime=r.life, construction_years=r.build, reaction=" ; ".join(p.rx).replace("->", "→"), steps=list(r.steps), materials=mats,
        emissions=[("CO₂ from the process", p.co2, "t/t", DRAFT)] if p.co2 else [],
        byproducts=[dict(name=n[0].upper() + n[1:], yield_per_unit=t, unit="t", price=_sig(u * FX)) for n, t, u in p.byproducts],
        ref_capacity=ref * 1000.0, equipment=[], staff=[("Management & engineers", max(round(eng), 1), 1800),
                                                       ("Operators & maintenance", max(round(ops), 2), 600),
                                                       ("Administration & sales", max(round(adm), 1), 700)],
        staff_exponent=STAFF_EXPONENT[factor_preset(r)], land_m2=r.land[1] * (ref / r.land[0]) ** land_exp, land_exponent=land_exp,
        logistics=p.logi if p.logi >= 0 else r.logi, pct_revenue=r.pct, route=p.route, process_id=pid, typical_t=p.kty * 1000.0,
        note=p.note, tolling="tolling" in p.flags, **kgas)
