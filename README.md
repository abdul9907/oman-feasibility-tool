# Oman Industrial Feasibility Assistant

AI-enabled techno-economic feasibility assessment tool for industrial projects in Oman
(CHPE5412 Plant and Process Design, Sultan Qaboos University, December 2026).

A web app that takes an investor from a project idea to a screening-level answer: capital and
operating cost, discounted cash flows, NPV, IRR, paybacks, minimum selling price, break-even,
scenarios, sensitivity, a comparison of Omani locations, and a downloadable PDF report and
Excel workbook. Every Oman-specific value carries its source, retrieval date and status.

## 1. Install and run (Windows, macOS, Linux)
**Without Python:** open the hosted web link, or on Windows unzip the portable download and double-click
*Start Oman Feasibility Tool* (see `docs/DISTRIBUTION.md`; build the zip with
`python packaging/build_windows_portable.py`).

With Python 3.10 or newer:
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run Home.py              # opens http://localhost:8501  (or: python launch.py)
```
Run the tests: `python -m pytest` (about 30 s). Regenerate the validation report from a fresh run:
`python -m validation.make_report`. Independent recalculation of the case studies:
`python -m validation.independent_check`.

## 2. Using the tool
1. **Home → Start new assessment (Quick Start)**: answer four questions (industry, product, capacity,
   location). The AI assistant drafts every other input (process steps, raw materials and utilities,
   equipment, staffing, site, financing) plus a block flow diagram. Each value shows its status
   (stoichiometric, Oman database, AI draft – unverified, or placeholder price). Edit or untick anything,
   enter any Oman value the database does not publish, and approve in one step. The selling price is
   never drafted: leave it empty to get the minimum selling price. The detailed 17-step **Setup
   Wizard** remains available for users who prefer to enter everything themselves.
2. **Results Dashboard**: 12 indicators; *Indicator details* shows each formula, method and inputs;
   *Process* shows the block flow diagram.
3. **Project Inputs**: edit any CAPEX, OPEX, revenue, financing or tax value; enter your own value
   for any Oman parameter marked unavailable or dated; claim incentives you are eligible for.
4. **Scenarios / Sensitivity / Location Comparison**: what-if analysis.
5. **AI Assistant**: automatic insights and a chat that works offline (answers built from the
   engine results); with an API key, Claude answers open-ended questions.
6. **Report**: download the PDF report and the Excel workbook.
7. **Projects**: save, reopen, download or upload assessments; open the four sample projects (A quicklime,
   B bottled water, C integrated hydrated lime: initially infeasible with five alternatives, D hydrated lime
   from purchased quicklime: feasible, built from the wizard answers in `samples/wizard_answers.py`).
8. **Data Sources**: browse and update the Oman database (edits are checked and logged); the tab
   *How to obtain a value* says whom to ask for each tariff, tax or rent.
9. **Upload template or PDF** (Step 1): download the Excel input template, fill it offline, upload it;
   the tool lists missing/invalid inputs, runs the engine and leads to the report. Or upload a **PDF**
   (quotation, datasheet, report): each page's text is read (scanned pages by OCR when
   `rapidocr_onnxruntime` is installed), values with units are listed with their page number, and only
   the ones you tick are imported, tagged with file and page. Try it with `tests/fixtures/sample_quotation.pdf`.
10. **Feasibility gap & make vs trade** (Step 3): rule-based diagnosis and comparison of alternatives
   (capacity, location, other technology / partial manufacturing as a project file, import and trade) on
   NPV; goal-seek of each input to NPV = 0 (what would make it
   feasible, or the margin of safety), and a like-for-like comparison of manufacturing with importing
   and reselling the product (NPV, incremental IRR, import parity price).
11. **Methodology & validation**: formulas, the textbook validation (Sullivan et al. Example 5-1), the
   case studies and the test suite.
12. **Equipment costs & 3D plant** (Step 1): the process is recognised (34 families: lime, minerals, cement, glass, green ammonia, methanol,
   ammonia, urea, sulfuric acid, fermentation, biodiesel, chlor-alkali, hydrogen, polymers, air separation,
   fertiliser, food, blending, refining…), its main equipment is listed with draft sizes, each item is costed
   with a published correlation (Seider et al. 2017 via BioSTEAM; formula, numbers, source and CEPCI shown), and
   the plant is drawn as a rotatable isometric 3D process flow diagram with a pipe rack (also on the dashboard *Process* tab). Items without a correlation
   need your quotation; *Use these costs in the assessment* writes the list to CAPEX.
13. **Electricity** (Project inputs → Location data): the OPWP 2026 bulk supply tariff by month and time band for
   the plant's system (MIS/DPS) and operating hours, with the seasonal chart; enter your CRT, or a network
   charge to get a labelled estimate. Any operating hours (1–24 h/day) are priced hour by hour; electricity
   lines may be in kWh, MWh or GJ, gas lines in MMBtu, GJ, MWh or therm.
14. **Environmental assessment** (Step 3): annual CO₂ (natural gas by the IPCC 2006 factor, process CO₂,
   electricity with your grid factor), process emissions and wastes; stack concentrations compared with
   MD 118/2004 limits, stack height with its minimum, and sea discharge with MD 159/2005; corrective measures
   for every exceedance. Until you enter vendor design values, typical uncontrolled values (AI draft,
   unverified) show whether abatement is needed.
15. **Guides & help**: user guide, the Case D worked example, the 2026 tariff tables and the costing method.
16. **Upload quotation** (Step 1): upload a vendor quotation (PDF, Excel, CSV, Word or text). Currency, date,
   Incoterm and every priced line are read; each item is matched to your equipment; after you check the table the
   prices replace the old costs (freight for FOB/EXW prices and CEPCI escalation optional), tagged with file and page.
17. **Update the Oman database from a file** (Oman database → *Update from a file*): download the update workbook,
   type the new figures and their source, upload it (or a CSV/JSON, or the PDF of a circular, whose known values
   are listed for you to tick). Every change is checked and logged, and the open assessment recalculates.
18. **Free-zone tax holiday** (Project inputs → Location data, free zones and Duqm): enter the licence date and
   the planned Omanisation; the holiday is set by the zone's rules and cannot be typed over (see METHODOLOGY 5a).
   Strategic enterprises can enter rent-free years.
19. **EBITDA** is reported with its margin and life average among the indicators.
20. Products typed by hand are recognised from the knowledge base, including *Calcium carbonate production from
   marble waste powder* (precipitated calcium carbonate by calcination, slaking and carbonation, with its sources);
   it is not offered in the product lists and is not a stored case.

The interface uses an industrial theme (steel blue, graphite and safety amber on a plain light background; the plant
skyline is vector art drawn in `ofa/ui/art.py`; colours in `.streamlit/config.toml` and `ofa/ui/theme.py`).

Cash flows use the end-of-year convention: EOY 0 = project start, construction spending at EOY 1…c,
operation at EOY c+1…c+N, terminal flows at EOY c+N; NPV is the present worth at EOY 0. Textbook
validation: `python -m validation.textbook_example_5_1`.

## 3. AI features and the optional API key
Without a key the AI features run offline from the built-in process knowledge base
(`ofa/knowledge/processes.py`: quicklime, bottled water, methanol, urea, HDPE pipes, air separation,
plus a generic process) and the rule-based assistant (`ofa/ai/offline.py`): input drafting, block flow
diagrams, result interpretation, drivers, scenarios, location advice. A key adds Claude for open-ended
questions and for drafting products outside the knowledge base (validated and labelled
"AI (Claude) draft – unverified").

Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and set
`ANTHROPIC_API_KEY` (and optionally `AI_MODEL`, default `claude-opus-5-5`). Environment
variables with the same names also work, or paste a key on the AI page for the current session
only. `secrets.toml` is git-ignored. The assistant reads results through read-only tools; any
assumption it proposes needs your approval. The rest of the app works without a key.

## 4. Deploy (Streamlit Community Cloud)
Step-by-step in `docs/DISTRIBUTION.md`: the repository can stay private, the app is made public; main file
`Home.py`, Python 3.12, and `ANTHROPIC_API_KEY` under the app's *Secrets* if you want the Claude chat.
The Oman database is re-seeded from `ofa/data/seed/oman_parameters.json` on a fresh deploy.

## 5. Known data gaps (supply your own value in Project Inputs → Location data)
- Electricity Cost Reflective Tariff for users above 100 MWh/yr (Nama Electricity Supply 2026 PDF; link stored). The
  published OPWP 2026 bulk tariff is built in; the network and supply part is the missing piece
- Industrial natural-gas price (set by allocation agreement with the Ministry of Energy and Minerals)
- Land lease rates for Sohar, Salalah and Al Mazunah free zones (not published; the operators quote per plot)
- SEZAD land and seasonal electricity figures are official but dated (2019 page): confirm before use

## 6. Project layout
| Path | Content |
|---|---|
| `Home.py`, `pages/` | Streamlit user interface: `Home.py` holds the step-by-step navigation (Start → Step 1 define → Step 2 results → Step 3 test → Step 4 report → Reference) and applies the theme; 17 pages |
| `ofa/engine/` | Deterministic calculation engine (CAPEX, operations, tax, financing, cash flow, indicators) |
| `ofa/data/` | Oman database (SQLite + JSON seed), location application, free-zone rules (`zone_rules.py`), update files (`updates.py`), source listing |
| `ofa/analysis/` | Scenarios, sensitivity, location comparison |
| `ofa/ai/` | Input drafter, offline assistant, Claude assistant with read-only tools, insights |
| `ofa/knowledge/` | Process knowledge base (templates with labelled values) and process-family recognition with typed equipment lists (`equipment.py`) |
| `ofa/costing/` | Equipment purchase-cost correlations and CEPCI |
| `ofa/reporting/` | PDF report, Excel export, block flow diagrams |
| `samples/` | Cases A–D (`build_samples.py` regenerates them; `wizard_answers.py` holds Case D's wizard answers) |
| `ofa/documents/` | PDF text/OCR reading and candidate extraction with page numbers; vendor quotation reader (`quotation.py`) |
| `tests/` | automated tests (see docs/VALIDATION.md) |
| `validation/` | Independent recalculation and validation-report generator |
| `launch.py`, `packaging/` | One-click start (picks a port, opens the browser) and the portable Windows build with pinned package versions |
| `docs/` | Requirements traceability, architecture, methodology, data sources, validation, screenshots |

## 7. Build status
| Part | Content | Status |
|---|---|---|
| P1 | Requirements, architecture, unit system, landing page | Done |
| P2 | Calculation engine + verification tests | Done |
| P3 | Oman database with referenced sources | Done |
| P4 | Setup wizard + dashboard | Done |
| P5 | Scenarios, sensitivity, location comparison | Done |
| P6 | AI assistant | Done (tested with a simulated model; not tested live) |
| P7 | PDF report + Excel export, data sources page | Done |
| P8 | Case studies + independent validation | Done (see docs/VALIDATION.md) |
| P10 | AI-drafted inputs (Quick Start), block flow diagrams, offline AI assistant | Done |
| P9 | Slides, technical report, package | Done |
| P11 | Samples C/D, alternatives and diagnosis, PDF reading with OCR, six-tenths rule review | Done (Dec 2026) |
| P13 | Sweep of all 47 Quick Start products (family-based drafting for products without a template), templates for green ammonia, ammonia, sulphuric acid, hydrogen, caustic soda; isometric 3D; electricity for any hours and units; Environmental Assessment page | Done (Dec 2026) |
| P12 | Oman 2026 electricity tariffs (seasonal, time-of-use), equipment cost correlations with CEPCI, process recognition and typed equipment lists, 3D process sketch, new theme and homepage | Done (Dec 2026) |
