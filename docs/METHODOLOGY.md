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

## 4. Operating cost
- Variable: Σ (specific consumption × actual production × unit price × (1 + duty if imported) ×
  (1 + VAT if input VAT not recoverable)); variable logistics × saleable output; % of revenue items.
- Fixed: manpower (headcount × monthly salary × months × (1 + on-cost)), maintenance % FCI,
  insurance % FCI, land rental (area × OMR/m²/yr), overheads % (labour + maintenance), fixed
  logistics, fixed utility use, other fixed lines.
- Annual electricity cost = annual consumption × tariff; annual raw-material cost = annual
  consumption × unit price (both appear as separate categories).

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
| ROI | average annual net profit ÷ TCI |
| Simple payback | years after start-up (EOY c) until cumulative project CF (all outflows up to start-up form the opening balance) ≥ 0, linearly interpolated; also reported from EOY 0 and as the whole EOY at which the balance turns positive (textbook θ, Sullivan Eq. 5-9) |
| Discounted payback | same with CF discounted to EOY 0 (textbook θ′, Eq. 5-10) |
| FW, AW | future worth at the last EOY and equivalent uniform annual worth over EOY 1 … c + N |
| Unit production cost | (OPEX + depreciation) ÷ saleable production, steady-state year; also cash cost and cost including interest, with component breakdown |
| MSP | main-product price P* with project NPV(P*) = 0 over the lifetime at r (Brent's method on the full model, so tax, VAT timing, WC and by-products are all included) |
| Break-even capacity | Q_BE = (fixed OPEX + depreciation) ÷ (unit revenue − unit variable cost), steady-state year, linear cost-volume-profit model; reported as saleable quantity and % of nameplate; cash break-even excludes depreciation |

"Steady-state year" = first operating year after the ramp-up.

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
