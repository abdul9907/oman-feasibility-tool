# Validation report

Generated 04 December 2026 18:33 by `python -m validation.make_report` (Python 3.13.18). Every number below comes from an actual run.

## 1. Automated test suite

**Result: 164 passed, 0 failed** (pytest exit code 0, 33 s).

| Test file | Passed | Failed | What it checks |
|---|---:|---:|---|
| `test_ai.py` | 8 | 0 | AI tools are read-only, proposals need approval, refusal/max-token handling (simulated model) |
| `test_ai_drafting.py` | 16 | 0 | Offline AI: every drafted value labelled, stoichiometry, drafts run through the engine, unavailable Oman values requested not guessed, review edits, Claude template guard, offline assistant, block flow diagrams, quick-start page |
| `test_data.py` | 12 | 0 | Oman database integrity rules, provenance, user values never overwritten, incentives only when claimed, unavailable values block calculation, JSON import |
| `test_engine.py` | 57 | 0 | Engine against hand calculations, closed-form results and numpy-financial; double-counting safeguards; IRR none/multiple; MSP; break-even; validation errors |
| `test_independent.py` | 16 | 0 | Independent recalculation of both case studies equals the engine |
| `test_reporting.py` | 6 | 0 | PDF has all sections and prints the engine NPV; Excel formula NPV equals engine NPV |
| `test_ui_pages.py` | 27 | 0 | Every Streamlit page runs headlessly with both case studies; report button |
| `test_units.py` | 22 | 0 | Unit conversion and dimension checks (rates, schedules, mass/volume needs density) |

## 2. Case studies

Two manufacturing cases from different industries are shipped in `samples/`. Their inputs are labelled by basis: *stoichiometric* (from chemistry), *sourced* (Oman database, with URL and date) and *illustrative* (teaching values, not market data). The cases validate the calculations; they are not investment studies.

### Case A: Quicklime plant (Duqm)

600 t/day, location `sezad_duqm`, 20 operating years, discount rate 10%, incentives claimed: none.

- *Stoichiometric*: Limestone demand = 100.09/56.08 / purity = 1.785/0.95 t per t CaO.
- *Illustrative*: Equipment costs, limestone price (4 OMR/t), product price (55 OMR/t), fuel 4 MMBtu/t, power 45 kWh/t, staffing, salaries, logistics, CRT electricity 0.030 OMR/kWh, gas 3.0 USD/MMBtu and free-zone land rents are illustrative assumptions.
- Provenance tags on inputs: default (13), sourced (7), user_supplied (3)

| Indicator | Value |
|---|---:|
| Total capital investment (TCI) | 24,500,340 OMR |
| Annual revenue | 9,256,500 OMR/year |
| Annual operating cost | 4,826,848 OMR/year |
| Unit production cost | 41.79 OMR/t |
| Minimum selling price (MSP) | 48.69 OMR/t |
| Net present value (project) | 7,413,586 OMR |
| Internal rate of return (project) | 13.7%  |
| Return on investment (ROI) | 10.3%  |
| Simple payback period | 6.49 years from start-up |
| Discounted payback period | 11.69 years from start-up |
| Break-even production capacity | 55.7%  |

### Case B: Bottled drinking water plant (Muscat)

120,000 units/day, location `rusayl_ic`, 15 operating years, discount rate 12%, incentives claimed: customs.

- *Illustrative*: All equipment costs, material prices, bottle price (75 baisa), consumptions, staffing and CRT electricity (0.030 OMR/kWh) are illustrative assumptions.
- Provenance tags on inputs: default (13), sourced (6), user_supplied (5), incentive (1)

| Indicator | Value |
|---|---:|
| Total capital investment (TCI) | 4,560,170 OMR |
| Annual revenue | 2,652,750 OMR/year |
| Annual operating cost | 1,508,602 OMR/year |
| Unit production cost | 0.0746 OMR/unit |
| Minimum selling price (MSP) | 0.0605 OMR/unit |
| Net present value (project) | 2,088,067 OMR |
| Internal rate of return (project) | 19.4%  |
| Return on investment (ROI) | 14.9%  |
| Simple payback period | 4.86 years from start-up |
| Discounted payback period | 7.68 years from start-up |
| Break-even production capacity | 45.9%  |

## 3. Independent verification of the economic calculations

`validation/independent_check.py` recomputes each case **without importing the tool's engine or data model**: it reads the case JSON with the standard library, re-types the Peters et al. Table 6-9 factors, rebuilds CAPEX, production, OPEX, depreciation, loss carry-forward, VAT timing and working capital, and values the cash flows with `numpy-financial`. The engine is imported only afterwards, to compare.

| Case | Quantity | Independent | Engine | Relative difference |
|---|---|---:|---:|---:|
| Case A | pec | 5,190,750.00 | 5,190,750.00 | 0.0e+00 |
| Case A | fci | 20,866,815.00 | 20,866,815.00 | 0.0e+00 |
| Case A | tci | 24,500,340.00 | 24,500,340.00 | 0.0e+00 |
| Case A | revenue | 9,256,500.00 | 9,256,500.00 | 0.0e+00 |
| Case A | opex_total | 4,826,847.99 | 4,826,847.99 | 0.0e+00 |
| Case A | npv | 7,413,585.85 | 7,413,585.85 | 0.0e+00 |
| Case A | irr | 13.6883% | 13.6883% | 5.1e-13 |
| Case A | payback | 6.49 | 6.49 | 0.0e+00 |
| Case B | pec | 769,000.00 | 769,000.00 | 0.0e+00 |
| Case B | fci | 3,875,760.00 | 3,875,760.00 | 1.2e-16 |
| Case B | tci | 4,560,170.00 | 4,560,170.00 | 0.0e+00 |
| Case B | revenue | 2,652,750.00 | 2,652,750.00 | 0.0e+00 |
| Case B | opex_total | 1,508,601.50 | 1,508,601.50 | 0.0e+00 |
| Case B | npv | 2,088,066.81 | 2,088,066.81 | 1.1e-16 |
| Case B | irr | 19.4288% | 19.4288% | 8.4e-13 |
| Case B | payback | 4.86 | 4.86 | 0.0e+00 |

Largest relative difference: 8.4e-13 (floating-point rounding).

Further independent checks inside the suite:

- NPV, IRR and annuity payments cross-checked against `numpy-financial` (`test_engine.py`).
- Hand-calculated mini-projects with closed-form NPV, payback and break-even (`test_engine.py`).
- The Excel export recomputes NPV with its own `SUMPRODUCT` formula; recalculated in LibreOffice it equals the engine value (`test_reporting.py` checks the formula's inputs).

## 4. What this validation does not show

- It shows the arithmetic and accounting are implemented as documented. It does not show that the illustrative input values (equipment costs, prices) are right for a real plant.
- Oman parameters marked unavailable or dated in the database must be confirmed by the user.
- The AI assistant was tested with a simulated model; no live API call is part of the suite.
