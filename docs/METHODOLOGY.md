# Economic Calculation Methodology

All results are produced by the deterministic engine in `ofa/engine/`. The AI assistant never
calculates financial results. This document is shown in the app's Methodology page and summarised
in the report.

## 1. Conventions
- Currency: Omani Rial (OMR). Foreign-currency equipment is converted using `fx_rates`
  (OMR per unit) with a dated source from the Oman database.
- **Timeline: discrete end-of-year (EOY) cash flows** (Sullivan, Wicks & Koelling, *Engineering
  Economy*, Ch. 4–5). With c construction years and N operating years:

  | EOY | Phase | Cash flows booked there |
  |---|---|---|
  | 0 | Project start (decision) | land premium; if c = 0, the whole investment |
  | 1 … c | Construction | construction year k spends its profile share of fixed capital (and recoverable VAT) at EOY k; loan draws and interest during construction |
  | c | Start-up | working capital committed |
  | c + 1 … c + N | Commissioning & ramp-up, then operation | operating year j at EOY c + j: revenue − OPEX, income tax, working-capital changes, debt service |
  | c + N | Terminal | salvage (market) value and working-capital recovery |

  NPV is the **present worth at EOY 0**: NPV = Σ CF_t (1 + r)^−t for t = 0 … c + N. FW = NPV (1 + r)^(c+N);
  AW = NPV (A/P, r, c + N). Depreciation and the tax holiday start in operating year 1.
- Real (constant-price) analysis by default. If price/cost escalation is entered, the discount
  rate must be nominal; the app shows this reminder.
- Estimate class: preliminary / screening (AACE Class 4–5, typically −30 % to +50 %).

## 2. Production
| Quantity | Formula |
|---|---|
| Nameplate (annual) | capacity converted with the operating schedule: `/year` as entered; `/day` × operating days/year; `/h` × hours/day × days/year |
| Actual production | nameplate × utilization(t) (ramp-up schedule, then steady-state utilization) |
| Saleable production | actual × saleable yield |

Variable inputs (raw materials, utilities) scale with **actual** production; product revenue and
variable logistics scale with **saleable** production; by-products scale with actual production.

## 3. Capital investment (TCI)
Ratio-factor method on delivered purchased-equipment cost (PEC), Peters, Timmerhaus & West (2003),
Table 6-9 presets (solid, solid–fluid, fluid), every factor editable or replaceable by an absolute
OMR value.

| Item | Formula |
|---|---|
| PEC | Σ equipment cost × quantity × FX × cost-index ratio × (capacity / reference capacity)^n |
| Direct costs D | PEC + Σ(installation, instrumentation, piping, electrical, buildings, yard improvements, service facilities) + site infrastructure |
| Indirect costs I | Σ(engineering, construction expenses, legal, contractor fee) |
| Contingency C | c % × (D + I), or preset factor × PEC |
| Customs duty Y | duty rate × PEC of imported, non-exempt items (capitalised) |
| Start-up S | s % × (D + I + C + Y) |
| FCI | D + I + C + Y + S (ex-VAT) |
| Input VAT | VAT rate × applicable share × FCI; recoverable part = timing only; non-recoverable part capitalised |
| Working capital | factor × PEC, % of FCI, months of cash OPEX, or a value |
| **TCI** | **FCI + non-recoverable VAT + land premium + working capital** |

### 3a. Capacity scaling: where the six-tenths rule is (and is not) used

The cost-capacity ("six-tenths") rule, C₂ = C₁ (Q₂/Q₁)ⁿ, is an **empirical correlation for the purchased cost
of equipment items** (Peters, Timmerhaus & West 2003, ch. 6; Turton et al.). n ≈ 0.6 is an average over many
equipment types; published exponents range from about 0.3 to 1.0 (e.g. pumps, compressors, vessels differ), and
the rule is only reliable within roughly a 10-fold capacity range of the quoted size. It is not a law.

How the tool applies it (checked in December 2026):

| Quantity | Scaling with capacity | Why |
|---|---|---|
| Purchased equipment cost (per item) | (Q/Q_ref)ⁿ, n per item (default 0.6, editable) | the empirical rule above; only when the item has a reference capacity |
| Installation, piping, buildings, engineering, contingency, working capital | factors × PEC | Peters Table 6-9 ratio method: they follow PEC, not 0.6 again |
| Total CAPEX / FCI | never scaled directly by 0.6 | would double-count with the factored estimate |
| Raw materials, utilities, consumables | **linear** (specific consumption × production) | mass and energy balances are per tonne |
| Operating labour (capacity alternatives and AI draft only) | (Q/Q_ref)^0.25 | rule of thumb, labelled as such; enter your own staffing |
| Land (capacity alternatives and AI draft only) | (Q/Q_ref)^0.5 | layout heuristic, labelled as such |

Safeguards: the input check warns when an exponent is outside 0.2–1.0 or when the capacity is more than 10× above
or below an item's reference capacity. A user-entered equipment cost without a reference capacity is used as
entered (no scaling). No misuse on OPEX, utilities or materials was found in the code; the AI draft now stores the
reference capacity with each scaled item so a later capacity change rescales it from the right basis.

### 3b. Alternatives (Feasibility gap & make vs trade page)

Each alternative is a complete project evaluated by the same engine (capacity variant, location variant, a
different technology or partial-manufacturing route described as its own project file) or the import-and-trade
option. Mutually exclusive options are ranked by **NPV** at the project discount rate; IRR and payback are shown for
information. The diagnosis lists computed facts only: NPV, MSP vs price, cash cost + capital-recovery charge per
unit (TCI × (A/P, i, N) ÷ annual sales), largest equipment share, largest unit costs, break-even and the one-at-a-time
changes that bring NPV to zero.

### 3c. Values read from PDF documents

Page text is read (pdfplumber) and pages without text are read by OCR (rapidocr, optional). Only numbers followed by
a recognised unit are listed, with their page and line. Nothing enters the calculation until the user ticks it;
imported values are tagged `document:<file> p.<page>` and appear in the assumptions register of the report.
GJ are converted to MMBtu with 1 GJ = 0.947817 MMBtu and hectares to m² with 1 ha = 10,000 m².

### 3c-bis. Vendor quotations (Upload quotation page)

`ofa/documents/quotation.py` reads PDF (text or OCR), Excel, CSV, Word (.docx) and text files. It finds the currency
(stated, column header, or the most frequent one), the date, the Incoterm and the supplier, then each line with a
description and a price. Specification numbers (kW, t/h, m³, bar, mm …) are removed first. Three amounts with
qty × unit price = total (±1 %) are read as such; one amount is the line price (with `2 x`, `qty 2` or `each`
setting the quantity). Sub-total/total lines are used only to check that the items add up; freight, erection and
commissioning are listed as extras and are not ticked by default (the Peters factors already cover them). Items are
matched to the cost lines and the typed equipment list by word overlap with synonyms. Approved prices replace the
matched costs (several items for one line are added together), optionally × 1.10 freight for EXW/FCA/FAS/FOB
prices and × CEPCI(target)/CEPCI(quote year) escalation; each is tagged `document:<file> p.<page> (quotation)`.

### 3d. Main-equipment costs and plant types (Equipment & 3D plant page)

**Process library.** `ofa/knowledge/catalog/` holds 909 processes in 15 industries (908 in the lists; the marble-waste case is found by
typing its name). Each one names its plant type, a typical size, its raw materials per tonne, electricity, heat, water, by-products,
packaging and, for 164 of them, its reactions. Products that share a plant type but not every machine
are written in `catalog/variants.txt` (302 products: machines left out, renamed or added). `ofa/knowledge/routes/` holds the 277 plant types used by the lists (plus two generic
ones for typed products), each with its own six process steps, main machines, staff and plot area. The consumptions are engineering
estimates written for this tool, except where a reaction fixes them; every value is shown as a draft until the user confirms it.

**Sizes.** A machine's size is a rule on the duty of the plant, written next to the item: P product t/h, F raw materials t/h, H process
heat kW, V volume flow, days of storage, and so on. A duty above the largest unit of a machine type is split over parallel units, and
below the smallest unit the smallest one is bought.

**Costs.** 371 machine types in three groups that are never mixed (`ofa/costing/correlations.py`, `equipment_types.py`):

| Group | Number | Basis |
|---|---|---|
| Published equation | 108 | Seider, Lewin, Seader, Widagdo, Gani & Ng (2017), *Product and Process Design Principles*, 4th ed., ch. 16, as coded in BioSTEAM 2.56.1; Seider 2013, Turton, Towler, Perry, Ulrich and others as collected in OpenPyTEA 3.2.3 (see `THIRD_PARTY_NOTICES.md`). The source is listed for every item. About ±25-40 % |
| Screening reference cost | 249 | Special machines (bead mills, tablet presses, kilns, looms, filling lines...) for which no open equation was found: cost of one unit at a reference size, scaled with an exponent. **Engineering estimates written for this tool**, about ±50 %, to be replaced by a vendor quotation |
| Inside the plant factors | 14 | Buildings, substation, cooling water, effluent treatment: drawn and sized, without a cost of their own |

Purchase cost = equation at its own CEPCI × (CEPCI target ÷ CEPCI basis); delivered = purchase × 1.10 (Peters, Timmerhaus & West 2003).
Default target CEPCI 797.9 = 2023 annual average; later values are paywalled and can be typed in. Many lists end with an *allowance* line
(share of the listed equipment) for exchangers, drums, pumps and small machines that are not named one by one. Unknown machines get no
cost until the user enters a quotation, and the page refuses to write the list to the assessment while such a gap remains.

Examples (A in ft², W in lb, S = Q[gpm]·H[ft]^0.5): fixed-head exchanger C = exp(11.4185 − 0.9228 lnA + 0.09861 (lnA)²);
vertical vessel C = exp(7.1390 + 0.18255 lnW + 0.02297 (lnW)²) + 410 D^0.7396 L^0.70684 with W from the ASME shell
thickness (S = 15,000 psi, E = 0.85, 1/8 in corrosion allowance, design pressure max(P + 30 psi, 1.1 P)); centrifugal pump
C = exp(12.1656 − 1.1448 lnS + 0.0862 (lnS)²).

**From equipment to investment.** The factor set follows the kind of plant: the Peters factors for fluid, solid-fluid and solid plants,
and a lower set ("Ready-built machinery lines", total 2.2 × delivered equipment before working capital, a screening estimate of this
tool) for factories made of packaged machines such as bottling, garments or tablets, where little piping is left to do.

**Prices.** Products and raw materials start from the unit value of their HS code in UN Comtrade (mixed grades, several countries,
2023-2024; 871 codes stored in `ofa/data/seed/trade_prices.json`), else from a screening price. Both are labelled and are not quotations.

**3D layout.** Every machine type has its own drawn shape at the size of the list. The arrangement (stores, process hall or outdoor
area, utilities at the back) is made by rules and is indicative, not a plot plan. The reports show the same plant as a picture.

**Checks run on the whole library** (`tests/test_catalogue.py`, `tests/test_product_sweep.py`): every reaction balances; feed and water
cover the product; at its typical size each plant's investment is compared with the usual investment of that kind of plant; the
minimum selling price is compared with the trade price; all plants are drawn, and no two machines overlap; with natural gas and with LPG.
These checks catch gross errors. They do not replace a design or a quotation.

**Products the knowledge base does not know.** `ofa/knowledge/forms.py` reads the product's physical form from its name: CropLife formulation codes (WDG, WP, SC, EC, SL ...) and form words (granules, powder, liquid, emulsion ...). A formulation code adds 3 to the matching formulation family; families found only through the industry name that have the wrong phase are set aside, and an industry-only match is reported as weak. Quick Start shows the recognised family with a picker, and an optional recipe ("sulfur 80 %, kaolin 10 % @ 40") replaces the drafted raw materials: % of product ÷ (1 − 1 % process loss), or kg / t per t as typed; untyped prices stay labelled placeholders. The industry name is optional.

**Initial estimates for unpublished Oman prices.** When the official figure cannot be read (`ofa/data/estimates.py`), the tool starts from an estimate built only from published figures, tagged *Estimate* with its basis, and the user's value always replaces it. CRT (> 100 MWh/yr): the higher of the OPWP 2026 bulk supply tariff for the plant's hours and the 25 baisa/kWh non-residential tariff; the real CRT adds network and supply charges, so this is a low starting point. Industrial gas: 3.00 USD/MMBtu from 1 Jan 2015 (Gulf News / Reuters) × 1.03 per year (increase reported by Raysut Cement) = 4.15 USD/MMBtu for 2026.

**Sizes are drafts.** Every drafted size is labelled *AI draft – unverified size*. Claude may propose a list instead; its JSON is
validated against the database (unknown machine types are dropped to quotation items, negative or missing sizes rejected) and costed
locally. Applying the list replaces the project's equipment lines (USD, delivered, tagged `correlation:<id>`, `screening:<id>` or
`user_supplied` for quotations). No Oman location factor is applied (none published was found).

## 4. Operating cost
- Variable: Σ (specific consumption × actual production × unit price × (1 + duty if imported) ×
  (1 + VAT if input VAT not recoverable)); variable logistics × saleable output; % of revenue items.
- Fixed: manpower (headcount × monthly salary × months × (1 + on-cost)), maintenance % FCI,
  insurance % FCI, land rental (area × OMR/m²/yr), overheads % (labour + maintenance), fixed
  logistics, fixed utility use, other fixed lines.
- Annual electricity cost = annual consumption × tariff; annual raw-material cost = annual
  consumption × unit price (both appear as separate categories).

### 4a. Electricity price (Oman 2026)

Accounts above 100 MWh/yr pay Nama's Cost Reflective Tariff (CRT) = bulk supply cost + transmission + distribution +
supply charges (APSR Decision 44/2024, effective 1 Jan 2025). The bulk part is OPWP's Bulk Supply Tariff 2026
(RO/MWh by month and time band, MIS and DPS tables in `ofa/data/electricity.py`). The tool prices every operating hour
at its band for the plant's pattern (continuous, two shifts 06–22, day shift 07–15, or for any other number of
hours a contiguous window starting 06:00, wrapping past midnight; weekdays 5/7, weekends 2/7 of days): annual average = Σ_months Σ_hours rate × days ÷ Σ energy. MIS, continuous: 16.75 RO/MWh (May–Sep 22.93,
other months 12.29); DPS, continuous: 17.20 RO/MWh. Because the 2026 network and supply charges could not be
retrieved, the BST is never used alone: the user enters the CRT (tag `user_value`), or a network and supply charge
that is added to the weighted BST (tag `estimate:crt_bst_plus_network`, shown as *Estimate*).
Accounts at or below 100 MWh/yr get the flat 25 baisa/kWh non-residential tariff. Utility lines in other units are
converted to the tariff unit (1 MWh = 1,000 kWh, 1 GJ = 277.8 kWh; gas 1 GJ = 0.9478 MMBtu); a unit that cannot be
converted leaves the price empty and the location report says so, instead of mispricing.

### 4a-bis. LPG instead of natural gas (fuel question)
* Equal heat: 1 t LPG = 47.3 GJ = 44.8 MMBtu (IPCC 2006 net calorific value); CO₂ 63.1 against 56.1 kg/GJ for gas. Gas used
  as a feedstock (methanol, ammonia) is replaced at equal energy too, with a warning: LPG is an established reformer feed but
  needs a pre-reformer (Johnson Matthey, *Principles of pre-reforming technology*, 2024), which is not in the equipment cost.
* Only the chosen fuel is priced. The price field next to the fuel question (Quick Start, Setup Wizard, Project Inputs >
  OPEX) starts at the calculated value and can be typed over.
* Price: your own price if entered. Otherwise **75 OMR/t**, the bulk price to industry in Oman stated by the chief executive of
  National Gas Company on the [results call of 26 August 2026](https://allmind.ai/earnings/event/2957422). It comes from a
  machine transcript and the price is subsidised and negotiated, so it is an estimate to confirm, **not an official tariff**
  (none was found for factories). Cross-check: the regulated 1.9 OMR per 22 kg cylinder
  ([Oman Observer](https://www.omanobserver.om/article/1195388/business/energy/ngc-calls-for-lpg-price-review-amid-rising-costs))
  is 86 OMR/t. The export value (Saudi Aramco contract price, December 2026: propane 730, butane 790 USD/t, 50/50 mix = 292 OMR/t)
  is shown as the risk if the subsidy ends.
* Storage: vessels for 7 days of use plus a vaporiser allowance are added to the equipment cost and removed again
  when the plant returns to gas.

* Warning: with LPG the tool also runs the same plant on natural gas (own gas price, or the estimate) and warns when the
  minimum selling price would be lower with gas. The choice stays with the user.

### 4a-ter. Fuel use
Every library process carries its heat demand per tonne (MMBtu), an engineering estimate labelled as a draft. A project without fuel can
get one on Project Inputs > OPEX.

### 4b. Typed products that are not in the library
The name is compared with the library (names, aliases, rarity of the words). An exact or near match uses that process. Otherwise the
closest processes are offered with the reason, and the user picks one; the draft then keeps that plant type and says so. **Search open
sources** on Quick Start reads the Wikipedia article, OpenAlex studies and UN Comtrade for the product and suggests the most
similar library process, the machines the article names and a trade price, each with its link. No number of an article is used. If no
source answers, the tool says so instead of inventing a value.

### 4c. Evidence grade and price search (Evidence & price search page)
* Every cost item is classed by its provenance tag: published or quoted, entered by the user, estimate, or placeholder. Shares are
  of the annual cost, with the investment spread by the capital recovery factor.
* Placeholders above 40 % of the cost: no verdict is given. Below that, NPV is recalculated with placeholder costs 30 % lower and
  50 % higher; if its sign changes, the result is "undecided". An IRR above 50 % on mostly unconfirmed costs also gets no verdict.
* Prices can be looked up in UN Comtrade: customs value ÷ net weight for a six-digit HS code the user picks, for Oman, else
  the UAE or Saudi Arabia, latest of the last four years. The value is tagged with code, country and year and stays an estimate.
* Studies (OpenAlex) and Wikipedia pages are linked for reading only; no number is taken from them.
* With an API key Claude can search the web and draft the process. A figure keeps its link only if the search tool returned that page
  in the same call; otherwise it is labelled as an unverified draft.

## 5. Profit, tax and cash flows
| Line | Formula |
|---|---|
| Revenue | saleable × price + Σ by-product output × by-product price (excl. output VAT) |
| EBITDA | revenue − operating cost |
| Depreciation | straight line (base / life) or declining balance (rate × book), separate classes for buildings and plant; non-cash. Buildings base = (depreciable base − customs duty) × buildings ÷ direct cost; the rest is plant. Any book value left at year N is written off against the salvage value (salvage gain/loss in EBIT) |
| EBIT | EBITDA − depreciation (+ salvage gain in year N) |
| EBT | EBIT − interest |
| Corporate tax | CIT × max(0, EBT − usable losses brought forward); zero in tax-holiday years; losses expire after the carry-forward period; holiday-year losses lapse unless the user enables carry-forward |
| Net profit | EBT − corporate tax (accounting, levered profit) |
| **Project cash flow** | revenue − OPEX − tax on EBIT − fixed-capital spend − ΔWC − recoverable VAT paid + VAT refunded + salvage |
| **Equity cash flow** | project CF + (tax on EBIT − tax on EBT) − interest − principal + debt drawn − interest during construction |

Four quantities are kept distinct: **accounting profit** (net profit), **operating cash flow**
(EBITDA − tax), **project cash flow** (unlevered) and **equity cash flow** (levered).

### Debt
Debt = debt share × TCI, drawn with the construction spending profile. Interest-only grace years,
then annuity (PMT = D·i / (1 − (1+i)^−n)) or equal-principal repayment. Interest is deductible in
the levered P&L. Interest during multi-year construction is paid by equity and treated as
non-deductible (conservative simplification).

## 6. Indicators
| Indicator | Definition |
|---|---|
| NPV (project) | Σ CF_t (1 + r)^−t, unlevered CF, project discount rate r |
| NPV (equity) | Σ CFE_t (1 + k_e)^−t, levered CF, cost of equity k_e |
| IRR | root of NPV(r) = 0 found by scanning −95 %…1000 % for sign changes and refining each bracket with Brent's method. No sign change → "no IRR"; more than one root → all roots reported and the headline IRR withheld (decide on NPV) |
| EBITDA | revenue − cash operating cost (fixed + variable), steady-state year; also the EBITDA margin (EBITDA ÷ revenue) and the average over all operating years. Shown on the dashboard, in scenarios, the PDF summary and the Excel indicator sheet |
| ROI | average annual net profit ÷ TCI |
| Simple payback | years after start-up (EOY c) until cumulative project CF (all outflows up to start-up form the opening balance) ≥ 0, linearly interpolated; also reported from EOY 0 and as the whole EOY at which the balance turns positive (textbook θ, Sullivan Eq. 5-9) |
| Discounted payback | same with CF discounted to EOY 0 (textbook θ′, Eq. 5-10) |
| FW, AW | future worth at the last EOY and equivalent uniform annual worth over EOY 1 … c + N |
| Unit production cost | (OPEX + depreciation) ÷ saleable production, steady-state year; also cash cost and cost including interest, with component breakdown |
| MSP | main-product price P* with project NPV(P*) = 0 over the lifetime at r (Brent's method on the full model, so tax, VAT timing, WC and by-products are all included) |
| Break-even capacity | Q_BE = (fixed OPEX + depreciation) ÷ (unit revenue − unit variable cost), steady-state year, linear cost-volume-profit model; reported as saleable quantity and % of nameplate; cash break-even excludes depreciation |

"Steady-state year" = first operating year after the ramp-up.

## 5a. Free-zone tax holiday and rent (zone rules)

For SEZAD, Sohar, Salalah and Al Mazunah the holiday is set by `ofa/data/zone_rules.py` once the user enters the
zone licence / lease date and the planned Omanisation percentage; the input is then read-only.

| Licence date | Rule | Holiday |
|---|---|---|
| before 13 Apr 2025 (RD 38/2025 in force) | Sohar Freezone Rules (MD 35/2016, Art. 18-19, 24) | 10 y at ≥ 15 % Omanisation, 15 y at ≥ 25 %, 20 y at ≥ 35 %, 25 y at ≥ 50 % |
| before 13 Apr 2025 | Salalah / Al Mazunah (RD 56/2002), Duqm (RD 119/2011) | 30 y if the zone's minimum Omanisation is met |
| from 13 Apr 2025 | Law of SEZs and Free Zones (RD 38/2025) and Executive Regulation (OPAZ Decision 81/2026) | 10 y from the start of activity if the zone minimum is met and the sector is not excluded; + up to 2 × 10 y for activities of a special nature (Art. 41), only as many as the user expects to be approved |

Strategic enterprises (≥ OMR 10 M, Art. 37-39) may be exempted from land rent for up to 10 years: the user enters
the rent-free years, and the land rental is zero in those operating years. All percentages and periods are database
parameters (category *Zone rules*) and can be changed by a database update file. The holiday is capped at the
operating life. Without a licence date and Omanisation the older behaviour (claim the incentive) is kept.

## 6a. Environmental screening (Environmental assessment page)
* CO₂ from natural gas = MMBtu × 1.055056 GJ/MMBtu × 56.1 kg/GJ (IPCC 2006 Vol. 2 Table 2.2 default), minus carbon
  bound in the product where the template states it (methanol: 44.01/32.04 t CO₂ per t). Process CO₂ from the
  template (e.g. calcination 44.01/56.08 t/t CaO, stoichiometric); CO₂ already counted from gas is not added again.
* Indirect CO₂ uses 0.386 t/MWh, the 2024 generation figure in Nama PWP's 7-Year Statement 2025-2031 (p. 25), unless
  the user enters another factor.
* Permit route: the activity is matched to the lists in MD 48/2017 (Annex 1) or, in OPAZ zones, Decision 17/2021. No match
  is reported as "not determined", never guessed.
* Impact register: likelihood (1-5) × severity (1-5) before and after mitigation; the rule behind each score is shown. It is a
  screening judgement, not an EIA. "With proposed control" applies a typical removal efficiency (AI draft).
* What is not known (process emissions of a product without a template, stack height, wastes) is listed on the page.
* Air limits: MD 118/2004 Annex, chosen by process family and fuel. Value checked = user design value, else a typical
  uncontrolled concentration (AI draft – unverified). Exceedance gives the removal needed, 1 − limit/value, and a
  rule-based corrective measure. The Annex CO₂ value (5 g/m³) is shown as *confirm with authority* because any
  gas flue gas exceeds it. Stack heights: MD 118/2004 minimums. Sea discharge: MD 159/2005 Annex 1.
* Unofficial English translations: the Arabic Official Gazette text and the Environment Authority permit prevail.

## 7. Double-counting safeguards (each is a test in `tests/test_engine.py`)
Recoverable VAT excluded from TCI and depreciation · non-recoverable VAT capitalised once ·
output VAT not revenue · customs duty capitalised once, exemption sets it to zero · tax holiday
reduces tax and never adds revenue · depreciation non-cash · principal never an expense ·
financing affects only equity CF · working capital recovered in full.

## 8. Numerical safeguards
Unit dimension checking; validation of ranges (utilization 0–100 %, hours ≤ 24, lifetime 1–60 y,
tenor ≤ lifetime, etc.); missing critical inputs raise an error naming every missing item instead
of assuming a value; non-finite values rejected; IRR existence and multiplicity handled; MSP
search reports when no positive price can recover the investment.
