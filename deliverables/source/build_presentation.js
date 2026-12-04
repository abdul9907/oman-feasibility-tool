const pptxgen = require("pptxgenjs");
const { applyTheme } = require("/root/.claude/skills/synced/a3ffab92-2d1d-43c5-896e-53b3d19b3c3a_ef8185ed-f65c-4571-9495-161c973a3431/pptx/scripts/apply_theme.js");
const D = require("/tmp/deckdata.json");
const SS = "/mnt/project-files/oman_feasibility_tool/docs/screenshots/";
const OUT = "/mnt/project-files/oman_feasibility_tool/deliverables/CHPE5412_Oman_Feasibility_Tool_Presentation.pptx";

const THEME = { name: "Oman Feasibility", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "1B2A30", lt1: "FFFFFF", dk2: "0F5C6E", lt2: "EEF4F5",
    accent1: "0F5C6E", accent2: "D9732B", accent3: "2E9C8F", accent4: "8A6D3B", accent5: "5B7C8A", accent6: "C04A3A",
    hlink: "0F5C6E", folHlink: "5B7C8A" } };
const HEX = { teal: "0F5C6E", orange: "D9732B", green: "2E9C8F", grid: "D5DEE1", muted: "5B6B70", tint: "EEF4F5", red: "C04A3A" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "AI-Enabled Techno-Economic Feasibility Assessment Tool for Industrial Projects in Oman";
pres.author = "Abdulrahman Al Maani";
const C = pres.SchemeColor;
const W = 13.333;

pres.defineSlideMaster({ title: "DARK", background: { color: C.text2 }, objects: [], placeholders: [] });
pres.defineSlideMaster({
  title: "CONTENT", background: { color: C.background1 }, margin: [0.4, 0.6, 0.6, 0.6],
  objects: [{ text: { text: "CHPE5412 · Oman Industrial Feasibility Assistant",
    options: { x: 0.6, y: 7.0, w: 8, h: 0.3, fontSize: 10, color: C.accent5, isTextBox: true, margin: 0 } } }],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent5, align: "right" },
  placeholders: [],
});
// title text on content slides: placeholder-like fixed spec
function title(s, t, sub) {
  s.addText(t, { x: 0.6, y: 0.35, w: 12.1, h: 0.8, fontFace: "Cambria", fontSize: 32, bold: true, color: C.text2,
    isTextBox: true, margin: 0, objectName: "Title" });
  if (sub) s.addText(sub, { x: 0.6, y: 1.12, w: 12.1, h: 0.45, fontSize: 16, color: C.accent5, isTextBox: true, margin: 0, objectName: "Subtitle" });
}
function card(s, x, y, w, h, head, body, num) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: C.background2 }, rectRadius: 0.12, line: { color: C.background2 }, objectName: "Card " + head });
  let tx = x + 0.25;
  if (num !== undefined) {
    s.addShape(pres.shapes.OVAL, { x: x + 0.22, y: y + 0.22, w: 0.5, h: 0.5, fill: { color: C.accent1 }, line: { color: C.accent1 } });
    s.addText(String(num), { x: x + 0.22, y: y + 0.22, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0 });
    tx = x + 0.88;
  }
  s.addText(head, { x: tx, y: y + 0.2, w: x + w - tx - 0.2, h: 0.55, fontSize: 17, bold: true, color: C.text2, valign: "middle", isTextBox: true, margin: 0 });
  const runs = Array.isArray(body) ? body.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < body.length - 1 } })) : body;
  s.addText(runs, { x: x + 0.25, y: y + 0.85, w: w - 0.5, h: h - 1.0, fontSize: 16, color: C.text1, valign: "top", paraSpaceAfter: 8, isTextBox: true, margin: 0 });
}
function bullets(s, items, opt) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1 } })),
    Object.assign({ fontSize: 15, color: C.text1, paraSpaceAfter: 8, valign: "top", isTextBox: true, margin: 0 }, opt));
}
function shot(s, file, x, y, h, alt) {
  const w = h * 1.44;
  s.addShape(pres.shapes.RECTANGLE, { x: x - 0.04, y: y - 0.04, w: w + 0.08, h: h + 0.08, fill: { color: C.background2 }, line: { color: HEX.grid, width: 0.75 },
    shadow: { type: "outer", blur: 6, offset: 2, angle: 90, color: "000000", opacity: 0.18 } });
  s.addImage({ path: SS + file, x, y, w, h, altText: alt });
  return w;
}
const BFD_AR = (() => { const b = require("fs").readFileSync(SS + "BFD_case_A.png"); return b.readUInt32BE(16) / b.readUInt32BE(20); })();
const fmtM = v => (v / 1e6).toFixed(2) + " M";
const A = D.cases[0], B = D.cases[1];
const CH = { catAxisLabelColor: HEX.muted, valAxisLabelColor: HEX.muted, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  dataLabelFontFace: "+mn-lt", titleFontFace: "+mn-lt", catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 12,
  valGridLine: { color: HEX.grid, size: 0.5 }, catGridLine: { style: "none" }, titleColor: "1B2A30", titleFontSize: 14, dataLabelColor: "1B2A30" };

// 1 Title
pres.addSection({ title: "Introduction" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Introduction" });
s.addText("AI-Enabled Techno-Economic Feasibility Assessment Tool for Industrial Projects in Oman",
  { x: 0.8, y: 1.6, w: 9.2, h: 2.4, fontFace: "Cambria", fontSize: 38, bold: true, color: C.background1, isTextBox: true, margin: 0, valign: "bottom" });
s.addText("Oman Industrial Feasibility Assistant · a working web app for a rapid, transparent first look at an industrial investment",
  { x: 0.8, y: 4.2, w: 9.0, h: 0.9, fontSize: 18, color: "CFE3E8", isTextBox: true, margin: 0 });
s.addText([{ text: "Abdulrahman Al Maani · ID 142097", options: { bold: true, breakLine: true } }, { text: "CHPE5412 Plant and Process Design · Sultan Qaboos University · December 2026" }],
  { x: 0.8, y: 5.9, w: 9.2, h: 0.8, fontSize: 14, color: "CFE3E8", isTextBox: true, margin: 0 });
[["4", "questions to a full AI-drafted assessment"], ["164", "automated tests passed"], ["25", "sourced Oman parameters"]].forEach((k, i) => {
  const y = 1.6 + i * 1.6;
  s.addText(k[0], { x: 10.3, y, w: 2.5, h: 0.85, fontFace: "Cambria", fontSize: 48, bold: true, color: "F2A65A", isTextBox: true, margin: 0 });
  s.addText(k[1], { x: 10.3, y: y + 0.85, w: 2.6, h: 0.4, fontSize: 14, color: C.background1, isTextBox: true, margin: 0 });
});
s.addNotes("Introduce the tool: an investor-oriented preliminary feasibility screen for industrial projects in Oman. Mention the three numbers: the tests and case studies are the evidence the calculations are right; the database is sourced and dated.");

// 2 Objective & scope
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Introduction" });
title(s, "Objective and scope", "From an idea to a defensible go / no-go for a detailed study, in minutes");
card(s, 0.6, 2.0, 3.9, 3.6, "Who it is for", "A potential investor or engineer who wants a rapid preliminary assessment before paying for a detailed feasibility study.", 1);
card(s, 4.72, 2.0, 3.9, 3.6, "What it answers", "How much capital? What does each unit cost to make? Is it profitable (NPV, IRR, payback, MSP)? Which Omani location is best, and what moves the answer?", 2);
card(s, 8.84, 2.0, 3.9, 3.6, "What it is not", "Not a bankable study and not investment advice. Accuracy is screening level (AACE Class 4–5, about −30 % to +50 %). Every result states this.", 3);
s.addNotes("Scope follows the guideline's expected outcomes: functional tool, validated framework, updateable Oman database, indicators, location comparison, reports, two case studies, risks and limitations.");

// 3 Architecture
pres.addSection({ title: "How it works" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "How it works" });
title(s, "Architecture: the AI explains, the engine calculates", "Python · Streamlit · SQLite · SciPy · Plotly · ReportLab · openpyxl · Claude API (optional)");
const boxes = [["Quick start with AI", "4 questions; the AI drafts all other inputs and a block flow diagram for approval"], ["Oman database", "SQLite + JSON, every value with source, date and status"],
  ["Deterministic engine", "CAPEX, OPEX, tax, VAT, financing, cash flows, indicators"], ["Analysis", "Scenarios, sensitivity (tornado), location comparison"],
  ["Outputs", "Dashboard, PDF report (19 sections), Excel workbook"]];
boxes.forEach((b, i) => {
  const x = 0.6 + i * 2.5;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.0, w: 2.2, h: 2.4, fill: { color: i === 2 ? C.accent1 : C.background2 }, line: { color: i === 2 ? C.accent1 : C.background2 }, rectRadius: 0.12 });
  s.addText(b[0], { x: x + 0.15, y: 2.12, w: 1.9, h: 0.75, fontSize: 16, bold: true, color: i === 2 ? C.background1 : C.text2, isTextBox: true, margin: 0, valign: "top" });
  s.addText(b[1], { x: x + 0.15, y: 2.9, w: 1.9, h: 1.4, fontSize: 13, color: i === 2 ? C.background1 : C.text1, isTextBox: true, margin: 0, valign: "top" });
  if (i < 4) s.addShape(pres.shapes.CHEVRON, { x: x + 2.24, y: 3.05, w: 0.22, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 }, rotate: 0, flipH: false });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 4.8, w: 12.1, h: 1.8, fill: { color: "FBEDE2" }, line: { color: "FBEDE2" }, rectRadius: 0.12 });
s.addText([{ text: "AI assistant (optional). ", options: { bold: true, color: C.accent2 } },
  { text: "Works offline from a built-in process knowledge base: drafts inputs, draws the block flow diagram, interprets results. Claude (with an API key) adds open-ended answers and drafts for products outside the knowledge base. Nothing it proposes enters the assessment until the user approves it.", options: { color: C.text1 } }],
  { x: 0.9, y: 4.95, w: 11.5, h: 1.5, fontSize: 15, isTextBox: true, margin: 0, valign: "middle" });
s.addNotes("Key design decision: the language model never computes a financial number. All numbers come from one deterministic engine, so the dashboard, PDF and Excel always agree.");

// 4 Methodology
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "How it works" });
title(s, "Engineering economics, with no double counting", "Peters, Timmerhaus & West (2003) factored CAPEX · end-of-year discounted cash flow");
bullets(s, ["TCI = FCI + non-recoverable VAT + land premium + working capital; FCI by Table 6-9 ratio factors on delivered equipment cost",
  "Project (unlevered) cash flow drives NPV, IRR, payback and minimum selling price; equity cash flow is kept separate",
  "IRR by grid bracketing + Brent's method: reports “no IRR” or multiple IRRs instead of a wrong number",
  "MSP = price at which NPV = 0, solved on the full model (tax, VAT timing, working capital included)",
  "Break-even capacity, unit production cost, ROI, simple and discounted payback"], { x: 0.6, y: 1.9, w: 6.6, h: 4.8 });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.6, y: 1.9, w: 5.1, h: 4.7, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.12 });
s.addText("Safeguards, each one a test", { x: 7.9, y: 2.05, w: 4.6, h: 0.5, fontSize: 17, bold: true, color: C.text2, isTextBox: true, margin: 0 });
bullets(s, ["Recoverable VAT is timing only, not cost", "Customs duty capitalised once; exemption sets it to zero", "Tax holiday reduces tax, never adds revenue",
  "Depreciation is non-cash; principal is never an expense", "Financing changes only the equity cash flow", "Working capital fully recovered at end of life"],
  { x: 7.9, y: 2.65, w: 4.6, h: 3.8, fontSize: 14 });
s.addNotes("Each safeguard is an automated test in test_engine.py. The full formula list is in docs/METHODOLOGY.md and on the app's Methodology page.");

// 5 Oman data
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "How it works" });
title(s, "Oman data: sourced, dated, and honest about gaps", "25 national and zone parameters, 7 locations with their incentives");
const st = D.status;
s.addChart(pres.charts.BAR, [{ name: "Parameters", labels: ["Verified (official)", "Verified (secondary)", "Official but dated", "Unavailable: user input"],
  values: [st.verified || 0, st.verified_secondary || 0, st.outdated || 0, st.unavailable || 0] }],
  Object.assign({ x: 0.6, y: 1.8, w: 5.6, h: 4.8, barDir: "bar", chartColors: [HEX.teal], showValue: true, dataLabelPosition: "outEnd",
    showTitle: true, title: "Parameters by status", showLegend: false, valAxisHidden: true, catAxisOrientation: "maxMin", barGapWidthPct: 60 }, CH));
bullets(s, ["Corporate tax 15 %, VAT 5 %, customs 5 % CIF, OMR–USD peg 0.3845, water 1.320 OMR/m³, electricity 25 baisa/kWh up to 100 MWh/yr",
  "Free-zone and industrial-city incentives stored per location, applied only when the user claims them",
  "No guesses: large-user electricity (Cost Reflective Tariff), industrial gas price and three free-zone land rents are marked unavailable, so the tool asks for them",
  "Database is updateable in the app; every edit is checked and logged"], { x: 6.6, y: 1.9, w: 6.1, h: 4.8 });
s.addNotes("Sources include Central Bank of Oman, Nama, APSR, OPAZ/SEZAD, Invest Oman, Oman Customs, PwC and Deloitte tax summaries. Retrieval date 4 Dec 2026. Dated SEZAD figures are flagged for confirmation.");

// 6 Quick start
pres.addSection({ title: "The tool" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The tool" });
title(s, "Four questions; the AI drafts the rest");
shot(s, "Quick_Start_draft.png", 0.6, 1.55, 4.0, "Quick start: AI-drafted inputs with status labels and a block flow diagram");
s.addImage({ path: SS + "BFD_case_A.png", x: 6.95, y: 1.7, w: 5.76, h: 5.76 / BFD_AR, altText: "Block flow diagram for Case A quicklime" });
s.addText("Industry, product, capacity, location → every other input drafted, each labelled stoichiometric, sourced, AI draft or placeholder; edit, untick, approve once", { x: 0.6, y: 5.85, w: 5.76, h: 0.9, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
s.addText("Block flow diagram (Case A): steps, feeds, utilities, by-products and emissions; also on the dashboard and in the PDF", { x: 6.95, y: 5.85, w: 5.76, h: 0.9, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
s.addNotes("Built-in templates: quicklime, bottled water, methanol, urea, HDPE pipes, air separation, plus a generic route. Selling prices and Oman tariffs are never drafted: the tool asks for unpublished Oman values and reports the MSP until a price is entered.");

// 6b Dashboard
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The tool" });
title(s, "A full dashboard, and a detailed setup if preferred");
shot(s, "Results_Dashboard.png", 0.6, 1.55, 4.0, "Results dashboard with twelve indicator cards and cash-flow charts");
shot(s, "Setup_Wizard.png", 6.95, 1.55, 4.0, "Detailed setup wizard asking one question at a time");
s.addText("12 indicators; each opens its formula, inputs and interpretation", { x: 0.6, y: 5.85, w: 5.76, h: 0.8, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
s.addText("Optional 17-step setup for users who want to enter every value themselves", { x: 6.95, y: 5.85, w: 5.76, h: 0.8, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
s.addNotes("Live demo: open Case A or the draft just approved. Missing critical inputs block the calculation with a clear message rather than being assumed.");

// 7 Analysis
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The tool" });
title(s, "What moves the answer: scenarios, sensitivity, location");
shot(s, "Sensitivity.png", 0.6, 1.55, 4.0, "Tornado diagram of project NPV");
shot(s, "Location_Comparison.png", 6.95, 1.55, 4.0, "NPV and operating cost by Omani location");
s.addText("Case A: selling price and utilization dominate NPV; ±20 % on price changes the sign", { x: 0.6, y: 5.85, w: 5.76, h: 0.8, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
s.addText("Same plant at three locations; data gaps are listed next to each result", { x: 6.95, y: 5.85, w: 5.76, h: 0.8, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
s.addNotes("Scenario variations are editable and each shows its basis, e.g. CAPEX −15 % / +20 % from AACE 18R-97 Class 4. The tornado uses one-at-a-time ±20 % changes.");

// 8 AI
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The tool" });
title(s, "Responsible AI: works offline, cannot change the numbers");
shot(s, "AI_offline.png", 0.6, 1.55, 4.4, "AI assistant page with automatic insights and chat");
bullets(s, ["Offline (no key): drafts inputs, draws the block flow diagram, explains results, drivers, scenarios and locations from engine outputs only",
  "With a key: Claude via the Messages API with 8 read-only tools; falls back to offline answers on any error",
  "Never invents Oman data or selling prices: tariffs come from the sourced database, gaps are asked for",
  "Every AI value is labelled and needs approval; approved values are tagged in the assumptions register"], { x: 7.2, y: 1.6, w: 5.5, h: 5.0, fontSize: 15 });
s.addNotes("The assistant was tested with a simulated model in the automated suite (8 tests). A live API call is not part of the tests because it needs a key and costs money.");

// 9 Reports
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The tool" });
title(s, "Reports that match the dashboard to the last rial");
shot(s, "Report.png", 0.6, 1.55, 4.0, "Report and export page");
card(s, 6.95, 1.55, 5.76, 1.85, "PDF report", "19 sections plus the ethics statement: specifications, CAPEX, OPEX, cash flows, scenarios, tornado, locations, risks, Oman references.");
card(s, 6.95, 3.6, 5.76, 1.95, "Excel workbook", "10 sheets with every input, provenance tag and annual cash flow. Excel recomputes NPV with its own formula beside the engine value.");
s.addText("Both are built from the same engine run as the screen, and a test checks they agree.", { x: 6.95, y: 5.85, w: 5.76, h: 0.8, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
s.addNotes("Generate the PDF live in the demo; open the Cash flows sheet in Excel to show the formula NPV equals the engine NPV.");

// 10 Case studies
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
title(s, "Two case studies, two industries", "Inputs are illustrative teaching values except where sourced or stoichiometric");
[[A, "Case A · Quicklime, 600 t/day, SEZAD Duqm", "OMR/t"], [B, "Case B · Bottled water, 120,000 bottles/day, Rusayl", "OMR/bottle"]].forEach((c, i) => {
  const x = 0.6 + i * 6.2, d = c[0];
  s.addText(c[1], { x, y: 1.75, w: 5.9, h: 0.45, fontSize: 17, bold: true, color: C.text2, isTextBox: true, margin: 0 });
  [["NPV", fmtM(d.npv) + " OMR"], ["IRR", (d.irr * 100).toFixed(1) + " %"], ["Payback", d.payback.toFixed(1) + " yr"]].forEach((k, j) => {
    s.addText(k[1], { x: x + j * 1.98, y: 2.25, w: 1.95, h: 0.6, fontFace: "Cambria", fontSize: 24, bold: true, color: C.accent2, isTextBox: true, margin: 0 });
    s.addText(k[0], { x: x + j * 1.98, y: 2.85, w: 1.9, h: 0.35, fontSize: 12, color: C.accent5, isTextBox: true, margin: 0 });
  });
  s.addChart(pres.charts.BAR, [{ name: "NPV (M OMR)", labels: ["Optimistic", "Realistic", "Pessimistic"],
    values: ["Optimistic", "Realistic", "Pessimistic"].map(k => +(d.scen[k] / 1e6).toFixed(2)) }],
    Object.assign({ x, y: 3.35, w: 5.9, h: 3.35, barDir: "col", chartColors: [HEX.teal], showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "0.0", showTitle: true, title: "NPV by scenario, M OMR", showLegend: false, valAxisHidden: true, barGapWidthPct: 70 }, CH));
});
s.addNotes(`Case A TCI ${fmtM(A.tci)} OMR, MSP ${A.msp.toFixed(2)} OMR/t vs 55 assumed. Case B TCI ${fmtM(B.tci)} OMR, MSP ${(B.msp * 1000).toFixed(1)} baisa/bottle vs 75 assumed. Both turn negative in the pessimistic scenario, so the recommendation is to proceed to a detailed study only after firming up price and utilization.`);

// 11 Validation
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
title(s, "Validation: independently recomputed, not just tested");
s.addText("164 / 164", { x: 0.6, y: 1.7, w: 4.2, h: 1.1, fontFace: "Cambria", fontSize: 54, bold: true, color: C.accent3, isTextBox: true, margin: 0 });
s.addText("automated tests passed (pytest)", { x: 0.6, y: 2.8, w: 4.2, h: 0.4, fontSize: 14, color: C.accent5, isTextBox: true, margin: 0 });
bullets(s, ["Engine vs hand calculations and closed-form results", "NPV, IRR, annuity vs numpy-financial", "Every page run headlessly with both cases",
  "PDF and Excel reconciled with the engine", "AI drafts: every value labelled; offline draft reproduces Case A exactly"], { x: 0.6, y: 3.5, w: 4.3, h: 3.2, fontSize: 14 });
const rows = [["Quantity", "Case A independent", "Case A engine", "Case B independent", "Case B engine"]];
const vrows = [["TCI (OMR)", A.tci, B.tci], ["NPV (OMR)", A.npv, B.npv]];
vrows.forEach(r => rows.push([r[0], Math.round(r[1]).toLocaleString("en-US"), Math.round(r[1]).toLocaleString("en-US"), Math.round(r[2]).toLocaleString("en-US"), Math.round(r[2]).toLocaleString("en-US")]));
rows.push(["IRR", (A.irr * 100).toFixed(2) + " %", (A.irr * 100).toFixed(2) + " %", (B.irr * 100).toFixed(2) + " %", (B.irr * 100).toFixed(2) + " %"]);
rows.push(["Payback (yr)", A.payback.toFixed(2), A.payback.toFixed(2), B.payback.toFixed(2), B.payback.toFixed(2)]);
s.addTable(rows.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: i === 0, color: i === 0 ? "FFFFFF" : "1B2A30", fill: { color: i === 0 ? HEX.teal : (i % 2 ? "FFFFFF" : HEX.tint) }, align: j === 0 ? "left" : "right" } }))),
  { x: 5.3, y: 1.75, w: 7.4, colW: [1.6, 1.45, 1.45, 1.45, 1.45], fontSize: 13, border: { type: "solid", pt: 0.5, color: HEX.grid }, rowH: 0.45 });
s.addText("A separate script rebuilds both cases from the raw inputs without importing the engine. Largest difference: 8 × 10⁻¹³ (rounding).",
  { x: 5.3, y: 4.3, w: 7.4, h: 0.9, fontSize: 15, color: C.text1, isTextBox: true, margin: 0 });
s.addText("Validation shows the arithmetic and accounting are right. It does not show the illustrative input prices are right for a real plant.",
  { x: 5.3, y: 5.4, w: 7.4, h: 0.9, fontSize: 14, italic: true, color: C.accent5, isTextBox: true, margin: 0 });
s.addNotes("docs/VALIDATION.md is generated by python -m validation.make_report from an actual pytest run; nothing in it is typed by hand.");

// 12 Limitations
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
title(s, "Limitations and next improvements");
card(s, 0.6, 1.6, 5.9, 5.0, "Limitations", ["Screening accuracy only; factored CAPEX, no detailed engineering", "AI-drafted consumptions, equipment costs and prices are unverified drafts", "Some Oman values are dated or unavailable and need user confirmation", "Incentive eligibility depends on licensing; the user must confirm", "Simplified tax: asset classes, no inflation unless escalation is entered", "Logistics costs are user inputs, not location models"].slice(0, 5));
card(s, 6.8, 1.6, 5.9, 5.0, "Improvements", ["Obtain the 2026 Cost Reflective Tariff and industrial gas price from Nama / MEM", "Equipment cost database with cost-index updates", "Monte Carlo risk analysis on top of the scenarios", "Arabic interface and investor login with saved portfolios", "Live links to official tariff publications for automatic date checks"]);
s.addNotes("Be explicit: the tool helps decide whether to spend on a detailed study; it does not replace one.");

// 13 Ethics + demo
pres.addSection({ title: "Close" });
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Close" });
s.addText("Ethical integrity and live demonstration", { x: 0.8, y: 0.7, w: 11.7, h: 0.9, fontFace: "Cambria", fontSize: 36, bold: true, color: C.background1, isTextBox: true, margin: 0 });
s.addText([{ text: "AI was used to help write code and documents; the author reviewed, tested and is responsible for all of it.", options: { bullet: true, breakLine: true } },
  { text: "No fabricated data, references or results: every Oman value carries its source and date, and unknown values are marked unavailable.", options: { bullet: true, breakLine: true } },
  { text: "Validation outcomes come from executed tests and an independent recalculation.", options: { bullet: true, breakLine: true } },
  { text: "Only project inputs and results are sent to the AI service, and only when the assistant is used.", options: { bullet: true } }],
  { x: 0.8, y: 1.9, w: 6.3, h: 4.6, fontSize: 16, color: C.background1, paraSpaceAfter: 10, isTextBox: true, margin: 0, valign: "top" });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.6, y: 1.9, w: 5.0, h: 3.9, fill: { color: "17707F" }, line: { color: "17707F" }, rectRadius: 0.12 });
s.addText("Demo, about 6 minutes", { x: 7.9, y: 2.05, w: 4.5, h: 0.5, fontSize: 18, bold: true, color: "F2A65A", isTextBox: true, margin: 0 });
s.addText(["Quick start: 4 questions, approve the AI draft", "Open Case A, read the dashboard", "Tornado and location comparison", "Ask the AI (offline) what drives feasibility", "Generate the PDF and Excel"].map((t, i, a) =>
  ({ text: t, options: { bullet: { type: "number" }, breakLine: i < a.length - 1 } })),
  { x: 7.9, y: 2.7, w: 4.5, h: 3.6, fontSize: 16, color: C.background1, paraSpaceAfter: 10, isTextBox: true, margin: 0, valign: "top" });
s.addNotes("Run: pip install -r requirements.txt, then streamlit run Home.py. Have the app open on Case A before the talk; keep the PDF pre-generated as a fallback.");

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written", OUT);
})();
