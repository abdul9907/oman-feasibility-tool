# Validation report

Generated 24 December 2026 16:56 by `python -m validation.make_report` (Python 3.13.18). Every number below comes from an actual run.

## 1. Automated test suite

**Result: 2,520 passed, 0 failed, 1 skipped** (pytest exit code 0, 203 s).

| Test file | Passed | Failed | Skipped | What it checks |
|---|---:|---:|---:|---|
| `test_ai.py` | 8 | 0 | 0 | AI tools are read-only, proposals need approval, refusal/max-token handling (simulated model) |
| `test_ai_drafting.py` | 17 | 0 | 0 | Offline AI: every drafted value labelled, stoichiometry, drafts run through the engine, unavailable Oman values requested not guessed, review edits, Claude template guard, offline assistant, block flow diagrams, quick-start page |
| `test_catalogue.py` | 49 | 0 | 0 | Every process of the library is a plant of its own that adds up: reactions, materials, investment, price and reports |
| `test_costing.py` | 12 | 0 | 0 | Equipment cost correlations checked by hand against the published formulas (Seider et al. 2017, ch. 16) |
| `test_data.py` | 12 | 0 | 0 | Oman database integrity rules, provenance, user values never overwritten, incentives only when claimed, unavailable values block calculation, JSON import |
| `test_dec12_features.py` | 36 | 0 | 0 | 12 Dec 2026 additions: EBITDA, free-zone tax-holiday rules, database update files, quotation upload, the marble-waste calcium carbonate process |
| `test_dec23_features.py` | 1009 | 0 | 0 | LPG fuel option, PowerPoint/Excel exports, evidence grade, sourced price search and environmental additions |
| `test_electricity.py` | 4 | 0 | 0 | Oman 2026 bulk supply tariffs and the CRT estimate |
| `test_electricity_all_cases.py` | 24 | 0 | 0 | Electricity tariff for every operating pattern, consumption size, unit and location |
| `test_engine.py` | 57 | 0 | 0 | Engine against hand calculations, closed-form results and numpy-financial; double-counting safeguards; IRR none/multiple; MSP; break-even; validation errors |
| `test_environment.py` | 9 | 0 | 0 | Environmental assessment: inventory, Oman limits (cited), exceedance -> corrective measure |
| `test_equipment_intelligence.py` | 30 | 0 | 0 | Process recognition, typed equipment drafting, costed equipment lists and the 3D sketch |
| `test_freshness.py` | 1 | 0 | 0 | An app updated in place (Streamlit Community Cloud pulls the new files under the running server) must not mix old and new modules |
| `test_independent.py` | 23 | 0 | 0 | Independent recalculation of the sample cases equals the engine |
| `test_launcher.py` | 2 | 0 | 0 | The launcher used by the portable Windows download |
| `test_pdf_extract.py` | 4 | 0 | 1 | PDF reading: text layer + OCR, candidates with page numbers, import only after approval |
| `test_product_sweep.py` | 911 | 0 | 0 | Sweep: every industry/product in the Quick Start list drafts, approves and evaluates consistently |
| `test_reporting.py` | 9 | 0 | 0 | PDF has all sections and prints the engine NPV; Excel formula NPV equals engine NPV |
| `test_samples_alternatives.py` | 10 | 0 | 0 | Samples C and D, the alternatives analysis and the six-tenths rule guards |
| `test_textbook_example.py` | 32 | 0 | 0 | Sullivan et al. Example 5-1 (PW, FW, AW, IRR, paybacks, Table 5-2) run through the engine; textbook answers not present in the engine code |
| `test_timeline_and_features.py` | 17 | 0 | 0 | EOY timeline and phases, cash-flow components add up, lump-sum CAPEX, feasibility gap, manufacture vs trade, Excel template round trip, data guidance coverage |
| `test_ui_pages.py` | 65 | 0 | 0 | Every Streamlit page runs headlessly with every sample case; report button |
| `test_units.py` | 22 | 0 | 0 | Unit conversion and dimension checks (rates, schedules, mass/volume needs density) |
| `test_unknown_products.py` | 138 | 0 | 0 | Products the knowledge base does not know (typed by a user, industry "Other" or blank) still draft a process of the right kind and run to a finite result |
| `test_variants.py` | 14 | 0 | 0 | Products that share a plant type show only the machines they use |
| `test_wizard_library.py` | 5 | 0 | 0 | The guided setup can start from the process library, and keeps every library figure labelled as a draft |

## 2. Case studies

Three worked cases are shipped in `samples/`: quicklime, an integrated hydrated lime plant that is not feasible, and a plant that hydrates purchased quicklime. A case from another industry (metal food cans) is drafted from the process library and presented in the project report. Their inputs are labelled by basis: *stoichiometric* (from chemistry), *sourced* (Oman database, with URL and date) and *illustrative* (teaching values, not market data). The cases validate the calculations; they are not investment studies.

### Case A: Quicklime plant (Duqm)

600 t/day, location `sezad_duqm`, 20 operating years, discount rate 10%, incentives claimed: none.

- *Stoichiometric*: Limestone demand = 100.09/56.08 / purity = 1.785/0.95 t per t CaO.
- *Illustrative*: Equipment costs, limestone price (4 OMR/t), product price (55 OMR/t), fuel 4 MMBtu/t, power 45 kWh/t, staffing, salaries, logistics, CRT electricity 0.030 OMR/kWh, gas 3.0 USD/MMBtu and free-zone land rents are illustrative assumptions.
- Provenance tags on inputs: default (13), sourced (7), user_value (2), user_supplied (1)

| Indicator | Value |
|---|---:|
| Total capital investment (TCI) | 24,500,340 OMR |
| Annual revenue | 9,256,500 OMR/year |
| Annual operating cost | 4,826,848 OMR/year |
| Unit production cost | 41.79 OMR/t |
| Minimum selling price (MSP) | 48.69 OMR/t |
| Net present value (project) | 6,126,930 OMR |
| Internal rate of return (project) | 13.7%  |
| Return on investment (ROI) | 10.3%  |
| Simple payback period | 6.49 years from start-up |
| Discounted payback period | 11.69 years from start-up |
| Break-even production capacity | 55.7%  |

### Case C: Integrated hydrated lime plant (Salalah), initially infeasible

150 t/day, location `raysut_ic`, 20 operating years, discount rate 10%, incentives claimed: none.

- *Stoichiometric*: CaO + H2O -> Ca(OH)2: 0.757 t CaO per t; quicklime at 92 % available CaO = 0.8227 t/t; limestone = 100.09/74.09/0.95 = 1.422 t/t.
- *Six_tenths*: Kiln, crushing and storage costs scaled from the quicklime reference plant (198,000 t/yr CaO) to 40,724 t/yr CaO with exponent 0.6 (equipment only, ratio inside the 0.1-10 range of the rule).
- *Illustrative*: Equipment costs, limestone 4 OMR/t, bags, hydrated lime price 62 OMR/t, fuel 4 MMBtu/t CaO, power, water, staffing, salaries, logistics, CRT electricity 0.030 OMR/kWh and gas 3.0 USD/MMBtu are illustrative assumptions.
- Provenance tags on inputs: default (13), sourced (7), user_supplied (2), user_value (2)

| Indicator | Value |
|---|---:|
| Total capital investment (TCI) | 14,749,205 OMR |
| Annual revenue | 2,556,477 OMR/year |
| Annual operating cost | 2,119,261 OMR/year |
| Unit production cost | 83.62 OMR/t |
| Minimum selling price (MSP) | 100.78 OMR/t |
| Net present value (project) | -9,777,748 OMR |
| Internal rate of return (project) | -2.7%  |
| Return on investment (ROI) | -2.5%  |
| Break-even production capacity | 125.7%  |

### Case D: Hydrated lime plant from purchased quicklime (Sohar)

250 t/day, location `sohar_ic`, 20 operating years, discount rate 10%, incentives claimed: none.

- *Stoichiometric*: Quicklime = 56.08/74.09 ÷ 0.92 available CaO = 0.8227 t per t Ca(OH)2.
- *Illustrative*: Equipment costs, quicklime 34 OMR/t, bags, hydrated lime price 62 OMR/t, power 25 kWh/t, water 0.35 m3/t, staffing, salaries, logistics 3 OMR/t, site infrastructure and CRT electricity 0.030 OMR/kWh are illustrative assumptions.
- *Wizard*: Built from the wizard answers in samples/wizard_answers.py plus two post-wizard edits.
- Provenance tags on inputs: default (13), sourced (7), user_supplied (5), user_value (1)

| Indicator | Value |
|---|---:|
| Total capital investment (TCI) | 7,200,470 OMR |
| Annual revenue | 4,260,795 OMR/year |
| Annual operating cost | 3,104,314 OMR/year |
| Unit production cost | 54.62 OMR/t |
| Minimum selling price (MSP) | 59.15 OMR/t |
| Net present value (project) | 1,243,574 OMR |
| Internal rate of return (project) | 12.5%  |
| Return on investment (ROI) | 8.9%  |
| Simple payback period | 7.27 years from start-up |
| Discounted payback period | 13.74 years from start-up |
| Break-even production capacity | 62.4%  |

## 3. Textbook validation: Engineering Economy, Example 5-1

Source: Sullivan, Wicks & Koelling, *Engineering Economy*, 17th ed. (Pearson, 2019), Example 5-1 (PW, p. 223) and the same project in Examples 5-6 (FW), 5-8 (AW), 5-13 (IRR) and Table 5-2 (paybacks).

**Problem.** Equipment costing $25,000 gives $8,000/yr of net savings for 5 years and has a $5,000 market value at the end of year 5. MARR = 20 %/yr, end-of-year cash flows, no taxes.

**How it was entered** (`validation/textbook_example_5_1.py`): construction period 0 (investment at EOY 0), known fixed capital 25,000, 1,000 units/yr sold at 8.00 with zero operating cost, salvage 20 % of fixed capital, discount rate 20 %, tax/VAT/duty/debt/working capital all zero. The tool then runs its normal `evaluate()`; the book's answers are used only in this comparison.

Cash flows produced by the engine (EOY 0–5): -25,000, 8,000, 8,000, 8,000, 8,000, 13,000.

| Quantity | Textbook | Tool | Difference | Result |
|---|---:|---:|---:|---|
| Present worth PW(20 %) | 934.29 | 934.28 | -0.01 | pass |
| Future worth FW(20 %) | 2,324.80 | 2,324.80 | +0.00 | pass |
| Annual worth AW(20 %) | 312.40 | 312.41 | +0.01 | pass |
| Internal rate of return | 21.5800% | 21.5776% | -0.0024 pp | pass |
| Simple payback θ (EOY) | 4.00 | 4.00 | +0.00 | pass |
| Discounted payback θ′ (EOY) | 5.00 | 5.00 | +0.00 | pass |
| Net cash flow, EOY 0 | -25,000.00 | -25,000.00 | +0.00 | pass |
| Net cash flow, EOY 1 | 8,000.00 | 8,000.00 | +0.00 | pass |
| Net cash flow, EOY 2 | 8,000.00 | 8,000.00 | +0.00 | pass |
| Net cash flow, EOY 3 | 8,000.00 | 8,000.00 | +0.00 | pass |
| Net cash flow, EOY 4 | 8,000.00 | 8,000.00 | +0.00 | pass |
| Net cash flow, EOY 5 | 13,000.00 | 13,000.00 | +0.00 | pass |
| Cumulative CF at 0 %, EOY 0 | -25,000.00 | -25,000.00 | +0.00 | pass |
| Cumulative CF at 0 %, EOY 1 | -17,000.00 | -17,000.00 | +0.00 | pass |
| Cumulative CF at 0 %, EOY 2 | -9,000.00 | -9,000.00 | +0.00 | pass |
| Cumulative CF at 0 %, EOY 3 | -1,000.00 | -1,000.00 | +0.00 | pass |
| Cumulative CF at 0 %, EOY 4 | 7,000.00 | 7,000.00 | +0.00 | pass |
| PW of cash flow at 20 %, EOY 0 | -25,000.00 | -25,000.00 | +0.00 | pass |
| PW of cash flow at 20 %, EOY 1 | 6,667.00 | 6,666.67 | -0.33 | pass |
| PW of cash flow at 20 %, EOY 2 | 5,556.00 | 5,555.56 | -0.44 | pass |
| PW of cash flow at 20 %, EOY 3 | 4,630.00 | 4,629.63 | -0.37 | pass |
| PW of cash flow at 20 %, EOY 4 | 3,858.00 | 3,858.02 | +0.02 | pass |
| PW of cash flow at 20 %, EOY 5 | 5,223.00 | 5,224.41 | +1.41 | explained: Book prints 5,223 so that column 5 adds up to its rounded total (−4,289 + 5,223 = 934). Exact value: 13,000 × (P/F, 20 %, 5) = 13,000 × 0.401878 = 5,224.41. |
| Cumulative PW at 20 %, EOY 0 | -25,000.00 | -25,000.00 | +0.00 | pass |
| Cumulative PW at 20 %, EOY 1 | -18,333.00 | -18,333.33 | -0.33 | pass |
| Cumulative PW at 20 %, EOY 2 | -12,777.00 | -12,777.78 | -0.78 | pass |
| Cumulative PW at 20 %, EOY 3 | -8,147.00 | -8,148.15 | -1.15 | pass |
| Cumulative PW at 20 %, EOY 4 | -4,289.00 | -4,290.12 | -1.12 | pass |
| Cumulative PW at 20 %, EOY 5 | 934.00 | 934.28 | +0.28 | pass |

Notes on the differences:

- PW, FW and AW differ from the book only in the second decimal: the book uses 4-digit interest factors from its tables; the tool uses exact (1 + i)^n.
- Table 5-2 prints whole dollars and sums the rounded present worths, so its cumulative column drifts by up to 0.5 $ per year from the exact sum; the tolerances allow exactly that.
- The book's payback is the whole EOY at which the cumulative balance turns positive (θ = 4, θ′ = 5). The tool also reports an interpolated payback: 3.125 and 4.821 years. Both are the same quantity measured differently.
- Not reproduced: the book's continuous-compounding variant (PW = −$319.60), because the tool uses discrete annual compounding throughout, as the course does.

**Corrections made to the tool as a result of this validation:** (1) NPV is now the present worth at EOY 0 (project start) rather than at start-up, as in the textbook; (2) the textbook whole-year payback θ/θ′ and FW/AW are now reported; (3) a project with no construction period (investment at EOY 0) and a known total investment can now be entered.

## 4. Independent verification of the economic calculations

`validation/independent_check.py` recomputes each case **without importing the tool's engine or data model**: it reads the case JSON with the standard library, re-types the Peters et al. Table 6-9 factors, rebuilds CAPEX, production, OPEX, depreciation, loss carry-forward, VAT timing and working capital, and values the cash flows with `numpy-financial`. The engine is imported only afterwards, to compare.

| Case | Quantity | Independent | Engine | Relative difference |
|---|---|---:|---:|---:|
| Case A | pec | 5,190,750.00 | 5,190,750.00 | 0.0e+00 |
| Case A | fci | 20,866,815.00 | 20,866,815.00 | 0.0e+00 |
| Case A | tci | 24,500,340.00 | 24,500,340.00 | 0.0e+00 |
| Case A | revenue | 9,256,500.00 | 9,256,500.00 | 0.0e+00 |
| Case A | opex_total | 4,826,847.99 | 4,826,847.99 | 0.0e+00 |
| Case A | npv | 6,126,930.46 | 6,126,930.46 | 6.1e-16 |
| Case A | irr | 13.6883% | 13.6883% | 5.1e-13 |
| Case A | payback | 6.49 | 6.49 | 0.0e+00 |
| Case C | pec | 3,124,831.50 | 3,124,831.50 | 0.0e+00 |
| Case C | fci | 12,561,822.63 | 12,561,822.63 | 1.5e-16 |
| Case C | tci | 14,749,204.68 | 14,749,204.68 | 2.5e-16 |
| Case C | revenue | 2,556,477.00 | 2,556,477.00 | 0.0e+00 |
| Case C | opex_total | 2,119,260.61 | 2,119,260.61 | 2.2e-16 |
| Case C | npv | -9,777,748.15 | -9,777,748.15 | 3.8e-16 |
| Case C | irr | -2.7442% | -2.7442% | 1.7e-12 |
| Case D | pec | 1,514,930.00 | 1,514,930.00 | 0.0e+00 |
| Case D | fci | 6,140,018.60 | 6,140,018.60 | 1.5e-16 |
| Case D | tci | 7,200,469.60 | 7,200,469.60 | 1.3e-16 |
| Case D | revenue | 4,260,795.00 | 4,260,795.00 | 0.0e+00 |
| Case D | opex_total | 3,104,313.91 | 3,104,313.91 | 0.0e+00 |
| Case D | npv | 1,243,573.54 | 1,243,573.54 | 1.3e-15 |
| Case D | irr | 12.5476% | 12.5476% | 5.8e-15 |
| Case D | payback | 7.27 | 7.27 | 1.2e-16 |

Largest relative difference: 1.7e-12 (floating-point rounding).

Further independent checks inside the suite:

- NPV, IRR and annuity payments cross-checked against `numpy-financial` (`test_engine.py`).
- Hand-calculated mini-projects with closed-form NPV, payback and break-even (`test_engine.py`).
- The Excel export recomputes NPV with its own `SUMPRODUCT` formula; recalculated in LibreOffice it equals the engine value (`test_reporting.py` checks the formula's inputs).

## 5. What this validation does not show

- It shows the arithmetic and accounting are implemented as documented. It does not show that the illustrative input values (equipment costs, prices) are right for a real plant.
- Oman parameters marked unavailable or dated in the database must be confirmed by the user.
- The AI assistant was tested with a simulated model; no live API call is part of the suite.
