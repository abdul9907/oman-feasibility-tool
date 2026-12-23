# Oman Industrial Feasibility Assistant

AI-enabled techno-economic feasibility assessment for industrial projects in Oman
(CHPE5412 Plant and Process Design, Sultan Qaboos University, December 2026).

> ## ▶ Open the app: https://oman-feasibility-tool.streamlit.app/
> No installation, no account. Open the link in any browser (PC, Mac or phone). The first load after a quiet
> period can take about a minute while the app wakes up.

## What it does
Takes an investor from a project idea to a screening-level answer: capital and operating cost, cash flows, NPV,
IRR, EBITDA, paybacks, minimum selling price, break-even, scenarios, sensitivity, a comparison of Omani
locations, free-zone tax-holiday rules, an environmental check, and a report to download as PDF, Excel and PowerPoint.
The library holds 909 industrial processes in 15 industries, each with its own machines, sizes, costs and 3D plant; other products can be typed.
Every Oman-specific value shows its source, retrieval date and status. Results are preliminary estimates.

**Try it in two minutes:** on the home page open *Sample D* (a feasible hydrated lime plant) or press
*Start New Assessment*, answer five questions and let the assistant draft the rest. The AI features work
without any key. Upload a vendor quotation or an update to the Oman database from the sidebar.

## Run it on your own computer
**Windows without Python:** download the portable zip (see [docs/DISTRIBUTION.md](docs/DISTRIBUTION.md)), unzip,
double-click *Start Oman Feasibility Tool*.

**With Python 3.10 or newer:**
```bash
git clone https://github.com/abdul9907/oman-feasibility-tool.git
cd oman-feasibility-tool
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python launch.py                   # or: streamlit run Home.py   (opens http://localhost:8501)
```
Optional: `pip install -r requirements-ocr.txt` reads scanned PDF pages by OCR (large download).
Tests: `pip install -r requirements-dev.txt`, then `python -m pytest`.

## More
- [Features, AI settings, data gaps and code layout](docs/FEATURES.md)
- [Methodology and formulas](docs/METHODOLOGY.md), [validation against the textbook example](docs/VALIDATION.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
- [Data sources](docs/DATA_SOURCES.md), [architecture](docs/ARCHITECTURE.md), [deployment](docs/DISTRIBUTION.md)

Saved projects on the hosted app are shared by all visitors and are cleared when the app restarts: download your
project file from *Saved projects* to keep it.
