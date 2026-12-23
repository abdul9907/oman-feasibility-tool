"""Process intelligence: recognise the kind of plant and draft a typed, sized list of its main equipment.

A *family* is one plant route of :mod:`ofa.knowledge.routes` (what is done in which machines). A product that is in the
process catalogue has its route; any other text is matched by formulation codes, keywords and shared words with the
catalogue, and the answer says how sure the match is.

What is traceable and what is not (shown to the user on every row):
* COST: from a published equation where one exists, otherwise a labelled screening reference cost
  (``ofa.costing.equipment_types``), both escalated with CEPCI.
* SIZE: an "AI draft – unverified" screening estimate from the plant's own duties (product rate, raw materials, heat,
  electric load) with the rule written next to each item. It must be confirmed by a process design or a vendor.

Recognition is rule based, so it works offline. Claude can optionally propose a list for an unusual process
(``claude_equipment``); its answer is validated against the cost database and costed locally, never by the model.
"""
from __future__ import annotations

import json
import math
import re
from typing import Optional

from ofa.costing.correlations import CORRELATIONS, QUOTE_ONLY_KINDS
from ofa.knowledge import catalog, plant
from ofa.knowledge.routes import routes

SIZE_DRAFT = plant.SIZE_DRAFT
CLAUDE_SIZE_DRAFT = "Claude draft – unverified size"
T_PER_UNIT = 0.0005      # count units (bottles, pieces) are taken as 0.5 kg each for sizing; stated on the page

# shapes the 3D layout can draw (equipment types + quote-only kinds)
SHAPES = sorted({c.kind for c in CORRELATIONS.values()} | set(QUOTE_ONLY_KINDS) | {"skid"})

# every plant route: {name, steps, solid, group}
FAMILIES: dict[str, dict] = {
    r.id: dict(name=r.name, steps=list(r.steps), solid=r.solid, group=r.env) for r in routes().values()}

# Groups of similar plants: words that point to them, the default route and whether the product is a solid. They serve
# typed products that are not in the catalogue, and the environment page (limits and typical emissions per group).
GROUPS: dict[str, dict] = {
    "lime_calcination": dict(route="lime_calcination", solid=True, words="quicklime, calcination, calcine, kiln, "
        "dolomite, dolime, burnt lime, lime"),
    "lime_hydration": dict(route="lime_hydration", solid=True, words="hydrated lime, slaked, slaking, hydrator, "
        "calcium hydroxide, milk of lime"),
    "bottling": dict(route="bottled_water", solid=False, words="bottled, bottling, drinking water, mineral water, "
        "juice, beverage, soft drink"),
    "syngas_methanol": dict(route="syngas_methanol", solid=False, words="methanol, syngas, synthesis gas, "
        "steam reforming, smr, dme, gas to liquids"),
    "ammonia": dict(route="ammonia", solid=False, words="ammonia, haber, nh3"),
    "urea": dict(route="urea", solid=True, words="urea, carbamide"),
    "sulfuric_acid": dict(route="sulfuric_acid", solid=False, words="sulfuric, sulphuric, h2so4, oleum, contact process"),
    "fermentation": dict(route="ethanol_ferm", solid=False, words="ethanol, fermentation, bioethanol, alcohol, yeast, "
        "lactic acid, citric acid, brewery, distillery, dates"),
    "biodiesel": dict(route="biodiesel", solid=False, words="biodiesel, fame, transesterification, used cooking oil, "
        "ester, glycerol, glycerin"),
    "chlor_alkali": dict(route="chlor_alkali", solid=False, words="chlor, caustic soda, sodium hydroxide, chlorine, "
        "hypochlorite, naoh, brine electrolysis"),
    "hydrogen": dict(route="hydrogen", solid=False, words="hydrogen, electrolysis, electrolyser, electrolyzer, green h2, h2"),
    "pcc_marble": dict(route="pcc_marble", solid=True, words="precipitated calcium carbonate, pcc, marble waste, "
        "marble powder, marble sludge, carbonation"),
    "minerals": dict(route="mineral_grinding", solid=True, words="gypsum, silica, sand, aggregate, marble, "
        "limestone powder, calcium carbonate, gcc, chromite, copper concentrate, ore, mineral, crushing, grinding, "
        "dolomite powder"),
    "fertilizer_granulation": dict(route="fertilizer_granulation", solid=True, words="npk, fertilizer, fertiliser, "
        "compound fertilizer, granulation, superphosphate, ssp, dap, map, potash"),
    "polymer_processing": dict(route="polymer_processing", solid=True, words="hdpe, pvc, pipe, polymer, plastic, "
        "extrusion, film, moulding, molding, pet, polyethylene, polypropylene, masterbatch, recycling, preform, "
        "disposables, syringe, bags"),
    "air_separation": dict(route="air_separation", solid=False, words="air separation, oxygen, nitrogen, argon, asu, "
        "industrial gases, cryogenic"),
    "liquid_blending": dict(route="liquid_blend", solid=False, words="detergent, soap, shampoo, lubricant, lube, "
        "paint, coating, adhesive, blending, formulation, cosmetic, disinfectant, liquid fertilizer, surfactant"),
    "food_processing": dict(route="dry_mix_food", solid=False, words="milk, dairy, yogurt, cheese, edible oil, "
        "oil refining, date paste, date syrup, food, sugar, flour, tomato, fish, honey, bakery, bread, "
        "biscuit"),
    "refining_distillation": dict(route="liq_rxn_distill", solid=False, words="refinery, refining, distillation, "
        "solvent, naphtha, diesel, kerosene, condensate, base oil, petrochemical, benzene, xylene, re-refining, used oil"),
    "green_ammonia": dict(route="green_ammonia", solid=False, words="green ammonia, renewable ammonia, e-ammonia, "
        "electrolytic ammonia, power-to-ammonia"),
    "cement": dict(route="cement", solid=True, words="cement, clinker, portland"),
    "glass": dict(route="glass", solid=True, words="glass, float glass, container glass, glass bottles"),
    "ceramics": dict(route="brick", solid=True, words="ceramic, tiles, porcelain, sanitaryware, bricks"),
    "metals": dict(route="steel_fab", solid=True, words="steel, rebar, billet, aluminium, aluminum, copper, metal, "
        "rolling mill, foundry, cathode"),
    "pharma_solid": dict(route="pharma_solid", solid=True, words="tablet, capsule, nutraceutical, pharmaceutical, "
        "pharma, vitamin"),
    "sterile_liquids": dict(route="sterile_liquids", solid=False, words="iv fluid, infusion, saline, injectable, "
        "sterile, dialysis"),
    "assembly": dict(route="assembly", solid=True, words="solar panel, solar module, battery, batteries, assembly, "
        "electronics, pv module"),
    "paper_packaging": dict(route="paper_packaging", solid=True, words="paper, carton, corrugated, tissue, "
        "paperboard, cardboard"),
    "textiles": dict(route="textiles", solid=True, words="textile, yarn, fabric, garment, spinning, weaving, dyeing"),
    "concrete": dict(route="concrete", solid=True, words="concrete, ready-mix, blocks, precast, pavers"),
    "ammonium_sulphate": dict(route="crystal_salt", solid=True, words="ammonium sulphate, ammonium sulfate"),
    "co2_recovery": dict(route="co2_recovery", solid=False, words="carbon dioxide, co2, dry ice, liquid co2"),
    "hydrogen_peroxide": dict(route="hydrogen_peroxide", solid=False, words="hydrogen peroxide, h2o2"),
    "agro_dry_formulation": dict(route="agro_dry_formulation", solid=True, words="wdg, water dispersible granules, "
        "water-dispersible granules, dispersible granule, wettable powder, wettable sulfur, wettable sulphur, "
        "dry flowable, fungicide, insecticide, herbicide, pesticide, acaricide, agrochemical, crop protection"),
    "agro_liquid_formulation": dict(route="agro_liquid_formulation", solid=False, words="emulsifiable concentrate, "
        "suspension concentrate, soluble concentrate, soluble liquid, oil dispersion, suspo-emulsion, micro-emulsion, "
        "capsule suspension"),
}

_SOLID_HINTS = ["powder", "granul", "pellet", "mineral", "cement", "crush", "bag", "solid", "flake", "brick", "block"]


def _text(*parts) -> str:
    return " ".join(p for p in parts if p).lower()


def route_of(family: str) -> str:
    """The plant route of a family id, also for the group names used in projects saved by earlier versions."""
    if family in FAMILIES:
        return family
    return GROUPS[family]["route"] if family in GROUPS else "generic_solid"


def steps_of(design: dict) -> list:
    """Process steps of a stored equipment design: those of its library process, else of its plant type."""
    ref = catalog.processes().get(design.get("process") or "")
    if ref is not None and ref.route == design.get("family"):
        return list(plant.route_for(ref.id).steps)
    return FAMILIES[route_of(design.get("family") or "")]["steps"]


def group_of(family: str) -> str:
    """The group (environment and keyword class) of a plant route; an old group id stays as it is."""
    r = routes().get(family)
    return r.env if r else family


def _nearest(text: str, group: Optional[str] = None, solid: Optional[bool] = None) -> tuple[Optional[catalog.Process], float]:
    """(the catalogue process sharing most words with the text, its score), within a group and product phase when given."""
    for score, p in catalog.scored(text):
        r = routes()[p.route]
        if score < 0.4:
            break
        if (group is None or r.env == group) and (solid is None or r.solid == solid):
            return p, score
    return None, 0.0


def recognize(product: str = "", industry: str = "", technology: str = "", description: str = "") -> dict:
    """Return {family, name, group, process, how, matched, score, sure, alternatives, form} for the described process.

    Order of evidence: a process of the library; then keywords (product name 2, technology/description 1, industry 0.5),
    where a formulation code in the product name (WDG, WP, SC, EC...) adds 3 to the matching formulation group. The
    product's physical form (``forms.product_form``) then removes groups of the wrong phase when they rest only on the
    industry name, so an industry word cannot turn a granule plant into a liquid one. Inside the group the closest library
    process gives the route. ``process`` is that library process (None for the generic fallback). A match that rests only
    on the industry name is reported as weak. ``sure`` is False when the user should check the process."""
    from ofa.knowledge.forms import FLUID_WORDS, SOLID_WORDS, product_form
    from ofa.knowledge.processes import find_template
    form_words = set(FLUID_WORDS) | set(SOLID_WORDS)
    form = product_form(product, technology, description)

    def result(fid, how, matched, score, alternatives=(), process=None, sure=True):
        return dict(family=fid, name=FAMILIES[fid]["name"], group=group_of(fid), process=process, how=how, matched=list(matched),
                    score=round(score, 2), sure=sure, alternatives=[a for a in dict.fromkeys(alternatives) if a != fid][:3], form=form)
    tid, T = find_template(product, industry)
    if tid != "generic":
        return result(T["route"], "process of the library", [T["product"]], 10.0, process=T["process_id"])
    prod, detail, ind = _text(product), _text(technology, description), _text(industry)

    def hit(k, t):
        return re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?:s|es)?(?![a-z0-9])", t) is not None
    scores = []
    for gid, G in GROUPS.items():
        hits = [k for k in G["words"].split(", ") if hit(k, prod) or hit(k, detail) or hit(k, ind)]
        s = sum((2.0 if hit(k, prod) else 1.0 if hit(k, detail) else 0.5) + 0.15 * len(k.split()) for k in hits)
        strong = any(hit(k, prod) or hit(k, detail) for k in hits)
        if form["code"] and gid == ("agro_dry_formulation" if form["phase"] == "solid" else "agro_liquid_formulation"):
            s, strong = s + 3.0, True
            hits = [form["code"]] + hits
        if hits:
            scores.append((s, gid, hits, strong))
    dropped, solid = [], None
    if form["phase"]:
        solid = form["phase"] == "solid"
        # a group named in the product or technology text keeps its place (milk powder is still a dairy process); one
        # found only through the industry name, or beaten by a formulation code, does not

        def keep(x):
            return GROUPS[x[1]]["solid"] == solid or (x[3] and not form["code"])
        dropped = [x[1] for x in scores if not keep(x)]
        scores = [x for x in scores if keep(x)]
    scores.sort(key=lambda x: -x[0])
    note = f"; product form: {form['phase']} ({', '.join(form['evidence'])})" if form["phase"] else ""
    words = _text(product, technology, description)
    if scores and scores[0][3]:
        s, gid, hits, _ = scores[0]
        near = _nearest(words, gid, solid)[0] or _nearest(words, gid)[0]
        fid = near.route if near and not form["code"] else GROUPS[gid]["route"]
        rep = near if near and near.route == fid else plant.representatives().get(fid)
        sure = bool(form["code"] or (rep and catalog.coverage(product or words, rep, " ".join(hits), form_words) >= 0.5))
        return result(fid, "keyword match" + note, hits, s, [GROUPS[g]["route"] for _, g, _, _ in scores[1:4]], rep and rep.id, sure=sure)
    near, close = _nearest(words, None, solid)
    if near and _nearest(" ".join(w for w in words.split() if w not in form_words))[0] is None:
        near = None                                  # only a word for the form (powder, flakes) is shared: no evidence
    if near:
        return result(near.route, f"closest process of the library: {near.name}" + note, [near.name], 1.0,
                      [GROUPS[g]["route"] for _, g, _, _ in scores[:3]], near.id, sure=close >= 0.6 and catalog.coverage(product or words, near, skip=form_words) >= 0.5)
    if scores:
        s, gid, hits, _ = scores[0]
        fid = GROUPS[gid]["route"]
        rep = plant.representatives().get(fid)
        return result(fid, "industry name only (weak match: check it)" + note, hits, s,
                      [GROUPS[g]["route"] for _, g, _, _ in scores[1:4]], rep and rep.id, sure=False)
    if solid is None:
        solid = any(h in _text(product, industry, technology, description) for h in _SOLID_HINTS)
    how = "no keyword matched: generic fallback" + note
    if dropped:
        how += f" (keyword groups of the wrong phase set aside: {', '.join(FAMILIES[GROUPS[g]['route']]['name'] for g in dropped[:2])})"
    return result("generic_solid" if solid else "generic_fluid", how, [], 0.0, sure=False)


def product_rate_tph(capacity_t_per_year: float, hours_per_day: float = 24, days_per_year: float = 330) -> float:
    hours = max(hours_per_day * days_per_year, 1.0)
    return max(capacity_t_per_year / hours, 0.01)


def draft_equipment(family: str, tph: float) -> list[dict]:
    """Sized equipment list for a plant route at a product rate (t/h), with the consumptions of the route's typical product.
    Each item: {name, kind, correlation, params, quantity, step, size_basis, size_rule, note, include, quote_usd}."""
    r = routes()[family]
    tpy = tph * r.hours * r.days
    rep = plant.representatives().get(family)
    if rep is None:
        return plant.items(r, plant.context(tpy, r.hours, r.days, raw=1.1, kwh=150, mmbtu=1.0, rho=r.rho, bulk=r.bulk))
    return plant.process_items(rep, tpy)


def design_for(p) -> dict:
    """Equipment design for a project: the stored one, or a fresh draft for the recognised plant."""
    if getattr(p, "equipment_design", None) and p.equipment_design.get("items"):
        return p.equipment_design
    return new_design(p)


def annual_tonnes(p) -> float:
    """Nameplate production in t/yr from the project's capacity and unit (any rate unit the tool accepts)."""
    from ofa.units import OperatingSchedule, rate_to_annual
    s = p.spec
    if not s.capacity_value:
        return 0.0
    annual, base = rate_to_annual(s.capacity_value, s.capacity_unit or "t/year",
                                  OperatingSchedule(s.hours_per_day, s.days_per_year))
    if base == "t":
        return annual
    if base == "m3":
        return annual * (s.density_kg_m3 or 1000.0) / 1000.0
    if base == "unit":
        return annual * T_PER_UNIT
    return annual


def project_context(p, family: str, process: Optional[str] = None) -> dict:
    """Duties of the project's own plant: its capacity and hours with its own raw materials, power, heat and water per
    tonne; a figure the project does not hold is taken from the library process (or the route's typical product)."""
    from ofa.data.apply import unit_factor
    from ofa.data.lpg import MMBTU_PER_T
    r = routes()[family]
    ref = catalog.processes().get(process or "") or plant.representatives().get(family)
    if ref is not None and ref.route != family:
        ref = plant.representatives().get(family)
    per = T_PER_UNIT if "unit" in (p.spec.capacity_unit or "") else 1.0

    def use(cat, factor=1.0):
        return sum(m.specific_consumption * (unit_factor(cat, m.unit) or 1.0) for m in p.opex.materials if m.category == cat) * factor / per
    dilute = {catalog.materials()[mid].name for mid in plant.DILUTE}
    raw = sum(m.specific_consumption for m in p.opex.materials if m.unit == "t" and m.category == "Raw materials" and m.name not in dilute) / per
    heat = use("Natural gas") + use("LPG", MMBTU_PER_T)
    feed = sum(q for mid, q in ref.raws if mid == "ng") if ref else 0.0
    if feed and heat:                                   # part of the gas is raw material, not heat
        heat = max(heat - feed * plant.MMBTU_PER_T_GAS, 0.3 * heat)
    return plant.context(annual_tonnes(p), p.spec.hours_per_day, p.spec.days_per_year,
                         raw=raw or (plant.stored_raw(ref) if ref else 1.0), kwh=use("Electricity") or (ref.kwh if ref else 150),
                         mmbtu=heat or (ref.mmbtu if ref else 0.0), water=use("Water") or (ref.water if ref else 0.5),
                         rho=(ref.rho if ref else 0) or r.rho or 1.0, bulk=(ref.bulk if ref else 0) or r.bulk)


def new_design(p, family: Optional[str] = None, process: Optional[str] = None) -> dict:
    """A fresh equipment design. ``family`` (a plant route) and ``process`` (a catalogue id) override the recognition."""
    rec = recognize(p.meta.product, p.meta.industry, p.meta.technology, p.meta.description)
    stored = p.process or {}
    family = family or (stored.get("family") if stored.get("family") in FAMILIES else None)
    fam = family or rec["family"]
    pid = process or stored.get("process_id") or rec["process"]
    ref = catalog.processes().get(pid or "")
    if ref is None or ref.route != fam:
        ref = plant.representatives().get(fam)
    tph = product_rate_tph(annual_tonnes(p), p.spec.hours_per_day, p.spec.days_per_year)
    route = plant.route_for(ref.id) if ref else routes()[fam]
    items = plant.items(route, project_context(p, fam, ref and ref.id), ref.x if ref else 1.0)
    return dict(family=fam, recognition=rec, process=ref and ref.id, tph=round(tph, 3), items=items)


# ---------------------------------------------------------------------------------------------- optional Claude
CLAUDE_SCHEMA = """Return JSON only: {"family_name": str, "items": [{"name": str, "kind": one of %s,
"correlation": one of %s or null, "params": {size inputs in the SI units listed for that correlation},
"quantity": int, "step": int 0-5, "size_rule": "one sentence: how you sized it"}]}. 6-14 items.
Use null correlation for equipment that is not in the list (it will need a quotation). Do NOT give costs."""


def correlation_menu() -> str:
    return "; ".join(f"{c.id}({', '.join(f'{k} [{u}]' for k, _, u, _ in c.params)})" for c in CORRELATIONS.values() if c.basis != "factor")


def validate_items(raw: list) -> list[dict]:
    """Keep only well-formed items; correlations must exist and sizes must be positive numbers."""
    out = []
    for it in raw[:20]:
        try:
            name = str(it["name"])[:80]
            kind = it.get("kind") if it.get("kind") in SHAPES else "other"
            cid = it.get("correlation")
            params = {}
            if cid:
                if cid not in CORRELATIONS:
                    cid = None
                else:
                    for k, _, _, default in CORRELATIONS[cid].params:
                        v = float((it.get("params") or {}).get(k, default))
                        if not math.isfinite(v) or v < 0 or (v == 0 and k not in ("pressure", "agitator_kw", "trays")):
                            raise ValueError(k)
                        params[k] = v
                    kind = kind if kind != "other" else CORRELATIONS[cid].kind
            out.append(dict(name=name, kind=kind, correlation=cid, params=params,
                            quantity=min(max(int(it.get("quantity", 1)), 1), 50),
                            step=min(max(int(it.get("step", 0)), 0), 8),
                            size_basis=CLAUDE_SIZE_DRAFT if cid else "", size_rule=str(it.get("size_rule", ""))[:200],
                            note="", include=True, quote_usd=None))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def claude_equipment(description: str, tph: float, api_key: Optional[str] = None, model: Optional[str] = None,
                     client=None) -> list[dict]:
    """Ask Claude for a main-equipment list. Only the process text and rate are sent (no names or e-mails)."""
    from ofa.ai.assistant import configured_key, configured_model
    if client is None:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key or configured_key())
    prompt = (f"Process: {description}\nProduct rate: {tph:.2f} t/h\nCorrelations: {correlation_menu()}\n\n"
              + CLAUDE_SCHEMA % (SHAPES, list(CORRELATIONS)))
    resp = client.messages.create(
        model=model or configured_model(), max_tokens=4000,
        system="You are a process engineer listing the main equipment of a plant for a screening cost estimate. "
               "Size items realistically for the rate given. Output JSON only.",
        messages=[{"role": "user", "content": prompt}])
    if getattr(resp, "stop_reason", None) == "refusal":
        raise ValueError("The AI service declined the request")
    text = "".join(getattr(b, "text", "") for b in resp.content)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in the AI answer")
    items = validate_items(json.loads(m.group(0)).get("items", []))
    if not items:
        raise ValueError("the AI answer had no usable equipment items")
    return items
