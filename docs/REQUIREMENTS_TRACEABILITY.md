# Requirements Traceability Matrix

**Project:** AI-Enabled Techno-Economic Feasibility Assessment Tool for Industrial Projects in Oman
**Course:** CHPE5412 Plant and Process Design, SQU (guideline dated 24 Nov 2026)
**Primary specification:** `Semester Project.pdf` (5 pages). Secondary: the team's master build prompt.

Every requirement in the guideline is listed below with the feature that satisfies it, the module that
implements it, the build part that delivers it, and how it will be verified. Nothing in the guideline
has been omitted. The guideline jumps from Section 4 to Section 6; **there is no Section 5 in the
document and no content has been invented for it.**

Build parts: **P1** requirements and architecture, **P2** calculation engine and tests,
**P3** Oman database, **P4** setup wizard and dashboard, **P5** scenarios, sensitivity and location
comparison, **P6** AI assistant, **P7** PDF and Excel reports, **P8** case studies and validation,
**P9** final deliverables (slides, technical report, instructions).

---

## Guideline Section 1: Problem statement

| ID | Requirement (guideline wording, condensed) | Feature in the tool | Module | Part | Verification |
|---|---|---|---|---|---|
| G1.1 | Interactive, user-friendly tool for investors to rapidly evaluate preliminary viability of a manufacturing facility in Oman | Guided setup wizard, then results dashboard | `ui/wizard.py`, `ui/dashboard.py` | P4 | Live demo walkthrough |
| G1.2 | Adaptable to different industries | Industry-agnostic engine; inputs are generic cost lines, not product-specific formulas; 909 library processes in 15 industries | `engine/*`, `ofa/knowledge/` | P2, P8 | `tests/test_catalogue.py`, `tests/test_product_sweep.py` |
| G1.3 | Adaptable to different capacities and investment scales | Capacity options + custom entry, unit conversion, optional capacity-scaling (six-tenths rule) for CAPEX | `units.py`, `engine/capex.py` | P2, P4 | Unit tests |
| G1.4 | Adaptable to locations: Sohar, Duqm, Salalah, Muscat, other estates, economic and free zones | Location profiles in the Oman database, selectable in wizard, multi-select for comparison | `data/registry.py` | P3 | Location comparison test |
| G1.5 | Integrate engineering economics, AI and Oman-specific conditions | Three separate layers: deterministic engine, AI assistant, referenced Oman database | whole architecture | P1 | Architecture doc |

## Guideline Section 2: Minimum functional requirements

| ID | Component | Required items | Feature in the tool | Module | Part | Verification |
|---|---|---|---|---|---|---|
| G2.1 | Project specification | Product type, capacity, location, operating hours, utilization, lifetime | Wizard questions 1-7 with selectable options and custom entries; editable later in Project Overview | `ui/wizard.py`, `models.py` | P4 | Input validation tests |
| G2.2 | CAPEX | Equipment, installation, construction, infrastructure, contingency, working capital | Itemized equipment list, factor- or value-based installation, construction, infrastructure, contingency; WC by % or by days of costs | `engine/capex.py` | P2 | TCI tests |
| G2.3 | OPEX | Raw materials, utilities, manpower, maintenance, logistics, other fixed and variable | Consumption × unit price lines, split into fixed and variable | `engine/opex.py` | P2 | OPEX tests |
| G2.4 | Location-specific conditions | Land rental, electricity, water, natural gas, infrastructure costs, investment incentives | Location profile fills tariffs; every value carries its source or an "unverified / user-supplied" flag | `data/`, `engine/opex.py` | P3 | Database integrity checks |
| G2.5 | Taxation and regulations | CIT, VAT, customs duties, tax exemptions, free-zone incentives | Tax module: CIT with holidays and loss carry-forward, VAT recoverable vs non-recoverable, customs duty on imported CAPEX and raw materials, exemptions as cost or tax reductions | `engine/tax.py` | P2, P3 | Tax and VAT tests |
| G2.6 | Revenue estimation | Production volume, selling price, by-product revenue | Nameplate → actual → saleable production chain; main product and by-products | `engine/revenue.py` | P2 | Revenue tests |
| G2.7 | Project financing | Equity, debt, interest, discount rate, financing period | Debt share, rate, tenor, grace period, annuity or equal-principal repayment; separate project and equity discount rates | `engine/financing.py` | P2 | Loan schedule tests |
| G2.8 | Economic analysis | Annual cash flows, profitability, investment indicators | Year-by-year cash-flow model and all Section 3 indicators | `engine/cashflow.py`, `engine/indicators.py` | P2 | Hand-calculated test cases |
| G2.9 | Sensitivity analysis | Impact of key technical and economic parameters | User-selected parameters and ranges, spider plot and tornado diagram on NPV, IRR, profit and MSP | `analysis/sensitivity.py` | P5 | Sensitivity tests |
| G2.10 | Scenario analysis | Optimistic, realistic, pessimistic | Three scenarios with editable % variations and a stated basis for each | `analysis/scenarios.py` | P5 | Scenario tests |
| G2.11 | Location comparison | Comparative assessment across Omani locations | Same technical case run against several location profiles, with data-gap warnings | `analysis/locations.py` | P5 | Comparison tests |
| G2.12 | AI integration | Data assistance, scenario generation, result interpretation, decision support | Assistant that reads engine results through tools, proposes assumptions for user approval, never calculates numbers itself | `ai/` | P6 | AI guardrail tests (offline mock) |
| G2.13 | Automated reporting | Downloadable preliminary feasibility report | PDF report (19 sections) + Excel workbook of inputs and calculations | `reporting/` | P7 | Report-vs-engine reconciliation test |
| G2.14 | Data from credible sources with references, conditions, and update provisions | Every Oman parameter stores value, unit, currency, location, source org, URL, retrieval date, validity, conditions, limitations; editable through a data-management page without touching the engine | `data/registry.py`, `pages/` | P3 | Schema validation test |

## Guideline Section 3: Required economic performance indicators

| ID | Indicator | Definition used by the tool (full formulas in `METHODOLOGY.md`, P2) | Part |
|---|---|---|---|
| G3.1 | Total capital investment (TCI) | TCI = FCI + working capital + start-up costs; FCI built from direct + indirect costs + contingency; recoverable VAT excluded | P2 |
| G3.2 | Annual fixed and variable operating costs | Each category shown separately per year | P2 |
| G3.3 | Annual revenue and net profit | Revenue from saleable production + by-products; net profit after depreciation, interest and tax | P2 |
| G3.4 | Unit production cost | Total production cost ÷ saleable output, with component breakdown (cash cost and full cost) | P2 |
| G3.5 | Minimum selling price (MSP) | Main-product price at which project NPV = 0 over the lifetime at the project discount rate (criterion shown on screen) | P2 |
| G3.6 | NPV | Σ CFₜ/(1+r)ᵗ over t = 0..N; project (unlevered) basis by default, equity basis also available, never mixed | P2 |
| G3.7 | IRR | Root of NPV(r) = 0 by bracketed Brent's method; reports "no IRR" or "multiple IRRs" when the cash-flow pattern requires it | P2 |
| G3.8 | ROI | Average annual net profit ÷ TCI × 100% (stated on screen) | P2 |
| G3.9 | Simple and discounted payback | Time for cumulative (discounted) cash flow to turn non-negative, measured from start-up (construction outflows included), linearly interpolated | P2 |
| G3.10 | Break-even production capacity | Q_BE = annual fixed costs ÷ (unit price − unit variable cost), also as % of nameplate | P2 |
| G3.11 | Annual and cumulative cash flows | Full yearly table and charts | P2, P4 |
| G3.12 | Graphical visualization of performance, sensitivity, scenarios and locations | Plotly charts with units, legends and a data table behind each | P4, P5 |

## Guideline Section 4: Expected outcomes

| ID | Outcome | How it is met | Part |
|---|---|---|---|
| G4.1 | Fully functional, interactive, user-friendly AI-enabled tool | Streamlit web app, wizard-first workflow | P4, P6 |
| G4.2 | Transparent, validated calculation framework on established engineering-economics principles | Pure-Python engine, documented formulas, pytest suite with independently hand-calculated cases | P2, P8 |
| G4.3 | Integrated and updateable Oman database | SQLite registry seeded from a version-controlled JSON file, editable with mandatory source fields | P3 |
| G4.4 | Automated calculation and visualization of indicators | Dashboard KPIs and charts | P4 |
| G4.5 | Location-based comparison and preliminary recommendations | Location module + AI interpretation that cites engine results only | P5, P6 |
| G4.6 | Automated downloadable reports | PDF + Excel | P7 |
| G4.7 | Validation with at least two industry case studies and independent verification | Two case studies from different industries; independent spreadsheet/hand checks; test results published | P8 |
| G4.8 | Identify risks, uncertainties, limitations and major feasibility drivers | Tornado ranking, data-gap register, risk section in report | P5, P7 |
| G4.9 | Location incentives, tax exemptions, recoverable/non-recoverable VAT, depreciation, financing **without double-counting** | Explicit accounting rules (see Architecture §5) enforced by tests | P2 |
| G4.10 | Investor perspective, rapid preliminary assessment before detailed study | Wizard defaults, preliminary-accuracy disclaimer (class 4/5 estimate) | P4, P7 |

## Guideline Section 5

Not present in the guideline. Nothing assumed.

## Guideline Section 6: Final submission requirements

| ID | Deliverable | Content required | Part |
|---|---|---|---|
| G6.1 | Functional AI-enabled tool | Accessible app, full source and databases, access and operating instructions, validated framework, case-study demonstration | P2-P8, P9 (README, deployment) |
| G6.2 | PowerPoint, max 15 slides | Objective/scope, architecture/method, data sources, economic models, AI integration, operation and demo, case studies and validation, limitations | P9 |
| G6.3 | Technical report, max 5 pages incl. references | Objective/scope, methodology, models/assumptions/data sources, validation, limitations, ethical statement, references | P9 |

## Guideline Section 7: Ethical integrity and responsible AI

| ID | Item | How it is met | Part |
|---|---|---|---|
| G7.1 | Disclose AI tools, models, platforms | Disclosure in report, slides and app "About" page | P7, P9 |
| G7.2 | Authenticity and traceability of data | Source fields on every database row; unverified values flagged | P3 |
| G7.3 | Transparency of calculations and assumptions | Methodology page; formula + inputs + result shown per indicator | P2, P4 |
| G7.4 | Acknowledgment of sources, software, third parties | References section and open-source licence list | P7, P9 |
| G7.5 | Data privacy, confidentiality, IP | API key held in secrets only; AI receives only the data needed; local storage of projects | P6 |
| G7.6 | Independent verification of AI output and results | AI cannot write to inputs without approval; engine results verified by test suite | P6, P8 |
| G7.7 | Responsibility for accuracy and limitations | Limitations section and disclaimer | P7, P9 |
| G7.8 | No fabrication of data, references, results, validation | Database refuses rows without source or explicit "user-supplied" flag; validation section only reports executed tests | P3, P8 |

## Guideline Section 8: Timeline

| Date (Oman time, GST/UTC+4) | Milestone | Plan |
|---|---|---|
| 8 Dec 2026 | Presentation and live demo (session 1) | Working engine + wizard + dashboard + core Oman data by 7 Dec |
| 15 Dec 2026 | Presentation and live demo (session 2) | Full feature set incl. AI, scenarios, locations, reports |
| 24 Dec 2026, 23:00 | Moodle submission of all three deliverables | Slides, report and packaged code ready by ~20 Dec for review |

## Guideline Section 9: Assessment focus → design emphasis

| Criterion | Where the design addresses it |
|---|---|
| Technical accuracy and reliability of calculations | Deterministic engine, tests, independent checks |
| Functionality and adaptability | Generic cost model, any industry, unit system |
| Accuracy of Oman-specific information | Referenced database with official sources only; gaps flagged |
| Effective, responsible AI | Tool-calling assistant with approval gate |
| Quality of validation and sensitivity analysis | P5 and P8 |
| User-friendliness and practicality | Wizard, defaults with explanations, progress indicator |
| Innovation and commercial potential | Location comparison, MSP solver, AI scenario generation |
| Ethics and quality of deliverables | Section 7 items above |

---

## Additional requirements from the master build prompt (beyond the guideline)

Landing page with five entry points; one-question-at-a-time wizard with progress bar, skip and custom
options; capacity options with unit selection (t/yr, kg/day, t/day, units/yr, m³/day) and correct
conversion; nameplate vs actual vs saleable production; equity vs project cash flows kept separate;
salvage value; capacity utilization ramp-up over time; AI suggestions require user approval;
app works without an AI key; Excel export; save and reopen assessments. All are covered in the
architecture and assigned to parts P2-P7.

### Improvement request of 7 December 2026 (part P12)

| ID | Request | Feature | Module | Verification |
|---|---|---|---|---|
| R12.1 | Wider equipment cost database; no costs without a verified source | 25 published correlations (Seider et al. 2017 via BioSTEAM 2.56.1) with formula, numbers, source, file/function, valid range and CEPCI escalation; quote-only items get no cost | `ofa/costing/` | `tests/test_costing.py` (hand calculations) |
| R12.2 | Interactive rotatable 3D process sketch with the main equipment | Plotly 3D solids per equipment type, process order, pipe rack, hover with size/cost/source; Equipment page and dashboard Process tab (block diagram kept) | `ofa/ui/plant3d.py`, `ofa/ui/machines.py`, `pages/14_Equipment_and_3D.py` | `tests/test_equipment_intelligence.py`, browser check |
| R12.3 | Recognise diverse processes, generate equipment layouts, traceable costs | 20 process families by keyword rules (offline), typed equipment lists sized from the product rate (labelled drafts), optional validated Claude list | `ofa/knowledge/equipment.py`, `ofa/costing/equipment_list.py` | `tests/test_equipment_intelligence.py` |
| R12.4 | Nama electricity tariffs, seasonal or annual average by capacity and consumption | OPWP 2026 bulk supply tariff by month and time band (MIS, DPS), weighted over the plant's operating hours; CRT from the user or labelled estimate | `ofa/data/electricity.py`, `ofa/data/apply.py` | `tests/test_electricity.py` |
| R12.5 | Theme and interface after the author's reference image | Teal and sand theme, sidebar brand and fort artwork, hero homepage with projects, core tools, learn & explore and feature strip; Guides & help page | `.streamlit/config.toml`, `ofa/ui/theme.py`, `pages/00_Welcome.py`, `pages/15_Guides_and_Help.py` | browser check, page smoke tests |

### Professor's changes of December 2026
| Requirement | Where |
|---|---|
| LPG with tariffs as an alternative to natural gas | `ofa/data/lpg.py`, `ofa/ui/fuel.py`; fuel question with an editable price in Quick Start, Setup Wizard and Project Inputs (OPEX); METHODOLOGY 4a-bis |
| Report in more formats than PDF | `ofa/reporting/excel_export.py`, `ofa/reporting/pptx_report.py`, page *Report & export* |
| Typed products must not give misleading results | `ofa/analysis/evidence.py`, `ofa/research/`, page *Evidence & price search*; METHODOLOGY 4c |
| Stronger environmental assessment | `ofa/environment/`, page *Environmental assessment*, section in all three reports |

### Improvement request of 23 December 2026
| Request | Where | Verification |
|---|---|---|
| Every listed project works, with a realistic 3D layout and reasonable economics | `ofa/knowledge/routes/`, `ofa/knowledge/plant.py`, `ofa/ui/machines.py`, `ofa/ui/plant3d.py` | `tests/test_catalogue.py`, `tests/test_product_sweep.py`, `tests/test_equipment_intelligence.py` |
| 800+ industrial processes, each implemented | `ofa/knowledge/catalog/` (909 processes, 277 plant types, 302 of the products with their own changes in `variants.txt`) | `tests/test_catalogue.py`, `tests/test_variants.py` |
| Costs and prices from identified sources, search when a process is not in the library | `ofa/costing/`, `ofa/data/trade_prices.py`, `ofa/research/investigate.py` | `tests/test_costing.py`, `tests/test_dec23_features.py` |
| Plant picture and equipment list in the reports | `ofa/ui/plant_image.py`, `ofa/reporting/plant.py` | `tests/test_catalogue.py` |

## Final delivery check (24 December 2026)
| Guideline item | Delivered in |
|---|---|
| G4.1–G4.6 functional tool, database, indicators, locations, reports | `Home.py`, `pages/`, `ofa/` |
| G4.7 two case studies + independent verification | quicklime (`samples/`) and metal food cans (process library, project report), `validation/independent_check.py`, `docs/VALIDATION.md` (generated from a test run) |
| G6.1 source code, database, instructions | repository, `ofa/data/seed/oman_parameters.json`, `README.md`, user guide (Word, submitted separately) |
| G6.2 PowerPoint, ≤ 15 slides | submitted separately (15 slides) |
| G6.3 technical report, ≤ 5 pages | submitted separately, Word and PDF (5 pages) |
| G7 ethical integrity statement | technical report §7, PDF report final section, slide 15 |
| G2 AI integration (data assistance, scenario generation, interpretation, decision support) | Quick Start drafting (`ofa/ai/drafter.py`, `ofa/knowledge/`), offline assistant (`ofa/ai/offline.py`), Claude assistant, block flow diagrams (`ofa/reporting/bfd.py`) |
