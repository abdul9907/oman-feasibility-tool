# Oman Industrial Feasibility Assistant

AI-enabled techno-economic feasibility assessment tool for industrial projects in Oman
(CHPE5412 Plant and Process Design, Sultan Qaboos University).

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run Home.py
```
Run the tests with `python -m pytest`.

The AI assistant is optional: copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`
and add an API key. Everything else works without it.

## Documentation
- `docs/REQUIREMENTS_TRACEABILITY.md`: every guideline requirement mapped to a feature, module and test
- `docs/ARCHITECTURE.md`: stack, modules, data model, accounting rules, Oman database, AI design

## Build status
| Part | Content | Status |
|---|---|---|
| P1 | Requirements, architecture, skeleton, unit system, landing page | Done |
| P2 | Calculation engine + verification tests (79 passing) | Done |
| P3 | Oman database with referenced sources | Planned |
| P4 | Setup wizard + dashboard | Planned |
| P5 | Scenarios, sensitivity, location comparison | Planned |
| P6 | AI assistant | Planned |
| P7 | PDF report + Excel export | Planned |
| P8 | Case studies + validation | Planned |
| P9 | Slides, technical report, final package | Planned |
