# Architecture and Technical Decisions

Oman Industrial Feasibility Assistant: an AI-enabled techno-economic decision-support platform.

## 1. Guiding principle

**Numbers come only from the deterministic engine. The AI only reads, explains and proposes.**
Every figure on screen, in the PDF and in the Excel export is produced by one function,
`ofa.engine.evaluate(project) -> Results`. The UI, the report generator and the AI assistant all
consume that same `Results` object, so the report cannot disagree with the dashboard.

## 2. Technology stack

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.11+ (tested on 3.13) | Standard for engineering calculation, readable by examiners |
| UI | Streamlit 1.x (multipage) | Fast to build a professional interactive app; easy to demo; free hosting on Streamlit Community Cloud gives a public URL for "accessible application" |
| Numerics | NumPy, pandas | Vectorised year-by-year cash flows and tables |
| Root finding | SciPy `brentq` | Proven bracketed solver for IRR and MSP; we add our own bracketing and multiple-root detection |
| Cross-check | `numpy-financial` | Used **only in tests** as an independent reference for NPV, IRR and loan payments |
| Charts | Plotly | Interactive, labelled, exportable; data table shown beside each chart |
| Storage | SQLite (Python stdlib) + JSON | Zero-install database; projects also export/import as JSON so they survive on cloud hosting |
| PDF | ReportLab (+ Plotly static images via Kaleido if available, Matplotlib fallback) | Pure-Python PDF with tables and figures |
| Excel | openpyxl | Inputs, assumptions, yearly cash flows, indicators, scenario and sensitivity sheets |
| AI | Anthropic Claude API via a provider interface; model and key set in `.streamlit/secrets.toml` or env vars | Tool-use lets the AI call the engine instead of guessing numbers; swappable provider; app runs fully with AI off |
| Tests | pytest | Calculation verification suite, run in CI and reported in the app |

## 3. Module map (mirrors the 12 components required in the prompt)

```
oman_feasibility_tool/
├── Home.py                    # Landing page (Streamlit entry point)
├── pages/                     # 1 User interface: wizard, overview, inputs, results,
│                              #   scenarios, sensitivity, locations, AI, report, data, methodology
├── ofa/
│   ├── models.py              # 2 Project input management: typed dataclasses + validation
│   ├── units.py               #   Unit conversion with dimension checking
│   ├── engine/                # 5 Calculation engine (pure functions, no UI, no AI)
│   │   ├── capex.py           #   Equipment, installation, construction, infrastructure, contingency, WC
│   │   ├── opex.py            #   Fixed and variable costs from consumption × price
│   │   ├── revenue.py         #   Nameplate → actual → saleable production, by-products
│   │   ├── tax.py             #   CIT, holidays, loss carry-forward, VAT, customs, depreciation
│   │   ├── financing.py       #   Debt schedule (annuity / equal principal, grace)
│   │   ├── cashflow.py        #   Year-by-year P&L, project and equity cash flows
│   │   └── indicators.py      #   TCI, NPV, IRR, ROI, paybacks, MSP, break-even, unit cost
│   ├── data/                  # 3 Economic database + 4 Oman regulatory database
│   │   ├── schema.sql
│   │   ├── registry.py        #   Read/update parameters with mandatory source metadata
│   │   └── seed/oman_parameters.json   # version-controlled, referenced seed data
│   ├── analysis/
│   │   ├── scenarios.py       # 7 Optimistic / realistic / pessimistic
│   │   ├── sensitivity.py     # 8 One-at-a-time sensitivity, tornado
│   │   └── locations.py       # 9 Same project across locations
│   ├── ai/                    # 6 AI integration
│   │   ├── provider.py        #   Provider interface (Claude, or "off")
│   │   ├── tools.py           #   Read-only engine tools + "propose_assumption"
│   │   └── assistant.py       #   Consultant persona, guardrails, approval queue
│   ├── ui/                    # 10 Visualization helpers, theme, wizard components
│   ├── reporting/             # 11 PDF report + Excel export
│   └── storage/projects.py    #   Save / load assessments (SQLite + JSON)
├── tests/                     # 12 Testing and validation
├── samples/                   #   Case-study project files
└── docs/                      #   Traceability, architecture, methodology, validation
```

Dependencies only point downward: `pages → ui/analysis/ai/reporting → engine → models/units`.
The engine never imports Streamlit, the database or the AI.

## 4. Data model

A project is one JSON-serialisable object:

```
Project
├── meta: name, industry, product, created, modified, version
├── spec: capacity (value + unit), operating hours/day, days/year, utilization (+ optional ramp-up
│         schedule), saleable yield, construction years, operating lifetime, location id(s)
├── capex: equipment items [name, cost, currency, imported?, customs-exempt?], installation
│          factor or value, construction, infrastructure, land preparation, engineering,
│          contingency %, start-up costs, working-capital method
├── opex: raw materials [name, consumption per unit product, unit price, imported?],
│         utilities [electricity, water, natural gas: consumption + tariff (from location or user)],
│         manpower [role, headcount, monthly salary], maintenance % FCI, logistics,
│         land rental, insurance, overheads, other fixed / variable lines
├── revenue: main product price, by-products [name, yield, price], sales VAT treatment
├── tax: CIT rate, tax holiday years, loss carry-forward years, depreciation method + lives,
│        VAT rate + recoverable share, customs duty rate, exemptions applied
├── financing: debt share, interest rate, tenor, grace years, repayment type,
│              project discount rate, cost of equity
└── provenance: for every input, one of {sourced, published reference, user-supplied,
                illustrative, AI-proposed (approved)} + reference id
```

## 5. Accounting rules that prevent double-counting

These are enforced in code and each has a test.

1. **Recoverable VAT** on CAPEX and OPEX is a timing item only. It is excluded from the cost basis
   and from depreciation; optionally modelled as a cash outflow in the purchase year and refund
   after a user-set lag. **Non-recoverable VAT** is added to the cost basis (capitalised for CAPEX,
   expensed for OPEX). Output VAT on sales is a pass-through and never counted as revenue.
2. **Customs duty** on imported equipment is capitalised into the equipment cost basis and
   depreciated; on imported raw materials it is part of the material cost. An exemption sets the
   duty to zero; it is never added as income.
3. **Incentives** reduce the item they relate to: a tax holiday reduces tax, a duty exemption
   reduces cost, a land-rent concession reduces rent. Incentives are never revenue.
4. **Depreciation** is a non-cash expense: it reduces taxable income and is added back in cash flow.
5. **Loan principal** is a financing flow, never an operating expense. **Interest** is
   tax-deductible and appears only in the equity (levered) cash flow and the P&L.
6. **Two cash-flow bases, never mixed.**
   - Project (unlevered, free cash flow to firm): revenue − OPEX − tax on unlevered profit − CAPEX
     − ΔWC + salvage + WC recovery. Discounted at the project discount rate. Default NPV/IRR basis. NPV is the present worth at EOY 0 (project start); paybacks are counted from start-up.
   - Equity (levered, free cash flow to equity): adds debt drawdown, subtracts interest and principal,
     uses tax after interest. Discounted at the cost of equity.
7. **Working capital** is invested before/at start-up, adjusted with production, and fully recovered
   in the final year. It is part of TCI but never depreciated.
8. **Land** is leased (usufruct) in most Omani zones, so rent is an annual OPEX line; any one-off
   land premium is capitalised but not depreciated.
9. **Salvage value** is received in the final year; any gain over book value is taxed.

## 6. Calculation timeline

- End-of-year basis: EOY 0 = project start; construction year k spends at EOY k (k = 1..c, profile
  editable; c = 0 means investment at EOY 0); operating year j at EOY c + j; terminal flows at EOY c + N.
  See METHODOLOGY.md §1.
- Utilization per year can follow a ramp-up profile (e.g. 60%, 80%, then steady state).
- All money in OMR, real or nominal basis selected once per project (no mixing); optional
  escalation rates for prices and costs.
- Indicators are reported at the steady-state year and as lifetime totals/levelised values.

## 7. Oman database design

One table `parameters`, plus `locations` and `change_log`:

| Field | Example |
|---|---|
| id | `cit_standard_rate` |
| name | Corporate income tax, standard rate |
| value / unit / currency | 15 / % / n.a. |
| location | `oman` or a zone id (`sohar_fz`, `sezad_duqm`, ...) |
| source_org | Oman Tax Authority |
| source_url | official page or PDF |
| date_retrieved | 2026-12-xx |
| effective_from / effective_to | when stated |
| conditions | eligibility (e.g. free-zone licence, minimum investment) |
| limitations | e.g. "headline rate; sector-specific rates differ" |
| status | `verified` / `unverified` / `user_supplied` / `unavailable` |

Rules: a row cannot be `verified` without `source_org`, `source_url` and `date_retrieved`. Missing data is
stored as `unavailable` with an explanation of how it affects the assessment, and the user must
type a value (flagged `user_supplied`) before it is used. Updates go through a data page or by
editing the seed JSON; both are logged in `change_log`. The engine receives plain numbers and never
reads the database directly, so updating data never changes calculation code.

## 8. AI assistant design

### 8.0 Offline AI (works without an API key)
- **Input drafting** (`ofa/ai/drafter.py`): from industry, product, capacity and location, builds a complete
  draft project from the process knowledge base (`ofa/knowledge/processes.py`). Stoichiometric figures are
  computed from the reaction; other figures are labelled *AI draft – unverified* or *Placeholder – replace
  with a quote*. Oman tariffs come only from the database; selling prices are never drafted. The user
  reviews one table (edit, untick, approve); approved values are tagged `ai_draft_approved:<status>`,
  edited ones `user_supplied`. Unavailable Oman values must be entered before approval.
- **Block flow diagram** (`ofa/reporting/bfd.py`): steps, raw-material and utility feeds, product,
  by-products and emissions; shown on the dashboard and in the PDF report.
- **Offline assistant** (`ofa/ai/offline.py`): keyword intents answered only with engine outputs
  (results, drivers, scenarios, locations, missing inputs, next steps, glossary).
- With a key, Claude handles open-ended chat and can draft a template for a product outside the
  knowledge base; that template is range-checked (`validate_template`) and labelled
  *AI (Claude) draft – unverified*. If Claude fails, the offline path answers.


- **Role:** industrial feasibility consultant. Explains questions and indicators, flags missing
  inputs, interprets results, identifies risks and drivers, drafts scenarios, explains location
  differences, lists information to obtain before a detailed study.
- **Tools it can call:** `get_project_inputs`, `get_results`, `run_scenario` (on a copy),
  `run_sensitivity`, `compare_locations`, `get_data_source`, `propose_assumption`.
- **Guardrails:** no tool writes to the live project. `propose_assumption` places a suggestion,
  with its justification and evidence, in an approval queue; it enters the assessment only after
  the user clicks Approve, and is then tagged `AI-proposed (approved)`. The system prompt forbids
  inventing data or references, and the assistant must quote numbers from tool results.
- **Privacy:** key stored in secrets, never in code or logs; only the current project is sent.
- **Graceful degradation:** with no key, the AI panel shows a notice and every other feature works.

## 9. User workflow

Landing page → Start New Assessment → setup wizard (one question at a time, progress bar, options +
custom, skip where safe, short explanations) → Project Overview (editable) → Technical and
Economic Inputs (CAPEX, OPEX, revenue, financing, pre-filled from location data with source badges)
→ Results dashboard (KPI cards, charts, tables) → Scenarios / Sensitivity / Location Comparison →
AI Assistant (side panel on every page) → Report (PDF, Excel) → Save project.

## 10. Deployment

- **Local:** `pip install -r requirements.txt` then `streamlit run Home.py`.
- **Online (recommended for the demo):** push to a GitHub repository and deploy on Streamlit
  Community Cloud; AI key added in the app's Secrets settings.
