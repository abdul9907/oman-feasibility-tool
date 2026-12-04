const fs = require("fs");
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, AlignmentType,
  HeadingLevel, LevelFormat, Footer, PageNumber, BorderStyle, ImageRun } = require("docx");
const D = require("/tmp/deckdata.json");
const A = D.cases[0], B = D.cases[1];
const OUT = "/mnt/project-files/oman_feasibility_tool/deliverables/CHPE5412_Technical_Report.docx";
const TEAL = "0F5C6E", F = "Calibri";
const t = (text, o = {}) => new TextRun({ text, font: F, size: 22, ...o });
const P = (runs, o = {}) => new Paragraph({ children: typeof runs === "string" ? [t(runs)] : runs, spacing: { after: 100, line: 264 }, alignment: AlignmentType.JUSTIFIED, ...o });
const H = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text })] });
const Bl = (runs) => new Paragraph({ numbering: { reference: "b", level: 0 }, children: typeof runs === "string" ? [t(runs)] : runs, spacing: { after: 50, line: 252 } });
const Ref = (text) => new Paragraph({ numbering: { reference: "r", level: 0 }, children: [t(text, { size: 17 })], spacing: { after: 30 } });
const M = v => (v / 1e6).toFixed(2) + " M";
const border = { style: BorderStyle.SINGLE, size: 4, color: "C9D3DA" };
function table(rows, widths) {
  const total = widths.reduce((a, b) => a + b, 0);
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: rows.map((r, i) => new TableRow({ cantSplit: true, tableHeader: i === 0, children: r.map((c, j) => new TableCell({
      width: { size: widths[j], type: WidthType.DXA }, borders: { top: border, bottom: border, left: border, right: border },
      shading: i === 0 ? { type: ShadingType.CLEAR, color: "auto", fill: TEAL } : undefined,
      margins: { top: 30, bottom: 30, left: 70, right: 70 },
      children: [new Paragraph({ keepNext: i < rows.length - 1, keepLines: true, alignment: j > 0 && i > 0 && /^[-\d.,% ]/.test(c) ? AlignmentType.RIGHT : AlignmentType.LEFT,
        children: [t(c, { size: 18, bold: i === 0, color: i === 0 ? "FFFFFF" : "1B2A30" })] })] })) })) });
}
const cap = (s) => new Paragraph({ children: [t(s, { size: 18, italics: true, color: "5B6B70" })], spacing: { before: 60, after: 140 } });

const body = [
  new Paragraph({ children: [new TextRun({ text: "AI-Enabled Techno-Economic Feasibility Assessment Tool for Industrial Projects in Oman", font: "Cambria", size: 32, bold: true, color: TEAL })], spacing: { after: 80 } }),
  new Paragraph({ children: [t("Technical report · CHPE5412 Plant and Process Design · Sultan Qaboos University · December 2026", { color: "5B6B70" })], spacing: { after: 40 } }),
  new Paragraph({ children: [t("Prepared by: Abdulrahman Al Maani (ID 142097)", { color: "5B6B70" })], spacing: { after: 160 } }),

  H("1. Objective and scope"),
  P("Investors considering a manufacturing plant in Oman need a quick, defensible answer to one question before paying for a detailed feasibility study: is the project worth studying further, and where should it be located? This project developed the Oman Industrial Feasibility Assistant, a web application that turns a short guided interview into capital and operating cost estimates, discounted cash flows, profitability indicators, risk analysis, a location comparison and a downloadable report. The tool is a screening instrument (AACE Class 4–5, about −30 % to +50 %); it does not replace a detailed study or constitute investment advice."),

  H("2. Tool development methodology"),
  P("The application is written in Python and served with Streamlit. It is organised in five layers with one rule between them: the optional AI assistant may read and explain results, but every number comes from a single deterministic engine, so the dashboard, PDF report and Excel workbook always show identical figures."),
  Bl([t("AI quick start: ", { bold: true }), t("the user answers four questions (industry, product, capacity, location). The assistant drafts every other technical and economic input and a block flow diagram, and the user edits, unticks or approves the draft in one table. A detailed 17-step wizard remains for users who prefer to enter everything. Missing critical inputs stop the calculation with a message naming each one; no economic value is assumed silently.")]),
  Bl([t("Oman database ", { bold: true }), t("(SQLite seeded from a version-controlled JSON file): 25 national and zone parameters and 7 locations with their incentives. Each record holds value, unit, source organisation, URL, retrieval date, effective date, conditions, limitations and a status.")]),
  Bl([t("Calculation engine ", { bold: true }), t("(NumPy, SciPy): CAPEX, OPEX, depreciation, tax, VAT timing, financing, annual cash flows and indicators (Section 3).")]),
  Bl([t("Analysis ", { bold: true }), t("modules: optimistic/realistic/pessimistic scenarios with editable, documented variations; one-at-a-time sensitivity with tornado and spider charts; comparison of the same plant across Omani locations.")]),
  Bl([t("Outputs: ", { bold: true }), t("an interactive dashboard (Plotly), a 19-section PDF report with an ethics statement (ReportLab, Matplotlib) and a 10-sheet Excel workbook (openpyxl).")]),
  P([t("AI integration. ", { bold: true }), t("The AI layer works offline. A process knowledge base (quicklime, bottled water, methanol, urea, HDPE pipes, air separation and a generic route) supplies process steps, consumptions and reference equipment costs, scaled to the requested capacity with the 0.6-power rule. Each drafted value carries a status: stoichiometric (from the reaction), Oman database (sourced), AI draft – unverified, or placeholder price. Oman tariffs come only from the database, unpublished Oman values must be entered by the user, and the selling price is never drafted (the tool reports the minimum selling price until one is entered). An offline assistant answers questions on results, drivers, scenarios, locations and next steps using engine outputs only. With an API key, Claude (Anthropic Messages API, default Claude Opus 5.5) adds open-ended answers through eight read-only tools and can draft templates for other products, which are range-checked and labelled as unverified. Every AI proposal needs user approval and is tagged in the assumptions register.")]),

  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80 }, children: [new ImageRun({ type: "png", data: fs.readFileSync("/mnt/project-files/oman_feasibility_tool/docs/screenshots/Results_Dashboard.png"), transformation: { width: 520, height: 361 }, altText: { title: "Results dashboard", description: "Results dashboard for Case A with indicator cards and cash-flow charts", name: "dashboard" } })] }),
  cap("Figure 1. Results dashboard for Case A: indicator cards (each opens its formula and inputs) and cash flows. A Process tab shows the block flow diagram."),
  H("3. Economic models and assumptions"),
  P([t("Capital cost. ", { bold: true }), t("Fixed capital investment (FCI) is estimated with the ratio-factor method on delivered equipment cost using Peters, Timmerhaus & West [1], Table 6-9 (solid, solid–fluid and fluid presets; every factor editable or replaceable by an absolute value). Customs duty on imported, non-exempt equipment is capitalised once. Total capital investment is TCI = FCI + non-recoverable VAT + land premium + working capital. Recoverable input VAT is modelled only as a timing outflow and refund.")]),
  P([t("Operating cost and revenue. ", { bold: true }), t("Variable costs (raw materials, electricity, gas, water, logistics, revenue-linked charges) scale with actual production; fixed costs cover manpower with social-insurance on-costs, maintenance and insurance as a percentage of FCI, land rent and overheads. Revenue is saleable output times price plus by-products, excluding output VAT. A ramp-up schedule precedes steady-state utilisation.")]),
  P([t("Tax, incentives and financing. ", { bold: true }), t("Depreciation uses separate building and plant classes (straight line or declining balance). Corporate income tax applies to profit after loss carry-forward with expiry. Incentives such as tax holidays and customs exemptions are applied only when the user claims them for the chosen location, and they reduce tax or cost; they never appear as revenue. Debt is drawn with construction spending and repaid as an annuity or equal principal after a grace period.")]),
  P([t("Cash flows and indicators. ", { bold: true }), t("End-of-year cash flows run from the construction years to the end of operation and are discounted to the start of operation. The unlevered project cash flow (revenue − OPEX − tax on EBIT − capital − working capital − recoverable VAT + refunds + salvage) gives NPV, IRR, simple and discounted payback and the minimum selling price (price giving NPV = 0, solved with Brent's method on the full model). A levered equity cash flow is kept separate. IRR is found by scanning for sign changes and refining with Brent's method, so the tool reports “no IRR” or multiple IRRs instead of a misleading single value. ROI, unit production cost and break-even capacity complete the set. Nine accounting rules that prevent double counting (for example, depreciation is non-cash and loan principal is never an expense) are each enforced by an automated test.")]),

  H("4. Oman-specific data sources"),
  P(`Each Oman parameter carries a status. Of 25 parameters, ${D.status.verified} are verified from an official source, ${D.status.verified_secondary} from a recognised secondary source (PwC, Deloitte), ${D.status.outdated} are official but dated and flagged for confirmation, and ${D.status.unavailable} are marked unavailable because no public figure could be confirmed. Unavailable values are left empty and the tool asks the user for them; entered values are tagged user-supplied and are never overwritten by the database.`),
  table([["Parameter", "Value used", "Status", "Source"],
    ["Corporate income tax", "15 %", "Verified (secondary)", "PwC [3]"],
    ["VAT", "5 %", "Verified (secondary)", "PwC [4]"],
    ["Customs duty / industrial exemption", "5 % CIF / 0 % if approved", "Secondary / official", "PwC [4], Oman Customs [8]"],
    ["Exchange rate", "0.3845 OMR per USD", "Verified (official)", "Central Bank of Oman [5]"],
    ["Electricity, ≤ 100 MWh/yr", "0.025 OMR/kWh", "Verified (secondary)", "APSR via Oman Observer [6]"],
    ["Electricity, > 100 MWh/yr (CRT)", "user input", "Unavailable", "Nama Electricity Supply [7]"],
    ["Water, commercial", "1.320 OMR/m³", "Verified (official)", "Nama Water Services [9]"],
    ["Land lease, SEZAD heavy industry", "0.5 OMR/m²/yr", "Official but dated", "SEZAD [10]"],
    ["Tax holiday / customs, zones", "per zone (up to 30 yr)", "Verified (official)", "OPAZ [11], Invest Oman [12]"],
    ["Employer social insurance", "13.5 % + 1 %", "Verified (secondary)", "Deloitte [13]"]],
    [2700, 2050, 1850, 2426]),
  cap("Table 1. Selected Oman parameters (retrieved 4 December 2026). The full list with URLs is in the app and in the report."),

  H("5. Validation results and practical applicability"),
  P(`Two case studies from different industries are supplied. Case A is a 600 t/day quicklime plant at SEZAD Duqm; its limestone demand is stoichiometric (1.785 t CaCO₃ per t CaO at 95 % purity) and other inputs are illustrative. Case B is a 120,000 bottle/day drinking-water plant at Rusayl Industrial City with a claimed customs exemption. Both are labelled as teaching cases, not market studies.`),
  table([["Indicator", "Case A: quicklime", "Case B: bottled water"],
    ["Total capital investment (OMR)", M(A.tci), M(B.tci)],
    ["Project NPV (OMR)", M(A.npv) + ` at 10 %`, M(B.npv) + ` at 12 %`],
    ["Project IRR", (A.irr * 100).toFixed(1) + " %", (B.irr * 100).toFixed(1) + " %"],
    ["Simple payback (years from start-up)", A.payback.toFixed(1), B.payback.toFixed(1)],
    ["Minimum selling price vs assumed", A.msp.toFixed(2) + " vs 55.00 OMR/t", (B.msp * 1000).toFixed(1) + " vs 75.0 baisa/bottle"],
    ["NPV, pessimistic scenario (OMR)", M(A.scen.Pessimistic), M(B.scen.Pessimistic)]],
    [3400, 2810, 2816]),
  cap("Table 2. Case-study results from the engine."),
  P([t("Independent verification. ", { bold: true }), t("A separate script (validation/independent_check.py) recomputes both cases from the raw input files without importing the engine: it re-types the Table 6-9 factors, rebuilds CAPEX, OPEX, depreciation, loss carry-forward, VAT timing and working capital, and values the cash flows with numpy-financial. TCI, revenue, OPEX, NPV, IRR and payback agree with the engine for both cases; the largest relative difference is 8 × 10⁻¹³ (rounding). In addition, the Excel export recomputes NPV with its own formula, which equals the engine value when recalculated.")]),
  P([t("Automated tests. ", { bold: true }), t("The suite of 164 tests passed in full (pytest, 4 December 2026): engine checks against hand calculations, closed-form results and numpy-financial (57); units (22); database integrity (12); every page run headlessly with both cases (27); AI guardrails with a simulated model (8); AI drafting, block flow diagrams and the offline assistant (16), including a check that the offline draft of Case A reproduces the case study exactly; PDF and Excel reconciliation (6); and the independent recalculation (16). The validation report is generated automatically from the test run.")]),
  P([t("Applicability. ", { bold: true }), t("Both cases show positive NPV in the realistic case but negative NPV in the pessimistic scenario, and the tornado analysis shows selling price and capacity utilisation dominate. The tool therefore supports the decision it was built for: whether to commit to a detailed study, and which inputs (price, utilisation, large-user energy tariffs) must be firmed up first.")]),

  H("6. Limitations and uncertainties"),
  Bl("Screening-level accuracy: factored CAPEX without detailed engineering; illustrative inputs in the cases are not market data."),
  Bl("Some Oman values are dated or unavailable (large-user electricity tariff, industrial gas price, several free-zone land rents) and must be supplied and confirmed by the user."),
  Bl("Incentive eligibility depends on licensing decisions; the tool applies only incentives the user claims."),
  Bl("Simplified tax (asset classes, constant prices unless escalation is entered) and user-entered logistics costs."),
  Bl("AI-drafted consumptions, equipment costs and placeholder prices are unverified engineering drafts that must be replaced by quotations; Claude was tested with a simulated model, and live answers remain advisory."),

  H("7. Ethical integrity and responsible use of AI"),
  P([t("Disclosure. ", { bold: true }), t("Anthropic's Claude (Claude Code, Opus 5.5 model) was used to help design and write the source code, tests and documentation, and Claude is the optional assistant inside the tool. The author reviewed, ran and tested the work and remains fully responsible for it.")]),
  P([t("Data and traceability. ", { bold: true }), t("No data, references, results or validation outcomes were fabricated. Every Oman value stores its source organisation, URL, retrieval date and status; values that could not be confirmed are marked unavailable rather than estimated. All reported results come from executed code, and the validation figures come from an actual test run.")]),
  P([t("Transparency and verification. ", { bold: true }), t("Each indicator shows its formula, method and inputs; the methodology is documented in the app and report. Economic results were verified independently of the engine and of the AI, which cannot calculate or change results.")]),
  P([t("Acknowledgment, privacy and IP. ", { bold: true }), t("External sources and open-source software are cited below. Project data stay in the user's session or saved files; only when the AI assistant is used are the project's inputs and results sent to the AI provider. API keys are never written to files. Third-party data remain the property of their publishers.")]),
  P([t("Responsibility. ", { bold: true }), t("The users of the tool remain responsible for checking inputs, assumptions and conclusions before any investment decision.")]),

  H("References"),
  ...["Peters, M.S., Timmerhaus, K.D. & West, R.E. (2003). Plant Design and Economics for Chemical Engineers, 5th ed. McGraw-Hill.",
    "AACE International (2005). Recommended Practice 18R-97: Cost Estimate Classification System – As Applied in Engineering, Procurement, and Construction for the Process Industries.",
    "PwC Worldwide Tax Summaries, Oman – Taxes on corporate income and Deductions. https://taxsummaries.pwc.com/oman/corporate/taxes-on-corporate-income (accessed 4 Dec 2026).",
    "PwC Worldwide Tax Summaries, Oman – Other taxes; Tax credits and incentives. https://taxsummaries.pwc.com/oman/corporate/other-taxes (accessed 4 Dec 2026).",
    "Central Bank of Oman. Fixed peg. https://cbo.gov.om/Pages/FixedPeg.aspx (accessed 4 Dec 2026).",
    "Oman Observer (29 Dec 2024). New electricity tariffs come into effect on Wednesday (APSR). https://www.omanobserver.om/article/1164130/oman/community/new-electricity-tariffs-come-into-effect-on-wednesday (accessed 4 Dec 2026).",
    "Nama Electricity Supply. Cost Reflective Tariff 2026, statement of charges. https://supply.nama.om (listed; could not be downloaded during this work).",
    "Oman Customs. Customs exemptions. https://www.customs.gov.om/en/business-services/procedural_services/customs-exemptions/ (accessed 4 Dec 2026).",
    "Nama Water Services. Services tariffs and fees. https://nws.nama.om/en-us/Services-and-Products/Services-Tariffs-and-Fees (accessed 4 Dec 2026).",
    "SEZAD. Setup & running cost. https://duqm.gov.om/en/invest/start-your-business/setup-running-cost (accessed 4 Dec 2026).",
    "OPAZ. Special Economic Zone at Duqm; Sohar, Salalah and Al Mazunah free zones. https://opaz.gov.om/en (accessed 4 Dec 2026).",
    "Invest Oman. Investment incentive guide. https://investoman.om/theme_iio_tw/static/src/Incentive.pdf (accessed 4 Dec 2026).",
    "Deloitte (2026). International Tax – Oman Highlights 2026. https://www.deloitte.com/content/dam/assets-shared/docs/services/tax/2026/dttl-tax-omanhighlights-2026.pdf (accessed 4 Dec 2026).",
    "Virtanen, P. et al. (2020). SciPy 1.0: fundamental algorithms for scientific computing in Python. Nature Methods 17, 261–272.",
    "Open-source software: Streamlit, pandas, NumPy, numpy-financial, Plotly, Matplotlib, ReportLab, openpyxl, pytest; Anthropic Python SDK and Claude API."].map(Ref),
];

const doc = new Document({
  styles: { default: { document: { run: { font: F, size: 22 } } },
    paragraphStyles: [{ id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { font: "Cambria", size: 25, bold: true, color: TEAL }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 0 } }] },
  numbering: { config: [
    { reference: "b", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] },
    { reference: "r", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "[%1]", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 440, hanging: 440 } } } }] }] },
  sections: [{ properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1080, bottom: 1080, left: 1080, right: 1080 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [t("Page ", { size: 16, color: "5B6B70" }), new TextRun({ children: [PageNumber.CURRENT], size: 16, font: F, color: "5B6B70" })] })] }) },
    children: body }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(OUT, b); console.log("ok"); });
